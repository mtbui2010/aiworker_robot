"""../eval_1223.py for a checkpoint of train_self.py (offline only): each chunk is decoded by the flags it predicts.

usage: eval_self.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
The 16 joints are scored as usual (old, new, strip, and the carry / release asks into plan/stitch/); the flags never enter a
hand error. result['flags'] counts, per phase of the asked frame, how often the announced representation is the rule's one.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import numpy as np  # noqa: E402
import torch  # noqa: E402

import eval_1223  # noqa: E402
import eval_fp32rel  # noqa: E402
import extra_asks  # noqa: E402
import fp32rel  # noqa: E402
import phase  # noqa: E402
import phase_self  # noqa: E402

E = eval_1223


def predict(policy, pre, post, sample, seed):
    """The whole predicted chunk (steps, 18): probe_ckpt.chunk would cut off the flags."""
    batch = {k: v.unsqueeze(0) for k, v in sample.items() if isinstance(v, torch.Tensor) and k.startswith('observation.')}
    batch['task'] = [phase.PROMPT]
    torch.manual_seed(seed)
    with torch.no_grad():
        return post(policy.predict_action_chunk(pre(batch)))[0, :E.P.CHUNK].float().cpu().numpy()


def agreement(decisions, table):
    """Per phase of the asked frame: decisions made, share equal to the rule's representation."""
    out = {}
    for p, name in enumerate(phase.NAMES):
        said = [rep for (split, episode, frame), reps in decisions.items() if table[split, episode][frame] == p
                for rep in reps]
        if said:
            out[name] = dict(decisions=len(said), agree=float(np.mean([r == phase.REP_OF[p] for r in said])),
                             said={phase.REPS[r]: int(said.count(r)) for r in set(said)})
    return out


def main(path, out_json):
    record = json.loads((Path(path) / 'phase.json').read_text())
    fp32rel.install_fp32()
    E.P.load_policy = eval_fp32rel.verified_loader(eval_fp32rel.expert_tensors(path))
    infos = dict(held=E.load_info(E.HELD), train=E.load_info(E.TRAIN))
    tables, decisions = {}, {}
    current = {}                                   # which dataset the frames being asked belong to
    inner_dataset = E.LeRobotDataset

    def dataset(repo_id, root, **kwargs):
        current['split'] = 'train' if Path(root) == E.TRAIN else 'held'
        return inner_dataset(repo_id, root=root, **kwargs)

    def chunk(policy, pre, post, sample, seed=E.P.SEED, **_unused):
        split, episode, frame = current['split'], int(sample['episode_index']), int(sample['frame_index'])
        if (split, episode) not in tables:      # the rule's labels, only to count agreement
            tables[split, episode] = phase.phases(infos[split][episode]['state'], record['thresholds'])
        output = predict(policy, pre, post, sample, seed)
        assert output.shape[1] == phase_self.ACTION_DIM, 'no flags in the output: %s' % (output.shape,)
        joints, rep = phase_self.decode(output, sample['observation.state'].numpy(), record)
        decisions.setdefault((split, episode, frame), []).append(rep)
        return joints

    E.LeRobotDataset, E.P.chunk = dataset, chunk
    partial = Path(out_json + '.partial')
    E.main(path, str(partial))
    result = json.loads(partial.read_text())
    every = infos['train']
    strip = record['subset'] == 'strip'
    if strip:
        E.V5, E.P.VAL = E.TRAIN, sorted(set(every) - set(record['episodes']))
        E.main(path, str(partial), True)
        result['groups']['strip'] = json.loads(partial.read_text())['groups']['old']
        result['strip_episodes'] = E.P.VAL
    row, seed, _ = Path(out_json).stem.split('__')
    (HERE / 'stitch').mkdir(exist_ok=True)
    (HERE / 'stitch' / ('%s__%s.json' % (row, seed))).write_text(json.dumps(extra_asks.score(path, strip)))
    result['flags'] = {name: agreement({k: v for k, v in decisions.items() if k[0] == split}, tables)
                       for split, name in (('held', 'held14'), ('train', 'strip'))
                       if any(k[0] == split for k in decisions)}
    for group, rows in result['flags'].items():
        print('[self] flags %s: %s' % (group, ', '.join('%s %.0f%% of %d' % (n, 100 * v['agree'], v['decisions'])
                                                       for n, v in rows.items())), flush=True)
    partial.write_text(json.dumps(result, indent=1))
    partial.rename(out_json)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
