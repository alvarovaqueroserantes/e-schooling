"""The DEV stack's command worker, checked without Docker.

The legacy API adds material by submitting a `process_source` command and
waiting up to five minutes for a worker to run it. `docker-compose.eschooling.yml`
once ran no worker, so every page, document or transcript added from the product
waited those five minutes and failed with a 500. These tests keep the worker in
the file for as long as the API waits for one. LIVE's worker, and the network it
must stay on, are pinned in `test_live_stack.py`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from test_live_stack import LIVE, WORKER_COMMAND, WORKER_HEALTHCHECK

ROOT = Path(__file__).resolve().parents[2]
DEV = ROOT / "docker-compose.eschooling.yml"
SOURCES_ROUTER = ROOT / "api" / "routers" / "sources.py"
SOURCE_COMMANDS = ROOT / "commands" / "source_commands.py"
COMMANDS_PACKAGE = ROOT / "commands" / "__init__.py"


@pytest.fixture(scope="module")
def dev() -> dict:
    return yaml.safe_load(DEV.read_text(encoding="utf-8"))


def test_the_api_still_waits_for_a_worker_to_process_a_source():
    # The reason the stacks run a worker. If the API stops waiting, look at the
    # stacks again before removing it.
    router = SOURCES_ROUTER.read_text(encoding="utf-8")
    assert "execute_command_sync" in router
    assert '"process_source"' in router
    # And the module the worker imports is the one that registers that command.
    assert re.search(r'@command\(\s*"process_source"', SOURCE_COMMANDS.read_text(encoding="utf-8"))
    assert "from .source_commands import process_source_command" in COMMANDS_PACKAGE.read_text(
        encoding="utf-8"
    )
    at = WORKER_COMMAND.index("--import-modules")
    assert WORKER_COMMAND[at + 1] == "commands"
    # One task at a time, as dev-stack.sh runs it: the commands embed on the
    # same GPU the generation uses.
    assert WORKER_COMMAND[WORKER_COMMAND.index("--max-tasks") + 1] == "1"


def test_dev_runs_the_command_worker(dev):
    services = dev["services"]
    worker = services["worker"]
    assert worker["command"] == WORKER_COMMAND
    # The API's image, built by the API alone: two builds of one tag race.
    assert worker["image"] == services["api"]["image"] == "eschooling-python:dev"
    assert "build" not in worker
    # What the API sees, apart from the address it listens on.
    assert worker["env_file"] == services["api"]["env_file"]
    api_environment = [
        entry for entry in services["api"]["environment"] if not entry.startswith("API_HOST=")
    ]
    assert worker["environment"] == api_environment
    # The live code, the image's own virtual environment, and the uploads.
    assert worker["volumes"] == [".:/app", "/app/.venv", "./data:/app/data"]
    # The API applies the migrations first.
    assert worker["depends_on"] == {"api": {"condition": "service_healthy"}}
    assert "ports" not in worker
    assert worker["restart"] == "unless-stopped"
    assert worker["healthcheck"]["test"] == WORKER_HEALTHCHECK


def test_dev_and_live_run_the_same_worker(dev):
    live = yaml.safe_load(LIVE.read_text(encoding="utf-8"))
    for stack in (dev, live):
        worker = stack["services"]["worker"]
        assert worker["command"] == WORKER_COMMAND
        assert worker["healthcheck"]["test"] == WORKER_HEALTHCHECK


def test_the_worker_health_check_cannot_match_itself():
    # `/bin/sh -c` runs the check, and both the shell's command line and grep's
    # carry the pattern. A plain `surreal-commands-worker` would find itself and
    # report a dead worker as healthy; the bracket keeps the text from matching.
    assert WORKER_HEALTHCHECK[0] == "CMD-SHELL"
    check = WORKER_HEALTHCHECK[1]
    found = re.fullmatch(r"grep -qs '([^']+)' /proc/\[0-9\]\*/cmdline", check)
    assert found, check
    pattern = found.group(1)
    # /proc/<pid>/cmdline separates the arguments with NUL bytes.
    worker = "\0".join(
        ["/app/.venv/bin/python", "/app/.venv/bin/surreal-commands-worker", *WORKER_COMMAND[1:]]
    )
    under_init = "\0".join(["/sbin/docker-init", "--", *WORKER_COMMAND])
    assert re.search(pattern, worker)
    assert re.search(pattern, under_init)
    assert not re.search(pattern, "\0".join(["/bin/sh", "-c", check]))
    assert not re.search(pattern, "\0".join(["grep", "-qs", pattern, "/proc/1/cmdline"]))
