# First power-on

**Level: Use.** For a first-time operator. Read [Controls and safety](safety.md) first.

**In one sentence:** from a bare Ubuntu PC and an assembled FFW-SG2 to one small, safe arm motion from the dashboard.

!!! danger "Before anything"
    - Read [Controls and safety](safety.md).
    - Two people: one at the screen, one at the stop, watching the robot.
    - Clear the space around the robot. **Starting the robot software moves the robot.**

!!! note "How this page was written"
    **Nothing on this page was run while writing it**, except the `make` dry run of step 8. "Expected" means read from the code or a
    document, not seen. The real robot path of this software has little or no testing on hardware: go slowly.

![The order of work](img/hw-first-steps.svg)

*Do not skip the rehearsal. Orange: from here on the real robot can move.*

| Step | What | Robot needed | Time |
|---|---|---|---|
| 0 | Collect what you need | no | |
| 1-3 | Install on the lab PC | no | needs internet; not measured |
| 4-5 | Simulator and dashboard | no | |
| 6-7 | Power on, network, robot software | yes | |
| 8-9 | Our software, read only | yes | |
| 10-11 | Arm and move | yes | |

## Step 0. What you need

<!-- no-code: a shopping list -->

| Item | Note |
|---|---|
| PC with Ubuntu (24.04 is what the lab uses), internet for the install | room for the image (about 3 GB), the venvs (about 0.5 GB) and the robot model; more for datasets |
| `sudo` rights on that PC | |
| The assembled FFW-SG2, charged | |
| Its Remote E-STOP | |
| The serial number sticker on the robot's back | written `<serial-number>` below |
| A network cable or the robot's Wi-Fi | see [Computers](computers.md) |

| Charging (vendor) |
|---|
| The SG2 has two charge ports, one per battery. Use **a separate charger for each**. Never feed both from one charger. |

## Step 1. Install the tools on the lab PC

<!-- no-code: system packages and Docker, not from this repository -->

**Why:** everything else is built with `git`, `make` and Docker.

```bash
sudo apt update
sudo apt install -y git make curl python3 python3-yaml python3-numpy python3-pil openssh-client iputils-ping
```

Install Docker Engine and the Compose plugin with Docker's own guide: <https://docs.docker.com/engine/install/ubuntu/>. Then:

```bash
sudo usermod -aG docker "$USER"     # run docker without sudo; log out and in again
docker run --rm hello-world
docker compose version
```

Expected: `Hello from Docker!`, then a Compose version.

| If it fails | Cause | Fix |
|---|---|---|
| `permission denied ... docker.sock` | group not active yet | log out and in |
| `docker: 'compose' is not a docker command` | plugin missing | install `docker-compose-plugin` |

## Step 2. Get the code

<!-- no-code: only `git clone` -->

**Why:** the repositories must sit side by side in one folder.

```bash
mkdir -p ~/workdir && cd ~/workdir          # this folder is <workdir>
for repo in aiworker_robot robot_body robot_agent embodiplan robot_teleop robotapp; do
  git clone "https://github.com/mtbui2010/$repo.git"
done
ls
```

| Repository | Needed for |
|---|---|
| `aiworker_robot` | robot profile, skills, `Makefile` |
| `robot_body` | `run / status / logs`, ports, container files |
| `robot_agent` | the API behind the dashboard |
| `embodiplan` | planners |
| `robot_teleop` | recording and leader follow |
| `robotapp` | the dashboard |

Check: `ls` shows six folders.

| If it fails | Cause | Fix |
|---|---|---|
| `Repository not found` | you have no access to it | ask the repository owner for access |
| Behaviour differs from these pages | the pushed branch is older than these docs | ask the owner which commit to use |

## Step 3. Test and build

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** find a broken setup before a robot is involved.

    ```bash
    cd ~/workdir/aiworker_robot
    make help
    make test
    ```

    Expected: `make help` prints the targets, starting with `make run|status|logs = the REAL robot FFW-SG2 ...`. `make test` ends with `OK`
    (some tests may be skipped). No Docker and no ROS are needed.

    ```bash
    make install ROS_DISTRO=jazzy               # image aiworker:jazzy, container aiworker_jazzy, aiworker_venv
    make install SIM=mujoco ROS_DISTRO=jazzy    # adds mujoco_venv
    make check-deps SIM=mujoco ROS_DISTRO=jazzy # lists what is missing; changes nothing
    ```

    !!! warning "Always write `ROS_DISTRO=jazzy` here"
        The real robot is ROS 2 **Jazzy**. `install`, `container-up` and the sim targets default to **humble**. Only
        `make run|status|logs` without `SIM=` picks jazzy by itself.

    Check:

    ```bash
    docker ps --format '{{.Names}}'                                           # aiworker_jazzy
    docker exec aiworker_jazzy ls /opt/ros/jazzy/lib/librmw_zenoh_cpp.so     # the middleware the robot uses
    ```

    | If it fails | Cause | Fix |
    |---|---|---|
    | `mk/robot.mk not found in ROBOT_BODY_DIR=...` | `robot_body` is not beside the repo | clone it, or set `ROBOT_BODY_DIR` |
    | `No such file ... librmw_zenoh_cpp.so` | old image | `make install ROS_DISTRO=jazzy RECREATE=1` |
    | container "made with another configuration" | an older container | same, with `RECREATE=1` |

    `mujoco_venv` matters on the real robot too: straight-line moves need it.

=== "Real code"

    ```make linenums="100" title="Makefile, lines 100-103 (what make test runs)"
    --8<-- "Makefile:100:103"
    ```

## Step 4. Rehearse in the simulator

<!-- no-code: the commands are the whole step; see the Simulation pages -->

**Why:** the SG2 simulator runs the **same motion service**, with the same Arm, Disarm and STOP. Mistakes are free here.

```bash
make run SIM=mujoco ROBOT=ffw_sg2 ROS_DISTRO=jazzy
make status SIM=mujoco ROS_DISTRO=jazzy
curl -s http://localhost:21021/skills | head -c 200
```

Expected: the last line of `make run` is `RUNNING aiworker mujoco: API ..., scene ...`; `curl` prints JSON with skill names. The first
run downloads the robot model (needs internet).

| If it fails | Cause | Fix |
|---|---|---|
| `FAILED ...` | see the last lines | the full log is `run/last-run-mujoco.log` |
| a port is held | an old run | `make terminate-mujoco ROS_DISTRO=jazzy` |

Do not run a BG2 sim at the same time: they share ports.

## Step 5. Start the dashboard

<!-- no-code: the dashboard is the sibling repository robotapp -->

**Why:** the dashboard (`robotapp`) is a web page that talks to the robot API.

```bash
cd ~/workdir/robotapp
make run            # http://localhost:3007
```

It needs Node 18.17 or newer. `make run` creates a conda environment `rapp` with Node 20 if you have conda. Without conda,
install Node and use `make run USE_CURRENT=1`. Keep this terminal open.

In the browser: open `http://localhost:3007`, add a robot `http://localhost:21021`, select it.

| You should see (Expected) | Check |
|---|---|
| camera tiles of the simulated SG2 | the picture changes when the head moves |
| button groups `Ready`, `Head`, `Lift`, `Arm L`, `Arm R`, `Grip`, `Base` | |

Now practise the exact sequence of steps 10 and 11, then `Disarm`. Then stop the simulator:

```bash
cd ~/workdir/aiworker_robot
make terminate-mujoco ROS_DISTRO=jazzy
```

| If it fails | Fix |
|---|---|
| the robot shows as offline | `make status SIM=mujoco ROS_DISTRO=jazzy`; the address must be `http://localhost:21021` |
| camera tiles stay red | `make logs SIM=mujoco ROS_DISTRO=jazzy` |

## Step 6. Power on the robot and join its network

<!-- no-code: vendor power-on and network steps -->

The power steps are the vendor's ([Hardware Setup Guide](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/setup_hardware)).
They were not checked on this robot.

| # | Do | Check |
|---|---|---|
| 1 | Clear the space; Remote E-STOP in hand | |
| 2 | Turn the key switch to 2 o'clock | |
| 3 | Hold the power button 3 s | a beep, the head light comes on |
| 4 | Leave the E-STOP lock as it is for now | the motors are torque-off |

Join the network ([Computers, section 4](computers.md#4-network-ros-2-and-ports)), then:

```bash
ping -c 3 <robot-ip>
ssh robotis@ffw-<serial-number>.local       # or robotis@<robot-ip>
```

Check: replies, and a shell on the robot PC.

| If it fails | Cause | Fix |
|---|---|---|
| no beep | battery empty or key not turned | charge; check the key |
| no reply to `ping` | other network or subnet changed | vendor's [network page](https://docs.robotis.com/docs/systems/aiworker/support/troubleshooting/common/network_connection) |
| `.local` name not found | no mDNS | connect a monitor to the robot and read its address (vendor) |

Run the vendor's [Diagnostics Guide](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/diagnostics) once now. It checks motors and cameras
**before** the robot software runs.

## Step 7. Start the robot software

<!-- no-code: vendor software, not in this repository -->

**Why:** this starts the controllers that our software sends commands to.

!!! danger "The robot moves now"
    The controllers drive the joints to the start pose (all joints zero, about 5 s). Stand clear. Keep the stop in hand.

Press **A** on the Remote E-STOP (releases torque-off; a beep). Then, on the robot PC:

```bash
# terminal 1 on the robot PC: the Zenoh router (skip if one is already running)
docker exec -it ai_worker bash
ros2 run rmw_zenoh_cpp rmw_zenohd
```

```bash
# terminal 2 on the robot PC: the follower only, no leader
docker exec -it ai_worker bash
ros2 launch ffw_bringup ffw_sg2_follower_ai.launch.py
```

The vendor also offers this from Cyclo Manager in a browser ([Bringup Guide](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/bringup)).
Use one of the two, not both.

| Check | How | Expected |
|---|---|---|
| Joint states | in a third shell in `ai_worker`: `timeout -k 2 8 ros2 topic hz /joint_states` | a steady rate |
| Head lights | look | pulsing cyan when ready for commands (vendor, newer software; not checked here) |
| Robot still | look | no motion after the start pose is reached |

| If it fails | Cause | Fix |
|---|---|---|
| no `/joint_states` | router not running, or torque-off | start the router; press **A** |
| motor errors in the log | device fault | vendor's [troubleshooting](https://docs.robotis.com/docs/systems/aiworker/support/troubleshooting) |
| wrist camera missing | known vendor issue | vendor's "Wrist Cameras Are Not Available" page |

Stop the robot software later with Ctrl+C in terminal 2. What the joints do then is not verified: keep the area clear.

## Step 8. Look at the robot from the lab PC (read only)

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** prove the network and the ROS settings before our servers start.

    ```bash
    cd ~/workdir/aiworker_robot
    cat >> env.local.mk <<'EOF'
    REAL_ZENOH_ENDPOINT = tcp/<robot-ip>:7447
    API_HOST = 127.0.0.1
    EOF
    make container-up ROS_DISTRO=jazzy
    docker exec -e RMW_IMPLEMENTATION=rmw_zenoh_cpp -e ROS_DOMAIN_ID=30 \
      -e ZENOH_CONFIG_OVERRIDE='transport/shared_memory/enabled=true;mode="client";connect/endpoints=["tcp/<robot-ip>:7447"]' \
      aiworker_jazzy bash -c 'source /opt/ros/jazzy/setup.bash; timeout -k 2 15 ros2 topic list'
    ```

    Expected: a list that includes `/joint_states`.

    Then a dry run of our start command. It prints and starts nothing:

    ```bash
    make -n run DOCKER=echo
    ```

    Real output of that dry run (2026-12-29, robot address replaced; first line):

    ```
    echo "aiworker real: runner=container (container aiworker_jazzy exists (echo answers)); domain 30, rmw_zenoh_cpp, router tcp/<robot-ip>:7447"
    ```

    Check: the router is **your** `<robot-ip>`, the domain 30, the runner `container`.

    | If it fails | Cause | Fix |
    |---|---|---|
    | only `/rosout`, `/parameter_events` | not connected to the router | check the address, the router, and `ping` |
    | first line says `(ROS_DOMAIN_ID is set)` and the domain is not 30 | your shell exports another domain | `unset ROS_DOMAIN_ID` |
    | the command hangs | Zenoh tools can ignore the first signal | `timeout -k 2` is already there; press Ctrl+C |
    | wrong router printed | `env.local.mk` not read | run `make` from the repo folder |

=== "Real code"

    ```make linenums="24" title="mk/real.mk, lines 24-26 (profile, middleware, domain)"
    --8<-- "mk/real.mk:24:26"
    ```

    ```make linenums="51" title="mk/real.mk, lines 51-51 (the first line of run)"
    --8<-- "mk/real.mk:51:51"
    ```

## Step 9. Start our software (nothing moves)

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** this starts two processes: the motion service, **DISARMED**, then the API. `make run` sends no command to the robot and installs nothing.
    Each one connects to the robot's Zenoh router by itself. Ports 22020 and 21020 are their HTTP listeners.

    Do not start Physical AI Manager, Jog or the leader. Then:

    ```bash
    make run                # no SIM= means the REAL robot
    make status
    ```

    Expected, in order:

    ```
    aiworker real: runner=container (container aiworker_jazzy exists (docker answers)); domain 30, rmw_zenoh_cpp, router tcp/<robot-ip>:7447
    real motion service on :22020 (pid <n>)
    API on :21020 (pid <n>)
    RUNNING aiworker real: API http://127.0.0.1:21020, ...
    ```

    and from `make status`:

    ```
    safety: {"armed": false, "estopped": false, "stale": false, ..., "link": "ok", ...}
    API ok (port 21020)
    ```

    **Check all four:** `armed: false`, `estopped: false`, `stale: false`, `link: ok`.

    | If it fails | Cause | Fix |
    |---|---|---|
    | `container aiworker_jazzy is not running` | not started | `make container-up ROS_DISTRO=jazzy` |
    | `robot_body is too old: ...` | old `robot_body` | update `robot_body` |
    | `"stale": true` | no joint states arrive | redo step 8 |
    | `real motion service failed to start` | see the printed log | `make logs` |
    | `port ... is held by another process` | something else listens | find it before you stop it |

    In the dashboard, add a robot `http://localhost:21020` and select it. Then press **Safety status** and, in `Arm L`, **joints**.

    Check: the joint angles are near zero and match what you see on the robot. The camera tiles show live pictures.
    A red tile does not block the next steps, but you cannot watch through it.

=== "Real code"

    ```bash linenums="114" title="sim/scripts/run_real.sh, lines 114-120 (start the motion service)"
    --8<-- "sim/scripts/run_real.sh:114:120"
    ```

    ```bash linenums="148" title="sim/scripts/run_real.sh, lines 148-156 (start the API)"
    --8<-- "sim/scripts/run_real.sh:148:156"
    ```

## Step 10. Prove that Disarm refuses, then Arm

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** you test the refusal before you ever allow a move.

    | # | Do | Expected |
    |---|---|---|
    | 1 | while disarmed, type in the command box: `moveh::drz=5` | refused, the message says "disarmed"; **the head does not move** |
    | 2 | check: space clear, stop in hand, no other controller | |
    | 3 | press **Arm** | "armed: commands are accepted, one step of at most 3.2 rad / 0.5 m each" |

    If step 1 moves the head, press the hardware stop and do not continue.

    !!! danger "Once armed, a dead API disarms nothing"
        If the dashboard or API stops answering, use the hardware stop, then `stop` and `disarm` on port 22020
        ([Controls and safety](safety.md#if-the-api-dies-or-hangs)).

    | If Arm is refused | Fix |
    |---|---|
    | "the emergency stop is latched" | find why, clear it, then Arm |
    | "stale" or link down | check step 7 and step 8 |

=== "Real code"

    ```python linenums="440" title="aiworker_robot/real/api.py, lines 440-450 (refusal when stopped or disarmed)"
    --8<-- "aiworker_robot/real/api.py:440:450"
    ```

    ```python linenums="23" title="aiworker_robot/skills/robot_safety.py, lines 23-31 (the operator-only arm)"
    --8<-- "aiworker_robot/skills/robot_safety.py:23:31"
    ```

## Step 11. The first motions

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** the head is light and far from the table. It is the safest first joint. Then one elbow, 5 degrees.

    Type one line at a time. Watch the robot, not the screen.

    ```
    moveh::drz=5
    moveh::drz=-5
    ```

    Expected: the head turns about 5 degrees to the left and back. The left/right sign is not checked on the SG2.

    Only if that was right, test STOP (press **STOP**: it answers "stopped: the running goals are cancelled ..."), then move one arm joint.
    `dr3` adds degrees to the fourth joint of the arm (the elbow in the robot model):

    ```
    movej::arm="left", dr3=-5, speed=0.5
    movej::arm="left", dr3=5, speed=0.5
    ```

    | Word | Meaning |
    |---|---|
    | `dr3=-5` | add -5 degrees to joint 4; `dr0` is joint 1 |
    | `speed=0.5` | half of the joint's speed limit |

    Expected: the left arm bends a little and returns. The result says `movej left` succeeded, with the final angles.
    Check: `Arm L` -> **joints** shows joint 4 back near its start value (within about 1 degree).

    !!! warning
        As a first motion, do not press `init`, `pick ready`, `home`, `pre_ready` or `Ready Back`. A policy run later needs `Ready Back`
        ([Run on the robot](../50-train/real-robot.md)): only after the small moves work, with the space around both arms clear. They move both arms, the lift and the head over long paths that have not
        been run on the robot. No collision check exists.

    | If it fails | Cause | Fix |
    |---|---|---|
    | "target not reached", the joint did not move | another program publishes to that controller (often the leader joystick) | see [Controls and safety, section 3](safety.md#3-leader-arms-robotis) |
    | `rejected` / `unreachable` | past a joint limit | use a smaller value or the other sign |
    | `busy` | the previous move still runs | wait |
    | no motion, no error | torque-off | press **A** on the Remote E-STOP |

=== "Real code"

    ```python linenums="52" title="aiworker_robot/skills/arm.py, lines 52-64 (movej)"
    --8<-- "aiworker_robot/skills/arm.py:52:64"
    ```

## Step 12. Finish

<!-- no-code: the commands are the whole step -->

| # | Do | Check |
|---|---|---|
| 1 | press **Disarm** | `Safety status` says not armed |
| 2 | `make terminate 21020`, then `make terminate 22020` | `make status` says not running |
| 3 | Ctrl+C on the robot software (terminal 2, then the router) | |
| 4 | power the robot off as the vendor describes, then charge both batteries | |

`make terminate <port>` stops **any** process on that port, not only ours. The power-off procedure is **not verified** and is not in the pages used here.

Battery level, with the robot's ROS settings (vendor:
[Checking Battery State](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/in_depth_guide/checking_battery_state)):

```bash
ros2 topic echo /ai_worker/battery/left/state --once
ros2 topic echo /ai_worker/battery/right/state --once
```

Where to go next: [Dashboard and demos](../30-software/dashboard-and-demos.md), [Train a policy](../50-train/index.md).

## Sources and status

<!-- no-code: sources list -->

| Item | Status |
|---|---|
| Files read | `Makefile`, `mk/real.mk`, `sim/scripts/run_real.sh`, `aiworker_robot/real/api.py`, `aiworker_robot/skills/{robot_safety.py,arm.py}`; the ROBOTIS documentation (vendor, not checked) |
| Not run | everything except the `make` dry run of step 8 |
