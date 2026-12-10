"""Integration smoke test — runs scripts/smoke.py against a real headless session."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest

SMOKE = Path(__file__).resolve().parents[1] / "scripts" / "smoke.py"


def _load_smoke():
    spec = importlib.util.spec_from_file_location("smoke", SMOKE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.integration
def test_smoke_end_to_end(tmp_path):
    smoke = _load_smoke()
    assert asyncio.run(smoke.run_smoke(tmp_path))
