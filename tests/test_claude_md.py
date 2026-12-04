"""CLAUDE.md points to robot_body's design page, stays short and holds no outdated setup step."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from pathlib import Path

CLAUDE = (Path(__file__).resolve().parent.parent / "CLAUDE.md").read_text(encoding="utf-8")


class ClaudeMd(unittest.TestCase):
    def test_it_links_the_design_page_and_stays_short(self):
        self.assertIn("robot_body `docs/design_rules.md`", CLAUDE)
        self.assertLessEqual(len(CLAUDE.splitlines()), 40)

    def test_it_no_longer_waits_for_a_robot_body_branch(self):
        # robot_body's main holds mk/robot.mk and has no such branch
        self.assertNotIn("`integration` branch", CLAUDE)


if __name__ == "__main__":
    unittest.main()
