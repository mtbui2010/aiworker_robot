# Robot card: AI Worker (variant ffw_bg2)

What every robot must have, answered for this one. Items, verdicts and parameters: `robot_body` docs/ROBOT_CARD.md.
Check: `make check-robot PY=<python with mujoco>` (the robot model must be fetched: `make fetch-models`).
Side by side with another robot: `make compare-robot REFERENCE=<repo>`.

Cameras, limits, capabilities, backends and assumed values are in `robot.yaml`; SIM modes, ports and containers are in
the Makefile and `docs/commands.md`. They are not repeated here.

```yaml robot-card
card: 1
package: aiworker_robot
items:
  views.robot_cameras: required
  views.outside_overview: required
  views.dashboard: {call: "aiworker_robot.site:camera_connections", kwargs: {kind: http}}
  views.map: {waived: "the base is welded to the world in this variant: the robot does not drive"}
  run.targets: required
  run.api_targets: required
  run.sim_mujoco: required
  run.live: required
  run.containers: required
  run.ports: required
  run.auto_install: required
  run.distro_default: required
  run.stop_words: required
  run.api_loopback: required
  run.eula_first: required
  run.check_goal: required
  run.stale_mount: required
  run.workdir_mounts: required
  run.check_deps: required
  configs.declaration: required
  configs.variants: required
  configs.pack: required
  capabilities.served: required
  capabilities.unsupported_said: required
  capabilities.cannot:
    list:
      - "does not drive (no mobile base)"
      - "motion skills do not check for collisions"
      - "find by camera is measured with a fake detector only; without a detector card find, pick and place answer not configured"
      - "no real robot launcher; Isaac in the shared container format: only its start was checked"
      - "variants ffw_sg2 and ffw_sh5 are skeletons"
  safety.limits: required
  safety.estop: required
  safety.who_may_control: required
  environment.scene: required
  environment.objects: required
  environment.start_clear: required
  sources.assets: required
  sources.assumed: required
  owner.screenshots: required
  owner.video: required
  owner.commands: {list: ["make test", "make check SIM=mujoco", "make run SIM=mujoco", "make api-list"]}
```
