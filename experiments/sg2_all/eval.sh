#!/usr/bin/env bash
# Offline probes of one sg2_all checkpoint on the ORIGINAL v5 held-out episodes [3,10,17,25,32,39,46,54], prompt "bin the bottle":
#   grasp (probe_grasp.py, GRASP_AHEAD=49), object (probe_object.py), cm (probe_cm.py) - the same probes and settings as
#   analysis/run_grasp.sh, run_object.sh, run_cm.sh, through probe_prompt.py (only the prompt differs). One at a time, each in a
#   40G RAM scope; a probe is skipped while the GPU holds > 14000 MiB (a training is running) and never overwrites an output.
# usage: eval.sh RUN STEP      e.g. eval.sh all_sd_smolvla_s1 3000
#   -> analysis/out/{grasp_a49,object,cm}_RUN_STEP*, logs/{grasp_a49,object,cm}_RUN_STEP.log
# Compare: hidden-50% v5-only runs, grasp val err 0.057-0.062 rad at step 3000 (4 seeds); not hidden 0.087-0.095; noise about 0.01.
set -u
FT=${FT_ROOT:-/opt/ft}
RUN=${1:?run name}
STEP=$(printf %06d "$((10#${2:?step}))")
CKPT=runs/$RUN/checkpoints/$STEP/pretrained_model
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PROBE_PROMPT='bin the bottle'
cd "$FT" || exit 1
[ -e "$CKPT" ] || { echo "no checkpoint $FT/$CKPT"; exit 1; }

# probe LABEL MODULE OUT MINUTES [ENV=VALUE ...]
probe() {
    local label=$1 module=$2 out=$3 minutes=$4
    shift 4
    if ls "$out"* > /dev/null 2>&1; then echo "$label: $out exists, not overwritten"; return; fi
    local used
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
    if [ "$used" -gt 14000 ]; then echo "$label skipped: GPU used ${used} MiB (> 14000)"; return; fi
    env "$@" systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
        timeout "${minutes}m" "$FT/lerobot05/bin/python" "$FT/sg2_all/probe_prompt.py" "$module" "$CKPT" "$out" > "$FT/logs/$label.log" 2>&1
    echo "$label exit $?"
    grep -a -v "Warning\|warn\|torchcodec\|libav" "$FT/logs/$label.log" | tail -3 | cut -c1-330
}

probe "grasp_a49_${RUN}_${STEP}" probe_grasp "$FT/analysis/out/grasp_a49_${RUN}_${STEP}.json" 40 GRASP_AHEAD=49
probe "object_${RUN}_${STEP}" probe_object "$FT/analysis/out/object_${RUN}_${STEP}.json" 40 PROBE_UNUSED=0
probe "cm_${RUN}_${STEP}" probe_cm "$FT/analysis/out/cm_${RUN}_${STEP}" 60 PROBE_UNUSED=0
