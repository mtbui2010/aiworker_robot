---
verified_at:
  repo: 9602372
---
# Simulated demonstrations

**Level: Use.** For people who train a policy. Read [the results](../50-train/simulation.md) before spending hours here.

**In one sentence:** Make sim episodes of the "bin the green bottle" task in the same format as your real demos, and check them before training.

| Stage | Sections |
|---|---|
| set up and match your room | 1 to 3 |
| generate and export | 4 to 6 |
| check and merge | 7 and 8 |

Install first: [Set up the AI Worker package](../30-software/setup.md). The **results** are in [Simulation data and co-training](../50-train/simulation.md): adding sim data gave no clear gain on held-out real demos. Read that before you spend hours here.

!!! note "What was run for this page"
    One physics-only episode ([MuJoCo](mujoco.md#7-run-a-task-episode-and-a-policy)). **Not run:** generation, export and fitting. Their output lines are quoted from the logs of the December runs.

## 1. What you need

<!-- no-code: requirements and install commands -->

| Need | Value |
|---|---|
| Real demos of **your** setup | raw episodes of `robot_teleop` ([Data](../50-train/data.md)) |
| Real LeRobot dataset and its export manifest | made by the real export; used as the format reference |
| `robot_teleop` checkout | its exporter is reused |
| `<sim-python>` | Python 3.11 with `mujoco` 3.17.0, `numpy` 1.26.4, `opencv-python-headless` 4.10, `imageio-ffmpeg` 0.8.1, `scipy` 1.14.1 (the versions of the machine used) |
| `<lerobot-python>` | Python 3.12 with `lerobot` 0.6.1, `opencv`, `pyarrow` |
| CPU rendering | Mesa EGL (`/usr/share/glvnd/egl_vendor.d/50_mesa.json`) |
| Disk | about 6.4 GB for 390 episodes (episodes plus dataset); 14 GB for 800 |
| Time | 316 minutes for 390 episodes on CPU, beside a training run |

```bash
python3.11 -m venv ~/sim-env
~/sim-env/bin/pip install mujoco==3.17.0 numpy==1.26.4 opencv-python-headless==4.10.0.84 imageio-ffmpeg==0.8.1 scipy==1.14.1
cd <workdir>/aiworker_robot && make fetch-models
~/sim-env/bin/python sim/handover/run.py --seed 3       # must end "success 1/1"
```

This install line was **not run** as written.

## 2. The pipeline

=== "Idea"

    **In one line:** Fit the sim, script demos, write a LeRobot set, pass the gates.

    <!-- no-diagram: the diagram is below -->

    ![Sim demonstration pipeline](img/sim-data-flow.svg)

    | Script in `sim/handover/` | Job |
    |---|---|
    | `config.json` | every number of the sim, each with its source or `assumed` |
    | `calibrate.py`, `room_measure.py` | fit cameras and sizes to real frames |
    | `expert.py`, `ik.py` | the scripted task (knows where the bottle is; not a policy) |
    | `judge.py` | success from the true sim state |
    | `sampling.py`, `realism.py` | places and randomisation per seed |
    | `run.py`, `generate.py` | record episodes; unattended to a target count |
    | `export_lerobot.py`, `join_parts.py` | write the dataset |
    | `check_dataset.py`, `compare.py`, `fidelity.py` | checks |

    A success means: the left hand lifts the bottle, the right hand takes it, and it comes to rest in the box with no hand touching it.

=== "Real code"

    ```python linenums="38" title="sim/handover/judge.py, lines 38-48 (success from the true state)"
    --8<-- "sim/handover/judge.py:38:48"
    ```

## 3. Match the real cameras, poses and room

=== "Idea"

    **In one line:** Copy cameras, heights, poses and joint lag from your real data.

    <!-- no-diagram: the table of matched things shows it -->

    **Why:** a policy learns what it sees. A wrong camera or height is learned as true.

    | Matched thing | Where in `config.json` | How it was obtained |
    |---|---|---|
    | Lift and head angles | `robot` | the recorded `body` stream of the demos |
    | Camera mount and focal length | `cameras` | robot URDF, then `calibrate.py` |
    | Table height, box, bottle | `table`, `box`, `bottle` | back-projection; bottle mass and friction `assumed` |
    | Start pose, grasp and handover points | `task` | medians of the demos |
    | Joint lag | `control` | fit: arm 0.67 s, gripper 0.60 s |
    | 3D room | `room` | `room_measure.py`, `room_objects.py` |

    The numbers in the file are of **one** room and one table. For your setup you must redo them:

    ```bash
    export HANDOVER_REAL_DATA=<raw-demo-day-folder>
    <sim-python> sim/handover/calibrate.py                 # prints pixel errors and the new config blocks
    <sim-python> sim/handover/compare.py --episode ep_0001  # real | sim | overlay picture
    <sim-python> sim/handover/room_measure.py              # only for the 3D room look
    <sim-python> sim/handover/room_compare.py              # numbers for both looks
    <sim-python> sim/handover/fidelity.py                  # lag, speed, phase times, key poses
    ```

    | Point | Detail |
    |---|---|
    | `config.json` is changed **by hand** | the scripts only print or write reports |
    | `landmarks.json` | box corners and bottle picked by hand in your frames |
    | Expected | `compare.py` writes `sim/out/handover/real_vs_sim.jpg`; doubled edges mean a wrong camera or model |
    | Targets of `fidelity.py` | lag within 0.1 s, speed and phase times within 25 %, key poses inside the real spread or 5 degrees |

    The full procedure for a **new** room is **not verified**: it was done once, for one room.

    | Look | Select with | What it is |
    |---|---|---|
    | `photo` (default) | nothing | flat pictures cut from real frames |
    | `room` | `HANDOVER_SCENE=room` | measured 3D room; `generate.py` always uses it |

    Without real data the model has plain colours.

=== "Real code"

    ```python linenums="20" title="sim/handover/config.py, lines 20-24 (where the real demos are)"
    --8<-- "sim/handover/config.py:20:24"
    ```

=== "Config"

    Read, not run.

    ```json linenums="9" title="sim/handover/config.json, lines 9-14 (robot)"
    --8<-- "sim/handover/config.json:9:14"
    ```

    ```json linenums="92" title="sim/handover/config.json, lines 92-97 (control)"
    --8<-- "sim/handover/config.json:92:97"
    ```

## 4. Randomisation

=== "Idea"

    **In one line:** Every seed is one scene; switches vary light, cameras and table.

    <!-- no-diagram: the switch table shows it -->

    **Why:** so the policy does not rely on one exact light or camera place.

    Every seed gives one scene: bottle place, box pose and recording day. `--randomize all` adds these switches:

    | Switch | Changes | Range (all `assumed`) |
    |---|---|---|
    | `photometric` | brightness, contrast, saturation, gamma, channel gain | 0.12, 0.2, 0.25, 0.15, 0.05 |
    | `noise` | gaussian, shot | 0-4, 0-0.15 |
    | `motion_blur` | weight of the previous frame | 0-0.45 |
    | `jpeg` | quality | 60-95 |
    | `camera_pose` | head / wrist place and angle, focal | 1 cm / 0.5 cm, 2 deg, 2 % |
    | `light` | strength, direction | 0.8-1.15, 0.3 |
    | `distractors` | shift, turn | 4 cm, 0.3 rad |
    | `table_texture` | gain, hue | 0.85-1.15, 6 |
    | `table_height` | height | 1 cm |

    Bottle places **outside** what the demos covered (only places the expert can serve and the head camera sees):

    ```bash
    <sim-python> sim/handover/outside.py --real <raw-day-folder> [<another>] --out places.json
    ```

    Then pass `--places places.json` to `run.py` or `generate.py`.

=== "Real code"

    ```python linenums="28" title="sim/handover/sampling.py, lines 28-36 (where the bottle stands)"
    --8<-- "sim/handover/sampling.py:28:36"
    ```

=== "Config"

    Read, not run.

    ```json linenums="256" title="sim/handover/config.json, lines 256-268 (randomize)"
    --8<-- "sim/handover/config.json:256:268"
    ```

## 5. Try a few, then generate

=== "Idea"

    **In one line:** Look at a small saved batch, then let `generate.py` run to a target count.

    ![Generate unattended](img/sim-generate.svg)

    **Step 1. A small saved batch.** Look before you scale.

    ```bash
    HANDOVER_SCENE=room <sim-python> sim/handover/run.py --episodes 5 --jobs 5 --save --randomize all --out <out>/pilot
    <sim-python> sim/handover/video.py <out>/pilot/ep_0000 --sheet <out>/sheet.jpg
    ```

    Expected: one line per seed `... success (.. s sim, .. s wall)` or `FAIL: <reason>`, then `success N/5`. Each episode folder holds:

    | File | Holds |
    |---|---|
    | `head.mp4`, `wrist_l.mp4`, `wrist_r.mp4` | the cameras at 15 fps |
    | `streams.npz` | time, state (16), action (16), body (3), bottle (3), stage |
    | `scene_state.npz` | poses for re-rendering |
    | `meta.json` | seed, scene, switches, stage times, verdict |

    **Step 2. Unattended run.** It records until `--count` episodes succeed, exports exactly those, and checks the format.

    ```bash
    <sim-python> sim/handover/generate.py --out <out>/set1 --name sim_bin_green --count 200 --seed 20000 \
      --lerobot <lerobot-python> --teleop <workdir>/robot_teleop \
      --manifest <real-export>/exports/<name>.json --real <real-lerobot-dataset>
    ```

    | Option | Default | Meaning |
    |---|---|---|
    | `--day 2026-12-18` | by shares in `config.json` | copy only one recording day |
    | `--places places.json` | demo places | bottle cells |
    | `--parts` | 4 | exports side by side |
    | `--beside-training` | off | use the GPU next to a training run if it has room |
    | `--gpu-jobs` | 10 | render workers on the GPU, about 0.4 GB each |

    It renders on the GPU when others hold under 12 GB and no training runs, else on the CPU. To force CPU, as in the December runs, use `gen_cpu.py` (see Real code).

    `gen_cpu.py` takes the same arguments but points at a folder of an old worktree: change its `sys.path` line to your `sim/handover` first.

    Real output, `status.txt` of the 390-episode run:

    ```text
    22:13:49 chunk seed 60000 n 100 on CPU; 0/390 done
    23:40:30 chunk seed 60100 n 100 on CPU; 100/390 done
    00:39:40 chunk seed 60200 n 100 on CPU; 200/390 done
    01:33:10 chunk seed 60300 n 97 on CPU; 300/390 done
    02:26:11 recorded: 396 successful of 397 attempts
    03:28:45 exported 4 parts; joining
    03:29:29 format check exit 0; 316 min in all
    ```

    The folder gets `episodes/`, `lerobot/<name>/`, `generate.log`, `check.log`, `dataset_frames.jpg`, and `DONE` only if everything worked.
    A rerun starts again at `--seed` and rewrites those episode folders, and the export refuses existing folders. Use a new `--out` to start over.

=== "Real code"

    ```python linenums="118" title="sim/handover/generate.py, lines 118-131 (record until the count is reached)"
    --8<-- "sim/handover/generate.py:118:131"
    ```

    ```python linenums="13" title="experiments/sg2_1223/plan/gen_cpu.py, lines 13-14 (force CPU)"
    --8<-- "experiments/sg2_1223/plan/gen_cpu.py:13:14"
    ```

## 6. Export by hand

=== "Idea"

    **In one line:** The same exporter as for real data writes the dataset; failed episodes are left out.

    <!-- no-diagram: the table shows the rules -->

    `generate.py` does this. Use it for episodes made with `run.py`:

    ```bash
    <lerobot-python> sim/handover/export_lerobot.py --episodes <out>/pilot --teleop <workdir>/robot_teleop \
      --manifest <real-export>/exports/<name>.json --out <out>/pilot_lerobot --name sim_pilot
    ```

    | Point | Detail |
    |---|---|
    | Same exporter as the real data | names, order, units, resampling, camera rotation and sizes come from the real manifest |
    | Failed episodes | left out |
    | `--out` | must not exist |
    | `meta/sim_episodes.json` | which sim folder each dataset episode came from |

=== "Real code"

    ```python linenums="80" title="sim/handover/export_lerobot.py, lines 80-96 (keep successes, fill the manifest)"
    --8<-- "sim/handover/export_lerobot.py:80:96"
    ```

## 7. Check the set

=== "Idea"

    **In one line:** First the format, then motion, image, vision and real-robot gates.

    <!-- no-diagram: the gate table shows the order -->

    **Gate 1, format.**

    ```bash
    <lerobot-python> sim/handover/check_dataset.py <sim-dataset> <real-dataset> frames.jpg
    ```

    Real output (390 episodes, shortened):

    ```text
    format: same as the real set
    sim: 390 episodes, 138262 frames, 23.6 s each, state lags action by 0.60 s
    real: 33 episodes, 12644 frames, 25.5 s each, state lags action by 0.60 s
    per joint, sim min..max | real min..max (state)
      arm_l_joint1        -0.62.. 0.34 |  -0.79.. 0.70
      gripper_l_joint1    -0.00.. 0.75 |   0.00.. 1.03
    ```

    Exit code 1 means the format differs. Ranges and lag are for you to judge: open `frames.jpg`.

    **Further gates** (from `docs/vla_lessons.md`; do not train a large set that fails 1 or 2):

    | Gate | Measure | Pass | SG2 status |
    |---|---|---|---|
    | Motion | hand position at grasp, handover, release, sim against real, each day | grasp shift within 1 cm | grasp 0.1 cm in the fixed room set |
    | Image | a real-only policy gets the real image and the sim render of one moment | hand difference near seed noise (about 2 cm) | **not passed**: 8-14 cm (2026-12-27) |
    | Vision | sim must not worsen real held-out error | | needed a small vision LoRA |
    | Real robot | per-stage trials against real only | enough trials | not done properly |

    The script that measured the pose gap and the causal image probe are not part of `sim/handover/`: **not verified** that you can reproduce them from this page.

=== "Real code"

    ```python linenums="29" title="sim/handover/check_dataset.py, lines 29-42 (format differences)"
    --8<-- "sim/handover/check_dataset.py:29:42"
    ```

## 8. Merge with real demos

=== "Idea"

    **In one line:** Real episodes first, then sim episodes, joined by LeRobot.

    <!-- no-diagram: the input/output table shows it -->

    The training set is real episodes followed by sim episodes, joined by LeRobot:

    | Input | Output |
    |---|---|
    | real training dataset + sim dataset (same format) | one co-training dataset, and a training config per seed |

    These scripts need `FT_ROOT` set and fixed folder names inside it; adapt them. Then train as in [Pipeline](../50-train/pipeline.md), and compare against a **real-only** run with the same steps and held-out episodes ([results](../50-train/simulation.md)).

=== "Real code"

    ```python linenums="10" title="experiments/sg2_1223/build_room.py, lines 10-15 (join the two sets)"
    --8<-- "experiments/sg2_1223/build_room.py:10:15"
    ```

## 9. Troubleshooting

<!-- no-code: symptom table -->

| Symptom | Cause | Fix |
|---|---|---|
| `no Mesa software EGL device` | Mesa EGL missing | install Mesa EGL (package name not verified), or `run.py --gpu` |
| `no real data: plain colours` | demo folder not found | set `HANDOVER_REAL_DATA` |
| `no recording day '...'` | `--day` not in `config.json` | use a listed name |
| `run.py failed with ...` | see `<out>/generate.log` | |
| `an export failed` | see `<out>/export_*.log` | often a wrong `--manifest` or `--teleop` |
| no `DONE`, format check exit 1 | dataset format differs | read `check.log` |
| chunk "stopped, redone on the CPU" | someone took the GPU | normal |
| many `FAIL` after widening a range | the expert cannot reach | narrow the range; keep only successes |
| policy learns a wrong height | sim pose differs from real | run gate "Motion" first |

## Sources and status

<!-- no-code: sources list -->

| What | Where |
|---|---|
| Files read | `sim/handover/` (`config.json`, `sampling.py`, `judge.py`, `generate.py`, `export_lerobot.py`, `check_dataset.py`), `experiments/sg2_1223/`, `docs/vla_lessons.md` |
| Run | one physics-only episode |
| **Not run** | generation, export and fitting; output lines are quoted from the logs of the December runs |
