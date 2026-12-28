#!/usr/bin/env bash
# Replaces run_all.sh after the no-augmentation run was dropped. usage: finish_aug.sh TRAIN_PID
# Waits for the augmented run, then adds the vlaserve alias. Started detached.
FT=${FT_ROOT:-/opt/ft}
STATUS=$FT/logs/sg2_aug_status.txt
say() { echo "$(date '+%F %T') $*" >> "$STATUS"; }
say "no-augmentation run dropped (owner's choice); only the augmented run"
while kill -0 "$1" 2>/dev/null; do sleep 120; done
if [ -d "$FT/runs/pi05_sg2_bin_v3_aug/checkpoints/010000/pretrained_model" ]; then
    say "augmented run done"
    say "$("$FT/lerobot05/bin/python" -I "$FT/sg2_aug/add_alias.py" 2>&1 | tail -1)"
    say "all done"
else
    say "augmented run FAILED before step 10000 (see logs/pi05_sg2_bin_v3_aug.log); alias not added"
fi
