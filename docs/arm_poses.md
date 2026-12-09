# Teaching an arm pose (ready, pick_ready, work_ready, ...)

The profile (`profile/ffw_sg2.yaml`) holds the **default** poses, in radians, marked `assumed`.
The pose you taught lives in the config layers instead, so it needs no code change:

| Layer | Where | Who writes it |
|---|---|---|
| common | `configs/common/skill_configs.json`, group `ARM_CONFIGS` | the first start writes `{"poses": {}}`; you edit it |
| site | `configs/locations/<site>/skill_configs_override.json`, group `ARM_CONFIGS` | the dashboard's Global Configs Edit then Save |

The site's keys win over the common ones, key by key (robot_agent `docs/common_config.md`).

## Format (degrees)

```json
"ARM_CONFIGS": {"poses": {
  "pick_ready": {"left": [-9.3, 38.8, -39.3, -120.1, -70.5, 35.2, -70.9],
                 "right": [-9.3, -38.8, 39.3, -120.1, 70.5, 35.2, 70.9],
                 "lift": -0.1, "head": [0, 20]}
}}
```

- `left` and `right`: 7 numbers each, joint1..joint7, in **degrees** (like kcare). `head`: 2 numbers, degrees.
  `lift`: one number in **metres** (it is a sliding joint). `lift` and `head` are optional.
- A key left out keeps the profile's value (or home); the fingers always do.
- Per-joint names (`"arm_l_joint2": 30`) are still read, and a file written that way is rewritten to the lists once.
- A new name works too (`movej::my_pose`, or the pose argument of `init_arm` for `ready`).
- A value outside the joint limits, a joint the profile does not have, or a non-number makes the skill refuse
  with the reason; nothing moves.
- `init_arm` uses the pose named `ready`; the pick stance uses `pick_ready`.

## Workflow

1. Arm the robot and put the arm where you want it with the dashboard buttons or `movej`.
2. Read the angles: the `arm_joints` skill prints them in radians. Degrees = radians x 57.2958.
3. Write them into `ARM_CONFIGS.poses.<name>` in Global Configs (site layer) or in the common file.
4. Press `init` or the pick-ready button and watch the first move. The path is a straight line in joint
   space: check it by eye for collisions before leaving it unattended.

Not done yet: a one-line `save_pose` that reads the angles and writes them for you.
