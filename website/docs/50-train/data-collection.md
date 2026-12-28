# Collecting data: problems, choices, and how failures became ideas

## Why not the vendor's way

Two problems met by the owner of this robot:

| Vendor way | How it works | Problem met |
|---|---|---|
| Start and stop the leader follow with the triggers | both gripper triggers held past a threshold for 2 s toggles "auto mode" | hard to do: both hands must squeeze together, long enough, while holding the arms |
| Record on the robot's web page (`http://<robot-ip>`) | the vendor's recording tool in a browser | errors again and again (the messages were not kept) |

The trigger rule was read in the vendor's source (`robot_teleop/docs/vendor_behaviour.md`). The two problems are the owner's
report, not a measured test.

## What replaced them

| Need | Choice | Where |
|---|---|---|
| start and stop without the hands | a foot pedal: the robot follows only **while it is held** | `robot_teleop`, [Controls and safety](../20-hardware/safety.md) |
| no jump at the start | the arms follow how far the leader has moved since the start (relative), with a speed cap of 0.6 rad/s and a 1.5 s soft start | `robot_teleop` follow node |
| record from one screen | the Record button of the dashboard writes raw episodes | [Dashboard and demos](../30-software/dashboard-and-demos.md) |
| data without teleoperation | a policy run with `to_train=True`, kept by one Yes/No answer | [The data](data.md) |

## What the replacement costs

| Cost | Detail |
|---|---|
| the offset stays | relative following keeps the difference between leader and robot arm of the start (3.04 rad on two joints in one audit) |
| delay | the robot reaches a command about 0.75 to 1.15 s late (audit log, 2026-12-10) |
| the leader joystick fights the dashboard | after a leader bring-up it drives head and lift; switch it off, or the UI move does nothing |

## From bad results to ideas

| Bad result | How it was analysed | What was learned or read | Idea | Outcome |
|---|---|---|---|---|
| the hand misses a new bottle place | swap one input, edit the image ([Diagnosis](diagnosis.md)) | the policy copies its own joint state | hide the state in half of the samples | **works** (SmolVLA) |
| the last approach is inexact | error in cm at moments before the grasp | the model finds the bottle early; the last part is weak | heavier sampling around grasp and hand-over | no gain |
| frozen vision part | linear probe per vision layer | precision is lost inside the network, not only at the camera | LoRA on the vision part | small gain offline, near the noise |
| sim data does not help | replace parts of sim images with real ones | sim images are not read like real ones | match the camera, paste real parts | cause not found |
| worse at new places | literature on action spaces | relative actions are reported to generalise better | train relative actions | tried, see [Model changes](model-changes.md) |
| absolute and relative are good at different moments | error per phase | the best action type depends on the phase | two models switched by phase, or one that reports its phase | 8 of 10 real runs with two models; the single model is not scored on the robot |
| policy recordings differ from demos | measure the command lead | 0.31 s in policy runs against about 0.6 s in demos | shift the commands on a copy | training, no result yet |

Real-robot counts are small (4 to 13 runs per model) and their labels were assigned by an AI agent from recorded images.
Sources: `docs/vla_lessons.md` (the ledger, sections 7, 8 and 11). Read the ledger before proposing an experiment.
