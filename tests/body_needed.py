"""Tests that need the shared repo robot_body: skip with one clear message, or fail when REQUIRE_ROBOT_BODY=1.

Without robot_body the Makefile cannot include its guard fragment (mk/sim_guard.mk), so every test that runs
`make -n run|terminate|status|logs` would fail for the same reason. They say so once and skip instead; `make ci`
sets REQUIRE_ROBOT_BODY=1, so a missing robot_body is a failure there, never a silent skip.
"""
import importlib.util
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELP = "robot_body not found: set ROBOT_BODY_DIR=<folder that holds the package robot_body> (until robot_body's integration branch is merged, use its worktree)"


def body_folder(env=None):
    """The folder the Makefile would use (ROBOT_BODY_DIR, else the importable package, else ../robot_body), or None when it lacks the fragment."""
    env = os.environ if env is None else env  # tests pass a dict
    if env.get("ROBOT_BODY_DIR"):  # the explicit choice wins
        folder = Path(env["ROBOT_BODY_DIR"])
    else:
        spec = importlib.util.find_spec("robot_body")  # PYTHONPATH or an install
        folder = Path(spec.origin).parents[1] if spec and spec.origin else ROOT.parent / "robot_body"
    return folder if (folder / "mk" / "sim_guard.mk").is_file() and (folder / "robot_body").is_dir() else None


def needs_body(target, env=None):
    """Class or test decorator: run when robot_body is there; else skip with HELP, or fail with HELP under REQUIRE_ROBOT_BODY=1."""
    env = os.environ if env is None else env
    if body_folder(env) is not None:  # present: nothing changes
        return target
    if env.get("REQUIRE_ROBOT_BODY") == "1":  # CI: a missing base repo is a failure
        def missing(self):
            self.fail(HELP)
        return _replace_tests(target, missing)
    return unittest.skip(HELP)(target)


def _replace_tests(target, body):
    """Give a test function, or every test_* method of a class, the body `body` (used to fail with one message)."""
    if isinstance(target, type):
        for name in [n for n in dir(target) if n.startswith("test_")]:
            setattr(target, name, body)
        return target
    return body
