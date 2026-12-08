"""Constants for TESmart integration."""
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

NAME = "TESmart"
DOMAIN = "tesmart"

DATA_INPUT_COUNT = "input_count"
DATA_OUTPUT_COUNT = "output_count"
DATA_SOURCE_SELECTED = "source_selected"
DATA_SOURCE_LIST = "source_list"
DATA_STATE = "state"

ENTITY_KEY = "tesmart_media_switch"
ENTITY_PLACEHOLDER_INPUTS_KEY = "input_count"
ENTITY_PLACEHOLDER_OUTPUTS_KEY = "output_count"

# Options
CONF_SOURCE_NAMES = "source_names"
DEFAULT_SCAN_INTERVAL = 30  # seconds; the status query is a single 6-byte request
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 3600
MAX_INPUTS = 16
