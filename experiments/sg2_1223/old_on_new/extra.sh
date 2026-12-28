#!/bin/bash
# Three more lanes over one shared job list (claim files stop two lanes doing the same ask).
HERE=${FT_ROOT:-/opt/ft}/sg2_1223/old_on_new
mkdir -p $HERE/claims
# the asks the three running processes of queue.sh already hold
for n in smolvla-v5-s1000 smolvla-v5-s1001 smolvla-v4v5-s1001; do
    for a in g49 g100 h20; do : > $HERE/claims/$n.$a; done
done
GREEN="bin the green bottle"
ANY="bin the bottle"
one() { bash $HERE/run.sh "$1" "$2" "$3" "$4" 4 "$5" 3; echo "$1 $5 exit $?"; }
s1002() { one smolvla-v5-s1002 sd_smolvla_s2 003000 "$GREEN" "$1"; }
s1003() { one smolvla-v5-s1003 sd_smolvla_s3 003000 "$GREEN" "$1"; }
mix2() { one smolvla-v4v5-s1002 all_sd_smolvla_s2 008000 "$ANY" "$1"; }
# a lane runs its list in order; a job another lane claimed returns at once
lane_d() { s1002 g49; mix2 g100; s1003 g100; s1002 h20; }
lane_e() { s1003 g49; s1002 g100; mix2 h20; s1003 h20; }
lane_f() { mix2 g49; s1003 g100; s1002 h20; s1003 h20; }
lane_d &
lane_e &
lane_f &
wait
echo extra done
