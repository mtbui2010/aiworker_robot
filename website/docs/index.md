---
hide:
  - navigation
---

# aiworker_robot

In the [robot as a body](https://mtbui2010.github.io/robot_agent/start/body/), this repo is the **Skills** of the ROBOTIS AI Worker. See [Where it fits](00-start-here/where-it-fits.md).

`aiworker_robot` is the **robot package** of the ROBOTIS AI Worker (model FFW-BG2): a two-arm robot on a lift with a 2-joint head. It holds the simulation of the robot in a workshop, 16 skills, a small API for the `robot_agent` framework, and the facts about the robot. Its stated purpose (`README.md:3`): "pick, lift and place in a factory, on top of robot_agent".

!!! warning "Status: simulation only"
    There is no real-robot launcher: `make run` without `SIM` refuses (`docs/commands.md`). Motion, `find`, `pick` and `place` exist in the MuJoCo simulation only. This site was built without running docker, ROS or MuJoCo (2026-12-03): results below are quoted from the repo's documents, not re-measured.

!!! note "Newer than GitHub"
    This site describes the local `main` branch. The motion skills, `find`, `pick`, `place`, the dashboard buttons, motion-on-by-default and the last-line summary of `make run` are **not yet on GitHub**. Code links point to the commit that is on GitHub (`692cfbd`); newer code is named by its path, without a link. Some of it also needs `robot_body` changes that are not yet on GitHub.

## The robot in the framework

The framework has a brain (`robot_agent`: planning, running, the API), a body frame (`robot_body`: robot profile, HTTP door, motion pieces and the shared `mk/robot.mk`), and one repo per robot. This repo is the AI Worker's. It keeps the skills, the profile, the scenes and the container files. It does not hold planning code.

Click a block to read what it does. The `</>` badge opens the code on GitHub.

<!--fig:home-->
<figure markdown="0"><svg class="fd" role="img" aria-label="home" width="735" height="110" viewBox="0 0 735 110"><defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ah"/></marker></defs><text class="hd" x="10" y="20">PEOPLE</text><text class="hd" x="155" y="20">BRAIN</text><text class="hd" x="326" y="20">THIS REPO</text><text class="hd" x="470" y="20">THIS REPO</text><text class="hd" x="621" y="20">WORLD</text><path class="edge" d="M111,68.0 C133.0,68.0 133.0,68.0 155,68.0" marker-end="url(#arr)"/><rect class="lbg" x="117.6" y="59.0" width="30.8" height="16" rx="3"/><text class="lab" x="133.0" y="71.0" text-anchor="middle">HTTP</text><path class="edge" d="M282,68.0 C304.0,68.0 304.0,68.0 326,68.0" marker-end="url(#arr)"/><rect class="lbg" x="285.5" y="59.0" width="37.0" height="16" rx="3"/><text class="lab" x="304.0" y="71.0" text-anchor="middle">calls</text><path class="edge" d="M426,68.0 C448.0,68.0 448.0,68.0 470,68.0" marker-end="url(#arr)"/><rect class="lbg" x="432.6" y="59.0" width="30.8" height="16" rx="3"/><text class="lab" x="448.0" y="71.0" text-anchor="middle">HTTP</text><path class="edge" d="M577,68.0 C599.0,68.0 599.0,68.0 621,68.0" marker-end="url(#arr)"/><rect class="lbg" x="580.5" y="59.0" width="37.0" height="16" rx="3"/><text class="lab" x="599.0" y="71.0" text-anchor="middle">steps</text><a class="blk" href="#robotapp"><title>robotapp: details</title><rect class="nb " x="10" y="38.5" width="101" height="59" rx="6"/><text class="t" x="60.5" y="57.5" text-anchor="middle">robotapp</text><text class="s" x="60.5" y="72.5" text-anchor="middle">dashboard</text><text class="s" x="60.5" y="87.5" text-anchor="middle">sees 4 cameras</text></a><a class="blk" href="#api"><title>robot_agent API: details</title><rect class="nb " x="155" y="38.5" width="127" height="59" rx="6"/><text class="t" x="218.5" y="57.5" text-anchor="middle">robot_agent API</text><text class="s" x="218.5" y="72.5" text-anchor="middle">port 8211</text><text class="s" x="218.5" y="87.5" text-anchor="middle">plans and runs</text></a><a class="cb-link" href="https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/aiworker_robot/serve.py#L58-L63" target="_blank" rel="noopener"><title>code on GitHub</title><rect class="cb" x="254" y="30.5" width="28" height="15" rx="3"/><text class="ct" x="268" y="42.5" text-anchor="middle">&lt;/&gt;</text></a><a class="blk" href="#skills"><title>16 skills: details</title><rect class="nb new" x="326" y="38.5" width="100" height="59" rx="6"/><text class="t" x="376.0" y="57.5" text-anchor="middle">16 skills</text><text class="s" x="376.0" y="72.5" text-anchor="middle">look, move,</text><text class="s" x="376.0" y="87.5" text-anchor="middle">find, pick</text></a><a class="blk" href="#scene-server"><title>scene server: details</title><rect class="nb " x="470" y="38.5" width="107" height="59" rx="6"/><text class="t" x="523.5" y="57.5" text-anchor="middle">scene server</text><text class="s" x="523.5" y="72.5" text-anchor="middle">port 9011</text><text class="s" x="523.5" y="87.5" text-anchor="middle">HTTP door + ROS</text></a><a class="blk" href="#mujoco"><title>MuJoCo scene: details</title><rect class="nb " x="621" y="38.5" width="104" height="59" rx="6"/><text class="t" x="673.0" y="57.5" text-anchor="middle">MuJoCo scene</text><text class="s" x="673.0" y="72.5" text-anchor="middle">3 workshop</text><text class="s" x="673.0" y="87.5" text-anchor="middle">scenes</text></a></svg></figure>
<!--/fig-->

<figcaption markdown="1">One request through this repo: the dashboard asks the API, the API runs a skill, the skill asks the scene server, the scene server steps MuJoCo. Drawn from `docs/api.md`.</figcaption>

### robotapp {#robotapp}

`robotapp` is the dashboard. You add the robot by its address `http://localhost:8211` (`docs/api.md`). It then lists 16 skills and 4 cameras, shows the camera streams live, and shows the default shortcut buttons. It is a separate repo; nothing in this repo calls it. Not checked here: the robotapp side.

### The robot_agent API {#api}

`python -m aiworker_robot.serve` builds the `robot_agent` app with `create_app('aiworker_robot', ...)` and serves it with uvicorn. It takes the scene server port, writes a small "site" folder with the camera connections and the default buttons, and picks the camera kind (`ros_topic` if `rclpy` imports, else `http`). More on [The API page](80-reference/api.md).

```python
def build_app(config_dir, scene_port):
    os.environ.setdefault('AIWORKER_SCENE_URL', 'http://127.0.0.1:%d' % scene_port)
    from robot_agent.app_factory import create_app  # imported late: after ROBOT_AGENT_ROS is set
    return create_app('aiworker_robot', config_dir=Path(config_dir), location=site.SITE)
```

Code: [aiworker_robot/serve.py:L58-L63](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/aiworker_robot/serve.py#L58-L63)

### The 16 skills {#skills}

The skill table (`aiworker_robot/configs/skills_config.py`, newer entries not yet on GitHub) has four groups:

| Group | Skills |
|---|---|
| look at the scene | `scene_info`, `look` |
| move the robot | `arm_joints`, `arm_pose` (read only), `movej`, `movel`, `movet`, `grip`, `lift`, `dlift`, `moveh`, `init_arm` |
| find | `find` (head camera and the `detector` AI card) |
| handle objects | `pick`, `place`, `grasp_succeed` |

Each is a plain function that returns `{'isdone': bool, 'msg': str, ...}`. They use only the Python standard library and talk HTTP to the scene server. One of the first two:

```python
def scene_info(node=None, **params):
    """Read the scene: its name, cameras and graspable items."""
    try:
        info = _call('/scene')
    except (urllib.error.URLError, OSError, ValueError) as exc:  # down, refused, timeout, bad JSON
        return _fail('scene server not reachable at %s: %s' % (scene_url(), exc))
    return dict(info, isdone=True, msg='scene %s' % info.get('scene', '?'))
```

Code: [aiworker_robot/skills/scene.py:L33-L51](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/aiworker_robot/skills/scene.py#L33-L51)

### The scene server {#scene-server}

`sim/scripts/scene_server.py` loads one scene, steps the physics in a thread (about real time, 2 ms timestep), and serves it through the `HttpDoor` of `robot_body`. It answers `/health`, `/scene`, `/snapshot.png?camera=` and `POST /camera/<name>`. With motion on it also answers joint states, tool poses and moves (`sim/scripts/motion_provider.py`). It publishes the four cameras as ROS 2 image topics when `rclpy` is there.

```python
class SceneInfo:
    """The world content behind the door: name, robot, camera names and the graspable items."""
    name = SCENE
    robot = ROBOT

    def camera_names(self):
        return scene_loader.camera_names(model)

    def items(self):
        return {name: {"mass_kg": mass, "pos": data.body(name).xpos}
                for name, mass in scene_loader.graspable_bodies(model).items()}
```

Code: `sim/scripts/scene_server.py` (the motion part is not yet on GitHub). The older version without motion: [L48-L76](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/sim/scripts/scene_server.py#L48-L76).

### The MuJoCo scene {#mujoco}

`load_scene(name)` reads `sim/scenes/<name>.xml`, adds the three robot cameras, compiles the model and applies the "ready" pose (arms folded forward, lift lowered). With motion on, the robot's own weight is compensated. The robot model is not in this repo: `fetch_models.sh` downloads ROBOTIS's `robotis_mujoco_menagerie` (about 85 MB, Apache-2.0) into `sim/third_party`. Three scenes are on the [Scenes page](40-simulation/scenes.md).

```python
    spec = mujoco.MjSpec.from_file(str(path))
    _add_robot_cameras(spec)
    if gravity_compensation:
        _compensate_gravity(spec.body(ROBOT_ROOT_BODY))
    model = spec.compile()
    data = mujoco.MjData(model)
    _apply_pose(model, data, pose)
    return model, data
```

Code: `sim/scripts/scene_loader.py`, `load_scene` (this version is not yet on GitHub).

## What is done and what is not

| Done (in the repo) | Not done |
|---|---|
| 3 workshop scenes, rendered (`docs/scenes.md`) | no real-robot launcher |
| 16 skills, 4 camera connections, shortcut buttons (`docs/api.md`) | no stop route, no collision check (`docs/motion_sim.md`) |
| `pick` and `place` measured in MuJoCo, not on every item (`docs/pick_place.md`) | `tote` and `load` are wider than the gripper; no force or contact sensing |
| profile of 19 joints, `sourced` / `assumed` labels | real-robot topics and camera poses are `assumed` |
| container family `aiworker_<distro>` (`docs/containers.md`) | Isaac: live service `make run SIM=issac`; `make check SIM=issac` is view only (`docs/isaac.md`) |
| | no VLA skill, no training data; see [Roadmap](80-reference/roadmap.md) |
