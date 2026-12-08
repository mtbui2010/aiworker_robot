# Workshop scenes (MuJoCo)

Three scenes with the AI Worker model. All are plain MJCF in `sim/scenes/`; `_common.xml` holds the shared
floor, sky and lights. No ROS is needed to load or render them.

| Scene | Task | Items (`pick_*`, mass) |
|---|---|---|
| `workbench_pick_place` | pick a small part, put it on the green mat | cube 0.08 kg, cylinder 0.25 kg, block 0.6 kg |
| `shelf_to_cart_box` | lift the tote from the upper shelf board to the cart | tote 0.6 kg, load 1.0 kg |
| `bin_sorting` | red cylinders to the left bin, blue boxes to the right bin | 2 cylinders 0.15 kg, 2 boxes 0.2 kg |

`sim/scenes/sg2/workbench_pick_place.xml` (own folder, so the list above and its checks stay the BG2's) is the same bench, mat and items for the SG2 (`tests/test_sg2_scene.py` keeps the two
equal). Its robot is `ffw_sg2`: `scene_loader.py` welds the swerve base to the world (like the BG2's `base: fixed`: the free
joint is dropped and the base stays at the height a free base rests at, 0.0033 m, measured), adds the same three cameras
(mounts assumed as the BG2's, checked by a render, not measured on the robot) and the ready pose is the one of
`profile/ffw_sg2.yaml` (all zero today). It is run by the real motion service on the MuJoCo link
(`python -m aiworker_robot.real --link mujoco`, `make sim-sg2`): the arm, step clip, limits and stop are the robot's, and the
service answers `/scene`, `/rgbd` and `/camera/<name>.png` from this scene (on the robot link they answer 501 `unsupported`).

Every item is under the 3 kg per-hand rating. A body named `pick_*` is a graspable item (free joint);
`scene_loader.graspable_bodies()` lists them.

## Robot model

Downloaded by `bash sim/scripts/fetch_models.sh` into `sim/third_party/` (git-ignored) at the commit locked in
`sim/assets.lock`, the variant-to-path map in `sim/models.yaml`. Source: ROBOTIS `robotis_mujoco_menagerie`,
folder `robotis_ffw`, Apache-2.0 (`robotis_ffw/LICENSE`). It has `ffw_bg2`, `ffw_sg2`, `ffw_sh5`; only
`ffw_bg2` is used. The `ffw_bg2` model: 7-DOF arms, RH-P12-RN gripper, lift, 2-DOF head, 19 position actuators.
Facts that matter for the scenes:

- The base is welded to the world (no wheel joints in `ffw_bg2`), robot origin at (0,0,0), facing +x.
  The cart and shelf are therefore placed inside arm reach instead of driving to them.
- In the zero pose the arms hang straight down. `scene_loader.READY_POSE` folds them forward and lowers the lift.
- The model has **no cameras and no sites**. `scene_loader.py` adds `head_cam`, `wrist_l_cam`, `wrist_r_cam`
  (with `MjSpec`) on `head_link2` and `arm_*_link7`. Their poses are assumptions (not the real ZED Mini / D405
  calibration); field of view 60 degrees. Each scene also has an `overview` camera.

## Look at the renders (real pictures, MuJoCo 3.17, EGL)

Made by `python sim/scripts/render_scene.py all` (500 steps first). Notes from reading the images:

![workbench](img/scene_workbench_pick_place.png)

Workbench: robot stands at the bench edge, both arms folded forward with the hands just over the near edge. The
three items and the green mat lie on the top; nothing visibly intersects. Items are within reach of the hands.

![shelf](img/scene_shelf_to_cart_box.png)

Shelf: the tote stands on the upper board with its load inside. The cart is to the robot's right with its deck
below the hands; it is close to the robot and its handle points to the robot's back. The left hand is close to
the shelf front post. Nothing intersects (see the numeric check below).

![bin sorting](img/scene_bin_sorting.png)

Bin sorting: the red bin is on the robot's left, the blue bin on its right, parts in the middle. Bins sit on the
bench top, no floating. Nothing intersects.

![head](img/scene_head_cam.png) ![wrist](img/scene_wrist_r_cam.png)

Head camera (workbench): sees the bench, the three items and the mat. Right wrist camera (bin sorting): looks
along the gripper axis, sees the bench and a bin; the gripper fingers are not in view (camera is beside them).

Checked numerically over 1000 steps in each scene: no robot-vs-scene penetration deeper than 2 mm, items stay put,
arm joints sag at most 0.03 rad (the model's position actuators are soft; the lift sags 2 cm in the shelf scene).

## Run

```
bash sim/scripts/fetch_models.sh
MUJOCO_GL=egl python sim/scripts/render_scene.py all        # sim/out/<scene>.png; retries with osmesa if EGL fails
SCENE=bin_sorting PORT=18211 SCENE_PORT=19011 bash sim/scripts/run_scene.sh start   # inside the container: cwd /sim (API 18011, scene server 19011)
API=0 SCENE=bin_sorting PORT=19011 bash sim/scripts/run_scene.sh start              # the scene server alone
bash sim/scripts/run_scene.sh status | logs | stop
```

`run_scene.sh` runs `scene_server.py` (on `SCENE_PORT`): HTTP `/health`, `/scene`, `/snapshot.png?camera=head_cam` and `POST /camera/<name>` (JSON `{rgb: base64 JPEG, width, height}`; unknown camera: 404). It also runs the robot_agent API on `PORT` ([api.md](api.md)). There is no ROS
bridge yet (no joint states, no commands). Tested outside the container on a temporary port; not run in the
container.

## Shared assets (MuJoCo and Isaac)

The scene MJCF files are the single source: MuJoCo (`scene_loader.py`) and Isaac (`sim/isaac/issac_view.py --scene NAME`, `make check SIM=issac SCENE=NAME`)
load the same file, which includes the robot model. The joint names, the `pick_*` item names and the robot joints of `profile/ffw_bg2.yaml` are
the shared facts; `tests/test_isaac_mjcf.py` checks that they agree. Details and limits: [isaac.md](isaac.md).

## Map tab and Sim bar

A top-down picture of the workbench and the reset buttons (`↺ objects`, `↺ everything`) of the dashboard's Map tab: [sim_bar.md](sim_bar.md).

## Not done

- No grasp was attempted: gripper-item friction and contact were not tuned or tested.
- `ffw_sg2` and `ffw_sh5` have only skeleton entries in `sim/models.yaml`.
- Camera poses and the 60 degree field of view are assumptions.
- Not run: docker container, ROS, GPU other than the EGL render.
