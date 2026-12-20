#!/usr/bin/env bash
#
# Shared settings for managing the devcontainer via CLI
#
set -e
set -o pipefail

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker CLI not installed."
  exit 1
fi

if ! command -v devcontainer >/dev/null 2>&1; then
  echo "ERROR: devcontainer CLI tool not installed."
  exit 2
fi

if ! command -v jq >/dev/null 2>&1; then
  echo "ERROR: jq CLI not installed."
  exit 3
fi

# Run a command in the container until it exits, and stop it if this script
# exits first. Signals sent to this script never reach a process started with
# `devcontainer exec`, so without this, killing this script (rather than
# pressing Ctrl+C in a terminal) would leave the process running in the
# container. The process gets SIGTERM, which lets it shut down cleanly, and
# this script waits for it to finish.
#
# Usage: devcontainer_exec_until_exit <pkill pattern> <command> [args...]
devcontainer_exec_until_exit() {
  local pattern=$1
  shift

  # shellcheck disable=SC2064 # expand the pattern now
  trap "_devcontainer_stop '$pattern'" EXIT
  trap 'exit 130' INT TERM

  # In the background, so the traps run as soon as a signal arrives, and in
  # its own process group (set -m), so Ctrl+C reaches only this script and
  # the devcontainer CLI stays up until the process has stopped. Its stdin is
  # /dev/null, since a background group can't read from the terminal.
  set -m
  devcontainer exec "$@" </dev/null &
  set +m
  wait $!
}

# Stop processes matching a pattern in the container, then wait for them, so
# their shutdown output shows before the prompt returns. Press Ctrl+C again to
# stop waiting; the pkill runs in its own process group, so it still goes
# through and the process still stops.
_devcontainer_stop() {
  set -m
  devcontainer exec pkill -f "$1" </dev/null >/dev/null 2>&1 &
  set +m
  wait
}
