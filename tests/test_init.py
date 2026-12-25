"""Tests for setup, unload and recovery after going offline."""

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    CONF_IP_ADDRESS,
    CONF_PORT,
    STATE_ON,
    STATE_UNAVAILABLE,
    Platform,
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


def _register_settings_switches(
    hass: HomeAssistant, entry: MockConfigEntry
) -> tuple[str, str]:
    """
    Register the switch entities as versions before v1.0 did.

    Returns the entity IDs for auto input detection and the buzzer, which are
    renamed to check that entities are found by their unique ID.
    """
    entity_registry = er.async_get(hass)
    auto_detect, buzzer = (
        entity_registry.async_get_or_create(
            Platform.SWITCH,
            DOMAIN,
            f"{entry.entry_id}_{key}",
            suggested_object_id=f"renamed_{key}",
            config_entry=entry,
        ).entity_id
        for key in ("auto_input_detection", "buzzer_enabled")
    )
    return auto_detect, buzzer


async def test_migration_removes_auto_input_detection_entity(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Updating removes the old entity, and leaves the buzzer entity alone."""
    auto_detect, buzzer = _register_settings_switches(hass, config_entry)

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert (config_entry.version, config_entry.minor_version) == (1, 2)
    assert er.async_get(hass).async_get(auto_detect) is None
    assert hass.states.get(auto_detect) is None
    assert er.async_get(hass).async_get(buzzer) is not None
    assert hass.states.get(buzzer) is not None


async def test_migration_removes_auto_input_detection_entity_when_offline(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_get_media_switch: MagicMock,
) -> None:
    """The old entity is removed even if the device can't be reached."""
    auto_detect, buzzer = _register_settings_switches(hass, config_entry)
    mock_get_media_switch.side_effect = ConnectionRefusedError("refused")

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert er.async_get(hass).async_get(auto_detect) is None
    assert er.async_get(hass).async_get(buzzer) is not None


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


def _entry_with_input_count(hass: HomeAssistant, input_count: int) -> MockConfigEntry:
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
        "tcp://10.0.0.5:5000", input_count=DETECTED, timeout_sec=None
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
        "tcp://10.0.0.5:5000", input_count=None, timeout_sec=None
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
        "tcp://10.0.0.5:5000", input_count=DETECTED, timeout_sec=None
    )


async def test_setup_replaces_invalid_saved_input_count(
    hass: HomeAssistant, mock_get_media_switch: MagicMock
) -> None:
    """A saved count that the client ignores is detected again and replaced."""
    entry = _entry_with_input_count(hass, 17)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    mock_get_media_switch.assert_called_once_with(
        "tcp://10.0.0.5:5000", input_count=None, timeout_sec=None
    )
    assert entry.data[CONF_INPUT_COUNT] == DETECTED
