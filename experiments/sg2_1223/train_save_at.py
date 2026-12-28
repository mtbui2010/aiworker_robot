"""lerobot-train with state hiding (copy of sg2_v6/train_statedrop.py) and checkpoints only at chosen steps
(copy of sg2_all/train_save_at.py).

usage: SAVE_STEPS=3000,5000,8000 STATE_DROP_P=0.5 python train_save_at.py --config_path=...
STATE_DROP_P=0 keeps the joint state always (ACT).
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import train_statedrop  # noqa: E402  (importing it installs the state hiding on LeRobotDataset)
import lerobot.scripts.lerobot_train as lerobot_train  # noqa: E402

STEPS = {int(s) for s in os.environ.get('SAVE_STEPS', '').split(',') if s.strip()}

if STEPS:
    def _save_at_chosen_steps(step, save_freq, total_steps):
        return step in STEPS or step == total_steps

    # lerobot_train imported should_save_checkpoint by name, so its own module global is the one to replace
    lerobot_train.should_save_checkpoint = _save_at_chosen_steps

if __name__ == '__main__':
    print('state hiding probability %.2f | checkpoints at %s' % (train_statedrop.P, sorted(STEPS) or 'save_freq'), flush=True)
    lerobot_train.main()
