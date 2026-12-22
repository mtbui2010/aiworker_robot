"""`make run` of the real robot with the motion service inside the API (AIWORKER_MOTION=inproc, asked for).

A fake python that serves files and make dry runs only: no docker, no robot; loopback ports 18213 / 19013."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_real_run_robot_box import RobotPc  # noqa: E402
from test_real_run_host import DROPPED, Fakes, RUN_REAL, body_folder, free, needs_body, run_make, script  # noqa: E402

API, SERVICE = 18213, 19013


@needs_body
class Script(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        (base / "www" / "motion").mkdir(parents=True)
        (base / "www" / "skills").write_text("{}")
        (base / "www" / "motion" / "safety").write_text('{"armed": false}')
        self.out, self.seen = base / "out", base / "seen"
        # `-c` answers the import probe (FAKE_MODULES=no: nothing can be imported together); `-m` records its run and serves
        py = script(base / "fakepy", 'case "$1" in\n  -c) case "$2" in *fastapi*) [ "$FAKE_MODULES" != no ];; *) exit 0;; esac; exit;;\n'
                    '  -m) echo "$2 $AIWORKER_MOTION $AIWORKER_SCENE_URL|$AIWORKER_MOTION_ARGS" >> "$FAKE_SEEN"; echo "$PYTHONPATH" > "$FAKE_SEEN.path"; shift 2; port=""\n'
                    '    while [ $# -gt 0 ]; do [ "$1" = --port ] && port=$2; shift; done\n'
                    '    exec python3 -m http.server "$port" --bind 127.0.0.1 --directory "$FAKE_WWW";;\nesac\n')
        (base / "www" / "health").write_text("{}")
        self.env = {k: v for k, v in os.environ.items() if k not in DROPPED and not k.startswith("AIWORKER_")}
        self.env["AIWORKER_MOTION"] = "inproc"  # these tests ask for it
        (base / "ros.bash").write_text("export PYTHONPATH=/fake/ros/site\n")  # stands for the ROS setup: rclpy's folder
        self.env.update(REAL_RUNNER="host", PYTHON=py, FAKE_WWW=str(base / "www"), FAKE_SEEN=str(self.seen), RUN_OUT=str(self.out),
                        PORT=str(API), SERVICE_PORT=str(SERVICE), WAIT_S="15", ROS_SETUP=str(base / "ros.bash"),
                        ROS_DISTRO="jazzy", RMW_IMPLEMENTATION="rmw_zenoh_cpp", ROS_DOMAIN_ID="30",
                        REAL_ZENOH_ENDPOINT="tcp/127.0.0.1:7447", ROBOT_BODY_DIR=str(body_folder() or ""))
        self.addCleanup(self.call, "stop")

    def call(self, verb, **env):
        return subprocess.run(["bash", str(RUN_REAL), verb], capture_output=True, text=True, env=dict(self.env, **env), timeout=60)

    def test_one_server_starts_with_the_limits_of_the_service(self):
        started = self.call("start")
        self.assertEqual(started.returncode, 0, started.stdout + started.stderr)
        self.assertFalse((self.out / f"real_service_{SERVICE}.pid").exists())
        self.assertTrue(free(SERVICE))
        self.assertIn("/fake/ros/site", Path(str(self.seen) + ".path").read_text())  # the API can import rclpy
        line = self.seen.read_text().strip()
        self.assertTrue(line.startswith("aiworker_robot.serve inproc |"), line)  # no scene url
        for word in ("--profile ffw_sg2", "--step-limit-rad 3.2", "--step-limit-m 0.5", "--max-speed-rad-s 0.5",
                     "--latch-dir", "--kinematics aiworker_robot.real.sg2_kinematics:build"):
            self.assertIn(word, line)
        status = self.call("status")
        self.assertEqual(status.returncode, 0, status.stdout)
        self.assertIn('in the API process; safety: {"armed": false}', status.stdout)
        self.assertNotIn("real motion service", status.stdout)
        self.call("stop")
        time.sleep(1)
        self.assertTrue(free(API))

    def test_it_never_starts_beside_a_motion_service_of_its_own(self):
        other = subprocess.Popen([sys.executable, "-m", "http.server", str(SERVICE), "--bind", "127.0.0.1"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=self._tmp.name)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        for _ in range(50):
            if not free(SERVICE) or subprocess.run(["curl", "-s", "-m", "1", f"http://127.0.0.1:{SERVICE}/"],
                                                   capture_output=True).returncode == 0:
                break
            time.sleep(0.1)
        started = self.call("start")
        self.assertNotEqual(started.returncode, 0)
        self.assertIn("motion service of its own", started.stderr)
        self.assertFalse(self.seen.exists())

    def test_unset_it_starts_two_servers(self):
        started = self.call("start", FAKE_MODULES="no", AIWORKER_MOTION="")  # unset: http, as before
        self.assertEqual(started.returncode, 0, started.stdout + started.stderr)
        self.assertEqual([line.split()[0] for line in self.seen.read_text().splitlines()],
                         ["aiworker_robot.real", "aiworker_robot.serve"])

    def test_asked_for_inproc_without_such_a_python_it_stops(self):
        started = self.call("start", FAKE_MODULES="no", AIWORKER_MOTION="inproc")
        self.assertNotEqual(started.returncode, 0)
        self.assertFalse(self.seen.exists())


@needs_body
class Make(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.f = Fakes(self._tmp.name)

    def test_the_switch_reaches_the_script_in_the_container_and_host_runners(self):
        container = run_make("run", "AIWORKER_MOTION=http", DOCKER=self.f.docker_yes, ROS_SETUP=str(self.f.setup)).stdout
        self.assertIn("-e AIWORKER_MOTION=http", container)
        host = run_make("run", "AIWORKER_MOTION=http", DOCKER=self.f.no_docker, ROS_SETUP=str(self.f.setup), PY=self.f.py_plain)
        self.assertIn("AIWORKER_MOTION=http", host.stdout)

    def test_unset_the_script_decides(self):
        out = run_make("run", DOCKER=self.f.docker_yes, ROS_SETUP=str(self.f.setup)).stdout
        self.assertNotIn("AIWORKER_MOTION", out)

    def test_the_robot_pc_passes_the_switch_into_our_container(self):
        pc = RobotPc(self._tmp.name, "ai_worker")  # runner=robot: docker exec of our own container, run_real.sh as host
        for given, expected in ((("AIWORKER_MOTION=http",), True), ((), False)):
            out = run_make("run", *given, DOCKER=pc.docker, ROS_SETUP=self.f.missing_setup, PY=self.f.py_plain).stdout
            start = [line for line in out.splitlines() if "run_real.sh start" in line][0]
            self.assertIn("REAL_RUNNER=host", start)
            self.assertEqual("AIWORKER_MOTION=http" in start, expected, start)


if __name__ == "__main__":
    unittest.main()
