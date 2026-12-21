"""Shared fixtures for TESmart integration tests."""

from typing import TYPE_CHECKING, override
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.const import CONF_IP_ADDRESS, CONF_NAME, CONF_PORT
from pytest_homeassistant.common import MockConfigEntry
from teeheesmart.media_switch import MediaSwitch

from custom_components.tesmart.const import DOMAIN, NAME

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant


class FakeMediaSwitch(MediaSwitch):
    """Stand-in for `teeheesmart.MediaSwitch` that records every command."""

    def __init__(self) -> None:
        """Initialize the fake switch."""
        self.calls: list[tuple[str, object]] = []
        self.offline = False
        self._selected_source = 1

    @property
    @override
    def input_count(self) -> int:
        """Number of inputs."""
        return 4

    @property
    @override
    def output_count(self) -> int:
        """Number of outputs."""
        return 1

    @property
    @override
    def selected_source(self) -> int:
        """Selected input."""
        return self._selected_source

    def change_source_at_device(self, source: int) -> None:
        """Change the input as if from the switch's own buttons or remote."""
        self._selected_source = source

    @override
    def select_source(self, input: int) -> None:
        """Select an input."""
        self._io()
        self.calls.append(("select_source", input))
        self._selected_source = input

    @override
    def set_buzzer_muting(self, mute_buzzer: bool) -> None:
        """Mute or unmute the buzzer."""
        self._io()
        self.calls.append(("set_buzzer_muting", mute_buzzer))

    @override
    def set_led_timeout_seconds(self, led_timeout_seconds: int) -> None:
        """Set the LED timeout."""
        self._io()
        self.calls.append(("set_led_timeout_seconds", led_timeout_seconds))

    @override
    def set_auto_input_detection(self, enable_auto_input_detection: bool) -> None:
        """Enable or disable input auto-detection."""
        self._io()
        self.calls.append(("set_auto_input_detection", enable_auto_input_detection))

    @override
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
    """Return a config entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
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
