"""Real run for docs/explain/00_start_here.md: what the aiworker_robot repo declares, with no ROS, docker or network.

Usage (from the repo root):
    PYTHONPATH=.:../robot_body python docs/explain/tools/start_demo.py
It only reads files: variants, skill table, AI cards, camera topics, scene files, default ports.
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]  # the repo root
sys.path.insert(0, str(ROOT))  # so `aiworker_robot` imports without an install

from aiworker_robot import profile, serve, site  # noqa: E402  (after the path line)
from aiworker_robot.configs import skills_config, tasks  # noqa: E402


def variants():
    """Each variant file: its status and which file it extends."""
    for path in sorted((ROOT / 'variants').glob('*.yaml')):
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
        print('variant %-8s status=%-9s extends=%s' % (path.stem, data.get('status', 'supported'), data['extends']))


def skills():
    """The skill table robot_agent reads, and the same names in the manifest."""
    manifest = yaml.safe_load((ROOT / 'aiworker_robot/configs/manifest.yaml').read_text(encoding='utf-8'))
    declared = [s['name'] for s in manifest['skills']]
    print('skills in SKILL_CONFIGS: %d; in manifest.yaml: %d; same set: %s'
          % (len(skills_config.SKILL_CONFIGS), len(declared), set(declared) == set(skills_config.SKILL_CONFIGS)))


def cards():
    """The three AI cards and what each one needs."""
    for name, card in tasks.AI_CARDS.items():
        print('card %-8s kind=%-7s server=%s' % (name, card['kind'], card['servers'][0]['url']))


def ports():
    """The default ports written in the code (not the ones a make run chooses)."""
    print('API default port:', serve.DEFAULT_API_PORT, '| scene default port:', site.DEFAULT_SCENE_PORT)


def scenes():
    """The scene files and the profile that loads."""
    print('scenes:', sorted(p.stem for p in (ROOT / 'sim/scenes').glob('*.xml') if not p.stem.startswith('_')))
    loaded = profile.load('ffw_bg2')
    print('profile ffw_bg2 loads; top-level keys:', len(loaded))


if __name__ == '__main__':
    for step in (variants, skills, cards, ports, scenes):
        step()
