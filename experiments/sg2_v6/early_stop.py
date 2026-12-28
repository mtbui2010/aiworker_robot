"""Stop one of MY training runs when the validation loss rises for PATIENCE evaluations in a row above its minimum by more than DELTA.

usage: early_stop.py NAME [PATIENCE=4] [DELTA=0.003]      reads ft/logs/NAME.log and ft/logs/NAME.pid (written by run_guarded.sh)
Sends SIGINT to the `timeout` process of the run (the same signal as its time cap), so the checkpoints stay. Exits when the run ends.
The loss is a weak guide: this only saves GPU time; the checkpoint to use is chosen afterwards with the grasp-time probe.
"""
import os
import re
import signal
import sys
import time
from pathlib import Path

LOGS = Path(__import__('os').path.expandvars('$FT_ROOT/logs'))
name = sys.argv[1]
patience = int(sys.argv[2]) if len(sys.argv) > 2 else 4
delta = float(sys.argv[3]) if len(sys.argv) > 3 else 0.003


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


started = False
waited = 0
while True:
    try:
        pid = int((LOGS / (name + '.pid')).read_text())
    except (OSError, ValueError):
        # the run has not started yet (its smoke run goes first): wait up to 30 minutes for the pid file
        waited += 30
        if started or waited > 1800:
            break
        time.sleep(30)
        continue
    if not alive(pid):
        if started:
            break
        waited += 30                    # a stale pid file of an older run: wait for the new one
        if waited > 1800:
            break
        time.sleep(30)
        continue
    started = True
    losses = [float(v) for v in re.findall(r'eval_loss=([0-9.]+)', (LOGS / (name + '.log')).read_text(errors='ignore'))]
    if len(losses) > patience:
        best = min(losses)
        if all(v > best + delta for v in losses[-patience:]):
            print('early stop %s: last %d evals above best %.4f + %.3f: %s' % (name, patience, best, delta, losses[-patience:]), flush=True)
            os.kill(pid, signal.SIGINT)
            break
    time.sleep(30)
