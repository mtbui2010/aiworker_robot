#!/usr/bin/env python3
"""Draw the Map tab's picture of the workbench: python render_topdown.py [--scene workbench_pick_place] [--out FILE].

A camera looks straight down (orthographic: one pixel is the same size everywhere), x of the world to the right and y up the
picture, over the frame that aiworker_robot/configs/tasks.py MAP declares (aiworker_robot/map_frame.py makes it from the scene
file). The robot and the items are hidden: the items are drawn live by the Sim bar, and the arms would cover the table.
Default output: aiworker_robot/configs/map/topdown.png (the file the site folder gets). The frame is checked against MAP first.
To draw without the GPU (Mesa's software GL; the device number is the software one in the EGL device list, 2 on the machine
where this was made, 0 and 1 are the GPU's and crash here):
  MUJOCO_EGL_DEVICE_ID=2 __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json LIBGL_ALWAYS_SOFTWARE=1 \\
  MESA_LOADER_DRIVER_OVERRIDE=swrast python sim/scripts/render_topdown.py
"""
import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))                              # aiworker_robot (plain modules, no robot_body needed)
sys.path.insert(0, str(Path(__file__).resolve().parent))   # scene_loader
os.environ.setdefault("MUJOCO_GL", "egl")                  # headless GL; set before mujoco is imported

import mujoco  # noqa: E402
import scene_loader  # noqa: E402

from aiworker_robot import map_frame  # noqa: E402
from aiworker_robot.configs import tasks  # noqa: E402

CAMERA_HEIGHT_M = 3.0            # above everything in the scene; an orthographic camera shows the same at any height
LIGHT_SHARE = 0.5                # ambient + one overhead light = 1.0: a material shows its own colour, no washed-out wood
HIDDEN_GROUP = 5                # a geom group the renderer does not draw by default
SHOWN_BODIES = ("world", "workbench")  # what the picture keeps: floor, mat and the bench; every other body is hidden
DEFAULT_OUT = REPO / "aiworker_robot" / "configs" / "map" / "topdown.png"


def topdown_model(path, frame):
    """The scene compiled with a camera `topdown` over `frame`, and the robot and the items moved into a hidden geom group."""
    spec = mujoco.MjSpec.from_file(str(path))
    res = frame["resolution"]
    centre = (frame["origin"][0] + frame["width"] * res / 2, frame["origin"][1] + frame["height"] * res / 2)
    camera = spec.worldbody.add_camera(name="topdown", pos=[centre[0], centre[1], CAMERA_HEIGHT_M],
                                       xyaxes=[1, 0, 0, 0, 1, 0],  # camera x = world +x (right), camera y = world +y (up)
                                       fovy=frame["height"] * res)  # orthographic: fovy is the height seen, in metres
    camera.proj = mujoco.mjtProjection.mjPROJ_ORTHOGRAPHIC
    model = spec.compile()
    model.vis.headlight.ambient[:], model.vis.headlight.diffuse[:] = LIGHT_SHARE, 0.0  # flat light: material colours as they are
    model.light_diffuse[:] = 0.0
    model.light_diffuse[0] = LIGHT_SHARE  # the overhead light of scenes/_common.xml; the oblique one is off
    for geom in range(model.ngeom):
        if model.body(model.geom_bodyid[geom]).name not in SHOWN_BODIES:
            model.geom_group[geom] = HIDDEN_GROUP
    return model


def render(path, frame, out):
    """Write the PNG of `frame`; returns the path."""
    model = topdown_model(path, frame)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    renderer = mujoco.Renderer(model, height=frame["height"], width=frame["width"])
    try:
        renderer.update_scene(data, camera="topdown")
        rgb = renderer.render()
    finally:
        renderer.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    Image.fromarray(rgb).save(out)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--scene", default=tasks.ENV_SCENE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    path = scene_loader.SCENE_DIR / f"{args.scene}.xml"
    frame = map_frame.frame_of(map_frame.read_scene(path)["bench"], tasks.MAP_MARGIN_M, tasks.MAP["image"]["frame"]["resolution"])
    if args.scene == tasks.ENV_SCENE and frame != tasks.MAP["image"]["frame"]:
        sys.exit(f"the scene file gives the frame {frame}, tasks.py MAP says {tasks.MAP['image']['frame']}: change one of them")
    print(f"mujoco {mujoco.__version__}, GL={os.environ['MUJOCO_GL']}, frame {frame}")
    print(render(path, frame, args.out))


if __name__ == "__main__":
    main()
