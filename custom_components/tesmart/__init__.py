"""
Custom integration for TESmart media switches with Home Assistant.

For more details about this integration, please refer to
https://github.com/krohrbaugh/tesmart-homeassistant
"""

from typing import TYPE_CHECKING

from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, CONF_TIMEOUT, Platform
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from .api import TesmartApiClient
from .const import CONF_INPUT_COUNT, DOMAIN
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
            timeout_sec=entry.data.get(CONF_TIMEOUT),
        ),
    )
    # https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _async_save_input_count(hass, entry, coordinator.client.input_count)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


# https://developers.home-assistant.io/docs/config_entries_index/#migrating-config-entries-to-a-new-version
async def async_migrate_entry(hass: HomeAssistant, entry: TesmartConfigEntry) -> bool:
    """Update an entry from an earlier version, before it is set up."""
    if entry.version == 1 and entry.minor_version < 2:  # noqa: PLR2004
        _async_remove_auto_input_detection(hass, entry)
        hass.config_entries.async_update_entry(entry, minor_version=2)

    return True


@callback
def _async_remove_auto_input_detection(
    hass: HomeAssistant, entry: TesmartConfigEntry
) -> None:
    """
    Remove the "Auto input detection" entity that versions before v1.0 added.

    Home Assistant would otherwise keep it, and show it as unavailable.
    """
    entity_registry = er.async_get(hass)
    entity_id = entity_registry.async_get_entity_id(
        Platform.SWITCH, DOMAIN, f"{entry.entry_id}_auto_input_detection"
    )
    if entity_id is not None:
        entity_registry.async_remove(entity_id)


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
