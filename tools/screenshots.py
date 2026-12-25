"""
Capture the README screenshots in `assets/images`.

Starts a throwaway Home Assistant instance with this integration and a
simulated switch, then uses Playwright to capture the config flow form, the
device page, the source selection dialog and the reconfigure form. Nothing
outside a temporary directory is touched, so it is safe to run next to a
development instance.

Run it in the devcontainer through `script/screenshots`.
"""

import argparse
import asyncio
import contextlib
import json
import logging
import socket
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import aiohttp
from playwright.async_api import (
    FloatRect,
    Locator,
    Page,
    ViewportSize,
    async_playwright,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

LOGGER = logging.getLogger("screenshots")

TOOLS_DIR = Path(__file__).resolve().parent
PROJECT_DIR = TOOLS_DIR.parent
DEFAULT_OUTPUT_DIR = PROJECT_DIR / "assets" / "images"

CLIENT_ID = "http://127.0.0.1/"
USERNAME = "screenshots"
PASSWORD = "screenshots"  # noqa: S105 - throwaway instance on localhost

# What the screenshots show
SWITCH_INPUTS = 16
SWITCH_IP_SHOWN = "10.0.0.20"
SWITCH_PORT_SHOWN = "5000"  # reconfigure form, not the simulated switch's port
DEVICE_NAME = "HDMI Switch"
AREA_NAME = "Game Room"
LED_TIMEOUT_SHOWN = "10s"
# Input number => alias, set in the integration's options
SOURCE_ALIASES_SHOWN = {"1": "AppleTV", "2": "PlayStation 5"}
TIME_ZONE = "America/New_York"  # for Home Assistant and the browser

CONFIGURATION_YAML = """\
homeassistant:
  name: Home
  unit_system: us_customary
  time_zone: {time_zone}
  country: US
  language: en

frontend:
config:
automation:
script:
scene:
logbook:

http:
  server_host: 127.0.0.1
  server_port: {port}

logger:
  default: warning
"""

STARTUP_TIMEOUT_SEC = 300
SWITCH_STARTUP_TIMEOUT_SEC = 10
LOG_TAIL_LINES = 40
UI_TIMEOUT_MS = 30_000
VIEWPORT: ViewportSize = {"width": 1280, "height": 1000}


@dataclass
class Instance:
    """A running Home Assistant instance and the credentials to use it."""

    url: str
    token: str
    session: aiohttp.ClientSession

    @property
    def headers(self) -> dict[str, str]:
        """Authorization headers for REST calls."""
        return {"Authorization": f"Bearer {self.token}"}

    async def rest(self, method: str, path: str, **kwargs: Any) -> Any:
        """Call the REST API and return the decoded JSON response."""
        async with self.session.request(
            method, f"{self.url}{path}", headers=self.headers, **kwargs
        ) as response:
            response.raise_for_status()
            return await response.json()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _write_config(config_dir: Path, port: int) -> None:
    (config_dir / "configuration.yaml").write_text(
        CONFIGURATION_YAML.format(port=port, time_zone=TIME_ZONE)
    )
    custom_components = config_dir / "custom_components"
    custom_components.mkdir()
    (custom_components / "tesmart").symlink_to(
        PROJECT_DIR / "custom_components" / "tesmart"
    )


@contextlib.asynccontextmanager
async def _simulated_switch(log_dir: Path) -> AsyncGenerator[int]:
    """Run teeheesmart's simulated switch until the context exits, yielding its port."""
    port = _free_port()
    log_path = log_dir / "switch.log"
    with log_path.open("w") as log:
        process = await asyncio.create_subprocess_exec(
            "teeheesmart",
            "simulate",
            "--port",
            str(port),
            "--inputs",
            str(SWITCH_INPUTS),
            stdout=log,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            try:
                async with asyncio.timeout(SWITCH_STARTUP_TIMEOUT_SEC):
                    await _wait_until_listening(port, process)
            except (RuntimeError, TimeoutError) as err:
                # The log is deleted with the temporary directory, so show it now
                msg = f"The simulated switch did not start:\n{_tail(log_path)}"
                raise RuntimeError(msg) from err
            yield port
        finally:
            await _stop(process)


async def _wait_until_listening(port: int, process: asyncio.subprocess.Process) -> None:
    while process.returncode is None:
        with contextlib.suppress(ConnectionRefusedError):
            _, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.close()
            await writer.wait_closed()
            return
        await asyncio.sleep(0.1)
    msg = f"Exited with code {process.returncode}."
    raise RuntimeError(msg)


@contextlib.asynccontextmanager
async def _home_assistant(config_dir: Path) -> AsyncGenerator[str]:
    """Run Home Assistant until the context exits, yielding its URL."""
    port = _free_port()
    _write_config(config_dir, port)
    url = f"http://127.0.0.1:{port}"
    log_path = config_dir / "screenshots.log"

    LOGGER.info("Installing Home Assistant requirements")
    await _run(
        sys.executable,
        str(TOOLS_DIR / "install_requirements.py"),
        "--config",
        str(config_dir),
    )

    LOGGER.info("Starting Home Assistant on %s (log: %s)", url, log_path)
    with log_path.open("w") as log:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "homeassistant",
            "--config",
            str(config_dir),
            stdout=log,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            try:
                await _wait_until_up(url, process)
            except RuntimeError as err:
                # The log is deleted with the temporary directory, so show it now
                msg = f"{err}\nLast lines of the Home Assistant log:\n{_tail(log_path)}"
                raise RuntimeError(msg) from err
            yield url
        finally:
            await _stop(process)


async def _stop(process: asyncio.subprocess.Process) -> None:
    """Stop a process unless it has already exited."""
    if process.returncode is not None:
        return
    with contextlib.suppress(ProcessLookupError):
        process.terminate()
        try:
            async with asyncio.timeout(30):
                await process.wait()
        except TimeoutError:
            process.kill()
            await process.wait()


def _tail(path: Path, lines: int = LOG_TAIL_LINES) -> str:
    return "\n".join(path.read_text(errors="replace").splitlines()[-lines:])


async def _run(*args: str) -> None:
    """Run a command to completion, raising if it fails."""
    process = await asyncio.create_subprocess_exec(*args)
    if await process.wait() != 0:
        msg = f"Command failed: {' '.join(args)}"
        raise RuntimeError(msg)


async def _wait_until_up(url: str, process: asyncio.subprocess.Process) -> None:
    async with aiohttp.ClientSession() as session:
        try:
            async with asyncio.timeout(STARTUP_TIMEOUT_SEC):
                await _poll_until_up(session, url, process)
        except TimeoutError as err:
            msg = f"Home Assistant did not start within {STARTUP_TIMEOUT_SEC}s."
            raise RuntimeError(msg) from err


async def _poll_until_up(
    session: aiohttp.ClientSession, url: str, process: asyncio.subprocess.Process
) -> None:
    while True:
        if process.returncode is not None:
            msg = (
                "Home Assistant exited during startup "
                f"(exit code {process.returncode})."
            )
            raise RuntimeError(msg)
        with contextlib.suppress(aiohttp.ClientError):
            async with session.get(f"{url}/api/onboarding") as response:
                if response.status == 200:  # noqa: PLR2004
                    return
        await asyncio.sleep(1)


async def _onboard(url: str, session: aiohttp.ClientSession) -> Instance:
    """Create the owner account and finish onboarding."""
    async with session.post(
        f"{url}/api/onboarding/users",
        json={
            "client_id": CLIENT_ID,
            "name": "Screenshots",
            "username": USERNAME,
            "password": PASSWORD,
            "language": "en",
        },
    ) as response:
        response.raise_for_status()
        auth_code = (await response.json())["auth_code"]

    async with session.post(
        f"{url}/auth/token",
        data={
            "grant_type": "authorization_code",
            "code": auth_code,
            "client_id": CLIENT_ID,
        },
    ) as response:
        response.raise_for_status()
        token = (await response.json())["access_token"]

    instance = Instance(url=url, token=token, session=session)
    await instance.rest("POST", "/api/onboarding/core_config")
    await instance.rest("POST", "/api/onboarding/analytics")
    await instance.rest(
        "POST",
        "/api/onboarding/integration",
        json={"client_id": CLIENT_ID, "redirect_uri": CLIENT_ID},
    )
    # Keep the HTTP settings from configuration.yaml, so the UI does not ask
    await _websocket(instance, {"type": "http/config/promote"})
    await _wait_until_running(instance)
    return instance


async def _wait_until_running(instance: Instance) -> None:
    """Wait for startup to finish, so the UI shows no startup notices."""
    async with asyncio.timeout(STARTUP_TIMEOUT_SEC):
        while True:
            (config,) = await _websocket(instance, {"type": "get_config"})
            if config["state"] == "RUNNING":
                return
            await asyncio.sleep(1)


async def _websocket(instance: Instance, *messages: dict[str, Any]) -> list[Any]:
    """Send websocket commands in order and return their results."""
    results = []
    async with instance.session.ws_connect(f"{instance.url}/api/websocket") as ws:
        await ws.receive_json()  # auth_required
        await ws.send_json({"type": "auth", "access_token": instance.token})
        await ws.receive_json()  # auth_ok
        for message_id, message in enumerate(messages, start=1):
            await ws.send_json({"id": message_id, **message})
            while (reply := await ws.receive_json())["id"] != message_id:
                pass
            if not reply["success"]:
                msg = f"Websocket command failed: {message} -> {reply}"
                raise RuntimeError(msg)
            results.append(reply["result"])
    return results


async def _add_device(instance: Instance, switch_port: int) -> tuple[str, str, str]:
    """Add the switch the way a user would; return entry, device, entity IDs."""
    flow = await instance.rest(
        "POST", "/api/config/config_entries/flow", json={"handler": "tesmart"}
    )
    result = await instance.rest(
        "POST",
        f"/api/config/config_entries/flow/{flow['flow_id']}",
        json={"ip_address": "127.0.0.1", "advanced": {"port": switch_port}},
    )
    result = await _wait_for_progress(instance, result)
    if result.get("type") != "create_entry":
        msg = f"Config flow did not create an entry: {result}"
        raise RuntimeError(msg)
    entry_id = result["result"]["entry_id"]

    # What the user sets in the dialog shown after the config flow
    area, devices, entities = await _websocket(
        instance,
        {"type": "config/area_registry/create", "name": AREA_NAME},
        {"type": "config/device_registry/list"},
        {"type": "config/entity_registry/list"},
    )
    device_id = next(
        device["id"] for device in devices if entry_id in device["config_entries"]
    )
    entity_ids = [
        entity["entity_id"]
        for entity in entities
        if entity["config_entry_id"] == entry_id
    ]
    media_player = next(e for e in entity_ids if e.startswith("media_player."))
    await _websocket(
        instance,
        {
            "type": "config/device_registry/update",
            "device_id": device_id,
            "name_by_user": DEVICE_NAME,
            "area_id": area["area_id"],
        },
    )
    # Saving the options reloads the entry, which would log every entity
    # becoming "Unknown" in the device's Activity, so don't record it
    await instance.rest("POST", "/api/services/recorder/disable")
    await _set_source_aliases(instance, entry_id, media_player)
    await instance.rest("POST", "/api/services/recorder/enable")

    # Set every configuration entity, so the device page shows their states
    # and some activity, rather than "unknown"
    await instance.rest(
        "POST",
        "/api/services/switch/turn_off",
        json={"entity_id": [e for e in entity_ids if e.startswith("switch.")]},
    )
    await instance.rest(
        "POST",
        "/api/services/select/select_option",
        json={
            "entity_id": [e for e in entity_ids if e.startswith("select.")],
            "option": LED_TIMEOUT_SHOWN,
        },
    )
    return entry_id, device_id, media_player


async def _wait_for_progress(
    instance: Instance, result: dict[str, Any]
) -> dict[str, Any]:
    """Return a config flow's next result once its progress step has finished."""
    async with asyncio.timeout(STARTUP_TIMEOUT_SEC):
        while result.get("type") == "progress":
            await asyncio.sleep(0.5)
            result = await instance.rest(
                "GET", f"/api/config/config_entries/flow/{result['flow_id']}"
            )
    return result


async def _set_source_aliases(
    instance: Instance, entry_id: str, media_player: str
) -> None:
    """Set source aliases in the options flow, then wait for the entry to reload."""
    flow = await instance.rest(
        "POST", "/api/config/config_entries/options/flow", json={"handler": entry_id}
    )
    result = await instance.rest(
        "POST",
        f"/api/config/config_entries/options/flow/{flow['flow_id']}",
        json={"source_alias": SOURCE_ALIASES_SHOWN},
    )
    if result.get("type") != "create_entry":
        msg = f"Options flow did not save the options: {result}"
        raise RuntimeError(msg)

    # Saving the options reloads the entry; wait until the aliases show
    aliases = set(SOURCE_ALIASES_SHOWN.values())
    async with asyncio.timeout(STARTUP_TIMEOUT_SEC):
        while True:
            with contextlib.suppress(aiohttp.ClientResponseError):
                state = await instance.rest("GET", f"/api/states/{media_player}")
                if aliases <= set(state["attributes"].get("source_list", [])):
                    return
            await asyncio.sleep(1)


@contextlib.asynccontextmanager
async def _browser_page(instance: Instance) -> AsyncGenerator[Page]:
    """Open a logged-in browser page in dark mode."""
    tokens = {
        "access_token": instance.token,
        "token_type": "Bearer",
        "expires_in": 1800,
        "hassUrl": instance.url,
        "clientId": CLIENT_ID,
        "refresh_token": "",
    }
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            context = await browser.new_context(
                viewport=VIEWPORT,
                color_scheme="dark",
                device_scale_factor=2,
                timezone_id=TIME_ZONE,
            )
            context.set_default_timeout(UI_TIMEOUT_MS)
            # Same shape the frontend stores after a login
            await context.add_init_script(
                "localStorage.setItem('hassTokens', JSON.stringify("
                f"{{...{json.dumps(tokens)}, expires: Date.now() + 1800000}}));"
            )
            yield await context.new_page()
        finally:
            await browser.close()


async def _settle(page: Page) -> None:
    """Move the pointer out of the way and let animations finish."""
    await page.mouse.move(0, 0)
    await page.wait_for_timeout(1000)


async def _capture_configure(page: Page, url: str, path: Path) -> None:
    """Config flow form, filled in, with its advanced settings open."""
    await page.goto(f"{url}/config/integrations/dashboard/add?domain=tesmart")
    await page.get_by_role("button", name="OK").click()
    flow = page.locator("dialog-data-entry-flow")
    await flow.get_by_text("Advanced", exact=True).click()
    await flow.locator("ha-form input").first.fill(SWITCH_IP_SHOWN)
    await _settle(page)
    await flow.locator("dialog[open]").screenshot(path=path)


async def _capture_reconfigure(page: Page, url: str, entry_id: str, path: Path) -> None:
    """Reconfigure form, opened from the entry's menu, with a new address."""
    await page.goto(f"{url}/config/integrations/integration/tesmart")
    entry = page.locator(f"ha-config-entry-row[data-entry-id='{entry_id}']")
    # The entry's own menu comes first; its device rows have menus too
    await entry.get_by_role("button", name="Menu").first.click()
    await page.get_by_role("menuitem", name="Reconfigure").click()
    flow = page.locator("dialog-data-entry-flow")
    inputs = flow.locator("ha-form input")
    await inputs.nth(0).fill(SWITCH_IP_SHOWN)
    # The advanced section is already open, since the entry has a port
    await inputs.nth(1).fill(SWITCH_PORT_SHOWN)
    await _settle(page)
    await flow.locator("dialog[open]").screenshot(path=path)


async def _capture_device_info(
    page: Page, url: str, device_id: str, path: Path
) -> None:
    """Device page, without the sidebar and toolbar."""
    await page.goto(f"{url}/config/devices/device/{device_id}")
    await page.get_by_text(f"{SWITCH_INPUTS}x1 Media Switch").wait_for()
    await _settle(page)
    # The page layout; cards can contain containers of their own
    layout = page.locator("ha-config-device-page div.container").first
    await layout.screenshot(path=path)


async def _capture_source_select(
    page: Page, url: str, entity_id: str, path: Path
) -> None:
    """More-info dialog with the source list open."""
    await page.goto(f"{url}/lovelace/0?more-info-entity-id={entity_id}")
    dialog = page.locator("ha-more-info-dialog")
    await dialog.locator("#source-button").click()
    sources = dialog.locator("ha-picker-combo-box")
    await sources.get_by_text(SOURCE_ALIASES_SHOWN["1"], exact=True).wait_for()
    await _settle(page)
    await page.screenshot(
        path=path,
        clip=_union(
            await _box(dialog.get_by_role("dialog", name=DEVICE_NAME)),
            await _box(sources),
        ),
    )


async def _box(locator: Locator) -> FloatRect:
    box = await locator.bounding_box()
    if box is None:
        msg = f"Element is not visible: {locator}"
        raise RuntimeError(msg)
    return box


def _union(*boxes: FloatRect) -> FloatRect:
    left = min(box["x"] for box in boxes)
    top = min(box["y"] for box in boxes)
    right = max(box["x"] + box["width"] for box in boxes)
    bottom = max(box["y"] + box["height"] for box in boxes)
    return {"x": left, "y": top, "width": right - left, "height": bottom - top}


async def capture(output_dir: Path) -> None:
    """Capture all screenshots into `output_dir`, which must exist."""
    with tempfile.TemporaryDirectory(prefix="tesmart-screenshots-") as config_dir:
        async with (
            _simulated_switch(Path(config_dir)) as switch_port,
            _home_assistant(Path(config_dir)) as url,
            aiohttp.ClientSession() as session,
        ):
            instance = await _onboard(url, session)
            entry_id, device_id, entity_id = await _add_device(instance, switch_port)

            async with _browser_page(instance) as page:
                LOGGER.info("Capturing screenshots into %s", output_dir)
                await _capture_configure(page, url, output_dir / "configure.png")
                await _capture_device_info(
                    page, url, device_id, output_dir / "device_info.png"
                )
                await _capture_source_select(
                    page, url, entity_id, output_dir / "source_select.png"
                )
                await _capture_reconfigure(
                    page, url, entry_id, output_dir / "reconfigure.png"
                )


def main() -> None:
    """Parse arguments and capture the screenshots."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Where to write the images (default: {DEFAULT_OUTPUT_DIR})",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    asyncio.run(capture(args.output_dir))
    LOGGER.info("Done.")


if __name__ == "__main__":
    main()
