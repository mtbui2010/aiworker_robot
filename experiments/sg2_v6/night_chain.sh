#!/usr/bin/env bash
# Night chain of 2026-12-19/20: wait for the ACT variant queue, train SmolVLA and pi0.5 LoRA on the three variants, then probe
# every new checkpoint (swap probe + bottle tests). usage: night_chain.sh ACT_QUEUE_PID   (ft/STOP ends the training part)
set -u
FT=${FT_ROOT:-/opt/ft}
STATUS=$FT/logs/queue_status.log
say() { echo "$(date '+%F %T') $*" | tee -a "$STATUS"; }
ACT_PID=${1:?pid of the ACT queue}
while kill -0 "$ACT_PID" 2>/dev/null; do sleep 30; done
say "night chain: ACT queue ended, starting SmolVLA and pi0.5 variants"
bash "$FT/sg2_v6/queue2.sh" \
    smoke_smolvla_coords:smolvla_coords:2 smoke_smolvla_mask:smolvla_mask:2 smoke_smolvla_both:smolvla_both:2 \
    smoke_pi05lora_coords:pi05lora_coords:5 smoke_pi05lora_mask:pi05lora_mask:5 smoke_pi05lora_both:pi05lora_both:5
say "night chain: training done, probing"
# RUN:VARIANT:STEP ; variant '-' = the original data
for item in act_sg2_bin_v5:-:020000 act_nostate:-:020000 pi05_lora_all_b8:-:001000 \
            act_coords:coords:020000 act_mask:mask:020000 act_both:both:020000 \
            smolvla_coords:coords:003000 smolvla_mask:mask:003000 smolvla_both:both:003000 \
            pi05lora_coords:coords:005000 pi05lora_mask:mask:005000 pi05lora_both:both:005000; do
    IFS=: read -r run variant step <<< "$item"
    [ -e "$FT/runs/$run/checkpoints/$step/pretrained_model" ] || { say "probe $run $step: no checkpoint"; continue; }
    if [ "$variant" = "-" ]; then unset PROBE_VARIANT; else export PROBE_VARIANT=$variant; fi
    bash "$FT/analysis/run_probe.sh" "c_${run}_${step}" "$FT/runs/$run/checkpoints/$step/pretrained_model" | tee -a "$STATUS"
    bash "$FT/analysis/run_object.sh" "${run}_${step} $run $step" | tee -a "$STATUS"
done
say "night chain: all probes done"
