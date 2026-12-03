# Motion skills

Degrees and metres; base frame = the sim world. They talk to the motion routes of the scene server (robot_body `HttpDoor`
with `motion=`; address `AIWORKER_SCENE_URL`) through `skills/_motion_client.py`. Every skill returns `{isdone, msg, ...}`,
never raises, and refuses a parameter it does not know. `speed` is a fraction (0, 1] of the profile's `max_velocity`.

| Skill | Parameters | Notes |
|---|---|---|
| `arm_joints`, `arm_pose` | `arm` (left) | 7 angles; `[x, y, z, rx, ry, rz]` with R = Rz Ry Rx |
| `movej` | `inputs` = pose name or 7 angles, `r0..r6`, `dr0..dr6` | `r0` = joint1; `d*` adds on top; beyond a limit: refused |
| `movel` | `x y z rx ry rz`, `dx dy dz drx dry drz` | base frame, straight line; `drx..` alone turn about base axes |
| `movet` | `dx dy dz rx ry rz` | tool frame, no axis swap |
| `grip` | `inputs` = `open`, `close` or mm | a close that stops after moving: done, `blocked: true` |
| `lift`, `dlift` | m, `lowest`, `highest`, `home`; metres to add | clipped to the range, said in `msg` |
| `moveh` | names, `ry` (down +), `rz` (left +) | clipped, said in `msg` |
| `init_arm` | | arms, then lift and head, to pose `ready`; grippers open (drops what is held) |

## Limits to know

- Client waits at most 180 s for a move; after that the robot may still be moving. There is no stop route.
- The gripper mapping (joint 0 = open 107.6 mm, 1.1 = closed, linear), the speed caps and the head names are `assumed`
  facts in `profile/ffw_bg2.yaml`.
- `blocked` cannot tell an object from another cause of a stop (the provider only says it did not reach the target):
  check what is held (`grasp_succeed`). Closing again on a held object does not move, so it is reported as failed.
- Collisions are not checked by these skills.
