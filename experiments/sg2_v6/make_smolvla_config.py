"""SmolVLA (450M) fine-tuned from lerobot/smolvla_base on the v5 data (same episodes, split and augmentation).

The base expects cameras camera1..3 and a 6-D state/action; the dataset has head, wrist_l, wrist_r and 16-D state/action. LeRobot builds the
input/output features from the dataset and rename_map maps our camera names onto the base names. Run: python make_smolvla_config.py
"""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
cfg = json.load(open(FT + '/sg2_v5/pi05_sg2_bin_v5_green.json'))
cfg['policy'] = dict(type='smolvla', device='cuda', push_to_hub=False, pretrained_path='lerobot/smolvla_base',
                     chunk_size=50, n_action_steps=50, load_vlm_weights=True,
                     # the policy must expect the RENAMED camera keys, so the features are given here (shapes from the dataset)
                     input_features={'observation.state': {'type': 'STATE', 'shape': [16]},
                                     'observation.images.camera1': {'type': 'VISUAL', 'shape': [3, 480, 848]},
                                     'observation.images.camera2': {'type': 'VISUAL', 'shape': [3, 640, 480]},
                                     'observation.images.camera3': {'type': 'VISUAL', 'shape': [3, 640, 480]}})
cfg['peft'] = None
cfg['rename_map'] = {'observation.images.head': 'observation.images.camera1',
                     'observation.images.wrist_l': 'observation.images.camera2',
                     'observation.images.wrist_r': 'observation.images.camera3'}
for name, steps, batch, smoke in (('smoke_smolvla', 10, 16, True), ('smolvla_sg2_bin_v5', 8000, 16, False)):
    c = dict(cfg, output_dir='%s/runs/%s' % (FT, name), job_name=name, steps=steps, batch_size=batch,
             eval_steps=0 if smoke else 1000, save_freq=1000, log_freq=1 if smoke else 20)
    if smoke:
        c['save_checkpoint'] = False
    path = '%s/sg2_v6/%s.json' % (FT, name)
    json.dump(c, open(path, 'w'), indent=2)
    print('wrote', path)
