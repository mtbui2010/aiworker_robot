"""looks.json for one scene look: the base data, changed by its "scenes" entry (stdlib only).

A scene's "rules_first" go before the base material rules; its other keys replace the base ones.
"""
import json
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent / "looks.json"


def looks_for(looks, scene_look):
    """The looks of one scene look; the input is not changed. A scene without an entry uses the base data."""
    change = looks.get("scenes", {}).get(scene_look, {})
    out = {k: v for k, v in looks.items() if k != "scenes"}
    out.update({k: v for k, v in change.items() if k not in ("rules_first", "assumed", "source")})
    if "rules_first" in change:
        out["materials"] = {**looks["materials"], "rules": change["rules_first"] + looks["materials"]["rules"]}
    return out


def load(path, scene_look):
    return looks_for(json.loads(Path(path).read_text()), scene_look)


def camera_factor(scene, kind, camera):
    """How much a light or a picture of this kind is scaled for one camera (1 when the bundle says nothing)."""
    return float(scene.get("camera_factor", {}).get(kind, {}).get(camera, 1.0))
