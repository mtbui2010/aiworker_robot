"""../eval_1223.py for a checkpoint of train_phase.py (offline only: the saved processors do not undo the phase mix).

usage: eval_phase.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
Each ask takes its phase from the states up to the asked frame, adds the representation to the task text and turns the output
back into absolute joints with phase.json (beside the weights). Also the carry and release asks (plan/stitch/) and, for a
strip run, the group strip.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import eval_1223  # noqa: E402
import eval_fp32rel  # noqa: E402
import extra_asks  # noqa: E402
import fp32rel  # noqa: E402
import phase  # noqa: E402

E = eval_1223


def main(path, out_json):
    record = json.loads((Path(path) / 'phase.json').read_text())
    fp32rel.install_fp32()
    E.P.load_policy = eval_fp32rel.verified_loader(eval_fp32rel.expert_tensors(path))
    infos = dict(held=E.load_info(E.HELD), train=E.load_info(E.TRAIN))
    tables = {}
    current = {}                                   # which dataset the frames being asked belong to
    inner_dataset, inner_chunk = E.LeRobotDataset, E.P.chunk

    def dataset(repo_id, root, **kwargs):
        current['split'] = 'train' if Path(root) == E.TRAIN else 'held'
        return inner_dataset(repo_id, root=root, **kwargs)

    def chunk(policy, pre, post, sample, **kwargs):
        split, episode, frame = current['split'], int(sample['episode_index']), int(sample['frame_index'])
        if (split, episode) not in tables:
            tables[split, episode] = phase.phases(infos[split][episode]['state'], record['thresholds'])
        rep = phase.REP_OF[tables[split, episode][frame]]
        E.P.PROMPT = '%s, %s' % (phase.PROMPT, phase.REPS[rep])
        output = inner_chunk(policy, pre, post, sample, **kwargs)
        return phase.to_joints(output, rep, sample['observation.state'].numpy(), record)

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
    partial.write_text(json.dumps(result, indent=1))
    partial.rename(out_json)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
