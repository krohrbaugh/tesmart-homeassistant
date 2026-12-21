"""Tests for setup, unload and the media player."""

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.components.media_player.const import (
    ATTR_INPUT_SOURCE,
    SERVICE_SELECT_SOURCE,
)
from homeassistant.components.media_player.const import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_IP_ADDRESS,
    CONF_PORT,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.tesmart.const import (
    CONF_INPUT_COUNT,
    CONF_SCAN_INTERVAL_DEFAULT_SEC,
    DOMAIN,
    NAME,
)

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant

    from .conftest import FakeMediaSwitch


ENTITY_ID = "media_player.tesmart"
DETECTED = 4  # Inputs on the fake switch

pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


async def test_setup_and_unload(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """The entry loads, exposes the media player and unloads cleanly."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state == ConfigEntryState.LOADED
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == STATE_ON
    assert state.attributes["source"] == "1"
    assert state.attributes["source_list"] == ["1", "2", "3", "4"]

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state == ConfigEntryState.NOT_LOADED


async def test_legacy_entry_with_stored_name_loads(
    hass: HomeAssistant, legacy_config_entry: MockConfigEntry
) -> None:
    """An entry created with a name in its data loads without a migration."""
    assert await hass.config_entries.async_setup(legacy_config_entry.entry_id)
    await hass.async_block_till_done()

    assert legacy_config_entry.state is ConfigEntryState.LOADED
    state = hass.states.get("media_player.desk_kvm")
    assert state is not None
    assert state.state == STATE_ON

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, legacy_config_entry.entry_id), legacy_config_entry.entry_id
    )
    assert device is not None
    assert device.name == "Desk KVM"


async def test_setup_retries_when_offline(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
) -> None:
    """An unreachable device puts the entry into setup retry."""
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_select_source(
    hass: HomeAssistant, config_entry: MockConfigEntry, fake_switch: FakeMediaSwitch
) -> None:
    """Selecting a source sends it to the device and updates the state."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        MEDIA_PLAYER_DOMAIN,
        SERVICE_SELECT_SOURCE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_INPUT_SOURCE: "3"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert ("select_source", 3) in fake_switch.calls
    entity_state = hass.states.get(ENTITY_ID)
    assert entity_state is not None
    assert entity_state.attributes["source"] == "3"


@pytest.mark.usefixtures("fake_switch")
async def test_back_to_back_source_changes(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """Each change shows right away, even inside the refresh debounce window."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    for source in ("3", "2"):
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_SELECT_SOURCE,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_INPUT_SOURCE: source},
            blocking=True,
        )
        await hass.async_block_till_done()

        entity_state = hass.states.get(ENTITY_ID)
        assert entity_state is not None
        assert entity_state.attributes["source"] == source


async def _advance_to_next_poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(
        hass, dt_util.utcnow() + timedelta(seconds=CONF_SCAN_INTERVAL_DEFAULT_SEC)
    )
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_device_recovers_after_going_offline(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
    mock_get_media_switch: MagicMock,
) -> None:
    """Entities go unavailable while the device is offline, then catch up."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_ids = {
        entity.entity_id
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), config_entry.entry_id
        )
    }
    assert ENTITY_ID in entity_ids
    assert len(entity_ids) > 1
    entity_state = hass.states.get(ENTITY_ID)
    assert entity_state is not None
    assert entity_state.attributes["source"] == "1"

    fake_switch.offline = True
    await _advance_to_next_poll(hass)

    assert config_entry.state is ConfigEntryState.LOADED
    for entity_id in entity_ids:
        entity_state = hass.states.get(entity_id)
        assert entity_state is not None
        assert entity_state.state == STATE_UNAVAILABLE

    fake_switch.change_source_at_device(3)
    fake_switch.offline = False
    await _advance_to_next_poll(hass)

    assert config_entry.state is ConfigEntryState.LOADED
    for entity_id in entity_ids:
        entity_state = hass.states.get(entity_id)
        assert entity_state is not None
        assert entity_state.state != STATE_UNAVAILABLE
    entity_state = hass.states.get(ENTITY_ID)
    assert entity_state is not None
    assert entity_state.state == STATE_ON
    assert entity_state.attributes["source"] == "3"

    # Input detection only runs when the device is built, so it did not run again
    mock_get_media_switch.assert_called_once()


def _entry_with_input_count(
    hass: HomeAssistant, input_count: object
) -> MockConfigEntry:
    """Add an entry whose data has the given saved input count."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        data={
            CONF_IP_ADDRESS: "10.0.0.5",
            CONF_PORT: 5000,
            CONF_INPUT_COUNT: input_count,
        },
    )
    entry.add_to_hass(hass)
    return entry


async def test_setup_skips_detection_with_saved_input_count(
    hass: HomeAssistant, mock_get_media_switch: MagicMock
) -> None:
    """A saved input count is passed to the device, so detection is skipped."""
    entry = _entry_with_input_count(hass, DETECTED)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mock_get_media_switch.assert_called_once_with(
        "tcp://10.0.0.5:5000", input_count=DETECTED
    )
    assert entry.data[CONF_INPUT_COUNT] == DETECTED


async def test_setup_saves_input_count_for_older_entries(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
) -> None:
    """An entry without a saved count detects it once, then saves it."""
    assert CONF_INPUT_COUNT not in config_entry.data

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data

    mock_get_media_switch.assert_called_once_with(
        "tcp://10.0.0.5:5000", input_count=None
    )
    assert config_entry.data[CONF_INPUT_COUNT] == DETECTED
    # Saving the count does not reload the entry
    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.runtime_data is coordinator

    # The next setup reuses the saved count
    mock_get_media_switch.reset_mock()
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    mock_get_media_switch.assert_called_once_with(
        "tcp://10.0.0.5:5000", input_count=DETECTED
    )


@pytest.mark.parametrize("input_count", [0, 17, -1, "4", True])
async def test_setup_detects_when_saved_input_count_is_invalid(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
    input_count: object,
) -> None:
    """A saved count outside 1-16 is ignored, detected again and replaced."""
    entry = _entry_with_input_count(hass, input_count)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    mock_get_media_switch.assert_called_once_with(
        "tcp://10.0.0.5:5000", input_count=None
    )
    assert entry.data[CONF_INPUT_COUNT] == DETECTED
