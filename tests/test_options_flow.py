"""Tests for the options flow."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.data_entry_flow import FlowResultType

from custom_components.tesmart.const import CONF_SCAN_INTERVAL_DEFAULT_SEC


async def _setup(hass, config_entry):
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_default_scan_interval(hass, config_entry, mock_get_media_switch):
    """Without options the coordinator polls at the default interval."""
    await _setup(hass, config_entry)

    assert config_entry.runtime_data.update_interval == timedelta(
        seconds=CONF_SCAN_INTERVAL_DEFAULT_SEC
    )


async def test_options_flow_sets_interval(hass, config_entry, mock_get_media_switch):
    """The options flow stores the interval and the reload applies it."""
    await _setup(hass, config_entry)

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 10.0}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_SCAN_INTERVAL: 10}
    assert config_entry.runtime_data.update_interval == timedelta(seconds=10)
