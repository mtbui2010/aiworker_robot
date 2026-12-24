"""The Isaac re-render of handover episodes: memory guard, moments, bundle and USD. No Isaac, no GPU.

Parts that need numpy, mujoco or pxr skip without them.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
FOLDER = SIM / "handover" / "isaac"
sys.path.insert(0, str(SIM))

from handover.isaac import guard, lookfile  # noqa: E402

try:
    import numpy as np

    from handover.isaac import aligned, render, report, shapes
except ImportError:
    np = aligned = render = report = shapes = None

try:
    import mujoco

    from handover.isaac import export
except ImportError:
    mujoco = export = None

try:
    from pxr import Usd, UsdGeom, UsdShade

    from handover.isaac import usdscene
except ImportError:
    usdscene = None


class GuardTest(unittest.TestCase):
    def test_refuses_without_the_memory_the_owner_asks_for(self):
        self.assertIsNone(guard.start_refusal(12288, 25600, None))
        self.assertIn("GPU", guard.start_refusal(12287, 60000, None))
        self.assertIn("RAM", guard.start_refusal(20000, 25599, None))
        self.assertIn("already runs", guard.start_refusal(20000, 60000, "123"))

    def test_stops_before_the_training_guard_would(self):
        self.assertIsNone(guard.stop_reason(20000, 8000))
        self.assertIn("GPU", guard.stop_reason(20001, 60000))
        self.assertIn("RAM", guard.stop_reason(100, 7999))
        self.assertLess(guard.LIMITS["stop_gpu_used_mib"], 22000)
        self.assertGreater(guard.LIMITS["stop_ram_free_mib"], 5000)


class IsolationTest(unittest.TestCase):
    def test_the_renderer_never_reads_the_judge_or_the_expert(self):
        for path in FOLDER.glob("*.py"):
            imported = []
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import):
                    imported += [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    imported += [f"{node.module}.{a.name}" for a in node.names]
            bad = [n for n in imported if any(part in n.split(".") for part in ("judge", "expert", "episode"))]
            self.assertEqual(bad, [], path.name)

    def test_every_look_is_marked_assumed(self):
        looks = json.loads((FOLDER / "looks.json").read_text())
        for part in ("materials", "lights", "render"):
            self.assertTrue(looks[part]["assumed"], part)
        self.assertIn("plain", [r.get("match") for r in looks["materials"]["rules"]])


class SceneLookTest(unittest.TestCase):
    LOOKS = {"materials": {"assumed": True, "rules": [{"match": "tex_", "a": 1}]}, "lights": {"n": 1},
             "scenes": {"room": {"assumed": True, "rules_first": [{"match": "tex_room_", "a": 2}], "lights": {"n": 2}}}}

    def test_a_scene_puts_its_rules_first_and_replaces_the_rest(self):
        before = json.dumps(self.LOOKS)
        room = lookfile.looks_for(self.LOOKS, "room")
        self.assertEqual([r["a"] for r in room["materials"]["rules"]], [2, 1])
        self.assertEqual(room["lights"], {"n": 2})
        photo = lookfile.looks_for(self.LOOKS, "photo")
        self.assertEqual((len(photo["materials"]["rules"]), photo["lights"]), (1, {"n": 1}))
        self.assertEqual(json.dumps(self.LOOKS), before)

    def test_a_camera_factor_is_one_unless_the_bundle_gives_one(self):
        scene = {"camera_factor": {"exposure": {"wrist_l_cam": 0.5}}}
        self.assertEqual(lookfile.camera_factor(scene, "exposure", "wrist_l_cam"), 0.5)
        self.assertEqual(lookfile.camera_factor(scene, "exposure", "head_cam"), 1.0)
        self.assertEqual(lookfile.camera_factor({}, "table_light", "head_cam"), 1.0)

    def test_the_room_pictures_get_no_frame_gain_and_are_marked_assumed(self):
        looks = json.loads((FOLDER / "looks.json").read_text())
        self.assertTrue(looks["scenes"]["room"]["assumed"])
        self.assertTrue(looks["scenes"]["room"]["lights"]["assumed"])
        gains = lookfile.looks_for(looks, "room")["exposure"]["gain"]
        self.assertEqual(set(gains.values()), {1.0})


@unittest.skipUnless(render, "needs numpy")
class FrameTest(unittest.TestCase):
    def test_frames_by_list_or_stride(self):
        self.assertEqual(render.frame_list("0,5,99", 1, 10), [0, 5])
        self.assertEqual(render.frame_list("", 4, 10), [0, 4, 8])

    def test_only_changing_geoms_are_written_per_frame(self):
        poses = np.zeros((3, 4, 7))
        poses[2, 1, 0] = 0.01
        self.assertEqual(render.moving(poses).tolist(), [1])

    def test_robot_mask_takes_the_pixels_of_robot_geoms(self):
        ids = np.array([[1, 2], [3, 0]])
        labels = {"1": "/World/geoms/g7/shape", "2": "/World/geoms/g8/shape", "3": "/World/lights/dome"}
        self.assertEqual(render.robot_mask(ids, labels, {7}).tolist(), [[True, False], [False, False]])

    def test_moments_follow_the_gripper_joints(self):
        t = np.arange(10, dtype=float)
        state = np.zeros((10, 16))
        state[2:8, 7] = 1.0    # the left hand closes at 2 s
        state[4:, 15] = 1.0    # the right one at 4 s, and never opens
        moments = report.moment_times(t, state)
        self.assertEqual(moments["start"], 1.0)
        self.assertEqual(moments["left grasp"], 3.0)
        self.assertAlmostEqual(moments["hand-over"], 4.8)
        self.assertNotIn("drop", moments)

    def test_iou_of_masks(self):
        a, b = np.array([1, 1, 0, 0], bool), np.array([0, 1, 1, 0], bool)
        self.assertAlmostEqual(report.iou(a, b), 1 / 3)
        self.assertEqual(report.iou(a & False, a & False), 1.0)

    def test_background_numbers_are_averaged_per_camera_and_renderer(self):
        row = lambda renderer, camera, v: {"renderer": renderer, "camera": camera, **{m: v for m in aligned.MEASURES}}  # noqa: E731
        out = aligned.summarise([row("mujoco", "head", 1.0), row("mujoco", "wrist_l", 3.0), row("isaac", "head", 5.0)])
        self.assertEqual(out["all"]["mujoco"]["similarity"], 2.0)
        self.assertEqual(out["head"]["isaac"]["matches"], 5.0)
        self.assertNotIn("isaac", out["wrist_l"])

    def test_the_wrist_picture_is_turned_upright_clockwise_by_the_camera_angle(self):
        picture = np.zeros((240, 424))
        picture[0, -1] = 1  # top right of the sensor, where 270 degrees clockwise brings to the top left
        turned = report.upright(picture, 270)
        self.assertEqual((turned.shape, turned[0, 0]), ((424, 240), 1))
        self.assertEqual(report.upright(np.zeros((376, 672, 3)), 0).shape, (376, 672, 3))


@unittest.skipUnless(np, "needs numpy")
class ShapeTest(unittest.TestCase):
    FOLD = ([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], [[0, 1, 2], [0, 3, 1]])  # two faces at 90 degrees

    def test_a_sharp_edge_stays_sharp_and_a_flat_one_is_smooth(self):
        sharp = shapes.crease_normals(*self.FOLD, 35)
        np.testing.assert_allclose(sharp[:3], [[0, 0, 1]] * 3)
        np.testing.assert_allclose(sharp[3:], [[0, 1, 0]] * 3)
        smooth = shapes.crease_normals(*self.FOLD, 100)
        np.testing.assert_allclose(smooth[0], np.array([0, 1, 1]) / np.sqrt(2), atol=1e-6)

    def test_the_cylinder_is_closed_and_faces_outwards(self):
        verts, faces = shapes.cylinder(0.5, 1.0, 12)
        a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
        self.assertTrue(((np.cross(b - a, c - a) * (a + b + c) / 3).sum(1) > 0).all())
        edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
        self.assertTrue((np.unique(edges, axis=0, return_counts=True)[1] == 2).all())

    def test_a_surface_turned_away_from_the_room_is_turned_back(self):
        verts, faces = [[0, 0, 3], [1, 0, 3], [0, 1, 3]], [[0, 1, 2]]  # normal up: a ceiling seen from above
        self.assertEqual(shapes.inward_order(verts, faces, [0, 0, 1]).tolist(), [[0, 2, 1]])
        self.assertEqual(shapes.inward_order(verts, faces, [0, 0, 5]).tolist(), [[0, 1, 2]])


TINY = """<mujoco><asset><material name="paint" rgba="0.1 0.2 0.3 1"/></asset>
<worldbody><body name="base_link"><geom type="box" size="0.1 0.2 0.3" material="paint" group="2"/>
<geom type="sphere" size="0.1" group="3"/></body><geom type="plane" size="1 1 0.1" rgba="1 0 0 1"/></worldbody></mujoco>"""


@unittest.skipUnless(export, "needs mujoco")
class ExportTest(unittest.TestCase):
    def test_collision_shapes_stay_out_and_colours_are_those_mujoco_draws(self):
        model = mujoco.MjModel.from_xml_string(TINY)
        with tempfile.TemporaryDirectory() as folder:
            geoms, materials, meshes = export.scene_tables(model, folder)
        self.assertEqual([g["type"] for g in geoms], ["plane", "box"])
        self.assertEqual([round(v, 2) for v in geoms[1]["rgba"]], [0.1, 0.2, 0.3, 1.0])
        self.assertEqual((geoms[0]["rgba"], meshes), ([1.0, 0.0, 0.0, 1.0], {}))
        self.assertEqual(list(materials), ["paint"])
        self.assertTrue(export.is_robot(model, geoms[1]["index"]))
        self.assertFalse(export.is_robot(model, geoms[0]["index"]))


@unittest.skipUnless(usdscene and np, "needs pxr")
class UsdTest(unittest.TestCase):
    def test_intrinsics_become_apertures_with_square_pixels(self):
        horizontal, vertical = usdscene.apertures((672, 376), 50.0)
        self.assertAlmostEqual(horizontal / vertical, 672 / 376)
        self.assertAlmostEqual(vertical / 2 / usdscene.FOCAL_MM, np.tan(np.radians(25.0)))

    def test_a_rule_naming_the_geom_wins_over_the_material(self):
        rules = [{"match": "gloss", "a": 1}, {"geom": "neck", "a": 2}, {"match": "plain", "a": 3}]
        self.assertEqual(usdscene.rule_for(rules, "gloss", "neck")["a"], 2)
        self.assertEqual(usdscene.rule_for(rules, "gloss", "body")["a"], 1)
        self.assertEqual(usdscene.rule_for(rules, None)["a"], 3)

    def test_stage_holds_geoms_cameras_and_uv_counted_from_the_bottom(self):
        looks = json.loads((FOLDER / "looks.json").read_text())
        looks["room_middle"] = [1.0, 2.0, 5.0]  # above the test triangle, so its corners keep their order
        geom = {"index": 3, "type": "mesh", "mesh": "m", "size": [0, 0, 0], "rgba": [1, 1, 1, 1], "material": "tex_wall",
                "hidden_from": [], "robot": False, "body": "world", "name": ""}
        scene = {"geoms": [geom], "materials": {"tex_wall": {"name": "tex_wall", "textures": {"head_cam": "a.png"}}},
                 "cameras": {"head_cam": {"column": 0, "size": [672, 376], "fovy_deg": 50.0}}}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "scene.json").write_text(json.dumps(scene))
            np.savez(folder / "meshes.npz", **{"m/verts": np.eye(3, dtype=np.float32), "m/faces": np.array([[0, 1, 2]]),
                                                 "m/uvs": np.zeros((3, 2), np.float32)})
            np.savez(folder / "frames.npz", geom_pose=np.array([[[1, 2, 3, 1, 0, 0, 0]]], np.float32),
                     camera_pose=np.array([[[0, 0, 1, 1, 0, 0, 0]]], np.float32))
            stage = Usd.Stage.Open(str(usdscene.build(folder, looks)))
            mesh = stage.GetPrimAtPath("/World/geoms/g3/shape")
            st = UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st").Get()
            self.assertEqual(tuple(st[0]), (0.0, 1.0))
            self.assertTrue(stage.GetPrimAtPath("/World/cams/head_cam").IsA(UsdGeom.Camera))
            material = UsdShade.MaterialBindingAPI(mesh).ComputeBoundMaterial()[0]
            self.assertEqual(material.GetPath().name, "tex_wall")


if __name__ == "__main__":
    unittest.main()
