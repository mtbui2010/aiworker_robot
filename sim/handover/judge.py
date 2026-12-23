"""Success judge of the handover task: pure logic over observations of the TRUE sim state. No mujoco, no numpy.

Success = the left hand held the bottle off the table, then the right hand held it with the left hand gone, then the
bottle came to rest inside the box with no hand touching it. The expert never reads this module's verdict.

One observation: {"t": s, "left": set of left finger sides touching the bottle ("a", "b"), "right": the same,
"table": bottle touches a table, "bottom_m": height of the bottle's lowest point above the table,
"centre_box": bottle centre (x, y, z) in the box frame (origin at the middle of its bottom), "speed": m/s}
"""

HOLD_S = 0.5            # s: how long a hold must last to count
LIFTED_M = 0.02         # m: the bottle's lowest point above the table
STILL_M_S = 0.05        # m/s: at rest
BOTH = {"a", "b"}       # both fingers of a hand touch: it holds


class Judge:
    def __init__(self, box_size, wall=0.0):
        self.half = (box_size[0] / 2 - wall, box_size[1] / 2 - wall)
        self.rim = box_size[2]
        self.since = {}        # condition -> time it became true
        self.events = []       # (t, name), each name once, in the order it happened
        self.last = None

    def _lasted(self, name, condition, t):
        if not condition:
            self.since.pop(name, None)
            return False
        return t - self.since.setdefault(name, t) >= HOLD_S

    def happened(self, name):
        return any(event == name for _, event in self.events)

    def _record(self, t, name):
        if not self.happened(name):
            self.events.append((round(t, 3), name))

    def update(self, obs):
        t, lifted = obs["t"], not obs["table"] and obs["bottom_m"] > LIFTED_M
        left, right = BOTH <= set(obs["left"]), BOTH <= set(obs["right"])
        if self._lasted("left", left and lifted and not right, t):
            self._record(t, "held_by_left")
        if self._lasted("right", right and lifted and not obs["left"], t) and self.happened("held_by_left"):
            self._record(t, "held_by_right")
        self.last = obs
        # inside the box footprint a table touch is the fall into the box pressing through its thin floor, not a drop
        if self.happened("held_by_left") and not left and not right and obs["table"] and not self.over_box():
            self._record(t, "dropped_on_table")

    def over_box(self):
        x, y, _ = self.last["centre_box"]
        return abs(x) < self.half[0] and abs(y) < self.half[1]

    def in_box(self):
        return self.last is not None and self.over_box() and 0 < self.last["centre_box"][2] < self.rim

    def verdict(self):
        """{"success", "held_by_left", "held_by_right", "in_box", "released", "reason", "events"}."""
        last = self.last or {"left": set(), "right": set(), "speed": 0.0, "table": False}
        out = {"held_by_left": self.happened("held_by_left"), "held_by_right": self.happened("held_by_right"),
               "in_box": self.in_box(), "released": not last["left"] and not last["right"]}
        checks = [(out["held_by_left"], "left hand never held the bottle"),
                  (out["held_by_right"], "right hand never held it alone (handover failed)"),
                  (out["in_box"], "bottle not inside the box at the end"), (out["released"], "a hand still touches the bottle"),
                  (last["speed"] < STILL_M_S, "bottle still moving at the end")]
        reason = next((why for ok, why in checks if not ok), None)
        return {"success": reason is None, "reason": reason, "events": list(self.events), **out}
