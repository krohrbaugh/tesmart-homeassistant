# TESmart Integration

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

![Project Maintenance][maintenance-shield]

[![Community Forum][forum-shield]][forum]

_Home Assistant integration for [TESmart media switches][tesmart-integration] via
TCP._

**This integration will set up the following platforms.**

Platform | Description
-- | --
`media_player` | Select media source.
`switch` | Configure [buzzer](README.md#buzzer-and-led-timeout-settings).
`select` | Configure [LED timeout](README.md#buzzer-and-led-timeout-settings).

## Prerequisites

Before installing the integration in Home Assistant (HA), you'll need to:

1. Confirm that your TESmart switch uses [Hex protocol][hex] for its control
protocol. This should be outlined in your device's manual.
1. Ensure that your TESmart switch is assigned a static IP by your router.
1. Ensure that your TESmart switch is configured to use that static IP. Most
switches are _not_ configured to use [DHCP][dhcp] by default, and require
configuring via software. This should also be outlined in your device's manual.
1. Ensure that your TESmart switch is reachable via the IP that you have
configured for it.

<!-- ha-marketplace:exclude-start -->
## Installation

[![Open your Home Assistant instance and open this repository in the Marketplace.][marketplace-badge]][marketplace-link]

1. Click the button above to open this repository in the Home Assistant
Marketplace. Alternatively, you can open the Marketplace in your Home
Assistant instance, and search for "TESmart".
1. Click "Install".
1. Once it's installed, click the button below to add your TESmart switch. A
first install doesn't need a restart.

[![Open your Home Assistant instance and start setting up TESmart.][setup-badge]][setup-link]

Updates appear in "Settings" -> "Updates". Restart Home Assistant after
updating or uninstalling the integration.
<!-- ha-marketplace:exclude-end -->

## Configuration of a device is done in the UI

1. In the HA UI go to "Settings" -> "Devices & Services", then click "+ Add
Integration" and search for "TESmart"
1. Click on _TESmart_, and the device configuration form appears.
1. Fill out the form with the IP address (or hostname) you configured for the
TESmart switch. The [port and timeout](#port-and-timeout) under "Advanced" are
optional.

    <img src="/assets/images/configure.png" width="300">

    **Figure 1:** New device configuration form.

1. Click "Submit" to create the device. HA shows its progress while it connects to
the switch and detects its inputs. If successful, it shows a dialog where you can
name the device and assign it to an Area. Entity IDs are generated from these,
so a switch named "KVM" in the "Office" area becomes `media_player.office_kvm`.
1. The integration entry is titled _TESmart_. To tell several switches apart on
the integration's page, rename an entry from its menu.

## Device operation

1. Click on the _TESmart_ integration to view configured devices.
1. Click the device link under the name of the TESmart switch to view the device
information page.

    <img src="/assets/images/device_info.png" width="700">

    **Figure 2:** Configured device information page.

1. Click on the device name under the "Controls" section to show the device
dialog. Click the source button, select an input from the list and confirm that
your switch changed inputs.

    <img src="/assets/images/source_select.png" width="300">

    **Figure 3:** Device source selection interface.

Once you've confirmed that your switch is working correctly, consider adding
source selection to some of your automations, such as part of a universal remote
control activity.

### Input changes in the activity log

Each input change is added to Home Assistant's activity log, such as "Source →
Gaming PC", along with the user or automation that caused it. A change with no
cause was made outside Home Assistant, such as on the switch itself. It's logged
at the next poll, so its time is approximate.

### Buzzer and LED timeout settings

TESmart devices using the hex protocol can't report their buzzer or LED timeout
settings. To compensate for this, Home Assistant shows the last value it sent
instead:

- Each setting is `unknown` until you first set it from Home Assistant.
- The last value sent is kept when Home Assistant restarts, even if the switch is
offline at the time.
- Changes made outside Home Assistant, such as on the switch itself, don't update
in Home Assistant.
- The buzzer shows separate on and off buttons instead of a toggle, since the
state is assumed, allowing you to set the desired state with one click.

## Configuration options

Click "Configure" on the device's integration entry to change:

- **Input alias:** Sets an alias for an input. Aliased inputs appear by name in
the source list. Automations can select a source by number or alias.
- **Polling interval:** (default: 30 seconds) Sets how frequently the device state is
updated by Home Assistant.

### Changing a device's address

If a switch gets a new IP address, hostname or port, update it in place rather
than removing and re-adding the device:

1. In "Settings" -> "Devices & Services", click on the _TESmart_ integration.
1. Open the device entry's ⋮ menu and choose "Reconfigure".
1. Enter the new IP address (or hostname). The
[port and timeout](#port-and-timeout) are under "Advanced".

    <img src="/assets/images/reconfigure.png" width="300">

    **Figure 4:** Device reconfiguration form.

1. Click "Submit". Home Assistant checks that it can reach the switch at the
new address, then saves it and reloads the device. Aliases, the polling interval
and entities are all kept, so automations keep working.

Home Assistant detects how many inputs a switch has by selecting each one in
turn, so the connected displays briefly switch inputs. This happens once when
you add a device and again whenever you reconfigure it, not on restarts or
reloads. If the input count shown for a device is wrong, reconfigure it with
the same address to detect the count again.

### Port and timeout

These are under "Advanced" when you add or reconfigure a device. Leave them empty
to use the defaults.

- **Port:** (default: 5000) The TCP port that the switch listens on.
- **Timeout:** (default: 0.5 seconds) How long to wait for the switch to accept a
connection, and for each reply, from 0.25 to 2 seconds. Try a longer timeout, such
as 1 second, if your network is slow and the switch can't be added or is often
unavailable. A longer timeout makes detecting inputs slower: with 2 seconds, it
takes about 26 seconds for a switch with 4 inputs. It also takes longer to notice
that a switch is offline.

<!-- ha-marketplace:exclude-start -->
## Development workflow

Project workflow scripts will create a Python virtual environment in `.venv` and
manage the development container using the `devcontainer` CLI (see below).

To use the following scripts, ensure you have these prerequisites installed:

- [Python 3.14.2+][python-install] (the minimum that the pinned Home Assistant
  version requires; `.tool-versions` sets it for asdf and CI, and
  `script/check --all` checks that every setting agrees)
- [docker][docker-install]
- [devcontainer CLI][devcontainer-install]
- [shellcheck][shellcheck-install]

Unit tests, linting, formatting and type checking can all be run outside or
within the container, but the Home Assistant development instance itself should
be run from the container.

```sh
# Bootstrap Python virtual environment (.venv) and devcontainer using CLI
script/bootstrap

# Activate virtual environment
.venv/bin/activate

# Install Python dependencies
script/setup

# Run unit tests
script/test

# Lint, format and type check
script/check

# Also check Python version settings and lint scripts (CI always runs both)
script/check --all

# Recapture the screenshots in assets/images (runs in container)
script/screenshots

# Shell in container
script/console

# Run Home Assistant instance in container => https://localhost:8123
script/server

# Run teeheesmart's simulated switch in container, for testing without a real one;
# add it to Home Assistant with IP address 127.0.0.1 and port 5000
script/fake_switch

# Rebuild devcontainer (required after editing .devcontainer.json)
script/rebuild

# Destroy Python virtual environment and devcontainer
script/nuke
```

### Container operations

To run a development Home Assistant instance itself, use the development
container specified in `.devcontainer.json`. This is most easily done using
either the `devcontainer` CLI tool, or VS Code.

#### `devcontainer` CLI (recommended)

With the `devcontainer` CLI tool installed ([documentation][devcontainer-docs]):

```sh
# Start an interactive shell within the container
script/console

# Start the development instance of Home Assistant @ http://localhost:8123
script/server

# Rebuild devcontainer (required after editing .devcontainer.json)
script/rebuild

# Stop the container
script/stop
```

#### VS Code

Open the project directory in VS Code. It should detect `.devcontainer.json`
and ask to build a container and re-open the workspace from inside it. Do that.

You can also manually build the container by selecting "Dev Container: Open
Workspace in Container" from the Command Palette.

## Contributions welcome

If you want to contribute to this please read the
[Contribution guidelines](CONTRIBUTING.md).
<!-- ha-marketplace:exclude-end -->

***

[commits]: https://github.com/krohrbaugh/tesmart-homeassistant/commits/main
[commits-shield]: https://img.shields.io/github/commit-activity/y/krohrbaugh/tesmart-homeassistant.svg?style=for-the-badge
[devcontainer-docs]: https://code.visualstudio.com/docs/devcontainers/devcontainer-cli
[devcontainer-install]: https://github.com/devcontainers/cli
[dhcp]: https://en.wikipedia.org/wiki/Dynamic_Host_Configuration_Protocol
[docker-install]: https://docs.docker.com/engine/install/
[forum]: https://community.home-assistant.io/
[forum-shield]: https://img.shields.io/badge/community-forum-brightgreen.svg?style=for-the-badge
[hex]: https://support.tesmart.com/hc/en-us/article_attachments/10269851662361
[license-shield]: https://img.shields.io/github/license/krohrbaugh/tesmart-homeassistant.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-Kevin%20Rohrbaugh%20%40krohrbaugh-blue.svg?style=for-the-badge
[marketplace-badge]: https://my.home-assistant.io/badges/marketplace_repository.svg
[marketplace-link]: https://my.home-assistant.io/redirect/marketplace_repository/?owner=krohrbaugh&repository=tesmart-homeassistant&category=integration
[python-install]: https://www.python.org/downloads/
[releases]: https://github.com/krohrbaugh/tesmart-homeassistant/releases
[releases-shield]: https://img.shields.io/github/release/krohrbaugh/tesmart-homeassistant.svg?style=for-the-badge
[setup-badge]: https://my.home-assistant.io/badges/config_flow_start.svg
[setup-link]: https://my.home-assistant.io/redirect/config_flow_start/?domain=tesmart
[shellcheck-install]: https://github.com/koalaman/shellcheck
[tesmart-integration]: https://github.com/krohrbaugh/tesmart-homeassistant
