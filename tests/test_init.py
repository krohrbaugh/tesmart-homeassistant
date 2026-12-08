"""Tests for setup, unload and the media player."""
from __future__ import annotations

from homeassistant.components.media_player import (
    ATTR_INPUT_SOURCE,
    DOMAIN as MEDIA_PLAYER_DOMAIN,
    SERVICE_SELECT_SOURCE,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_ON, STATE_UNAVAILABLE

from custom_components.tesmart.const import DOMAIN

ENTITY_ID = "media_player.desk_kvm"


async def test_setup_and_unload(hass, config_entry, mock_get_media_switch):
    """The entry loads, exposes the media player and unloads cleanly."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_ON
    assert state.attributes["source"] == "1"
    assert state.attributes["source_list"] == ["1", "2", "3", "4"]

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_retries_when_offline(hass, config_entry, mock_get_media_switch):
    """An unreachable device puts the entry into setup retry."""
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_select_source(hass, config_entry, fake_switch, mock_get_media_switch):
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
    assert hass.states.get(ENTITY_ID).attributes["source"] == "3"


async def test_device_is_reused_after_errors(
    hass, config_entry, fake_switch, mock_get_media_switch
):
    """A failed poll must not rebuild the device.

    Rebuilding re-runs teeheesmart's input detection, which switches through
    every input on the real device.
    """
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]

    fake_switch.offline = True
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE

    fake_switch.offline = False
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    mock_get_media_switch.assert_called_once()
