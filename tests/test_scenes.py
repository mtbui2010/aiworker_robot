"""Workshop scenes: all three exist, load, hold a graspable item and the robot, and render a real picture."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "sim" / "scripts"
sys.path.insert(0, str(SCRIPTS))                       # scene_loader lives next to the scene scripts
os.environ.setdefault("MUJOCO_GL", "egl")              # headless render; set before mujoco is imported

try:
    import mujoco  # noqa: F401
    import scene_loader
    HAVE_MUJOCO = True
except ImportError:                                    # system python has no mujoco: the tests skip
    HAVE_MUJOCO = False

REQUIRED_SCENES = {"workbench_pick_place", "shelf_to_cart_box", "bin_sorting"}
PAYLOAD_KG = 3.0                                       # rated load per hand


def models_ready():
    return HAVE_MUJOCO and scene_loader.models_available()


class SceneFilesTest(unittest.TestCase):
    def test_three_required_scene_files_exist(self):
        names = {p.stem for p in (Path(__file__).resolve().parents[1] / "sim" / "scenes").glob("*.xml")}
        self.assertTrue(REQUIRED_SCENES <= names, f"missing scenes: {REQUIRED_SCENES - names}")


@unittest.skipUnless(models_ready(), "needs mujoco and sim/scripts/fetch_models.sh to have run")
class SceneLoadTest(unittest.TestCase):
    def test_each_scene_loads_with_robot_and_graspable_item(self):
        for name in sorted(REQUIRED_SCENES):
            with self.subTest(scene=name):
                model, _ = scene_loader.load_scene(name)
                self.assertGreaterEqual(model.nu, 19, "robot actuators missing")      # 2 arms + lift + head
                self.assertEqual(model.body("arm_base_link").id > 0, True)           # robot torso present
                items = scene_loader.graspable_bodies(model)
                self.assertTrue(items, "no pick_* body in the scene")
                for item, mass in items.items():
                    self.assertTrue(0.0 < mass <= PAYLOAD_KG, f"{item} mass {mass} kg")

    def test_robot_cameras_exist(self):
        model, _ = scene_loader.load_scene("workbench_pick_place")
        for cam in ("head_cam", "wrist_l_cam", "wrist_r_cam"):
            self.assertIn(cam, scene_loader.camera_names(model))

    def test_scene_runs_without_blowing_up(self):
        for name in sorted(REQUIRED_SCENES):
            with self.subTest(scene=name):
                model, data = scene_loader.load_scene(name)
                scene_loader.step(model, data, 200)
                self.assertTrue(data.qpos.__abs__().max() < 10, "state diverged")
                for item in scene_loader.graspable_bodies(model):
                    self.assertGreater(data.body(item).xpos[2], 0.3, f"{item} fell to the floor")


@unittest.skipUnless(models_ready(), "needs mujoco and sim/scripts/fetch_models.sh to have run")
class SceneRenderTest(unittest.TestCase):
    def test_render_is_not_blank(self):
        for name in sorted(REQUIRED_SCENES):
            with self.subTest(scene=name):
                model, data = scene_loader.load_scene(name)
                scene_loader.step(model, data, 50)
                try:
                    rgb = scene_loader.render(model, data, "overview", 320, 240)
                except Exception as err:                      # no GL backend in this environment
                    self.skipTest(f"no offscreen GL: {err}")
                self.assertEqual(rgb.shape, (240, 320, 3))
                self.assertGreater(len({tuple(px) for px in rgb.reshape(-1, 3)[::37]}), 20, "image is one colour")

    def test_cached_renderer_gives_the_same_pixels_as_render_for_every_camera(self):
        model, data = scene_loader.load_scene("workbench_pick_place")
        cached = scene_loader.CachedRenderer(model)
        try:
            for camera in scene_loader.camera_names(model):
                with self.subTest(camera=camera):
                    try:
                        once = scene_loader.render(model, data, camera, 160, 120)
                    except Exception as err:                  # no GL backend in this environment
                        self.skipTest(f"no offscreen GL: {err}")
                    again = cached.render(data, camera, 160, 120)
                    self.assertEqual(again.shape, once.shape)
                    # the GPU may differ between two renders of the same world, also render() against render()
                    # (measured: 1 pixel by 1 grey level); another camera or a stale scene differs far more
                    levels = abs(once.astype(int) - again.astype(int)).max(axis=2)  # per pixel
                    self.assertLessEqual(int(levels.max()), 2)
                    self.assertLessEqual(int((levels > 0).sum()), levels.size // 1000)
        finally:
            cached.close()


if __name__ == "__main__":
    unittest.main()
