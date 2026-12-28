"""Configs of the 2026-12-19 grid (same data, split and augmentation as v5):
  act_nostate    : ACT without the joint-state input (checks the "state shortcut" idea)
  pi05_lora_all  : pi0.5 LoRA r=32 on every linear layer of the vision tower and the language model, expert + small layers trained fully
  smolvla_full   : SmolVLA everything unfrozen, smaller lr
Run: python make_grid_configs.py
"""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
V5 = json.load(open(FT + '/sg2_v5/pi05_sg2_bin_v5_green.json'))


def write(name, policy, steps, batch, eval_steps, save_freq, smoke_name, peft=None, rename_map=None):
    for run, is_smoke in ((smoke_name, True), (name, False)):
        cfg = json.loads(json.dumps(V5))
        cfg['policy'] = policy
        cfg['peft'] = peft
        cfg['rename_map'] = rename_map or {}
        cfg.update(output_dir='%s/runs/%s' % (FT, run), job_name=run, batch_size=batch,
                   steps=10 if is_smoke else steps, eval_steps=0 if is_smoke else eval_steps,
                   save_freq=save_freq, log_freq=1 if is_smoke else 20)
        if is_smoke:
            cfg['save_checkpoint'] = False
        json.dump(cfg, open('%s/sg2_v6/%s.json' % (FT, run), 'w'), indent=2)
        print('wrote', run)


IMAGES = {'observation.images.head': {'type': 'VISUAL', 'shape': [3, 480, 848]},
          'observation.images.wrist_l': {'type': 'VISUAL', 'shape': [3, 640, 480]},
          'observation.images.wrist_r': {'type': 'VISUAL', 'shape': [3, 640, 480]}}

# ACT: same recipe as act_sg2_bin_v5 but the policy only sees the three cameras
write('act_nostate', dict(type='act', device='cuda', push_to_hub=False, chunk_size=50, n_action_steps=50, input_features=IMAGES),
      steps=20000, batch=8, eval_steps=1000, save_freq=2000, smoke_name='smoke_act_nostate')

# pi0.5: LoRA on all linear layers of vision + language (the expert is NOT lora-wrapped: it is in full_training_modules, so it trains fully)
LINEAR = (r'(.*paligemma\.model\.language_model\..*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)'
          r'|.*vision_tower\..*\.(q_proj|k_proj|v_proj|out_proj|fc1|fc2))')
PEFT = dict(method_type='LORA', r=32, lora_alpha=64, target_modules=LINEAR,
            full_training_modules=['gemma_expert', 'action_in_proj', 'action_out_proj', 'time_mlp_in', 'time_mlp_out'])
pi05 = json.loads(json.dumps(V5['policy']))
pi05.update(use_peft=False, freeze_vision_encoder=False, train_expert_only=False, optimizer_lr=5e-5, scheduler_decay_lr=5e-6)
write('pi05_lora_all', pi05, steps=3000, batch=16, eval_steps=500, save_freq=500, smoke_name='smoke_pi05_lora_all', peft=PEFT)

# SmolVLA full: as smolvla_sg2_bin_v5 (renamed cameras, 16-D state) but everything trainable and a smaller lr (1e-4 overfitted after 2000 steps)
smol = dict(type='smolvla', device='cuda', push_to_hub=False, pretrained_path='lerobot/smolvla_base', chunk_size=50,
            n_action_steps=50, load_vlm_weights=True, freeze_vision_encoder=False, train_expert_only=False, optimizer_lr=3e-5,
            input_features={'observation.state': {'type': 'STATE', 'shape': [16]},
                            'observation.images.camera1': IMAGES['observation.images.head'],
                            'observation.images.camera2': IMAGES['observation.images.wrist_l'],
                            'observation.images.camera3': IMAGES['observation.images.wrist_r']})
write('smolvla_full', smol, steps=4000, batch=16, eval_steps=500, save_freq=500, smoke_name='smoke_smolvla_full',
      rename_map={'observation.images.head': 'observation.images.camera1', 'observation.images.wrist_l': 'observation.images.camera2',
                  'observation.images.wrist_r': 'observation.images.camera3'})
