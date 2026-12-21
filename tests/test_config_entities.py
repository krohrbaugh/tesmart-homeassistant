"""Tests for the buzzer, auto-detect and LED timeout entities."""

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.components.select import (
    ATTR_OPTION,
    SERVICE_SELECT_OPTION,
)
from homeassistant.components.select.const import DOMAIN as SELECT_DOMAIN
from homeassistant.components.switch.const import DOMAIN as SWITCH_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_ASSUMED_STATE,
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import restore_state
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    async_fire_time_changed,
    async_mock_load_restore_state_from_storage,
    mock_restore_cache,
)

from custom_components.tesmart.const import CONF_SCAN_INTERVAL_DEFAULT_SEC

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry

    from .conftest import FakeMediaSwitch


BUZZER = "switch.tesmart_buzzer_enabled"
AUTO_DETECT = "switch.tesmart_auto_input_detection"
LED_TIMEOUT = "select.tesmart_led_timeout"

pytestmark = pytest.mark.usefixtures("mock_get_media_switch")


async def _setup(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_initial_state_is_unknown_and_assumed(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """With nothing sent yet, the state is unknown rather than a guess."""
    await _setup(hass, config_entry)

    for entity_id in (BUZZER, AUTO_DETECT, LED_TIMEOUT):
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNKNOWN
        assert state.attributes[ATTR_ASSUMED_STATE] is True


async def test_switches_send_and_report(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """Switches send the right command and report the value sent."""
    await _setup(hass, config_entry)

    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: BUZZER}, blocking=True
    )
    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: AUTO_DETECT}, blocking=True
    )

    assert ("set_buzzer_muting", True) in fake_switch.calls
    assert ("set_auto_input_detection", True) in fake_switch.calls

    buzzer_state = hass.states.get(BUZZER)
    assert buzzer_state is not None
    assert buzzer_state.state == STATE_OFF

    auto_detect_state = hass.states.get(AUTO_DETECT)
    assert auto_detect_state is not None
    assert auto_detect_state.state == STATE_ON


async def test_select_sends_and_reports(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """The LED timeout select sends seconds and reports the chosen option."""
    await _setup(hass, config_entry)

    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: LED_TIMEOUT, ATTR_OPTION: "10s"},
        blocking=True,
    )

    assert ("set_led_timeout_seconds", 10) in fake_switch.calls
    led_timeout_state = hass.states.get(LED_TIMEOUT)
    assert led_timeout_state is not None
    assert led_timeout_state.state == "10s"


@pytest.mark.usefixtures("fake_switch")
async def test_state_saved_by_earlier_version_is_restored(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """A value saved only as the entity's state is restored after upgrading."""
    mock_restore_cache(
        hass,
        (
            State(BUZZER, STATE_OFF),
            State(AUTO_DETECT, STATE_ON),
            State(LED_TIMEOUT, "30s"),
        ),
    )
    await _setup(hass, config_entry)

    buzzer_state = hass.states.get(BUZZER)
    assert buzzer_state is not None
    assert buzzer_state.state == STATE_OFF
    auto_detect_state = hass.states.get(AUTO_DETECT)
    assert auto_detect_state is not None
    assert auto_detect_state.state == STATE_ON
    led_timeout_state = hass.states.get(LED_TIMEOUT)
    assert led_timeout_state is not None
    assert led_timeout_state.state == "30s"


async def _send_assumed_state_values(hass: HomeAssistant) -> None:
    """
    Send a value to each assumed-state entity.

    The device can't report these settings, so sending a value is the only way
    to give the entities a known state to keep. These match the values that
    tests expect to be restored.
    """
    for domain, service, data in (
        (SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: BUZZER}),
        (SWITCH_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: AUTO_DETECT}),
        (
            SELECT_DOMAIN,
            SERVICE_SELECT_OPTION,
            {ATTR_ENTITY_ID: LED_TIMEOUT, ATTR_OPTION: "10s"},
        ),
    ):
        await hass.services.async_call(domain, service, data, blocking=True)


async def _advance_to_next_poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(
        hass, dt_util.utcnow() + timedelta(seconds=CONF_SCAN_INTERVAL_DEFAULT_SEC)
    )
    await hass.async_block_till_done(wait_background_tasks=True)


async def _go_offline(
    hass: HomeAssistant, fake_switch: FakeMediaSwitch, *, wait_for_poll: bool = True
) -> None:
    """
    Take the device offline, and wait for its entities to become unavailable.

    Without waiting for a poll, Home Assistant hasn't noticed yet, so it still
    sends commands to the device.
    """
    fake_switch.offline = True
    if wait_for_poll:
        await _advance_to_next_poll(hass)
        _assert_assumed_states(
            hass,
            buzzer=STATE_UNAVAILABLE,
            auto_detect=STATE_UNAVAILABLE,
            led_timeout=STATE_UNAVAILABLE,
        )


async def _go_online(hass: HomeAssistant, fake_switch: FakeMediaSwitch) -> None:
    """Bring the device back online, and wait for a poll or setup retry."""
    fake_switch.offline = False
    await _advance_to_next_poll(hass)


def _assert_assumed_states(
    hass: HomeAssistant, *, buzzer: str, auto_detect: str, led_timeout: str
) -> None:
    for entity_id, expected in (
        (BUZZER, buzzer),
        (AUTO_DETECT, auto_detect),
        (LED_TIMEOUT, led_timeout),
    ):
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == expected


async def test_values_survive_reload_while_offline(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """Reloading while the device is offline keeps the last values sent."""
    await _setup(hass, config_entry)
    await _send_assumed_state_values(hass)
    await _go_offline(hass, fake_switch)

    # Setup fails while the device is offline, so the entities aren't added
    assert not await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    await _go_online(hass, fake_switch)
    assert config_entry.state is ConfigEntryState.LOADED

    _assert_assumed_states(
        hass, buzzer=STATE_ON, auto_detect=STATE_OFF, led_timeout="10s"
    )


async def test_values_survive_restart_while_offline(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """Restarting while the device is offline keeps the last values sent."""
    await _setup(hass, config_entry)
    await _send_assumed_state_values(hass)
    await _go_offline(hass, fake_switch)

    # Save to storage as on shutdown, then load only what was saved
    await restore_state.async_get(hass).async_dump_states()
    assert restore_state.STORAGE_KEY in hass_storage
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await async_mock_load_restore_state_from_storage(hass)

    await _go_online(hass, fake_switch)
    await _setup(hass, config_entry)

    _assert_assumed_states(
        hass, buzzer=STATE_ON, auto_detect=STATE_OFF, led_timeout="10s"
    )


async def test_unset_values_stay_unknown_after_reload_while_offline(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """Settings that were never sent are still unknown, not unavailable."""
    await _setup(hass, config_entry)
    await _go_offline(hass, fake_switch)

    # Reload before the device is back, while the entities are unavailable
    assert not await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    await _go_online(hass, fake_switch)
    assert config_entry.state is ConfigEntryState.LOADED

    _assert_assumed_states(
        hass,
        buzzer=STATE_UNKNOWN,
        auto_detect=STATE_UNKNOWN,
        led_timeout=STATE_UNKNOWN,
    )


async def test_device_error_raises_and_keeps_state(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """A failed command raises HomeAssistantError and leaves the state alone."""
    await _setup(hass, config_entry)
    await _go_offline(hass, fake_switch, wait_for_poll=False)

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: BUZZER}, blocking=True
        )

    buzzer_state = hass.states.get(BUZZER)
    assert buzzer_state is not None
    assert buzzer_state.state == STATE_UNKNOWN
