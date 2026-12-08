"""DataUpdateCoordinator for TESmart integration."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import (
    TesmartApiState,
    TesmartApiClient,
    TesmartApiClientError,
)
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN, LOGGER


# https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
class TesmartDataUpdateCoordinator(DataUpdateCoordinator[TesmartApiState]):
    """Class to manage fetching data from devices."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        client: TesmartApiClient,
    ) -> None:
        """Initialize."""
        self.client = client
        super().__init__(
            hass=hass,
            logger=LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            # The switch never pushes changes made with its front panel or
            # hotkeys, so this interval is how quickly HA notices them.
            update_interval=timedelta(
                seconds=config_entry.options.get(
                    CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                )
            ),
        )

    async def _async_update_data(self) -> TesmartApiState:
        """Update device state."""
        try:
            return await self.hass.async_add_executor_job(self._get_data)
        except TesmartApiClientError as exception:
            raise UpdateFailed(exception) from exception

    # Synchronous; invoke via `hass.async_add_executor_job`
    def _get_data(self) -> TesmartApiState:
        self.client.refresh_state()
        return self.client.state
