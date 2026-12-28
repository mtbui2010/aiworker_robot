#!/bin/bash
# All SmolVLA checkpoints (three lanes, 3 threads each), ACT again to save predictions, then the same-day control.
HERE=${FT_ROOT:-/opt/ft}/sg2_1223/old_on_new
ASKS=g49,g100,h20
GREEN="bin the green bottle"
ANY="bin the bottle"
one() { bash $HERE/run.sh "$1" "$2" "$3" "$4" 4 "${5:-$ASKS}" 3; echo "$1 exit $?"; }
old8() { SET=old8 one "$1-old8" "$2" "$3" "$4" g49,g100; }
lane_a() {
    one smolvla-v5-s1000 sd_smolvla 003000 "$GREEN"
    one smolvla-v5-s1002 sd_smolvla_s2 003000 "$GREEN"
    old8 smolvla-v5-s1000 sd_smolvla 003000 "$GREEN"
}
lane_b() {
    one smolvla-v5-s1001 sd_smolvla_s1 003000 "$GREEN"
    one smolvla-v5-s1003 sd_smolvla_s3 003000 "$GREEN"
    old8 smolvla-v5-s1001 sd_smolvla_s1 003000 "$GREEN"
}
lane_c() {
    bash $HERE/run.sh act-v5 act_sg2_bin_v5 020000 "$GREEN" 1 g49,g100,h20 3; echo "act-v5 exit $?"
    one smolvla-v4v5-s1001 all_sd_smolvla_s1 008000 "$ANY"
    one smolvla-v4v5-s1002 all_sd_smolvla_s2 008000 "$ANY"
    old8 smolvla-v4v5-s1001 all_sd_smolvla_s1 008000 "$ANY"
}
lane_a &
lane_b &
lane_c &
wait
echo queue done
