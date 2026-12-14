"""box_member.yaml makes this repo a member of robot_body's shared sim box (robot_body docs/shared_box.md)."""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
# the keys the box reader accepts; used only when the reader (robot_body shared box) is not importable
BOX_KEYS = {"robot", "ros", "apt", "venv", "code", "issac", "issac_pins", "profile"}

try:
    from robot_body.box.members import apt_packages, read_member
except ImportError:  # a robot_body without the box package
    read_member = apt_packages = None


class BoxMember(unittest.TestCase):
    def test_the_repo_declares_itself_as_a_box_member(self):
        path = ROOT / "box_member.yaml"
        self.assertTrue(path.is_file(), "box_member.yaml is missing: the repo would not be a member of the shared box")
        if read_member:
            # the reader of the box: schema, paths inside the repo, names of the sibling repos
            member = read_member(ROOT)
            self.assertEqual((member.robot, member.venv), ("aiworker", "aiworker_venv"))
            self.assertTrue(apt_packages([member], "humble"))  # the apt list named in the file exists and is not empty
        else:
            # an older robot_body: the same facts checked without its reader
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            self.assertEqual(data["robot"], "aiworker")
            self.assertLessEqual(set(data), BOX_KEYS)
            self.assertTrue(all((ROOT / apt).is_file() for apt in data["apt"]))

    def test_the_box_member_declaration_matches_the_makefile(self):
        # the box must install what `make install` installs: the same venv name, and the apt list is the first of BOX_APT
        text = (ROOT / "mk" / "container.mk").read_text(encoding="utf-8")
        data = yaml.safe_load((ROOT / "box_member.yaml").read_text(encoding="utf-8"))
        self.assertIn(f"BOX_VENV        = {data['venv']}", text)
        self.assertIn(f"BOX_APT         = {data['apt'][0]} ", text)


if __name__ == "__main__":
    unittest.main()
