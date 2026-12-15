"""Constants for TESmart integration."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

NAME = "TESmart"
DOMAIN = "tesmart"

ENTITY_KEY = "tesmart_media_switch"
ENTITY_PLACEHOLDER_INPUTS_KEY = "input_count"
ENTITY_PLACEHOLDER_OUTPUTS_KEY = "output_count"

# Configuration
CONF_SCAN_INTERVAL_DEFAULT_SEC = 30
CONF_SCAN_INTERVAL_MIN_SEC = 5
CONF_SCAN_INTERVAL_MAX_SEC = 3600
CONF_SOURCE_ALIAS = "source_alias"
CONF_SOURCE_COUNT = "source_count"
CONF_SOURCE_COUNT_MAX = 16
