"""Dump the EFFECTIVE declaration of every variant of robot.yaml as canonical JSON (sorted keys), the way robot_body loads it.

Used by tests/test_declaration_golden.py: the golden files in tests/data/declarations/ must not change when the layers of
robot.yaml / variants/ are rearranged. Write them on purpose with:  python tools/dump_declarations.py --write
"""
import argparse
import dataclasses
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / 'tests' / 'data' / 'declarations'
BACKENDS = (None, 'mujoco', 'issac', 'fake')  # None = no backend chosen; the others add the overrides of that backend


def variants():
    """The variant names: one file per variant in variants/."""
    return sorted(path.stem for path in (ROOT / 'variants').glob('*.yaml'))


def plain(value):
    """A declaration value as JSON-able data (dataclasses and tuples become dicts and lists, paths are left out)."""
    if dataclasses.is_dataclass(value):
        return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if isinstance(value, Path):
        return value.name  # an absolute path would differ per checkout
    return value


def dump(variant, root=ROOT):
    """The canonical JSON text of the effective declaration of `variant` for every backend choice."""
    from robot_body.unified.declaration import load_declaration
    result = {}
    for backend in BACKENDS:
        made = load_declaration(Path(root) / 'robot.yaml', variant, backend)
        data = plain(made)
        data.pop('path', None)  # the family file's place
        result[backend or 'none'] = data
    return json.dumps(result, indent=1, sort_keys=True, default=str) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true', help='write the golden files (only on purpose)')
    args = parser.parse_args(argv)
    for variant in variants():
        text = dump(variant)
        if args.write:
            GOLDEN.mkdir(parents=True, exist_ok=True)
            (GOLDEN / (variant + '.json')).write_text(text, encoding='utf-8')
        else:
            sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
