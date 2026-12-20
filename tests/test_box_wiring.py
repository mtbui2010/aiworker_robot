"""`make test` / `ci` may run in robot_body's shared sim box (robot_body docs/container_behaviour.md). Dry runs only."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BODY = os.environ.get("ROBOT_BODY_DIR") or str(ROOT.parent / "robot_body")
KIT = os.environ.get("MAKEKIT_DIR") or str(ROOT.parent / "makekit")


def make(*words):
    # DOCKER=false so that no real docker is ever asked
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("MAKE") and k not in ("IN", "SIM", "ENGINE", "ROS_DISTRO", "MFLAGS")}
    done = subprocess.run(
        ["make", "--no-print-directory", *words, "ROBOT_BODY_DIR=%s" % BODY, "MAKEKIT_DIR=%s" % KIT, "DOCKER=false"],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    return done.stdout


@unittest.skipUnless(shutil.which("make") and os.path.isfile(os.path.join(BODY, "mk", "box_part.mk"))
                     and os.path.isfile(os.path.join(KIT, "mk", "parts", "container.mk")),
                     "robot_body with mk/box_part.mk and makekit with the part container are needed")
class BoxWiring(unittest.TestCase):
    def test_test_goes_to_the_box_as_this_member(self):
        out = make("-n", "test", "IN=box")
        for words in ("robot_body.box exec", "--robot 'aiworker'", "make test IN=host"):
            self.assertIn(words, out)

    def test_ci_in_the_box_still_requires_robot_body(self):
        self.assertIn("REQUIRE_ROBOT_BODY='1'", make("-n", "ci", "IN=box"))

    def test_test_stays_on_the_host_when_asked(self):
        out = make("-n", "test", "IN=host")
        self.assertNotIn("robot_body.box", out)
        self.assertIn("unittest discover -s tests", out)

    def test_sim_rate_reaches_the_scene_call_only_when_set(self):
        self.assertIn("-e ROBOT_BODY_SIM_RATE=2", make("-n", "run", "SIM=mujoco", "SIM_RATE=2"))
        self.assertNotIn("ROBOT_BODY_SIM_RATE", make("-n", "run", "SIM=mujoco"))

    def test_help_lists_only_this_repos_goals(self):
        # the files of makekit that are included hold goals this repo does not take from them
        lines = [line.split("\t")[0].strip() for line in make("help").splitlines() if "\t" in line]
        self.assertEqual(lines.count("test"), 1)
        self.assertNotIn("logs", lines)


if __name__ == "__main__":
    unittest.main()
