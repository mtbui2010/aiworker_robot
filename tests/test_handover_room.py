"""The "room" look of the handover scene: a switch that is off by default, and the pure geometry behind its pictures."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
sys.path.insert(0, str(SIM))

from handover import room_look  # noqa: E402
from handover.config import HERE, load_config  # noqa: E402

try:
    import mujoco
    import numpy as np

    from handover import expert, room, room_project, room_textures, sampling, world
    from handover.config import MODEL_XML
    READY = True
except ImportError:  # system python without numpy / opencv / mujoco: the tests skip
    READY = False

RAW = json.loads((HERE / "config.json").read_text())


class RoomSwitchTest(unittest.TestCase):
    def test_the_default_look_leaves_every_configured_number_alone(self):
        config = load_config()
        self.assertEqual(config["scene_look"], "photo")
        self.assertEqual({k: v for k, v in config.items()}, RAW)

    def test_the_room_look_takes_the_measured_values_and_leaves_the_input_alone(self):
        config = room_look.apply(RAW, "room")
        measured = RAW["room"]["measured"]
        self.assertEqual(config["box"]["size_m"], measured["box_size_m"])
        self.assertEqual(config["bottle"]["body_height_m"], measured["bottle"]["body_height_m"])
        self.assertEqual(config["cameras"]["head_cam"], RAW["cameras"]["head_cam"])
        self.assertEqual(config["cameras"]["wrist_l_cam"]["focal_px"], RAW["room"]["cameras"]["wrist_l_cam"]["focal_px"])
        self.assertEqual(RAW["scene_look"], "photo")

    def test_the_room_look_takes_the_measured_grasp_and_leaves_the_rest_of_the_task(self):
        task, measured = room_look.apply(RAW, "room")["task"], RAW["room"]["measured"]["task"]
        self.assertEqual(task["left_grasp_height_m"], measured["left_grasp_height_m"])
        self.assertEqual(task["approach"], measured["approach"])
        self.assertEqual(task["source"], RAW["task"]["source"])  # the override's note is not copied over the task's own
        self.assertEqual(task["seconds"], RAW["task"]["seconds"])

    def test_the_collision_radius_of_the_bottle_is_the_same_in_both_looks(self):
        self.assertEqual(room_look.apply(RAW, "room")["bottle"]["body_radius_m"], RAW["bottle"]["body_radius_m"])

    def test_an_unknown_look_is_an_error(self):
        with self.assertRaises(ValueError):
            room_look.apply(RAW, "photoreal")


@unittest.skipUnless(READY, "needs numpy, opencv and mujoco")
class DaysAndApproachTest(unittest.TestCase):
    def test_the_days_follow_their_shares_and_change_only_what_they_list(self):
        config = room_look.apply(RAW, "room")
        days = [sampling.day(config, seed) for seed in range(600)]
        names = [d["day"] for d in days]
        shares = {d["name"]: d["share"] for d in config["days"]}
        for name, share in shares.items():
            self.assertAlmostEqual(names.count(name) / len(names), share / sum(shares.values()), delta=0.07)
        lifts = {d["day"]: d["robot"]["lift_joint"] for d in days}
        self.assertEqual(lifts, {"2026-12-23": -0.25, "2026-12-18": -0.2})
        heights = [d["task"]["left_grasp_height_m"] - config["task"]["left_grasp_height_m"] for d in days]
        self.assertLessEqual(max(map(abs, heights)), config["task"]["grasp_height_jitter_m"])
        self.assertEqual(sampling.day(config, 7), sampling.day(config, 7))
        self.assertEqual(config, room_look.apply(RAW, "room"))

    def test_one_day_alone_gives_every_episode_that_day_and_leaves_the_shares_as_they_are(self):
        config = room_look.apply(RAW, "room")
        for seed in range(100):
            today = sampling.day(config, seed, "2026-12-23")
            self.assertEqual((today["day"], today["robot"]["lift_joint"]), ("2026-12-23", -0.25))
            self.assertEqual(today["task"]["arm_seeds"], RAW["task"]["arm_seeds"])
        self.assertEqual(len(config["days"]), 2)
        with self.assertRaises(ValueError):
            sampling.day(config, 0, "2026-12-01")

    def test_the_default_look_has_no_days(self):
        config = room_look.apply(RAW, "photo")
        self.assertIs(sampling.day(config, 3), config)

    def test_bottle_places_stay_near_the_demos_when_asked(self):
        config = sampling.day(room_look.apply(RAW, "room"), 1)
        task = config["task"]
        for seed in range(50):
            point = sampling.bottle_xy(config, np.random.default_rng(seed))
            moved = [[x + task["bottle_shift_m"][0], y + task["bottle_shift_m"][1]] for x, y in task["bottle_positions"]]
            near = min(max(abs(point[0] - x), abs(point[1] - y)) for x, y in moved)
            self.assertLessEqual(near, task["bottle_jitter_m"] + 1e-4)

    def test_the_approach_path_ends_from_behind_and_the_share_is_the_distance_left(self):
        where = expert.approach_path([0, 0, 0], [0.9, 0, 0], [1, 0, 0])
        np.testing.assert_allclose(where(1.0), [0, 0, 0], atol=1e-6)
        np.testing.assert_allclose(where(0.0), [1, 0, 0], atol=1e-6)
        curved = expert.approach_path([0, 0, 0], [1, -0.1, 0], [1, 0, 0])
        for share in (0.8, 0.5, 0.2):
            self.assertAlmostEqual(float(np.linalg.norm(curved(share) - [1, 0, 0])), share, delta=0.01)
        self.assertLess(curved(0.05)[1], 0)  # the last stretch comes in from the via point's side

    def test_the_approach_lasts_until_the_gripper_command_of_the_drawn_grasp_frame(self):
        approach = {"grasp_frames": [100, 120, 200], "close_lead_frames": 16}
        self.assertAlmostEqual(expert.approach_seconds(approach), (120 - 16) / 15)
        self.assertAlmostEqual(expert.approach_seconds({**approach, "grasp_frame": 200}), (200 - 16) / 15)

    def test_every_measured_approach_runs_from_the_start_to_the_bottle_without_going_back(self):
        config = room_look.apply(RAW, "room")
        tasks = [config["task"]] + [d["task"] for d in config["days"] if "approach" in d.get("task", {})]
        for task in tasks:
            profile = np.array(task["approach"]["profile"])
            self.assertEqual(profile[0].tolist(), [0.0, 0.0])
            self.assertEqual(profile[-1].tolist(), [1.0, 1.0])
            self.assertTrue((np.diff(profile[:, 0]) > 0).all() and (np.diff(profile[:, 1]) >= 0).all())


def normal_of_mesh(surface):
    verts, _, faces = room.mesh_of(surface)
    a, b, c = (verts[k] for k in faces[0])
    normal = np.cross(b - a, c - a)
    return normal / np.linalg.norm(normal)


@unittest.skipUnless(READY, "needs numpy, opencv and mujoco")
class RoomGeometryTest(unittest.TestCase):
    def setUp(self):
        self.config = room_look.apply(RAW, "room")

    def test_every_wall_and_the_ceiling_face_into_the_room(self):
        walls = self.config["room"]["walls"]
        inside = room.point(self.config, (walls["back_a"] + walls["far_a"]) / 2, (walls["right_b"] + walls["left_b"]) / 2, 1.2)
        for surface in room.wall_surfaces(self.config):
            normal = normal_of_mesh(surface)
            np.testing.assert_allclose(normal, room_project.normal_of(surface.corners), atol=1e-9, err_msg=surface.name)
            self.assertGreater(normal @ (inside - np.mean(surface.corners, axis=0)), 0, surface.name)

    def test_a_chair_back_faces_where_the_chair_faces(self):
        u, _ = room.frame(self.config)
        chair = room.chair_surfaces(self.config)[0]  # the first chair stands behind the far table, facing back (180 deg)
        np.testing.assert_allclose(normal_of_mesh(chair), -u, atol=1e-9)

    def test_texture_coordinates_stay_inside_the_picture_s_border(self):
        for surface in room.surfaces(self.config, 0.733):
            uvs = np.array(room.mesh_of(surface)[1])
            self.assertTrue((uvs > 0).all() and (uvs < 1).all(), surface.name)

    def test_the_bottle_shape_points_outwards_and_has_the_measured_height(self):
        profile = room.bottle_profile(self.config["bottle"])
        self.assertAlmostEqual(profile[-1][0], 0.156, places=3)
        verts, _, faces = room.revolve(profile)
        verts = np.array(verts)
        for face in faces:
            a, b, c = verts[face]
            normal = np.cross(b - a, c - a)
            if np.linalg.norm(normal) < 1e-12:
                continue
            middle = (a + b + c) / 3
            outward = np.array([middle[0], middle[1], 0.0])
            self.assertGreaterEqual(normal @ outward if abs(normal[2]) < np.linalg.norm(normal[:2]) else 0.0, 0.0)

    def test_the_bottle_colour_of_one_camera_leaves_the_cap_brown(self):
        cap, sleeve = np.array([40.0, 60.0, 130.0]), np.array([30.0, 60.0, 8.0])
        half = np.tile(sleeve, (100, 20, 1)).astype(np.float32)
        half[:15] = cap
        out = room_textures.recolour(half, np.float32([60, 90, 30]), self.config["bottle"])
        np.testing.assert_allclose(out[0, 0] / out[0, 0, 0], cap / cap[0], rtol=1e-3)  # brighter, same hue
        self.assertGreater(out[60, 0, 2] / sleeve[2], out[60, 0, 1] / sleeve[1])  # the sleeve takes the camera's balance


@unittest.skipUnless(READY and MODEL_XML.is_file(), "needs mujoco and sim/scripts/fetch_models.sh to have run")
class RoomModelTest(unittest.TestCase):
    def build(self, config):
        return world.build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"])

    def contacts(self, model):
        """Every geom that can touch something, as (size, position, friction)."""
        rows = [[*model.geom_size[g], *model.geom_pos[g], *model.geom_friction[g]] for g in range(model.ngeom)
                if model.geom_contype[g] or model.geom_conaffinity[g]]
        return np.array(rows)

    def test_the_room_adds_nothing_to_touch(self):
        same_sizes = json.loads(json.dumps(RAW))
        measured = same_sizes["room"]["measured"]
        measured["table_height_m"], measured["box_size_m"] = RAW["table"]["height_m"], RAW["box"]["size_m"]
        measured["bottle"] = {k: RAW["bottle"][k] for k in measured["bottle"]}
        photo, in_room = self.build(RAW), self.build(room_look.apply(same_sizes, "room"))
        np.testing.assert_allclose(self.contacts(in_room), self.contacts(photo))
        self.assertAlmostEqual(float(in_room.body_mass.sum()), float(photo.body_mass.sum()), places=9)

    def test_exposure_follows_the_camera_and_comes_back(self):
        model = self.build(room_look.apply(RAW, "room"))
        lights = model.light_diffuse.copy()
        world.use_camera_pictures(model, "wrist_l_cam")
        np.testing.assert_allclose(model.light_diffuse, lights * RAW["room"]["exposure"]["wrist_l_cam"], rtol=1e-5)
        world.use_camera_pictures(model, "wrist_l_cam")  # twice is not twice as dim
        np.testing.assert_allclose(model.light_diffuse, lights * RAW["room"]["exposure"]["wrist_l_cam"], rtol=1e-5)
        world.use_camera_pictures(model, "head_cam")
        np.testing.assert_allclose(model.light_diffuse, lights, rtol=1e-5)

    def test_without_a_room_the_lights_are_left_alone(self):
        model = self.build(RAW)
        lights = model.light_diffuse.copy()
        world.use_camera_pictures(model, "wrist_l_cam")
        np.testing.assert_array_equal(model.light_diffuse, lights)

    def test_the_drawn_bottle_keeps_its_collision_shape_out_of_the_picture(self):
        model = self.build(room_look.apply(RAW, "room"))
        for name in ("bottle_body", "bottle_neck", "bottle_cap"):
            self.assertEqual(int(model.geom(name).group[0]), room.HIDDEN_GROUP, name)
            self.assertNotEqual(int(model.geom(name).contype[0]), 0, name)
        self.assertGreaterEqual(mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, "bottle_skin"), 0)


@unittest.skipUnless(READY, "needs numpy and opencv")
class ProjectionTest(unittest.TestCase):
    FLOOR = [[1, 1, 0], [1, -1, 0], [-1, -1, 0], [-1, 1, 0]]

    def test_a_surface_faces_its_visible_side(self):
        np.testing.assert_allclose(room_project.normal_of(self.FLOOR), [0, 0, 1])

    def test_one_odd_view_does_not_reach_the_picture(self):
        seen = np.ones((2, 2), bool)
        quality = np.ones((2, 2), np.float32)
        wall = np.full((2, 2, 3), 100.0, np.float32)
        hand = np.full((2, 2, 3), 250.0, np.float32)
        picture, covered = room_project.combine([(wall, seen, quality), (wall, seen, quality), (hand, seen, quality * 1.5)])
        np.testing.assert_allclose(picture, 100.0)
        self.assertTrue(covered.all())

    def test_texels_no_view_shows_take_the_colour_around_them(self):
        picture = np.full((32, 32, 3), 80.0, np.float32)
        seen = np.ones((32, 32), bool)
        seen[10:20, 10:20] = False
        picture[~seen] = 0
        np.testing.assert_allclose(room_project.fill_unseen(picture, seen)[15, 15], 80.0, atol=1.0)


if __name__ == "__main__":
    unittest.main()
