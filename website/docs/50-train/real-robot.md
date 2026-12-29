# Run the policies on the real SG2

**Level: Use.** For the person who runs a policy at the robot. Read [set up](../30-software/setup.md) and the warning below first.

**In one sentence:** from a trained checkpoint to a safe first run, one step at a time.

The skill `vla_bin` reads the robot, asks a policy server, checks every action and moves both arms.

!!! danger "Real hardware"
    - Commands go straight to the arm controllers, **not** through the motion service's speed cap.
    - The arms must be armed, one person keeps a way to cut power in reach, and the leader follow node is off.
    - `execute` is **True by default**. Forgetting `execute=False` moves the robot.
    - Keep the robot network private.

!!! note "Not run for this page"
    No command here was run while writing it. Quoted output comes from logs of earlier runs; "Expected" comes from the code.

![Check files, serve, dry run, short run, full run](img/exp-09-firstrun.svg)

## The order of work

<!-- no-code: the list of the steps below -->

| Step | Section | Robot moves |
|---|---|---|
| 0 | [What you need](#what-you-need) | no |
| 1 | [Serve the checkpoint](#step-1-serve-the-checkpoint) | no |
| 2 | [Start the robot software](#step-2-start-the-robot-software) | **bring-up moves the arms** |
| 3 | [Check the cameras](#step-3-check-the-cameras) | no |
| 4 | [Dry run](#step-4-dry-run) | no |
| 5 | [Start pose and Arm](#step-5-start-pose-and-arm) | **yes** |
| 6 | [First real run](#step-6-first-real-run) | **yes** |
| 7 | [Read the logs](#step-7-read-the-logs) | no |

## What you need

<!-- no-code: a list of requirements -->

| Item | What | Check |
|---|---|---|
| Set-up | [repositories, container and robot network](../30-software/setup.md) done | `make test` is green |
| Repositories | `aiworker_robot`, `robot_body`, `robot_agent`, [`vlaserve`](https://github.com/mtbui2010/vlaserve) side by side in `<workdir>` | `ls <workdir>` |
| Policy server PC | NVIDIA GPU; pi0.5 took 9.7 GB; SmolVLA serving memory: **not verified** | `nvidia-smi` |
| Server Python | Python 3.12, torch 2.10.0, LeRobot 0.6.1, `msgpack fastapi uvicorn[standard]` | `python -c "import lerobot, fastapi, msgpack"` |
| Checkpoint | a `pretrained_model` folder, about 0.9 GB for SmolVLA | `config.json`, `model.safetensors`, two `policy_*processor.json` |
| Disk for logs | about 5 MB per run of 420 actions (measured on one run) | `df -h` |
| People | one at the robot who can cut power | - |

??? note "Details: make a server environment from scratch (not run here)"
    ```bash
    cd <workdir>
    git clone https://github.com/mtbui2010/vlaserve
    python3.12 -m venv <ft>/lerobot05
    <ft>/lerobot05/bin/pip install torch          # pick the build that matches your CUDA driver
    <ft>/lerobot05/bin/pip install -e 'vlaserve[server]' msgpack
    ```
    The extra `server` installs `lerobot[pi,smolvla]==0.6.1`, `fastapi` and `uvicorn[standard]`.

## Step 1: serve the checkpoint

<!-- no-code: the server is the sibling repository vlaserve; the files and commands are typed here -->

**Why:** the skill does not load models. A separate server, vlaserve, holds them and answers on port 11450.
An **alias** is a short name for a checkpoint folder.

**1a. Write two files.** First the robot profile `~/.config/vlaserve/sg2-bin.yaml`. It tells the server the camera names and the
joint order.

```yaml
name: sg2-bin
fps: 15
cameras:          # policy camera name: robot camera name
  head: head
  wrist_l: wrist_l
  wrist_r: wrist_r
state_dim: 16
action_dim: 16
action_names: [arm_l_joint1, arm_l_joint2, arm_l_joint3, arm_l_joint4, arm_l_joint5, arm_l_joint6, arm_l_joint7, gripper_l_joint1,
               arm_r_joint1, arm_r_joint2, arm_r_joint3, arm_r_joint4, arm_r_joint5, arm_r_joint6, arm_r_joint7, gripper_r_joint1]
```

Then the alias list `~/.config/vlaserve/models.yaml`:

```yaml
models:
  sg2-smolvla-1223:
    source: <ft>/sg2_1223/runs/smolvla_1223_s2/checkpoints/008000/pretrained_model
    description: SmolVLA, state hidden 50%, step 8000, seed 2. Prompt "bin the green bottle".
    profile: ~/.config/vlaserve/sg2-bin.yaml
```

| Kind of checkpoint | `source` points to |
|---|---|
| absolute or relative | the `pretrained_model` folder itself |
| flag model | a folder made by `serve_phase_self.py` (holds `action_decode.json`) |
| vision LoRA | a **merged** copy; see [model changes](model-changes.md#vision-and-expert-lora) |

**1b. Check robot against policy** (reads `config.json` only, no GPU):

```bash
cd <workdir>/vlaserve
<ft>/lerobot05/bin/python -m vlaserve.cli check sg2-smolvla-1223 --profile ~/.config/vlaserve/sg2-bin.yaml
```

Expected: `OK: profile 'sg2-bin' is compatible with sg2-smolvla-1223`. Otherwise it lists each problem.

**1c. Start the server** and keep the terminal open:

```bash
cd <workdir>/vlaserve
HF_HOME=<ft>/hf HF_HUB_OFFLINE=1 <ft>/lerobot05/bin/python -m vlaserve.cli serve sg2-smolvla-1223 --port 11450
```

**1d. Check:** in another terminal, `curl -s http://127.0.0.1:11450/health` answers, and
`curl -s http://127.0.0.1:11450/v1/models` lists the alias. The first load takes a few minutes.

| Symptom | Cause | Fix |
|---|---|---|
| `error: 'serve' needs the server dependencies` | wrong Python | use the env from above |
| download attempt or "cannot find model" | base files not in the cache | set `HF_HOME`; download once without `HF_HUB_OFFLINE` |
| `UnsupportedCheckpoint ... action_decode.json` | bad flag-model description | rebuild with `serve_phase_self.py` |
| answers look like the base model | LoRA adapters not merged | serve the merged copy |

## Step 2: start the robot software

=== "Idea"

    **In one line:** bring up the robot, start the robot software on the PC, then add the server card.

    <!-- no-diagram: a numbered step table -->

    **Why:** the skill reads the cameras through ROS 2. `make run` starts two servers: the robot service, then the API.

    !!! danger "Bring-up moves the arms"
        The ROBOTIS bring-up moves the arms to the all-zero pose in about 5 s. People and objects away.

    | # | Where | Do this | You should see / check |
    |---|---|---|---|
    | 1 | PC | cable to the robot, `ping -c 1 <robot-ip>` | a reply |
    | 2 | robot | `ros2 launch ffw_bringup ffw_sg2_follower_ai.launch.py` in the `ai_worker` container, with the Zenoh router running | keep that terminal open |
    | 3 | PC | `cd <workdir>/aiworker_robot && make container-up ROS_DISTRO=jazzy` (first time: `make install ROS_DISTRO=jazzy`) | `aiworker_jazzy` runs |
    | 4 | PC | `make run` | last line `RUNNING aiworker real: API ...` |
    | 5 | PC | `make status` | `armed: false` |

    | `make run` detail | Rule |
    |---|---|
    | ROS domain | `ROS_DOMAIN_ID=<n>` on the make line or in the shell, else 30; the first line prints it |
    | busy port | it stops its own old servers first; a port still held by another program makes it refuse |

    !!! danger "A dead or hung API does not disarm"
        The motion service has no heartbeat from the API. If the API or the dashboard stops answering, the service stays
        armed. Use the E-STOP or cut power.

    !!! warning "The API listens on the whole network by default"
        `make run` binds `0.0.0.0`. Before the first run, put `API_HOST = 127.0.0.1` in `env.local.mk`, unless another
        machine must reach the dashboard, and keep the robot network private.

    **The server address card.** In the dashboard, open Connections -> AI and add the card `vla`: URL `http://127.0.0.1:11450`,
    model = your alias (server and robot software on the same PC). A missing or switched-off card stops the skill before any server is asked. `model='<name>'` in the call
    picks another model that was added to the card.

    **Also required:**

    | Rule | Why |
    |---|---|
    | leader follow node off, leader arms not publishing | the skill writes on the leader command topics |
    | the leader's joystick controller off | it can overwrite head and lift commands |
    | ROBOTIS Physical AI Manager not driving | one controller at a time; no code enforces it |

=== "Real code"

    ```make linenums="110" title="aiworker_robot/mk/real.mk, lines 110-116 (the real start)"
    --8<-- "mk/real.mk:110:116"
    ```

## Step 3: check the cameras

=== "Idea"

    **In one line:** save the exact frames the policy gets and look at them.

    <!-- no-diagram: a command and a pass table -->

    **Why:** a wrong camera order or a wrist image turned the wrong way ruins every prediction without any error.

    The terminal tool can save exactly the frames the policy gets. It is a separate process, so the motion service must run as its
    own server. That is the default of `make run`. On the PC (`/workdir` is the path inside the container; use the ROS domain
    that `make run` printed):

    ```bash
    docker exec -w /workdir/aiworker_robot aiworker_jazzy bash -c 'source /opt/ros/jazzy/setup.bash; \
      RMW_IMPLEMENTATION=rmw_zenoh_cpp ROS_DOMAIN_ID=30 AIWORKER_SCENE_URL=http://127.0.0.1:22020 \
      ZENOH_CONFIG_OVERRIDE="transport/shared_memory/enabled=true;mode=\"client\";connect/endpoints=[\"tcp/<robot-ip>:7447\"]" \
      /venv/aiworker_venv/bin/python tools/run_vla_bin.py --save-frames /tmp/frames'
    ```

    Expected: `state [16 numbers]` and `frames written to /tmp/frames {...}`, three PNG files inside the container.

    | Check | Pass when |
    |---|---|
    | `head.png` | 848x480, the table and the bottle area are visible |
    | `wrist_l.png`, `wrist_r.png` | upright (not upside down), left is really left |
    | the state line | 16 values that change when you look again after moving a joint by hand or UI |

    | Symptom | Cause | Fix |
    |---|---|---|
    | `vla_bin needs ROS 2 (rclpy)` | wrong Python or no `source` | use the command above as is |
    | `no recent frame from camera wrist_l` | camera driver down or topic renamed | restart the bring-up; check `ros2 topic list` |
    | upside-down wrist image | turn is wrong | stop: the model was trained on wrists turned 90 degrees |

=== "Real code"

    ```python linenums="22" title="aiworker_robot/tools/run_vla_bin.py, lines 22-33 (save_frames)"
    --8<-- "tools/run_vla_bin.py:22:33"
    ```

## Step 4: dry run

=== "Idea"

    **In one line:** run the whole path and send nothing.

    <!-- no-diagram: one command and a result table -->

    **Why:** the whole path runs (cameras, joints, server, checks) and **nothing is sent**.

    In the dashboard command box:

    ```text
    vla_bin::inputs="bin the green bottle", execute=False, seconds=8, log=True
    ```

    Expected answer: `vla_bin dry run: <n> actions in 8 s; the limit came and the task was not seen done; model <alias>`.
    The "not seen done" part is normal here. The result also holds:

    | Field | Meaning | Good |
    |---|---|---|
    | `sent` | actions processed | about 15 per second |
    | `max_gap` | largest distance between a target and the arm (rad) | well under 0.6 |
    | `would_stop` | the joint that would have stopped a real run | empty |
    | `log` | the run folder | holds `steps.csv`, `images/`, `end.txt` |

    If `would_stop` is set, do not continue. The arm is probably not at a start pose, or the model or profile is wrong.
    In a dry run the arms do not move, so `vla_bin_mix` stays in phase `start`.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `the policy server did not answer` | server not running or wrong URL | step 1d; check the card |
    | `the AI card 'vla_bin' is not configured` | no card | add it (step 2) |
    | `the served policy has state_dim ..., this robot needs 16` | wrong alias served | serve the right one |
    | `the policy was trained on the prompts ... only` | other prompt text | use `bin the green bottle` |

=== "Real code"

    ```python linenums="324" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 324-342 (a dry run notes, a real run sends)"
    --8<-- "aiworker_robot/skills/vla_bin.py:324:342"
    ```

## Step 5: start pose and Arm

=== "Idea"

    **In one line:** Arm the robot and move to a start pose of the demos.

    <!-- no-diagram: a table of poses and a step list -->

    **Why:** a policy has only seen the poses where the demos began. A run from another pose is refused.

    | Start pose | Came from |
    |---|---|
    | a range around `pre_ready` | first frames of the 40 first training episodes |
    | one fixed pose | the 59 episodes of 2026-12-18 |
    | `ready_back` | the demos of 2026-12-23; use this one for the 12-23 models |

    1. Press **Arm** in the dashboard (`Ready` group), only with a way to cut power in reach.
    2. Press **Ready Back**. It turns the head down, moves each hand 10 cm back along its fingers, sets the lift to -0.25, goes
       through `pre_ready` to `ready_back` and opens both grippers. Check the space around both arms first.
       This is a long path of both arms with **no collision check**. Do not use it as a first motion: do the small joint
       move of [First power-on](../20-hardware/first-power-on.md) before.
    3. Put the bottle where demos had it.
    4. Check: `arm_joints` in the dashboard reads close to `ready_back`.

    Each arm joint may differ by 0.15 rad (about 9 degrees; an assumed margin). The refusal looks like this (from a real log):

    ```text
    arm_l_joint2 is 0.01 rad, a start pose has 0.32 to 0.85
    ```

    !!! warning "The lift is not checked"
        The skill checks arm joints only. The models saw lift -0.25. A wrong lift height gives a wrong reach with no error.

=== "Real code"

    ```python linenums="442" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 442-450 (start check)"
    --8<-- "aiworker_robot/skills/vla_bin.py:442:450"
    ```

## Step 6: first real run

=== "Idea"

    **In one line:** 10 seconds first, then the full run.

    <!-- no-diagram: two commands and a stop table -->

    **Why short first:** 10 seconds is enough to see whether the arm goes toward the bottle.

    ```text
    vla_bin::inputs="bin the green bottle", seconds=10, require_done=False, log=True
    ```

    | Watch | Stop when |
    |---|---|
    | left arm moves toward the bottle | it moves elsewhere, or jerks |
    | no contact with the table | any part approaches the table or a person |

    **To stop:** the agent's Stop button (the arms hold where they are), or cut power. Then the full run:

    ```text
    vla_bin::inputs="bin the green bottle", log=True
    ```

    It ends by itself when the right gripper has dropped the bottle, or when the arms stand still after a gripper cycle, or at
    70 s. **"Done" is not "succeeded"**: check the bin yourself.

    What a finished run wrote (real `end.txt`):

    ```text
    the right gripper dropped the bottle (it closed after the left one let go, then opened), 1 s ago; 406 actions sent; model sg2-smolvla-phase-self; steps 30; smooth 0.3; release 1.0
    ```

=== "Real code"

    ```python linenums="467" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 467-472 (always hold at the end)"
    --8<-- "aiworker_robot/skills/vla_bin.py:467:472"
    ```

## Safety checks and limits

=== "Idea"

    **In one line:** what the skill refuses, cuts or stops.

    <!-- no-diagram: a table of limits -->

    | Check | Value | What happens |
    |---|---|---|
    | Prompt | a trained prompt only | refused |
    | Policy shape | state and action are 16-D | refused |
    | Start pose | every arm joint within 0.15 rad of a training start | refused (`any_start=True` overrides) |
    | Speed | arms 1.0 rad/s, grippers 3.0 rad/s | the action is cut |
    | Jump | target more than 0.6 rad from an arm joint | the run stops |
    | Joint limits | the SG2 limits | the value is cut |
    | Service state | armed, not stopped, joint state fresh and linked (read every 0.25 s) | the run ends |
    | Camera silent | over 1 s | the run stops |
    | Run length | 70 s default, 120 s at most | the run ends |
    | End of any real run | done, Stop, jump or error | both arms hold the measured position |

    The 1.0 rad/s cap is about twice the demos (p99 0.55 rad/s). The motion service's own 0.5 rad/s cap does not apply.
    There is **no collision check**.

=== "Real code"

    ```python linenums="117" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 117-125 (limit_action)"
    --8<-- "aiworker_robot/skills/vla_bin.py:117:125"
    ```

## All arguments of `vla_bin`

=== "Idea"

    **In one line:** every argument, its default and range.

    <!-- no-diagram: a reference table -->

    | Argument | Default | Range | What it does |
    |---|---|---|---|
    | `inputs` | `bin the green bottle` | also `bin the bottle` (old models) | the prompt |
    | `execute` | True | True, False | False: read and ask, send nothing |
    | `seconds` | 70 | above 0, at most 120 | cap of the run |
    | `stop` | True | True, False | False: end only at `seconds` |
    | `require_done` | True | True, False | a real run that only reaches the cap fails |
    | `still` | 2 | above 0, at most 30 | seconds of stillness that end a run |
    | `release` | 1 | 0 (off) to 30 | seconds after the right gripper drops the bottle |
    | `log` | off | True, False, a folder | write `steps.csv`, frames, `end.txt` |
    | `steps` | whole chunk | 1 to 100 | run only the first N actions of each chunk, then look again |
    | `smooth` | 0.5 | 0 (off) to below 1 | weight of the previous arm target; larger is smoother and lags more. Meant the reverse before 2026-12-29 |
    | `lead` | 0 (off) | 0 to 0.4 rad | each arm command steps from the last one, at most this far ahead of the arm |
    | `rate` | 0 (off) | 30 to 100 per second | evenly spaced commands between two actions |
    | `point` | 0 (= 0.1 s) | 0.07 to 0.1 s | time the arm gets to reach each command |
    | `lag_ok` | False | True, False | do not stop when the arm only trails a smoothly moving target |
    | `rel_speed` | 1 (off) | 1 to 2 | `vla_bin_mix` only: play the relative policy faster; not with `steps` or `rtc` |
    | `miss` | False | True, False | stop on a "missed grasp"; not reliable (a bottle held by its neck reads as empty) |
    | `any_start` | False | True, False | run from a pose no demo started at |
    | `hold_right` | False | True, False | keep the right arm high until the left gripper has grasped; **untested on the robot** |
    | `to_train` | False | needs `execute=True` | record the run as a training episode; marked untested in the docs |
    | `model` | card default | a name on the card `vla` | which served model |

    A robot agent passes the text after `::` as `inputs`. With any other argument, write `inputs="..."`.
    The labelled runs used `steps` 20 to 40 and `smooth` 0.3 or 0.5 in the old meaning (now 0.7 or 0.5).

    ??? note "Details: `to_train=True` and the review"
        Episodes go to `aiworker_data/vla_train/<task>_<yymmdd>_policy_<model>/`. Saving takes about half a minute in the
        background. The dashboard then asks "Use last run for training?": **Yes** (`vla_review::use="good"`) accepts it,
        **No** (`use="drop"`) deletes it for good. Typed `use="correction"` accepts it as a correction episode.

=== "Real code"

    ```python linenums="546" title="aiworker_robot/aiworker_robot/skills/vla_bin.py, lines 546-547 (the signature)"
    --8<-- "aiworker_robot/skills/vla_bin.py:546:547"
    ```

## Two policies in one run: `vla_bin_mix`

=== "Idea"

    **In one line:** the task phase picks the absolute or the relative policy.

    One policy predicts absolute joints, the other joints relative to the chunk start. The skill picks one by task phase.

    ![The five phases of vla_bin_mix: absolute policy, then relative for grasp and hand-over](img/exp-09-phase.svg)

    Serve both aliases on one server (`serve sg2-smolvla-1223 sg2-smolvla-rel --port 11450`), then:

    ```text
    vla_bin_mix::inputs="bin the green bottle", execute=False, log=True
    vla_bin_mix::inputs="bin the green bottle", log=True
    ```

    | Extra argument | Default | Values |
    |---|---|---|
    | `absolute_model` | `sg2-smolvla-1223` | an alias |
    | `relative_model` | `sg2-smolvla-rel` | an alias |
    | `relative` | `grasp,handover` | `grasp,handover`, `handover`, `grasp`, `none` |

    All other arguments are as in `vla_bin`, except `model`. For the flag model use `absolute_model=sg2-smolvla-phase-self, relative=none`.
    The card's model is ignored; only its server address is used.

    | Phase | Ends when | Policy (default) |
    |---|---|---|
    | start | left hand is 10 cm from its start | absolute |
    | grasp | left gripper closes | relative |
    | carry | right hand is 10 cm from where it waited | absolute |
    | handover | right gripper closes | relative |
    | after | end of the run | absolute |

    Phases never go back. A switch can act about 25 actions (1.7 s) late, because of the chunk queue.

=== "Real code"

    ```python linenums="63" title="aiworker_robot/aiworker_robot/skills/_vla_phase.py, lines 63-71 (when a phase ends)"
    --8<-- "aiworker_robot/skills/_vla_phase.py:63:71"
    ```

## Step 7: read the logs

=== "Idea"

    **In one line:** one folder per run says what was asked, measured and sent.

    <!-- no-diagram: a file table -->

    **Why:** without a log, nothing can be checked later. `log=True` writes under `<workdir>/aiworker_data/vla_runs/`
    (or `$VLA_BIN_LOG_DIR`), one folder per run, named by time and `real` or `dry`.

    | File | Holds |
    |---|---|
    | `steps.csv` | per action: `t_s`, 16 policy targets, 16 measured values, 16 sent values (empty when not sent) |
    | `images/` | the three frames of every observation |
    | `end.txt` | why the run ended, actions sent, model, `steps`, `smooth`, `release` |
    | `chunks.csv` | `vla_bin_mix` only: `t_s, chunk, phase, model` |

    ```text
    t_s,chunk,phase,model
    0.185,1,start,sg2-smolvla-phase-self
    1.868,2,start,sg2-smolvla-phase-self
    2.922,3,grasp,sg2-smolvla-phase-self
    ```

    | Question | Where to look |
    |---|---|
    | Did the policy aim wrong? | target columns against where the bottle was (`images/`) |
    | Did the arm lag? | target against measured state (we measured 0.33 or 0.40 s) |
    | Did the speed limit cut? | target against sent |
    | Why did it end? | first line of `end.txt` |

    ??? note "Details: inside a Docker container"
        An older container mounted the repository's parent read-only (the default is read-write now). Then pass
        `log=/another/folder`. A folder that cannot be written refuses the run before the robot moves.

=== "Real code"

    ```python linenums="45" title="aiworker_robot/aiworker_robot/skills/_vla_log.py, lines 45-51 (one row per action)"
    --8<-- "aiworker_robot/skills/_vla_log.py:45:51"
    ```

## First labelled real runs (2026-12-28)

=== "Idea"

    **In one line:** outcomes of 52 runs, labelled by an AI agent; do not rank the models.

    <!-- no-diagram: result tables -->

    !!! warning "Read this before the table"
        An **AI agent** assigned the outcome labels by looking at recorded images. No person at the robot checked them.
        "Full" means grasp, hand-over and bottle in the bin. Unclear runs are not counted.

    | Model (`sg2-...`) | What it is | Full / counted | 95% interval (Wilson) | Unclear | `steps` / `smooth` |
    |---|---|---|---|---|---|
    | `top01-base` | absolute, real only | 2 / 2 | 34-100% | 1 | 20, 25 / 0.3 |
    | `top02-rel` | relative | 10 / 13 | 50-92% | 0 | 25, 30 / 0.3 |
    | mix | `vla_bin_mix` | 8 / 10 | 49-94% | 1 | 30 / 0.3 |
    | `act-1223` | ACT | 2 / 5 | 12-77% | 0 | 30, 40 / 0.3, 0.5 |
    | `top04-lora` | vision LoRA | 6 / 7 | 49-97% | 0 | 30, 40 / 0.3, 0.5 |
    | `top05-lora-sim` | vision LoRA, with sim | 3 / 4 | 30-95% | 0 | 30 / 0.3 |
    | `top08-sim1000` | 1000 sim episodes | 3 / 4 | 30-95% | 0 | 30 / 0.3 |
    | `top09-strip-rel` | relative, table strip held out | 5 / 5 | 57-100% | 0 | 30 / 0.3 |

    Source: `<ft>/real_1228/labels.csv`, 52 runs. A **95% interval** is the range the true success rate could plausibly be in.

    - **Do not rank the models from this.** Every interval overlaps.
    - Bottle places were not matched between models. Settings differ too.
    - No model with both vision LoRA and relative actions existed.

    | Where the 11 failed runs broke | Runs | Models |
    |---|---|---|
    | Grasp (missed or knocked over) | 5 | ACT 3, vision LoRA 1, LoRA with sim 1 |
    | Hand-over (bottle fell or right hand did not close) | 5 | relative 3, mix 2 |
    | Released outside the bin | 1 | 1000 sim |

    ??? note "Details: what else the logs show"
        - The left grasp was labelled OK in 47 of 52 runs.
        - One more run was refused because the robot was not armed. It is not in the 52.
        - Later runs of the same day, including 6 of the flag model, have logs but **no labels**.
        - The label script was not re-run after it was copied into `experiments/`.

=== "Real code"

    ```python linenums="11" title="aiworker_robot/experiments/real_1228/labels.py, lines 11-25 (every run not OK)"
    --8<-- "experiments/real_1228/labels.py:11:25"
    ```

## Failures we met, and the fixes

=== "Idea"

    **In one line:** each failure changed how a run ends or moves.

    ![The two ways a run ends by itself, and the time limit that fails](img/exp-09-ends.svg)

    | Problem | Cause | Fix |
    |---|---|---|
    | The arms barely moved | one motion-service call per tick: 1.6 commands per second | publish to the arm topics at 15 Hz |
    | Run ended before the task was done | first cap was 30 s; demos last 29-61 s | cap 70 s |
    | Stillness was hard to reach | a finished policy still wobbles | tolerance 0.10 rad, only when no gripper holds |
    | Run went on after the drop; 2 runs began a second grasp | only the stillness rule ended it | end 1 s after the right gripper releases (`release`) |
    | Gripper froze half open over the box | the stillness rule fired as the hand opened | count stillness only with the right gripper open |
    | A timed-out run was reported as success | the time limit counted as done | it now fails (`require_done=False` restores the old way) |
    | A good run was stopped as "missed grasp" | a bottle held by the neck reads as empty | the check is off unless `miss=True` |
    | Old API process stayed up on restart | open connections and slow shutdown | shorter shutdown waits |

    !!! note "\"Done\" is not \"succeeded\""
        The release rule only reads gripper commands. Two runs where the bottle fell still ended as done.
        Judge the outcome from the images, or ask a person.

    **Messages you may meet:**

    | `end.txt` or answer | Cause | What to do |
    |---|---|---|
    | `the robot does not take commands now: not armed` | not armed | press Arm after the safety check |
    | `... the emergency stop is latched; clear it first` | E-stop pressed earlier | find out why, clear it, Arm again |
    | `the joint state is stale (1.0 s old, the limit is 1.0 s)` | link to the robot lagged or dropped | check cable, bring-up and router |
    | `jump too big: target of arm_r_joint7 is 0.61 rad too far` | the policy asked a far pose | check start pose and bottle place; cause **not analysed** |
    | `no recent frame from camera wrist_l` | camera stopped | restart the bring-up |
    | `time limit reached, not confirmed done` | task not finished in 70 s | look at the images; reset and retry |

=== "Real code"

    ```python linenums="44" title="aiworker_robot/aiworker_robot/skills/_vla_done.py, lines 44-54 (stillness rule)"
    --8<-- "aiworker_robot/skills/_vla_done.py:44:54"
    ```

    ```python linenums="63" title="aiworker_robot/aiworker_robot/skills/_vla_done.py, lines 63-75 (release rule)"
    --8<-- "aiworker_robot/skills/_vla_done.py:63:75"
    ```

## How all logged runs ended

<!-- no-code: counts taken from the run logs -->

This counts the `end.txt` of 335 real-run folders, 2026-12-16 to 12-28. It is not a success rate.

| `end.txt` says | Runs |
|---|---|
| released the bottle | 132 |
| stood still after a gripper cycle | 20 |
| stopped by a person (`cancelled`) | 115 |
| jump too big | 28 |
| robot did not take commands (not armed, E-STOP) | 25 |
| joint state too old | 3 |
| camera silent | 1 |
| missed grasp | 1 |
| no `end.txt` | 10 |

- A jump stop or a refused command ends the run safely, with the arms holding.
- Only the 52 labelled runs have outcomes.

??? note "Details: sources disagree"
    - `docs/vla_lessons.md` calls 2026-12-28 the "first real-robot runs". Run logs exist from 2026-12-16.
    - `docs/vla_bin.md` and the code call `vla_bin_mix` and `steps` untested on the robot. The logs show both in use.

## Sources and status

<!-- no-code: sources list -->

Files read: `mk/real.mk`, `tools/run_vla_bin.py`, `aiworker_robot/skills/vla_bin.py`, `vla_bin_mix.py`, `_vla_phase.py`,
`_vla_log.py`, `_vla_done.py`, `experiments/real_1228/labels.py`, `docs/vla_bin.md`, `docs/vla_lessons.md`,
`docs/real_robot.md`, `sim/scripts/run_real.sh`, and the run logs named above.

- **Not run:** every command on this page.
- **Not verified:** SmolVLA serving memory.
- Outcome labels were assigned by an AI agent, not checked by a person.
