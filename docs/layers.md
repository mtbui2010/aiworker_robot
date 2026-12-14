# Layers: common, variant, site

BG2 and SG2 are ONE type of robot: one repo, one declaration, and a small file only for what differs. Three layers, the
more specific one wins per key (robot_body `docs/design_rules.md` R13: common < site).

| Layer | Files | Holds |
|---|---|---|
| common | `robot.yaml`, `profile/*.yaml` format, `aiworker_robot/configs/` (`manifest.yaml`, `tasks.py`, `skills_config.py`), every skill, the connection list (`site_connections.yaml`) | what every AI Worker has: tolerances, timeouts, gripper map, backends, skills, the shared config groups (`FIND_CONFIGS`, `ARM_CONFIGS` ...) |
| variant | `variants/<name>.yaml` (`extends: ../robot.yaml`, one level), `profile/<name>.yaml` | what one build differs in: its joints profile, tool points, camera, base, `status` |
| site | `configs/locations/<site>/` written at start (`site.py`): `connections.json`, `skill_configs_override.json` (ENV, MAP); the dashboard buttons `*_real.json` | what one place or one use differs in |

## Declaration (robot.yaml + variants/)

- `robot.yaml` is neutral: tolerances, timeouts, tool link and orientation, gripper map, safety, backends. No profile, no
  tool position, no camera.
- Every variant file names ITS profile (`capabilities.joints.profile`, relative to the variant file). `ffw_bg2` holds the BG2
  tool position and cameras; `ffw_sg2` its own tool position and `camera: null`.
- The skeletons `ffw_sg2_pi05` and `ffw_sh5` used to inherit the BG2 profile, tool position and cameras from `robot.yaml`; they
  now repeat those values (same value, source, ref) in their own file, so nothing is inherited by accident. `ffw_sg2_pi05`
  cannot extend `ffw_sg2`: robot_body accepts only the family file as `extends:`.
- Proof: `tools/dump_declarations.py` dumps the effective declaration of every variant (4 backend choices each) as sorted
  JSON; `tests/data/declarations/<variant>.json` are the golden files; `tests/test_declaration_golden.py` fails on any change.

## Sim and real share one profile and the common files

The BG2 sim, the SG2 sim and the real SG2 read the same `robot.yaml` + variant + profile and the same skills. They differ
only by the site: `site.site_name()` gives `aiworker_sim` (BG2 sim), `sg2_sim` (SG2 sim) or `sg2_yujin` (real,
`AIWORKER_REAL_ROBOT=1`). `real_pack.manifest_data()` already is a layer: `manifest.yaml` (common) plus
`manifest_real.yaml` (the safety skills, only where the service is the robot's or its twin).

## Dashboard buttons: why `*_real.json` stay whole

`buttons.json` / `button_groups.json` (BG2 sim, with the `task` group) and `buttons_real.json` / `button_groups_real.json`
(the SG2 set, used by the real robot and the SG2 sim) share about 35 buttons, but the SG2 set inserts groups and buttons
in the MIDDLE of the lists (safety, base, work_ready, the `*_state` buttons) and drops the three task buttons. A
key-by-key overlay of an ORDERED list cannot say "insert here", and the seeded file (the user's copy in
`configs/common/`) is the whole list. Seven existing tests read the `*_real.json` files by name. So they stay whole;
`tests/test_site_seed_golden.py` (golden `tests/data/site_seed_golden.json`) proves what each of the three sites writes
and reads (buttons, groups, layers, connections, manifest) is unchanged.
