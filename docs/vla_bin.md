# vla_bin: the trained pi0.5 policy on the SG2 (2026-12-16)

`aiworker_robot/skills/vla_bin.py` is the client side of the policy fine-tuned on `sg2_bin_v3` (40 episodes, prompt `bin the bottle`,
16-D absolute joint targets at 15 Hz). The policy runs in a vlaserve server; the skill uses vlaserve's own client
(`PolicyClient`, `ChunkExecutor`), found as an installed package or in the checkout next to this repo (`AIWORKER_VLASERVE_DIR`).
vlaserve is NOT in this repo's requirements (`tests/test_requirements.py` forbids it).

## Use
1. Start the server (GPU about 10 GB, first load takes a few minutes; the aliases are in `~/.config/vlaserve/`):

       cd ../vlaserve && HF_HOME=<ft>/hf HF_HUB_OFFLINE=1 \
         <ft>/lerobot05/bin/python -m vlaserve.cli serve sg2-bin --port 11450

   That Python needs `msgpack fastapi uvicorn[standard]` besides LeRobot 0.6.1 (installed 2026-12-16).
2. Call the skill as a plan step:

       vla_bin::bin the bottle                   moves both arms; execute is True by default, someone holds the E-STOP
       vla_bin::inputs="bin the bottle", execute=False   dry run: reads, asks the policy, sends nothing
       vla_bin::inputs="bin the bottle", seconds=20      cap of the run (default 70 s, at most 120 s)
       vla_bin::inputs="bin the bottle", still=3         seconds of stillness that end a run early (default 2, at most 30)
       vla_bin::inputs="bin the bottle", log=/another/folder   write steps.csv and the frames of the run (default: no log)
       vla_bin::inputs="bin the bottle", smooth=0.7      damp the step-to-step noise of the arm targets (moving average, share of the previous target kept;
                                                         0 to below 1, larger = smoother; DEFAULT 0.5, 0 = off; grippers untouched); SmolVLA jittered 0.085 against 0.010 in
                                                         the demos; 0.035 with 0.5 and 0.019 with 0.7 on recorded targets; untested on the real robot
       vla_bin::inputs="bin the bottle", any_start=True  run from a pose that is not a training start pose (default: refused); the policy has not
                                                         seen such a start; speed limit, jump stop and Arm still apply
       vla_bin::inputs="bin the bottle", release=1       seconds from the right gripper dropping the bottle (it closed after the left one let go, then opened)
                                                         to the end of the run, also while the arms move (default 1, 0 = off, at most 30). On the 13 runs of
                                                         2026-12-21 that dropped the bottle it ends 22-28 s into the run, 3-6 s before the stillness rule and
                                                         before the second grasp that 2 runs began. end.txt names steps, smooth and release
       vla_bin::inputs="bin the bottle", chunk_smooth=True, seam_blend=0.3
                                                         filter each chunk (Savitzky-Golay, 7 actions, no lag) and cross-fade over 0.3 s from the old
                                                         chunk to the new one (also between the two models of vla_bin_mix); arms only, default off;
                                                         before smooth= and every safety check; with both on use smooth=0
                                                         (offline, 112 runs: jitter 0.045 -> 0.012, lag 0.04 s; smooth=0.5 alone 0.019, 0.04 s; all three 0.008, 0.10 s); does not cure a jump stop from an arm that lags its
                                                         targets; untested on the real robot
       vla_bin::inputs="bin the bottle", steps=15        run only the first 15 actions of each chunk (1 to 100; default: the whole chunk), so the policy looks at the cameras again sooner; untested on the real robot

   robot_agent passes the text after `::` as `inputs`: the bare form works only when it is the whole step. With `execute=` or
   `seconds=` write `inputs="..."` (a bare `bin the bottle, execute=False` would be read as one prompt and refused).

   The server address and model come from the AI card `vla` (old name `vla_bin`, still its alias; Connections -> AI; a common
   card of robot_agent, default `http://127.0.0.1:11450`, model `sg2-bin`) when an agent runs the skill; a missing or switched-off
   card stops the skill before any server is asked. A bare script or test uses `AIWORKER_VLASERVE_URL` or `CONFIG['url']`.

## Arm speed: `lead=0.25` (2026-12-29, untested on the robot)

    vla_bin_mix::inputs="bin the green bottle", lead=0.25             (also vla_bin; default 0 = off, up to 0.4 rad)

- Without it a command is at most one speed step (1.0 rad/s at 15 Hz = 0.067 rad) ahead of the MEASURED joint. The arm trails its
  command, so it moved at about 0.2 rad/s; a policy asking for more ran away until the 0.6 rad jump stop (2026-12-29, right wrist).
- With it each arm command steps from the one sent before, at most `lead` ahead of the arm. The speed limit and jump stop stay.
- The arms move clearly faster, and a blocked arm is pushed harder (servo error up to `lead`). Hold the E-STOP.

## Time to reach each command: `point=0.07` (2026-12-29, untested on the robot)

- Default 0 = the teleop's 0.1 s; 0.07 to 0.1. A shorter time makes the arm follow each command sooner.
- The guard `vla_arm` now lets 0.07 s through and still cuts a command to 0.1 rad from the arm, so with `point=0.07` the
  commanded speed can reach about 1.4 rad/s (1.0 before). The 0.60 rad jump stop and the E-stop are unchanged.

## Wider cut: `AIWORKER_VLA_CUT=0.15 make run` (2026-12-29, untested on the robot)

- How far from the arm the guard `vla_arm` lets one command be. Default 0.1 rad, at most 0.15; set where the robot is
  started (or `export` it in `env.local.mk`), not an argument of the skill. Every run writes `cut` in `end.txt`.
- It is the last check before the arm: with 0.15 and `point=0.07` the commanded speed can reach about 2.1 rad/s.

## Faster grasp and handover: `rel_speed=1.3` (`vla_bin_mix`, 2026-12-29, untested on the robot)

- Default 1 (off), at most 2. The chunks of the relative policy are played faster: same path, fewer ticks; the next chunk is
  still asked after the same stretch of path. Not with `steps=`.
- Why: near the grasp and the handover the arm moved 0.08 to 0.09 rad/s, the demonstrations 0.13 to 0.15, and the policy itself
  asked for that pace. Not with `rtc=True`. The grasp or the handover may get worse: compare on the robot.

## Denser commands: `rate=50` (2026-12-29, untested on the robot)

    vla_bin_mix::inputs="bin the green bottle", lead=0.15, rate=50    (also vla_bin; default 0 = off, 30 to 100)

- One action per tick (15 Hz) reaches the arm controller as separate steps; suspected cause of the shaking (not measured: state is
  recorded at 15 Hz only). `lead` and `rtc` did not reduce it.
- With `rate` the tick's command is reached in evenly spaced steps, a whole number per tick (50 gives 45 per second). The path,
  speed limit and jump stop are the same; about 0.05 s more lag. A recorded episode keeps one command per tick.

## Real-Time Chunking: `rtc=True` (2026-12-29, untested on the robot)

    vla_bin::inputs="bin the green bottle", rtc=True                  (also vla_bin_mix; default off)
    vla_bin::inputs="bin the green bottle", rtc=True, rtc_horizon=10   actions guided, 1 to 50 (default 10)

- Each request carries what is left of the previous chunk (absolute joints) and the expected delay; the server guides the new
  chunk towards it, so the change of chunk does not jump. In `vla_bin_mix` the other model is guided the same way.
- Needs a vlaserve server and client with RTC, else the run is refused before anything moves. The speed limit, jump stop and
  joint limits are unchanged and act after it.
- With `chunk_smooth` / `seam_blend`: the prefix is the filtered, blended plan. Try `rtc=True` alone first; `seam_blend` then
  has little left to do. `smooth=` (moving average of what is sent) and `hold_right` are not part of the prefix.
- **Trade-off:** the first actions of a chunk follow the older plan, so the arm reacts later to what the cameras see now.
  Offline (18 held-out moments, 25 actions run, delay 4, horizon 10): the gap at the switch fell from 0.14-0.20 to about
  0.01 rad, but the first 10 actions were farther from the demo (0.067-0.070 against 0.034-0.049 rad).
- An `action_decode.json` model (`sg2-smolvla-phase-self`) computes twice per chunk (about 260 ms against 125 ms).

## Stops in the middle of a run: `lag_ok=True` (2026-12-29, untested on the robot)

- Seen: the right wrist roll (`arm_r_joint7`) trails its target by 0.23 to 0.61 rad in every carry; three runs passed 0.60 and
  stopped. The target never changed more than 0.11 rad in a tick: not a jump, the arm follows at about half the asked speed.
- With `lag_ok` the stop does not fire while the target got there gradually, the joint moved at least 0.1 rad towards it in the
  last second and it is within 1.2 rad. The command to the arm is the same as before (speed limit, lead, the guard's cut).

## A command the jump stop refused

`end.txt` (with `log`) and the agent's output name it: joint, target, measured, chunk number, phase, model; a recorded episode
keeps it in `meta.json` (`blocked`). In a dry run it is the first target a real run would have stopped on.

## Recording a run as a training episode: `to_train=True` (2026-12-28, untested on the robot)

    vla_bin::inputs="bin the green bottle", to_train=True          (also vla_bin_mix)

- While the run goes a thread samples at 15 Hz the three cameras (the compressed bytes as received), the joints (16 state columns,
  lift and head as `body`); every command sent is kept with its time. robot_teleop's `recorder_core.EpisodeWriter` writes it in the
  demos' raw format: `aiworker_data/vla_train/<task>_<yymmdd>_policy_<model>/raw/<day>/ep_NNNN` (mix: `_policy_mix_<abs>_<rel>`). The folder name is a
  dataset name of the Data tab (`A-Z a-z 0-9 _ -`, at most 60): a model's `sg2-` prefix is left out, other characters become `-`,
  a long task is cut. meta.json keeps the full model names.
- **The save runs in the background** (about half a minute over sshfs): the run answers at once and the dashboard then offers the
  review buttons. `vla_review` pressed during the save answers at once and the choice is applied when the save ends. A failed save
  is printed in the agent log and answered by the next `vla_review`. The process waits for the save before it exits (a kill -9
  does not: the frames stay in the local stage folder).
- Needs the robot_teleop checkout next to this repo (or `AIWORKER_ROBOT_TELEOP_DIR`), with `EpisodeWriter.finish(done=False)`.
  Without it, with a silent camera or a folder that cannot be written, the run is refused before the robot moves.
- `smooth` in runs recorded before 2026-12-29 meant the share of the NEW target (0.3 then = 0.7 now).
- meta.json adds `source=policy`, `models`, `steps`, `smooth`, `end_reason`, `actions_sent`, `review=pending`. `label` is `success`
  when the skill answered success, else `failure`. `leader_offsets` are 0: the commands are follower values, and the converter adds
  no offset (`action_leader_*` is the demos' filtered stream, also follower values). Each command is stored again just before the next
  one, so the converter's linear interpolation gives exactly a sent command.
- **No `DONE` file until the episode is reviewed** (dashboard popup and button group "Use last run for training?", skill `vla_review`): "Yes"
  (`use="good"`) writes `DONE` and sets `review` and `label=success`; "No" (`use="drop"`)
  deletes the episode (it cannot be undone). Typed `use="correction"` accepts it as a correction episode. The buttons act on the last recorded episode only.
  The Data tab lists only episodes with `DONE`, so an episode shows there only after it is accepted.
- Cameras the run reads through the agent's connections are subscribed a second time for the recording (node `vla_bin_record`).

## Keeping the right arm out of the way: `hold_right=True` (2026-12-28, untested on the robot)

    vla_bin::inputs="bin the green bottle", hold_right=True         (also vla_bin_mix; default off)

- Until the left gripper has been closed for 0.5 s the right arm goes to, and stays at, one high pose (`_vla_hold.py`: the median
  right pose of the accepted episodes at the grasp, hand about 13 cm above the grasp height), on a straight joint way at the
  speed limit; its gripper stays as it started. The left arm is the policy's.
- After the grasp the right arm follows the policy. A target farther than the jump stop is approached at the speed limit for at
  most 3 s and only up to 1.2 rad; beyond that the run stops as usual.
- Refused from a pose that is not a training start (also with `any_start=True`).
- Checked only with a fake robot replaying the commands of 46 recorded episodes: no jump stop, hand never below its start. Not
  checked: how the policy behaves when it sees the right arm waiting (it was not trained on that), and collisions.

## Cleaning recorded episodes: `make bin-data-clean` (2026-12-28)

    make bin-data-clean DATA=<dataset name or folder> REPORT=1      # only the report, writes nothing
    make bin-data-clean DATA=<dataset name or folder>               # writes <name>_clean next to it (OUT= another place)

The source is only read. The copy has the same raw format (images hard-linked), so the Data tab and the exporter use it as it
is; an existing output folder is refused. Only accepted (`DONE`) episodes are read; the Data tab's exclude and trim are applied,
label and prompt are copied. Each cleaned `meta.json` has `clean`: rules, cuts (seconds of the original), refused cuts, flags.
A cut is made only when arm, gripper, command and lift are close on both sides; the recorded state is never rewritten.

| Variable | Default | Rule (0 = off) |
|---|---|---|
| `IDLE_S`, `IDLE_RAD`, `IDLE_KEEP_S` | 1.0, 0.02, 0.5 | a pause of arms and grippers of `IDLE_S` or more is shortened to `IDLE_KEEP_S` |
| `LOOP_S`, `LOOP_RAD` | 1.0, 0.05 | before the grasp the left arm comes back to nearly the same pose: cut |
| `DIP_CM` | 5 | while it holds the bottle the left hand goes down and up again: cut if a loop, else drop the episode |
| `RIGHT_LOW_CM` | 5 | right hand this far below the left grasp height before the grasp: drop the episode |
| `SMOOTH_CM` | 1.0 | commands averaged over about a frame, the hand moved at most this much |
| `SPEED` | 1 (off) | e.g. 1.25: free motion faster; the grasp, handover and drop keep their speed |
| `JOIN_RAD` | 0.06 | arm joints may differ this much across a cut |
| `CAMERA_FPS` | 15 | cameras of the copy (frame nearest to each grid point; 0 = as recorded); numeric streams keep their rate |

**Export at 15 Hz** (training runs at 15 fps; the report ends with each camera's rate before and after). Demos have 25-30 Hz
cameras, policy episodes 15 Hz.

Measured with the defaults on 2026-12-28 (episodes; table height is not known, so the right-hand rule is relative):

| Set | Episodes | Dropped: right low | Dropped: dip | Paused time cut |
|---|---|---|---|---|
| policy 12-28 | 13 | 3 | 1 | none (pauses under 1 s) |
| `bin_green_bottle_261223` | 33 | 5 | 0 | 136 of 997 s |
| `bin_green_bottle_261221` | 1 | 0 | 0 | 16 of 37 s |
| `bin_bottle_261218` | 60 | 0 | 2 | about 350 of 1888 s |
| `bin_bottle_261216` | 60 | **35** | 0 | about 180 s |
| `bin_bottle_261215` | 40 | 0 | 1 | about 240 s with the Data tab's trims |

Dithering loops are rare (a few seconds in 261215 and 261216, none in the policy set) and no dip was a loop that could be cut.
Look at `bin_bottle_261216` before using it: its right arm usually goes low first (`RIGHT_LOW_CM=0` keeps those episodes).

## What it checks before and while it moves
- The default prompt is `bin the green bottle` (sg2_bin_v5_green); `bin the bottle` (the v3 / v4 models) is also accepted when typed; anything else is refused. The skill does not check that the model matches the prompt: pass the prompt the served alias was trained on.
- The start pose must be near the pre_ready start of the v3 / v4 data, the single start pose of the 12-18 data or `ready_back`
  (the start of the 12-23 demos; both in `CONFIG['start_extra']`), each with the same 0.15 rad margin.
- The served policy must have `state_dim` and `action_dim` 16.
- A real run needs both arms within 0.15 rad of one of those start ranges.
- Every action is cut to 1.0 rad/s (arms) or 3.0 rad/s (grippers); a target more than 0.6 rad from an arm joint stops the run.
- The agent's Stop ends the run with code `cancelled`. Every end of a real run (done, stop, jump, error) commands both arms to
  the position measured at that moment (`RosIO.hold`).

## When a run ends (`_vla_done.py`)
- The cap is 70 s: the 40 training episodes last 29-61 s (median 39 s); the first version's 30 s ended the run before the task was over.
- It ends earlier when every gripper that went above 0.8 rad is below 0.3 rad again (so not after a handover while the other hand still holds) and both arms then stood still for 2 s (0.10 rad: a finished policy still wobbles), judged
  from the 10th second on; the message says why. All 40 training episodes have that gripper cycle and end within 2.5 s of the last arm
  movement, so kcare's 5-7 s of stillness would not be seen. `stop=False` turns the early end off.
- Missed grasp (off by default, `miss=True`): a gripper asked to close that goes past 0.95 rad without ever holding firmly (0.3-0.78 rad, steady for 2 s) ends the run
  as a failure ("missed grasp"). A bottle holds near 0.72 rad. Not reliable: a bottle held by its neck also reads past 0.95, so a good run was stopped.
- A real run that only reaches the cap fails ("time limit reached, not confirmed done"); `require_done=False` reports it as a success. A dry run and `stop=False` still succeed.

## The robot side (`_vla_io.py`, read from the running robot 2026-12-16)
- From the agent it uses the node's connections: the joint state and the safety state from `safe_motion`; the wrist frames from the
  camera connections of the site; the commands through `vla_arm_l_cmd` / `vla_arm_r_cmd` (same topics, message and 0.1 s point time,
  guard `vla_arm`; `tests/test_guards_vla_agents.py` compares the messages with the old path's on fakes). The HEAD keeps its own rclpy
  subscription: the site's `head_cam` is the `rgb` image, the training data is the `left` one. A camera whose connection has not
  delivered a frame, or a missing guarded publisher, also falls back to the own rclpy node. `AIWORKER_VLA_IO=rosio` = own node for all.
- Not measured on the robot: frame age and rate through the connections, the 15 Hz through them, decoding (cv_bridge there, cv2 here).
- From a terminal (own process, so `make run AIWORKER_MOTION=http` and `AIWORKER_SCENE_URL=http://127.0.0.1:22020`): `tools/run_vla_bin.py [--dry-run] [--seconds N]`.
- Cameras: the ZED `left` image and the two RealSense colour images, prepared as the export prepared them (head 672x376 then
  848x480, wrist 424x240 turned 90 deg then 480x640, RGB). A silent camera (over 1 s) stops the run.
- Commands: one `JointTrajectory` point per arm (7 joints + gripper, `time_from_start` 0.1 s) at 15 Hz on
  `/leader/joint_trajectory_command_broadcaster_{left,right}/joint_trajectory`, where the arm controllers listen
  (the same as the teleop that recorded the data). The first version called the motion service per tick and waited for
  each target: 1.6 commands a second, so the arms barely moved.
- **This bypasses the motion service's speed cap (0.5 rad/s) and step limit.** What stays: the service must be armed, not
  stopped, fresh and linked (read every 0.25 s), values must be numbers and are cut to the SG2 joint limits, the speed
  limit and jump stop above, the agent's Stop, and the E-STOP. Nobody else may publish on those topics (the leader follow
  node must be off).
- Blending the start of a new chunk is `seam_blend=` (`_vla_chunk.py`, default off). Not done: registering
  the skill in `real_pack.py` or the manifest, so no button or plan reaches it yet.

## From the agent (UI, command box)
- On the real robot (`make run`, AIWORKER_REAL_ROBOT=1) the agent lists `vla_bin` (`real_pack.VLA_SKILL_CONFIGS`): type
  `vla_bin::bin the bottle` (or `vla_bin::inputs="bin the bottle", execute=False, seconds=20`). Not in the sim, in no manifest, no button yet.
- Before it: the robot is Armed and at pick_ready, and vlaserve serves `sg2-bin` on the address of the `vla_bin` AI card
  (`~/.config/vlaserve/models.yaml`; start it by hand, see the log of the first runs).
- Log (default off): `log=True` writes `steps.csv` and the frames under `$VLA_BIN_LOG_DIR`, else the folder `vla_bin_runs` next to the repo;
  `end.txt` in the run folder says why it ended (done, time limit, E-STOP and other errors with their message).
  `log=/some/folder` writes there; `log=False` is off even when `VLA_BIN_LOG_DIR` is set in the agent (that variable alone also turns it on).
  **The container mounts the repo's parent read-only: from the agent use `log=/another/folder`.** A folder that cannot be written
  refuses the run before the robot moves.
- Not tried through the agent: the run blocks the request for its length (default 70 s); if the dashboard times out earlier,
  use `tools/run_vla_bin.py` in the container.

## Measured 2026-12-16 (offline, no robot)
- Served checkpoint `010000`: chunk 50 x 16; server time about 195 ms per chunk (first call 610 ms); GPU 9.7 GB.
- Replay of 3 training episodes (12 frames): mean absolute error against the leader actions 0.050 rad over the chunk,
  0.086 for "hold still"; over the first second 0.039 against 0.042. These episodes were trained on and there is no
  validation set, so this shows the serving path works, not that the policy can bin a bottle.
- The skill against the live server with a fake robot (blank frames): 4 chunks in 6 s, no stalls, round trip 201 ms.

## `vla_bin_mix`: two policies, switched by phase (2026-12-28, untested on the robot)

`aiworker_robot/skills/vla_bin_mix.py` is `vla_bin`'s run (same checks, speed limit, jump stop, smoothing, cancel, done
detection, hold, log) with each chunk asked from one of two SmolVLA policies on one vlaserve server:

- absolute, alias `sg2-smolvla-1223`;
- relative, alias `sg2-smolvla-rel` (actions relative to the state at the chunk start; the server returns absolute joints).

| Phase | Ends when | Policy (default) |
|---|---|---|
| start | the left hand is 10 cm from its start | absolute |
| grasp | the left gripper closes (> 0.534 rad) | relative |
| carry | the right hand is 10 cm from where it was as the left gripper closed | absolute |
| handover | the right gripper closes (> 0.551 rad) | relative |
| after | end of the run | absolute |

    vla_bin_mix::bin the green bottle
    vla_bin_mix::inputs="bin the green bottle", execute=False, log=/another/folder      dry run first
    vla_bin_mix::inputs="bin the green bottle", relative=handover                       also grasp, none
    vla_bin_mix::inputs="bin the green bottle", absolute_model=..., relative_model=...

- Server: as for `vla_bin`, serving `sg2-smolvla-1223` (the skill loads both models). The address is the AI card `vla`'s; its model is ignored.
- The phase uses only the states seen so far and never goes back. A chunk takes the phase of the state it was asked with, and a
  new chunk is asked when half of the old one is left, so a switch acts up to about 25 actions (1.7 s) after the phase begins.
  `steps=N` shortens that.
- With log on, `chunks.csv` and `end.txt` name the phase and model of every chunk.
- The start-pose check is `vla_bin`'s: `ready_back` (the start of the 2026-12-23 demos) is accepted.
- A dry run stays in phase start (the arms do not move), so it asks only the absolute policy; both models are still loaded.
- vlaserve loads the relative checkpoint's float32 expert as bfloat16 (it was trained and scored in float32). On the moments below,
  keeping float32 (`policies --fp32`) gave the same numbers to the printed digit.

Offline checks (`tools/check_vla_mix.py`, lab PC, CPU, no server):
- `phases`: 92 recorded episodes (34974 frames), 0 frames differ from the training code's phases.
- `policies`: 12 held-out moments in the grasp and 12 in the handover, aiming arm, mean over the chunk: absolute 0.046 / 0.062 rad
  (hand 2.9 / 3.3 cm), relative 0.042 / 0.052 rad (hand 3.1 / 2.8 cm). Largest first-step gap 0.51 rad (absolute, handover); the run stops at 0.6.
