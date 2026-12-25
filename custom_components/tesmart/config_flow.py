"""Adds config flow for TESmart integration."""

from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, override

import probatio
from homeassistant import config_entries
from homeassistant.const import (
    CONF_IP_ADDRESS,
    CONF_PORT,
    CONF_TIMEOUT,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
from teeheesmart import DEFAULT_TIMEOUT_SEC

from .api import (
    TesmartApiClient,
    TesmartApiClientCommunicationError,
    TesmartApiState,
    TesmartApiStateKeys,
)
from .const import (
    CONF_ADVANCED,
    CONF_INPUT_COUNT,
    CONF_TIMEOUT_MAX_SEC,
    CONF_TIMEOUT_MIN_SEC,
    DOMAIN,
    LOGGER,
    NAME,
)
from .options_flow import TesmartOptionsFlow

if TYPE_CHECKING:
    import asyncio
    from collections.abc import Mapping
    from numbers import Number


ADVANCED_SCHEMA = probatio.Schema(
    {
        probatio.Optional(CONF_PORT): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1, max=65535, mode=selector.NumberSelectorMode.BOX
            )
        ),
        probatio.Optional(CONF_TIMEOUT): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=CONF_TIMEOUT_MIN_SEC,
                max=CONF_TIMEOUT_MAX_SEC,
                step=0.05,
                mode=selector.NumberSelectorMode.BOX,
                translation_key=CONF_TIMEOUT,
                unit_of_measurement="secs",
            )
        ),
    }
)


def _config_schema(*, advanced_collapsed: bool) -> probatio.Schema:
    return probatio.Schema(
        {
            probatio.Required(CONF_IP_ADDRESS): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
            ),
            probatio.Optional(CONF_ADVANCED): section(
                ADVANCED_SCHEMA, {"collapsed": advanced_collapsed}
            ),
        }
    )


@dataclass
class TesmartConfigData:
    """Configuration input data class."""

    ip_address: str
    port: int | None
    # `None` uses teeheesmart's default, even if that changes later
    timeout_sec: float | None
    # Detected by the connection test, so later connections can skip detection
    input_count: int | None

    def __init__(
        self,
        ip_address: str,
        port: Number | None = None,
        timeout_sec: float | None = None,
    ) -> None:
        """Initialize and validate input values."""
        self.ip_address = ip_address.strip()
        self.port = probatio.Coerce(int)(port) if port is not None else None
        self.timeout_sec = timeout_sec
        self.input_count = None

    def to_mapping(self) -> dict[str, Any]:
        """Convert to a dictionary mapping."""
        return {
            CONF_IP_ADDRESS: self.ip_address,
            CONF_PORT: self.port,
            CONF_TIMEOUT: self.timeout_sec,
            CONF_INPUT_COUNT: self.input_count,
        }


class TesmartConfigFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for TESmart integration."""

    # Config entry versions, and what `async_migrate_entry()` does to reach them:
    #   1.1: The original version, used up to v0.8.5
    #   1.2: Removes the "Auto input detection" entity, which v1.0 no longer has
    VERSION = 1
    MINOR_VERSION = 2

    # The last submitted form, kept for the steps that follow it
    _user_input: dict[str, Any] | None = None
    _config_data: TesmartConfigData

    _connect_task: asyncio.Task[TesmartApiState] | None = None
    # Why the last connection failed, until the form is submitted again
    _connect_error: str | None = None
    # Set until the form has been shown again after a failed connection
    _returning_to_form = False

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
        if user_input is not None and not self._returning_to_form:
            return await self._async_submit(user_input)
        return self._show_connection_form("user", {})

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Change the address of a configured device."""
        if user_input is not None and not self._returning_to_form:
            return await self._async_submit(user_input)
        saved = self._get_reconfigure_entry().data
        return self._show_connection_form(
            "reconfigure",
            {
                CONF_IP_ADDRESS: saved[CONF_IP_ADDRESS],
                CONF_ADVANCED: {
                    key: saved.get(key) for key in (CONF_PORT, CONF_TIMEOUT)
                },
            },
        )

    def _show_connection_form(
        self, step_id: str, saved: Mapping[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """
        Show the form, filled in with `saved` or what was last submitted.

        The advanced section starts expanded if any of its fields are filled in.
        After a failed connection, the form also shows the error.
        """
        self._returning_to_form = False
        values = self._user_input or saved
        advanced = values.get(CONF_ADVANCED, {})
        schema = _config_schema(
            advanced_collapsed=all(value is None for value in advanced.values())
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, values),
            errors={"base": self._connect_error} if self._connect_error else {},
            description_placeholders={"default_timeout": str(DEFAULT_TIMEOUT_SEC)},
        )

    async def _async_submit(
        self, user_input: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Start connecting to the submitted address."""
        self._user_input = user_input
        self._connect_error = None
        advanced = user_input.get(CONF_ADVANCED, {})
        self._config_data = TesmartConfigData(
            ip_address=user_input[CONF_IP_ADDRESS],
            port=advanced.get(CONF_PORT),
            timeout_sec=advanced.get(CONF_TIMEOUT),
        )
        self._abort_if_address_used()
        return await self.async_step_connect()

    def _abort_if_address_used(self) -> None:
        """
        Abort the flow if another entry already uses the address.

        When reconfiguring, the entry being changed is not counted.
        """
        # Matches entries created before unique IDs existed as well.
        self._async_abort_entries_match({CONF_IP_ADDRESS: self._config_data.ip_address})

    async def async_step_connect(
        self, _user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Show progress while connecting and detecting the inputs."""
        if self._connect_task is None:
            self._connect_task = self.hass.async_create_task(
                self._test_connection(self._config_data)
            )
        if not self._connect_task.done():
            return self.async_show_progress(
                step_id="connect",
                progress_action="connect",
                progress_task=self._connect_task,
            )

        try:
            connection_state = await self._connect_task
        except TesmartApiClientCommunicationError as exception:
            LOGGER.error(exception)
            self._connect_error = "connection"
        except Exception as exception:  # noqa: BLE001
            # Anything not handled here would leave the progress step waiting forever
            LOGGER.exception(exception)
            self._connect_error = "unknown"
        else:
            self._config_data.input_count = connection_state[
                TesmartApiStateKeys.INPUT_COUNT
            ]
            return self.async_show_progress_done(next_step_id="finish")
        finally:
            self._connect_task = None

        # If this happens before progress was shown, Home Assistant passes the
        # submitted input to the form's step again, which would connect again
        self._returning_to_form = True
        reconfiguring = self.source == config_entries.SOURCE_RECONFIGURE
        return self.async_show_progress_done(
            next_step_id="reconfigure" if reconfiguring else "user"
        )

    async def async_step_finish(
        self, _user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Save the connection details."""
        # Another flow, such as in a second tab, may have saved the same address
        self._abort_if_address_used()

        data = self._config_data.to_mapping()
        if self.source == config_entries.SOURCE_RECONFIGURE:
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data_updates=data
            )
        return self.async_create_entry(title=NAME, data=data)

    async def _test_connection(self, config_data: TesmartConfigData) -> TesmartApiState:
        """
        Validate device connection details and return the device state.

        Always detects the input count, since a new or changed address may be a
        different switch. That selects each input in turn, so when reconfiguring,
        the entry's own polls and input changes wait until it has finished.
        """
        client = TesmartApiClient(
            ip_address=config_data.ip_address,
            port=config_data.port,
            timeout_sec=config_data.timeout_sec,
        )
        connect = partial(self._api_connect, client)
        if self.source == config_entries.SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            if entry.state is config_entries.ConfigEntryState.LOADED:
                # Even if the address changed, since it may be the same switch
                return await entry.runtime_data.async_run_exclusively(connect)
        return await self.hass.async_add_executor_job(connect)

    def _api_connect(self, client: TesmartApiClient) -> TesmartApiState:
        # Synchronous call; wrap in `hass.async_add_executor_job`
        client.refresh_state()
        return client.state
