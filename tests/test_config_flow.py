"""Tests for the TESmart config flow."""

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_IP_ADDRESS, CONF_NAME, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType

from custom_components.tesmart.const import DOMAIN

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant


USER_INPUT = {CONF_NAME: "Desk KVM", CONF_IP_ADDRESS: " 10.0.0.5 ", CONF_PORT: 5000.0}

pytestmark = pytest.mark.usefixtures(
    "enable_custom_integrations", "mock_get_media_switch"
)


async def test_user_flow_creates_entry(
    hass: HomeAssistant,
    mock_get_media_switch: MagicMock,
) -> None:
    """A reachable device creates an entry with a cleaned host and integer port."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result.get("type") == FlowResultType.FORM

    with patch("custom_components.tesmart.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result.get("type") == FlowResultType.CREATE_ENTRY
    assert result.get("title") == "Desk KVM"

    result_data = result.get("data")
    assert result_data is not None
    assert result_data == {
        CONF_NAME: "Desk KVM",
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
