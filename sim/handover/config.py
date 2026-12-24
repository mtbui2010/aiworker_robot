"""Load config.json and find the files outside this folder (robot model, real demo frames). No mujoco needed."""
import json
import os
from pathlib import Path

from handover import room_look

HERE = Path(__file__).resolve().parent
SIM_DIR = HERE.parent
REPO = SIM_DIR.parent
MODEL_XML = SIM_DIR / "third_party/robotis_mujoco_menagerie/robotis_ffw/ffw_sg2.xml"  # fetched by scripts/fetch_models.sh
OUT_DIR = SIM_DIR / "out/handover"                                                    # gitignored


def load_config(path=HERE / "config.json", look=None):
    """The config of one scene look (room_look.py): `look`, else env HANDOVER_SCENE, else config "scene_look"."""
    return room_look.apply(json.loads(Path(path).read_text()), look or os.environ.get("HANDOVER_SCENE"))


def data_dir(config):
    """Folder of the real demos, or None: env HANDOVER_REAL_DATA, else <parent of the checkout>/<configured path>."""
    env = os.environ.get("HANDOVER_REAL_DATA")
    path = Path(env) if env else REPO.parent / config["data"]["dir"]
    return path if path.is_dir() else None
