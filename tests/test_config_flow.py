"""Tests for the TESmart config flow."""

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.tesmart.const import DOMAIN

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant


USER_INPUT = {CONF_IP_ADDRESS: " 10.0.0.5 ", CONF_PORT: 5000.0}

pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


async def test_user_flow_creates_entry(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """A reachable device creates a `TESmart` entry with only host and port."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result.get("type") == FlowResultType.FORM
    data_schema = result.get("data_schema")
    assert data_schema is not None
    assert {str(key) for key in data_schema.schema} == {CONF_IP_ADDRESS, CONF_PORT}

    with patch("custom_components.tesmart.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result.get("type") == FlowResultType.CREATE_ENTRY
    assert result.get("title") == "TESmart"

    result_data = result.get("data")
    assert result_data is not None
    assert result_data == {
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_PORT: 5000,
    }
    result_port = result_data.get(CONF_PORT)
    assert isinstance(result_port, int)

    mock_get_media_switch.assert_called_once_with("tcp://10.0.0.5:5000")


async def test_user_flow_connection_error(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """An unreachable device shows the connection error and keeps the form."""
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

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
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result.get("errors") == {"base": "connection"}


async def test_user_flow_unknown_error(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """Unexpected errors map to the unknown error."""
    mock_get_media_switch.side_effect = ValueError("bad url")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result.get("errors") == {"base": "unknown"}


@pytest.mark.usefixtures("config_entry")
async def test_user_flow_aborts_on_duplicate_host(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """Adding a host that is already configured aborts without touching it."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result.get("type") is FlowResultType.ABORT
    assert result.get("reason") == "already_configured"

    mock_get_media_switch.assert_not_called()


async def test_new_entry_device_named_after_entry_title(
    hass: HomeAssistant,
) -> None:
    """A new entry's device is registered with the entry title as its name."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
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
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_IP_ADDRESS: host}
        )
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
