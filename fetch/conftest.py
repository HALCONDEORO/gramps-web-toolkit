# keeps fetch/ on sys.path so the tests import gwt_fetch without installing it
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))

import pytest


@pytest.fixture(autouse=True)
def _pace_in_a_temp_folder(monkeypatch):
    """The per-host pace lives in a file: a test must never read the one the machine recorded, nor write it."""
    with tempfile.TemporaryDirectory() as folder:
        monkeypatch.setenv('GWT_PACE_DIR', folder)
        yield
