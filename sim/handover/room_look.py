"""Which look the scene has: "photo" (flat pictures of the real frames, the default) or "room" (the measured 3D room).

apply() turns the loaded config into the one of a look. "room" takes over the values of config "room": the refined
wrist mounts, the measured table height, box and bottle sizes. "photo" leaves every number as configured.
"""
import copy

LOOKS = ("photo", "room")


def apply(config, look=None):
    """A config for `look` (None: config "scene_look"); the input is not changed."""
    look = look or config.get("scene_look", "photo")
    if look not in LOOKS:
        raise ValueError(f"unknown scene look {look!r}; have {list(LOOKS)}")
    out = copy.deepcopy(config)
    out["scene_look"] = look
    if look == "photo":
        return out
    room = out["room"]
    for name, mount in room["cameras"].items():
        if name != "source":
            out["cameras"][name].update(mount)
    measured = room["measured"]
    out["table"]["height_m"] = measured["table_height_m"]
    out["box"]["size_m"] = measured["box_size_m"]
    out["bottle"].update(measured["bottle"])
    out["task"].update({k: v for k, v in measured.get("task", {}).items() if k != "source"})
    out["days"] = room.get("days", {}).get("list", [])  # sampling.day() draws one of them per episode
    return out
