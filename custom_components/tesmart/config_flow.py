"""Adds config flow for TESmart integration."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, override

import probatio
from homeassistant import config_entries
from homeassistant.const import (
    CONF_IP_ADDRESS,
    CONF_PORT,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .api import (
    TesmartApiClient,
    TesmartApiClientCommunicationError,
    TesmartApiClientError,
    TesmartApiState,
    TesmartApiStateKeys,
)
from .const import CONF_INPUT_COUNT, DOMAIN, LOGGER, NAME
from .options_flow import TesmartOptionsFlow

if TYPE_CHECKING:
    from numbers import Number


CONFIG_SCHEMA = probatio.Schema(
    {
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


@dataclass
class TesmartConfigData:
    """Configuration input data class."""

    ip_address: str
    port: int | None
    # Detected by the connection test, so later connections can skip detection
    input_count: int | None

    def __init__(self, ip_address: str, port: Number | None) -> None:
        """Initialize and validate input values."""
        self.ip_address = ip_address.strip()
        self.port = probatio.Coerce(int)(port) if port is not None else None
        self.input_count = None

    def to_mapping(self) -> dict[str, Any]:
        """Convert to a dictionary mapping."""
        return {
            CONF_IP_ADDRESS: self.ip_address,
            CONF_PORT: self.port,
            CONF_INPUT_COUNT: self.input_count,
        }


class TesmartConfigFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for TESmart integration."""

    # Config entry versions, and what `async_migrate_entry()` does to reach them:
    #   1.1: The original version, used up to v0.8.5
    #   1.2: Removes the "Auto input detection" entity, which v1.0 no longer has
    VERSION = 1
    MINOR_VERSION = 2

    @staticmethod
    @callback
    @override
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> TesmartOptionsFlow:
        """Return the options flow."""
        return TesmartOptionsFlow()

    @override
    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle a flow initialized by the user."""
        errors: dict[str, str] = {}

        if user_input is not None:
            config_data, errors = await self._async_validate_input(user_input)
            if not errors:
                return self.async_create_entry(
                    title=NAME,
                    data=config_data.to_mapping(),
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                CONFIG_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Change the address of a configured device."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            config_data, errors = await self._async_validate_input(user_input)
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates=config_data.to_mapping()
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                CONFIG_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    async def _async_validate_input(
        self, user_input: dict[str, Any]
    ) -> tuple[TesmartConfigData, dict[str, str]]:
        """
        Parse the form input and check that the device can be reached.

        Aborts the flow if another entry already uses the address. When
        reconfiguring, the entry being changed is not counted.
        """
        errors: dict[str, str] = {}
        config_data = TesmartConfigData(
            ip_address=user_input[CONF_IP_ADDRESS],
            port=user_input.get(CONF_PORT),
        )

        # Matches entries created before unique IDs existed as well.
        self._async_abort_entries_match({CONF_IP_ADDRESS: config_data.ip_address})

        try:
            connection_state = await self._test_connection(config_data)
            config_data.input_count = connection_state[TesmartApiStateKeys.INPUT_COUNT]
        except TesmartApiClientCommunicationError as exception:
            LOGGER.error(exception)
            errors["base"] = "connection"
        except TesmartApiClientError as exception:
            LOGGER.exception(exception)
            errors["base"] = "unknown"

        return config_data, errors

    async def _test_connection(self, config_data: TesmartConfigData) -> TesmartApiState:
        """
        Validate device connection details and return the device state.

        Always detects the input count, since a new or changed address may be a
        different switch.
        """
        client = TesmartApiClient(
            ip_address=config_data.ip_address,
            port=config_data.port,
        )
        return await self.hass.async_add_executor_job(self._api_connect, client)

    def _api_connect(self, client: TesmartApiClient) -> TesmartApiState:
        # Synchronous call; wrap in `hass.async_add_executor_job`
        client.refresh_state()
        return client.state
