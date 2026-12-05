"""Start the AI Worker's robot service on loopback (no docker), use it once through HTTP, stop it.

    python tests/live_smoke.py --port 8131        # a python with mujoco; robot_body on PYTHONPATH; 0 = any free port
    python3 tests/live_smoke.py --url http://127.0.0.1:8132 [--agent http://127.0.0.1:8131]
        # the same checks on a service that already runs (`make run SIM=mujoco|issac`; any python): nothing is
        # started or stopped. --agent also commands and stops it through the robot_agent API, as the dashboard does

Checks health, capabilities, state, one move, one rejected move, one cancel, the latched emergency stop and (own
service only) the clean stop; prints one line per check, ends with `ok live smoke` (exit 0) or `FAILED live smoke:
<why>` (exit 1).
"""
import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "sim" / "scripts" / "scene_server.py"
START_S, CALL_S, STOP_S = 90, 90, 20
JOINT = "arm_l_joint7"  # the wrist roll: free to turn, whatever the arm rests on
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback: never through a proxy


def check(condition, what):
    if not condition:
        raise AssertionError(what)
    print("ok  " + what, flush=True)


class Client:
    """JSON requests to one HTTP server."""

    def __init__(self, base):
        self.base = base

    def call(self, path, body=None):
        """(status, decoded JSON) of one request; a POST when there is a body."""
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with OPENER.open(request, timeout=CALL_S) as reply:
                return reply.status, json.loads(reply.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def command(self, targets, speed_scale=1.0):
        body = {"capability": "joints", "command": "move", "params": {"targets": targets, "speed_scale": speed_scale}}
        return self.call("/command", body)[1]

    def wait_ready(self):
        return self.call("/health")[1]


class Service(Client):
    """The scene server as its own process, on a loopback port, with motion on."""

    def __init__(self, port, folder):
        super().__init__("http://127.0.0.1:%d" % port)
        self.log = Path(folder) / "scene_server.log"
        env = dict(os.environ, PORT=str(port), API_HOST="127.0.0.1", MOTION="1", ROBOT="ffw_bg2",
                   SCENE="workbench_pick_place", AIWORKER_ROS_CAMERAS="off", SCENE_MANIFEST_DIR=str(folder),
                   ROBOT_LATCH_DIR=str(folder))  # its stop and clear must not touch a sim's saved latch
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH")]))
        with open(self.log, "w") as out:
            self.process = subprocess.Popen([sys.executable, "-B", str(SERVER)], env=env, stdout=out,
                                            stderr=subprocess.STDOUT)

    def wait_ready(self):
        deadline = time.monotonic() + START_S
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise AssertionError("the service ended at start:\n" + self.log.read_text()[-2000:])
            try:
                return self.call("/health")[1]
            except OSError:  # not listening yet
                time.sleep(0.2)
        raise AssertionError("no answer on %s within %d s" % (self.base, START_S))

    def stop(self):
        """SIGTERM, as run_scene.sh stops it; the exit code (None: it had to be killed)."""
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGTERM)
        try:
            return self.process.wait(STOP_S)
        except subprocess.TimeoutExpired:
            self.process.kill()  # our own process only
            self.process.wait()
            return None


def check_reading(service):
    health = service.wait_ready()
    check(health["ok"] is True and health["estopped"] is False, "health: ok, not stopped")
    capabilities = service.call("/capabilities")[1]
    check({"joints", "gripper", "camera"} <= set(capabilities["provides"]), "capabilities: joints, gripper, camera")
    state = service.call("/state")[1]
    check(JOINT in state["joints"] and "left" in state["gripper"], "state: joints and grippers")


def check_commands(service):
    # the lift to the top first (also a lift move through the service)
    service.command({"lift_joint": 0.0})
    moved = service.command({JOINT: 0.3})
    check(moved["ok"] and abs(moved["final"][JOINT] - 0.3) < 0.05, "move: %s reached 0.3 rad" % JOINT)
    refused = service.command({"lift_joint": -0.9})
    check((refused["status"], refused["code"]) == ("rejected", "unreachable"), "over the lift limit: rejected")
    base = service.call("/command", {"capability": "base", "command": "move_relative",
                                     "params": {"x": 0.1, "y": 0.0, "yaw": 0.0}})[1]
    check((base["status"], base["code"]) == ("unsupported", "unsupported"), "base command: unsupported")


def check_cancel(service):
    result = {}
    # slow enough to be canceled half way
    mover = threading.Thread(target=lambda: result.update(service.command({JOINT: -1.5}, speed_scale=0.05)))
    mover.start()
    deadline = time.monotonic() + CALL_S
    while service.call("/state")[1]["joints"][JOINT] > 0.28 and time.monotonic() < deadline:
        time.sleep(0.1)  # until it moves
    check(service.call("/cancel", {})[1]["ok"], "cancel: accepted")
    mover.join(CALL_S)
    check((result.get("status"), result.get("code")) == ("canceled", "cancelled"), "the running move: canceled")
    first = service.call("/state")[1]["joints"][JOINT]
    time.sleep(1.0)
    check(abs(service.call("/state")[1]["joints"][JOINT] - first) < 0.02 and first > -1.4, "the joint stands still")


def check_estop(service):
    result = {}
    mover = threading.Thread(target=lambda: result.update(service.command({JOINT: 1.2}, speed_scale=0.05)))
    start = service.call("/state")[1]["joints"][JOINT]
    mover.start()
    deadline = time.monotonic() + CALL_S
    while service.call("/state")[1]["joints"][JOINT] < start + 0.05 and time.monotonic() < deadline:
        time.sleep(0.1)  # until it moves
    check(service.call("/estop", {})[1]["ok"], "estop: accepted")
    mover.join(CALL_S)
    check((result.get("status"), result.get("code")) == ("estopped", "estop"), "the running move: estopped")
    first = service.call("/state")[1]["joints"][JOINT]
    time.sleep(1.0)
    check(abs(service.call("/state")[1]["joints"][JOINT] - first) < 0.02, "estop: the joint stands still")
    check(service.command({JOINT: 0.3})["code"] == "estop", "estop: latched, a new command is refused")
    check(service.call("/estop/clear", {})[1]["ok"], "estop: cleared")
    check(service.command({JOINT: 0.3})["ok"], "after the clear: the move succeeds")


def check_agent(agent):
    """Command and stop the robot through the robot_agent API: the dashboard's way."""
    up = agent.call("/skill/lift", {"inputs": "highest"})[1]
    check(up.get("isdone") is True, "agent: skill lift highest done")
    result = {}
    mover = threading.Thread(target=lambda: result.update(agent.call("/skill/lift", {"inputs": "lowest"})[1]))
    mover.start()
    time.sleep(1.5)  # the lift takes several seconds for its whole way
    check(agent.call("/robot/estop", {})[1]["estopped"] is True, "agent: emergency stop accepted")
    mover.join(CALL_S)
    check(result.get("code") == "estop", "agent: the running skill ended estopped")
    check(agent.call("/skill/lift", {"inputs": "highest"})[1].get("code") == "estop", "agent: refused while latched")
    check(agent.call("/robot/estop/clear", {})[1]["estopped"] is False, "agent: cleared")
    check(agent.call("/skill/lift", {"inputs": "highest"})[1].get("isdone") is True, "agent: skill works again")


def run_checks(service):
    check_reading(service)
    check_commands(service)
    check_cancel(service)
    check_estop(service)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0, help="loopback port (0 = any free one)")
    parser.add_argument("--url", help="a robot service that already runs: check it, start and stop nothing")
    parser.add_argument("--agent", help="with --url: the robot_agent API in front of it")
    args = parser.parse_args(argv)
    if args.url:
        try:
            run_checks(Client(args.url))
            if args.agent:
                check_agent(Client(args.agent))
        except (AssertionError, OSError, KeyError) as err:
            print("FAILED live smoke: %s" % err)
            return 1
        print("ok live smoke")
        return 0
    port = args.port or free_port()
    with tempfile.TemporaryDirectory() as folder:
        with socket.socket() as sock:  # somebody else's server must not answer for ours
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as err:
                print("FAILED live smoke: port %d is taken (%s)" % (port, err))
                return 1
        service = Service(port, folder)
        try:
            run_checks(service)
            check(service.stop() == 0, "stop: the service ends cleanly")
        except (AssertionError, OSError, KeyError) as err:
            print("FAILED live smoke: %s\n%s" % (err, service.log.read_text()[-2000:]))
            return 1
        finally:
            service.stop()
    print("ok live smoke")
    return 0


if __name__ == "__main__":
    sys.exit(main())
