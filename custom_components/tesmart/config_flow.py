"""Adds config flow for TESmart integration."""
from __future__ import annotations

from dataclasses import dataclass
from numbers import Number
from typing import Any

import probatio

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
    CONF_SCAN_INTERVAL_DEFAULT_SEC,
    CONF_SCAN_INTERVAL_MAX_SEC,
    CONF_SCAN_INTERVAL_MIN_SEC,
    DOMAIN,
    LOGGER,
)

CONFIG_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
        ),
        probatio.Required(CONF_IP_ADDRESS): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
        ),
        probatio.Optional(CONF_PORT): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1, max=65535, mode=selector.NumberSelectorMode.BOX
            )
        ),
    }
)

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
class TesmartConfigData:
    """Configuration input data class."""

    name: str
    ip_address: str
    port: int | None

    def __init__(self, name: str, ip_address: str, port: Number | None):
        """Initialize and validate input values."""
        self.name = name
        self.ip_address = ip_address.strip()
        self.port = probatio.Coerce(int)(port) if port is not None else None

    def to_mapping(self) -> dict[str, Any]:
        """Convert to a dictionary mapping."""
        return {
            CONF_NAME: self.name,
            CONF_IP_ADDRESS: self.ip_address,
            CONF_PORT: self.port,
        }


@dataclass
class TesmartOptionsData:
    """Options input data class."""

    scan_interval: int

    def __init__(self, scan_interval: Number | None):
        """Initialize and validate input values."""
        self.scan_interval = probatio.Coerce(int)(
            scan_interval) if scan_interval is not None else CONF_SCAN_INTERVAL_DEFAULT_SEC

    def to_mapping(self) -> dict[str, Any]:
        """Convert to a dictionary mapping."""
        return {
            CONF_SCAN_INTERVAL: self.scan_interval,
        }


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
            config_data = TesmartConfigData(
                name=user_input[CONF_NAME],
                ip_address=user_input[CONF_IP_ADDRESS],
                port=user_input.get(CONF_PORT),
            )

            # Matches entries created before unique IDs existed as well.
            self._async_abort_entries_match(
                {CONF_IP_ADDRESS: config_data.ip_address}
            )

            try:
                await self._test_connection(config_data)
            except TesmartApiClientCommunicationError as exception:
                LOGGER.error(exception)
                errors["base"] = "connection"
            except TesmartApiClientError as exception:
                LOGGER.exception(exception)
                errors["base"] = "unknown"

            if not errors:
                return self.async_create_entry(
                    title=config_data.name,
                    data=config_data.to_mapping(),
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                CONFIG_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def _test_connection(self, config_data: TesmartConfigData) -> bool:
        """Validate device connection details."""
        client = TesmartApiClient(
            name=config_data.name,
            ip_address=config_data.ip_address,
            port=config_data.port)
        return await self.hass.async_add_executor_job(self._api_connect, client)

    def _api_connect(self, client: TesmartApiClient) -> bool:
        # Synchronous call; wrap in `hass.async_add_executor_job`
        client.refresh_state()
        return client.is_connected


class TesmartOptionsFlow(config_entries.OptionsFlow):
    """Options for the polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            options_data = TesmartOptionsData(
                scan_interval=user_input.get(CONF_SCAN_INTERVAL)
            )
            return self.async_create_entry(
                data=options_data.to_mapping()
            )

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
