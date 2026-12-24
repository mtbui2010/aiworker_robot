"""The scene of one run, built as sim/handover/run.py builds it for the training data."""
from pathlib import Path

from handover import realism, sampling, textures
from handover.config import load_config
from handover.episode import Episode


def eval_scene(seed):
    """Bottle and box of an evaluation seed (inside the range of the real demos), no randomisation."""
    config = load_config()  # the look of env HANDOVER_SCENE; bottle and box stand at the same places in both looks
    xy, box = sampling.scene(config, seed)
    return {"seed": seed, "bottle_xy": xy, "box_pose": box, "randomize": [], "scene_look": config["scene_look"]}


def recorded_scene(meta):
    """The scene of a saved sim episode (its meta.json), randomisation included."""
    return {"seed": meta["seed"], "bottle_xy": meta["bottle_xy"], "box_pose": meta["box_pose"],
            "randomize": meta["randomize"], "scene_look": load_config()["scene_look"]}  # meta.json does not say


def build(scene, scratch):
    """(episode, config, values, gains) of a scene; `scratch` is where recoloured table pictures are written."""
    base = load_config(look=scene.get("scene_look"))  # a saved result is redrawn in its own look
    values = realism.draw(base, set(scene["randomize"]), scene["seed"])
    config = realism.scene_config(base, values)
    pictures, gains = textures.build(base)
    if not pictures:
        raise RuntimeError("no real frames found (HANDOVER_REAL_DATA): the cameras would not look like the training data")
    pictures = realism.table_pictures(pictures, values, Path(scratch))
    episode = Episode(config, scene["bottle_xy"], scene["box_pose"], pictures, shift=values.get("distractors"),
                      tune=realism.tune_lights(values))
    return episode, config, values, gains
