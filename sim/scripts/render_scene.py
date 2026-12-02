#!/usr/bin/env python3
"""Render a scene to a PNG headless: python render_scene.py <scene|all> [--camera overview] [--steps 500].

Output: sim/out/<scene>.png (or <scene>_<camera>.png for other cameras). Uses EGL, falls back to osmesa.
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # import scene_loader from this folder
os.environ.setdefault("MUJOCO_GL", "egl")                  # headless GL; set before mujoco is imported

import mujoco  # noqa: E402
import scene_loader  # noqa: E402

OUT_DIR = scene_loader.SIM_DIR / "out"


def write_png(path, rgb):
    """Save an RGB array as PNG (uses PIL if present, else mujoco-free minimal writer via imageio)."""
    try:
        from PIL import Image
        Image.fromarray(rgb).save(path)
    except ImportError:
        import imageio.v2 as imageio
        imageio.imwrite(path, rgb)


def render_to_file(scene, camera, steps, size):
    model, data = scene_loader.load_scene(scene)
    scene_loader.step(model, data, steps)                   # let the items settle on their supports
    rgb = scene_loader.render(model, data, camera, *size)
    suffix = "" if camera == "overview" else f"_{camera}"
    path = OUT_DIR / f"{scene}{suffix}.png"
    write_png(path, rgb)
    return path


def render_with_fallback(scene, camera, steps, size):
    """Try the requested GL backend; if it fails, restart this script once with osmesa."""
    try:
        return render_to_file(scene, camera, steps, size)
    except Exception as err:                                # EGL init errors surface as various exception types
        if os.environ.get("MUJOCO_GL") == "osmesa":
            raise
        print(f"GL backend {os.environ.get('MUJOCO_GL')} failed ({err}); retrying with osmesa", file=sys.stderr)
        # MUJOCO_GL is read when mujoco is imported, so the only way to switch is a fresh process
        os.execve(sys.executable, [sys.executable] + sys.argv, {**os.environ, "MUJOCO_GL": "osmesa"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", help="scene name or 'all'")
    parser.add_argument("--camera", default="overview", help="overview, head_cam, wrist_l_cam or wrist_r_cam")
    parser.add_argument("--steps", type=int, default=500, help="simulation steps before the picture")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=720)
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    names = scene_loader.list_scenes() if args.scene == "all" else [args.scene]
    print(f"mujoco {mujoco.__version__}, GL={os.environ['MUJOCO_GL']}")
    for name in names:
        print(render_with_fallback(name, args.camera, args.steps, (args.width, args.height)))


if __name__ == "__main__":
    main()
