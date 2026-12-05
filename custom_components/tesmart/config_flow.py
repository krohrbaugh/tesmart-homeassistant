"""Adds config flow for TESmart integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME, CONF_IP_ADDRESS, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers import selector

from .api import (
    TesmartApiClient,
    TesmartApiClientCommunicationError,
    TesmartApiClientError,
)
from .const import (
    CONF_SOURCE_NAMES,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    LOGGER,
    MAX_INPUTS,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

CONFIG_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
        ),
        vol.Required(CONF_IP_ADDRESS): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
        ),
        vol.Optional(CONF_PORT): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1, max=65535, mode=selector.NumberSelectorMode.BOX
            )
        ),
    }
)


class TesmartConfigFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for TESmart integration."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> TesmartOptionsFlow:
        """Return the options flow."""
        return TesmartOptionsFlow()

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle a flow initialized by the user."""
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input = dict(user_input)
            user_input[CONF_IP_ADDRESS] = user_input[CONF_IP_ADDRESS].strip()
            if user_input.get(CONF_PORT) is not None:
                # NumberSelector returns a float
                user_input[CONF_PORT] = int(user_input[CONF_PORT])

            # Matches entries created before unique IDs existed as well.
            self._async_abort_entries_match(
                {CONF_IP_ADDRESS: user_input[CONF_IP_ADDRESS]}
            )

            try:
                await self._test_connection(
                    name=user_input[CONF_NAME],
                    ip_address=user_input[CONF_IP_ADDRESS],
                    port=user_input.get(CONF_PORT),
                )
            except TesmartApiClientCommunicationError as exception:
                LOGGER.error(exception)
                errors["base"] = "connection"
            except TesmartApiClientError as exception:
                LOGGER.exception(exception)
                errors["base"] = "unknown"

            if not errors:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                CONFIG_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def _test_connection(
        self, name: str, ip_address: str, port: int | None
    ) -> bool:
        """Validate device connection details."""
        client = TesmartApiClient(name=name, ip_address=ip_address, port=port)
        return await self.hass.async_add_executor_job(self._api_connect, client)

    def _api_connect(self, client: TesmartApiClient) -> bool:
        # Synchronous call; wrap in `hass.async_add_executor_job`
        client.refresh_state()
        return client.is_connected


class TesmartOptionsFlow(config_entries.OptionsFlow):
    """Options for polling interval and input names."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        input_count = self._input_count()
        errors: dict[str, str] = {}

        if user_input is not None:
            names: dict[str, str] = {}
            for number in range(1, input_count + 1):
                name = (user_input.get(f"source_{number}") or "").strip()
                if name:
                    names[str(number)] = name

            if not _source_names_are_unambiguous(names, input_count):
                errors["base"] = "duplicate_source_name"
            else:
                return self.async_create_entry(
                    data={
                        CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                        CONF_SOURCE_NAMES: names,
                    }
                )

        current_names = self.config_entry.options.get(CONF_SOURCE_NAMES, {})
        schema: dict[Any, Any] = {
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=self.config_entry.options.get(
                    CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=MAX_SCAN_INTERVAL,
                    step=1,
                    unit_of_measurement="s",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
        for number in range(1, input_count + 1):
            schema[
                vol.Optional(
                    f"source_{number}",
                    description={"suggested_value": current_names.get(str(number))},
                )
            ] = selector.TextSelector()

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema),
            errors=errors,
        )

    def _input_count(self) -> int:
        """Return the device's input count, or the maximum if not loaded."""
        coordinator = getattr(self.config_entry, "runtime_data", None)
        if coordinator is not None and coordinator.client.input_count:
            return coordinator.client.input_count
        return MAX_INPUTS


def _source_names_are_unambiguous(names: dict[str, str], input_count: int) -> bool:
    """Each name must map back to exactly one input.

    Unnamed inputs keep their number as the source name, so a name may not
    repeat another name or equal a different input's number.
    """
    if len(set(names.values())) != len(names):
        return False
    numbers = {str(number) for number in range(1, input_count + 1)}
    return all(name == number or name not in numbers for number, name in names.items())
