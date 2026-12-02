# Robot profiles

A profile is the only place robot facts live: `profile/<name>.yaml`, read by
`aiworker_robot/profile.py`. Code never names a robot.

## Facts

Every value is a fact `{value, source, ref}`:

- `source: sourced` means the value comes from `ref` (a URL or document).
- `source: assumed` means our guess or unknown; `ref` says why.
- `value: null` means unknown. Features that need it stay off. Never invent a value.

Groups (`arms`, `cameras`, ...) are plain mappings of facts. A bare value (no wrapper) is a schema error.
Required facts are listed in `REQUIRED` in `profile.py`; `base.type` is `none` or `swerve`.

## Use

```python
from aiworker_robot import profile
p = profile.load('ffw_bg2')            # merged and checked; raises ProfileError with every problem
profile.value(p, 'arms.joints_per_arm')  # 7; None when missing or null
profile.has(p, 'base_motion')          # False: a skill needing a missing capability is off
```

Capabilities: `arms_bimanual, lift, gripper_parallel, head_camera, wrist_cameras, base_motion`.
`base_motion` with `base.type: none` is rejected.

## Add a variant

1. Create `profile/<new_name>.yaml` with `extends: ffw_bg2` (or another profile) on the first line.
2. Write only the facts that differ (a fact replaces the parent's fact whole; groups merge by key).
   Example: a variant with a swerve base sets `base.type`, `variant`, and a `capabilities` list that adds `base_motion`.
3. Set `sim.model` to a name in `sim/models.yaml`.
4. Run `make test`. Fill `null` values only from a real source, then change `source` to `sourced`.

Note: the inheritance key is `extends`, not `base`, because `base` is the robot's mobile base.
