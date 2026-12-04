#!/usr/bin/env python3
"""Write the evidence files of a live Isaac run from what the run itself wrote (host, standard library only).

    evidence.py live --dest DIR --url http://127.0.0.1:8132 --run-dir /tmp/aiworker_issac/issac_8132
        against a running `make run SIM=issac`: for --seconds it moves the head and polls every camera over HTTP,
        then reads parity.json and perf.json of that service out of the container into DIR
    evidence.py behaviour --dest DIR --run-dir /tmp/aiworker_issac/suite --port 8133
        no service may run (one Isaac at a time): checks the GPU, runs sim/isaac/live_suite.py in the container and
        writes behaviour.json

--container aiworker_jazzy; DOCKER=<program> (run the script under `sg docker -c` when your shell needs it).
Every number comes from a file the live process wrote; this script only renames `results` to `scenarios`.
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKER = os.environ.get("DOCKER", "docker")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback: never through a proxy
KEEP = {"parity": ("compared", "differences"), "perf": ("camera_fps", "realtime_factor"),
        "behaviour": ("passed", "failed", "results")}


def shaped(kind, live):
    """The evidence content of one live file; KeyError when the live file lacks a required number."""
    for key in KEEP[kind]:
        live[key]  # refuse an incomplete file
    found = dict(live)
    if kind == "behaviour":
        found["scenarios"] = found.pop("results")
    return found


def docker(*args, **options):
    return subprocess.run([DOCKER, *args], check=True, capture_output=True, text=True, **options).stdout


def collect(args, kind):
    """Copy one live file out of the container into the evidence folder."""
    source = "%s/%s.json" % (args.run_dir, kind)
    content = shaped(kind, json.loads(docker("exec", args.container, "cat", source)))
    content["source"] = "%s:%s" % (args.container, source)
    content["written"] = time.strftime("%Y-%m-%d %H:%M:%S")
    args.dest.mkdir(parents=True, exist_ok=True)
    (args.dest / (kind + ".json")).write_text(json.dumps(content, indent=1) + "\n", encoding="utf-8")
    print("%s: %s" % (kind, json.dumps(content)))


def get(url):
    with OPENER.open(url, timeout=60) as reply:
        return reply.read()


def move_head(url, stop):
    """Keep the robot moving while the rates are measured."""
    target = 0.45
    while not stop.is_set():
        target = 0.15 if target == 0.45 else 0.45
        body = {"capability": "joints", "command": "move", "params": {"targets": {"head_joint2": target - 0.15}}}
        request = urllib.request.Request(url + "/command", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        with OPENER.open(request, timeout=120) as reply:
            print("move head_joint2 %.2f: %s" % (target - 0.15, json.loads(reply.read())["status"]), flush=True)
        time.sleep(0.5)


def live(args):
    """Load the running service the way a dashboard does, then take its own parity and rates."""
    cameras = json.loads(get(args.url + "/scene"))["cameras"]
    stop = threading.Event()
    mover = threading.Thread(target=move_head, args=(args.url, stop), daemon=True)
    mover.start()
    end, replies = time.monotonic() + args.seconds, 0
    while time.monotonic() < end:
        for camera in cameras:
            frame = get("%s/camera/%s.png" % (args.url, camera))
            args.dest.mkdir(parents=True, exist_ok=True)
            (args.dest / ("live_%s.png" % camera)).write_bytes(frame)  # the last picture of each camera
            replies += 1
        time.sleep(0.2)
    print("%d camera replies in %.0f s while moving" % (replies, args.seconds), flush=True)
    collect(args, "perf")  # the window that just ran under this load
    collect(args, "parity")
    stop.set()
    mover.join(60)


def behaviour(args):
    """Run the suite on its own live service in the container, then take its report."""
    subprocess.run(["bash", str(Path(args.robot_body) / "mk" / "isaac" / "gpu_free.sh")], check=True)
    args.run_dir = "%s/%d" % (args.run_dir, time.time())  # a new folder: never a report of an earlier run
    parent = ROOT.parent  # the folder the container mounts at /aiworker_parent
    repo = "/aiworker_parent/%s" % ROOT.name
    body = "/aiworker_parent/%s" % Path(args.robot_body).resolve().relative_to(parent)
    command = [DOCKER, "exec", "-e", "OMNI_KIT_ACCEPT_EULA=YES", "-e", "PYTHONDONTWRITEBYTECODE=1",
               "-e", "ROS_DOMAIN_ID=%d" % args.ros_id, "-e", "SCENE=%s" % args.scene,
               "-e", "ISSAC_OUT=%s" % args.run_dir, "-e", "SCENE_MANIFEST_DIR=%s/manifest" % args.run_dir,
               args.container, "env", "-u", "PYTHONPATH", "-u", "LD_LIBRARY_PATH",
               "PYTHONPATH=%s:%s" % (repo, body), "timeout", "-k", "20", "900",
               "/venv/issac_venv/bin/python", "-u", repo + "/sim/isaac/live_suite.py", "--port", str(args.port)]
    args.dest.mkdir(parents=True, exist_ok=True)
    with open(args.dest / "behaviour.log", "w", encoding="utf-8") as log:
        code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    print("live_suite.py exit %d (log %s)" % (code, args.dest / "behaviour.log"))
    collect(args, "behaviour")
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("what", choices=("live", "behaviour"))
    parser.add_argument("--dest", type=Path, required=True, help="evidence folder")
    parser.add_argument("--run-dir", required=True, help="ISSAC_OUT of the run, a path in the container")
    parser.add_argument("--container", default="aiworker_jazzy")
    parser.add_argument("--url", help="live: the robot service of `make run SIM=issac` (SCENE_PORT)")
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--port", type=int, default=8133, help="behaviour: loopback port of its service")
    parser.add_argument("--scene", default="workbench_pick_place")
    parser.add_argument("--robot-body", default=os.environ.get("ROBOT_BODY_DIR") or str(ROOT.parent / "robot_body"))
    parser.add_argument("--ros-id", type=int, default=72)
    args = parser.parse_args(argv)
    if args.what == "behaviour":
        return behaviour(args)
    if not args.url:
        parser.error("live needs --url")
    live(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
