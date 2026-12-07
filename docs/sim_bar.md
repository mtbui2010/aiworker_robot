# The Map tab and its Sim bar (phase G1)

The dashboard's Map tab shows a top-down picture of the workbench with the places, the robot and the items drawn on it, and a
**Sim** bar with `↺ objects` and `↺ everything`, as kcare has. Scene supported: `workbench_pick_place` only. Scenes
(load / save / delete) and editing objects (add / remove / drag, apply) are later phases (G2, G3): the commands answer
`unsupported: <cmd> (G2/G3 not implemented)` and `state.caps` says so.

## The way from the button to the physics

| Step | Where |
|---|---|
| The bar sends `{cmd: 'state'}` / `{cmd: 'reset', what}` | robotapp, `POST /agent/sim_command/send` of robot_agent |
| robot_agent finds the device agent `sim_command` in `dm._ros_node.agents` | `aiworker_robot/sim_agent.py` (put there by `serve.py`: the real ROS node, or a small stand-in node without ROS) |
| The agent posts the same JSON to the scene server | `POST /sim/command` (`aiworker_robot/service.py`; only with `MOTION=1`, loopback) |
| The commands are decided | `aiworker_robot/sim_command.py` (`SimCommands`) |
| The bodies are moved under the physics lock | `AiworkerMujocoDriver.restore_objects()` / `restore_all()` (`mujoco_driver.py`) |

`AIWORKER_SIM_BAR=off` leaves the agent without these two device agents (nothing else changes).

## How the two agents get attached (`sim_agent.attach`, called by `serve.py` after the app is built)

| Case | What happens | The line in the agent log |
|---|---|---|
| ROS on, the node exists | the agents are put into `node.agents` at once | `Sim bar agents sim_command, sim_pose -> <scene>/sim/command` |
| ROS on, no node yet (the usual start) | `dm._get_ros_node` is wrapped once; right after robot_agent makes the node the agents are put in | `Sim bar agents not attached yet: they join when the ROS node is made ...`, later the `Sim bar agents ... ->` line |
| ROS off (`ROBOT_AGENT_ROS=off`, http cameras) | a small stand-in `SimNode` holds them | the `->` line |
| `AIWORKER_SIM_BAR=off` | nothing, nothing wrapped | `... not attached: AIWORKER_SIM_BAR is off` |
| no `robot_agent` state / error | the API goes on without the bar | `... not attached: <reason>` |

Why the wrap: robot_agent makes its ROS node lazily, on the first ROS connection (`DeviceManager._get_ros_node`). `create_app` loads
the saved connections (`connections.json` of the site: the four `ros_topic` cameras) in a background thread, so the node is made
a moment after `serve.py` asks for it; an attach that only looks at `dm._ros_node` finds `None` and (before this fix) gave up silently,
leaving the dashboard without `sim_command` / `sim_pose` (no map, no reset buttons). The wrapper puts the agents in when the node
is made, never replaces agents already there, and a failure in it is printed and never reaches robot_agent's caller. If the node
was made while the wrapper was being set, `attach` sees it and registers at once. No node is forced: with `ros_topic` cameras the
first saved connection makes it; with no ROS connection at all there is no `node.agents` to ask, so the bar waits for one.
Check a start: `grep "Sim bar agents" sim/out/api_8211_humble.log` and `curl :8211/agent/sim_command/get`.

## `state`

`{ok, scene, dirty, scene_def: {}, scenes: [], objects, furniture: {}, catalog: {}, spots, robot, caps}`:
- `objects`: one entry per body on a free joint: `{body: 'pick_cube', name: 'cube', ycb: null, surface: null, pos: [x, y, z], quat: [w, x, y, z],
  yaw_deg, moved, spec: null}`, world coordinates in m. `moved` = 5 mm along the bench or 3 cm up or down from the start (the cube starts
  2 cm above the bench and falls onto it, which is not a move; both numbers are assumed). `dirty` = any object moved.
- `spots`: the names of the declared places (`tasks.ENV`: green mat, left bench spot, centre bench spot).
- `robot`: `{pos, yaw_deg}` of the root body (it has no base: it stands where the scene puts it).
- `caps: {drawers: false, furniture: false, scenes: false, edit_objects: false}`; a key that is absent means "can".

## `reset`

`what` = `objects` (every free body back at its start pose, at rest; `model.qpos0` = the pose the scene file gave it), `scene` (the same: no
drawers here) or `all` (also the robot at its ready pose, the hands open so nothing is held, objects at their start; the sim clock keeps
going). It is refused (`ok: false`, a message) while a command moves a part (`api.busy_parts()`) or while the e-stop is latched. The check
and the reset are two steps: a motion that starts in between is not covered. After `all` the robot_agent's own memory (held, found) is the
dashboard's to clear, as for kcare.

`reset objects` **supersedes the old helper script** that put the items back by skill calls; that script is left as it is.

## The picture and the MAP group

`tasks.py` `MAP` (a plain group, so `GET /skill-configs/MAP` serves it): `image` = `map/topdown.png` with the frame `{resolution 0.004 m/px,
origin [0.38, -0.75], width 225, height 375}`, `surfaces` (the bench top and the three named places at their `ENV` points), `pose`
(agent `sim_pose`, read only), `sim: {agent: 'sim_command'}`. There is no `goal`: the robot has no base, so the map is for looking.

The frame is the Map tab's: `origin` = world (x, y) of the bottom-left corner, x to the right, y up the picture, row 0 = the top.
`aiworker_robot/map_frame.py` converts (`to_pixel`, `to_world`) and derives the frame from the scene file (bench top 0.70 x 1.30 m at
0.83, 0 plus 0.10 m of floor); `tests/test_sim_map.py` keeps `MAP` equal to it and checks that the three item starts
(0.68, 0.22), (0.75, 0.08), (0.82, 0.30) land inside the picture on the table. The picture is made by `sim/scripts/render_topdown.py`
(an orthographic camera straight down; the robot and the items are hidden: the items are drawn live from `state`); `site.write_site`
copies it into `<site>/map/` at every start. Redraw it after a change of the scene or of `MAP`; the command is in the script's header
(it can draw with Mesa's software GL, no GPU).

## Not done

Phases G2 and G3; the robotapp part (reading `caps`, drawing `robot`); the Isaac backend (`sim_command` needs the MuJoCo driver);
more than one scene (the places belong to `workbench_pick_place`).
