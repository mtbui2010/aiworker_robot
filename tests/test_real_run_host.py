"""`make run|status|logs` of the REAL robot picks its runner by facts: the container (lab PC) or this host (robot PC).

Everything is faked: a fake docker, a fake python that answers `import rclpy`, a fake ROS setup file. `make -n` shows the
commands without running them; the script test starts two tiny file servers on loopback ports (18210, 19010), never the robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import stat
import sys
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import sys as _sys
_sys.path.insert(0, str(Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import body_folder, needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "sim" / "scripts" / "real_runner.sh"
RUN_REAL = ROOT / "sim" / "scripts" / "run_real.sh"
DROPPED = ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ROS_DISTRO", "SIM", "PORT", "DOCKER", "PY", "ROS_SETUP")


def script(path: Path, text: str) -> str:
    """Write an executable fake command and return its path."""
    path.write_text("#!/bin/bash\n" + text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


class Fakes:
    """A temp folder with a fake docker (answers `container inspect` by DOCKER_HAS), a fake python and a ROS setup file."""

    def __init__(self, tmp: str):
        base = Path(tmp)
        self.docker_yes = script(base / "docker_yes", "exit 0\n")  # the container exists
        self.docker_no = script(base / "docker_no", '[ "$1" = container ] && exit 1\nexit 0\n')  # docker, no container
        self.no_docker = str(base / "no_such_docker")  # a command that does not exist
        # fake pythons: they answer only `import rclpy`; every other call goes to the real interpreter (make's own helpers use PY)
        real = sys.executable
        self.py_rclpy = script(base / "py_rclpy", f'case "$*" in *"import rclpy"*) exit 0;; esac\nexec {real} "$@"\n')
        self.py_plain = script(base / "py_plain", f'case "$*" in *"import rclpy"*) exit 1;; esac\nexec {real} "$@"\n')
        self.setup = base / "setup.bash"
        self.setup.write_text("# fake ROS setup\n")
        self.missing_setup = str(base / "no_setup.bash")


def run_make(*args: str, **given: str) -> subprocess.CompletedProcess:
    """A dry run (`make -n`) as a top-level make; `given` are variables on the command line."""
    env = {k: v for k, v in os.environ.items() if k not in DROPPED}
    body = body_folder()
    words = [f"{k}={v}" for k, v in given.items()] + ([f"ROBOT_BODY_DIR={body}"] if body else [])
    return subprocess.run(["make", "--no-print-directory", "-n", *words, *args], cwd=ROOT,
                          capture_output=True, text=True, env=env)


def probe(**env: str) -> str:
    """The one line of real_runner.sh with the given settings."""
    base = {k: v for k, v in os.environ.items() if k not in DROPPED}
    base.update(env)
    return subprocess.run(["bash", str(RUNNER)], capture_output=True, text=True, env=base).stdout.strip()


class RunnerFacts(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.f = Fakes(self._tmp.name)

    def test_container_when_docker_has_the_container(self):
        self.assertTrue(probe(DOCKER=self.f.docker_yes, ROS_SETUP=str(self.f.setup)).startswith("container "))  # container wins

    def test_host_when_no_docker_and_the_ros_setup_exists(self):
        self.assertTrue(probe(DOCKER=self.f.no_docker, ROS_SETUP=str(self.f.setup), PY=self.f.py_plain).startswith("host "))

    def test_host_when_no_docker_and_rclpy_imports(self):
        line = probe(DOCKER=self.f.no_docker, ROS_SETUP=self.f.missing_setup, PY=self.f.py_rclpy)
        self.assertTrue(line.startswith("host "), line)
        self.assertIn("rclpy", line)

    def test_host_when_docker_has_no_such_container_but_ros_is_here(self):
        self.assertTrue(probe(DOCKER=self.f.docker_no, ROS_SETUP=str(self.f.setup)).startswith("host "))

    def test_container_branch_when_docker_exists_and_no_ros(self):
        # the lab PC without its container: the old "container is not running" answer stays
        line = probe(DOCKER=self.f.docker_no, ROS_SETUP=self.f.missing_setup, PY=self.f.py_plain)
        self.assertTrue(line.startswith("container "), line)

    def test_none_when_nothing_is_there(self):
        line = probe(DOCKER=self.f.no_docker, ROS_SETUP=self.f.missing_setup, PY=self.f.py_plain)
        self.assertTrue(line.startswith("none "), line)


@needs_body
class MakeChoosesTheRunner(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.f = Fakes(self._tmp.name)

    def host(self, *goal: str, **given: str) -> subprocess.CompletedProcess:
        """A robot PC: no docker, the ROS setup file is there."""
        return run_make(*goal, DOCKER=self.f.no_docker, ROS_SETUP=str(self.f.setup), PY=self.f.py_plain, **given)

    def test_container_mode_is_unchanged_when_the_container_exists(self):
        result = run_make("run", DOCKER=self.f.docker_yes, ROS_SETUP=str(self.f.setup))
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("runner=container", out.splitlines()[0])
        self.assertIn(f"{self.f.docker_yes} exec", out)
        self.assertIn("bash sim/scripts/run_real.sh start", out)
        self.assertIn("-e ROS_DOMAIN_ID=30", out)

    def test_host_mode_has_no_docker_exec_and_says_so_on_the_first_line(self):
        for goal in ("run", "status", "logs"):
            with self.subTest(goal=goal):
                result = self.host(goal)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("runner=host", result.stdout.splitlines()[0])
                self.assertNotIn(" exec ", result.stdout)
                self.assertNotIn("docker", result.stdout.replace(self.f.no_docker, ""))
                self.assertIn(f"run_real.sh {'start' if goal == 'run' else goal}", result.stdout)

    def test_host_mode_run_stops_ours_then_starts_with_the_robot_environment(self):
        out = self.host("run").stdout
        self.assertLess(out.index("run_real.sh stop"), out.index("run_real.sh start"))
        for text in ("REAL_RUNNER=host", "PORT=21020", "SERVICE_PORT=22020", "RMW_IMPLEMENTATION=rmw_zenoh_cpp",
                     "ROS_DOMAIN_ID=30", "AIWORKER_PROFILE=ffw_sg2", "ROBOT_BODY_DIR="):
            self.assertIn(text, out)

    def test_host_mode_takes_the_zenoh_endpoint_from_real_zenoh_endpoint(self):
        out = self.host("run", REAL_ZENOH_ENDPOINT="tcp/127.0.0.1:7447").stdout
        self.assertIn("tcp/127.0.0.1:7447", out.splitlines()[0])  # visible on the first line
        self.assertIn("REAL_ZENOH_ENDPOINT=tcp/127.0.0.1:7447", out)

    def test_host_mode_by_rclpy_alone(self):
        result = run_make("status", DOCKER=self.f.no_docker, ROS_SETUP=self.f.missing_setup, PY=self.f.py_rclpy)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("runner=host", result.stdout.splitlines()[0])

    def test_neither_container_nor_ros_is_a_clear_error(self):
        result = run_make("run", DOCKER=self.f.no_docker, ROS_SETUP=self.f.missing_setup, PY=self.f.py_plain)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no container", result.stderr)
        self.assertIn("rclpy", result.stderr)

    def test_docker_without_the_container_keeps_the_not_running_answer(self):
        result = run_make("run", DOCKER=self.f.docker_no, ROS_SETUP=self.f.missing_setup, PY=self.f.py_plain)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("runner=container", result.stdout.splitlines()[0])
        self.assertIn("not running", result.stdout)


def free(port: int) -> bool:
    # curl, not a socket of this process: offline_guard refuses this process every connect to a port it did not bind itself
    return subprocess.run(["curl", "-s", "-m", "2", f"http://127.0.0.1:{port}/health"], capture_output=True).returncode != 0


class HostScriptLife(unittest.TestCase):
    """run_real.sh with REAL_RUNNER=host and a fake python that serves two files: pid files, status, stop, bystander left alone."""
    API, SERVICE = 18210, 19010

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        (base / "www").mkdir()
        for name in ("health", "skills", "safety"):  # the three URLs the script asks for
            (base / "www" / name).write_text("{}")
        self.out = base / "out"
        self.py = script(base / "fakepy", 'case "$1" in\n  -c) exit 0;;\n  -m) shift 2; port=""\n'
                         '    while [ $# -gt 0 ]; do [ "$1" = --port ] && port=$2; shift; done\n'
                         '    exec python3 -m http.server "$port" --bind 127.0.0.1 --directory "$FAKE_WWW";;\nesac\n')
        self.env = {k: v for k, v in os.environ.items() if k not in DROPPED}
        self.env.update(REAL_RUNNER="host", PYTHON=self.py, FAKE_WWW=str(base / "www"), RUN_OUT=str(self.out),
                        AIWORKER_MOTION="http",  # the two-server life; inproc is tests/test_real_run_inproc.py
                        PORT=str(self.API), SERVICE_PORT=str(self.SERVICE), WAIT_S="15", ROS_SETUP=str(base / "none.bash"),
                        ROS_DISTRO="jazzy", RMW_IMPLEMENTATION="rmw_zenoh_cpp", ROS_DOMAIN_ID="30",
                        REAL_ZENOH_ENDPOINT="tcp/127.0.0.1:7447", ROBOT_BODY_DIR=str(body_folder() or ""))
        self.bystander = subprocess.Popen(["sleep", "60"])
        self.addCleanup(self.bystander.kill)
        self.addCleanup(self.call, "stop")

    def call(self, verb: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(RUN_REAL), verb], capture_output=True, text=True, env=self.env, timeout=60)

    @needs_body
    def test_start_status_stop_use_our_pid_files_under_the_run_folder(self):
        started = self.call("start")
        self.assertEqual(started.returncode, 0, started.stdout + started.stderr)
        self.assertTrue((self.out / f"real_service_{self.SERVICE}.pid").is_file())
        self.assertTrue((self.out / f"real_api_{self.API}.pid").is_file())
        self.assertTrue((self.out / f"real_api_{self.API}.log").is_file())
        self.assertFalse(free(self.API))
        self.assertEqual(self.call("status").returncode, 0)
        self.call("stop")
        time.sleep(1)
        self.assertTrue(free(self.API) and free(self.SERVICE))  # both of ours are gone
        self.assertIsNone(self.bystander.poll())  # a process that is not ours was left alone
        self.assertFalse((self.out / f"real_api_{self.API}.pid").exists())


if __name__ == "__main__":
    unittest.main()
