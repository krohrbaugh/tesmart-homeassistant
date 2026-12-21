"""
Custom integration for TESmart media switches with Home Assistant.

For more details about this integration, please refer to
https://github.com/krohrbaugh/tesmart-homeassistant
"""

from typing import TYPE_CHECKING

from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, Platform
from homeassistant.core import callback

from .api import TesmartApiClient
from .const import CONF_INPUT_COUNT
from .coordinator import TesmartDataUpdateCoordinator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .config_entry import TesmartConfigEntry


PLATFORMS: list[Platform] = [
    Platform.MEDIA_PLAYER,
    Platform.SELECT,
    Platform.SWITCH,
]


# https://developers.home-assistant.io/docs/config_entries_index/#setting-up-an-entry
async def async_setup_entry(hass: HomeAssistant, entry: TesmartConfigEntry) -> bool:
    """Set up this integration using UI."""
    coordinator = TesmartDataUpdateCoordinator(
        hass=hass,
        config_entry=entry,
        client=TesmartApiClient(
            ip_address=entry.data[CONF_IP_ADDRESS],
            port=entry.data.get(CONF_PORT),
            input_count=entry.data.get(CONF_INPUT_COUNT),
        ),
    )
    # https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _async_save_input_count(hass, entry, coordinator.client.input_count)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


@callback
def _async_save_input_count(
    hass: HomeAssistant, entry: TesmartConfigEntry, input_count: int
) -> None:
    """
    Save the input count, so later setups skip detection.

    Covers entries created before the count was saved, and replaces a saved
    count that was out of range. Changing data, not options, does not reload.
    """
    if input_count > 0 and entry.data.get(CONF_INPUT_COUNT) != input_count:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_INPUT_COUNT: input_count}
        )


async def async_unload_entry(hass: HomeAssistant, entry: TesmartConfigEntry) -> bool:
    """Handle removal of an entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
