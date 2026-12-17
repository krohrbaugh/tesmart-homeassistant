#!/usr/bin/env bash
#
# Define variables shared across scripts
#
set -e
set -o pipefail

if [ -z ${PROJECT_DIR+x} ]; then
  PROJECT_DIR="$(git rev-parse --show-toplevel)"
fi

if [ -z ${SCRIPT_ROOT+x} ]; then
  SCRIPT_ROOT="$PROJECT_DIR/scripts"
fi

if [ -z ${SHARED_ROOT+x} ]; then
  SHARED_ROOT="$SCRIPT_ROOT/shared"
fi

if [ -z ${VENV_DIR+x} ]; then
  VENV_DIR="$PROJECT_DIR/.venv"
fi
