"""Dump what a first start writes for each site (BG2 sim, SG2 sim, real SG2) and the pack manifest each one reads, as canonical JSON.

Used by tests/test_site_seed_golden.py: tests/data/site_seed_golden.json must not change when the shipped config files
(buttons*.json, button_groups*.json, manifest*.yaml) are rearranged into layers (docs/layers.md).
Write the golden file on purpose with:  python tools/dump_site_seed.py --write
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # the package, when run as a script
GOLDEN = ROOT / 'tests' / 'data' / 'site_seed_golden.json'
CASES = {  # name -> environment of the start (as the Makefile gives it)
    'bg2_sim': {'ROBOT': 'ffw_bg2', 'AIWORKER_PROFILE': 'ffw_bg2'},
    'sg2_sim': {'ROBOT': 'ffw_sg2', 'AIWORKER_PROFILE': 'ffw_sg2'},
    'real_sg2': {'ROBOT': 'ffw_sg2', 'AIWORKER_PROFILE': 'ffw_sg2', 'AIWORKER_REAL_ROBOT': '1'},
}


def read(path):
    """A written file as data: JSON parsed, text as text, a picture as its sha256."""
    if path.suffix == '.png':
        return 'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()
    text = path.read_text(encoding='utf-8')
    return json.loads(text) if path.suffix == '.json' else text


def seed(env):
    """Every file write_site writes into a fresh folder for `env`, by relative path."""
    from aiworker_robot import site
    with tempfile.TemporaryDirectory() as folder:
        config_dir = site.write_site(folder, env=env)
        return {str(p.relative_to(config_dir)): read(p) for p in sorted(Path(config_dir).rglob('*')) if p.is_file()}


def one_case(name):
    """The data of one case; run in its own process, because tasks.py reads AIWORKER_PROFILE once, at import."""
    from aiworker_robot.configs import real_pack
    env = CASES[name]
    return {'files': seed(env), 'manifest': real_pack.manifest_data(env)}


def snapshot():
    """The golden data: per case (each in a clean process with only that case's variables) the files and the manifest."""
    result = {}
    for name, env in CASES.items():
        clean = {key: os.environ[key] for key in ('PATH', 'HOME', 'PYTHONPATH') if key in os.environ}
        done = subprocess.run([sys.executable, '-B', str(Path(__file__)), '--case', name], env={**clean, **env},
                              capture_output=True, text=True, check=True)
        result[name] = json.loads(done.stdout)
    return result


def text():
    """The canonical JSON text of snapshot()."""
    return json.dumps(snapshot(), indent=1, sort_keys=True) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true', help='write the golden file (only on purpose)')
    parser.add_argument('--case', choices=sorted(CASES), help='(internal) print one case as JSON')
    args = parser.parse_args(argv)
    if args.case:
        sys.stdout.write(json.dumps(one_case(args.case), sort_keys=True))
    elif args.write:
        GOLDEN.write_text(text(), encoding='utf-8')
    else:
        sys.stdout.write(text())
    return 0


if __name__ == '__main__':
    sys.exit(main())
