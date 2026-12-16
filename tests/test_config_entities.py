"""Tests for the buzzer, auto-detect and LED timeout entities."""

from typing import TYPE_CHECKING

import pytest
from homeassistant.components.select import (
    ATTR_OPTION,
    SERVICE_SELECT_OPTION,
)
from homeassistant.components.select.const import DOMAIN as SELECT_DOMAIN
from homeassistant.components.switch.const import DOMAIN as SWITCH_DOMAIN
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

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from .conftest import FakeMediaSwitch


BUZZER = "switch.desk_kvm_buzzer_enabled"
AUTO_DETECT = "switch.desk_kvm_auto_input_detection"
LED_TIMEOUT = "select.desk_kvm_led_timeout"

pytestmark = pytest.mark.usefixtures(
    "enable_custom_integrations", "mock_get_media_switch"
)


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
async def test_state_is_restored(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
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

    buzzer_state = hass.states.get(BUZZER)
    assert buzzer_state is not None
    assert buzzer_state.state == STATE_OFF
    auto_detect_state = hass.states.get(AUTO_DETECT)
    assert auto_detect_state is not None
    assert auto_detect_state.state == STATE_ON
    led_timeout_state = hass.states.get(LED_TIMEOUT)
    assert led_timeout_state is not None
    assert led_timeout_state.state == "30s"


async def test_device_error_raises_and_keeps_state(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_switch: FakeMediaSwitch,
) -> None:
    """A failed command raises HomeAssistantError and leaves the state alone."""
    await _setup(hass, config_entry)
    fake_switch.offline = True

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: BUZZER}, blocking=True
        )

    buzzer_state = hass.states.get(BUZZER)
    assert buzzer_state is not None
    assert buzzer_state.state == STATE_UNKNOWN
