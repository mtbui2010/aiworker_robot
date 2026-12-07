"""Real run for docs/explain/21_robot_profile.md: read the profile and the declaration, count sourced / assumed / null.

Usage: PYTHONPATH=<this repo>:<robot_body repo> python -I docs/explain/tools/robot_profile_demo.py
No ROS, no server, no network. Reads profile/ffw_bg2.yaml, robot.yaml and variants/*.yaml.

Predictions (written before the first run):
  P1 hardware_facts has about 40 facts and most are `assumed`, a few `null`.
  P2 base_motion is off for ffw_bg2.
  P3 a bare value in a profile raises ProfileError that names the path.
  P4 robot.yaml loads for ffw_bg2 with a long `assumed` list; ffw_sg2 and ffw_sh5 are refused (skeleton).
  P5 profile.load('ffw_sg2') fails: there is no profile file for it.
"""
import copy
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]  # repo root (docs/explain/tools/ -> 3 up)
sys.path.insert(0, str(ROOT))  # the repo package, when run with -I
# robot_body (declaration loader): ROBOT_BODY_DIR, else the folder next to the checkout
sys.path.insert(0, os.environ.get("ROBOT_BODY_DIR") or str(ROOT.parent / "robot_body"))

from aiworker_robot import profile  # noqa: E402  (path is set just above)


def walk_facts(node, path=""):
    """Yield (dotted path, fact) for every {value, source, ref} node under `node`."""
    if profile.is_fact(node):  # a fact is a leaf
        yield path, node
    elif isinstance(node, dict):  # a group: go down
        for key, child in node.items():
            yield from walk_facts(child, f"{path}.{key}" if path else str(key))
    elif isinstance(node, list):  # a list of joints or cameras: index them
        for i, child in enumerate(node):
            name = child.get("name", i) if isinstance(child, dict) else i
            yield from walk_facts(child, f"{path}[{name}]")


def tally(facts):
    """Count facts by source, and the ones whose value is null."""
    counts = Counter(f["source"] for _, f in facts)
    counts["null"] = sum(1 for _, f in facts if f["value"] is None)
    return dict(counts)


def part1_loader():
    """Load the old fact tree with the loader and count its facts."""
    p = profile.load("ffw_bg2")  # merged and checked
    facts = list(walk_facts(p))
    print("1. profile.load('ffw_bg2'): hardware_facts =", len(facts), "facts", tally(facts))
    print("   arms.joints_per_arm      ->", profile.value(p, "arms.joints_per_arm"))
    print("   action.names (null)      ->", profile.value(p, "action.names", "feature off"))
    print("   has base_motion          ->", profile.has(p, "base_motion"))
    print("   base.type                ->", profile.value(p, "base.type"))


def part2_whole_file():
    """Count facts in the whole file: the robot_body part (joints, cameras...) and the old tree."""
    raw = yaml.safe_load((ROOT / "profile" / "ffw_bg2.yaml").read_text())
    body = {k: v for k, v in raw.items() if k != "hardware_facts"}
    print("2. whole profile/ffw_bg2.yaml: top-level keys =", list(raw))
    print("   robot_body part:", tally(list(walk_facts(body))), "| joints =", len(raw["joints"]))
    print("   poses are bare numbers (not facts):", sorted(raw["poses"]))
    joint_facts = [f for _, f in walk_facts(raw["joints"])]
    by_field = Counter()
    for j in raw["joints"]:  # which field is sourced and which is assumed, per joint
        for key in ("lower", "upper", "home", "gain", "max_velocity"):
            by_field[(key, j[key]["source"])] += 1
    print("   joint fields (field, source) ->", dict(sorted(by_field.items())), "of", len(joint_facts))


def part3_broken():
    """Break the profile three ways in a temp folder and read the error."""
    base = yaml.safe_load((ROOT / "profile" / "ffw_bg2.yaml").read_text())["hardware_facts"]
    cases = {
        "bare value": lambda d: d["arms"].__setitem__("count", 2),
        "no ref": lambda d: d["arms"]["count"].__setitem__("ref", ""),
        "base_motion without base": lambda d: d["capabilities"].__setitem__(
            "value", ["base_motion"]),
    }
    print("3. broken copies:")
    for label, damage in cases.items():
        data = copy.deepcopy(base)
        damage(data)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bad.yaml").write_text(yaml.safe_dump(data))
            try:
                profile.load("bad", tmp)
                print("   ", label, "-> loaded (no error)")
            except profile.ProfileError as err:
                print("   ", label, "->", str(err).splitlines()[1].strip())
    try:
        profile.load("ffw_sg2")
    except profile.ProfileError as err:
        print("   profile.load('ffw_sg2') ->", str(err).split(": ")[0][:40])


def part4_declaration():
    """Load robot.yaml for each variant with robot_body's loader."""
    from robot_body.unified.declaration import DeclarationError, load_declaration
    print("4. robot.yaml + variants/ (robot_body load_declaration):")
    for name in (None, "ffw_bg2", "ffw_sg2", "ffw_sh5"):
        try:
            made = load_declaration(ROOT / "robot.yaml", name, "mujoco")
            print(f"    {name}: status={made.status} provides={made.provides()} "
                  f"assumed={len(made.assumed)} supported={made.supported_variants}")
            made.require_supported()
        except DeclarationError as err:
            print(f"    {name}: refused: {str(err)[:100]}")
    made = load_declaration(ROOT / "robot.yaml", "ffw_bg2", "mujoco")
    print("   first 3 assumed:", [str(a)[:60] for a in made.assumed[:3]])
    raw = yaml.safe_load((ROOT / "robot.yaml").read_text())
    facts = list(walk_facts(raw))
    print("   facts written in robot.yaml:", len(facts), tally(facts))


def part5_exercise():
    """The exercise of the page: a child profile that sets only what differs (in a temp folder)."""
    parent = yaml.safe_load((ROOT / "profile" / "ffw_bg2.yaml").read_text())["hardware_facts"]
    child = {  # only the facts that differ; `extends` names the parent file stem
        "extends": "parent",
        "variant": {"value": "demo_swerve", "source": "assumed", "ref": "exercise, not a real robot"},
        "base": {"type": {"value": "swerve", "source": "assumed", "ref": "exercise"}},
        "capabilities": {"value": ["arms_bimanual", "base_motion"], "source": "assumed",
                         "ref": "exercise: only these two"},
    }
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "parent.yaml").write_text(yaml.safe_dump(parent))
        (Path(tmp) / "kid.yaml").write_text(yaml.safe_dump(child))
        kid = profile.load("kid", tmp)
    print("5. exercise: child profile with", len(yaml.safe_dump(child).splitlines()), "lines")
    print("   variant          ->", profile.value(kid, "variant"))
    print("   has base_motion  ->", profile.has(kid, "base_motion"))
    print("   has lift         ->", profile.has(kid, "lift"), "(the child list replaced the parent's whole)")
    print("   joints_per_arm   ->", profile.value(kid, "arms.joints_per_arm"), "(inherited)")


if __name__ == "__main__":
    part1_loader()
    part2_whole_file()
    part3_broken()
    part4_declaration()
    part5_exercise()
