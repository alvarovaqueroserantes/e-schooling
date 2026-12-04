"""The tests for the eSchooling layer.

They live in `tests/` and not next to the code so the command the project already
documents picks them up (`uv run pytest tests/`), and in their own subdirectory
so it is obvious at a glance that they are not upstream's.

All of them are over pure functions: no database, no network, no models. They run
in milliseconds and test exactly what has broken silently at some point.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for folder in ("e-schooling/tools", "e-schooling/server"):
    path = str(ROOT / folder)
    if path not in sys.path:
        sys.path.insert(0, path)


@pytest.fixture(autouse=True)
def no_model_overrides_from_this_machine(tmp_path_factory, monkeypatch):
    """Whatever tier the machine running the tests is on, the tests start on none.

    Generation reads the model override file on every call (ADR 037), and a
    checkout whose `e-schooling/model-overrides.local.json` carries a tier would
    otherwise send tests that never asked for one looking for a database. Tests
    about the override file point the variable at their own file.
    """
    missing = tmp_path_factory.getbasetemp() / "no-model-overrides.local.json"
    monkeypatch.setenv("ESCHOOLING_MODEL_OVERRIDES", str(missing))
