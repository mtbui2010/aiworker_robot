"""Train configs for v6 (LoRA on SigLIP + Gemma + expert) and v7 (everything unfrozen, no LoRA).

Both start from the v5 config (same data: 59 episodes of 12-18, 51 train / 8 validation, same augmentation, prompt) so the only
differences from v5 are the ones set here. Run: python make_configs.py
"""
import copy
import json
import os

FT = __import__('os').path.expandvars('$FT_ROOT')
V5 = FT + '/sg2_v5/pi05_sg2_bin_v5_green.json'

# LoRA targets (names checked against the keys of lerobot/pi05_base): q and v projections of the SigLIP vision tower, of the Gemma
# language model and of the action expert, plus the small state/action/time layers that LeRobot's own default also adapts.
LORA_TARGETS = (r'(.*\.gemma_expert\..*\.self_attn\.(q|v)_proj'
                r'|.*paligemma\.model\.language_model\..*\.self_attn\.(q|v)_proj'
                r'|.*vision_tower\..*\.self_attn\.(q|v)_proj'
                r'|model\.(action_in_proj|action_out_proj|time_mlp_in|time_mlp_out))')


def write(name, policy_changes, batch_size=16, steps=5000, smoke=False, peft=None, lr=None):
    cfg = json.load(open(V5))
    cfg['policy'].update(copy.deepcopy(policy_changes))
    if lr is not None:
        cfg['policy']['optimizer_lr'] = lr
        cfg['policy']['scheduler_decay_lr'] = lr / 10
    cfg.update(output_dir='%s/runs/%s' % (FT, name), job_name=name, batch_size=batch_size, steps=steps, peft=peft)
    if smoke:
        cfg.update(eval_steps=0, log_freq=1, save_checkpoint=False, steps=10)
    path = '%s/sg2_v6/%s.json' % (FT, name)
    json.dump(cfg, open(path, 'w'), indent=2)
    print('wrote', path)


# use_peft stays False: lerobot treats policy.use_peft=True as "load an existing adapter"; the top-level "peft" block wraps the base
LORA = dict(use_peft=False, freeze_vision_encoder=False, train_expert_only=False)
PEFT = dict(method_type='LORA', r=16, lora_alpha=32, target_modules=LORA_TARGETS, full_training_modules=[])
FULL = dict(use_peft=False, freeze_vision_encoder=False, train_expert_only=False)

os.makedirs(FT + '/sg2_v6', exist_ok=True)
# LoRA learns with a larger step than a full fine-tune: 1e-4 (v5 used 2.5e-5)
write('smoke_v6', LORA, smoke=True, peft=PEFT, lr=1e-4)
write('pi05_sg2_bin_v6_lora', LORA, peft=PEFT, lr=1e-4)
write('smoke_v6_b8', LORA, batch_size=8, smoke=True, peft=PEFT, lr=1e-4)
write('pi05_sg2_bin_v6_lora_b8', LORA, batch_size=8, peft=PEFT, lr=1e-4)
for batch in (16, 8, 4):
    write('smoke_v7_b%d' % batch, FULL, batch_size=batch, smoke=True)
    write('pi05_sg2_bin_v7_full_b%d' % batch, FULL, batch_size=batch)
