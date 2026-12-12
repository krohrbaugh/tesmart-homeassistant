"""Tests for the TESmart config flow."""
from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.const import CONF_IP_ADDRESS, CONF_NAME, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType

from custom_components.tesmart.const import DOMAIN

USER_INPUT = {
    CONF_NAME: "Desk KVM",
    CONF_IP_ADDRESS: " 10.0.0.5 ",
    CONF_PORT: 5000.0
}


async def test_user_flow_creates_entry(hass, mock_get_media_switch):
    """A reachable device creates an entry with a cleaned host and integer port."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    with patch("custom_components.tesmart.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Desk KVM"
    assert result["data"] == {
        CONF_NAME: "Desk KVM",
        CONF_IP_ADDRESS: "10.0.0.5",
        CONF_PORT: 5000,
    }
    assert isinstance(result["data"][CONF_PORT], int)
    mock_get_media_switch.assert_called_once_with("tcp://10.0.0.5:5000")


async def test_user_flow_connection_error(hass, mock_get_media_switch):
    """An unreachable device shows the connection error and keeps the form."""
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "connection"}


async def test_user_flow_unreachable_host(hass, mock_get_media_switch):
    """Any OS-level network error, not just a refusal, is a connection error."""
    mock_get_media_switch.side_effect = OSError(113, "No route to host")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["errors"] == {"base": "connection"}


async def test_user_flow_unknown_error(hass, mock_get_media_switch):
    """Unexpected errors map to the unknown error."""
    mock_get_media_switch.side_effect = ValueError("bad url")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["errors"] == {"base": "unknown"}


async def test_user_flow_aborts_on_duplicate_host(
    hass, config_entry, mock_get_media_switch
):
    """Adding a host that is already configured aborts without touching it."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    mock_get_media_switch.assert_not_called()
