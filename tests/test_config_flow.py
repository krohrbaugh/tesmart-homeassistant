"""Tests for the TESmart config flow."""

import asyncio
import gc
import logging
import threading
from itertools import chain, repeat
from typing import TYPE_CHECKING, Any
from unittest.mock import DEFAULT, call, patch

import pytest
from homeassistant import config_entries
from homeassistant.components.media_player.const import (
    ATTR_INPUT_SOURCE,
    SERVICE_SELECT_SOURCE,
)
from homeassistant.components.media_player.const import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_IP_ADDRESS,
    CONF_PORT,
    CONF_TIMEOUT,
    EVENT_LOGBOOK_ENTRY,
)
from homeassistant.data_entry_flow import FlowResultType, InvalidData, section
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_capture_events

from custom_components.tesmart.const import (
    CONF_ADVANCED,
    CONF_INPUT_COUNT,
    CONF_SOURCE_ALIAS,
    DOMAIN,
    NAME,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant

    from .conftest import FakeMediaSwitch


USER_INPUT = {CONF_IP_ADDRESS: " 10.0.0.5 ", CONF_ADVANCED: {CONF_PORT: 5000.0}}
DETECTED = 4  # Inputs on the fake switch

pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


async def _submit(
    hass: HomeAssistant, flow_id: str, user_input: dict[str, Any]
) -> config_entries.ConfigFlowResult:
    """Submit a form, wait for the progress step to finish, and return the result."""
    result = await hass.config_entries.flow.async_configure(flow_id, user_input)
    if result.get("type") is FlowResultType.SHOW_PROGRESS:
        await hass.async_block_till_done()
        result = await hass.config_entries.flow.async_configure(flow_id)
    return result


async def test_user_flow_creates_entry(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """A reachable device creates a `TESmart` entry with its address and inputs."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result.get("type") == FlowResultType.FORM
    data_schema = result.get("data_schema")
    assert data_schema is not None
    assert {str(key) for key in data_schema.schema} == {CONF_IP_ADDRESS, CONF_ADVANCED}
    advanced = data_schema.schema[CONF_ADVANCED]
    assert {str(key) for key in advanced.schema.schema} == {CONF_PORT, CONF_TIMEOUT}
    assert advanced.options["collapsed"] is True

    with patch("custom_components.tesmart.async_setup_entry", return_value=True):
        result = await _submit(hass, result["flow_id"], USER_INPUT)

    assert result.get("type") == FlowResultType.CREATE_ENTRY
    assert result.get("title") == "TESmart"

    result_data = result.get("data")
    assert result_data is not None
    assert result_data == {
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_PORT: 5000,
        CONF_TIMEOUT: None,
        CONF_INPUT_COUNT: DETECTED,
    }
    result_port = result_data.get(CONF_PORT)
    assert isinstance(result_port, int)

    # The connection test detects the input count
    mock_get_media_switch.assert_called_once_with(
        "tcp://10.0.0.5:5000", input_count=None, timeout_sec=None
    )


async def test_adding_device_detects_inputs_once(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """The setup that follows the connection test reuses its input count."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await _submit(hass, result["flow_id"], USER_INPUT)
    await hass.async_block_till_done()

    entry = result.get("result")
    assert entry is not None
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert mock_get_media_switch.call_args_list == [
        call("tcp://10.0.0.5:5000", input_count=None, timeout_sec=None),
        call("tcp://10.0.0.5:5000", input_count=DETECTED, timeout_sec=None),
    ]


async def test_adding_device_with_timeout(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """A timeout is saved, and used by the connection test and by the setup."""
    result = await _open_form(hass, None)
    result = await _submit(
        hass,
        result["flow_id"],
        {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: {CONF_TIMEOUT: 0.5}},
    )
    await hass.async_block_till_done()

    entry = result.get("result")
    assert entry is not None
    assert entry.data == {
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_PORT: None,
        CONF_TIMEOUT: 0.5,
        CONF_INPUT_COUNT: DETECTED,
    }
    assert mock_get_media_switch.call_args_list == [
        call("tcp://10.0.0.5", input_count=None, timeout_sec=0.5),
        call("tcp://10.0.0.5", input_count=DETECTED, timeout_sec=0.5),
    ]


async def test_timeout_minimum(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """A timeout of 0.25 seconds is accepted, and a lower one is rejected."""
    flow_id = (await _open_form(hass, None))["flow_id"]

    with pytest.raises(InvalidData):
        await _submit(
            hass,
            flow_id,
            {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: {CONF_TIMEOUT: 0.2}},
        )
    mock_get_media_switch.assert_not_called()

    result = await _submit(
        hass,
        flow_id,
        {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: {CONF_TIMEOUT: 0.25}},
    )
    assert result.get("type") is FlowResultType.CREATE_ENTRY


async def test_user_flow_connection_error(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """An unreachable device shows the connection error and keeps the form."""
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await _submit(hass, result["flow_id"], USER_INPUT)

    assert result.get("type") is FlowResultType.FORM
    assert result.get("errors") == {"base": "connection"}


async def test_user_flow_unreachable_host(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """Any OS-level network error, not just a refusal, is a connection error."""
    mock_get_media_switch.side_effect = OSError(113, "No route to host")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await _submit(hass, result["flow_id"], USER_INPUT)

    assert result.get("errors") == {"base": "connection"}


@pytest.mark.parametrize("error", [ValueError("bad url"), RuntimeError("a bug")])
async def test_user_flow_unknown_error(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    error: Exception,
) -> None:
    """Unexpected errors map to the unknown error, so progress always ends."""
    mock_get_media_switch.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await _submit(hass, result["flow_id"], USER_INPUT)

    assert result.get("errors") == {"base": "unknown"}


async def _open_form(
    hass: HomeAssistant, entry: MockConfigEntry | None
) -> config_entries.ConfigFlowResult:
    """Open the form that reconfigures `entry`, or adds a switch without one."""
    if entry is not None:
        return await entry.start_reconfigure_flow(hass)
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


@pytest.fixture(params=["user", "reconfigure"])
def form_entry(
    request: pytest.FixtureRequest, hass: HomeAssistant
) -> MockConfigEntry | None:
    """Run a test for both forms: the entry to reconfigure, or None to add one."""
    if request.param == "user":
        return None
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        data={CONF_IP_ADDRESS: "10.0.0.4", CONF_PORT: 5000},
    )
    entry.add_to_hass(hass)
    return entry


async def test_progress_is_shown_while_connecting(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    fake_switch: FakeMediaSwitch,
    form_entry: MockConfigEntry | None,
) -> None:
    """Progress is shown until the device answers, then the result is saved."""
    connecting = threading.Event()
    answered = threading.Event()

    def answer(*_args: object, **_kwargs: object) -> FakeMediaSwitch:
        connecting.set()
        answered.wait(timeout=10)
        return fake_switch

    mock_get_media_switch.side_effect = answer
    flow_id = (await _open_form(hass, form_entry))["flow_id"]
    try:
        result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
        assert result.get("type") is FlowResultType.SHOW_PROGRESS
        assert result.get("progress_action") == "connect"

        await hass.async_add_executor_job(connecting.wait, 10)

        # Asking again, as reloading the page does, doesn't connect again
        result = await hass.config_entries.flow.async_configure(flow_id)
        assert result.get("type") is FlowResultType.SHOW_PROGRESS
        assert mock_get_media_switch.call_count == 1
    finally:
        answered.set()

    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(flow_id)
    await hass.async_block_till_done()

    if form_entry is None:
        assert result.get("type") is FlowResultType.CREATE_ENTRY
    else:
        assert result.get("reason") == "reconfigure_successful"
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.data == {
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_PORT: 5000,
        CONF_TIMEOUT: None,
        CONF_INPUT_COUNT: DETECTED,
    }


async def test_submitting_again_after_an_error(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    form_entry: MockConfigEntry | None,
) -> None:
    """The form can be corrected and submitted again after a failed connection."""
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    flow_id = (await _open_form(hass, form_entry))["flow_id"]
    result = await _submit(hass, flow_id, {CONF_IP_ADDRESS: "10.0.0.8"})
    assert result.get("errors") == {"base": "connection"}

    mock_get_media_switch.side_effect = None
    await _submit(hass, flow_id, USER_INPUT)
    await hass.async_block_till_done()

    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.data[CONF_IP_ADDRESS] == "10.0.0.5"


async def test_immediate_failure_connects_once(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    form_entry: MockConfigEntry | None,
) -> None:
    """
    A connection that fails before progress is shown isn't tried again.

    Home Assistant passes the submitted input to the form's step a second time.
    """

    async def run_now(target: Callable[..., Any], *args: Any) -> Any:
        return target(*args)

    # A second attempt would succeed, and not return to the form
    mock_get_media_switch.side_effect = chain(
        [ConnectionRefusedError("refused")], repeat(DEFAULT)
    )
    flow_id = (await _open_form(hass, form_entry))["flow_id"]
    with patch.object(hass, "async_add_executor_job", run_now):
        result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)

    assert result.get("type") is FlowResultType.FORM
    assert result.get("errors") == {"base": "connection"}
    assert mock_get_media_switch.call_count == 1


@pytest.mark.usefixtures("config_entry")
async def test_user_flow_aborts_on_duplicate_host(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """Adding a host that is already configured aborts without touching it."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await _submit(hass, result["flow_id"], USER_INPUT)

    assert result.get("type") is FlowResultType.ABORT
    assert result.get("reason") == "already_configured"

    mock_get_media_switch.assert_not_called()


@pytest.mark.parametrize(
    ("second_address", "second_result"),
    [
        ("10.0.0.6", FlowResultType.CREATE_ENTRY),
        ("10.0.0.5", FlowResultType.ABORT),
    ],
    ids=["other_address", "same_address"],
)
async def test_two_flows_at_once(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    fake_switch: FakeMediaSwitch,
    second_address: str,
    second_result: FlowResultType,
) -> None:
    """Two forms can connect at the same time, but not add the same address twice."""
    answered = threading.Event()

    def answer(*_args: object, **_kwargs: object) -> FakeMediaSwitch:
        answered.wait(timeout=10)
        return fake_switch

    mock_get_media_switch.side_effect = answer
    flow_ids = []
    try:
        for address in ("10.0.0.5", second_address):
            flow_id = (await _open_form(hass, None))["flow_id"]
            flow_ids.append(flow_id)
            result = await hass.config_entries.flow.async_configure(
                flow_id, {CONF_IP_ADDRESS: address}
            )
            assert result.get("type") is FlowResultType.SHOW_PROGRESS
    finally:
        answered.set()
    await hass.async_block_till_done()

    results = [
        (await hass.config_entries.flow.async_configure(flow_id)).get("type")
        for flow_id in flow_ids
    ]
    await hass.async_block_till_done()

    assert results == [FlowResultType.CREATE_ENTRY, second_result]
    addresses = {
        entry.data[CONF_IP_ADDRESS]
        for entry in hass.config_entries.async_entries(DOMAIN)
    }
    assert addresses == {"10.0.0.5", second_address}


async def test_new_entry_device_named_after_entry_title(
    hass: HomeAssistant,
) -> None:
    """A new entry's device is registered with the entry title as its name."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await _submit(hass, result["flow_id"], USER_INPUT)
    await hass.async_block_till_done()

    assert result.get("type") == FlowResultType.CREATE_ENTRY
    entry = result.get("result")
    assert entry is not None

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert device is not None
    assert device.name == "TESmart"


async def test_two_devices_without_names(
    hass: HomeAssistant,
) -> None:
    """Two switches at different hosts get separate entries, devices and entities."""
    entries = []
    for host in ("10.0.0.5", "10.0.0.6"):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await _submit(hass, result["flow_id"], {CONF_IP_ADDRESS: host})
        await hass.async_block_till_done()

        assert result.get("type") == FlowResultType.CREATE_ENTRY
        assert result.get("title") == "TESmart"
        entry = result.get("result")
        assert entry is not None
        entries.append(entry)

    assert hass.config_entries.async_entries(DOMAIN) == entries

    device_registry = dr.async_get(hass)
    devices = [
        device_registry.async_get_device_by_identifier(
            (DOMAIN, entry.entry_id), entry.entry_id
        )
        for entry in entries
    ]
    assert all(device is not None for device in devices)
    assert devices[0] != devices[1]
    assert {device.name for device in devices if device} == {"TESmart"}

    entity_registry = er.async_get(hass)
    media_players = [
        entity.entity_id
        for entry in entries
        for entity in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
        if entity.domain == "media_player"
    ]
    assert media_players == ["media_player.tesmart", "media_player.tesmart_2"]


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up the entry and wait until its platforms have finished loading."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _reconfigure(
    hass: HomeAssistant, entry: MockConfigEntry, user_input: dict[str, Any]
) -> Any:
    """Open the entry's reconfigure form, submit `user_input`, and return the result."""
    result = await entry.start_reconfigure_flow(hass)
    assert result.get("type") is FlowResultType.FORM
    assert result.get("step_id") == "reconfigure"
    result = await _submit(hass, result["flow_id"], user_input)
    await hass.async_block_till_done()
    return result


def _suggested_values(result: Any) -> dict[str, Any]:
    """Return what a form's fields are filled in with, including in its section."""

    def suggested(schema: Any) -> dict[str, Any]:
        return {
            str(key): suggested(value.schema)
            if isinstance(value, section)
            else (key.description or {}).get("suggested_value")
            for key, value in schema.schema.items()
        }

    return suggested(result["data_schema"])


@pytest.mark.parametrize(
    ("saved", "expected"),
    [({}, None), ({CONF_TIMEOUT: 0.5}, 0.5)],
    ids=["without_timeout", "with_timeout"],
)
async def test_reconfigure_flow_prefills_current_settings(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    saved: dict[str, float],
    expected: float | None,
) -> None:
    """The form opens with the entry's current settings filled in."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, **saved}
    )
    result = await config_entry.start_reconfigure_flow(hass)

    assert result.get("type") is FlowResultType.FORM
    assert result.get("step_id") == "reconfigure"
    assert _suggested_values(result) == {
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_ADVANCED: {CONF_PORT: 5000, CONF_TIMEOUT: expected},
    }


def _advanced_collapsed(result: Any) -> bool:
    """Return whether a form's advanced section starts collapsed."""
    return result["data_schema"].schema[CONF_ADVANCED].options["collapsed"]


@pytest.mark.parametrize(
    ("saved", "collapsed"),
    [
        ({}, True),
        ({CONF_PORT: None, CONF_TIMEOUT: None}, True),
        ({CONF_PORT: 5000, CONF_TIMEOUT: None}, False),
        ({CONF_PORT: None, CONF_TIMEOUT: 0.5}, False),
    ],
    ids=["never_saved", "both_empty", "port", "timeout"],
)
async def test_reconfigure_flow_expands_advanced_settings_in_use(
    hass: HomeAssistant, saved: dict[str, float | None], *, collapsed: bool
) -> None:
    """The advanced section starts expanded if the entry has either setting."""
    entry = MockConfigEntry(
        domain=DOMAIN, title=NAME, data={CONF_IP_ADDRESS: "10.0.0.5", **saved}
    )
    entry.add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)

    assert _advanced_collapsed(result) is collapsed


@pytest.mark.parametrize(
    ("advanced", "collapsed"),
    [({}, True), ({CONF_TIMEOUT: 0.5}, False)],
    ids=["empty", "timeout"],
)
async def test_advanced_settings_stay_expanded_after_an_error(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    advanced: dict[str, float],
    *,
    collapsed: bool,
) -> None:
    """After a failed connection, the section follows what was submitted."""
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    flow_id = (await _open_form(hass, None))["flow_id"]

    result = await _submit(
        hass, flow_id, {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: advanced}
    )

    assert result.get("errors") == {"base": "connection"}
    assert _advanced_collapsed(result) is collapsed


async def test_reconfigure_flow_updates_host_and_port(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
) -> None:
    """A reachable new address is saved and the entry reloads to use it."""
    await _setup(hass, config_entry)
    coordinator = config_entry.runtime_data
    mock_get_media_switch.reset_mock()

    result = await _reconfigure(
        hass,
        config_entry,
        {CONF_IP_ADDRESS: " 10.0.0.9 ", CONF_ADVANCED: {CONF_PORT: 5001.0}},
    )

    assert result.get("type") is FlowResultType.ABORT
    assert result.get("reason") == "reconfigure_successful"
    assert config_entry.data == {
        CONF_IP_ADDRESS: "10.0.0.9",
        CONF_PORT: 5001,
        CONF_TIMEOUT: None,
        CONF_INPUT_COUNT: DETECTED,
    }
    assert isinstance(config_entry.data[CONF_PORT], int)
    assert config_entry.title == NAME

    # Reloaded: a new coordinator, whose client connects to the new address
    assert config_entry.state is config_entries.ConfigEntryState.LOADED
    assert config_entry.runtime_data is not coordinator
    # The test detects the input count, and setup reuses it
    assert mock_get_media_switch.call_args_list == [
        call("tcp://10.0.0.9:5001", input_count=None, timeout_sec=None),
        call("tcp://10.0.0.9:5001", input_count=DETECTED, timeout_sec=None),
    ]


async def test_reconfigure_flow_detects_inputs_again(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """The new address may be a different switch, so its inputs are detected."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        data={CONF_IP_ADDRESS: "10.0.0.5", CONF_PORT: 5000, CONF_INPUT_COUNT: 8},
    )
    entry.add_to_hass(hass)

    result = await _reconfigure(
        hass, entry, {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: {CONF_PORT: 5000}}
    )

    assert result.get("reason") == "reconfigure_successful"
    assert entry.data[CONF_INPUT_COUNT] == DETECTED
    mock_get_media_switch.assert_any_call(
        "tcp://10.0.0.5:5000", input_count=None, timeout_sec=None
    )


async def test_reconfigure_flow_clears_port(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
) -> None:
    """Leaving the port empty saves no port, so the default is used."""
    result = await _reconfigure(hass, config_entry, {CONF_IP_ADDRESS: "10.0.0.5"})

    assert result.get("reason") == "reconfigure_successful"
    assert config_entry.data == {
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_PORT: None,
        CONF_TIMEOUT: None,
        CONF_INPUT_COUNT: DETECTED,
    }
    mock_get_media_switch.assert_any_call(
        "tcp://10.0.0.5", input_count=None, timeout_sec=None
    )


@pytest.mark.parametrize(
    ("advanced", "expected"),
    [({CONF_TIMEOUT: 1.5}, 1.5), ({}, None)],
    ids=["changed", "emptied"],
)
async def test_reconfigure_flow_updates_timeout(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
    advanced: dict[str, float],
    expected: float | None,
) -> None:
    """A new timeout is saved and used, and an emptied one restores the default."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_TIMEOUT: 0.5}
    )
    await _setup(hass, config_entry)
    mock_get_media_switch.reset_mock()

    result = await _reconfigure(
        hass, config_entry, {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: advanced}
    )

    assert result.get("reason") == "reconfigure_successful"
    assert config_entry.data[CONF_TIMEOUT] == expected
    assert mock_get_media_switch.call_args_list == [
        call("tcp://10.0.0.5", input_count=None, timeout_sec=expected),
        call("tcp://10.0.0.5", input_count=DETECTED, timeout_sec=expected),
    ]


async def test_reconfigure_flow_keeps_options_and_entities(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Aliases, options and entity IDs survive a change of address."""
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SOURCE_ALIAS: {"1": "Desktop"}}
    )
    await _setup(hass, config_entry)
    entity_registry = er.async_get(hass)

    def entity_ids() -> set[tuple[str, str]]:
        return {
            (entity.entity_id, entity.unique_id)
            for entity in er.async_entries_for_config_entry(
                entity_registry, config_entry.entry_id
            )
        }

    before = entity_ids()
    assert before

    result = await _reconfigure(
        hass,
        config_entry,
        {CONF_IP_ADDRESS: "10.0.0.9", CONF_ADVANCED: {CONF_PORT: 5000}},
    )

    assert result.get("reason") == "reconfigure_successful"
    assert config_entry.options == {CONF_SOURCE_ALIAS: {"1": "Desktop"}}
    assert entity_ids() == before
    state = hass.states.get("media_player.tesmart")
    assert state is not None
    assert state.attributes["source"] == "Desktop"


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (ConnectionRefusedError("refused"), "connection"),
        (ValueError("bad url"), "unknown"),
    ],
    ids=["connection_error", "unknown_error"],
)
async def test_reconfigure_flow_errors(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
    side_effect: Exception,
    error: str,
) -> None:
    """A failed connection shows the error, keeps the form and saves nothing."""
    mock_get_media_switch.side_effect = side_effect
    user_input = {
        CONF_IP_ADDRESS: "10.0.0.9",
        CONF_ADVANCED: {CONF_PORT: 5001, CONF_TIMEOUT: 1.5},
    }

    result = await _reconfigure(hass, config_entry, user_input)

    assert result.get("type") is FlowResultType.FORM
    assert result.get("step_id") == "reconfigure"
    assert result.get("errors") == {"base": error}
    assert config_entry.data == {CONF_IP_ADDRESS: "10.0.0.5", CONF_PORT: 5000}

    # The form keeps what was typed, not the saved values
    assert _suggested_values(result) == user_input


async def test_reconfigure_flow_aborts_on_other_entrys_host(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
) -> None:
    """Moving to an address another entry uses aborts and changes nothing."""
    other = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        data={CONF_IP_ADDRESS: "10.0.0.6", CONF_PORT: 5000},
    )
    other.add_to_hass(hass)

    result = await _reconfigure(
        hass,
        config_entry,
        {CONF_IP_ADDRESS: " 10.0.0.6 ", CONF_ADVANCED: {CONF_PORT: 5000}},
    )

    assert result.get("type") is FlowResultType.ABORT
    assert result.get("reason") == "already_configured"
    assert config_entry.data == {CONF_IP_ADDRESS: "10.0.0.5", CONF_PORT: 5000}
    mock_get_media_switch.assert_not_called()


async def test_reconfigure_flow_same_host_new_port(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
) -> None:
    """Keeping the host does not count as a duplicate of the entry itself."""
    result = await _reconfigure(
        hass,
        config_entry,
        {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: {CONF_PORT: 5001}},
    )

    assert result.get("reason") == "reconfigure_successful"
    assert config_entry.data == {
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_PORT: 5001,
        CONF_TIMEOUT: None,
        CONF_INPUT_COUNT: DETECTED,
    }
    mock_get_media_switch.assert_any_call(
        "tcp://10.0.0.5:5001", input_count=None, timeout_sec=None
    )


@pytest.mark.parametrize("port", [5000, None])
async def test_reconfigure_flow_new_host_same_port(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    port: int | None,
) -> None:
    """Changing only the host keeps the port, whether one was saved or not."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        data={CONF_IP_ADDRESS: "10.0.0.5", CONF_PORT: port},
    )
    entry.add_to_hass(hass)
    # The form submits the prefilled port unchanged; no port means no field
    user_input: dict[str, Any] = {CONF_IP_ADDRESS: "10.0.0.9"}
    if port is not None:
        user_input[CONF_ADVANCED] = {CONF_PORT: float(port)}

    result = await _reconfigure(hass, entry, user_input)

    assert result.get("reason") == "reconfigure_successful"
    assert entry.data == {
        CONF_IP_ADDRESS: "10.0.0.9",
        CONF_PORT: port,
        CONF_TIMEOUT: None,
        CONF_INPUT_COUNT: DETECTED,
    }
    url = "tcp://10.0.0.9" if port is None else f"tcp://10.0.0.9:{port}"
    mock_get_media_switch.assert_any_call(url, input_count=None, timeout_sec=None)


@pytest.mark.parametrize(
    ("close_form", "detection_fails"),
    [(False, False), (True, False), (True, True)],
    ids=["form_open", "form_closed", "form_closed_and_detection_fails"],
)
async def test_polls_and_input_changes_wait_for_detection(  # noqa: PLR0913
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
    mock_get_media_switch: MagicMock,
    caplog: pytest.LogCaptureFixture,
    *,
    close_form: bool,
    detection_fails: bool,
) -> None:
    """Inputs that detection selects aren't shown, and it can't undo a change."""
    await _setup(hass, config_entry)
    log_entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    detecting, finish = threading.Event(), threading.Event()

    def detect(*_args: object, input_count: int | None, **_kwargs: object) -> Any:
        if input_count is None:
            original = fake_switch.selected_source
            fake_switch.change_source_at_device(DETECTED)
            detecting.set()
            finish.wait(timeout=5)
            fake_switch.change_source_at_device(original)
            if detection_fails:
                raise ConnectionRefusedError
        return DEFAULT

    mock_get_media_switch.side_effect = detect
    result: Any = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_IP_ADDRESS: "10.0.0.5", CONF_ADVANCED: {CONF_PORT: 5000}},
    )
    assert await hass.async_add_executor_job(detecting.wait, 5)
    if close_form:
        hass.config_entries.flow.async_abort(result["flow_id"])

    poll = hass.async_create_task(config_entry.runtime_data.async_refresh())
    change = hass.async_create_task(
        hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_SELECT_SOURCE,
            {ATTR_ENTITY_ID: "media_player.tesmart", ATTR_INPUT_SOURCE: "3"},
            blocking=True,
        )
    )
    await asyncio.sleep(0.05)
    waiting = not poll.done() and not change.done()
    finish.set()
    assert waiting

    await asyncio.gather(poll, change)
    await hass.async_block_till_done()
    if not close_form:
        result = await hass.config_entries.flow.async_configure(result["flow_id"])
        await hass.async_block_till_done()
        assert result["reason"] == "reconfigure_successful"

    assert fake_switch.selected_source == 3  # noqa: PLR2004
    state = hass.states.get("media_player.tesmart")
    assert state is not None
    assert state.attributes[ATTR_INPUT_SOURCE] == "3"
    assert [entry.data["message"] for entry in log_entries] == ["Source → 3"]
    gc.collect()  # An unhandled error is only logged once its future is freed
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]
