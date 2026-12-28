#!/usr/bin/env bash
# The two 10000-step runs one after the other, then the vlaserve alias. Started detached; status in ft/logs/sg2_aug_status.txt
FT=${FT_ROOT:-/opt/ft}
STATUS=$FT/logs/sg2_aug_status.txt
say() { echo "$(date '+%F %T') $*" >> "$STATUS"; }
say "augmented run starts"
if bash "$FT/sg2_aug/train.sh" pi05_sg2_bin_v3_aug; then
    say "augmented run done"
    say "$("$FT/lerobot05/bin/python" -I "$FT/sg2_aug/add_alias.py" 2>&1 | tail -1)"
else
    say "augmented run FAILED (see logs/pi05_sg2_bin_v3_aug.log); stopping"
    exit 1
fi
say "no-augmentation run starts"
if bash "$FT/sg2_aug/train.sh" pi05_sg2_bin_v3_noaug; then say "no-augmentation run done"; else say "no-augmentation run FAILED"; exit 1; fi
say "all done"
