"""The handover judge on made-up observations: success only for left, then right alone, then at rest inside the box."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
from handover.judge import Judge  # noqa: E402

BOX_SIZE = (0.30, 0.16, 0.12)
BOTH = {"a", "b"}
AIR = {"table": False, "bottom_m": 0.2, "centre_box": (0.5, 0.5, 0.3), "speed": 0.0, "left": set(), "right": set()}
TABLE = {**AIR, "table": True, "bottom_m": 0.0}
IN_BOX = {**AIR, "bottom_m": 0.004, "centre_box": (0.0, 0.0, 0.08)}


def play(*phases):
    """Verdict after a list of (seconds, observation) phases at 10 Hz."""
    judge, t = Judge(BOX_SIZE, wall=0.004), 0.0
    for seconds, obs in phases:
        for _ in range(int(seconds * 10)):
            judge.update({**obs, "t": t})
            t += 0.1
    return judge.verdict()


LEFT = (1.0, {**AIR, "left": BOTH})
RIGHT = (1.0, {**AIR, "right": BOTH})
END = (1.0, IN_BOX)


class JudgeTest(unittest.TestCase):
    def test_left_then_right_then_in_the_box_is_a_success(self):
        verdict = play(LEFT, (1.0, {**AIR, "left": BOTH, "right": BOTH}), RIGHT, END)
        self.assertTrue(verdict["success"], verdict)
        self.assertEqual([name for _, name in verdict["events"]], ["held_by_left", "held_by_right"])

    def test_no_observation_is_not_a_success(self):
        self.assertFalse(Judge(BOX_SIZE).verdict()["success"])

    def test_right_hand_alone_without_the_left_is_not_a_success(self):
        verdict = play(RIGHT, END)
        self.assertFalse(verdict["success"])
        self.assertIn("left", verdict["reason"])

    def test_left_hand_dropping_it_into_the_box_is_not_a_success(self):
        verdict = play(LEFT, END)
        self.assertFalse(verdict["success"])
        self.assertIn("right", verdict["reason"])

    def test_right_never_holding_alone_is_not_a_handover(self):
        verdict = play(LEFT, (2.0, {**AIR, "left": BOTH, "right": BOTH}), END)
        self.assertFalse(verdict["held_by_right"])

    def test_one_finger_touching_is_not_a_hold(self):
        self.assertFalse(play((2.0, {**AIR, "left": {"a"}}), RIGHT, END)["held_by_left"])

    def test_a_short_touch_is_not_a_hold(self):
        self.assertFalse(play((0.2, {**AIR, "left": BOTH}), (1.0, AIR), RIGHT, END)["held_by_left"])

    def test_gripping_the_standing_bottle_is_not_a_lift(self):
        self.assertFalse(play((2.0, {**TABLE, "left": BOTH}), RIGHT, END)["held_by_left"])

    def test_bottle_on_the_table_at_the_end_fails(self):
        verdict = play(LEFT, RIGHT, (1.0, TABLE))
        self.assertFalse(verdict["success"])
        self.assertIn("box", verdict["reason"])
        self.assertIn("dropped_on_table", [name for _, name in verdict["events"]])

    def test_a_hand_still_on_the_bottle_in_the_box_fails(self):
        self.assertFalse(play(LEFT, RIGHT, (1.0, {**IN_BOX, "right": {"a"}}))["success"])

    def test_bottle_above_the_rim_is_not_in_the_box(self):
        self.assertFalse(play(LEFT, RIGHT, (1.0, {**IN_BOX, "centre_box": (0.0, 0.0, 0.2)}))["success"])

    def test_bottle_still_moving_fails(self):
        self.assertFalse(play(LEFT, RIGHT, (1.0, {**IN_BOX, "speed": 0.5}))["success"])


if __name__ == "__main__":
    unittest.main()
