# Sourced by chain_act_pi.sh and smoke_act_pi.sh: common.sh with the guard at 23.2 GB, and its guarded() turned into one that
# runs train_ap.py without state hiding and saves only step $SAVE_AT.
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
eval "$(declare -f guarded | sed -e 's#STATE_DROP_P=0\.5#STATE_DROP_P=0#' -e 's#SAVE_STEPS=8000#SAVE_STEPS=$SAVE_AT#' \
    -e 's#train_plan\.py#train_ap.py#')"
REAL_SET=$FT/data_1223/lerobot/sg2_1223_train
ROOM2_SET=$PLAN/data/sg2_cotrain_room2
export PLAN_REAL_EPISODES=78
unset PLAN_REAL_SHARE PLAN_DOMAIN_SUFFIX PLAN_ALIGN_WEIGHT PLAN_ALIGN_PROBE PLAN_PHASE_WEIGHTS
