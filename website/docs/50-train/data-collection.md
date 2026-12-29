# Collecting data: problems, choices, and how failures became ideas

**Level: Understand.** For anyone asking why the data is collected this way; read it before [The data](data.md).

**In one sentence:** the vendor's teleoperation and recording were replaced, and bad results were turned into experiments.

| Question | Section |
|---|---|
| what went wrong with the vendor tools | Why not the vendor's way |
| what is used now, and its cost | What replaced them, What the replacement costs |
| how a failure became an experiment | From bad results to ideas |

## Why not the vendor's way

Two problems met by the owner of this robot:

| Vendor way | How it works | Problem met |
|---|---|---|
| Start and stop the leader follow with the triggers | both gripper triggers held past a threshold for 2 s toggles "auto mode" | hard to do: both hands must squeeze together, long enough, while holding the arms |
| Record on the robot's web page (`http://<robot-ip>`) | the vendor's recording tool in a browser | errors again and again (the messages were not kept) |

The trigger rule was read in the vendor's source (`robot_teleop/docs/vendor_behaviour.md`). The two problems are the owner's
report, not a measured test.

<!-- no-code: a report about the vendor's tools -->

## What replaced them

| Need | Choice | Where |
|---|---|---|
| start and stop without the hands | a foot pedal: the robot follows only **while it is held** | `robot_teleop`, [Controls and safety](../20-hardware/safety.md) |
| no jump at the start | the arms follow how far the leader has moved since the start (relative), with a speed cap of 0.6 rad/s and a 1.5 s soft start | `robot_teleop` follow node |
| record from one screen | the Record button of the dashboard writes raw episodes | [Dashboard and demos](../30-software/dashboard-and-demos.md) |
| data without teleoperation | a policy run with `to_train=True`, kept by one Yes/No answer | [The data](data.md) |

<!-- no-code: a table of choices; the code is in robot_teleop and the linked pages -->

## What the replacement costs

| Cost | Detail |
|---|---|
| the offset stays | relative following keeps the difference between leader and robot arm of the start (3.04 rad on two joints in one audit) |
| delay | the robot reaches a command about 0.75 to 1.15 s late (audit log, 2026-12-10) |
| the leader joystick fights the dashboard | after a leader bring-up it drives head and lift; switch it off, or the UI move does nothing |

<!-- no-code: observed costs -->

## From bad results to ideas

| Bad result | How it was analysed | What was learned or read | Idea | Outcome |
|---|---|---|---|---|
| the hand misses a new bottle place | swap one input, edit the image ([Diagnosis](diagnosis.md)) | the policy copies its own joint state | hide the state in half of the samples | **works** (SmolVLA) |
| the last approach is inexact | error in cm at moments before the grasp | the model finds the bottle early; the last part is weak | heavier sampling around grasp and hand-over | no gain |
| frozen vision part | linear probe per vision layer | precision is lost inside the network, not only at the camera | LoRA on the vision part | small gain offline, near the noise |
| sim data does not help | replace parts of sim images with real ones | sim images are not read like real ones | match the camera, paste real parts | cause not found |
| worse at new places | literature on action spaces | relative actions are reported to generalise better | train relative actions | tried, see [Model changes](model-changes.md) |
| absolute and relative are good at different moments | error per phase | the best action type depends on the phase | two models switched by phase, or one that reports its phase | 8 of 10 real runs with two models; the single model is not scored on the robot |
| policy recordings differ from demos | measure the command lead | 0.31 s in policy runs against about 0.6 s in demos | shift the commands on a copy | one scored run, no clear gain; training still runs |

Real-robot counts are small (4 to 13 runs per model) and their labels were assigned by an AI agent from recorded images.
Sources: `docs/vla_lessons.md` (the ledger, sections 7, 8 and 11). Read the ledger before proposing an experiment.

<!-- no-code: a table of experiments; the code is on the linked pages -->

## Sources and status

| Item | State |
|---|---|
| Cited | `docs/vla_lessons.md` (sections 7, 8 and 11); `robot_teleop/docs/vendor_behaviour.md` (the trigger rule) |
| Not measured | the two problems with the vendor's way are the owner's report |
| Weak evidence | real-robot counts are small; labels assigned by an AI agent |

<!-- no-code: sources list -->
