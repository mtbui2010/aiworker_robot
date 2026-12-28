#!/usr/bin/env bash
# Probe the given checkpoints one after another: probe_all.sh "label run step" ...   (default: the two v6 ones)
set -u
FT=${FT_ROOT:-/opt/ft}
cd "$FT"
[ $# -eq 0 ] && set -- "v6_2000 pi05_sg2_bin_v6_lora 002000" "v6_5000 pi05_sg2_bin_v6_lora 005000"
for spec in "$@"; do
    set -- $spec
    [ -e "$FT/STOP" ] && break
    bash analysis/run_probe.sh "$1" "runs/$2/checkpoints/$3/pretrained_model"
    tail -1 "logs/probe_$1.log" | cut -c1-250
done
