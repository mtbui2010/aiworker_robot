"""{file: sha256} of everything an MJCF scene of sim/scenes is made of.

robot_body.unified.mujoco.sources does this too, but it applies a scene's compiler settings BEFORE those of an
included file; MuJoCo pastes the include in place and the last setting wins, which our scenes rely on (they
include the robot model, then say where its meshes are). This is that reading; the hash is the core's.
"""
import hashlib
import os
import xml.etree.ElementTree as ET
from pathlib import Path

from robot_body.unified.driver import DriverError
from robot_body.unified.mujoco.sources import ASSET_FOLDERS, FILE_ATTRIBUTES, SCENE_FILES


def scene_sources(scene):
    """{path relative to the scene's folder: sha256}; DriverError names a missing file."""
    scene = Path(scene).resolve()
    files, folders, assets = {scene}, {}, []
    _read(scene, scene.parent, files, folders, assets)
    for tag, name in assets:  # the folders are settled only after the whole scene was read
        files.add(Path(os.path.normpath(scene.parent / folders.get(ASSET_FOLDERS[tag], '') / name)))
    sources = {}
    for path in sorted(files):
        if not path.is_file():  # never replace a missing asset by something else
            raise DriverError('missing asset %s (named by the scene %s)' % (path, scene.name))
        sources[Path(os.path.relpath(path, scene.parent)).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return sources


def _read(path, root_folder, files, folders, assets):
    """Walk one XML file in document order, entering every include where it stands."""
    try:
        tree = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as err:
        raise DriverError('missing or unreadable scene file %s: %s' % (path, err)) from err
    for element in tree.iter():
        if element.tag == 'compiler':
            for key in ('meshdir', 'texturedir'):
                value = element.get(key) or element.get('assetdir')  # assetdir is the default of both
                if value:
                    folders[key] = value
        elif element.tag in SCENE_FILES and element.get('file'):  # relative to the main file
            child = Path(os.path.normpath(root_folder / element.get('file')))
            files.add(child)
            _read(child, root_folder, files, folders, assets)
        elif element.tag in ASSET_FOLDERS:
            assets += [(element.tag, element.get(key)) for key in FILE_ATTRIBUTES if element.get(key)]
