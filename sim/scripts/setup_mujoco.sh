#!/bin/bash
# sim/scripts/setup_mujoco.sh [setup|check]   inside the container: make (setup) or only check (check) mujoco_venv, the Python environment
# of the MuJoCo scene server (mujoco, trimesh, coacd, ...). It lives in the container's own filesystem: $VENV_ROOT/mujoco_venv
# (VENV_ROOT, default /venv). The real robot never gets it: only `make install SIM=mujoco` and `make run SIM=mujoco` make it.
# setup: create the venv (with the system packages visible: rclpy for the camera topics), pip install with install_pkgs.sh mujoco (the ONE
#        list of pip packages; the pins come from sim/docker/ros/$ROS_DISTRO.env). Idempotent: an importable venv is kept.
# check: exit 0 when the venv imports what the scene server needs; else 1 with the command that fixes it.
# Env: SIM_ROOT (/sim), VENV_ROOT (/venv), ROS_DISTRO (humble), PYTHON (python3), MUJOCO_IMPORTS (names to import), MUJOCO_PIP=0 (no pip).
set -eo pipefail

MODE=${1:-setup}
case "$MODE" in setup|check) ;; *) echo "usage: $0 [setup|check]"; exit 2 ;; esac
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
VENV=${VENV_ROOT:-/venv}/mujoco_venv
VENV_PY=$VENV/bin/python
PY=${PYTHON:-python3}
IMPORTS=${MUJOCO_IMPORTS:-mujoco trimesh coacd scipy lxml yaml imageio rtree}   # import names of what the scene server uses

# the import names the venv cannot find (all of them when it does not run)
missing() {
    "$VENV_PY" - $IMPORTS <<'PY' 2>/dev/null || echo "$IMPORTS"
import importlib.util, sys
print(" ".join(m for m in sys.argv[1:] if importlib.util.find_spec(m) is None))
PY
}

if [ ! -x "$VENV_PY" ]; then
    [ "$MODE" = setup ] || { echo "[setup_mujoco] MISSING: venv $VENV: bash scripts/setup_mujoco.sh setup"; exit 1; }
    "$PY" -m venv --system-site-packages "$VENV" && echo "[setup_mujoco] venv made: $VENV"
fi
bad=$(missing)
if [ -n "$bad" ] && [ "$MODE" = setup ] && [ "${MUJOCO_PIP:-1}" = 1 ]; then
    ROS_DISTRO="${ROS_DISTRO:-humble}" bash "$HERE/install_pkgs.sh" mujoco "$VENV_PY" || { echo "[setup_mujoco] MISSING: install_pkgs.sh mujoco failed (network?)"; exit 1; }
    bad=$(missing)
fi
if [ -n "$bad" ]; then echo "[setup_mujoco] MISSING: $VENV lacks: $bad: bash scripts/setup_mujoco.sh setup (pip, network)"; exit 1; fi
echo "[setup_mujoco] ready: $VENV"
