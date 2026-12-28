# Sourced by chain_lora.sh and smoke_lora.sh: common.sh with the guard at 23.2 GB, guarded() running train_lora.py and evaluate()
# running eval_lora.py.
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
eval "$(declare -f guarded | sed 's#train_plan\.py#train_lora.py#')"
eval "$(declare -f evaluate | sed 's#\$HERE/eval_1223\.py#$PLAN/eval_lora.py#')"
REAL_SET=$FT/data_1223/lerobot/sg2_1223_train
ROOM2_SET=$PLAN/data/sg2_cotrain_room2
