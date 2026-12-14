"""box_member.yaml makes this repo a member of robot_body's shared sim box (robot_body docs/shared_box.md)."""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
# the keys the box reader accepts; used only when the reader (robot_body shared box) is not importable
BOX_KEYS = {"robot", "ros", "apt", "venv", "venvs", "code", "issac", "issac_pins", "profile"}

try:
    from robot_body.box.members import KEYS, apt_packages, read_member
except ImportError:  # a robot_body without the box package
    read_member = apt_packages = None
    KEYS = set()
# member contract v2 (venvs, @ROS_DISTRO@ in apt paths, issac as a list); an older box reader refuses these keys
V2 = "venvs" in KEYS


class BoxMember(unittest.TestCase):
    def test_the_repo_declares_itself_as_a_box_member(self):
        path = ROOT / "box_member.yaml"
        self.assertTrue(path.is_file(), "box_member.yaml is missing: the repo would not be a member of the shared box")
        if V2:
            # the reader of the box: schema, paths inside the repo, names of the sibling repos
            member = read_member(ROOT)
            self.assertEqual((member.robot, member.venvs), ("aiworker", ("aiworker_venv", "mujoco_venv")))
            # each release reads its own apt file next to common.apt
            self.assertIn("ros-humble-slam-toolbox", apt_packages([member], "humble"))
            self.assertIn("ros-jazzy-rmw-zenoh-cpp", apt_packages([member], "jazzy"))
            self.assertNotIn("ros-jazzy-rmw-zenoh-cpp", apt_packages([member], "humble"))
            # Isaac only on jazzy
            self.assertEqual((member.wants_issac("humble"), member.wants_issac("jazzy")), (False, True))
        else:
            # a box reader that exists but lacks contract v2 would refuse this file: that is a failure
            self.assertFalse(read_member, "robot_body's box reader is too old (no `venvs` key): update robot_body")
            # no robot_body at all: the same facts checked without its reader
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            self.assertEqual(data["robot"], "aiworker")
            self.assertLessEqual(set(data), BOX_KEYS)
            for apt in data["apt"]:
                for distro in data["ros"]:
                    self.assertTrue((ROOT / apt.replace("@ROS_DISTRO@", distro)).is_file())

    def test_the_box_member_declaration_matches_the_makefile(self):
        # the box must install what `make install` installs: the same venv names, and the apt lists of BOX_APT
        text = (ROOT / "mk" / "container.mk").read_text(encoding="utf-8")
        data = yaml.safe_load((ROOT / "box_member.yaml").read_text(encoding="utf-8"))
        self.assertIn(f"BOX_VENV        = {data['venvs'][0]}", text)
        self.assertIn(f"BOX_VENV_mujoco = {data['venvs'][1]}", text)
        # BOX_APT spells the release as $(ROS_DISTRO), the declaration as @ROS_DISTRO@
        apt = " ".join(data["apt"]).replace("@ROS_DISTRO@", "$(ROS_DISTRO)")
        self.assertIn(f"BOX_APT         = {apt}\n", text)


if __name__ == "__main__":
    unittest.main()
