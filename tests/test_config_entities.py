"""Tests for the buzzer, auto-detect and LED timeout entities."""

from __future__ import annotations

import pytest
from homeassistant.components.select import (
    ATTR_OPTION,
    DOMAIN as SELECT_DOMAIN,
    SERVICE_SELECT_OPTION,
)
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ASSUMED_STATE,
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNKNOWN,
)
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import mock_restore_cache

BUZZER = "switch.desk_kvm_buzzer_enabled"
AUTO_DETECT = "switch.desk_kvm_auto_input_detection"
LED_TIMEOUT = "select.desk_kvm_led_timeout"


async def _setup(hass, config_entry):
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_initial_state_is_unknown_and_assumed(
    hass, config_entry, mock_get_media_switch
):
    """With nothing sent yet, the state is unknown rather than a guess."""
    await _setup(hass, config_entry)

    for entity_id in (BUZZER, AUTO_DETECT, LED_TIMEOUT):
        state = hass.states.get(entity_id)
        assert state.state == STATE_UNKNOWN
        assert state.attributes[ATTR_ASSUMED_STATE] is True


async def test_switches_send_and_report(
    hass, config_entry, fake_switch, mock_get_media_switch
):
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
    assert hass.states.get(BUZZER).state == STATE_OFF
    assert hass.states.get(AUTO_DETECT).state == STATE_ON


async def test_select_sends_and_reports(
    hass, config_entry, fake_switch, mock_get_media_switch
):
    """The LED timeout select sends seconds and reports the chosen option."""
    await _setup(hass, config_entry)

    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: LED_TIMEOUT, ATTR_OPTION: "10s"},
        blocking=True,
    )

    assert ("set_led_timeout_seconds", 10) in fake_switch.calls
    assert hass.states.get(LED_TIMEOUT).state == "10s"


async def test_state_is_restored(hass, config_entry, mock_get_media_switch):
    """The last value sent survives a restart."""
    mock_restore_cache(
        hass,
        (
            State(BUZZER, STATE_OFF),
            State(AUTO_DETECT, STATE_ON),
            State(LED_TIMEOUT, "30s"),
        ),
    )
    await _setup(hass, config_entry)

    assert hass.states.get(BUZZER).state == STATE_OFF
    assert hass.states.get(AUTO_DETECT).state == STATE_ON
    assert hass.states.get(LED_TIMEOUT).state == "30s"


async def test_device_error_raises_and_keeps_state(
    hass, config_entry, fake_switch, mock_get_media_switch
):
    """A failed command raises HomeAssistantError and leaves the state alone."""
    await _setup(hass, config_entry)
    fake_switch.offline = True

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: BUZZER}, blocking=True
        )

    assert hass.states.get(BUZZER).state == STATE_UNKNOWN
