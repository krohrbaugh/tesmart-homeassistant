"""Tests for setup, unload and the media player."""

from typing import TYPE_CHECKING

import pytest
from homeassistant.components.media_player.const import (
    ATTR_INPUT_SOURCE,
    SERVICE_SELECT_SOURCE,
)
from homeassistant.components.media_player.const import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_ON, STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr

from custom_components.tesmart.const import DOMAIN

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry

    from .conftest import FakeMediaSwitch


ENTITY_ID = "media_player.tesmart"

pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


async def test_setup_and_unload(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """The entry loads, exposes the media player and unloads cleanly."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == STATE_ON
    assert state.attributes["source"] == "1"
    assert state.attributes["source_list"] == ["1", "2", "3", "4"]

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    # The state changes during the unload above, which Pyrefly can't see
    assert config_entry.state is ConfigEntryState.NOT_LOADED  # pyrefly: ignore[unnecessary-comparison]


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


async def test_device_is_reused_after_errors(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
    mock_get_media_switch: MagicMock,
) -> None:
    """A failed poll should not rebuild the device."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data

    fake_switch.offline = True
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    entity_state = hass.states.get(ENTITY_ID)
    assert entity_state is not None
    assert entity_state.state == STATE_UNAVAILABLE

    fake_switch.offline = False
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    entity_state = hass.states.get(ENTITY_ID)
    assert entity_state is not None
    assert entity_state.state == STATE_ON

    mock_get_media_switch.assert_called_once()
