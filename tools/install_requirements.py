"""
Install the Python packages Home Assistant would install on its first start.

Home Assistant installs each integration's requirements the first time it sets
the integration up. Doing that while starting can fail the first start after a
fresh install. This installs them up front, the same way Home Assistant does,
for the integrations a configuration directory sets up:

    python3 tools/install_requirements.py --config config
"""

import argparse
import asyncio
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from homeassistant import bootstrap, loader, requirements
from homeassistant import config as conf_util
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv

if TYPE_CHECKING:
    from collections.abc import Iterable

LOGGER = logging.getLogger("install_requirements")

CONFIG_ENTRIES_FILE = Path(".storage") / "core.config_entries"

# Integrations that finishing onboarding sets up. Home Assistant keeps this list
# inside its onboarding view, so it is copied here; Home Assistant still installs
# anything missing from it at runtime.
ONBOARDING_DOMAINS = ("google_translate", "met", "radio_browser", "shopping_list")


def _config_entry_domains(config_dir: Path) -> set[str]:
    """Domains of config entries created by earlier runs, if any."""
    path = config_dir / CONFIG_ENTRIES_FILE
    if not path.exists():
        return set()
    entries = json.loads(path.read_text())["data"]["entries"]
    return {entry["domain"] for entry in entries}


async def install_requirements(
    config_dir: Path, extra_domains: Iterable[str] = ()
) -> None:
    """Install requirements for the integrations `config_dir` sets up."""
    hass = HomeAssistant(str(config_dir))
    try:
        loader.async_setup(hass)
        config = await conf_util.async_hass_config_yaml(hass)

        # Same sources Home Assistant uses at startup
        domains = {cv.domain_key(key) for key in config}
        domains |= bootstrap.CORE_INTEGRATIONS | bootstrap.DEFAULT_INTEGRATIONS
        domains |= await asyncio.to_thread(_config_entry_domains, config_dir)
        domains |= set(extra_domains)

        LOGGER.info("Checking requirements for %d integrations", len(domains))
        for domain in sorted(domains):
            try:
                await requirements.async_get_integration_with_requirements(hass, domain)
            except loader.IntegrationNotFound:
                LOGGER.warning("Skipping unknown integration: %s", domain)
    finally:
        await hass.async_stop(force=True)


def main() -> None:
    """Parse arguments and install requirements."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Home Assistant configuration directory",
    )
    parser.add_argument(
        "--onboarding",
        action="store_true",
        help="Also install requirements for integrations that onboarding sets up",
    )
    parser.add_argument(
        "--domain",
        action="append",
        default=[],
        help="Also install requirements for this integration (repeatable)",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # Only report what gets installed
    logging.getLogger("homeassistant").setLevel(logging.WARNING)
    logging.getLogger("homeassistant.util.package").setLevel(logging.INFO)
    domains = [*args.domain, *(ONBOARDING_DOMAINS if args.onboarding else ())]
    asyncio.run(install_requirements(args.config.resolve(), domains))


if __name__ == "__main__":
    main()
