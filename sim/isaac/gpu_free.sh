#!/bin/bash
# sim/isaac/gpu_free.sh   (on the HOST, before every Isaac start) exit 0 when no other compute process holds the GPU.
# Only speaches and ollama may run beside Isaac: there is one GPU and one Isaac at a time. Anything else is named and
# left alone. GPU_SHARE=1 starts anyway; NVIDIA_SMI=<tool> replaces nvidia-smi (tests).
set -o pipefail
SMI=${NVIDIA_SMI:-nvidia-smi}
SHARED='speaches|ollama'

listed=$("$SMI" --query-compute-apps=pid,process_name --format=csv,noheader) \
    || { echo "Isaac not started: $SMI does not answer (no NVIDIA GPU or driver on this host?)" >&2; exit 1; }
others=$(grep -vE "$SHARED" <<<"$listed" | grep . || true)
[ -z "$others" ] && exit 0
[ "${GPU_SHARE:-0}" = 1 ] && { echo "GPU_SHARE=1: starting beside: $others"; exit 0; }
echo "Isaac not started: another compute process uses the GPU (stop it yourself, or GPU_SHARE=1):" >&2
echo "$others" >&2
exit 1
