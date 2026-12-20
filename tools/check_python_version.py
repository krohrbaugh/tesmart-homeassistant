"""
Check that the project's Python version settings match Home Assistant's.

The pinned Home Assistant version's minimum Python (its `Requires-Python`)
sets the Python version everywhere in the project. This compares that minimum,
read from the installed `homeassistant` package, with every setting that has to
follow it, and exits with an error listing the ones that don't:

    python3 tools/check_python_version.py

`scripts/check --all` and the Check workflow run it.
"""

import json
import re
import sys
import tomllib
from dataclasses import dataclass
from importlib.metadata import metadata
from pathlib import Path

from packaging.specifiers import SpecifierSet
from packaging.version import Version

PROJECT_DIR = Path(__file__).resolve().parent.parent

DEVCONTAINER_PYTHON_FEATURE = "ghcr.io/devcontainers/features/python:1"
README_PYTHON_PATTERN = re.compile(r"\[Python (?P<version>[0-9.]+)\+\]")
TOOL_VERSIONS_PYTHON_PATTERN = re.compile(r"^python\s+(?P<version>\S+)", re.MULTILINE)
TOOL_VERSIONS = ".tool-versions"
WORKFLOW_PYTHON_PATTERN = re.compile(
    r"^\s*(?P<key>python-version(?:-file)?):\s*(?P<value>.*?)\s*$", re.MULTILINE
)


@dataclass(frozen=True)
class Mismatch:
    """A setting that doesn't match Home Assistant's minimum Python."""

    path: str
    found: str
    expected: str


def minimum_python() -> Version:
    """Lowest Python version the installed Home Assistant supports."""
    requires_python = metadata("homeassistant")["Requires-Python"]
    minimums = [
        Version(spec.version)
        for spec in SpecifierSet(requires_python)
        if spec.operator in {">=", "~="}
    ]
    if not minimums:
        msg = f"homeassistant's Requires-Python has no minimum: {requires_python}"
        raise ValueError(msg)
    return max(minimums)


def _read(path: str) -> str:
    return (PROJECT_DIR / path).read_text(encoding="utf-8")


def _tool_versions(minimum: Version) -> Mismatch | None:
    path = TOOL_VERSIONS
    expected = f"{minimum.major}.{minimum.minor}.x, at least {minimum}"
    match = TOOL_VERSIONS_PYTHON_PATTERN.search(_read(path))
    if match is None:
        return Mismatch(path, "no python line", expected)
    found = Version(match["version"])
    if found.release[:2] != minimum.release[:2] or found < minimum:
        return Mismatch(path, str(found), expected)
    return None


def _devcontainer(minor: str) -> Mismatch | None:
    path = ".devcontainer.json"
    features = json.loads(_read(path)).get("features", {})
    found = features.get(DEVCONTAINER_PYTHON_FEATURE, {}).get("version")
    if found != minor:
        return Mismatch(path, str(found), minor)
    return None


def _ruff(minimum: Version) -> Mismatch | None:
    path = ".ruff.toml"
    expected = f"py{minimum.major}{minimum.minor}"
    found = tomllib.loads(_read(path)).get("target-version")
    if found != expected:
        return Mismatch(path, str(found), expected)
    return None


def _pyrefly(minor: str) -> Mismatch | None:
    path = "pyrefly.toml"
    found = tomllib.loads(_read(path)).get("python-version")
    if found != minor:
        return Mismatch(path, str(found), minor)
    return None


def _readme(minimum: Version) -> Mismatch | None:
    path = "README.md"
    expected = f"Python {minimum}+"
    match = README_PYTHON_PATTERN.search(_read(path))
    found = f"Python {match['version']}+" if match else "no Python prerequisite"
    if found != expected:
        return Mismatch(path, found, expected)
    return None


def _workflows() -> list[Mismatch]:
    expected = f'python-version-file: "{TOOL_VERSIONS}"'
    mismatches: list[Mismatch] = []
    for workflow in sorted((PROJECT_DIR / ".github" / "workflows").glob("*.yml")):
        path = str(workflow.relative_to(PROJECT_DIR))
        for match in WORKFLOW_PYTHON_PATTERN.finditer(
            workflow.read_text(encoding="utf-8")
        ):
            key, value = match["key"], match["value"].strip("\"'")
            if key != "python-version-file" or value != TOOL_VERSIONS:
                mismatches.append(Mismatch(path, f"{key}: {value}", expected))
    return mismatches


def find_mismatches(minimum: Version) -> list[Mismatch]:
    """Every setting that doesn't match `minimum`."""
    minor = f"{minimum.major}.{minimum.minor}"
    checks = [
        _tool_versions(minimum),
        _devcontainer(minor),
        _ruff(minimum),
        _pyrefly(minor),
        _readme(minimum),
    ]
    return [mismatch for mismatch in checks if mismatch] + _workflows()


def main() -> int:
    """Print the result and return the exit code."""
    minimum = minimum_python()
    mismatches = find_mismatches(minimum)
    if not mismatches:
        sys.stdout.write(
            f"Python settings match Home Assistant's minimum ({minimum}).\n"
        )
        return 0
    sys.stderr.write(
        f"Python settings don't match Home Assistant's minimum ({minimum}):\n"
    )
    for mismatch in mismatches:
        sys.stderr.write(
            f"  {mismatch.path}: found {mismatch.found}, expected {mismatch.expected}\n"
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
