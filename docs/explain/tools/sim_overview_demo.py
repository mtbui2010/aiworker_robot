"""Show who runs where in the sim of aiworker_robot, WITHOUT docker: `make -n` with DOCKER=echo.

Usage: python3 docs/explain/tools/sim_overview_demo.py [ROBOT_BODY_DIR]
`make -n` only prints the commands; with DOCKER=echo even the printed docker lines are harmless.
Nothing is started, no port is opened, no container is touched.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # this repo
BODY = sys.argv[1] if len(sys.argv) > 1 else str(ROOT.parent / "robot_body")  # robot_body checkout
KEYS = ["BACKEND", "SCENE", "PORT", "SCENE_PORT", "ROS_DISTRO", "ROS_DOMAIN_ID", "MOTION"]  # what we show


def dry_run(sim):
    """The exec line of `make -n run SIM=<sim>` that calls run_scene.sh (a string, nothing ran)."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}  # make decides the path itself
    cmd = ["make", "--no-print-directory", "-n", "run", f"SIM={sim}", "DOCKER=echo",
           "AUTO_INSTALL=0", "FETCH_MODELS=0", f"ROBOT_BODY_DIR={BODY}"]  # no install, no download
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env, check=True).stdout
    lines = [ln for ln in out.splitlines() if ln.startswith("echo exec") and "run_scene.sh" in ln]
    return lines[-1]  # the last one is the start; earlier ones only stop an old service


def env_of(line):
    """The -e KEY=value pairs of a docker exec line, as a dict."""
    return dict(re.findall(r"-e ([A-Z_]+)=(\S+)", line))


def release_file(distro):
    """KEY=value lines of sim/docker/ros/<distro>.env."""
    text = (ROOT / "sim/docker/ros" / f"{distro}.env").read_text(encoding="utf-8")
    return dict(ln.split("=", 1) for ln in text.splitlines() if "=" in ln and not ln.startswith("#"))


def main():
    for sim in ("mujoco", "issac"):
        line = dry_run(sim)
        env = env_of(line)
        container = re.search(r"(aiworker_\w+) bash", line).group(1)
        print(f"make run SIM={sim}")
        print(f"  container : {container}")
        print("  inside    : " + "  ".join(f"{k}={env.get(k, '-')}" for k in KEYS))
        print(f"  script    : {line.split(container)[1].strip()}")
    for distro in ("humble", "jazzy"):
        rel = release_file(distro)
        print(f"{distro}.env: ubuntu {rel['UBUNTU']}, python {rel['PYTHON']}, "
              f"domain {rel['RUN_DOMAIN_ID']}, scene port {rel['SCENE_PORT']}")
    for name in ("robot", "mujoco"):  # the two pip lists the container declares
        lines = (ROOT / f"sim/requirements/{name}.txt").read_text(encoding="utf-8").splitlines()
        pkgs = [ln.split("[")[0].split(">")[0].split("=")[0].split("<")[0] for ln in lines if ln and ln[0] not in "#"]
        print(f"{name}.txt: {', '.join(pkgs)}")
    print("issac_venv: no list in this repo (robot_body mk/isaac.mk pins it)")


if __name__ == "__main__":
    main()
