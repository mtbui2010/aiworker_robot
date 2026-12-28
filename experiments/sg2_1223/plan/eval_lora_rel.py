"""Scoring of a train_lora_rel.py checkpoint: the checks of eval_lora.py (adapters) and eval_fp32rel.py (float32, relative),
plus the carry and release asks into plan/stitch/.

usage: eval_lora_rel.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import eval_lora  # noqa: E402,F401  (installs the adapters and verifies them at every load)
import eval_fp32rel  # noqa: E402
import extra_asks  # noqa: E402

if __name__ == '__main__':
    path, out_json = sys.argv[1], sys.argv[2]
    row, seed, _ = Path(out_json).stem.split('__')
    kept = json.loads((Path(path) / 'train_config.json').read_text())['dataset']['episodes']
    # OUT_JSON appears only after the extra asks, because the chain takes it as "scoring done"; main() installs what they need
    eval_fp32rel.main(path, out_json + '.main')
    (HERE / 'stitch').mkdir(exist_ok=True)
    (HERE / 'stitch' / ('%s__%s.json' % (row, seed))).write_text(json.dumps(extra_asks.score(path, kept is not None)))
    Path(out_json + '.main').rename(out_json)
