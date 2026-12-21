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
`switch` | Configure [buzzer and input auto detection](#buzzer-input-detection-and-led-timeout-settings).
`select` | Configure [LED timeout](#buzzer-input-detection-and-led-timeout-settings).

## Installation

### Prerequisites

Before installing the integration in Home Assistant (HA), you'll need to:

1. Confirm that your TESmart switch uses [Hex protocol][hex] for its control
protocol. This should be outlined in your device's manual.
1. Ensure that your TESmart switch is assigned a static IP by your router.
1. Ensure that your TESmart switch is configured to use that static IP. Most
switches are _not_ configured to use [DHCP][dhcp] by default, and require
configuring via software. This should also be outlined in your device's manual.
1. Ensure that your TESmart switch is reachable via the IP that you have
configured for it.

```sh
ping $IP_OF_SWITCH

# Success :)
# PING $IP_OF_SWITCH ($IP_OF_SWITCH): 56 data bytes
# 64 bytes from $IP_OF_SWITCH: icmp_seq=0 ttl=100 time=1.139 ms
# 64 bytes from $IP_OF_SWITCH: icmp_seq=1 ttl=100 time=1.121 ms

# Failure :(
# PING $IP_OF_SWITCH ($IP_OF_SWITCH): 56 data bytes
# Request timeout for icmp_seq 0
# Request timeout for icmp_seq 0
```

### Install the integration in Home Assistant

#### HACS custom repo

1. From the Home Assistant Community Store (HACS) page, click the triple-dot
menu in the top-right, and select "Custom repositories".
1. Enter the URL to this repository, and select "Integration" in the category
drop-down. Click "Add".
1. The window will reload and show "TESmart Integration" with a trash can next to
it.  This means the custom repository has been added. Close the "Custom
repositories" dialog.
1. In the search box, enter "TESmart", and click on the integration to load the
description.
1. Click "Download" in the lower right corner, then confirm the download in the dialog
that appears.
1. The integration files should download to `custom_components/tesmart`.
1. Restart Home Assistant to activate the integration.

#### Manual install

1. Using your tool of choice, open the directory (folder) for your HA
configuration (where you find `configuration.yaml`).
1. If you do not have a `custom_components` directory (folder) there, you need
to create it.
1. In the `custom_components` directory (folder) create a new folder called
`tesmart`.
1. Download _all_ the files from the `custom_components/tesmart/` directory
(folder) in this repository.
1. Place the files you downloaded in the new directory (folder) you created.
1. Restart Home Assistant

### Configuration of a device is done in the UI

1. In the HA UI go to "Settings" -> "Devices & Services", then click "+ Add
Integration" and search for "TESmart"
1. Click on _TESmart_, and the device configuration form appears.
1. Fill out the form with the IP address (or hostname) you configured for the
TESmart switch. The port is optional.

    <img src="/assets/images/configure.png" width="300">

    **Figure 1:** New device configuration form.

1. Click "Submit" to create the device. If successful, HA shows a dialog where you
can name the device and assign it to an Area. Entity IDs are generated from these,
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

The picture shows the active input's number, and its alias if you've set one in
the integration's options. Each input has its own color.

Once you've confirmed that your switch is working correctly, consider adding
source selection to some of your automations, such as part of a universal remote
control activity.

### Buzzer, input detection, and LED timeout settings

TESmart devices using the hex protocol can't report their buzzer, auto input
detection or LED timeout settings. To compensate for this, Home Assistant shows
the last value it sent instead:

- Each setting is `unknown` until you first set it from Home Assistant.
- The last value sent is kept when Home Assistant restarts, even if the switch is
offline at the time.
- Changes made outside Home Assistant, such as on the switch itself, don't update
in Home Assistant.
- Each switch shows separate on and off buttons instead of a toggle, since the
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
1. Enter the new IP address (or hostname). The port is optional.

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

## Development workflow

Project workflow scripts will create a Python virtual environment in `.venv` and
manage the development container using the `devcontainer` CLI (see below).

To use the following scripts, ensure you have these prerequisites installed:

- [Python 3.14.2+][python-install] (the minimum that the pinned Home Assistant
  version requires; `.tool-versions` sets it for asdf and CI, and
  `scripts/check --all` checks that every setting agrees)
- [docker][docker-install]
- [devcontainer CLI][devcontainer-install]
- [shellcheck][shellcheck-install]

Unit tests, linting, formatting and type checking can all be run outside or
within the container, but the Home Assistant development instance itself should
be run from the container.

```sh
# Bootstrap Python virtual environment (.venv) and devcontainer using CLI
scripts/bootstrap

# Activate virtual environment
.venv/bin/activate

# Install Python dependencies
scripts/setup

# Run unit tests
scripts/test

# Lint, format and type check
scripts/check

# Also check Python version settings and lint scripts (CI always runs both)
scripts/check --all

# Recapture the screenshots in assets/images (runs in container)
scripts/screenshots

# Shell in container
scripts/console

# Run Home Assistant instance in container => https://localhost:8123
scripts/server

# Run a fake switch in container, for testing without a real one; add it to
# Home Assistant with IP address 127.0.0.1 and port 5000
scripts/fake_switch

# Rebuild devcontainer (required after editing .devcontainer.json)
scripts/rebuild

# Destroy Python virtual environment and devcontainer
scripts/nuke
```

### Container operations

To run a development Home Assistant instance itself, use the development
container specified in `.devcontainer.json`. This is most easily done using
either the `devcontainer` CLI tool, or VS Code.

#### `devcontainer` CLI (recommended)

With the `devcontainer` CLI tool installed ([documentation][devcontainer-docs]):

```sh
# Start an interactive shell within the container
scripts/console

# Start the development instance of Home Assistant @ http://localhost:8123
scripts/server

# Rebuild devcontainer (required after editing .devcontainer.json)
scripts/rebuild

# Stop the container
scripts/stop
```

#### VS Code

Open the project directory in VS Code. It should detect `.devcontainer.json`
and ask to build a container and re-open the workspace from inside it. Do that.

You can also manually build the container by selecting "Dev Container: Open
Workspace in Container" from the Command Palette.

## Contributions welcome

If you want to contribute to this please read the
[Contribution guidelines](CONTRIBUTING.md).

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
[python-install]: https://www.python.org/downloads/
[releases]: https://github.com/krohrbaugh/tesmart-homeassistant/releases
[releases-shield]: https://img.shields.io/github/release/krohrbaugh/tesmart-homeassistant.svg?style=for-the-badge
[shellcheck-install]: https://github.com/koalaman/shellcheck
[tesmart-integration]: https://github.com/krohrbaugh/tesmart-homeassistant
