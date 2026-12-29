---
verified_at:
  repo: 9602372
---
# Scenes

**Level: Understand.** For anyone choosing a scene. No ROS is needed to load or render them.

**In one sentence:** Three workshop scenes with the AI Worker model, each plain MJCF in `sim/scenes/`.

| Scene | Task | Items (`pick_*`, mass) |
|---|---|---|
| `workbench_pick_place` | pick a small part, put it on the green mat | cube 0.08 kg, cylinder 0.25 kg, block 0.6 kg |
| `shelf_to_cart_box` | lift the tote from the upper shelf board to the cart | tote 0.6 kg, load 1.0 kg |
| `bin_sorting` | red cylinders to the left bin, blue boxes to the right bin | 2 cylinders 0.15 kg, 2 boxes 0.2 kg |

Source: `docs/scenes.md:8-10`. A body named `pick_*` is a graspable item. Every item is under the 3 kg per-hand rating (`docs/scenes.md:12`).

## The three renders

=== "Idea"

    **In one line:** One picture per scene, made by the repo's render script.

    <!-- no-diagram: the renders are the pictures -->

    All pictures were made by the repo, not by this site: `python sim/scripts/render_scene.py all` (500 steps first), MuJoCo 3.17, EGL (`docs/scenes.md:30-32`). Files are copied from `docs/img/`. They were not re-rendered on 2026-12-03 (no MuJoCo run here).

    ![workbench scene](img/scene_workbench_pick_place.png)

    **workbench_pick_place.** The robot stands at the bench edge with both arms folded forward. The three items and the green mat lie on the top. Source: `docs/img/scene_workbench_pick_place.png`; command above.

    ![shelf scene](img/scene_shelf_to_cart_box.png)

    **shelf_to_cart_box.** The tote stands on the upper board with its load inside. The cart is on the robot's right, its deck below the hands. Source: `docs/img/scene_shelf_to_cart_box.png`; command above.

    ![bin sorting scene](img/scene_bin_sorting.png)

    **bin_sorting.** The red bin is on the robot's left, the blue bin on its right, the parts in the middle. Source: `docs/img/scene_bin_sorting.png`; command above.

=== "Real code"

    ```python linenums="30" title="sim/scripts/render_scene.py, lines 30-37 (render one scene)"
    --8<-- "sim/scripts/render_scene.py:30:37"
    ```

## What the camera sees

=== "Idea"

    **In one line:** The head and wrist cameras are added when a scene loads.

    <!-- no-diagram: the camera pictures show it -->

    ![head camera](img/scene_head_cam.png) ![right wrist camera](img/scene_wrist_r_cam.png)

    Left: the head camera in the workbench scene. Right: the right wrist camera in the bin scene; the gripper fingers are not in view because the camera sits beside them (`docs/scenes.md:52-53`). Source: `docs/img/scene_head_cam.png`, `docs/img/scene_wrist_r_cam.png`, same render script (camera name argument).

=== "Real code"

    ```python linenums="26" title="sim/scripts/scene_loader.py, lines 26-30 (camera mounts)"
    --8<-- "sim/scripts/scene_loader.py:26:30"
    ```

## Facts that matter

=== "Idea"

    **In one line:** The base is welded, the model has no cameras, and nothing is calibrated to a real robot.

    <!-- no-diagram: a list of facts -->

    - The base is welded to the world, no wheel joints, origin at (0,0,0), facing +x. The cart and the shelf are placed inside arm reach (`docs/scenes.md:23-24`).
    - The robot model has 7-DOF arms, the RH-P12-RN gripper, a lift, a 2-DOF head and 19 position actuators (`docs/scenes.md:20`). It comes from ROBOTIS `robotis_mujoco_menagerie`, folder `robotis_ffw`, Apache-2.0. Only `ffw_bg2` is used (`docs/scenes.md:18-20`).
    - The model has no cameras. `scene_loader.py` adds `head_cam`, `wrist_l_cam`, `wrist_r_cam` and each scene has an `overview` camera. Their poses and the 60 degree field of view are **assumptions**, not the real ZED Mini / D405 calibration (`docs/scenes.md:26-28`).
    - Checked numerically over 1000 steps per scene: no robot-vs-scene penetration deeper than 2 mm, items stay put, arm joints sag at most 0.03 rad (`docs/scenes.md:55-56`, a repo claim; not re-run here).
    - Isaac can load the same scene files: see [Containers and Isaac](containers.md#isaac).

=== "Real code"

    ```python linenums="51" title="sim/scripts/scene_loader.py, lines 51-53 (add the cameras)"
    --8<-- "sim/scripts/scene_loader.py:51:53"
    ```

    ```python linenums="74" title="sim/scripts/scene_loader.py, lines 74-83 (weld the base)"
    --8<-- "sim/scripts/scene_loader.py:74:83"
    ```

## Which items can be picked

<!-- no-code: measured results quoted from docs/pick_place.md -->

`pick` and `place` were measured in these scenes (`docs/pick_place.md`, a repo result, not re-run here). Neither list is a promise for your run.

| Scene | Picked | Not picked |
|---|---|---|
| `workbench_pick_place` | cube, cylinder | block: slides out of the fingers |
| `bin_sorting` | both red cylinders, both blue boxes (one box only to some target spots) | |
| `shelf_to_cart_box` | | tote, load: wider than the gripper |

## Not done

<!-- no-code: list of open points -->

- Gripper friction and contact are not tuned (`docs/scenes.md`). That file also still says no grasp was attempted; `docs/pick_place.md` is newer.
- No whole scene task (sorting, tote to cart) was run from start to end.
- `ffw_sg2` and `ffw_sh5` have only skeleton entries in `sim/models.yaml`.

## Sources and status

<!-- no-code: sources list -->

| What | Where |
|---|---|
| Files read | `sim/scenes/`, `sim/scripts/scene_loader.py`, `render_scene.py`, `docs/scenes.md`, `docs/pick_place.md`, `sim/models.yaml` |
| **Not run** | rendering (pictures copied from `docs/img/`), the numeric checks, `pick` and `place` |
