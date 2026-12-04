"""terminate-mujoco/status/logs of the MuJoCo sim use robot_body's shared guard (mk/sim_guard.mk) and print the same dry run as before."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import unittest
from pathlib import Path

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import body_folder, needs_body  # noqa: E402
from test_run_split import main_checkout  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECORDED = ROOT / "tests" / "data" / "sim_ctl_dryrun.txt"  # `make -n` output recorded before the move to the shared fragment


def dry_run_text() -> str:
    """The same blocks as the recorded file: one `make -n` per target and release (DOCKER=echo: no docker)."""
    env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ROS_DISTRO")}
    body = body_folder()
    pins = [f"ROBOT_BODY_DIR={body}", f"ROBOT_AGENT_DIR={ROOT.parent / 'robot_agent'}"]
    blocks = []
    for target in ("terminate-mujoco", "status", "logs"):  # `terminate` is by PORT now; run still stops through terminate-mujoco
        for distro in ("humble", "jazzy"):
            out = subprocess.run(["make", "--no-print-directory", "-n", target, "DOCKER=echo", f"ROS_DISTRO={distro}", "SIM=mujoco", *pins],
                                 cwd=ROOT, capture_output=True, text=True, env=env)
            blocks.append(f"### {target} {distro}\n{out.stdout}{out.stderr}")
    text = "".join(blocks)
    # the checkouts as the container sees them: the same names in a worktree and in the main checkout
    for folder, token in ((ROOT, "<CHECKOUT>"), (main_checkout(), "<CHECKOUT>"), (body, "<BODY>")):
        text = text.replace(f"/workdir/{folder.name}", f"/workdir/{token}")
    return text


class SharedSimCtl(unittest.TestCase):
    @needs_body
    def test_dry_run_of_terminate_status_logs_is_unchanged(self):
        self.assertEqual(dry_run_text(), RECORDED.read_text())

    def test_mujoco_mk_takes_the_guard_from_the_shared_fragment(self):
        text = (ROOT / "mk" / "mujoco.mk").read_text()
        self.assertIn("SIM_CALL_mujoco", text)  # the shared flow guards and runs terminate, status and logs
        self.assertNotIn("terminate-mujoco:", text)
        self.assertNotIn("IS_RUNNING =", text)  # the test for "container is running" is defined once, in robot_body

    def test_missing_fragment_says_where_to_look(self):
        env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS")}
        out = subprocess.run(["make", "--no-print-directory", "-n", "status", "SIM=mujoco", "DOCKER=echo", "ROBOT_BODY_DIR=/nonexistent"],
                             cwd=ROOT, capture_output=True, text=True, env=env)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("ROBOT_BODY_DIR", out.stderr)  # names the variable to set


if __name__ == "__main__":
    unittest.main()
