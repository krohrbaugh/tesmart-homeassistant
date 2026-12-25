"""Media Player platform entity implementation."""

import asyncio
import hashlib
from typing import TYPE_CHECKING, Any, override

from homeassistant.components.logbook import async_log_entry
from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityDescription,
)
from homeassistant.components.media_player.const import (
    ATTR_INPUT_SOURCE,
    MediaPlayerDeviceClass,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.components.media_player.const import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.translation import async_get_cached_translations

from .api import TesmartApiClientError, TesmartApiStateKeys
from .artwork import ARTWORK_CONTENT_TYPE, render_tile
from .const import (
    CONF_SOURCE_ALIAS,
    DOMAIN,
    LOGGER,
)
from .entity import TesmartEntity

if TYPE_CHECKING:
    from homeassistant.core import Context, HomeAssistant
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback,
    )

    from .config_entry import TesmartConfigEntry
    from .coordinator import TesmartDataUpdateCoordinator


# The client reports this until the device has reported its input
SOURCE_UNKNOWN = "0"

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
        self._last_known_source = coordinator.data[TesmartApiStateKeys.SOURCE_SELECTED]

    @property
    @override
    def source(self) -> str | None:
        """Name of the current input source."""
        selected: str | None = self._prop(TesmartApiStateKeys.SOURCE_SELECTED)
        if selected is None:
            return None
        return self._source_name(selected)

    @property
    @override
    def source_list(self) -> list[str] | None:
        """List of available input sources."""
        sources: list[str] | None = self._prop(TesmartApiStateKeys.SOURCE_LIST)
        if sources is None:
            return None
        return [self._source_name(source) for source in sources]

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
        """
        Select input source.

        If this is cancelled, such as when a script is stopped, a change that has
        started still finishes. One that is waiting for its turn is dropped.
        """
        # Another action can replace the entity's context during the waits below
        context = self._context
        # Not `async with`, which would release the lock when this is cancelled,
        # while the change is still running. `_async_change_source` releases it.
        await self.coordinator.source_lock.acquire()
        change = self.hass.async_create_task(self._async_change_source(source, context))
        try:
            await asyncio.shield(change)
        except asyncio.CancelledError:
            change.add_done_callback(self._log_failed_change)
            raise

    async def _async_change_source(self, source: str, context: Context | None) -> None:
        """Change the input and show it, then release the lock."""
        try:
            await self.hass.async_add_executor_job(self.select_source, source)
            self._log_source_change(self._client.selected_source, context)
            self.coordinator.async_set_updated_data(self._client.state)
        finally:
            self.coordinator.source_lock.release()

    @staticmethod
    @callback
    def _log_failed_change(change: asyncio.Task[None]) -> None:
        """Log an error that the cancelled caller can no longer receive."""
        if not change.cancelled() and (exception := change.exception()) is not None:
            LOGGER.warning(
                "Changing input failed after the action was cancelled: %s", exception
            )

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        """Log an input that was changed outside Home Assistant."""
        self._log_source_change(
            self.coordinator.data[TesmartApiStateKeys.SOURCE_SELECTED]
        )
        super()._handle_coordinator_update()

    @callback
    def _log_source_change(self, selected: str, context: Context | None = None) -> None:
        """
        Add an activity log entry if the input has changed.

        Home Assistant only logs changes to the state, which is always on. It
        uses `context` to show who or what changed the input. Leave it out for
        a change made outside Home Assistant.
        """
        previous = self._last_known_source
        if selected in (previous, SOURCE_UNKNOWN):
            return
        self._last_known_source = selected
        if previous == SOURCE_UNKNOWN:
            return

        state = self.hass.states.get(self.entity_id)
        async_log_entry(
            self.hass,
            name=state.name if state is not None else self.entity_id,
            message=f"{self._source_label} → {self._source_name(selected)}",
            entity_id=self.entity_id,
            context=context,
        )

    @property
    def _source_label(self) -> str:
        """Home Assistant's own name for the source attribute, translated."""
        translations = async_get_cached_translations(
            self.hass,
            self.hass.config.language,
            "entity_component",
            MEDIA_PLAYER_DOMAIN,
        )
        key = (
            f"component.{MEDIA_PLAYER_DOMAIN}.entity_component._"
            f".state_attributes.{ATTR_INPUT_SOURCE}.name"
        )
        return translations.get(key, "Source")

    def _source_name(self, source: str) -> str:
        """Alias of an input, or its number if it has none."""
        return self._source_alias_map.get(source, source)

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
