#!/bin/bash
# sim/isaac/setup_issac.sh [setup|check]  inside the sim container: make (setup) or only check (check) the Isaac Lab venv
# that `make check SIM=issac` uses (docs/isaac.md). UNVERIFIED: written without Isaac Lab, a GPU or docker at hand.
# The venv $VENV_ROOT/issac_venv (VENV_ROOT, default /venv, inside the container) is made with the container's python3 and WITHOUT system site packages, so ROS and the MuJoCo
# tools of the image are not seen or changed by Isaac Lab (nor the other way round).
# Required: python3 (+venv), glibc >= 2.35, `import isaaclab` working in the venv. Only reported: GPU, Vulkan, EGL.
# pip (network, several GB) runs only in setup, only when `import isaaclab` fails, with ISSAC_SPEC (given, else the default of
# sim/docker/ros/<ROS_DISTRO>.env; none on humble). ISSAC_PYTHON=<x.y> (same rule): the python the release needs; refused when the container python differs.
# Exit 0 = ready, 1 = something required is missing (named in the summary). check writes nothing.
set -eo pipefail

MODE=${1:-setup}
case "$MODE" in setup|check) ;; *) echo "usage: $0 [setup|check]"; exit 2 ;; esac
SIM=${SIM_ROOT:-/sim}
VENV=${VENV_ROOT:-/venv}/issac_venv         # in the container's own filesystem, never in a mounted folder
VPY=$VENV/bin/python
GLIBC_MIN=2.35
# defaults of the pins: a value given wins, else the recorded one in sim/docker/ros/<ROS_DISTRO>.env (jazzy only; install_pkgs.sh reads the rest)
ENV_FILE=$SIM/docker/ros/${ROS_DISTRO:-humble}.env
for k in ISSAC_SPEC ISSAC_PYTHON; do
  [ -n "${!k:-}" ] || printf -v "$k" '%s' "$(grep -h -E "^$k=" "$ENV_FILE" 2>/dev/null | head -n 1 | cut -d= -f2- || true)"
done
# the image may put ROS on these paths; the venv must not see them
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
DONE=(); SKIP=(); MISS=(); NOTE=(); CAN_INSTALL=1

done_() { DONE+=("$1"); echo "[setup_issac] done: $1"; }
skip()  { SKIP+=("$1"); }
miss()  { MISS+=("$1"); }
note()  { NOTE+=("$1"); }
block() { miss "$1"; CAN_INSTALL=0; }
can_make() { [ "$MODE" = setup ]; }
# a.b >= c.d compared as numbers (2.4 < 2.35 is false as strings)
ver_ge() { awk -v a="$1" -v b="$2" 'BEGIN { split(a, x, "."); split(b, y, "."); exit !(x[1] > y[1] || (x[1] == y[1] && x[2] >= y[2])) }'; }

step_python() {
  CPY=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) \
    || { block "python3 in the container (the venv is made with it)"; return; }
  if [ -n "${ISSAC_PYTHON:-}" ] && [ "$ISSAC_PYTHON" != "$CPY" ]; then
    block "python: ISSAC_PYTHON=$ISSAC_PYTHON but the container python is $CPY: choose a release for python $CPY"
    return
  fi
  skip "container python $CPY${ISSAC_PYTHON:+ (= ISSAC_PYTHON)}"
  [ -n "${ISSAC_PYTHON:-}" ] || note "ISSAC_PYTHON not given: the release of ISSAC_SPEC must support python $CPY"
}

step_glibc() {
  local g
  g=$(ldd --version 2>/dev/null | head -1 | grep -o -E '[0-9]+\.[0-9]+$' || true)
  if [ -z "$g" ]; then note "glibc version not found (ldd --version): Isaac Sim needs $GLIBC_MIN or newer"; return; fi
  if ver_ge "$g" "$GLIBC_MIN"; then skip "glibc $g (>= $GLIBC_MIN)"
  else block "glibc $g: the Isaac Sim pip packages need glibc $GLIBC_MIN or newer (a newer base image)"; fi
}

step_gpu() {
  if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
    note "GPU: $(nvidia-smi -L 2>/dev/null | head -1) (shared with the MuJoCo sim: run one at a time)"
  else note "no NVIDIA GPU visible in the container (nvidia-smi): Isaac Sim will not start"; fi
}

step_libs() {
  local libs l
  libs=$(ldconfig -p 2>/dev/null || true)
  for l in libvulkan.so.1 libEGL.so.1 libGLX_nvidia.so.0; do
    grep -q "$l" <<<"$libs" || note "$l not found (ldconfig -p): Isaac Sim renders with Vulkan"
  done
  ls /usr/share/vulkan/icd.d/nvidia_icd.json /etc/vulkan/icd.d/nvidia_icd.json >/dev/null 2>&1 \
    || note "no nvidia_icd.json (Vulkan ICD) in /usr/share/vulkan/icd.d or /etc/vulkan/icd.d"
}

step_files() {
  if [ -f "$SIM/isaac/issac_view.py" ]; then skip "isaac/issac_view.py"; else miss "isaac/issac_view.py (an older checkout in /sim?)"; fi
}

lab_version() {
  "$VPY" -c 'import isaaclab, importlib.metadata as m; print(m.version("isaaclab"))' 2>/dev/null
}

step_venv() {
  local v hint="make install SIM=issac ISSAC_SPEC=<exact pip spec> on the host"
  if [ -x "$VPY" ] && v=$(lab_version); then skip "venv issac_venv: Isaac Lab $v (pip not run)"; return; fi
  can_make || { miss "venv issac_venv with Isaac Lab ($([ -x "$VPY" ] && echo "import isaaclab fails" || echo "no venv")): $hint"; return; }
  [ -n "${ISSAC_SPEC:-}" ] || { miss "Isaac Lab: ISSAC_SPEC not set (never guessed): $hint"; return; }
  [ "$CAN_INSTALL" = 1 ] || { miss "Isaac Lab not installed: the MISSING items above come first"; return; }
  if [ ! -x "$VPY" ]; then
    python3 -m venv "$VENV" || { miss "python3 -m venv $VENV failed (python3-venv in the image?)"; return; }
    done_ "venv issac_venv (no system site packages)"
  fi
  echo "[setup_issac] pip install $ISSAC_SPEC (install_pkgs.sh issac, several GB) ..."
  "$VPY" -m pip install --upgrade pip && bash "$(dirname "$0")/../scripts/install_pkgs.sh" issac "$VPY" \
    || { miss "pip install $ISSAC_SPEC failed (see above)"; return; }
  if v=$(lab_version); then done_ "Isaac Lab $v installed into issac_venv"
  else miss "pip finished but import isaaclab fails in the venv"; fi
}

summary() {
  local s
  if [ "$MODE" = setup ]; then
    echo "[setup_issac] summary ($SIM)"
    for s in "${DONE[@]}"; do echo "  done     $s"; done
  fi
  for s in "${SKIP[@]}"; do echo "  ready    $s"; done
  for s in "${MISS[@]}"; do echo "  MISSING  $s"; done
  for s in "${NOTE[@]}"; do echo "  note     $s"; done
  if [ ${#MISS[@]} -eq 0 ]; then echo "[setup_issac] ready: make check SIM=issac (on the host)"; return 0; fi
  echo "[setup_issac] not ready: ${#MISS[@]} missing (above)"; return 1
}

step_python; step_glibc; step_gpu; step_libs; step_files; step_venv
summary
