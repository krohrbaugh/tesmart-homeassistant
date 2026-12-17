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
