"""Shared fixtures for TESmart integration tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.const import CONF_IP_ADDRESS, CONF_NAME, CONF_PORT
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tesmart.const import DOMAIN

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load the custom integration."""
    return


class FakeMediaSwitch:
    """Stand-in for `teeheesmart.MediaSwitch` that records every command."""

    def __init__(self, input_count: int = 4) -> None:
        """Initialize the fake device."""
        self.input_count = input_count
        self.output_count = 1
        self.selected_source = 1
        self.offline = False
        self.calls: list[tuple[str, object]] = []

    def _io(self) -> None:
        if self.offline:
            raise ConnectionRefusedError("Connection refused")

    def update(self) -> None:
        """Query the selected input."""
        self._io()

    def select_source(self, source: int) -> None:
        """Select an input."""
        self._io()
        self.calls.append(("select_source", source))
        self.selected_source = source

    def set_buzzer_muting(self, mute_buzzer: bool) -> None:
        """Mute or unmute the buzzer."""
        self._io()
        self.calls.append(("set_buzzer_muting", mute_buzzer))

    def set_led_timeout_seconds(self, seconds: int) -> None:
        """Set the LED timeout."""
        self._io()
        self.calls.append(("set_led_timeout_seconds", seconds))

    def set_auto_input_detection(self, enabled: bool) -> None:
        """Enable or disable input auto-detection."""
        self._io()
        self.calls.append(("set_auto_input_detection", enabled))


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
def config_entry(hass) -> MockConfigEntry:
    """Return a config entry for a switch at 10.0.0.5."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Desk KVM",
        data={CONF_NAME: "Desk KVM", CONF_IP_ADDRESS: "10.0.0.5", CONF_PORT: 5000},
    )
    entry.add_to_hass(hass)
    return entry
