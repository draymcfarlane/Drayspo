"""Shared test setup: Studio's folder on sys.path and a throwaway data folder per test."""
import os
import sys
from pathlib import Path

import pytest

STUDIO_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDIO_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(autouse=True)
def studio_home(tmp_path, monkeypatch):
    home = tmp_path / "studio-home"
    monkeypatch.setenv("DRAYSPO_STUDIO_HOME", str(home))
    return home
