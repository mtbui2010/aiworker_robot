"""The existing unattended sim generator (sim/handover/generate.py of the sim-room worktree, unchanged), rendering on the CPU
only, so that it never takes GPU memory next to a training run.

usage: <sim python> gen_cpu.py  (same arguments as generate.py)
"""
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/aiworker_robot_wt_sim-room/sim/handover'))

import generate  # noqa: E402

generate.gpu_busy = lambda *args, **kwargs: True  # "the GPU is taken": every chunk is recorded on the CPU
generate.CPU_JOBS = 10                            # the trainings feed their GPU from the same CPU

if __name__ == '__main__':
    generate.main()
