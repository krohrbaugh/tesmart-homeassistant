"""Media Player platform entity implementation."""

import hashlib
from typing import TYPE_CHECKING, Any, override

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityDescription,
)
from homeassistant.components.media_player.const import (
    MediaPlayerDeviceClass,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.exceptions import HomeAssistantError

from .api import TesmartApiClientError, TesmartApiStateKeys
from .artwork import ARTWORK_CONTENT_TYPE, render_tile
from .const import (
    CONF_SOURCE_ALIAS,
    DOMAIN,
)
from .entity import TesmartEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback,
    )

    from .config_entry import TesmartConfigEntry
    from .coordinator import TesmartDataUpdateCoordinator


ENTITY_DESCRIPTIONS = (
    MediaPlayerEntityDescription(
        key=DOMAIN,
        device_class=MediaPlayerDeviceClass.RECEIVER,
        has_entity_name=True,
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    config_entry: TesmartConfigEntry,
    async_add_entity: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up devices based on config entry."""
    coordinator = config_entry.runtime_data
    async_add_entity(
        TesmartMediaPlayer(
            coordinator=coordinator, entity_description=entity_description
        )
        for entity_description in ENTITY_DESCRIPTIONS
    )


class TesmartMediaPlayer(TesmartEntity, MediaPlayerEntity):
    """Representation of a TESmart media switch."""

    # Home Assistant pattern: narrows the attribute declared on the base classes
    _attr_supported_features = MediaPlayerEntityFeature.SELECT_SOURCE  # pyrefly: ignore[bad-override-mutable-attribute]
    _attr_name = None

    def __init__(
        self,
        coordinator: TesmartDataUpdateCoordinator,
        entity_description: MediaPlayerEntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        # Home Assistant pattern: narrows the entity description type
        self.entity_description = entity_description  # pyrefly: ignore[bad-override-mutable-attribute]

    @property
    @override
    def source(self) -> str | None:
        """Name of the current input source."""
        selected: str | None = self._prop(TesmartApiStateKeys.SOURCE_SELECTED)
        if selected is None:
            return None
        return self._source_alias_map.get(selected, selected)

    @property
    @override
    def source_list(self) -> list[str] | None:
        """List of available input sources."""
        sources: list[str] | None = self._prop(TesmartApiStateKeys.SOURCE_LIST)
        if sources is None:
            return None
        return [self._source_alias_map.get(source, source) for source in sources]

    @property
    @override
    def state(self) -> MediaPlayerState | None:
        """State of the player."""
        return self._prop(TesmartApiStateKeys.STATE)

    @property
    @override
    def media_image_hash(self) -> str | None:
        """Hash of the artwork, so that clients reload it when it changes."""
        artwork = self._artwork
        if artwork is None:
            return None
        return hashlib.sha256(artwork).hexdigest()[:16]

    @override
    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        """Return the artwork for the current input source."""
        artwork = self._artwork
        if artwork is None:
            return None, None
        return artwork, ARTWORK_CONTENT_TYPE

    @override
    def select_source(self, source: str) -> None:
        """Select source by its alias or input number."""
        selected_source_id = next(
            (
                source_id
                for source_id, alias in self._source_alias_map.items()
                if alias == source
            ),
            source,
        )

        try:
            self._client.select_source(selected_source_id)
        except TesmartApiClientError as exception:
            error_message = str(exception)
            raise HomeAssistantError(error_message) from exception

    @override
    async def async_select_source(self, source: str) -> None:
        """Select input source."""
        await self.hass.async_add_executor_job(self.select_source, source)
        self.coordinator.async_set_updated_data(self._client.state)

    @property
    def _artwork(self) -> bytes | None:
        """Tile for the current input source, or `None` if it is unknown."""
        selected: str | None = self._prop(TesmartApiStateKeys.SOURCE_SELECTED)
        # The client reports "0" until the device has reported its input
        if selected is None or not selected.isdecimal() or int(selected) < 1:
            return None
        return render_tile(int(selected), self._source_alias_map.get(selected))

    @property
    def _source_alias_map(self) -> dict[str, str]:
        """User-defined names keyed by input number as a string."""
        config_entry = self.coordinator.config_entry
        options = config_entry.options if config_entry is not None else {}
        return options.get(CONF_SOURCE_ALIAS, {})

    def _prop(self, key: str) -> Any | None:
        return self.coordinator.data.get(key)
