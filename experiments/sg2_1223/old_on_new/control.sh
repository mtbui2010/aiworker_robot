#!/bin/bash
# Control on the 8 held-out episodes of 12-18 (same day as training): is the offset special to 12-23?
HERE=${FT_ROOT:-/opt/ft}/sg2_1223/old_on_new
export SET=old8
GREEN="bin the green bottle"
bash $HERE/run.sh act-v5-old8 act_sg2_bin_v5 020000 "$GREEN" 1 g49,g100 4
bash $HERE/run.sh smolvla-v5-s1000-old8 sd_smolvla 003000 "$GREEN" 4 g49,g100 4
bash $HERE/run.sh smolvla-v5-s1001-old8 sd_smolvla_s1 003000 "$GREEN" 4 g49,g100 4
bash $HERE/run.sh smolvla-v4v5-s1001-old8 all_sd_smolvla_s1 008000 "bin the bottle" 4 g49,g100 4
echo control done
