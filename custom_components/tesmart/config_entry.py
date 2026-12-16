"""ConfigEntry type information."""

from homeassistant.config_entries import ConfigEntry

from .coordinator import TesmartDataUpdateCoordinator

type TesmartConfigEntry = ConfigEntry[TesmartDataUpdateCoordinator]
