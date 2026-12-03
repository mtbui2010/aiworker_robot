"""Names a MuJoCo scene file promises, read from the MJCF text (pure python: no mujoco, no Isaac Lab).

The scene files include the robot model, so the MJCF is the one source for MuJoCo and for Isaac.
issac_view.py checks the converted USD against these names; tests/test_isaac_mjcf.py checks them against
the MuJoCo loader and profile/ffw_bg2.yaml.
"""
import xml.etree.ElementTree as ET
from pathlib import Path

GRASPABLE_PREFIX = "pick_"   # scene convention (sim/scripts/scene_loader.py): bodies named pick_* are items


def flatten(path):
    """Parse an MJCF file and replace every <include file=...> by the children of the included file's root."""
    path = Path(path)
    root = ET.parse(path).getroot()
    _expand(root, path.parent)
    return root


def _expand(element, folder):
    """Inline the includes of `element` in place; an include path is relative to the file that names it."""
    for index, child in reversed(list(enumerate(element))):
        if child.tag != "include":
            _expand(child, folder)
            continue
        included = Path(folder, child.attrib["file"]).resolve()
        sub_root = ET.parse(included).getroot()
        _expand(sub_root, included.parent)
        element.remove(child)
        for offset, sub_child in enumerate(list(sub_root)):
            element.insert(index + offset, sub_child)   # keep the document order of the include


def item_names(path):
    """Names of the graspable bodies (pick_*) of a scene, in document order."""
    return [b.get("name") for b in flatten(path).iter("body") if (b.get("name") or "").startswith(GRASPABLE_PREFIX)]


def robot_joint_names(path):
    """Names of the robot joints: every named <joint> that is not inside an item body (items use free joints)."""
    root = flatten(path)
    in_items = {id(j) for body in root.iter("body") if (body.get("name") or "").startswith(GRASPABLE_PREFIX)
                for j in body.iter("joint")}
    return [j.get("name") for j in root.iter("joint") if j.get("name") and id(j) not in in_items]


def actuated_joint_names(path):
    """Joints driven by an <actuator>, in actuator order: the joints of profile/ffw_bg2.yaml (the rest is passive linkage)."""
    return [a.get("joint") for block in flatten(path).iter("actuator") for a in block if a.get("joint")]
