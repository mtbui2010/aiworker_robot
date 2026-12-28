"""Keep one predict.py running: start it when 19.5 GB of RAM is available (it needs about 3.5 GB and stops itself below 15),
start it again after such a stop, give up after the deadline given in minutes.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

OUT = Path(__file__).resolve().parent
ENV = dict(os.environ, OMP_NUM_THREADS='10', MKL_NUM_THREADS='10', OMP_WAIT_POLICY='PASSIVE', HF_HUB_OFFLINE='1',
           MALLOC_ARENA_MAX='2', CUDA_VISIBLE_DEVICES='', PYTHONHASHSEED='0')
END = time.time() + 60 * float(sys.argv[1])


def free_gb():
    line = next(l for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable'))
    return int(line.split()[1]) / 1024 ** 2


while time.time() < END:
    if free_gb() < 19.5:
        time.sleep(20)
        continue
    with open(OUT / 'predict_all.log', 'a') as log:
        child = subprocess.Popen(['nice', __import__('os').path.expandvars('$FT_ROOT/lerobot05/bin/python'), '-B', str(OUT / 'predict.py')], env=ENV,
                                 stdout=log, stderr=subprocess.STDOUT)
        try:
            child.wait(timeout=max(1, END - time.time()))
        except subprocess.TimeoutExpired:
            child.terminate()
            print('deadline')
            break
    if child.returncode == 0:
        print('all done')
        break
    print('predict stopped with code', child.returncode, 'free %.1f GB' % free_gb(), flush=True)
    time.sleep(60)
