"""Real run of the config layers and the AI cards of the AI Worker (no robot, no server, no network, no port).

Usage: PYTHONPATH=<this repo>:<robot_agent>:<robot_body> python docs/explain/tools/config_cards_demo.py [part]
part = layers | cards | kcare | newrobot (default: all). Used by docs/explain/20_config_and_cards.md.
Every part prints the PREDICTION first (written from reading the code before the first run), then the result.
Nothing is written outside a temporary folder. The tests' offline guard is imported first, so even a slip
could not reach a service on this machine.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]  # this repo
sys.path.insert(0, str(REPO / 'tests'))
import offline_guard  # noqa: E402,F401  (first: a TCP connect to anything this process did not bind is refused)

from aiworker_robot import site  # noqa: E402
from aiworker_robot.configs import tasks  # noqa: E402

PACKAGE = 'aiworker_robot'  # the robot package robot_agent reads CONFIG_LAYERS and AI_CARDS from
SIBLINGS = REPO.parent  # the folder that holds robot_agent, robot_body, kcare_robot


def show(title, prediction, result):
    """Print one case: what we expected, what happened."""
    print(f'\n== {title}')
    print(f'prediction: {prediction}')
    print(f'result    : {result}')


def manager(config_dir, site_dir):
    """The real robot_agent ConfigManager over a site folder and the common folder."""
    from robot_agent.core.config_manager import ConfigManager
    return ConfigManager(site_dir, PACKAGE, common_dir=Path(config_dir) / 'common')


def part_layers():
    """A first start writes two files; a second site changes two keys; a site without ENV is reported."""
    with tempfile.TemporaryDirectory() as run_dir:
        config_dir = site.write_site(run_dir)  # the first start of aiworker_sim
        common_file = config_dir / 'common' / 'skill_configs.json'
        own_site = config_dir / 'locations' / site.SITE
        files = sorted(str(p.relative_to(config_dir)) for p in config_dir.rglob('*.json'))
        show('1. files written at the first start',
             'common/skill_configs.json (FIND_CONFIGS only) and locations/aiworker_sim/skill_configs_override.json (ENV only)',
             files)
        common = json.loads(common_file.read_text())
        site_file = json.loads((own_site / 'skill_configs_override.json').read_text())
        show('2. what each file holds', 'common = {FIND_CONFIGS}; site = {ENV}',
             {'common groups': list(common), 'site groups': list(site_file), 'ENV places': list(site_file['ENV'])})

        mgr = manager(config_dir, own_site)
        mgr.load_saved()
        show('3. merged config of the first site (no override of FIND_CONFIGS)',
             'FIND_CONFIGS equals the common one, key for key (7 keys of tasks.py)',
             {'equal to tasks': mgr.get('FIND_CONFIGS') == tasks.FIND_CONFIGS,
              'effective': mgr.get('FIND_CONFIGS')})

        # a second site of the same robot: two changes, one `null` that removes a key
        lab2 = config_dir / 'locations' / 'lab2'
        lab2.mkdir()
        edit = {'ENV': {}, 'FIND_CONFIGS': {'trials': 3, 'look_head_ry': None, 'colour_hues_deg': {'red': [350, 10]}}}
        (lab2 / 'skill_configs_override.json').write_text(json.dumps(edit))
        mgr2 = manager(config_dir, lab2)
        mgr2.load_saved()
        merged = mgr2.get('FIND_CONFIGS')
        show('4. merged config of site lab2 (trials 3, look_head_ry null, colour_hues_deg replaced whole)',
             'trials 3; look_head_ry gone; colour_hues_deg only {red} (a nested dict is replaced, not merged); the rest as common',
             {'trials': merged['trials'], 'look_head_ry present': 'look_head_ry' in merged,
              'colour_hues_deg': merged['colour_hues_deg'], 'box_threshold': merged['box_threshold'],
              'keys now': sorted(merged)})

        view = mgr2.layers_view()
        show('5. the panel view of lab2 (GET /skill-configs/layers body, built by ConfigManager.layers_view)',
             'missing [] (lab2 has ENV, even empty); shadowed FIND_CONFIGS = its 3 keys; common_readonly False',
             {'missing': view['missing'], 'shadowed': view['shadowed'], 'common_readonly': view['common_readonly'],
              'required': view['required']})

        # a site that saved nothing at all
        bare = config_dir / 'locations' / 'bare'
        bare.mkdir()
        mgr3 = manager(config_dir, bare)
        mgr3.load_saved()
        show('6. a site folder with no file', 'ENV is reported missing; FIND_CONFIGS = common; no error',
             {'missing': mgr3.layers_view()['missing'], 'ENV falls back to tasks': mgr3.get('ENV') == tasks.ENV,
              'FIND = common': mgr3.get('FIND_CONFIGS') == common['FIND_CONFIGS']})

        # the numbers a reader can check: who inherits and who overrides FIND_CONFIGS
        show('7. impact of editing the common FIND_CONFIGS', 'inheriting [aiworker_sim, bare], overriding [lab2]',
             mgr3.common_impact('FIND_CONFIGS'))

        groups = sorted(mgr.get_all())
        show('8. every group a skill can read at this site', 'ENV and FIND_CONFIGS only: the AI Worker declares no others',
             groups)


def part_cards():
    """The three declared cards, cleaned the way robot_agent cleans them, and what a start creates from them."""
    from robot_agent.core.ai_cards import declared
    cards = declared.declared_cards(PACKAGE)
    show('9. the cards robot_agent reads from AI_CARDS',
         'three cards: vlm (vlms, alias llm), stt (voices), detector (visions, skills find+pick); one line each',
         {name: {'kind': c['kind'], 'aliases': c['aliases'], 'skills': c['skills'],
                 'lines': [(s['url'], s['model']) for s in c['servers']]} for name, c in cards.items()})
    item = declared.new_item('detector', cards['detector'])
    show('10. the connection a declared card is created as (connections.json entry)',
         'type visions, name detector, config {agent_name, servers}',
         item)

    # a real start: create_app makes the declared cards that the site lacks (a simulated robot needs no ROS)
    with tempfile.TemporaryDirectory() as run_dir, \
            mock.patch.dict(os.environ, {'ROBOT_AGENT_ROS': 'off'}), \
            mock.patch('robot_agent.state._CURRENT', None):
        config_dir = site.write_site(run_dir)
        from fastapi.testclient import TestClient
        from robot_agent.app_factory import create_app
        client = TestClient(create_app(PACKAGE, config_dir=config_dir, location=site.SITE))
        answer = client.get('/skill-configs/layers')
        body = answer.json()
        saved = json.loads((config_dir / 'locations' / site.SITE / 'connections.json').read_text())
        made = {c['name']: c['type'] for c in saved if c['name'] in cards}
        state_file = config_dir / 'locations' / site.SITE / 'ai_cards.json'
        show('11. a real start of the API on a fresh site (no model server asked)',
             'GET /skill-configs/layers = 200, missing []; connections.json now has vlm, stt, detector; ai_cards.json says migrated',
             {'status': answer.status_code, 'missing': body['missing'], 'common groups': list(body['common']),
              'cards made': made, 'ai_cards.json': json.loads(state_file.read_text()) if state_file.exists() else None})


def load_tasks_of(path):
    """Load a tasks.py (plain data) by its file path, without putting its repo on sys.path."""
    spec = importlib.util.spec_from_file_location('tasks_of_' + path.parts[-4], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def part_kcare():
    """The same two declarations of kcare, read from its tasks.py, set beside ours."""
    kcare_tasks = SIBLINGS / 'kcare_robot' / 'kcare_robot' / 'configs' / 'tasks.py'
    other = load_tasks_of(kcare_tasks)
    kcare_common = json.loads((SIBLINGS / 'kcare_robot' / 'kcare_robot' / 'configs' / 'common' / 'skill_configs.json').read_text())

    def row(module, common_groups):
        return {'required': module.CONFIG_LAYERS['required'], 'common groups': len(common_groups),
                'cards': {n: (c['kind'], len(c['servers']), c.get('skills', [])) for n, c in module.AI_CARDS.items()}}

    show('12. kcare against the AI Worker',
         'same switch keys; kcare: required ENV+MAP, 12 common groups, 6 cards; AI Worker: required ENV, 1 common group, 3 cards',
         {'kcare': row(other, kcare_common), 'aiworker': row(tasks, {'FIND_CONFIGS': 1})})
    show('13. do both declare the mandatory vlm and the same stt model?',
         'yes, yes (same qwen3-vl:8b-instruct and the same whisper); the detector models differ',
         {'vlm model': (other.AI_CARDS['vlm']['servers'][0]['model'], tasks.AI_CARDS['vlm']['servers'][0]['model']),
          'stt model': (other.AI_CARDS['stt']['servers'][0]['model'], tasks.AI_CARDS['stt']['servers'][0]['model']),
          'detector model': (other.AI_CARDS['detector']['servers'][0]['model'],
                             tasks.AI_CARDS['detector']['servers'][0]['model'])})


def part_newrobot():
    """Run `make new-robot` in a temporary folder and compare what it writes with the AI Worker."""
    body = SIBLINGS / 'robot_body'
    with tempfile.TemporaryDirectory() as parent:
        env = dict(os.environ, PYTHONPATH=str(body))
        done = subprocess.run([sys.executable, '-B', '-m', 'robot_body.newrobot', 'demo_arm', '--dir', parent],
                              capture_output=True, text=True, env=env, check=False)
        folder = Path(parent) / 'demo_arm_robot'
        configs = sorted(str(p.relative_to(folder)) for p in (folder / 'demo_arm_robot' / 'configs').rglob('*') if p.is_file())
        generated = load_tasks_of(folder / 'demo_arm_robot' / 'configs' / 'tasks.py')
        common = json.loads((folder / 'demo_arm_robot' / 'configs' / 'skill_configs.json').read_text())
        site_file = json.loads((folder / 'demo_arm_robot' / 'configs' / 'skill_configs_override.json').read_text())
        show('14. make new-robot NAME=demo_arm (into a temporary folder)',
             'exit 0; configs/ holds tasks.py, skill_configs.json, skill_configs_override.json; same 3 cards as the AI Worker',
             {'exit': done.returncode, 'config files': configs,
              'CONFIG_LAYERS': generated.CONFIG_LAYERS, 'cards': list(generated.AI_CARDS),
              'common': common, 'site file': site_file,
              'same cards as aiworker': generated.AI_CARDS == tasks.AI_CARDS,
              'differences': {n: (generated.AI_CARDS[n], tasks.AI_CARDS.get(n)) for n in generated.AI_CARDS
                              if generated.AI_CARDS[n] != tasks.AI_CARDS.get(n)}})


PARTS = {'layers': part_layers, 'cards': part_cards, 'kcare': part_kcare, 'newrobot': part_newrobot}

if __name__ == '__main__':
    for name in (sys.argv[1:] or PARTS):
        PARTS[name]()
