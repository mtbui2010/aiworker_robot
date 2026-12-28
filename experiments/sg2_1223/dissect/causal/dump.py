"""Step 0 (lerobot05 python): joints, grasp frames, raw folders and the few frames the sim step needs. writes eps.npz."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common as K  # noqa: E402
import numpy as np  # noqa: E402

LEADS = (100, 75, 49)
RAW = Path(__import__('os').path.expandvars('$WORK_ROOT/aiworker_data/vla_train'))
RAWS = {'2026-12-18': Path(__import__('os').path.expandvars('$FT_ROOT/data_v5/raw')), '2026-12-23': RAW / 'bin_green_bottle_261223/raw'}
mapping = json.loads((K.FT / 'data_1223/mapping.json').read_text())
out, meta = {}, {}
for split, key in (('train', 'sg2_1223_train'), ('held', 'sg2_1223_heldout')):
    raw = {m['new']: m['raw'] for m in mapping[key]}
    info, frames = K.episodes(split), K.Frames(split)
    for e in sorted(info):
        v = info[e]
        name = '%s%d' % (split, e)
        day, ep = raw[e].split('/')
        body = np.load(RAWS[day] / day / ep / 'streams.npz')['body']
        meta[name] = dict(split=split, ep=e, day=day, raw=raw[e], grasp=v['grasp'], body=np.median(body, 0).tolist())
        out[name + '/state'], out[name + '/action'] = v['state'], v['action']
        leads = [l for l in ((0,) + (LEADS if split == 'held' else ())) if v['grasp'] is not None]
        for lead in leads:
            index = 0 if lead == 0 else v['grasp'] - lead
            if index < 0:
                continue
            sample = frames(e, index)
            for cam in K.CAMS if split == 'held' else ('head',):
                img = (sample['observation.images.' + cam] * 255).round().byte().permute(1, 2, 0).numpy()
                out['%s/%d/%s' % (name, lead, cam)] = img
    print(split, len(info), flush=True)
np.savez_compressed(HERE / 'eps.npz', **out)
(HERE / 'eps.json').write_text(json.dumps(meta))
