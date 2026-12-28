"""Remove intermediate checkpoints of the old runs in ft/runs. Keeps each run's last step and every step a vlaserve
alias points at. Prints what it would remove; add --yes to remove. Removed checkpoints cannot be recovered.

usage: python3 $FT_ROOT/prune_old_checkpoints.py [--yes]
"""
import os
import re
import shutil
import sys
from pathlib import Path

RUNS = Path(__import__('os').path.expandvars('$FT_ROOT/runs'))
ALIASES = Path.home() / '.config/vlaserve/models.yaml'


def size(path):
    total = 0
    for root, _, files in os.walk(path):
        total += sum(os.lstat(os.path.join(root, f)).st_size for f in files if not os.path.islink(os.path.join(root, f)))
    return total / 1e9


def main():
    remove = '--yes' in sys.argv
    kept = set(re.findall(r'source:\s*(\S+)/pretrained_model', ALIASES.read_text()))
    total = 0.0
    for run in sorted(RUNS.iterdir()):
        steps = sorted(p for p in (run / 'checkpoints').glob('[0-9]*') if p.is_dir() and not p.is_symlink())
        spare = [p for p in steps[:-1] if str(p) not in kept]
        if not spare:
            continue
        gigabytes = sum(size(p) for p in spare)
        total += gigabytes
        print('%-40s %6.1f GB  remove steps %s  keep %s' % (run.name, gigabytes, ' '.join(p.name for p in spare),
                                                            ' '.join(p.name for p in steps if p not in spare)))
        if remove:
            for step in spare:
                shutil.rmtree(step)
    print('%s %.1f GB' % ('removed' if remove else 'would remove (dry run)', total))


if __name__ == '__main__':
    main()
