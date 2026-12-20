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

  # Stop the process, then wait for it, so its shutdown output shows before
  # the prompt returns. Press Ctrl+C again to stop waiting.
  # shellcheck disable=SC2064 # expand the pattern now
  trap "devcontainer exec pkill -f '$pattern' >/dev/null 2>&1 || true; wait" EXIT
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
