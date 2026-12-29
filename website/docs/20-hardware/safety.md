# Controls and safety

**Level: Use.** For everyone near the robot. Read this page before any other hardware step.

**In one sentence:** every way to start, stop and limit the robot, known **before** you power it on.

| I want to | Go to |
|---|---|
| cut power or stop by hand | [Hardware controls](#2-hardware-controls-on-the-robot) |
| arm, disarm or stop | [Dashboard: Arm, Disarm, STOP](#5-dashboard-arm-disarm-stop) |
| know what Disarm does not stop | [What goes around](#8-what-goes-around-the-motion-service) |
| react to a problem | [When something goes wrong](#10-when-something-goes-wrong) |

!!! danger "Read this first"
    - **Always have a way to cut power** within reach, and a person whose only job is to use it.
    - A software stop is never a replacement for a hardware stop. Test the hardware stop before each session.
    - No part of this software checks for collisions on the real robot.
    - **One controller at a time.** ROBOTIS tools and this dashboard must never drive the robot together. No code enforces this.
    - Keep the robot network private.
    - **A dead or hung robot API does not stop or disarm the motion service.** See [If the API dies](#if-the-api-dies-or-hangs).

!!! note "How this page was written"
    From this repository, `robot_teleop` and the ROBOTIS documentation. **Nothing was run on the robot.** The motion service is
    tested against a robot in memory and a simulator. Treat its behaviour on hardware as unproven.

## 1. The layers

<!-- no-code: an overview; each layer has its own section below -->

![Layers between a command and the motors](img/hw-safety-layers.svg)

*Orange: paths that do not pass through the motion service's limits.*

| Layer | What it stops | Depends on software? |
|---|---|---|
| Power switch, Remote E-STOP | everything | no |
| Software E-stop latch | every command through the motion service | yes |
| Disarm, STOP | moves through the motion service | yes |
| Limits and watchdog | too far, too fast, stale data | yes |
| Skill guards | wrong parameters, bad start poses | yes |

## 2. Hardware controls on the robot

<!-- no-code: hardware controls; no code of ours is involved -->

All rows are from the vendor's [Hardware Setup Guide](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/setup_hardware)
(SG2). They were not checked on this robot.

| Control | Action | Result |
|---|---|---|
| Key switch | turn to 2 o'clock | power enabled |
| Power button | hold 3 s | a beep, the head light comes on |
| Remote E-STOP, red mushroom button | press | emergency stop |
| Remote E-STOP, red button | rotate clockwise, then press **A** | releases the stop |
| Remote E-STOP, **A** after power-on | press | releases the initial torque-off lock; a beep |
| Emergency Stop on the robot body | listed by the vendor among the SG2 ports | immediate stop of motion |

After power-on the robot is **torque-off**: the motors do not respond until you press **A**.

!!! warning
    What each stop does electrically (cut power, hold, or go limp) is **not verified**. An arm or the lift may move under
    gravity when torque is off. Keep hands and objects out from under them.

Before each session:

| Check | How | Pass |
|---|---|---|
| The stop works | press it with the robot at rest, then try a tiny move | nothing moves |
| It releases | rotate clockwise, press **A** | a beep |
| Person assigned | name who watches the robot, not the screen | yes |

If the stop does not work, **do not move the robot**.

## 3. Leader arms (ROBOTIS)

<!-- no-code: ROBOTIS software, not in this repository -->

The **leader** is a wearable pair of arms. The **follower** (the robot's arms) copies it. This is ROBOTIS software. It publishes straight
to the robot's controllers.

| Control | Effect | Source |
|---|---|---|
| Both triggers held forward for 2 s | starts or stops following | vendor; `robot_teleop` `docs/vendor_behaviour.md` |
| Leader joystick | jogs the head and lift, at 100 Hz | measured 2026-12-14 |
| Trigger | closes the gripper | vendor |

!!! danger "Disarm does not stop the ROBOTIS leader follow"
    Arm, Disarm and STOP on this dashboard act on **our** motion service. The ROBOTIS follow does not go through it.
    Stop it with the triggers, the Remote E-STOP, or by stopping the leader software on the robot.

| Rule | Why |
|---|---|
| Hold the leader near the robot's pose before you start | the follower walks to the leader's pose |
| Do not start the leader software unless you need it | its joystick overrides the dashboard's head and lift |

??? note "Details: the dashboard's head or lift does nothing after the leader was started"
    The leader's `joystick_controller` publishes the head and lift topics all the time. A UI lift move then ends as
    "target not reached" although the goal succeeded. Switch that controller off, from a shell with the robot's ROS settings:

    ```bash
    ros2 service call /leader/controller_manager/switch_controller controller_manager_msgs/srv/SwitchController \
      "{deactivate_controllers: [joystick_controller], strictness: 1}"
    ```

    Expected: `ok=True`. It comes back when the leader software restarts. `make pedal-run` in `robot_teleop` does the same.

## 4. Pedal, SpaceMouse and voice (`robot_teleop`)

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** Optional inputs of the sibling repository; release or disable to stop.

    These are optional. None of the follow modes below has been completed on the real robot.

    | Input | Start | Stop |
    |---|---|---|
    | Foot pedal, mode `hold` | keep it pressed | release it |
    | Mode `toggle` | press | press again |
    | Voice | say "go" | say "stop" |
    | Any mode | | dashboard Stop, both leader triggers for 2 s, the E-stop |
    | SpaceMouse | `MENU` or the right button (servo ON) | `ESC` or the right button (servo OFF) |

    | Automatic stop of the pedal follow | Value |
    |---|---|
    | Leader or follower data older than | 0.2 s |
    | A joint pushed past its limit for | 0.5 s |
    | Follower speed cap (relative follow) | 0.6 rad/s |

    Commands, run in `<workdir>/robot_teleop` on the lab PC:

    ```bash
    make pedal-run       # starts the pedal and follow programs; nothing moves
    make pedal-enable    # asks once, then follows WHILE the pedal is held: this moves the robot
    make pedal-disable   # stop following
    make pedal-status    # what runs and the follow state
    ```

    The pedal follow sends commands to the arm controllers directly. A Disarm or STOP at our service switches it off **only if the dashboard is watching**:
    the dashboard starts to read the safety state after its first `/teleop` request (open the Teleop group once before you
    enable the pedal). Read from the code, not tried. To stop for sure: release the pedal, `make pedal-disable`, or the E-stop.

    This link was measured in the simulator only.

=== "Real code"

    ```python linenums="32" title="aiworker_robot/configs/adapter.py, lines 32-40 (what the teleop bridge reads)"
    --8<-- "aiworker_robot/configs/adapter.py:32:40"
    ```

## 5. Dashboard: Arm, Disarm, STOP

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** The motion service refuses every move until a person arms it.

    The **motion service** is our program between the dashboard and the robot's controllers. It starts **DISARMED**: it refuses every move.

    | Button (group `Ready`) | Plan it runs | Effect |
    |---|---|---|
    | `Arm` | `robot_arm::by="operator"` | allows moves |
    | `Disarm` | `robot_disarm::` | cancels running goals, refuses new ones |
    | `STOP` | `robot_stop::` | cancels running goals, the controllers hold; stays armed |
    | `Safety status` | `robot_safety::` | read only |
    | `STOP base` (group `Base`) | `robot_stop::` | stops the base |

    Arming is a person's job. It is in no manifest, so a planner cannot choose it (**Real code** tab).

    The word `operator` guards against a planner's mistake. It is **not** access control. Protect the network instead.

    ### The states

    | State | Moves? | How you enter | How you leave |
    |---|---|---|---|
    | Disarmed | no | start, Disarm, watchdog | Arm |
    | Armed | yes | Arm | Disarm, watchdog, E-stop |
    | E-stopped (latched) | no | software E-stop | clear it, **then** Arm |

    The latch is saved in a file. A restart is still stopped.

    ### If the API dies or hangs

    There is **no heartbeat** between the API and the motion service. The watchdog looks at the robot (link, joint state), not at the API.

    | With the API dead or hung (default `http` mode) | Result |
    |---|---|
    | armed service | stays armed |
    | a move already sent | runs to its end; a single move can be large |
    | a `/base/move` already accepted | runs until its duration ends (at most 5 s) |
    | `vla_bin` (runs inside the API) | a dead API sends no new points |
    | the dashboard's Disarm and STOP | do not arrive: they go through the API |

    **Do this:** use the hardware stop if something moves. Then, on the computer that runs the service, send `stop` and `disarm`
    with the `curl` lines below. They go straight to port 22020.

    With `AIWORKER_MOTION=inproc` the service is inside the API: a hard kill disarms nothing and cancels no move already sent.

    ### The same from a terminal

    This works in the default `http` mode, on the computer that runs the service:

    ```bash
    curl -s http://localhost:22020/safety                                                        # read only
    curl -s -X POST -H 'Content-Type: application/json' -d '{}' http://localhost:22020/stop      # cancel, hold
    curl -s -X POST -H 'Content-Type: application/json' -d '{}' http://localhost:22020/disarm    # refuse moves
    curl -s -X POST -H 'Content-Type: application/json' -d '{}' http://localhost:22020/estop     # latch
    curl -s -X POST -H 'Content-Type: application/json' -d '{}' http://localhost:22020/estop/clear   # release; does not arm
    ```

    Expected from `/safety` (fields from `real/api.py`):

    ```
    {"armed": false, "estopped": false, "stale": false, "stops": 0, "link": "ok", "step_limit_rad": 3.2, "step_limit_m": 0.5,
     "max_speed_rad_s": 0.5, "max_speed_m_s": 0.05, "stale_after_s": 1.0, "state_age_s": ..., "message": "..."}
    ```

=== "Real code"

    ```python linenums="23" title="aiworker_robot/skills/robot_safety.py, lines 23-31 (the operator-only arm)"
    --8<-- "aiworker_robot/skills/robot_safety.py:23:31"
    ```

    ```python linenums="155" title="aiworker_robot/real/api.py, lines 155-168 (when Arm is refused)"
    --8<-- "aiworker_robot/real/api.py:155:168"
    ```

    ```python linenums="198" title="aiworker_robot/real/api.py, lines 198-217 (software E-stop and its release)"
    --8<-- "aiworker_robot/real/api.py:198:217"
    ```

## 6. Limits of the motion service

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** The service clips, times and watches every move.

    `make run` starts the service with these numbers (**Real code** tab):

    | Limit | Value with `make run` | Code default without the flags |
    |---|---|---|
    | Largest joint change per command | 3.2 rad | 0.1 rad |
    | Largest lift change per command | 0.5 m | 0.02 m |
    | Joint speed | 0.5 rad/s | 0.3 rad/s |
    | Lift speed | 0.05 m/s | 0.03 m/s |
    | Joint state too old: disarm | 1.0 s | 1.0 s |

    !!! warning "One button press can be a large move"
        With 3.2 rad per command, a far target is **one** continuous move. Check where it goes before you press. A step limit does
        not protect you from a long path through a table or a person.

    | Variable | Changes |
    |---|---|
    | `REAL_SPEED_RAD_S` | joint speed (default 0.5) |
    | `REAL_SPEED_M_S` | lift speed (default 0.05) |

    These two variables reach the service in `host` mode only (`REAL_SPEED_RAD_S=0.2 make run`): `mk/real.mk` does **not** pass them into a
    container. In the `container` and `robot` modes, go slower for first moves by lowering `max_velocity` in `profile/ffw_sg2.yaml`
    (tightening is safe), or add `speed=0.5` to a single skill call.

    ### The rules

    | Rule | Behaviour |
    |---|---|
    | Position limits | from the robot model; a target outside is refused, nothing is sent |
    | Step clip | a larger change is cut with its direction kept and reported as **not** done |
    | Speed | the move time comes from the speed limit, at least 0.5 s |
    | Watchdog | old or non-numeric joint state, or controllers gone: disarm and cancel. Nothing re-arms by itself |
    | Busy | a second command for a moving controller is refused |
    | Timeout | a move longer than 2 x planned time + 5 s is cancelled |
    | Result | judged on the **measured** joints, not on the controller's "succeeded" |

    The controllers the service commands, and no others, are in the **Config** tab.

    | Base limit (`move_base`) | Value |
    |---|---|
    | Speed over ground / turn | 0.1 m/s, 0.2 rad/s |
    | One command | at most 5 s |
    | Lidar stop | something within 0.4 m in the direction of travel |
    | Command watchdog | 0.3 s |

    The base code was never run on the robot. The limits are our own choice, not measured.

=== "Real code"

    ```bash linenums="55" title="sim/scripts/run_real.sh, lines 55-56 (limits of the real run)"
    --8<-- "sim/scripts/run_real.sh:55:56"
    ```

    ```python linenums="15" title="aiworker_robot/real/safety.py, lines 15-32 (every safety number)"
    --8<-- "aiworker_robot/real/safety.py:15:32"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="9" title="aiworker_robot/real/controllers.yaml, lines 9-13"
    --8<-- "aiworker_robot/real/controllers.yaml:9:13"
    ```

## 7. Guards in the skills

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** Each skill checks its input before it moves.

    A **skill** is one named action (`movej`, `moveh`, `pick` ...).

    | Skill | Guard |
    |---|---|
    | all motion skills | unknown parameter refused; over a limit: refused; Stop cancels |
    | `init_arm` | refused while a gripper holds something; raises a low lift first |
    | `move_base` | at most 1 m and 90 degrees per call |
    | `vla_bin` (trained policy) | start pose check, speed limit, jump stop, 70 s cap |

    !!! danger "`vla_bin` does not use the service's speed cap or step limit"
        It publishes to the arm controllers itself. It still needs the service armed, fresh and not stopped. It applies its own limits (**Real code** tab).

    `vla_bin` moves both arms **by default**. Try `execute=False` first. Turn the leader follow off: nothing may publish on the same topics.

=== "Real code"

    ```python linenums="48" title="aiworker_robot/skills/vla_bin.py, lines 48-50 (its own limits)"
    --8<-- "aiworker_robot/skills/vla_bin.py:48:50"
    ```

## 8. What goes around the motion service

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** Some paths reach the controllers without our Disarm and STOP.

    | Path | Does Disarm / STOP act on it? |
    |---|---|
    | Dashboard motion buttons and skills | yes |
    | `vla_bin` | yes (it reads the safety state every 0.25 s) |
    | Pedal follow (`robot_teleop`) | only after the dashboard served a `/teleop` request (code, not tried) |
    | Your own `JointTrajectory` connection with `guard: joint_trajectory` | refuses new points when disarmed; a sent point is not cancelled |
    | ROBOTIS leader follow | **no** |
    | ROBOTIS Cyclo Manager `Jog`, Physical AI Manager, Mobile Teleop, Nav2 | **no** |

=== "Real code"

    ```python linenums="315" title="aiworker_robot/skills/_vla_io.py, lines 315-326 (vla_bin asks the service)"
    --8<-- "aiworker_robot/skills/_vla_io.py:315:326"
    ```

## 9. Practise with no robot

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** A robot in memory lets you try Arm and E-stop.

    The motion service can run on a robot in memory (`--link fake`). Not run from this page. Use a Python that can import `robot_body`:

    ```bash
    cd <workdir>/aiworker_robot
    PYTHONPATH=.:../robot_body python3 -m aiworker_robot.real --link fake --port 19010 --latch-dir <a-temp-folder>
    ```

    In a second terminal, run the `curl` lines of section 5 on port 19010.

    | Try | Expected |
    |---|---|
    | `/safety` | `"armed": false` |
    | `POST /arm` | `"success": true`, "armed: commands are accepted ..." |
    | `POST /estop`, then `POST /arm` | refused: "the emergency stop is latched" |
    | `POST /estop/clear`, then `/safety` | `estopped` false, `armed` still false |

=== "Real code"

    ```python linenums="123" title="aiworker_robot/real/__main__.py, lines 123-131 (choose the link)"
    --8<-- "aiworker_robot/real/__main__.py:123:131"
    ```

## 10. When something goes wrong

<!-- no-code: a symptom table -->

| Symptom | First action | Then |
|---|---|---|
| Unexpected motion | **hardware stop** | find who is publishing: `ros2 topic hz` on the command topics |
| Dashboard frozen or API gone | **hardware stop** if moving | `curl` `stop` and `disarm` on port 22020 ([above](#if-the-api-dies-or-hangs)) |
| `refused: the emergency stop is latched` | find why it was pressed | clear, then Arm |
| Arm refused, "stale" or link down | check the robot bring-up and the network | |
| `rejected`, "disarmed" | press Arm if the area is clear | |
| "step limited ..." | the target was farther than one step | check the path, press again |
| `busy` | a move still runs | wait, or STOP |

Next: [First power-on](first-power-on.md).

## Sources and status

<!-- no-code: sources list -->

| Item | Status |
|---|---|
| Files read | `aiworker_robot/real/{api.py,safety.py,controllers.yaml,__main__.py}`, `aiworker_robot/skills/{robot_safety.py,vla_bin.py,_vla_io.py}`, `aiworker_robot/configs/adapter.py`, `sim/scripts/run_real.sh`; `robot_teleop` and the ROBOTIS documentation (vendor, not checked) |
| Not run | nothing was run on the robot; the hardware stops and the pedal follow are untested here |
