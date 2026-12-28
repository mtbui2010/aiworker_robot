"""lerobot-train with state hiding (sg2_v6/train_statedrop.py, unchanged) and checkpoints only at chosen steps.

usage: SAVE_STEPS=3000,5000,8000 STATE_DROP_P=0.5 python train_save_at.py --config_path=...   (same arguments as lerobot-train)
SAVE_STEPS lists the steps that get a checkpoint (the last step always gets one); unset = the config's save_freq as usual.
Used through run_guarded.sh via TRAIN_CMD; the disk is nearly full, so only the few checkpoints asked for are written.
"""
import os
import sys

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/sg2_v6'))
import train_statedrop  # noqa: E402,F401  (importing it installs the state hiding on LeRobotDataset)
import lerobot.scripts.lerobot_train as lerobot_train  # noqa: E402

STEPS = {int(s) for s in os.environ.get('SAVE_STEPS', '').split(',') if s.strip()}

if STEPS:
    def _save_at_chosen_steps(step, save_freq, total_steps):
        return step in STEPS or step == total_steps

    # lerobot_train imported should_save_checkpoint by name, so its own module global is the one to replace
    lerobot_train.should_save_checkpoint = _save_at_chosen_steps

if __name__ == '__main__':
    print('state hiding on: probability %.2f | checkpoints at %s' % (train_statedrop.P, sorted(STEPS) or 'save_freq'), flush=True)
    lerobot_train.main()
