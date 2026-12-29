# Dashboard control and recording demonstrations

**Level: Use.** For the person who drives the robot or records data. Do [setup](setup.md) first.

**In one sentence:** drive the SG2 from a web page, run a trained policy, write a skill, and record training data.

Do [setup](setup.md) first. You need the sibling folders, `make install` and a running sim.

!!! warning "These steps can move the real robot"
    `vla_bin` moves both arms by default. Someone stands by with a way to cut power.
    **Not run:** the commands on this page were not run while writing it. The one exception is the new-skill example in section 5 (its unit test, on a copy of the code).

| Word | Meaning |
|---|---|
| Dashboard | the web page `robotapp`; it sends commands to the robot's API |
| API | the `robot_agent` server of one robot (21021 sim, 21020 real) |
| Location | a named set of connections and settings, kept by the API |
| AI card | where a model server lives, and which model it serves |
| Skill | one thing the robot can do, typed as `name::parameters` |
| Policy | a trained model that turns camera images into joint targets |
| Episode | one recorded attempt at a task, from Record to Stop |

## 1. Start the dashboard

**Why:** it is the easiest way to see cameras, press **Arm** and run skills.

| Need | Value |
|---|---|
| Node.js | 18.17 or newer; `make run` makes a conda environment `rapp` with Node 20 |
| conda | for that environment. Install [Miniforge](https://github.com/conda-forge/miniforge), or use your own Node with `USE_CURRENT=1` |
| Port | 3007 (`PORT=`) |

```bash
# terminal 1: the robot side
cd ~/workdir/aiworker_robot
make run SIM=mujoco
# terminal 2: the web page
cd ~/workdir/robotapp
make run                 # stays in the foreground; Ctrl+C stops it
```

**You should see** (from an earlier run):

```text
 ▲ Next.js 14.2.35
 - Local:        http://localhost:3007
 ✓ Ready in 985ms
```

**Check:** open `http://localhost:3007`. In another terminal, `make status` in `robotapp` shows the pid and `HTTP 200`.

| Symptom | Cause | Fix |
|---|---|---|
| `frontend/node_modules missing` | install was off | `make install` |
| no conda | not installed | install Miniforge, or `make run USE_CURRENT=1` |
| port 3007 busy | another program | `make run PORT=3008`, then trust it (below) |
| page loads, commands refused | the dashboard's address is not trusted | in `aiworker_robot`: `make api-list`, then `make api-add URL=http://<host>:3007` |

A dashboard on **another PC** also needs the API on the network: `make api-set HOST=0.0.0.0`. Do this only on a private network.

![The three camera views of one demo, people blurred](img/exp-photo-cameras.jpg)

*The three views the policy gets, from one demo of 12-23 (people are blurred).*

<!-- no-code: the dashboard is the sibling repository robotapp -->

## 2. Add the robot, and understand locations

=== "Idea"

    **Why:** the page is empty until it knows an API address.

    | Step | Do | You should see |
    |---|---|---|
    | 1 | Left column **Connections**, button **＋** (**Add a robot**) | a small form |
    | 2 | Name: `sg2-sim`; address: `http://localhost:21021`; save | the name in the robot drop-down |
    | 3 | Select it | connections turn up, camera tiles show the sim |
    | 4 | For the real robot add `sg2-real` with port `21020` | - |

    The robot list is stored in your browser only.

    A **location** is different. It lives on the robot side, under `aiworker_robot/configs/locations/`. The API picks it at start. You normally add nothing.

    | Location | For | Connections |
    |---|---|---|
    | real-robot location | the real SG2 | 3 cameras, wrist depth, joint states, odometry, lidar, 2 guarded arm publishers |
    | `sg2_sim` | SG2 in MuJoCo | the same read list, plus `overview` and `map` |
    | `aiworker_sim` | BG2 in MuJoCo | no odometry, lidar or map |

    The **＋** next to the location drop-down makes a new one, for example for a second lab table. **✎** renames, **🗑** deletes.

    All shipped connections come from one data file, `configs/site_connections.yaml`. The only writers to the real robot are two guarded arm publishers (Config tab).


    Guard `vla_arm`: a command is refused when the robot is disarmed or e-stopped, or on a big jump.

    **Check:** press **Ping all connections now** in the Connections column.

    | Symptom | Cause | Fix |
    |---|---|---|
    | robot shows an error, with **Edit / Remove** | wrong address, or API not running | `make status SIM=mujoco` |
    | no camera picture | scene server down | `make logs SIM=mujoco` |

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    The data file has one reader:

    ```python linenums="47" title="aiworker_robot/aiworker_robot/site_connections.py, lines 47-54 (entries_for)"
    --8<-- "aiworker_robot/site_connections.py:47:54"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="88" title="aiworker_robot/aiworker_robot/configs/site_connections.yaml, lines 88-100 (guarded publishers)"
    --8<-- "aiworker_robot/configs/site_connections.yaml:88:100"
    ```

## 3. Move the robot from the buttons

=== "Idea"

    **Why:** learn **Arm** and **STOP** in the sim before you need them.

    | Group | Buttons | Note |
    |---|---|---|
    | Ready | Disarm, STOP, Safety status, Arm, init, pick ready, work ready | safety buttons come first |
    | Head, Lift, Arm L, Arm R, Grip | small relative moves | need Arm |
    | Base | 0.1 m steps, 15 degree turns | need Arm; never tried on the real base |
    | Task (sim only) | find, pick, place | the real robot has no head depth for this |

    1. Press **Arm**. Expected: the status says armed.
    2. Press head **down**. The sim robot looks down.
    3. Press **STOP**, then **Disarm**. A new move is refused.

    A long move runs as several small steps. If it ends `in progress`, press the button again.

    To type a command instead, write it in the agent panel: `lift_state::` or `lift::-0.2`.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    The safety buttons run these skills:

    ```python linenums="23" title="aiworker_robot/aiworker_robot/skills/robot_safety.py, lines 23-43 (arm, disarm, stop)"
    --8<-- "aiworker_robot/skills/robot_safety.py:23:43"
    ```

=== "Config"

    Read, not run.

    ```json linenums="1" title="aiworker_robot/aiworker_robot/configs/common/buttons.json, lines 1-19 (the safety buttons)"
    --8<-- "aiworker_robot/configs/common/buttons.json:1:19"
    ```

## 4. AI cards: where the models live

=== "Idea"

    **Why:** `find`, the planner and `vla_bin` call model servers. A card says where.

    | Card | Used by | Common default |
    |---|---|---|
    | `vlm` | planner | ollama, port 11434, `qwen3-vl:8b-instruct` |
    | `stt` | voice input | port 8000 |
    | `detector` | `find`, `pick` | port 11435, `grounded-sam` |
    | `vla` (old name `vla_bin`) | `vla_bin`, `vla_bin_mix` | port 11450, model `sg2-bin` |

    The defaults are on the same PC as the API (`localhost`). This robot changes none of them (`AI_CARDS = {}` in `configs/tasks.py`).

    | Step | Do | Check |
    |---|---|---|
    | 1 | Connections column, AI cards section, open a card | its server lines |
    | 2 | Set the address and the model name, save | - |
    | 3 | Add a second line as a fallback (optional) | lines are tried in order |
    | 4 | Press the **warm up** button (flame) | green = main server works, amber = a fallback, red = none |

    You only need the cards you use. Buttons of section 3 need none.

    ### 4.1 A policy server (for `vla_bin`)

    **Why:** the policy runs outside the robot software, in `vlaserve`.

    !!! note "You need your own checkpoint"
        The names `sg2-bin...` are aliases on the PC this was built on. The trained weights are not part of any repository. Train your own ([training](../50-train/data.md)) and add an alias.

    ```bash
    conda create -n vlaserve python=3.12 && conda activate vlaserve
    # install the torch build that matches your CUDA driver first (see pytorch.org), then:
    cd ~/workdir/vlaserve && pip install -e '.[server]'
    mkdir -p ~/.config/vlaserve && nano ~/.config/vlaserve/models.yaml
    ```

    ```yaml
    models:        # same layout as vlaserve/data/models.yaml
      sg2-bin:
        source: <path to your checkpoint>/pretrained_model
        description: my SG2 bin policy
    ```

    ```bash
    vlaserve serve sg2-bin --port 11450      # first load takes a few minutes; about 10 GB of GPU memory for pi0.5
    curl -s http://localhost:11450/health
    ```

    Server details: [vlaserve](https://mtbui2010.github.io/robot_agent/55-ai-serve/vlaserve/). These install lines were not run here. `vla_bin` also expects a robot profile for the alias; see the vlaserve docs (not verified).

    | Symptom | Cause | Fix |
    |---|---|---|
    | `the served policy has action_dim ..., this robot needs 16` | wrong model behind the card | serve a 16-D SG2 policy |
    | connection refused | server not running, or wrong card address | `curl .../health` |
    | out of GPU memory | another job holds the GPU | stop it, or serve on another PC and change the card |

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```python linenums="17" title="aiworker_robot/aiworker_robot/configs/tasks.py, lines 17-20 (AI_CARDS)"
    --8<-- "aiworker_robot/configs/tasks.py:17:20"
    ```

## 5. Write a new skill from zero

=== "Idea"

    **Why:** this is how you add a behaviour. The example reads one joint, so it cannot hurt anything.

    ![Steps to add a skill](img/exp-ui-skill.svg)

    *Teal: the only new logic. The rest is one line each.*

    ![How a skill reaches the dashboard](img/exp-ui-add.svg)

    *Teal: the file that names every skill.*

    | File (in `aiworker_robot/`) | Says |
    |---|---|
    | `skills/<name>.py` | the code |
    | `configs/skills_config.py` | skill name, module, function |
    | `configs/manifest.yaml` | what a planner may use (optional) |
    | `configs/common/buttons.json`, `button_groups.json` | dashboard buttons |

    !!! tip "Shortcut: start from a generated skill"
        Both commands write the file and its line in `skills_config.py`, in any robot repo. Restart the agent afterwards.

        ```bash
        make skill-generic NAME=wave                 # fake picture and log; runs with no hardware
        make skill-ai NAME=see_cup CARD=detector     # picture to a vision AI card; fails clearly without the card
        ```

        `skill-ai` uses the camera `head_rgb` when it is registered in Connections, else a fake picture. `FILE=<name>` puts
        the skill in another file. The steps below write one by hand.

    ### Step 1: the function

    Create `aiworker_robot/aiworker_robot/skills/elbow.py`:

    ```python
    """Elbow skill: the angle of joint 4 of one arm, degrees. Read only: nothing moves."""
    import math

    from ._common import answer, arm_name, joint_positions, skill
    from ._motion_client import motion


    @skill
    def elbow_state(node=None, inputs='left'):
        """inputs = left or right."""
        arm = arm_name(inputs)  # refuses anything but left / right
        joint = 'arm_%s_joint4' % arm[0]
        degrees = round(math.degrees(joint_positions(motion(node), [joint])[joint]), 1)
        return answer(True, '%s elbow at %.1f deg' % (arm, degrees), angle=degrees)
    ```

    | Rule | Why |
    |---|---|
    | `node=None` comes first | robot_agent calls `func(node=node, **parameters)` |
    | `@skill` | a bad parameter or a bug becomes a failed result, never a crash |
    | text after `::` arrives as `inputs` | so name the main parameter `inputs` |
    | talk to the robot through `motion(node)` | every move then passes the safety layer |
    | return `isdone` and `msg` (`answer` does it) | the dashboard shows them |

    ### Step 2: the test

    Create `aiworker_robot/tests/test_elbow_skill.py`. It uses a fake robot, so it needs no sim.

    ```python
    """elbow_state reads one joint and moves nothing."""
    import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
    import unittest

    from fake_motion_server import FakeMotionTest

    from aiworker_robot.skills.elbow import elbow_state


    class Elbow(FakeMotionTest):
        def test_reads_the_left_elbow(self):
            self.robot.joints['arm_l_joint4'] = -1.5708
            out = elbow_state(None)
            self.assertTrue(out['isdone'], out)
            self.assertEqual(out['angle'], -90.0)

        def test_an_unknown_arm_is_a_failure(self):
            out = elbow_state(None, inputs='both')
            self.assertFalse(out['isdone'])
            self.assertIn('both', out['msg'])
    ```

    ```bash
    cd ~/workdir/aiworker_robot
    PYTHONPATH=$PWD:$PWD/tests:$PWD/../robot_body python3 -B -m unittest test_elbow_skill
    ```

    **You should see** (from the run on a copy of the code):

    ```text
    Ran 2 tests in 1.006s

    OK
    ```

    ### Step 3: register it

    Add one line to `SKILL_CONFIGS` in `configs/skills_config.py`:

    ```python
        'elbow_state': ('aiworker_robot.skills.elbow', 'elbow_state'),  # read only: one elbow angle
    ```


    !!! note "An existing test pins the skill list"
        `tests/test_manipulation_pack.py` compares the table with a fixed set. A new name belongs in that set. In this project an existing test is changed only after asking.

    ### Step 4: run it in the sim

    ```bash
    make terminate-mujoco && make run SIM=mujoco
    curl -s -X POST http://localhost:21021/skill/elbow_state -H 'Content-Type: application/json' -d '{"inputs": "right"}'
    ```

    At start the API adds skills that are in the table but not yet in `configs/common/skills.json`. A running API can also use `POST /skills/reload`.

    **Check:** Expected: a JSON answer with `"isdone": true` and an `angle`. In the dashboard, type `elbow_state::right`.

    ### Step 5: a button, and the planner (both optional)

    - Button: in the dashboard's button row, turn on edit mode, add a button with plan `elbow_state::left`. It is saved in `configs/common/buttons.json`.
    - Planner: add an entry to `configs/manifest.yaml`. Copy the shape of a read-only skill:

    ```yaml
      - name: elbow_state
        action: ElbowState
        description: "Read the elbow angle of one arm in degrees. Moves nothing."
        params: {type: object, properties: {inputs: {type: string, default: left, description: "left or right"}}, required: []}
        pre: []
        hold: []
        effects: []
        verify: []
        interruptible: true
        errors: [hw_fault, software]
        version: "1.0"
    ```

    Leave the manifest alone if only a person should run the skill. `vla_bin`, `vla_review` and `robot_arm` are in no manifest.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `Skill "elbow_state" not registered` | table line missing, or API not restarted | step 3, then restart |
    | `bad parameters for elbow_state` | a parameter the function does not take | fix the plan or the signature |
    | `software error: ...` | a bug; the message holds the exception | fix the code, run the test |
    | import error in `GET /skills/status` | wrong module or function name | fix the tuple |

    General recipe: [add a skill](https://mtbui2010.github.io/robot_agent/70-how-to/add-a-skill/), [add a robot](https://mtbui2010.github.io/robot_agent/70-how-to/add-a-robot/).

=== "Real code"

    The helpers the new skill uses:

    ```python linenums="35" title="aiworker_robot/aiworker_robot/skills/_common.py, lines 35-49 (arm_name, joint_positions)"
    --8<-- "aiworker_robot/skills/_common.py:35:49"
    ```

    The one skill table:

    ```python linenums="31" title="aiworker_robot/aiworker_robot/configs/skills_config.py, lines 31-38 (one table)"
    --8<-- "aiworker_robot/configs/skills_config.py:31:38"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="36" title="aiworker_robot/aiworker_robot/configs/manifest.yaml, lines 36-46 (a read-only entry)"
    --8<-- "aiworker_robot/configs/manifest.yaml:36:46"
    ```

## 6. The `vla_bin` skill

=== "Idea"

    **Why:** it runs a trained policy on both arms, with checks between the policy and the robot.

    ![One tick of vla_bin](img/exp-ui-vla.svg)

    *Teal: the client, where the safety checks are.*

    Start with a **dry run**: it reads and asks the policy, and sends nothing.

    | Type this | Does |
    |---|---|
    | `vla_bin::inputs="bin the green bottle", execute=False` | dry run |
    | `vla_bin::bin the green bottle` | **moves both arms** |
    | `..., seconds=20` | cap (default 70 s, at most 120 s) |
    | `..., steps=15` | use only the first 15 actions of each chunk |
    | `..., smooth=0.3` | stronger damping of arm targets (default 0.5) |
    | `..., to_train=True` | also records an episode (section 9) |
    | `..., hold_right=True` | right arm waits high until the left grasp |

    The prompt must be the one the policy was trained on: `bin the green bottle` or `bin the bottle`. The alias `sg2-bin` on the build PC was trained on `bin the bottle`, while the skill's default prompt is the green one. Check your model.





    !!! danger "This path skips the motion service's speed cap"
        Commands go straight to the arm controller topics at 15 Hz. What stays: armed and not stopped, joint limits,
        the skill's speed limit and jump stop, the agent's Stop, the hardware E-STOP. The leader follow must be **off**.

    `vla_bin_mix` is the same run with two policies on one server, switched by phase:

    | Phase | Ends when | Policy |
    |---|---|---|
    | start | left hand 10 cm from its start | absolute |
    | grasp | left gripper closes | relative |
    | carry | right hand 10 cm from where it was | absolute |
    | handover | right gripper closes | relative |
    | after | end of run | absolute |

    | Symptom | Cause | Fix |
    |---|---|---|
    | refused: start pose | arms not within 0.15 rad of a training start | go to the start pose (`any_start=True` overrides) |
    | refused: prompt | not a trained prompt | use one of the two |
    | `vla_bin needs ROS 2 (rclpy)` | run outside the real robot's software | it is real robot only |
    | `time limit reached, not confirmed done` | the run hit the cap | expected on a slow run; `require_done=False` reports success |
    | run stops on a silent camera | no frame for over 1 s | check camera connections |

    ??? note "Details: what is measured"
        - 2026-12-16, offline, 3 **training** episodes (12 frames): mean error 0.050 rad over the chunk, 0.086 for "hold still"; about 195 ms per chunk. This shows the serving path works, not that the policy bins a bottle.
        - Real-robot outcome labels of 2026-12-28 were assigned by an AI agent looking at images, not by a person.

=== "Real code"

    ```python linenums="40" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 40-56 (limits)"
    --8<-- "aiworker_robot/skills/vla_bin.py:40:56"
    ```

    ```python linenums="118" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 118-125 (limit_action)"
    --8<-- "aiworker_robot/skills/vla_bin.py:118:125"
    ```

    ```python linenums="200" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 200-204 (server)"
    --8<-- "aiworker_robot/skills/vla_bin.py:200:204"
    ```

    ```python linenums="328" title="aiworker_robot/aiworker_robot/skills/_vla_io.py, lines 328-338 (send)"
    --8<-- "aiworker_robot/skills/_vla_io.py:328:338"
    ```

## 7. Record demonstrations

=== "Idea"

    **Why:** a policy learns from a person doing the task.

    ![From a demo to a dataset](img/exp-ui-record.svg)

    *Teal: the raw episode. Nothing later changes it.*

    **Leader**: arms a person wears; their angles are the **action**. **Follower**: the robot's arms; their measured angles are the **state**.

    !!! danger "Follow mode moves the robot"
        The follower copies the leader. Clear the space, keep a way to cut power, never squeeze both leader triggers
        while our follow node is on (that starts ROBOTIS' own follow too). The SG2 recorder path is marked "not run" in several repository docs.

    | Hardware | Note |
    |---|---|
    | ROBOTIS wearable leader, USB into the robot PC | wearing and zeroing: follow the leader's manual and the [ROBOTIS docs](https://docs.robotis.com/) (not checked here) |
    | 3 cameras of the robot | head ZED Mini, two wrist RealSense D405 |
    | a USB foot pedal | holds the follow on; the one used here reports USB id `2704:2018` |
    | a second person | recommended |

    ### 7.1 Start everything

    ```bash
    # 1. on the robot: follower AND leader (ROBOTIS launch)
    ros2 launch ffw_bringup ffw_sg2_ai.launch.py          # leader starts 30 s later

    # 2. on the PC: robot API
    cd ~/workdir/aiworker_robot && make run

    # 3. on the PC: the recorder, inside aiworker_jazzy
    cd ~/workdir/robot_teleop
    export ROS_EXTRA_ENV="export RMW_IMPLEMENTATION=rmw_zenoh_cpp ZENOH_CONFIG_OVERRIDE='transport/shared_memory/enabled=false;mode=\"client\";connect/endpoints=[\"tcp/<robot-ip>:7447\"]'"
    make run DEVICE=leader
    make status

    # 4. on the PC: the dashboard
    cd ~/workdir/robotapp && make run
    ```

    **You should see:** Expected from step 3: `recorder: running`. It only records when you press Record.

    **Check** the leader topics, inside the container (environment as in [setup 12.4](setup.md)):

    ```bash
    ros2 topic hz /leader/joint_trajectory_command_broadcaster_left/joint_trajectory
    ```

    No data usually means a loose leader USB cable or teleop off.

    ### 7.2 Pedal and follow node

    **Why:** the recorder is configured to switch the leader follow on at Record (`teleop: leader_follow`). Without the follow node, Record is refused.

    Make the pedal invisible to the desktop (this file is for the pedal id above; change it for yours):

    ```bash
    sudo tee /etc/udev/hwdb.d/90-foot-pedal.hwdb >/dev/null <<'EOF'
    evdev:input:b0003v2704p2018*
     KEYBOARD_KEY_7003a=macro1
    EOF
    sudo systemd-hwdb update && sudo udevadm trigger
    sudo usermod -aG input $USER       # log out and in again
    ```

    Create `<workdir>/robot_teleop_local.yaml`:

    ```yaml
    schema_version: 1
    pedal:
      ros__parameters:
        device: 'fifo:/workdir/pedal.fifo'
        key: KEY_MACRO1
    ```

    ```bash
    cd ~/workdir/robot_teleop
    make leader-audit          # read only: leader pose against follower; wants OK
    make pedal-run HEADLIFT=ui # starts bridge, pedal source, follow node; nothing moves yet
    make pedal-status
    ```

    `HEADLIFT=ui` switches the leader joystick off, so the dashboard moves head and lift.

    !!! warning "Robot address is written in two scripts"
        `scripts/pedal_follow.sh` has the router address of the build robot **fixed in the file** (`ZENOH=`), and `scripts/teleop.sh` has it as a default. For another robot, edit the `ZENOH=` line. `ROBOT_IP=<robot-ip>` only changes the ping check.

    The pedal path without a pedal (dashboard-only follow modes) is not verified for recording.


    ### 7.3 Record one episode

    | Step | Do | You should see |
    |---|---|---|
    | 1 | Put the scene and the arms in the start pose (`ready_back`, lift -0.25 for the newest data) | - |
    | 2 | Press **Arm** (follow needs an armed robot) | armed |
    | 3 | In the dataset drop-down beside Record, **+ New**: `bin_green_bottle_<yymmdd>` | the new name selected |
    | 4 | Fill the fields: action `bin`, target object `green bottle`; press the star button for a sample sentence | a prompt such as `bin the green bottle` |
    | 5 | Optional: **Go to…** pose; start by countdown; stop after N seconds | - |
    | 6 | Press **● Record**, hold the pedal, do the task | a clock and frame counts |
    | 7 | Release the pedal; press **Success**, **Failure** or **Discard** | `saving…`, then `saved ep_NNNN (success, 0:39)` |

    Use one exact prompt for one task. The wording made from the fields changes between episodes; type only `action` and the object, and check the sentence.

    The dashboard learns what to record from the `RECORDER` group (Real code tab).


    | Symptom | Cause | Fix |
    |---|---|---|
    | Record greyed: recorder not running | step 3 missing | `make run DEVICE=leader`, `make logs` |
    | `teleop "leader_follow" is not running` | follow node missing | `make pedal-run` |
    | `the shared folder cannot be written` | data folder is read only | set `data_dir` to a writable folder in the machine file (`/nas/vla_train`) |
    | follow does nothing | no leader topic | check the leader USB cable first |
    | arms move late or creep | follow point time | a trial setting `leader_follow.point_time_s: 0.0` exists; not verified |
    | UI lift move does nothing | leader joystick publishes head and lift | `HEADLIFT=ui` |

    ??? note "Details: an older guide is partly out of date"
        `docs/real_data_pi05.md` names profile files `ffw_sg2_pi05*.yaml`. Today the profile is `profiles/robots/ffw_sg2.yaml`. It still explains fitting the leader and what to record.

=== "Real code"

    ```python linenums="143" title="aiworker_robot/aiworker_robot/configs/tasks.py, lines 143-148 (RECORDER)"
    --8<-- "aiworker_robot/configs/tasks.py:143:148"
    ```

    Leader streams of the recorder. Copied from the sibling repository `robot_teleop`, not embedded:

    ```yaml linenums="24" title="robot_teleop/profiles/robots/ffw_sg2.yaml, lines 24-27 (leader streams)"
        action_streams: ['action_leader_l=/leader/joint_trajectory_command_broadcaster_left/joint_trajectory',
                         'action_leader_r=/leader/joint_trajectory_command_broadcaster_right/joint_trajectory']
        raw_action_streams: ['raw_leader_l=/leader/joint_trajectory_command_broadcaster_left/raw_joint_trajectory',
                             'raw_leader_r=/leader/joint_trajectory_command_broadcaster_right/raw_joint_trajectory']
    ```

## 8. Check an episode

=== "Idea"

    **Why:** one bad episode teaches a bad habit.

    Data is in `<workdir>/aiworker_data/vla_train/<dataset>/raw/<day>/ep_NNNN/`.

    | Item | Content | Rate measured (one episode, 2026-12-23) |
    |---|---|---|
    | `meta.json` | prompt, label, joint names, cameras, events | - |
    | `streams.npz` `state` | 16 joints: left 7 + gripper, right 7 + gripper [rad] | 100 Hz |
    | `action_leader_l/r` | filtered leader target, 8 each | 45 Hz |
    | `raw_leader_l/r` | raw leader, gripper +0.3 | only while ROBOTIS teleop is on |
    | `body` | lift, head | 100 Hz |
    | `head/`, `wrist_l/`, `wrist_r/` | JPEG as received | 30 Hz |
    | `DONE` | written last | - |

    Every stream keeps its own rate. The writer works on a local disk, then copies and renames (Real code tab).


    Open the **Data** tab and click the episode:

    | Look at | Good | Bad |
    |---|---|---|
    | the three images, with the slider or **play** | task visible, hands in view | frozen or black image |
    | joint curves | smooth, gripper closes when it should | flat lines, jumps |
    | warnings and notes above the curves | none | read them |
    | length | like the others (training demos: 29-61 s) | far longer: a pause or a mistake |

    | Action | Stored as |
    |---|---|
    | Trim start / end, label, exclude, edit prompt | `edits/<day>/ep_NNNN.json` (never into `raw/`); **Reset** undoes |
    | **Auto-clean all** | a suggested trim of the idle ends |
    | Delete | moved to `trash/` |

    The same check in a terminal:

    ```bash
    cd ~/workdir/aiworker_robot
    D=../aiworker_data/vla_train/<dataset>/raw/<day>/ep_0001
    cat $D/meta.json; ls $D; ls $D/head | wc -l
    ```

    !!! warning "Camera hints in `meta.json` do not match the frames"
        They say head 1280x720, wrist 640x480, wrist rotation **270**. The stored JPEGs of the episode checked are **672x376** and **424x240**, and **90** is the right rotation (270 gives upside-down images).

    A **cleaned copy** of a dataset, with pauses shortened and bad episodes dropped:

    ```bash
    make bin-data-clean DATA=<dataset> REPORT=1    # report only, writes nothing
    make bin-data-clean DATA=<dataset>             # writes <dataset>_clean next to it
    ```

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    Copied from the sibling repository `robot_teleop`, not embedded:

    ```python linenums="105" title="robot_teleop/robot_teleop/recorder_core.py, lines 105-128 (finish)"
        def finish(self, label: str, extra=None, done: bool = True) -> Path:
            """Write meta + streams, copy to the shared root under a temporary name, rename it (atomic), mark it DONE. Returns the final folder.
            ``done=False`` leaves the DONE file out: whoever reviews the episode adds it, readers skip it until then."""
            end = time.time()
            arrays = {}
            for k, (ts, vs) in self._num.items():
                arrays[f'{k}_t'] = np.asarray(ts, dtype=np.float64)
                arrays[k] = np.asarray(vs, dtype=np.float64).reshape(len(vs), -1)
            for cam, (ts, st) in self._img_t.items():
                arrays[f'{cam}_t'] = np.asarray(ts, dtype=np.float64)
                arrays[f'{cam}_stamp'] = np.asarray(st, dtype=np.float64)
            np.savez(self.stage / 'streams.npz', **arrays)
            self.meta.update({'label': label, 'ended_at': round(end, 3), 'duration_s': round(end - self.t0, 3),
                              'counts': self.counts(), 'events': self._events, **(extra or {})})
            (self.stage / 'meta.json').write_text(json.dumps(self.meta, indent=1, ensure_ascii=False))
            tmp = self.tmp                                              # reserved when the episode started: copy into it, never remove it first
            shutil.copytree(self.stage, tmp, dirs_exist_ok=True)
            if done:
                (tmp / 'DONE').write_text(f'{time.time():.3f}\n')
            final = self.final_dir / self.name
            os.rename(tmp, final)
            shutil.rmtree(self.stage, ignore_errors=True)
            self.closed = True
            return final
    ```

## 9. Episodes from policy runs

=== "Idea"

    **Why:** good policy runs can be training data too. With `to_train=True` a run is saved in the same format.

    | Step | What happens |
    |---|---|
    | Run | sampled at 15 Hz: cameras, state, every command sent |
    | Save | in the background, about half a minute; no `DONE` yet |
    | Ask | dashboard: "Use last run for training?" |
    | **Yes** | writes `DONE`, `review=good`, `label=success` |
    | **No** | **deletes** the episode; cannot be undone |


    The buttons act on the **last** recorded episode only. `docs/vla_bin.md` calls `to_train` untested on the robot, but policy episodes of 2026-12-28 exist on disk.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```python linenums="301" title="aiworker_robot/aiworker_robot/skills/_vla_episode.py, lines 301-312 (apply the review)"
    --8<-- "aiworker_robot/skills/_vla_episode.py:301:312"
    ```

## 10. Export to LeRobot v3

=== "Idea"

    **Why:** training reads a LeRobot dataset, not the raw folders.

    Only episodes with `DONE`, an accepted label and no exclude are exported.


    **Step 1, in the Data tab.** Choose these values, type an export name, press **Export**.

    | Choose | For the SG2 | Why |
    |---|---|---|
    | `action` | **leader arms**, stream **filtered** | the default is `future state`, a one-arm choice |
    | `fps` | 15 | the training rate |
    | + failures | off | - |

    **You should see:** a green box with the manifest path, `exports/<name>.json`, and the next command.

    **Step 2, in a terminal** where LeRobot is installed (the training PC):

    ```bash
    cd ~/workdir/robot_teleop
    D=../aiworker_data/vla_train/<dataset>
    python tools/export_lerobot.py --data $D --manifest $D/exports/<name>.json --dry-run
    python tools/export_lerobot.py --data $D --manifest $D/exports/<name>.json \
        --rotate wrist_l=90 --rotate wrist_r=90 --name <name>_rot
    python tools/check_dataset.py $D/lerobot/<name>_rot --fps 15
    ```

    | Point | Detail |
    |---|---|
    | `--dry-run` | needs no LeRobot; writes only a report |
    | image size | set the sizes under `cameras` in the manifest before export; the build data uses head 848x480 |
    | stats | `check_dataset` must report `q01` / `q99` for state and action (pi0.5 needs them) |
    | LeRobot version | 0.6.1 was used for the SG2 training; `export_lerobot.py` names 0.4.x. Verify with your install |

    The policy must see live images prepared **exactly** like the export (Real code tab).


    | Symptom | Cause | Fix |
    |---|---|---|
    | `action leader needs episodes that recorded the leader streams` | an old or one-arm episode in the set | exclude it |
    | `... exists already: choose another --name` | the output name is taken | new `--name` |
    | wrist images upside down | rotation 270 from the hint | export with 90 |
    | `future_image_fraction` above 0 in the report | a camera started late | trim the start, or `align_start: true` in the manifest |

    Next: [the data and training pages](../50-train/data.md).

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    Which episodes export. Copied from the sibling repository `robot_agent`, not embedded:

    ```python linenums="390" title="robot_agent/robot_agent/core/episodes.py, lines 390-403 (which episodes export)"
        for r in list_episodes(raw_dir)['episodes']:
            if 'error' in r:
                continue
            e = r.get('edit') or {}
            label = e.get('label') or r.get('label')
            if e.get('exclude') or label not in labels:
                continue
            dur = r['summary']['duration_s']
            sug = r['summary'].get('trim_suggest') if auto_trim else None            # no trim saved: the idle start and end (nothing changes there) are cut anyway
            a = e.get('trim_start_s', sug[0] if sug else 0.0)
            b = e.get('trim_end_s', sug[1] if sug else dur)
            secs += b - a
            bodies.append((r['id'], _load(episode_dir(raw_dir, r['day'], r['episode']))[0]))
            eps.append({'id': r['id'], 'prompt': r['prompt'], 'label': label, 'robot_mode': r.get('robot_mode'), 'trim_start_s': a, 'trim_end_s': b})
    ```

    How live images are prepared:

    ```python linenums="54" title="aiworker_robot/aiworker_robot/skills/_vla_io.py, lines 54-64 (prepare_head, prepare_wrist)"
    --8<-- "aiworker_robot/skills/_vla_io.py:54:64"
    ```

## 11. What was recorded, and problems we met

Counted on disk on 2026-12-29 (episodes with `DONE`), with the cleaning result of 2026-12-28 (`docs/vla_bin.md`):

| Dataset | Episodes | Dropped by cleaning (right hand low / dip) |
|---|---|---|
| `bin_bottle_261215` | 40 | 0 / 1 |
| `bin_bottle_261216` | 60 | **35** / 0 (check this set before use) |
| `bin_bottle_261218` | 60 | 0 / 2 |
| `bin_green_bottle_261221` | 1 | 0 / 0 |
| `bin_green_bottle_261223` | 33 | 5 / 0 |
| policy runs, mix (2026-12-28) | 42 | - |

| Symptom | Found by | Cause and fix |
|---|---|---|
| Recorder `ready=false` | dashboard state | data folder on a read-only mount; moved (`ffba2df`), later to `aiworker_data/vla_train` |
| Leader stream started late in some 12-14/15 episodes | export check | trim moved, +0.05 s margin; exporter got `align_start` |
| Arms barely moved in the first policy run | real run | one service call per tick gave 1.6 commands/s; publish to controller topics (`d873e0a`) |
| Prompt did not reach the skill | - | robot_agent passes the text as `inputs`, not `prompt` (`2eb23f4`) |
| Run ended at 30 s, before the task | training episodes last 29-61 s | cap 70 s plus an early end (`2036235`) |
| Run stopped while the right hand opened | - | stillness rule now waits for the open gripper (`a8bfe26`) |
| Missed-grasp stop ended a good run | real run | a bottle held by its neck reads as empty; off by default (`de6e873`) |
| Arms jittered, run never "still" | 12-21 runs | `smooth`, default 0.5 |
| Save blocked the answer | - | background save (`3019e79`, `af73711`) |

??? note "Details: command lag in policy episodes"
    A copy of the policy episodes (`..._policy_lagfix`) has `command_shift_s: 0.25` in `meta.json`. In the demos the action leads the state by 0.6-0.87 s (measured 2026-12-14/15). See [the data](../50-train/data.md).

??? note "Details: places where docs and code disagree"
    - `docs/vla_bin.md` says `vla_bin` is not in `real_pack.py`; it is registered there (`VLA_SKILL_CONFIGS`).
    - It says the container mounts the parent folder read-only; `mk/container.mk` sets `BOX_WORKDIR_MODE ?= rw`.
    - ROBOTIS cameras are described as 15 fps; the 2026-12-23 episode checked has 30 Hz.

<!-- no-code: counts and history, not code -->

## Sources and status

<!-- no-code: sources list -->

`aiworker_robot`: `configs/`, `skills/`, `docs/vla_bin.md`, `docs/real_robot.md`, `git log`. `robot_teleop`: `Makefile`, `scripts/teleop.sh`, `scripts/pedal_follow.sh`, `profiles/`, `recorder_core.py`, `docs/raw_data.md`, `docs/leader_align.md`. `robot_agent`: `core/episodes.py`, `api/recorder.py`, `api/recordings.py`. `robotapp`: component sources (button names). `vlaserve`: `README.md`, `pyproject.toml`.
**Not verified:** the whole recording path from a fresh PC, the AI-card screen clicks, the `vlaserve` install, a real export with LeRobot.
