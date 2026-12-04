"""Runs when a test is named as part of the package (`-m unittest tests.test_x`, a file path, pytest): put the
helpers next to the tests on the path and install the guard against live services."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline_guard  # noqa: E402, F401
