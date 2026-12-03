"""The manifest of a scene (bodies, geoms, cameras of the COMPILED MuJoCo model) kept as a file for other engines.

The file stores the hash of everything it came from (scene MJCF, includes, assets, scene_loader.py, assets.lock).
The robot service refreshes it at start, so `make run` rebuilds it when any of those differs.
"""
import json
import os


def refresh(driver, folder):
    """(path, one line saying what was done) for the manifest of the driver's scene."""
    path = folder / (driver.scene_file.stem + '.json')
    sources = driver.manifest_sources()  # reading and hashing only; a missing file raises, naming it
    stored = _stored_sources(path)
    if stored == sources:
        return path, 'scene manifest up to date: %s' % path
    try:
        _write(path, driver.manifest())
    except OSError as err:  # the sim runs without it; whoever derives from it must hear that it is missing
        return path, 'WARNING: scene manifest not written: %s (%s)' % (path, err)
    return path, 'scene manifest %s: %s' % (_why(stored, sources), path)


def _stored_sources(path):
    """The sources the stored file came from: None = no file, {} = a file that cannot be read."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())['sources']
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _why(stored, sources):
    """'built' for a new file, else 'rebuilt' with the sources that differ."""
    if stored is None:
        return 'built'
    changed = sorted(name for name in {*stored, *sources} if stored.get(name) != sources.get(name))
    return 'rebuilt (changed: %s)' % ', '.join(changed[:5])


def _write(path, manifest):
    """Replace the file in one step: a reader never sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix('.part')
    part.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n')
    os.replace(part, path)
