#!/usr/bin/env bash
# Re-render one saved episode in Isaac Sim, from the host:  bash sim/handover/isaac/run.sh EPISODE_DIR [NAME] [render args]
#   EPISODE_DIR  meta.json, scene_state.npz, streams.npz of one episode
#   NAME         output folder under sim/out/handover/isaac/<episode>/ (default: full)
#   render args  as render.py (--frames, --stride, --cameras); without any: every frame, masks at the key moments
# Runs in the sim container (SIM_CONTAINER, default aiworker_jazzy), which mounts the folder holding this checkout at
# /workdir. HANDOVER_SCENE=room for an episode saved in that look; REAL_DEMO picks the real demo shown beside.
# Isaac runs headless, one at a time, under guard.py (it refuses to start without 12 GB GPU / 25 GB RAM free).
set -euo pipefail

EPISODE=${1:?usage: run.sh EPISODE_DIR [NAME] [render args]}
NAME=${2:-full}
shift $(($# < 2 ? $# : 2))
REPO=$(cd "$(dirname "$0")/../../.." && pwd)
CONTAINER=${SIM_CONTAINER:-aiworker_jazzy}
INSIDE=/workdir/$(basename "$REPO")
ID=$(basename "$EPISODE")
OUT=sim/out/handover/isaac/$ID
INPUT=sim/out/handover/isaac/input/$ID

mkdir -p "$REPO/$INPUT" "$REPO/$OUT/$NAME"
cp "$EPISODE/meta.json" "$EPISODE/scene_state.npz" "$EPISODE/streams.npz" "$REPO/$INPUT/"

in_box() {
  docker exec -w "$INSIDE" -e OMNI_KIT_ACCEPT_EULA=YES -e PYTHONUNBUFFERED=1 -e HANDOVER_SCENE="${HANDOVER_SCENE:-}" \
    "$CONTAINER" "$@"
}
mujoco_py=/venv/mujoco_venv/bin/python
isaac_py=/venv/issac_venv/bin/python

in_box "$mujoco_py" sim/handover/isaac/export.py "$INPUT" "$OUT/bundle"
in_box env CUDA_VISIBLE_DEVICES= "$isaac_py" sim/handover/isaac/usdscene.py "$OUT/bundle"
moments=$(in_box "$mujoco_py" sim/handover/isaac/report.py "$INPUT" "$OUT/bundle" --moments)
in_box python3 sim/handover/isaac/guard.py --report "$OUT/$NAME/memory.json" -- \
  "$isaac_py" sim/handover/isaac/render.py "$OUT/bundle" "$OUT/$NAME" --masks "$moments" "$@" \
  > "$REPO/$OUT/$NAME/render.log" 2>&1 || { grep -E "^(guard|render):|Traceback" "$REPO/$OUT/$NAME/render.log"; exit 1; }
grep -E "^(guard|render):" "$REPO/$OUT/$NAME/render.log"
in_box "$mujoco_py" sim/handover/isaac/report.py "$INPUT" "$OUT/bundle" "$OUT/$NAME" "$OUT/$NAME/report" --real "${REAL_DEMO:-ep_0003}"
echo "report: $REPO/$OUT/$NAME/report"
