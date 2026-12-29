"""`make terminate <port>` (PORT=<n> alias) is robot_body's one command: it stops whatever listens on PORT; no PORT = exit 2, nothing killed."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STRAY_VARS = ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "PORT", "YES")  # an outer make or a PORT in the environment must not leak in


def make(*args: str, stdin=None) -> subprocess.CompletedProcess:
    """A top-level make; DOCKER=false by default, so any docker call would fail the test. YES and PORT of the outer shell are dropped."""
    env = {k: v for k, v in os.environ.items() if k not in STRAY_VARS}
    return subprocess.run(["make", "--no-print-directory", "DOCKER=false", *args], cwd=ROOT, capture_output=True, text=True, env=env, timeout=60, stdin=stdin)


def free_port() -> int:
    """A port nobody listens on right now."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def is_open(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.3)
        return probe.connect_ex(("127.0.0.1", port)) == 0


@needs_body
class TerminateByPort(unittest.TestCase):
    def start_listener(self) -> tuple:
        """A harmless listener (python http.server on 127.0.0.1) that this test owns."""
        port = free_port()
        proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        for _ in range(50):  # wait until it listens
            if is_open(port):
                break
            time.sleep(0.1)
        self.assertTrue(is_open(port))
        return proc, port

    def test_terminate_without_port_exits_2_and_kills_nothing(self):
        proc, _ = self.start_listener()
        for args in (["terminate"], ["terminate", "SIM=mujoco"], ["sim-terminate"], ["terminate", "ROS_DISTRO=jazzy"]):
            with self.subTest(args=args):
                result = make(*args)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("PORT", result.stderr)
                self.assertIsNone(proc.poll())  # the listener is untouched

    def test_terminate_without_port_never_falls_back_to_the_robot_port(self):
        # the Makefile gives PORT a default for `run`; `terminate` must not see it (21020/21021 would be the owner's robot)
        out = make("terminate")
        self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
        for default in ("21020", "21021", "21022"):
            self.assertNotIn(default, out.stdout + out.stderr)

    def test_terminate_port_stops_exactly_that_listener(self):
        target, port = self.start_listener()
        bystander, other_port = self.start_listener()
        result = make("terminate", str(port))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        target.wait(timeout=10)
        self.assertFalse(is_open(port))
        self.assertIsNone(bystander.poll())  # another listener is not touched
        self.assertTrue(is_open(other_port))

    def test_sim_ros_distro_and_alias_are_ignored(self):
        for args in (["terminate", "SIM=mujoco"], ["terminate", "SIM=issac", "ROS_DISTRO=jazzy"], ["sim-terminate"]):
            with self.subTest(args=args):
                proc, port = self.start_listener()
                result = make(*args, str(port))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                proc.wait(timeout=10)
                self.assertFalse(is_open(port))

    def test_port_variable_is_still_accepted_as_an_alias(self):
        proc, port = self.start_listener()
        result = make("terminate", f"PORT={port}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        proc.wait(timeout=10)
        self.assertFalse(is_open(port))

    def test_several_ports_are_stopped_in_one_call(self):
        (first, port_a), (second, port_b), (bystander, port_c) = (self.start_listener() for _ in range(3))
        result = make("terminate", str(port_a), str(port_b))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        first.wait(timeout=10)
        second.wait(timeout=10)
        self.assertIsNone(bystander.poll())
        self.assertTrue(is_open(port_c))

    def test_a_free_port_is_not_an_error(self):
        result = make("terminate", str(free_port()))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_terminate_needs_no_docker_and_no_robot_profile(self):
        # DOCKER=false fails any docker call; a made-up ROBOT would fail the profile check of run/status/logs
        result = make("terminate", str(free_port()), "ROBOT=no_such_robot")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@needs_body
class RunKeepsItsOwnRestart(unittest.TestCase):
    """`run` stops the previous one by its internal target, never through the `terminate` goal."""

    def test_run_mujoco_restart_is_the_pid_file_stop_not_a_port_kill(self):
        out = make("-n", "run", "SIM=mujoco", "DOCKER=echo").stdout
        self.assertIn("run_scene.sh stop", out)
        self.assertNotIn("ports.owner kill --port", out)  # the terminate goal's tool call; the run guard uses --ask

    def test_run_issac_restart_is_the_pid_file_stop_not_a_port_kill(self):
        out = make("-n", "check", "SIM=issac", "ISSAC_SPEC=x", "DOCKER=echo").stdout
        self.assertNotIn("ports.owner kill --port", out)  # the terminate goal's tool call; the run guard uses --ask

    def test_the_internal_stop_targets_still_work_as_goals(self):
        self.assertEqual(make("-n", "terminate-mujoco", "DOCKER=echo").returncode, 0)
        # docker answers, there is no container: nothing runs, not an error
        self.assertEqual(make("terminate-issac", "DOCKER=sh tests/docker_without_container.sh").returncode, 0)


@needs_body
class PortBusyGuard(unittest.TestCase):
    """A stranger on the API or scene port of a run: asked on the host before the container starts a server."""

    def run_args(self, port, scene_port, *extra):
        # a fake ready container and no install/download: only the host-side steps run, nothing touches a container
        return ["run", "SIM=mujoco", f"DOCKER={ROOT / 'tests' / 'ready_docker.sh'}", "AUTO_INSTALL=0", "FETCH_MODELS=0", f"PORT={port}", f"SCENE_PORT={scene_port}", *extra]

    def stranger(self, port=None):
        port = port or free_port()
        proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        for _ in range(50):
            if is_open(port):
                break
            time.sleep(0.1)
        return proc, port

    def test_dry_run_asks_about_both_ports_before_the_container_starts_a_server(self):
        out = make("-n", "run", "SIM=mujoco", "DOCKER=echo").stdout
        self.assertIn("robot_body.ports.owner kill --ask --port $p", out)
        self.assertIn("for p in 22021 21021", out)
        self.assertLess(out.index("owner kill --ask"), out.index("run_scene.sh start"))

    def test_dry_run_of_the_issac_view_asks_to_kill_nobody(self):
        # the view has no port; 21022 is held by the live service, which a check never stops
        out = make("-n", "check", "SIM=issac", "ISSAC_SPEC=x", "DOCKER=echo").stdout
        self.assertNotIn("owner kill", out)
        self.assertLess(out.index("gpu_free.sh"), out.index("setsid nohup"))

    def test_without_a_tty_a_stranger_is_refused_with_the_block_and_the_hint_and_left_alive(self):
        proc, port = self.stranger()
        result = make(*self.run_args(port, free_port()), stdin=subprocess.DEVNULL)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(str(port), result.stdout + result.stderr)
        self.assertIn(f"make terminate {port}", result.stdout + result.stderr)  # the tool's hint
        self.assertIn("not started", result.stderr)
        self.assertNotIn("run_scene.sh start", result.stdout)  # nothing was started
        self.assertIsNone(proc.poll())  # the stranger lives

    def test_yes_stops_the_stranger_and_the_run_goes_on(self):
        proc, port = self.stranger()
        result = make(*self.run_args(port, free_port(), "YES=1", "RUN_VERDICT=0"), stdin=subprocess.DEVNULL)  # starts nothing
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        proc.wait(timeout=10)
        self.assertFalse(is_open(port))
        self.assertIn("run_scene.sh start", result.stdout)

    def test_a_scene_port_stranger_is_asked_about_too(self):
        proc, scene_port = self.stranger()
        result = make(*self.run_args(free_port(), scene_port), stdin=subprocess.DEVNULL)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(proc.poll())

    def test_free_ports_ask_nothing(self):
        result = make(*self.run_args(free_port(), free_port(), "RUN_VERDICT=0"), stdin=subprocess.DEVNULL)  # starts nothing
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("run_scene.sh start", result.stdout)


@needs_body
class IsaacViewHasNoPort(unittest.TestCase):
    """The headless Isaac view listens on nothing, so its stop hint is the internal target, never `terminate <port>`."""

    def test_run_issac_hint_names_terminate_issac(self):
        out = make("-n", "check", "SIM=issac", "ISSAC_SPEC=x", "DOCKER=echo").stdout
        self.assertIn("stop: make terminate-issac", out)
        self.assertNotIn("stop: make terminate 21022", out)

    def test_terminate_issac_kills_the_pid_of_its_pid_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            # the container runs; `docker exec <container> bash -c CMD` runs CMD on the host, other calls do nothing
            fake_docker = Path(tmp) / "docker"
            fake_docker.write_text('#!/bin/bash\n[ "$1" = container ] && { echo running; exit 0; }\n'
                                   '[ "$1 $3 $4" = "exec bash -c" ] || exit 0\nshift 2\nexec "$@"\n')
            fake_docker.chmod(0o755)
            view = subprocess.Popen(["sleep", "60"])  # stands for issac_view.py
            self.addCleanup(view.wait)
            self.addCleanup(view.kill)
            pid_file = Path(tmp) / "view.pid"
            pid_file.write_text(str(view.pid))
            result = make("terminate-issac", f"DOCKER={fake_docker}", f"ISSAC_PID={pid_file}", "SIM_CONTAINER=c")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            view.wait(timeout=10)  # it was signalled
            self.assertFalse(pid_file.exists())


if __name__ == "__main__":
    unittest.main()
