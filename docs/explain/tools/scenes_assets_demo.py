"""Real run for docs/explain/31_scenes_and_assets.md: add one object to a copy of a scene and watch what changes.

Usage (no docker, no sim container, no port, no network; needs mujoco and sim/third_party):
  PYTHONPATH=<worktree>:<robot_body> /path/to/envs/sim/bin/python docs/explain/tools/scenes_assets_demo.py [A|B|C|D]
Parts: A = the lock file, B = the files a scene is made of, C = add pick_ball, D = the manifest rebuild.
The repo's own scene files are never edited: the demo works in a temporary copy of sim/ (scenes + assets.lock).
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the repo (worktree) folder
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))  # scene_loader lives there
os.environ.setdefault('MUJOCO_GL', 'egl')  # headless; nothing is rendered here

SCENE = 'workbench_pick_place'
NEW_ITEM = ('    <body name="pick_ball" pos="0.70 -0.05 0.76">\n'  # on the bench top (z 0.72) + the radius 0.03
            '      <freejoint/>\n'
            '      <geom type="sphere" size="0.03" mass="0.1" material="blue_item"/>\n'
            '    </body>\n')
ANCHOR = '    <camera name="overview"'  # the new body goes just before the overview camera


def copy_sim(tmp):
    """A copy of sim/scenes + assets.lock in `tmp`, the robot model linked (it is big and git-ignored)."""
    sim = Path(tmp) / 'sim'
    (sim / 'scenes').mkdir(parents=True)
    for source in (ROOT / 'sim' / 'scenes').glob('*.xml'):  # the three scenes and _common.xml
        (sim / 'scenes' / source.name).write_text(source.read_text())
    (sim / 'assets.lock').write_text((ROOT / 'sim' / 'assets.lock').read_text())
    (sim / 'third_party').symlink_to((ROOT / 'sim' / 'third_party').resolve())  # same meshes, no copy
    return sim


def add_ball(sim):
    """Insert the ball into the copy of the scene file (a plain text edit, as the reader does it)."""
    path = sim / 'scenes' / (SCENE + '.xml')
    text = path.read_text()
    assert ANCHOR in text, 'anchor not found: the scene file changed'
    path.write_text(text.replace(ANCHOR, NEW_ITEM + ANCHOR, 1))
    return path


def make_driver(sim):
    """The MuJoCo driver of the copy (what the robot service builds at start)."""
    from robot_body.unified.declaration import load_declaration  # noqa: PLC0415
    from aiworker_robot.mujoco_driver import AiworkerMujocoDriver  # noqa: PLC0415
    declaration = load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', 'mujoco')
    return AiworkerMujocoDriver(declaration, scene=sim / 'scenes' / (SCENE + '.xml'), realtime=False)


def part_a():
    """The lock file: one line per upstream model repository."""
    print('== A: sim/assets.lock (comment lines start with #)')
    for line in (ROOT / 'sim' / 'assets.lock').read_text().splitlines():
        if line.startswith('#'):
            print('  comment:', line)
            continue
        name, url, commit, licence, fetched = line.split()  # five columns, one space between
        print(f'  name={name}\n  commit={commit}\n  licence={licence} fetched={fetched}')


def part_b(sim):
    """The files the scene is made of, with the first 10 characters of each hash."""
    from aiworker_robot.scene_files import scene_sources  # noqa: PLC0415
    sources = scene_sources(sim / 'scenes' / (SCENE + '.xml'))
    print(f'== B: {len(sources)} files make the scene {SCENE}; the first 8 and the scene itself:')
    for name in list(sources)[:8]:
        print(f'  {sources[name][:10]}  {name}')
    print('  ...', len([n for n in sources if n.endswith(".stl") or n.endswith(".obj")]), 'mesh files in all')
    print(f'  {sources[SCENE + ".xml"][:10]}  {SCENE}.xml')


def items_of(driver):
    """{name: mass_kg} of the bodies named pick_* in the compiled model."""
    import scene_loader  # noqa: PLC0415
    return {name: round(mass, 3) for name, mass in scene_loader.graspable_bodies(driver.model).items()}


def part_c(sim):
    """Before and after: the graspable items of the compiled model."""
    print('== C: add pick_ball to the copy of the scene')
    before = make_driver(sim)
    print('  before:', items_of(before))
    before.close()
    add_ball(sim)
    after = make_driver(sim)
    print('  after: ', items_of(after))
    entry = after.items()['pick_ball']  # what the /scene route of the robot service answers for the new item
    print('  driver.items() pick_ball:', {'mass_kg': entry['mass_kg'], 'pos': [round(v, 2) for v in entry['pos']]})
    after.close()


def part_d(sim):
    """The manifest file: built, up to date, rebuilt after the scene file changed, rebuilt after assets.lock changed."""
    from aiworker_robot.scene_manifest import refresh  # noqa: PLC0415
    print('== D: scene_manifest.refresh')
    driver = make_driver(sim)
    folder = Path(sim) / 'manifest'
    path, said = refresh(driver, folder)
    print('  1 first call  :', said.replace(str(sim), '<sim>'))
    print('  2 second call :', refresh(driver, folder)[1].replace(str(sim), '<sim>'))
    driver.close()
    add_ball(sim)  # the scene file changes
    driver = make_driver(sim)
    print('  3 after edit  :', refresh(driver, folder)[1].replace(str(sim), '<sim>'))
    data = json.loads(path.read_text())
    print('    pick_ball in the manifest bodies:', any('pick_ball' in str(body) for body in data['bodies']))
    print('    keys:', sorted(data))
    lock = sim / 'assets.lock'
    lock.write_text(lock.read_text().replace('d8344c0d', 'e8344c0d', 1))  # pretend: another model commit
    print('  4 new lock    :', refresh(driver, folder)[1].replace(str(sim), '<sim>'))
    driver.close()


def main(parts):
    """Run the parts asked for (default all); each part gets a fresh copy of sim/ unless it builds on the one before."""
    with tempfile.TemporaryDirectory() as tmp:
        sim = copy_sim(tmp)
        if 'A' in parts:
            part_a()
        if 'B' in parts:
            part_b(sim)
        if 'C' in parts:
            part_c(sim)
    if 'D' in parts:
        with tempfile.TemporaryDirectory() as tmp:  # a clean copy: the scene is not edited yet
            part_d(copy_sim(tmp))


if __name__ == '__main__':
    main(''.join(sys.argv[1:]).upper() or 'ABCD')
