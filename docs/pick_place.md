# find, pick, place (simulation)

Needs the scene server with `MOTION=1` (docs/motion_sim.md).

- `find::inputs=cube,cylinder`: where the objects are; with a detector declared by the camera, else from the sim's truth
  ("find" below).
- `pick::inputs=cube` (`arm=auto|left|right`, `approach`, `lift_height`, `pitch=auto|0..90`): stance (a robot with a lift:
  pose `pick_ready`, lift at the bottom; without a lift: `ready`), open, above, down, close, lift, wait `hold_check_s`, check.
  `grasp_succeed` = a close command stopped short on something (`arm=auto` asks both hands). When the way down fails,
  pick goes back above before the next tilt; when that fails too it stops there.
- `place::inputs=cube>>cylinder` or `place::inputs=0.65,0.15,0.74`: needs a full hand. `x,y,z` = where the centre of
  the object should end up; an object name = on top of it. `object>>` names what is held; place never picks it up.
  The release height follows where the held object is seen to hang, when that is near the aimed grasp.
- Numbers and their sources: `aiworker_robot/configs/grasp.json` (object sizes follow the scene files).

## find: vision or sim truth (the configuration decides)

`SERVER_CONFIGS` role `detector` (`configs/tasks.py`; a site edits it in Global Configs) decides:

| `detector` role | `find` answers from | entry |
|---|---|---|
| declared (the default) | the camera (`head_cam`, parameter `camera`) and visionserve; `source: vision` | `loc_3d`, `pose_3d`, `body`, `source`, `box` [x0, y0, x1, y1], `score`, `count` |
| left out (`SERVER_CONFIGS = {}`) | the scene server's `/scene`; `source: sim_ground_truth` | `loc_3d`, `pose_3d`, `body`, `source` |

A declared detector that cannot be used (unknown connection, server down, bad entry or threshold, no picture, a
robot_agent without `SERVER_CONFIGS`) is an error; it is never answered from the truth. `find` never moves. Without any
robot_agent in the python (bare scripts and tests) nothing can be declared and the truth answers.

**What a vision find needs**
1. A robot_agent with `SERVER_CONFIGS` (`robot_agent.core.server_configs`).
2. The `visionserve` client in the API's python (`make install`; also for a venv made before).
3. In the dashboard's Connections panel, a vision connection with the id `visionserve` pointing at your server (it stays
   across API starts), and that server offering `rfdetr-gdino-sam-etri`.
4. `FIND_CONFIGS` `box_threshold` 0.35, `text_threshold` 0.3 (`configs/tasks.py`; kcare's values, not tuned here).

**Names** (`configs/sage_namemap.OBJECTS`; `pick_cube` counts as `cube`): `cube`, `cylinder`, `block`, `red cylinder`,
`blue box`. Any other name is an error. The words sent to the detector are assumed, not tried on the real model. Things
that look alike share a name and one grasp-data key (`pick_red_cyl_1`, `pick_blue_box_1`). `tote` and `load` have none.

**Centre** (`skills/_locate3d.py`): the depth points in the box; the top face gives x and y (its middle) and z (its
height minus `top_m` of `configs/grasp.json`). `body` is the key in that file. Of several detections the most confident
one is used and `count` says how many were seen. Nothing, a low score, or a top that is not the declared `width_m`
(hidden, cut off by the picture edge, another thing) is "not found" (`absent`).

**Limits**: objects upright, footprint square or round; the whole top must be in view: at the start head pose the picture
begins about 0.65 m ahead, so an item whose centre is nearer than about 0.67 m is not found (the head is not moved).
A held object is covered by the hand: `place` takes its name from the table and does not measure how it hangs, so it
releases at the aimed height. MuJoCo only (`GET /rgbd`; Isaac answers "not supported", so `SIM=issac` needs the
`detector` role left out).

**Measured** (MuJoCo, FAKE detector with boxes from a segmentation render, `tests/test_find_sim.py`; the real model is
not measured): cube, cylinder and block at 5 places each, centre 0.6-1.5 mm from `/scene`; find then pick lifts the cube
and the cylinder; the block fails at the grip close, as it does with the sim truth.

## Grasp geometry (assumptions)
- Top-down is tried first, then 30/45/60/75 deg forward tilt: the scene items are too far ahead for a straight-down wrist.
- The tool point goes to the object's centre, raised for objects taller than the finger depth, and shifted forward
  when tilted so that the finger pads (behind the tool point) meet the object.
- The fingers close along base y. Items are assumed upright and axis aligned, with free space on both sides.

## Measured: MuJoCo physics, through the API, one fresh world per row, judged from the simulator's item positions
Place spots were chosen by hand next to the start position; a pick takes about 60 s of wall time, a place 6-10 s.

| Scene | Object | Pick | Place (xy error) |
|---|---|---|---|
| workbench_pick_place | cube | yes | yes, 9 mm |
| workbench_pick_place | cylinder | yes | yes, 5 mm |
| workbench_pick_place | block (0.6 kg) | no: slides out of the fingers after the lift (reported) | - |
| bin_sorting | red_cyl_1 | yes | yes, 4 mm |
| bin_sorting | red_cyl_2 | yes | yes, 11 mm |
| bin_sorting | blue_box_1 | yes | yes, 0 mm |
| bin_sorting | blue_box_2 | yes | no at (0.80, -0.22): way down stops short, still holding (reported); yes at (0.80, -0.12) and (0.72, -0.22) |
| shelf_to_cart_box | tote, load | refused before moving: wider than the gripper | - |

Two more targets are out of reach and refused before moving ("joint jump" / "no joint values"), still holding: the cube
onto the cylinder, and red_cyl_1 into the red bin at (0.65, 0.45).

## Limits
- Closing on a low object presses the fingers onto the table and lifts the hand about 2 cm.
- `init_arm` ends in `ready` at lift -0.1 (clear of every scene). Re-measured 2026-12-04 with that pose: init_arm done
  on all three scenes, before a pick and after a place (with the old lift -0.3 it was aborted on the two bench scenes).
  After `lift lowest` with the arms at `ready` on `shelf_to_cart_box` it stays aborted (`arm_r_joint4` short), as before.
- The table above is older than the unified service. Re-run 2026-12-04: cube, red_cyl_1, red_cyl_2 picked and placed
  (7, 7, 10 mm); block, blue_box_1, blue_box_2 fail at the grip close (`aborted`), and cylinder to (0.75, -0.02) fails
  above the target. These four fail with the same words at the old lift -0.3: not caused by the ready pose, not fixed.
- Without gravity compensation the tool sagged 19-43 mm and the cube was missed. What a hand carries is not compensated.
- `tote` and `load` need two arms or a wider gripper. No obstacle avoidance, no force or contact sensing.
