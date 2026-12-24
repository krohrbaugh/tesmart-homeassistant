"""Adds options flow for TESmart integration."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant import config_entries
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
from teeheesmart import MAX_INPUT_COUNT

from .const import (
    CONF_SCAN_INTERVAL_DEFAULT_SEC,
    CONF_SCAN_INTERVAL_MAX_SEC,
    CONF_SCAN_INTERVAL_MIN_SEC,
    CONF_SOURCE_ALIAS,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from numbers import Number

    from .coordinator import TesmartDataUpdateCoordinator


OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(
            CONF_SCAN_INTERVAL,
            default=CONF_SCAN_INTERVAL_DEFAULT_SEC,
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=CONF_SCAN_INTERVAL_MIN_SEC,
                max=CONF_SCAN_INTERVAL_MAX_SEC,
                step=1,
                mode=selector.NumberSelectorMode.BOX,
                translation_key=CONF_SCAN_INTERVAL,
                unit_of_measurement="secs",
            )
        ),
    }
)


@dataclass
class TesmartOptionsData:
    """Options input data class."""

    scan_interval: int
    source_count: int
    source_alias_map: Mapping[str, str]  # Source ID => Source Alias

    _source_ids: set[str]
    _is_valid: bool
    _errors: dict[str, str]

    def __init__(
        self,
        scan_interval: Number | None = None,
        source_alias_map: Mapping[str, str] | None = None,
        source_count: int | None = None,
    ) -> None:
        """Initialize and validate input values."""
        self.scan_interval = (
            probatio.Coerce(int)(scan_interval)
            if scan_interval is not None
            else CONF_SCAN_INTERVAL_DEFAULT_SEC
        )
        self.source_count = (
            source_count if source_count is not None else MAX_INPUT_COUNT
        )
        self.source_alias_map = self._normalize_source_alias_map(source_alias_map)

        self._source_ids = {str(i) for i in range(1, self.source_count + 1)}
        self._validate()

    def to_mapping(self) -> dict[str, Any]:
        """Convert to a dictionary mapping."""
        return {
            CONF_SCAN_INTERVAL: self.scan_interval,
            CONF_SOURCE_ALIAS: self.source_alias_map,
        }

    def is_valid(self) -> bool:
        """Return True if the options data is valid, False otherwise."""
        return self._is_valid

    def errors(self) -> dict[str, str]:
        """Return a list of error keys for invalid options."""
        return self._errors

    def _validate(self) -> None:
        self._errors = {}
        if not self._is_scan_interval_valid():
            self._errors[CONF_SCAN_INTERVAL] = CONF_SCAN_INTERVAL
        if not self._is_source_alias_map_valid():
            self._errors[CONF_SOURCE_ALIAS] = CONF_SOURCE_ALIAS
        self._is_valid = len(self._errors) == 0

    def _is_scan_interval_valid(self) -> bool:
        return (
            CONF_SCAN_INTERVAL_MIN_SEC
            <= self.scan_interval
            <= CONF_SCAN_INTERVAL_MAX_SEC
        )

    def _is_source_alias_map_valid(self) -> bool:
        # Check for duplicate aliases in the source_alias_map
        unique_aliases = set(self.source_alias_map.values())
        if len(unique_aliases) != len(self.source_alias_map):
            return False

        # Check that no alias name is equal to a different source's ID
        for source_id, alias in self.source_alias_map.items():
            if alias in self._source_ids and alias != source_id:
                return False

        return True

    def _normalize_source_alias_map(
        self, source_alias_map: Mapping[str, str] | None
    ) -> Mapping[str, str]:
        normalized_map = {}
        if source_alias_map is None:
            return normalized_map

        for source_id, alias in source_alias_map.items():
            normalized_alias = alias.strip()
            if not normalized_alias or normalized_alias == source_id:
                continue  # Ignore entry
            normalized_map[source_id] = normalized_alias

        return normalized_map


class TesmartOptionsFlow(config_entries.OptionsFlowWithReload):
    """Customize polling and input aliases; saving reloads the entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        source_count = self._source_count()

        if user_input is not None:
            options_data = TesmartOptionsData(
                scan_interval=user_input.get(CONF_SCAN_INTERVAL),
                source_alias_map=user_input.get(CONF_SOURCE_ALIAS),
                source_count=source_count,
            )
            if options_data.is_valid():
                return self.async_create_entry(data=options_data.to_mapping())
            errors = options_data.errors()

        return self.async_show_form(
            step_id="init",
            data_schema=self.build_schema(
                OPTIONS_SCHEMA, self.config_entry.options, source_count
            ),
            errors=errors,
        )

    def build_schema(
        self,
        data_schema: probatio.Schema,
        suggested_values: Mapping[str, Any],
        source_count: int,
    ) -> probatio.Schema:
        """
        Make a copy of the schema, populated with suggested values.

        Dynamically generates the source alias field section, since those are
        device-specific.
        """
        suggested_vals: Mapping[str, Any] = (
            suggested_values if suggested_values is not None else {}
        )
        source_alias_map: Mapping[str, str] = suggested_vals.get(CONF_SOURCE_ALIAS, {})
        source_alias_fields: dict[Any, Any] = {}
        for source_id in range(1, source_count + 1):
            alias_key = str(source_id)
            suggested_value = source_alias_map.get(alias_key)
            source_alias_fields[
                probatio.Optional(
                    alias_key, description={"suggested_value": suggested_value}
                )
            ] = selector.TextSelector()

        source_alias_schema = probatio.Schema(
            {
                probatio.Optional(CONF_SOURCE_ALIAS): section(
                    probatio.Schema(source_alias_fields)
                )
            }
        )

        schema_copy = self.add_suggested_values_to_schema(data_schema, suggested_values)
        return schema_copy.extend(source_alias_schema)

    def _source_count(self) -> int:
        source_count: int = 0
        coordinator: TesmartDataUpdateCoordinator | None = (
            self.config_entry.runtime_data
        )
        if coordinator is not None:
            source_count = getattr(coordinator.client, "input_count", 0)
        return source_count if source_count > 0 else MAX_INPUT_COUNT
