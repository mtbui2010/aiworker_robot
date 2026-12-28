#!/usr/bin/env bash
# After finish_aug.sh ends (augmented run done or failed): the no-augmentation run, then its alias. usage: then_noaug.sh WAIT_PID
FT=${FT_ROOT:-/opt/ft}
STATUS=$FT/logs/sg2_aug_status.txt
say() { echo "$(date '+%F %T') $*" >> "$STATUS"; }
say "no-augmentation run queued again (owner's choice), after the augmented one"
while kill -0 "$1" 2>/dev/null; do sleep 120; done
say "no-augmentation run starts"
if bash "$FT/sg2_aug/train.sh" pi05_sg2_bin_v3_noaug; then
    say "no-augmentation run done"
    say "$("$FT/lerobot05/bin/python" -I "$FT/sg2_aug/add_alias.py" noaug 2>&1 | tail -1)"
else
    say "no-augmentation run FAILED (see logs/pi05_sg2_bin_v3_noaug.log)"
fi
say "queue finished"
