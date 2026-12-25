"""DataUpdateCoordinator for TESmart integration."""

import asyncio
from datetime import timedelta
from typing import TYPE_CHECKING, override

from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import (
    TesmartApiClient,
    TesmartApiClientError,
    TesmartApiState,
)
from .const import CONF_SCAN_INTERVAL_DEFAULT_SEC, DOMAIN, LOGGER

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant


# https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
class TesmartDataUpdateCoordinator(DataUpdateCoordinator[TesmartApiState]):
    """Class to manage fetching data from devices."""

    # Home Assistant pattern: narrows the base class's `ConfigEntry | None`
    config_entry: ConfigEntry  # pyrefly: ignore[bad-override-mutable-attribute]

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        client: TesmartApiClient,
    ) -> None:
        """Initialize."""
        self.client = client
        # Held while polling, changing input or detecting inputs, so that a poll
        # can't bring back the old input or show one that detection selected
        self.source_lock = asyncio.Lock()
        super().__init__(
            hass=hass,
            logger=LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=config_entry.options.get(
                    CONF_SCAN_INTERVAL, CONF_SCAN_INTERVAL_DEFAULT_SEC
                )
            ),
        )

    @override
    async def _async_update_data(self) -> TesmartApiState:
        """Update device state."""
        try:
            async with self.source_lock:
                return await self.hass.async_add_executor_job(self._get_data)
        except TesmartApiClientError as exception:
            raise UpdateFailed(exception) from exception

    async def async_run_exclusively[T](self, job: Callable[[], T]) -> T:
        """
        Run a blocking job, while polls and input changes wait.

        If this is cancelled after the job has started, they still wait for it.
        """
        # Not `async with`, which would release the lock when this is cancelled,
        # while the job is still running
        await self.source_lock.acquire()
        running = self.hass.async_add_executor_job(job)

        def finished(future: asyncio.Future[T]) -> None:
            self.source_lock.release()
            # Marks an error as handled, in case the caller was cancelled
            future.exception()

        running.add_done_callback(finished)
        return await asyncio.shield(running)

    # Synchronous; invoke via `hass.async_add_executor_job`
    def _get_data(self) -> TesmartApiState:
        self.client.refresh_state()
        return self.client.state
