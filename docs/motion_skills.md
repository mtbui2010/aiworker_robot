# Motion skills

Degrees and metres; base frame = the sim world. They talk to the robot service of the scene server (`GET /state`,
`/tool_pose`, `POST /command`; commands need `MOTION=1`, docs/motion_sim.md; address `AIWORKER_SCENE_URL`) through
`skills/_motion_client.py`. Every skill returns `{isdone, msg, ...}` and on a motion failure the service's `code`,
never raises, and refuses a parameter it does not know. `speed` is a fraction (0, 1] of the declared `max_velocity`.
A target over a limit is rejected by the service (`code: unreachable`); nothing is clipped.

| Skill | Parameters | Notes |
|---|---|---|
| `arm_joints`, `arm_pose` | `arm` (left) | 7 angles; `[x, y, z, rx, ry, rz]` with R = Rz Ry Rx |
| `movej` | `inputs` = pose name or 7 angles, `r0..r6`, `dr0..dr6` | `r0` = joint1; `d*` adds on top; beyond a limit: rejected |
| `movel` | `x y z rx ry rz`, `dx dy dz drx dry drz` | base frame, straight line; `drx..` alone turn about base axes |
| `movet` | `dx dy dz rx ry rz` | tool frame (the URDF's); on the SG2 `dz` and `rz` are mirrored so +dz goes OUT along the fingers (`TOOL_Z_SIGN` in `skills/arm.py`); other robots: no axis swap |
| `grip` | `inputs` = `open`, `close` or mm | a close that stops after moving: done, `blocked: true` |
| `lift`, `dlift` | m, `lowest`, `highest`, `home`; metres to add | beyond the range: rejected |
| `moveh` | names, `ry` (down +), `rz` (left +) | beyond a limit: rejected; returns `head_ry`, `head_rz` |
| `init_arm` | | arms, then lift and head, to pose `ready`; grippers open. Refused while a gripper holds something; a lift below the ready height is raised first |

## Limits to know

- Stop always stops at once, also for the skills the manifest declares `interruptible: false`: the running skill sends
  the cancel without waiting for its end.
- Client waits at most 600 s for a move, then sends a cancel and says so. A stopped run (Stop button) sends the cancel too. The pack hooks `estop` / `estop_clear` reach the
  service's emergency stop.
- The gripper mapping (joint 0 = open 107.6 mm, 1.1 = closed, linear), the speed caps and the head names are `assumed`
  facts in `profile/ffw_bg2.yaml`.
- `blocked` cannot tell an object from another cause of a stop (the service only measures that the fingers stopped):
  check what is held (`grasp_succeed`). Closing again on a held object does not move, so it is reported as failed.
- Collisions are not checked by these skills. The service aborts a move (`blocked`, "held joint ... was pushed")
  when contact pushes a joint it does not command (robot_body docs/contract.md): from `ready`, lowering the lift
  below about -0.23 m stops with the hands on the workbench (MuJoCo; `tests/test_lift_contact.py`). Going that far
  again is then refused until the arms are moved (`init_arm`); going up stays possible.
- `ready` (lift -0.1) is clear of every scene (`tests/test_start_clearance.py`); its arm joints at a LOWER lift are not:
  `movej ready` while the lift is down can push or knock over what is there (`init_arm` raises the lift first).
  `pick_ready` is the pose that is clear of the benches at every lift height.
- "Holding" = the gripper rests between open and closed AND more than `gripper_margin_rad` short of a more closed
  command (`/state` `commanded_width`; there is no force sensor). A parked or still settling gripper is not holding; a
  command that squeezes by less than the margin is not seen; a gripper a move is still using is not judged. A scene
  server that reports no `commands` (older robot_body) leaves only the angle: a half-open empty hand then reads as full.
- The same skills run against the REAL robot through `aiworker_robot/real/` (a service with the same protocol, disarmed at
  start, step-clipped and speed-limited): `docs/real_robot.md`. There the service cuts a move bigger than one step and
  reports it as not arrived; the skills (movej, movel, movet, moveh, lift, dlift, grip, init_arm; `skills/_stepper.py`)
  ask again, each request through the service's safety layer, until the target is reached, a step is refused or
  stopped, or 120 s are over (`in progress`, with `fraction`). `robot_arm` must be called first.
