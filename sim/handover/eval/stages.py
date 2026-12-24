"""How far a run got, from the TRUE sim state. For the report only: nothing here goes to the policy or the client.

Stages: reach (a left finger touched the bottle), grasp (both left fingers held it for the judge's hold time, on the
table or not), lift and handover (the judge's held_by_left / held_by_right), in_box (at rest inside the box, released),
success (the judge's verdict).
"""
from handover.judge import BOTH, HOLD_S

STAGES = ("reach", "grasp", "lift", "handover", "in_box", "success")
FALLEN_COS = 0.5  # the bottle's axis more than 60 degrees from upright


class StageTracker:
    def __init__(self):
        self.reach, self.grasp, self.held_since, self.fell = False, False, None, False

    def update(self, obs, upright_cos=1.0, lifted=False):
        self.reach = self.reach or bool(obs["left"])
        if BOTH <= set(obs["left"]):
            self.held_since = obs["t"] if self.held_since is None else self.held_since
            self.grasp = self.grasp or obs["t"] - self.held_since >= HOLD_S
        else:
            self.held_since = None
        self.fell = self.fell or (upright_cos < FALLEN_COS and not obs["left"] and not obs["right"] and obs["table"])

    def result(self, verdict):
        lift, handover = verdict["held_by_left"], verdict["held_by_right"]
        return {"reach": self.reach or lift, "grasp": self.grasp or lift, "lift": lift, "handover": handover,
                "in_box": verdict["in_box"] and verdict["released"], "success": verdict["success"],
                "knocked_over": self.fell}
