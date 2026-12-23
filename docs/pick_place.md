# find, pick, place (simulation)

Needs the scene server with `MOTION=1` (docs/motion_sim.md).

- `find::inputs=cube,cylinder`: where the objects are, by the camera and the `detector` card ("find" below).
- `pick::inputs=cube` (`arm=auto|left|right`, `approach`, `lift_height`, `pitch=auto|0..90`): stance (a robot with a lift:
  pose `pick_ready`, lift at the bottom; without a lift: `ready`), open, above, down, close, lift, wait `hold_check_s`, check.
  `grasp_succeed` = a close command stopped short on something (`arm=auto` asks both hands). When the way down fails with `blocked` or
  `unreachable`, pick goes back above before the next tilt; when that fails too it stops there. `place` goes back above.
- Any other code of a move above or down (`hw_fault`, `timeout`, `estop`, `cancelled`, `software`, `unknown`, `busy`,
  `unsupported`): `pick` and `place` command no further motion, end with that code and say where the arm was left.
- Retries: a close that ends with the fingers still moving (`aborted`, code `blocked`) is commanded again (`close_tries`
  3). A hand that never settles, or is empty after the lift, opens, goes to the rest pose, and pick tries once more with
  a new find (`trials`, default `pick_trials` 2). Any other failure ends the pick.
- `place::inputs=cube>>cylinder` or `place::inputs=0.65,0.15,0.74`: needs a full hand. `x,y,z` = where the centre of
  the object should end up; an object name = on top of it. `object>>` names what is held; place never picks it up.
  The release height follows where the held object is seen to hang, when that is near the aimed grasp.
- `place::inputs=cube>>left bench spot`: a place the site declares (`ENV` in `configs/tasks.py`, "Named places" below):
  the held object ends standing on that surface.
- Free-text names (`pick::mug`): a name that fits a declared object is grasped with its declared facts; any other is
  grasped from the facts find **measured** (the tool point goes `finger_depth_m` under the measured top, or half the
  height when lower; the width along y must be under `gripper_max_width_m`, else `grasp_failed` before any motion; an
  object lower than `measured_min_height_m` 0.03 m is refused the same way, assumed). kcare_robot grasps from the
  `grasp` network on the wrist camera instead; this robot has neither (not mirrored). The generic grip depth
  is the one of every declared object that has no `grasp_depth_m`; a heavy object like the 0.6 kg block needs its
  declared 15 mm, which only a name that fits it gets. `place::mug>>left bench spot` sizes the release from what pick
  measured (the hand covers the object, so the camera is not asked); `place::block>>mug` stands on the measured top.
- Numbers and their sources: `aiworker_robot/configs/grasp.json` (object sizes follow the scene files).

## Named places (`ENV`, workbench scene)
The planner reads `ENV` as the robot's map; with no entry every `on <object> -> <place>` goal is refused ("not a place").
Each entry: `loc` (the robot stands at the origin: no base), `surface: true`, `point` {x, y, z} in the base frame (z = the
height of the surface the object stands on), `source` (file:line) or `assumed: true`, and `reach`.

| place | point (x, y, z) | where from | reach (offline check, below) |
|---|---|---|---|
| `green mat` (aliases mat, target mat) | 0.80, -0.25, 0.722 | `sim/scenes/workbench_pick_place.xml:19` (top face) | right hand only; the items start on the left, so pick takes them with the left hand |
| `left bench spot` | 0.68, 0.32, 0.72 | x, y: button `place_left` of `configs/scene_task_buttons.json`; z: bench top, scene :10-11 | left hand |
| `centre bench spot` | 0.62, 0.05, 0.72 | assumed (near the middle, 0.13 m from the nearest item); z: bench top. y > 0 on purpose: `pick` chooses the hand by the sign of y, so an item put here is picked again with the left hand (at y = 0.00 a second pick took the right hand, which cannot reach the left spot) | both hands; the left is used |

Offline reach check (a throwaway script in this process, no running scene touched: the two straight lines of `place`, above
then down, from the pick stance, each hand, tool pitch 0 / 30 / 45 / 60 / 75 deg, release tool point at z 0.75-0.80): the left
hand reaches y >= about -0.05 at x <= 0.75; the right hand y <= about 0.05; nothing at x 0.85; the mat only with the right hand
at pitch 75. It is a check of the kinematics, not a placement: a place at a spot has to be run to be known.
`place` ends with `unreachable` and the object still in the hand when a hand cannot get there.

`move_to::<place>` (the planner's `MoveTo`): the robot has no base, so it only checks that the name is a declared place and
answers done (nothing moves); robot_agent then believes the robot is at that place, which its run guard wants before a
`Place` there. A plan for "put the cube on the left bench spot" is `Find cube`, `Pick cube`, `MoveTo left bench spot`, `Place
left bench spot`. The places stay in the search (`search: false` made the planner leave out the Find and Pick of the first
item when the understand step had left another item as `found`).

## find: the camera and the `detector` card

A running robot (an agent runs, or `ROBOT_SKILLS_PKG` names the robot) finds only with the AI card `detector`
(robot_agent `docs/ai_cards.md`; declared in `AI_CARDS`, `configs/tasks.py`, edited in the dashboard):

| `detector` card | `find` answers | entry |
|---|---|---|
| exists (the default) | from the camera (`head_cam`, parameter `camera`) and the card's server; `source: vision` | `loc_3d`, `pose_3d`, `body`, `source`, `box` [x0, y0, x1, y1], `score`, `count`; a measured free-text object also `facts` (`body` is then `None`) |
| not configured (deleted) | nothing: code `unsupported`, "create it in Connections → AI" | none |

`pick` and `place` (also at `x,y,z`) then fail with the same reason before anything moves. A card that cannot be used
(no enabled line, wrong kind, every line failed, a bad threshold, no picture) is `perception_unavailable` or `software`;
a robot_agent without AI cards, or none that can be imported, is `unsupported`. The simulator's ground truth
(`source: sim_ground_truth`) answers only a bare script or test: no running agent and no `ROBOT_SKILLS_PKG`.
`scene_info` reads the scene as before.

A vision result has `detector` = `{line, label, model, fallback}`: the card line that served (a reserve line if any of
the pictures needed one, and then `msg` says so). `pick` reports the same of its looks. Every line uses the same
thresholds.

**A vision find moves the head** (only the head; arms and lift never): before looking through `head_cam` it pitches to
`FIND_CONFIGS look_head_ry` (35 deg down) and leaves it there. `find::inputs=cube,look_down=false` looks as the head is.
While stopped or cancelled nothing is sent (`estop` / `cancelled`); if the head does not get there, the find fails. A
truth find (bare script) never moves.

**What a vision find needs**
1. A robot_agent with AI cards (`robot_agent.core.ai_cards`).
2. The `visionserve` client in the API's python (`make install`; also for a venv made before).
3. A server for the `detector` card: by default visionserve on this machine, `http://127.0.0.1:11435`, with
   `grounded-sam` (nothing is downloaded for you). The API creates the card at start; change its lines in the dashboard,
   they are kept across starts. The robot also declares `vlm` (the mandatory card, once `llm`, which still resolves as its alias; Ollama `127.0.0.1:11434`, `qwen3-vl:8b-instruct`) and
   `stt` (speaches `127.0.0.1:8000`, `deepdml/faster-whisper-large-v3-turbo-ct2`).
4. `FIND_CONFIGS` (`configs/tasks.py`): `box_threshold` 0.25 and `text_threshold` 0.2 (required), `look_head_ry` 35,
   `trials` 2 (pictures for names not yet found), `colour_hues_deg`, `free_text` {`max_size_m`, `min_height_m`},
   `select` (the rule for several matches). An optional entry left out switches its step off; a group saved before
   `free_text` and `select` existed uses the values of `tasks.py` for them.

**The picture on the dashboard** (`skills/_log_image.py`, like kcare_robot's `find`): a vision find pushes the camera panel's
picture with `log_data({'log_image': ...})`. When it starts it blanks the panel (a black frame, the camera's size: 640 x 480
from `robot.yaml`, then the size of the last shot of that camera), so the boxes of the last run do not stay on screen. After
each look (every view, run and place; the last one stays) it pushes the head-camera frame with an orange box, label and
score for every detection the detector returned, a thicker green box with the asked name and score on each located one, and
a header line `camera  found: names  NOT FOUND: names` (red when something asked is missing). A look that found nothing
shows the raw frame plus the header, so the user sees what the robot saw. A find that stops before a picture (unknown
place, e-stop, cancelled, no card) leaves only the black frame; a bare script or test (truth answer) pushes nothing. The
boxes need numpy; the labels need cv2 (both come with robot_agent; without cv2 the boxes are drawn and `viz_error` says
the labels are missing). If drawing fails, the raw JPEG is pushed with `viz_error`. Image work never raises and never
changes the result, which carries no image bytes (the dashboard reads `log_image` from the step log, not from the result).

**Names: free text, like kcare_robot's `find`.** Any text is a name: `find::yellow`, `find::red cube, blue box`,
`find::mug`. The text goes to the detector as it is (one request, `yellow.`); nothing is refused for lacking an entry.
`configs/sage_namemap.OBJECTS` stays as the **aliases**: `cube` = `red cube`, `cylinder` = `blue cylinder`, `block` =
`yellow block`, `red cylinder`, `blue box` (`pick_cube` counts as `cube`; so does the alias's own words, `red cube`).
An alias has declared facts (`grasp.json`: size, height, shape, colour, `grasp_depth_m`), its words are assumed (not tried
on the real model), and a request with an alias names **every** alias so that they compete (below). Things that look
alike share an alias and one grasp-data key (`pick_red_cyl_1`, `pick_blue_box_1`). `tote` and `load` have none.

`inputs` syntax (as kcare_robot): `names[@place][|N]`. `@place` = a place of the site (`ENV`; `move_to` checks the
name, nothing moves: no base; an unknown place is `absent` before any picture); `|N` = N runs (1 to 10) when the
first fails. `views` = head positions looked from, in turn until found (`down;down,left`, a list, or degrees; default
one look from `look_head_ry`); `once` (default true): with `once=false`, when the runs fail, every place of the site is
tried in turn (the robot has no base, so this repeats the looks and says which places). `look_down=false` still keeps
the head where it is (views are then ignored).

**What a free-text name gets** (`skills/_vision.py`): every confident box whose label says the word (the same, or one
holds the other: `red` in `red cube`) is a candidate; boxes of one thing (overlap 0.5) count once. A candidate that fits
a declared object (size, height, shape, colour: the same checks as below) is that object (`body`, declared facts, so
`yellow` finds the block and `pick::yellow` grips it 15 mm below its top). Any other candidate is **measured**
(`_locate3d.seen_free`): it must stand on a surface seen around its box; the highest flat part is its top, the height is
the top above that surface, the centre is half a height under the top. Its entry has `body: None` and
`facts` = `{width_m (along y), depth_m (along x), top_m, bottom_m (both half the height), measured: true}`. It is "not found"
(`absent`, with the reason) when no surface is seen around it, the top is cut by the box or wider than
`FIND_CONFIGS free_text.max_size_m` (0.3 m, a surface rather than a thing), or it stands lower than `min_height_m` (0.01 m).

**Several matches of one word** (`red` = the red cube and the red cylinder): the rule of kcare_robot's selector
(visionserve `select_target_object`, `skills/_select.py`): each candidate gets the weighted sum of the detector score
(0.8), the closeness of its camera distance to `target_distance` (0.1, Gaussian of width `distance_sigma`) and the
closeness of its box to the picture centre (0.1); the best total is taken (the first on a tie), `count` says how many.
The numbers are `FIND_CONFIGS select` (kcare_robot's `detect.object` profile). **assumed: the numbers are kcare_robot's
and were not measured on this robot**: `target_distance` 0.9 m with `distance_sigma` 0.01 m means the distance term is
about 0 unless a candidate is within a few cm of 0.9 m, so until `target_distance` is measured for this head camera the
score (and the picture centre) decide. Without a `select` entry the most confident one is taken. An alias keeps its
old rule: the most confident one.

**Which thing is it, for an alias** (`skills/_identify.py`): the detector boxes whatever looks nearest to the words, so a
label alone proves nothing. One request names **every** alias (plus the free-text words asked, if any); boxes on one thing (overlap 0.5) are put together; a name can
only win a thing that fits its declared facts (`configs/grasp.json`), and of those the best label score wins:

| check | how | declared by |
|---|---|---|
| size | the top is `width_m` across (a box up to its diagonal) | `width_m` |
| height | the top stands `top_m + bottom_m` above the surface seen around it (8 mm) | `top_m`, `bottom_m` |
| shape | a round top fills at least 0.9 of its circle, a square one less | `shape` |
| colour | at least 60 % of the top pixels have the hue | `colour` + `FIND_CONFIGS colour_hues_deg` |

**Centre** (`skills/_locate3d.py`): the depth points in the box; the top face gives x and y (its middle) and z (its
height minus `top_m`). `body` is the key in `grasp.json`. Of several things the most confident one is used and `count`
says how many were seen. Anything that does not fit is "not found" (`absent`), with the reason in the message.

**Limits**: objects upright, footprint square or round, standing on a surface that is seen around them (a stacked or
held object, or one hidden in a tray wall, can be missed); the whole top must be in view, so an item too near, too far
or to the side is not found. Two known objects alike in size, height, shape and colour cannot be told apart. A held
object is covered by the hand: `place` takes its name from the table and does not measure how it hangs, so it releases
at the aimed height. MuJoCo only (`GET /rgbd`; Isaac answers "not supported", so on `SIM=issac` a running robot cannot
`find`, `pick` or `place`).

**Measured, real `grounded-sam`** (visionserve, headless MuJoCo, through the API, 2026-12-04; not on a robot):
- Live: 19 layouts of three scenes, all five names asked each time: 33 of 33 present name cases found, at most 1.8 mm
  from the truth; 62 of 62 absent cases not found.
- Offline, 100 saved pictures (head start/30/35/39 deg, lift up and down; "visible" = whole top in the picture),
  threshold 0.25:

| variant | false positives | visible found |
|---|---|---|
| one request per name, most confident box over 0.35, size only (before; 19 of the pictures) | 24 | 28/33 |
| the used variant on the same 19 pictures | 0 | 33/33 |
| one joint request, the top label only, size and height | 1 | 158/176 |
| same plus shape and colour | 0 | 157/176 |
| **joint, the best label among those that fit (used)**; at 0.35: 149/176 | 0 | 164/176 |
| labels ignored, any boxed thing that fits (rejected: the detector then confirms nothing) | 0 | 172/176 |

- By head pitch, lift up: start 26/29, 30 deg 31/33, **35 deg 33/33**, 39 deg 31/33. With the lift at the bottom (the
  look of a second pick trial) 35 deg gave 9/12.
- With a fake detector (`tests/test_find_sim.py`): three items at 5 places each, 0.6-1.5 mm.

## Grasp geometry (assumptions)
- Top-down is tried first, then 30/45/60/75 deg forward tilt: the scene items are too far ahead for a straight-down wrist.
- The tool point goes to the object's centre, raised for objects taller than the finger depth, and shifted forward
  when tilted so that the finger pads (behind the tool point) meet the object.
- The fingers close along base y. Items are assumed upright and axis aligned, with free space on both sides.

## The SG2 (job B2): the same skills, the SG2's facts
The SG2 sim runs the same skills through the one motion service (`python -m aiworker_robot.real --link mujoco`); nothing in a skill names a
robot. What differs is data: `profile/ffw_sg2.yaml` `hardware_facts.grasp` (all `assumed`, "not measured on the robot") replaces the keys of
`configs/grasp.json` that the SG2 states (`_grasp.facts()`; the BG2 keeps the file as it is):
- **Tool frame.** `tool_down_deg` [0,0,0]: the URDF tool frame has +z pointing back up the arm, so the fingers point down when the frame is
  not turned (the BG2's [180,0,0]); a pitch p tilts them forward. `grip_centre_in_tool_m` [0,0,0.0]: the item sits at the tool point (it was 2 cm
  along tool +z until job BLK, below); `_grasp.tool_point` moves the tool point so that point meets the item at any tilt, `grip_rise` is how much higher the pad centre
  is than the tool point (pick checks the hang with it). The BG2 has `null` there and keeps its horizontal shift of `pad_offset_m`.
- **Stance.** The left arm reaches the bench items only with the lift at its lowest (-0.5 m) and the fingers nearly horizontal, so the stance
  is the pose `grasp_ready` (found by inverse kinematics, 0.65 rad from every limit, `assumed`) with the arms first and the lift after, and
  the pitches are [75, 90] (0..60 are out of reach there). The right arm goes to the mirrored pose so it does not meet the bench.
- **Reach.** With the pad centre 20 mm behind the tool point (job B2) the left pad centre reached x 0.78 m at most, so the block at its spawn
  (0.82, 0.30) was refused. With the pad centre at the tool point (job BLK) the block at 0.82 is picked and at 0.90 `pick` says "cannot reach"
  before anything moves (test, `OUT_OF_REACH_BLOCK`). The scene file is unchanged: the SG2 scene still spawns the block at (0.82, 0.30).
- **The 0.6 kg block is lifted on the SG2 sim (job BLK), and its mass is NOT changed.** Job B2 left it on the bench with the pad centre 20 mm
  along tool +z. The owner's first idea was a lighter block, so the mass of the block was tried (put at (0.74, 0.30), within the old reach), pad centre 20 mm, pitch 75
  (grasp depth 0.03 unless noted; one run each, the scene's mass and inertia scaled together at run time): 0.2 kg (not lifted; the block's
  state went unstable, a "huge value in QVEL" warning came with that run or the next), 0.1 kg (not lifted, stayed on the bench), 0.08, 0.05 and 0.02 kg (each tipped over and lay on its side, 2.0 cm lower, 'empty after the
  lift'), 0.05 kg with grasp depth 0.04, 0.05 and 0.06 and with pitch 90 (all tipped over). A mass of 0.6 kg is therefore not the cause: the
  finger meshes at the grasp sit about 5 cm toward the robot of the block's middle and the pads touch only its near top edge (contacts at
  x 0.713 m, 3 mm inside the near face), so the block is dragged and tips whatever it weighs. What works is the pad centre at the tool point
  (`grip_centre_in_tool_m` [0, 0, 0.0]): the 0.6 kg block was lifted 14.0 cm and held 4 s (0.05 kg: 14.9 cm; 0.2 kg: 14.7 cm); 5 mm (0.6 kg) and
  10 mm (0.05 kg, depth 0.05) tipped it over again. The same value lifted the cube 14.9 cm and the cylinder 14.5 cm. Sim numbers, `assumed`, never measured on the robot.
- **Camera.** `find` tilts the head down itself and uses the head camera's RGB-D shot (`GET /rgbd`). The real robot has depth only at the wrist
  cameras, so on the robot the wrist camera is the way (`find` says which camera it used in its answer).

## Why the 0.6 kg block was not picked (MuJoCo)
1. The first close was still creeping when the service gave up on it; its stop froze the fingers with about 7 N per pad.
   A second close stalls on the block (about 34 N per pad).
2. Gripped 15 mm above its centre, it then turned 90 deg about the line between the pads within 4 s of the lift and
   fell (a 0.1 kg block stayed). Gripped 35 mm above the centre (`grasp_depth_m` 0.015) it stays (1-18 deg of tilt).

Live with the real detector, from the start head pose: 11 of 11 picks lifted and still up 5 s later (cube 3, cylinder 3,
block 3, red cylinder 1, blue box 1).

## Measured: MuJoCo physics, through the API, one fresh world per row, judged from the simulator's item positions
The table is older than the retries and the block grip above; places were not measured again. Place spots were chosen by hand next to the start position; a pick takes about 60 s of wall time, a place 6-10 s.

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
- The table above is older than the unified service. Re-run 2026-12-04 before the retries: cube, red_cyl_1, red_cyl_2
  picked and placed (7, 7, 10 mm); block and the blue boxes failed at the grip close (picked now), and cylinder to
  (0.75, -0.02) failed above the target (not re-measured).
- Without gravity compensation the tool sagged 19-43 mm and the cube was missed. What a hand carries is not compensated.
- `tote` and `load` need two arms or a wider gripper. No obstacle avoidance, no force or contact sensing.
