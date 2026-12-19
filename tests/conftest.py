"""Shared fixtures for TESmart integration tests."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, override
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.const import CONF_IP_ADDRESS, CONF_NAME, CONF_PORT
from pytest_homeassistant.common import MockConfigEntry
from teeheesmart.media_switch import MediaSwitch

from custom_components.tesmart.const import DOMAIN

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant


@dataclass
class FakeMediaSwitch(MediaSwitch):
    """Stand-in for `teeheesmart.MediaSwitch` that records every command."""

    input_count: int = 4
    output_count: int = 1
    selected_source: int = 1
    offline: bool = False

    def __init__(self) -> None:
        """Initialize the fake switch."""
        self.calls: list[tuple[str, object]] = []

    def select_source(self, source: int) -> None:
        """Select an input."""
        self._io()
        self.calls.append(("select_source", source))
        self.selected_source = source

    @override
    def set_buzzer_muting(self, mute_buzzer: bool) -> None:
        """Mute or unmute the buzzer."""
        self._io()
        self.calls.append(("set_buzzer_muting", mute_buzzer))

    def set_led_timeout_seconds(self, seconds: int) -> None:
        """Set the LED timeout."""
        self._io()
        self.calls.append(("set_led_timeout_seconds", seconds))

    @override
    def set_auto_input_detection(self, enabled: bool) -> None:
        """Enable or disable input auto-detection."""
        self._io()
        self.calls.append(("set_auto_input_detection", enabled))

    def update(self) -> None:
        """Refresh device state."""
        self._io()

    def _io(self) -> None:
        if self.offline:
            raise ConnectionRefusedError


@pytest.fixture
def fake_switch() -> FakeMediaSwitch:
    """Return a fake four-input switch."""
    return FakeMediaSwitch()


@pytest.fixture
def mock_get_media_switch(fake_switch: FakeMediaSwitch) -> Generator[MagicMock]:
    """Patch device construction to return the fake switch."""
    with patch(
        "custom_components.tesmart.api.get_media_switch", return_value=fake_switch
    ) as mock:
        yield mock


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry for a switch at 10.0.0.5, renamed by the user."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Desk KVM",
        data={CONF_IP_ADDRESS: "10.0.0.5", CONF_PORT: 5000},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def legacy_config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return an entry created before the name was removed from the config flow."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Desk KVM",
        data={CONF_NAME: "Desk KVM", CONF_IP_ADDRESS: "10.0.0.5", CONF_PORT: 5000},
    )
    entry.add_to_hass(hass)
    return entry
