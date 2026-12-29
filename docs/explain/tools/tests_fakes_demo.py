"""The real run of docs/explain/34_tests_fakes_live.md: the guard, one fake-based pick, and three deliberate breaks.

Usage: PYTHONPATH=<robot_body folder>:<robot_agent folder> python docs/explain/tools/tests_fakes_demo.py
No network, no sim, no robot: sockets are only opened to a port this process binds itself, or refused before any send.
The breaks are made in a scratch COPY of the repo (a temp folder); the checkout is never edited.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the repo
sys.path.insert(0, str(ROOT / "tests"))  # fake_arm, offline_guard live in tests/
sys.path.insert(0, str(ROOT))
import offline_guard  # noqa: E402,F401  (installs the guard in this process)
from fake_arm import FakeArm  # noqa: E402
from fake_detector import FakeDetector, seen  # noqa: E402


def part_guard():
    """Part 1: what the guard refuses and what it lets through."""
    print("== 1. the guard")
    print("env AIWORKER_SCENE_URL =", os.environ["AIWORKER_SCENE_URL"])
    print("env ROBOT_LATCH_DIR is a temp folder:", os.environ["ROBOT_LATCH_DIR"].startswith(tempfile.gettempdir()))
    for address in (("127.0.0.1", 21020), ("192.0.2.1", 80)):  # a sim port; a foreign host (the guard refuses before any send)
        try:
            socket.create_connection(address, timeout=1)
            print(address, "-> CONNECTED (bad)")
        except ConnectionRefusedError as err:
            print(address, "->", err)
    with socket.socket() as probe:  # connect_ex reports instead of raising
        print("connect_ex 21021 ->", probe.connect_ex(("127.0.0.1", 21021)), "(111 = ECONNREFUSED)")
    with socket.socket() as server:  # a server this process binds itself is allowed
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.create_connection(server.getsockname(), timeout=1):
            print("own server on port", server.getsockname()[1], "-> connected (allowed)")


def part_fake_pick():
    """Part 2: one pick on the fake arm; every motion is written to `calls`."""
    print("== 2. one pick on FakeArm")
    from aiworker_robot.skills.pick import pick  # noqa: PLC0415  (after the guard)
    case = unittest.TestCase()
    case.addCleanup = lambda fn, *a, **k: None  # the demo ends with the process, no cleanup needed
    arm = FakeArm({"pick_cube": [0.68, 0.22, 0.74]}).install(case)
    out = pick(inputs="cube", trials=1)
    print("pick ->", out["isdone"], "|", out["msg"][:60])
    for call in arm.motions:
        print("  ", call)
    print("motions:", len(arm.motions), "| every call:", len(arm.calls))


def part_fake_detector():
    """Part 2b: the detector card as a fake in sys.modules: no vision server, no robot_agent."""
    print("== 2b. FakeDetector")
    case = unittest.TestCase()
    case.addCleanup = lambda fn, *a, **k: None  # the demo ends with the process
    fake = FakeDetector(lambda words, image: [seen(words, (10, 20, 50, 60), 0.9)] if "cube" in words else []).install(case)
    from robot_agent.core.ai_cards import ai  # noqa: PLC0415  (this is the fake module now)
    answer = ai("detector", "detector").predict(None, "red cube. green ball.", box_threshold=0.35)
    print("detections:", [(d.cls, d.bbox, d.conf) for d in answer.detections])
    print("asked:", fake.asked, "| calls:", fake.calls)


def run_tests(folder, names):
    """Run unittest `names` inside `folder`; the last lines of the output (summary)."""
    env = dict(os.environ)
    env.pop("AIWORKER_SCENE_URL", None)  # the guard sets it again
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", *names], cwd=str(folder), env=env,
                          capture_output=True, text=True, timeout=300)
    lines = [ln for ln in done.stderr.splitlines() if ln.strip()]
    return done.returncode, lines


def edit(path, old, new):
    """Replace `old` by `new` exactly once in the scratch file."""
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new), encoding="utf-8")


def show(title, code, lines, keep=6):
    print(title, "-> exit", code)
    for line in lines[-keep:]:
        print("   ", line[:150])


def part_breaks():
    """Part 3: the same tests in a scratch copy, broken on purpose; they must turn red."""
    print("== 3. broken on purpose, in a scratch copy")
    scratch = Path(tempfile.mkdtemp(prefix="explain34_"))
    copy = scratch / "repo"
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    pick_tests = ["tests.test_pick_hold_check"]
    show("A. untouched copy", *run_tests(copy, pick_tests), keep=3)
    # B: the fake says the fingers always close on nothing, so no pick ever "holds" anything
    edit(copy / "tests" / "fake_arm.py", "HOLD_RAD = 0.6 ", "HOLD_RAD = 1.1 ")
    show("B. fake_arm: HOLD_RAD = CLOSED_RAD", *run_tests(copy, pick_tests + ["tests.test_pick_messages"]), keep=8)
    shutil.copy(ROOT / "tests" / "fake_arm.py", copy / "tests" / "fake_arm.py")  # undo B
    # C: the guard no longer replaces connect; only the test that looks at it runs (it makes no connection)
    edit(copy / "tests" / "offline_guard.py", "    socket.socket.connect = guarded_connect\n", "")
    show("C. guard without the connect patch", *run_tests(copy, ["tests.test_offline_guard.Installed"]), keep=5)
    shutil.copy(ROOT / "tests" / "offline_guard.py", copy / "tests" / "offline_guard.py")  # undo C
    # D: a new test module forgets `import offline_guard`; the scan of the suite names it (no test of it is run)
    (copy / "tests" / "test_forgot_guard.py").write_text("import unittest\n\n\nclass T(unittest.TestCase):\n    pass\n")
    show("D. a test file without the guard import", *run_tests(copy, ["tests.test_offline_guard.EveryTestModuleTest"]),
         keep=6)
    shutil.rmtree(scratch)  # the scratch copy is a temp folder of this run


if __name__ == "__main__":
    part_guard()
    part_fake_pick()
    part_fake_detector()
    part_breaks()
