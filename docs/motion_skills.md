# Motion skills

Degrees and metres; base frame = the sim world. They talk to the motion routes of the scene server (robot_body `HttpDoor`
with `motion=`, on with `MOTION=1`, docs/motion_sim.md; address `AIWORKER_SCENE_URL`) through `skills/_motion_client.py`.
Every skill returns `{isdone, msg, ...}`,
never raises, and refuses a parameter it does not know. `speed` is a fraction (0, 1] of the profile's `max_velocity`.

| Skill | Parameters | Notes |
|---|---|---|
| `arm_joints`, `arm_pose` | `arm` (left) | 7 angles; `[x, y, z, rx, ry, rz]` with R = Rz Ry Rx |
| `movej` | `inputs` = pose name or 7 angles, `r0..r6`, `dr0..dr6` | `r0` = joint1; `d*` adds on top; beyond a limit: refused |
| `movel` | `x y z rx ry rz`, `dx dy dz drx dry drz` | base frame, straight line; `drx..` alone turn about base axes |
| `movet` | `dx dy dz rx ry rz` | tool frame, no axis swap |
| `grip` | `inputs` = `open`, `close` or mm | a close that stops after moving: done, `blocked: true` |
| `lift`, `dlift` | m, `lowest`, `highest`, `home`; metres to add | clipped to the range, said in `msg` |
| `moveh` | names, `ry` (down +), `rz` (left +) | clipped, said in `msg`; returns `head_ry`, `head_rz` |
| `init_arm` | | arms, then lift and head, to pose `ready`; grippers open. Refused while a gripper holds something; a lift below the ready height is raised first |

## Limits to know

- Client waits at most 180 s for a move; after that the robot may still be moving. There is no stop route.
- The gripper mapping (joint 0 = open 107.6 mm, 1.1 = closed, linear), the speed caps and the head names are `assumed`
  facts in `profile/ffw_bg2.yaml`.
- `blocked` cannot tell an object from another cause of a stop (the provider only says it did not reach the target):
  check what is held (`grasp_succeed`). Closing again on a held object does not move, so it is reported as failed.
- Collisions are not checked by these skills.
- `ready` at its own lift height (-0.3) puts the hands inside the workbench: `init_arm` and `movej ready` can push or knock
  over what is there. `pick_ready` is the pose that is clear of the benches at every lift height.
- "Holding" = the gripper rests between open and closed AND more than `gripper_margin_rad` short of a more closed
  command (`/joint_states` `commands`; there is no force sensor). A parked or still settling gripper is not holding; a
  command that squeezes by less than the margin is not seen; a gripper a move is still using is not judged. A scene
  server that reports no `commands` (older robot_body) leaves only the angle: a half-open empty hand then reads as full.
