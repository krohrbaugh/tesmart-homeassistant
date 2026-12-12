"""Adds config flow for TESmart integration."""
from __future__ import annotations

from typing import Any

from homeassistant import config_entries
from homeassistant.const import CONF_NAME, CONF_IP_ADDRESS, CONF_PORT
from homeassistant.helpers import selector
import probatio

from .api import (
    TesmartApiClient,
    TesmartApiClientCommunicationError,
    TesmartApiClientError,
)
from .const import DOMAIN, LOGGER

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


class TesmartConfigFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for TESmart integration."""

    VERSION = 1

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
