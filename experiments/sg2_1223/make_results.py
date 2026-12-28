"""Write results.md from the eval JSON files (one row per checkpoint and held-out set, then the mean over seeds).

usage: make_results.py [EVAL_DIR] [OUT_MD]     files are named MODEL__SEED__STEP.json
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__import__('os').path.expandvars('$FT_ROOT/sg2_1223'))
ASKS = ['g100', 'g80', 'g60', 'g49', 'h20', 'h10']
TITLES = {'old': 'Old held-out (8 episodes of 12-18)', 'new': 'New held-out (6 episodes of 12-23)',
          'strip': 'Table strip taken out of training (15 episodes, plan/strip_episodes.json)'}
HEADER = '| model | seed | step | grasp rad | ' + ' | '.join(a + ' cm' for a in ASKS) + ' |\n|' + '---|' * 10


def fmt(value, digits):
    return '-' if value is None else '%.*f' % (digits, value)


def cells(values):
    return [fmt(values[0], 3)] + [fmt(v, 1) for v in values[1:]]


def main(eval_dir=HERE / 'eval', out=HERE / 'results.md'):
    rows = []
    for f in sorted(Path(eval_dir).glob('*.json')):
        model, seed, step = f.stem.split('__')
        rows.append((model, seed, int(step), json.loads(f.read_text())['groups']))
    lines = ['# SG2 bottle: held-out results (lower is better)', '',
             '- v5 = trained on 12-18 only (51 episodes); 1223 = 12-18 (51) + 12-23 (27). All asked on the same trimmed held-out set.',
             '- grasp rad: left-arm joint error at the grasp, asked 49 frames before. g*/h* cm: gripper distance (left before grasp,',
             '  right before handover). "average pose" = always answering the training mean of the 1223 set. Seed noise about 0.01 rad.',
             '- v5 SmolVLA ran 3000 steps only: compare it with the 1223 SmolVLA rows at step 3000 for the same step count.',
             '- pi05-v5-sd = v5-only LoRA with state hiding (sd_pi05lora); pi05-v5 = earlier v5-only pi0.5 run at step 5000.',
             '- act is deterministic (1 draw); SmolVLA and pi0.5 cm numbers are means of 8 draws.']
    for group, title in TITLES.items():
        lines += ['', '## ' + title, '', HEADER]
        per_model = {}
        baseline = None
        for model, seed, step, groups in rows:
            if group not in groups:     # only runs trained without a table strip have that group
                continue
            g = groups[group]
            values = [g['grasp_rad']['err']] + [g[a]['cm'] for a in ASKS]
            baseline = [g['grasp_rad']['average']] + [g[a]['cm_average'] for a in ASKS]
            lines.append('| %s | %s | %d | %s |' % (model, seed, step, ' | '.join(cells(values))))
            per_model.setdefault((model, step), []).append(values)
        for (model, step), values in per_model.items():
            if len(values) > 1:
                mean = [None if any(v[i] is None for v in values) else float(np.mean([v[i] for v in values])) for i in range(7)]
                lines.append('| **%s** | mean of %d | %d | %s |' % (model, len(values), step, ' | '.join(cells(mean))))
        if baseline:
            lines.append('| average pose | - | - | %s |' % ' | '.join(cells(baseline)))
    Path(out).write_text('\n'.join(lines) + '\n')
    print('wrote', out, len(rows), 'evals')


if __name__ == '__main__':
    main(*sys.argv[1:3])
