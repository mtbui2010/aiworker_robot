"""run_real.sh takes the life of its two servers from robot_body's mk/sh/real_pair.sh; an older robot_body has none.

Fake python that serves files, loopback ports 18214 / 19014: no docker, no robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_real_run_host import DROPPED, RUN_REAL, body_folder, needs_body, script  # noqa: E402

API, SERVICE = 18214, 19014


@needs_body
class Pair(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = self.base = Path(self._tmp.name)
        (base / "www").mkdir()
        for name in ("health", "skills", "safety"):
            (base / "www" / name).write_text("{}")
        py = script(base / "fakepy", 'case "$1" in\n  -c) exit 0;;\n  -m) shift 2; port=""\n'
                    '    while [ $# -gt 0 ]; do [ "$1" = --port ] && port=$2; shift; done\n'
                    '    exec python3 -m http.server "$port" --bind 127.0.0.1 --directory "$FAKE_WWW";;\nesac\n')
        self.env = {k: v for k, v in os.environ.items() if k not in DROPPED and not k.startswith("AIWORKER_")}
        self.env.update(REAL_RUNNER="host", PYTHON=py, FAKE_WWW=str(base / "www"), RUN_OUT=str(base / "out"),
                        AIWORKER_MOTION="http", PORT=str(API), SERVICE_PORT=str(SERVICE), WAIT_S="15",
                        ROS_SETUP=str(base / "none.bash"), ROS_DISTRO="jazzy", RMW_IMPLEMENTATION="rmw_zenoh_cpp",
                        ROS_DOMAIN_ID="30", REAL_ZENOH_ENDPOINT="tcp/127.0.0.1:7447",
                        ROBOT_BODY_DIR=str(body_folder() or ""))

    def body(self, name, pair=None):
        """A folder with robot_body's sim_proc.sh and, when given, a real_pair.sh beside it; returns SIM_PROC_SH."""
        folder = self.base / name
        folder.mkdir()
        shutil.copy(body_folder() / "mk" / "sh" / "sim_proc.sh", folder)
        if pair is not None:
            (folder / "real_pair.sh").write_text(pair)
        return str(folder / "sim_proc.sh")

    def life(self, sim_proc):
        """What a start, a status and a stop say, without pids and times."""
        env = dict(self.env, SIM_PROC_SH=sim_proc)
        said = []
        for verb in ("start", "status", "stop", "stop", "status"):
            ran = subprocess.run(["bash", str(RUN_REAL), verb], capture_output=True, text=True, env=env, timeout=60)
            text = re.sub(r"pid \d+", "pid N", ran.stdout + ran.stderr)
            said.append((verb, ran.returncode, re.sub(r"\d+\.\d s\b", "T s", text)))
        return said

    def test_the_shared_script_beside_sim_proc_is_the_one_used(self):
        said = self.life(self.body("new", "pair_start() { echo shared start; }\npair_stop() { echo shared stop; }\n"
                                          "pair_status() { echo shared status; }\n"))
        # the start may add the script's own note about a missing middleware library
        self.assertEqual([text.splitlines()[0] for _, _, text in said][:3], ["shared start", "shared status", "shared stop"])

    def test_an_older_robot_body_runs_the_pair_as_before(self):
        said = self.life(self.body("old"))
        self.assertEqual([code for _, code, _ in said], [0, 0, 0, 0, 1], said)
        start, status, stop = said[0][2], said[1][2], said[2][2]
        self.assertIn(f"real motion service on :{SERVICE}", start)
        self.assertIn("[time] motion service: T s", start)
        self.assertIn("safety: {}", status)
        self.assertLess(stop.index("stopped API"), stop.index("stopped real motion service"))
        self.assertIn("not running", said[3][2])

    def test_with_and_without_the_shared_script_the_words_are_the_same(self):
        shared = body_folder() / "mk" / "sh" / "real_pair.sh"
        if not shared.is_file():
            self.skipTest("this robot_body has no mk/sh/real_pair.sh")
        self.assertEqual(self.life(self.body("old")), self.life(self.body("new", shared.read_text())))


if __name__ == "__main__":
    unittest.main()
