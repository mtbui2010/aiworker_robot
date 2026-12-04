"""Isaac gets the robot and the scenes from the same MJCF files as MuJoCo: names agree (pure python, no Isaac Lab)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ISAAC = ROOT / "sim" / "isaac"
VIEW = ISAAC / "issac_view.py"
SCENES = ROOT / "sim" / "scenes"
PROFILE = ROOT / "profile" / "ffw_bg2.yaml"
MODEL = ROOT / "sim" / "third_party" / "robotis_mujoco_menagerie" / "robotis_ffw" / "ffw_bg2.xml"
SCENE_NAMES = ("workbench_pick_place", "shelf_to_cart_box", "bin_sorting")


def load(path, name):
    """Import a file of sim/ by path (the folders are scripts, not packages)."""
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


def profile_joints():
    """The robot joints of the shared fact file, in order."""
    return [j["name"] for j in yaml.safe_load(PROFILE.read_text())["joints"]]


needs_model = unittest.skipUnless(MODEL.is_file(), "needs sim/third_party (make fetch-models)")


class ViewArguments(unittest.TestCase):
    def setUp(self):
        self.view = load(VIEW, "issac_view")

    def test_scene_resolves_to_the_scene_file_the_mujoco_loader_uses(self):
        args = self.view.parse_args(["--scene", "shelf_to_cart_box"], env={})
        self.assertEqual(args.mjcf, SCENES / "shelf_to_cart_box.xml")

    def test_mjcf_alone_is_a_model_source(self):
        args = self.view.parse_args(["--mjcf", "/x/m.xml"], env={})
        self.assertEqual(args.mjcf, Path("/x/m.xml"))

    def test_unknown_scene_is_refused(self):
        with self.assertRaises(SystemExit):
            self.view.parse_args(["--scene", "nope"], env={})

    def test_no_source_still_refused_naming_all_three(self):
        r = subprocess.run([sys.executable, str(VIEW)], capture_output=True, text=True, env={"PATH": ""})
        self.assertNotEqual(r.returncode, 0)
        for flag in ("--urdf", "--mjcf", "--scene"):
            self.assertIn(flag, r.stderr)


@needs_model
class SameNamesAsMuJoCo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = load(ISAAC / "scene_source.py", "scene_source")

    def test_actuated_joints_equal_the_profile_in_order_for_every_scene(self):
        for scene in SCENE_NAMES:
            with self.subTest(scene=scene):
                names = self.src.actuated_joint_names(SCENES / f"{scene}.xml")
                self.assertEqual(names, profile_joints())
                self.assertEqual(len(names), 19)

    def test_passive_linkage_joints_are_the_only_extra_robot_joints(self):
        extra = set(self.src.robot_joint_names(SCENES / "shelf_to_cart_box.xml")) - set(profile_joints())
        self.assertEqual(len(extra), 6)
        self.assertTrue(all(n.startswith("gripper_") for n in extra), extra)

    def test_items_are_the_pick_bodies_of_the_scene(self):
        self.assertEqual(sorted(self.src.item_names(SCENES / "shelf_to_cart_box.xml")), ["pick_load", "pick_tote"])

    def test_joints_and_items_equal_what_the_mujoco_loader_reports(self):
        try:
            import mujoco
        except ImportError:
            self.skipTest("mujoco is not installed on this python")
        loader = load(ROOT / "sim" / "scripts" / "scene_loader.py", "scene_loader")
        for scene in SCENE_NAMES:
            with self.subTest(scene=scene):
                model, _ = loader.load_scene(scene)
                # free joints (type 0) belong to the items, not to the robot
                hinges = [model.joint(i).name for i in range(model.njnt) if model.jnt_type[i] != 0]
                self.assertEqual(sorted(self.src.robot_joint_names(SCENES / f"{scene}.xml")), sorted(hinges))
                self.assertEqual(sorted(self.src.item_names(SCENES / f"{scene}.xml")),
                                 sorted(loader.graspable_bodies(model)))

    def test_includes_are_resolved_like_mujoco(self):
        root = self.src.flatten(SCENES / "shelf_to_cart_box.xml")
        self.assertIsNotNone(root.find(".//body[@name='pick_tote']"))
        self.assertIsNone(root.find(".//include"))


class Makefile(unittest.TestCase):
    def dry(self, *extra):
        with tempfile.TemporaryDirectory() as d:
            mk = ROOT / "mk" / "issac.mk"
            (Path(d) / "Makefile").write_text(
                f"DOCKER ?= echo\nSIM_CONTAINER ?= c\n.PHONY: venv-issac\nvenv-issac:\n\t@true\n-include {mk}\n")
            return subprocess.run(["make", "-C", d, "-n", "check-issac", "ISSAC_SPEC=x", *extra],
                                  capture_output=True, text=True).stdout

    def test_default_scene_is_shelf_to_cart_box(self):
        self.assertIn("--scene shelf_to_cart_box", self.dry())

    def test_scene_variable_is_passed(self):
        self.assertIn("--scene bin_sorting", self.dry("SCENE=bin_sorting"))

    def test_urdf_wins_and_no_scene(self):
        out = self.dry("ISSAC_URDF=/sim/m.urdf")
        self.assertIn("--urdf /sim/m.urdf", out)
        self.assertNotIn("--scene", out)


if __name__ == "__main__":
    unittest.main()
