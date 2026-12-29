# The pipeline: from an empty training PC to the robot

**Level: Use.** A full tutorial for whoever trains on a new PC; the data steps are on [The data](data.md).

**In one sentence:** you start with a bare Ubuntu PC with one NVIDIA GPU and end with a policy that moves the FFW-SG2.

!!! warning "Real hardware"
    The last step moves both arms of the real robot. A person holds the E-STOP. Always have a way to cut power.
    Keep the robot network private. Start with `execute=False`.

| You start with | You end with | Where it can go wrong |
|---|---|---|
| a bare Ubuntu PC with one NVIDIA GPU | a policy that moves the FFW-SG2 | each section ends with a symptom table |

## The whole chain

**In one line:** eight kinds of step lead from a bare PC to a moving robot.

![Six steps: record, export, train, score, serve, run on the robot](img/exp-pipeline-chain.svg)

| Step | Section | Output | Time measured here |
|---|---|---|---|
| set up the PC | [1](#1-the-training-pc), [2](#2-folders-and-repositories), [3](#3-the-python-environment) | Python environment | not recorded |
| base models | [4](#4-download-the-base-models) | `hf/` cache | depends on your network |
| dataset | [5](#5-build-the-dataset) | LeRobot datasets | export of 33 episodes: about 6 min |
| train | [6](#6-write-the-training-configs) to [9](#9-watch-a-run) | checkpoints | SmolVLA 8000 steps: 70 min; ACT 20000 steps: 98 min |
| score | [10](#10-score-offline) | `results.md`, errors in cm | about 2 min per checkpoint |
| variants, merge | [11](#11-variants), [12](#12-merge-a-lora) | other checkpoints | 66 to 140 min per run |
| serve | [13](#13-serve-with-vlaserve) | server on port 11450 | a few minutes to load |
| run | [14](#14-run-on-the-robot) | the robot moves | 70 s per run |

| Word | Meaning |
|---|---|
| policy | the neural network that turns camera images and joint angles into the next actions |
| base model | a published, pretrained network that we fine-tune |
| fine-tune | continue training a base model on our own data |
| episode | one recorded try of the task |
| checkpoint | the weights saved at one training step |
| chunk | the 50 future actions the policy returns at once |
| SmolVLA, ACT, pi0.5 | three policy types; VLA means vision, language, action |
| LoRA | a small extra set of weights, trained while the big weights stay fixed |
| held-out | episodes never used for training, only for scoring |

<!-- no-code: an overview; each step has its own section -->

## 1. The training PC

**In one line:** training needs a CUDA GPU. These are the facts of the machine the project used.

| Item | Used here | Smallest that works |
|---|---|---|
| OS | Ubuntu 24.04.5 LTS | not verified |
| GPU | NVIDIA RTX PRO 5000 Blackwell (laptop), 24 GB | SmolVLA peaked at 8.1 GB, ACT at 11.3 GB, pi0.5 LoRA at about 17.8 GB |
| NVIDIA driver | 580.178.04 | must support CUDA 12.8; lower versions not verified |
| CPU, RAM | 24 cores, 62 GB | the queue stops a run below 5 GB free RAM |
| free disk | the training folder grew to 356 GB in three weeks | start with 100 GB for one SmolVLA round (estimate) |

| Disk use of one thing | Size |
|---|---|
| Python environment | 8.7 GB |
| pi0.5 base model | 14 GB |
| raw recordings, 33 episodes | 4.3 GB |
| 78-episode training set | 960 MB |
| one SmolVLA run (3 saved steps) | 2.6 GB |
| one ACT run | 395 MB |

Install the driver, restart, then look at it.

```bash
sudo apt update
sudo ubuntu-drivers install
sudo reboot
```

```bash
nvidia-smi
```

Expected: a table with your GPU name, its memory and a driver version. **Check:** the GPU is listed.

| Symptom | Cause | Fix |
|---|---|---|
| `nvidia-smi: command not found` | no driver | install it, reboot |
| `couldn't communicate with the NVIDIA driver` | module not loaded, often Secure Boot | enroll the key at boot, or see Ubuntu's driver guide |

<!-- no-code: hardware facts and driver commands -->

## 2. Folders and repositories

=== "Idea"

    **In one line:** every script finds its files through two variables.

    ![Driver, Python environment, base model cache, datasets and the run folder](img/exp-pipeline-env.svg)

    | Variable | Holds | Written on this site as |
    |---|---|---|
    | `FT_ROOT` | environment, models, datasets, runs | `<ft>` |
    | `WORK_ROOT` | the repositories and the recordings | `<workdir>` |

    ```bash
    sudo apt install -y git curl
    echo 'export FT_ROOT=$HOME/ft' >> ~/.bashrc
    echo 'export WORK_ROOT=$HOME/workdir' >> ~/.bashrc
    source ~/.bashrc
    mkdir -p "$FT_ROOT" "$WORK_ROOT"
    cd "$WORK_ROOT"
    git clone https://github.com/mtbui2010/aiworker_robot
    git clone https://github.com/mtbui2010/robot_teleop
    git clone https://github.com/mtbui2010/vlaserve
    ```

    The scripts expect to sit **inside** `$FT_ROOT`. Copy them there.

    ```bash
    cp -r "$WORK_ROOT/aiworker_robot/experiments/sg2_1223" "$FT_ROOT/"
    cp -r "$WORK_ROOT/aiworker_robot/experiments/analysis" "$FT_ROOT/"
    ```

    **Check:** `ls "$FT_ROOT/sg2_1223/lib.sh" "$FT_ROOT/analysis/probe_ckpt.py"` prints both paths.

    | Symptom | Cause | Fix |
    |---|---|---|
    | a Python script reads a path starting with `$FT_ROOT` | the variable is not exported | `export FT_ROOT=...` in the same shell |
    | `lib.sh` looks in `/opt/ft` | same; this is its default | export `FT_ROOT` |
    | the scorer cannot open the URDF | `WORK_ROOT` wrong | it must hold `aiworker_robot/profile/ffw_sg2/` |

=== "Real code"

    ```bash linenums="2" title="experiments/sg2_1223/lib.sh, lines 2-5 (the folders under FT_ROOT)"
    --8<-- "experiments/sg2_1223/lib.sh:2:5"
    ```

## 3. The Python environment

**In one line:** one environment does export, training, scoring and serving. LeRobot is the Hugging Face library for robot data and
policies. All runs here used **LeRobot 0.6.1**.

| Package | Version on the training machine |
|---|---|
| Python | 3.12 |
| torch / torchvision | 2.10.0+cu128 / 0.25.0 |
| lerobot | 0.6.1 |
| transformers / peft / accelerate | 5.5.4 / 0.22.0 / 1.16.0 |
| datasets / pyarrow / av | 4.8.5 / 26.0.1 / 15.1.0 |
| torchcodec | 0.10.0 (see the failure table) |
| huggingface_hub / safetensors | 1.33.0 / 0.8.0 |
| numpy / scipy / num2words | 2.2.6 / 1.18.1 / 0.5.14 |
| opencv-python-headless | 4.13.0.92 |
| msgpack / fastapi / uvicorn (serving) | 1.2.4 / 0.168.1 / 0.57.0 |

**Step 1: conda.** Miniforge is the free conda installer of conda-forge. The machine used conda 26.9.4.

```bash
curl -L -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash "Miniforge3-$(uname)-$(uname -m).sh"
```

**Step 2: the environment.** This is the command that made it. `evdev` comes from conda, so no compiler is needed.

```bash
~/miniforge3/bin/conda create -y -p "$FT_ROOT/lerobot05" python=3.12 pip evdev -c conda-forge
export PY="$FT_ROOT/lerobot05/bin/python"
```

**Step 3: the packages.** The exact pip command was not logged. These lines are rebuilt from the installed package list.

```bash
"$PY" -m pip install torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cu128
"$PY" -m pip install "lerobot[smolvla,pi,training,peft]==0.6.1"
"$PY" -m pip install transformers==5.5.4 peft==0.22.0 accelerate==1.16.0 datasets==4.8.5 av==15.1.0 \
    torchcodec==0.10.0 num2words==0.5.14 numpy==2.2.6 opencv-python-headless==4.13.0.92
"$PY" -m pip install msgpack==1.2.4 fastapi==0.168.1 "uvicorn[standard]==0.57.0"
```

**Check:**

```bash
"$PY" -c "import torch, lerobot, transformers, peft; print(torch.__version__, torch.cuda.is_available(), lerobot.__version__, transformers.__version__, peft.__version__)"
ls "$FT_ROOT/lerobot05/bin/lerobot-train" "$FT_ROOT/lerobot05/bin/hf"
```

Expected: `2.10.0+cu128 True 0.6.1 5.5.4 0.22.0`, and both files exist.

| Symptom | Cause | Fix |
|---|---|---|
| `torch.cuda.is_available()` is `False` | a CPU build of torch, or the driver | install from the `cu128` index; check `nvidia-smi` |
| `Could not load libtorchcodec` ... `Falling back to 'pyav'` | no system FFmpeg libraries | harmless here: the configs say `video_backend: pyav` |
| `CERTIFICATE_VERIFY_FAILED` | a network that inspects TLS | point conda and pip at your network's CA file (`conda config --set ssl_verify <ca.pem>`, `PIP_CERT=<ca.pem>`) |
| PEFT warns about Transformers below 5.6 | the pinned pair | a warning only |

<!-- no-code: install commands; the repository holds no requirements file for this environment -->

## 4. Download the base models

=== "Idea"

    **In one line:** training starts from published weights. All later steps run **offline**, so download first.

    | Repository on Hugging Face | Used for | Needs an account |
    |---|---|---|
    | `lerobot/smolvla_base` | SmolVLA weights | no |
    | `HuggingFaceTB/SmolVLM2-500M-Video-Instruct` | the vision-language part of SmolVLA: config and tokenizer | no |
    | `lerobot/pi05_base` (14 GB) | pi0.5 only | no |
    | `google/paligemma-3b-pt-224` | pi0.5 tokenizer only | **yes**, accept its licence on the web page |

    ACT is trained from scratch and needs none of these (its image backbone: not verified whether it downloads at first use).

    ```bash
    export HF_HOME="$FT_ROOT/hf"
    HF="$FT_ROOT/lerobot05/bin/hf"
    "$HF" download lerobot/smolvla_base
    "$HF" download HuggingFaceTB/SmolVLM2-500M-Video-Instruct --exclude "*.safetensors" "onnx/*"
    ```

    Only for pi0.5:

    ```bash
    "$HF" auth login          # paste your own token; never put it in a script or a repository
    "$HF" download lerobot/pi05_base
    "$HF" download google/paligemma-3b-pt-224 --include "*.json" "tokenizer*"
    ```

    Expected: a progress bar per file, then the path of the snapshot folder.

    **Check:** `HF_HUB_OFFLINE=1 HF_HOME="$FT_ROOT/hf" "$HF" download lerobot/smolvla_base` prints a path without downloading.
    The real check is the smoke run of [section 7](#7-smoke-test).

    | Symptom | Cause | Fix |
    |---|---|---|
    | `401` or `GatedRepoError` | paligemma licence not accepted | accept it on its Hugging Face page, log in again |
    | at training, `LocalEntryNotFoundError` | a file is missing and the run is offline | download that repository without `--exclude` |
    | training looks in `~/.cache/huggingface` | `HF_HOME` not set | export it; `lib.sh` sets it to `$FT_ROOT/hf` |

    <!-- no-diagram: a list of downloads -->

=== "Real code"

    ```bash linenums="6" title="experiments/sg2_1223/lib.sh, lines 6-6 (offline variables)"
    --8<-- "experiments/sg2_1223/lib.sh:6:6"
    ```

<a id="commands-step-by-step"></a>

## 5. Build the dataset

**In one line:** the trainer reads LeRobot datasets, not raw recordings. Follow [The data](data.md), then come back.

| You need | Made in | Used by |
|---|---|---|
| `$FT_ROOT/data_1223/lerobot/sg2_1223_train` | [data, step 7](data.md#7-build-the-training-and-held-out-sets) | training |
| `$FT_ROOT/data_1223/lerobot/sg2_1223_heldout` | same | scoring |

**Check:** `ls "$FT_ROOT"/data_1223/lerobot/*/meta/info.json` prints one line per dataset.

<!-- no-code: the code is on the data page -->

## 6. Write the training configs

=== "Idea"

    **In one line:** a config is one JSON file that fixes a run, so it can be repeated. `lerobot-train --config_path=<file>` reads it.

    | Setting | SmolVLA | ACT | pi0.5 LoRA |
    |---|---|---|---|
    | start from | `lerobot/smolvla_base` | nothing | `lerobot/pi05_base` |
    | batch | 16 | 8 | 16 |
    | steps | 8000 | 20000 | 3000 |
    | state hidden in training | 50 % | 0 % | 50 % |
    | saved steps | 3000, 5000, 8000 | 6000, 20000 | 2000, 3000 |
    | camera names | renamed to `camera1..3` | `head`, `wrist_l`, `wrist_r` | `head`, `wrist_l`, `wrist_r` |

    ??? note "Details: why the configs are written by hand here"
        The script `sg2_1223/make_configs.py` copies older configs that are **not in the repository**. On a new machine, write the
        configs as below. Save the SmolVLA block as `$FT_ROOT/sg2_1223/base.json`. Keep the text `<ft>`: the script replaces it.

    ??? note "Details: base.json (SmolVLA, the settings of the real-data runs)"
        ```json
        {
         "dataset": {
          "repo_id": "local/sg2_1223_train",
          "root": "<ft>/data_1223/lerobot/sg2_1223_train",
          "video_backend": "pyav",
          "use_imagenet_stats": true,
          "image_transforms": {
           "enable": true,
           "max_num_transforms": 3,
           "random_order": false,
           "tfs": {
            "brightness": {"weight": 1.0, "type": "ColorJitter", "kwargs": {"brightness": [0.8, 1.2]}},
            "contrast": {"weight": 1.0, "type": "ColorJitter", "kwargs": {"contrast": [0.8, 1.2]}},
            "saturation": {"weight": 1.0, "type": "ColorJitter", "kwargs": {"saturation": [0.5, 1.5]}},
            "hue": {"weight": 1.0, "type": "ColorJitter", "kwargs": {"hue": [-0.05, 0.05]}},
            "sharpness": {"weight": 1.0, "type": "SharpnessJitter", "kwargs": {"sharpness": [0.5, 1.5]}},
            "affine": {"weight": 0.0, "type": "RandomAffine", "kwargs": {"degrees": [-5.0, 5.0], "translate": [0.05, 0.05]}}
           }
          },
          "eval_split": 0.0
         },
         "policy": {
          "type": "smolvla",
          "device": "cuda",
          "push_to_hub": false,
          "pretrained_path": "lerobot/smolvla_base",
          "chunk_size": 50,
          "n_action_steps": 50,
          "load_vlm_weights": true,
          "input_features": {
           "observation.state": {"type": "STATE", "shape": [16]},
           "observation.images.camera1": {"type": "VISUAL", "shape": [3, 480, 848]},
           "observation.images.camera2": {"type": "VISUAL", "shape": [3, 640, 480]},
           "observation.images.camera3": {"type": "VISUAL", "shape": [3, 640, 480]}
          }
         },
         "seed": 1001,
         "batch_size": 16,
         "steps": 8000,
         "save_freq": 1000,
         "log_freq": 20,
         "num_workers": 4,
         "eval_steps": 0,
         "tolerance_s": 0.0001,
         "use_policy_training_preset": true,
         "rename_map": {
          "observation.images.head": "observation.images.camera1",
          "observation.images.wrist_l": "observation.images.camera2",
          "observation.images.wrist_r": "observation.images.camera3"
         },
         "job_name": "smolvla_1223_s1",
         "output_dir": "<ft>/sg2_1223/runs/smolvla_1223_s1",
         "wandb": {"enable": false}
        }
        ```

        `use_policy_training_preset` takes the optimizer and learning-rate schedule of the policy type, so none is written here.

    Now derive the other configs. Save this as `$FT_ROOT/sg2_1223/my_configs.py`.

    ```python
    """Write the run configs from base.json (SmolVLA): two seeds, ACT, pi0.5 LoRA and a short smoke run."""
    import copy
    import json
    import os

    FT = os.environ['FT_ROOT']
    HERE = FT + '/sg2_1223'
    base = json.loads(open(HERE + '/base.json').read().replace('<ft>', FT))

    def write(name, seed, **changes):
        cfg = copy.deepcopy(base)
        cfg.update(seed=seed, job_name=name, output_dir='%s/runs/%s' % (HERE, name), **changes)
        with open('%s/%s.json' % (HERE, name), 'w') as out:
            json.dump(cfg, out, indent=2)
        print('wrote', name)

    write('smolvla_1223_s1', 1001)
    write('smolvla_1223_s2', 1002)
    write('smoke_smolvla', 1000, steps=20, save_freq=20, log_freq=1)

    act = dict(type='act', device='cuda', push_to_hub=False, chunk_size=50, n_action_steps=50)
    write('act_1223_s1', 1001, policy=act, batch_size=8, steps=20000, save_freq=2000, log_freq=100, rename_map={})

    # pi0.5: the robot's own camera names, LoRA of rank 16 on the attention q and v of vision, language and action expert
    shapes = base['policy']['input_features']
    features = {'observation.state': shapes['observation.state']}
    for number, camera in enumerate(('head', 'wrist_l', 'wrist_r'), 1):
        features['observation.images.' + camera] = shapes['observation.images.camera%d' % number]
    pi05 = dict(type='pi05', device='cuda', push_to_hub=False, pretrained_path='lerobot/pi05_base', chunk_size=50,
                n_action_steps=50, dtype='bfloat16', gradient_checkpointing=True, input_features=features,
                output_features={'action': {'type': 'ACTION', 'shape': [16]}})
    targets = (r'(.*\.gemma_expert\..*\.self_attn\.(q|v)_proj|.*paligemma\.model\.language_model\..*\.self_attn\.(q|v)_proj'
               r'|.*vision_tower\..*\.self_attn\.(q|v)_proj|model\.(action_in_proj|action_out_proj|time_mlp_in|time_mlp_out))')
    peft = dict(method_type='LORA', r=16, lora_alpha=32, target_modules=targets, full_training_modules=[])
    write('pi05_1223_s1', 1001, policy=pi05, peft=peft, steps=3000, save_freq=500, rename_map={})
    ```

    ```bash
    cd "$FT_ROOT/sg2_1223"
    "$PY" my_configs.py
    ```

    Expected: `wrote smolvla_1223_s1` and one such line for each of the other four files.
    The short pi0.5 form here was **not** trained as written; the trained config held the same values plus every default.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `KeyError: 'FT_ROOT'` | not exported | section 2 |
    | `output_dir ... already exists` at training | an earlier try | move that folder away, or use a new name |

    <!-- no-diagram: the table compares the three configs -->

=== "Real code"

    ```python linenums="14" title="experiments/sg2_1223/make_configs.py, lines 14-18 (what changes from a template)"
    --8<-- "experiments/sg2_1223/make_configs.py:14:18"
    ```

=== "Config"

    The committed run file, read, not run.

    ```json linenums="129" title="experiments/sg2_1223/smolvla_1223_s1.json, lines 129-142 (run name, seed, batch, steps)"
    --8<-- "experiments/sg2_1223/smolvla_1223_s1.json:129:142"
    ```

    ```json linenums="194" title="experiments/sg2_1223/smolvla_1223_s1.json, lines 194-198 (camera rename)"
    --8<-- "experiments/sg2_1223/smolvla_1223_s1.json:194:198"
    ```

## 7. Smoke test

=== "Idea"

    **In one line:** 20 steps find a wrong path or a missing file in minutes, not after an hour.

    `lib.sh` is sourced by the queue. It sets the offline variables and gives three helpers.

    | Helper | Does |
    |---|---|
    | `guarded NAME HOURS DROP SAVE_STEPS` | trains `sg2_1223/NAME.json` under the guards |
    | `evaluate CHECKPOINT OUT.json` | scores one checkpoint; skipped when the file exists |
    | `wait_gpu` | waits until other jobs hold little GPU memory |

    ```bash
    cd "$FT_ROOT"
    bash -c 'source "$FT_ROOT/sg2_1223/lib.sh"; mkdir -p "$HERE/runs" "$HERE/eval"
      wait_gpu; guarded smoke_smolvla 0.5 0.5 20
      evaluate "$HERE/runs/smoke_smolvla/checkpoints/000020/pretrained_model" "$FT/smoke_eval.json"'
    ```

    Expected: a status line `train smoke_smolvla exit 0, peak GPU ... MiB`, then `eval done smoke_eval`.

    **Check:** the smoke score is bad (20 steps learn little); it only has to exist. Do not put it into `eval/`.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `Failed to connect to bus` | `systemd-run --user` needs a user session | log in normally, or `loginctl enable-linger $USER` |
    | `GPU holds ... MiB > 7000, waiting` | another program uses the GPU | wait, or set `GPU_FREE_MAX` |
    | `eval failed, see ...` | read that log | often a missing download or `WORK_ROOT` |

    The repository also has `sg2_1223/smoke.sh`. It compares with checkpoints of earlier rounds, so it fails on a new machine.

    <!-- no-diagram: one short command and a table of helpers -->

=== "Real code"

    ```bash linenums="2" title="experiments/sg2_1223/lib.sh, lines 2-12 (environment and limits)"
    --8<-- "experiments/sg2_1223/lib.sh:2:12"
    ```

<a id="the-training-queue-and-its-guards"></a>

## 8. Train a queue

=== "Idea"

    **In one line:** one GPU trains one run at a time. A queue runs them one after another and scores each.

    ![Queue: wait for the GPU, train under a guard, score, write results](img/exp-pipeline-queue.svg)

    | Guard | Value | Effect |
    |---|---|---|
    | start a step | other jobs hold at most 7000 MiB (`GPU_FREE_MAX`) | waits up to 6 h |
    | GPU limit | 22000 MiB (`GPU_LIMIT_MIB`); 23200 for the vision LoRA queues | stops **our** training |
    | RAM floor | under 5000 MiB available | stops our training |
    | RAM cap | 40 GB scope, no swap | the kernel limits the process |
    | time cap | hours per run (`timeout`) | interrupt, then kill after 120 s |
    | `STOP` file | `<ft>/sg2_1223/STOP` | ends the queue |

    The guard never stops another person's job.

    `sg2_1223/chain.sh` is the queue that was used. It also scores checkpoints of **earlier rounds**, so on a new machine it
    stops with `chain FAILED`. Save this shorter queue as `$FT_ROOT/sg2_1223/my_queue.sh`.

    ```bash
    #!/usr/bin/env bash
    # SmolVLA seeds 1 and 2, then ACT seed 1; every saved step is scored into results.md
    set -euo pipefail
    source "$FT_ROOT/sg2_1223/lib.sh"
    mkdir -p "$HERE/runs" "$HERE/eval"
    exec 9> "$HERE/.chain.lock"
    flock -n 9 || { say "another queue is running"; exit 1; }
    cd "$FT"

    # score NAME LABEL SEED STEP...
    score() {
        local name=$1 label=$2 seed=$3 step
        shift 3
        for step in "$@"; do
            evaluate "$HERE/runs/$name/checkpoints/$(printf %06d "$step")/pretrained_model" "$HERE/eval/${label}__${seed}__${step}.json"
            "$PY" "$HERE/make_results.py"
        done
    }

    for s in 1 2; do
        wait_gpu
        guarded "smolvla_1223_s$s" 2.5 0.5 3000,5000,8000
        score "smolvla_1223_s$s" smolvla-1223 "$((1000 + s))" 3000 5000 8000
    done
    wait_gpu
    guarded act_1223_s1 3.5 0 6000,20000
    score act_1223_s1 act-1223 1001 6000 20000
    say "queue done: $HERE/results.md"
    ```

    ```bash
    cd "$FT_ROOT"
    nohup bash sg2_1223/my_queue.sh > sg2_1223/my_queue.out 2>&1 &
    ```

    To survive a closed session, run it as a user service instead.

    ```bash
    systemd-run --user --unit=sg2-queue --setenv=FT_ROOT="$FT_ROOT" --setenv=WORK_ROOT="$WORK_ROOT" \
        bash "$FT_ROOT/sg2_1223/my_queue.sh"
    ```

    Stop it with `touch "$FT_ROOT/sg2_1223/STOP"`. Delete that file before the next start.

    **What you should see** in `sg2_1223/logs/status.log` (real lines of this project):

    ```text
    2026-12-23 17:36:06 train smolvla_1223_s1 start (39 GB free)
    2026-12-23 18:46:42 train smolvla_1223_s1 exit 0, peak GPU 8117 MiB, 35 GB free
    2026-12-23 20:10:51 eval done smolvla-1223__1001__8000
    2026-12-23 21:54:30 train act_1223_s1 exit 0, peak GPU 11333 MiB, 31 GB free
    ```

    **Check:** `ls "$FT_ROOT"/sg2_1223/runs/*/checkpoints/*/pretrained_model/model.safetensors` lists one file per saved step.

    | Symptom | Cause | Fix |
    |---|---|---|
    | exit 97, `guard: GPU memory ...` | another job grew | free the GPU, move the half-made run folder away, start again |
    | `guard: RAM available ...` | several model processes at once | run one at a time (`docs/vla_lessons.md`, lesson 9) |
    | exit 124 | the time cap | raise the hours for your GPU |
    | exit 98 | a `STOP` file | delete it |

    ??? note "Details: state hiding, what `DROP` means"
        The policy tends to copy "where my arm is now" instead of looking. In training only, the joint state is replaced by its
        mean half of the time.

        ![State hiding: in half of the training samples the policy gets the mean state](img/exp-pipeline-hide.svg)

        | SmolVLA, 8 held-out demos of 12-18, step 3000 | Seeds | Grasp error |
        |---|---|---|
        | hidden 50 % | 4 | 0.057-0.062 rad |
        | not hidden | 3 | 0.087-0.095 rad |

        It did not help pi0.5 (one seed). Source: `docs/vla_lessons.md`, section 2.

=== "Real code"

    ```bash linenums="35" title="experiments/sg2_1223/lib.sh, lines 35-50 (guarded)"
    --8<-- "experiments/sg2_1223/lib.sh:35:50"
    ```

    ```python linenums="19" title="experiments/sg2_1223/train_statedrop.py, lines 19-24 (state hiding)"
    --8<-- "experiments/sg2_1223/train_statedrop.py:19:24"
    ```

## 9. Watch a run

**In one line:** a bad run shows early. Do not wait 70 minutes to learn it.

| Look at | Command |
|---|---|
| queue events | `tail -f "$FT_ROOT/sg2_1223/logs/status.log"` |
| loss lines | `tr '\r' '\n' < "$FT_ROOT/sg2_1223/logs/smolvla_1223_s1.log" \| grep -a ' step:' \| tail -5` |
| GPU | `watch -n 5 nvidia-smi` |
| alerts | `"$PY" "$WORK_ROOT/robot_teleop/tools/train_monitor.py" "$FT_ROOT/sg2_1223/logs/smolvla_1223_s1.log" --total-steps 8000 --no-kill` |

Always pass `--no-kill`: without it the monitor can stop processes by itself.

Real log lines of `smolvla_1223_s1` (shortened):

```text
num_learnable_params=99880992 (100M)
step:20 ... loss:3.786 grdn:14.013 lr:4.3e-06 updt_s:0.359 data_s:0.333 ... mem_gb:5.88
step:60 ... loss:1.865 grdn:7.050  lr:1.9e-05 updt_s:0.331
step:8K ... loss:0.087 grdn:0.792  lr:2.5e-06 updt_s:0.335
```

| Word | Meaning | Healthy here |
|---|---|---|
| `loss` | training error | from about 3.8 down to about 0.09 |
| `grdn` | size of the gradient | falls below 1 |
| `lr` | learning rate | rises, then falls to 2.5e-06 |
| `updt_s`, `data_s` | seconds to update and to load data | about 0.33 and 0.06 |

| Symptom | Cause | Fix |
|---|---|---|
| `data_s` much larger than `updt_s` | slow disk or CPU | keep data on a local SSD, check `num_workers` |
| no new line for many minutes | hung process | create `STOP`, read the end of the log |

A low loss does **not** mean a good policy. Only the score on held-out episodes, and the robot, tell.

<!-- no-code: log commands; the monitor tool is in robot_teleop -->

## 10. Score offline

=== "Idea"

    **In one line:** to compare runs without a robot. The policy sees one recorded moment and predicts a chunk. We compare where the
    hand would go.

    ![Score: take a held-out moment, ask the policy, convert joints to hand position, measure the distance](img/exp-pipeline-score.svg)

    The queue already scores. To score one checkpoint by hand:

    ```bash
    export HF_HOME="$FT_ROOT/hf" HF_HUB_OFFLINE=1
    "$PY" "$FT_ROOT/sg2_1223/eval_1223.py" \
        "$FT_ROOT/sg2_1223/runs/smolvla_1223_s1/checkpoints/008000/pretrained_model" "$FT_ROOT/one.json"
    ```

    Expected (real output of this command for the step 8000 checkpoint of seed 1):

    ```text
    old grasp 0.061 rad (average pose 0.107, n=8) | g100 2.9 cm (n=7) g80 2.1 cm (n=7) g60 1.8 cm (n=8) g49 3.5 cm (n=8) h20 3.3 cm (n=8) h10 2.6 cm (n=8)
    new grasp 0.087 rad (average pose 0.158, n=6) | g100 4.6 cm (n=6) g80 2.6 cm (n=6) g60 5.2 cm (n=6) g49 5.0 cm (n=6) h20 4.7 cm (n=6) h10 3.9 cm (n=6)
    ```

    | Column | Meaning |
    |---|---|
    | `old`, `new` | the 8 held-out episodes of the first recording day, the 6 of the second |
    | `g100` ... `g49` | left hand, asked that many frames before the grasp; `g49` (3.3 s) is the headline |
    | `h20`, `h10` | right hand, before the hand-over |
    | `grasp rad` | mean error of the 7 left-arm joints at the grasp |
    | `average pose` | the error when always answering the mean pose: the trivial baseline |

    | Question | Answer |
    |---|---|
    | Why held out? | training episodes score 1.8 cm, held out 3.6 / 4.7 cm (`docs/vla_lessons.md`, section 6) |
    | Why cm, not radians? | the same joint error can be 1.6 cm or 3.9 cm at the gripper (lesson 14) |
    | How many draws? | SmolVLA 8 (it samples), ACT 1 (deterministic) |
    | How big is noise? | gaps under about 0.5 cm are noise; most rows have 1 to 3 seeds |
    | What is not covered? | whether the robot succeeds; the hand position comes from the URDF, not checked on the robot |

    All rows together: `"$PY" "$FT_ROOT/sg2_1223/make_results.py"` writes `sg2_1223/results.md` from the files
    `eval/<label>__<seed>__<step>.json`.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `no checkpoint ...` | wrong step number | the folder name has 6 digits |
    | out of range episode numbers | your held-out set is not 8 + 6 | edit `groups` in `eval_1223.py` ([data](data.md#7-build-the-training-and-held-out-sets)) |

=== "Real code"

    ```python linenums="75" title="experiments/sg2_1223/eval_1223.py, lines 75-98 (main)"
    --8<-- "experiments/sg2_1223/eval_1223.py:75:98"
    ```

## 11. Variants

=== "Idea"

    **In one line:** each variant changes one thing, to learn whether it helps. Run the base recipe first.

    | Variant | Change | Trainer | Peak GPU, time (8000 steps) |
    |---|---|---|---|
    | fp32 expert | the action expert trains in float32 | `plan/train_fp32rel.py`, `FP32=1 REL=0` | 8.8 GB, 66 min |
    | relative actions | target minus the joint state at chunk start; grippers absolute | same, `FP32=1 REL=1` | 8.8 GB, 66 min |
    | vision LoRA | rank-16 adapters on the vision part | `plan/train_lora.py` | 9 to 11 GB, about 2 h 15 min |
    | pi0.5 LoRA | another policy type | `train_save_at.py` with `pi05_1223_s1.json` | about 17.8 GB, about 4.4 h (estimate from 3388 steps in 5 h) |

    A relative run, with its scorer:

    ```bash
    cd "$FT_ROOT"
    export HF_HOME="$FT_ROOT/hf" HF_HUB_OFFLINE=1
    "$PY" sg2_1223/plan/config_fp32rel.py smolvla_rel_real_s1 1001 all 8000
    FP32=1 REL=1 STATE_DROP_P=0.5 SAVE_STEPS=8000 \
        "$PY" sg2_1223/plan/train_fp32rel.py --config_path=sg2_1223/plan/configs/smolvla_rel_real_s1.json
    "$PY" sg2_1223/plan/eval_fp32rel.py \
        sg2_1223/plan/runs/smolvla_rel_real_s1/checkpoints/008000/pretrained_model sg2_1223/eval/rel-real__1001__8000.json
    ```

    Create `sg2_1223/plan/configs` first (`mkdir -p`). `config_fp32rel.py` reads `sg2_1223/smolvla_1223_s1.json` from section 6.
    These direct calls have **no guards**; the project ran them through `plan/chain_fp32rel.sh`.

    pi0.5, guarded (start only while other jobs hold at most 3.5 GB):

    ```bash
    bash -c 'source "$FT_ROOT/sg2_1223/lib.sh"; GPU_FREE_MAX=3500; cd "$FT"; wait_gpu; guarded pi05_1223_s1 6 0.5 2000,3000'
    ```

    | Symptom | Cause | Fix |
    |---|---|---|
    | assertion `a trainable weight is not float32` | the cast did not apply | keep LeRobot at 0.6.1 |
    | a `plan/chain_*.sh` queue waits for ever | it waits for the lock of another chain | check which queue holds `plan/.chain.lock` |

    Results of each variant are on [model changes](model-changes.md).

    <!-- no-diagram: the table compares the variants -->

=== "Real code"

    ```python linenums="15" title="experiments/sg2_1223/plan/train_fp32rel.py, lines 15-19 (the FP32 and REL switches)"
    --8<-- "experiments/sg2_1223/plan/train_fp32rel.py:15:19"
    ```

## 12. Merge a LoRA

=== "Idea"

    **In one line:** a server loads one full checkpoint. An adapter alone, or an adapter it does not know, gives wrong behaviour.

    | Kind | Saved as | Before serving |
    |---|---|---|
    | pi0.5 LoRA (PEFT) | `adapter_model.safetensors` | merge with `analysis/merge_lora.py` |
    | SmolVLA vision LoRA (`lora.py`) | extra `vision_lora` keys inside `model.safetensors` | must be merged; **see the warning** |

    ```bash
    "$PY" "$FT_ROOT/analysis/merge_lora.py" \
        "$FT_ROOT/sg2_1223/runs/pi05_1223_s1/checkpoints/003000/pretrained_model" \
        "$FT_ROOT/sg2_1223/merged/pi05_1223_s1/pretrained_model"
    ```

    It runs on the CPU. Expected: one line `merged <adapter folder> -> <out folder> [... 'model.safetensors' ...]`.

    !!! warning "SmolVLA vision LoRA: the merge script is missing"
        A loader without `lora.install()` **silently ignores** the adapter and runs the base vision part. vlaserve is such a
        loader. The project served merged folders (`sg2_1223/merged/...`), but the script that made them is **not in the
        repository**. From `lora.py`, a merged weight is `W + up.weight @ down.weight` for each adapted layer. Do not serve a
        vision-LoRA checkpoint until you have merged it and checked that its score equals the unmerged one.

    | Symptom | Cause | Fix |
    |---|---|---|
    | merged model scores like the base recipe | the adapter was not merged | compare with `eval_1223.py` on both folders |
    | server cannot find the processors | only weights were saved | copy the `policy_*` files, as the script does |

    <!-- no-diagram: the table gives the two kinds of adapter -->

=== "Real code"

    ```python linenums="16" title="experiments/analysis/merge_lora.py, lines 16-25 (merge and copy the processors)"
    --8<-- "experiments/analysis/merge_lora.py:16:25"
    ```

## 13. Serve with vlaserve

=== "Idea"

    **In one line:** the robot code does not load the policy. A policy server holds it on the GPU and answers requests. `vlaserve` is
    that server. An **alias** is a short name for a checkpoint.

    ![Serve and run: alias, server, skill, arms](img/exp-pipeline-serve.svg)

    | Step | Command |
    |---|---|
    | install the server | `"$PY" -m pip install --no-deps -e "$WORK_ROOT/vlaserve"` then `"$PY" -m pip install httpx pyyaml huggingface_hub pillow` |
    | list aliases | `"$PY" -m vlaserve.cli list` |
    | describe a model, no GPU | `"$PY" -m vlaserve.cli inspect <alias>` |
    | serve | `"$PY" -m vlaserve.cli serve <alias> --port 11450` |

    First the robot profile, the list of camera and joint names. Save it as `~/.config/vlaserve/sg2-bin.yaml`.

    ??? note "Details: sg2-bin.yaml"
        ```yaml
        name: sg2-bin
        fps: 15
        # policy camera name: robot camera name (the frames are sent as captured; wrists already turned 90 deg like the export)
        cameras:
          head: head
          wrist_l: wrist_l
          wrist_r: wrist_r
        state_dim: 16
        action_dim: 16
        action_names: [arm_l_joint1, arm_l_joint2, arm_l_joint3, arm_l_joint4, arm_l_joint5, arm_l_joint6, arm_l_joint7, gripper_l_joint1,
                       arm_r_joint1, arm_r_joint2, arm_r_joint3, arm_r_joint4, arm_r_joint5, arm_r_joint6, arm_r_joint7, gripper_r_joint1]
        ```

    Then the alias, in `~/.config/vlaserve/models.yaml`. Write full paths.

    ```yaml
    models:
      sg2-smolvla-1223:
        source: <ft>/sg2_1223/runs/smolvla_1223_s2/checkpoints/008000/pretrained_model
        description: SmolVLA, real demos, state hidden 50%, step 8000. Prompt "bin the green bottle".
        profile: /home/<user>/.config/vlaserve/sg2-bin.yaml
      sg2-smolvla-rel:    # only for vla_bin_mix: your relative-action model
        source: <ft>/sg2_1223/plan/runs/<relative run>/checkpoints/008000/pretrained_model
        description: SmolVLA, relative actions. Prompt "bin the green bottle".
        profile: /home/<user>/.config/vlaserve/sg2-bin.yaml
    ```

    SmolVLA uses the same profile: the rename to `camera1..3` happens inside its own preprocessor.

    ```bash
    cd "$WORK_ROOT/vlaserve"
    HF_HOME="$FT_ROOT/hf" HF_HUB_OFFLINE=1 "$PY" -m vlaserve.cli serve sg2-smolvla-1223 --port 11450
    ```

    In a second terminal:

    ```bash
    curl -s http://127.0.0.1:11450/health
    ```

    Expected: JSON with `"status": "ok"` and the loaded model in `models`.

    | Checkpoint kind | Extra step |
    |---|---|
    | absolute, relative, ACT | none: the relative and absolute processor steps are saved in the checkpoint |
    | one model that reports absolute or relative per chunk (`phase-self`) | `"$PY" sg2_1223/plan/serve_phase_self.py <checkpoint> <out folder>`, serve the out folder (writes `action_decode.json`; vlaserve commit `2d46d06` or newer) |
    | pi0.5 LoRA, vision LoRA | merge first ([section 12](#12-merge-a-lora)) |
    | fp32 expert | none, but `docs/vla_bin.md` says vlaserve loads the expert as bfloat16, not as it was scored |

    | Symptom | Cause | Fix |
    |---|---|---|
    | `LocalEntryNotFoundError` | offline and a base file is missing | section 4, same `HF_HOME` |
    | `address already in use` | a server runs on 11450 | use it, or take another port |
    | `HTTP 400` from `/v1/act` | wrong camera names or state size | check the profile |
    | out of memory | a training holds the GPU | serve after it, or on another GPU |

    pi0.5 used 9.7 GB and about 195 ms per chunk to serve. SmolVLA serving memory: not measured here.

    vlaserve has no access control. By default this command listens on this PC only (`127.0.0.1`). `--host 0.0.0.0` opens it
    to the network: only on a private robot network.

=== "Real code"

    ```python linenums="14" title="experiments/sg2_1223/plan/serve_phase_self.py, lines 14-23 (the folder for a phase-self checkpoint)"
    --8<-- "experiments/sg2_1223/plan/serve_phase_self.py:14:23"
    ```

## 14. Run on the robot

=== "Idea"

    **In one line:** the skill `vla_bin` reads cameras and joints, asks the server, checks every action and sends it to the arms.
    Details and limits: [Real robot](real-robot.md). Robot bring-up: [Set up](../30-software/setup.md#12-the-real-robot).

    | Before you start | Check |
    |---|---|
    | the dashboard runs (`make run` in `aiworker_robot`, no `SIM=`) | `make status` answers |
    | nothing else drives the arms; the leader follow is **off** | ask the person at the robot |
    | arms at a start pose of the training data (`ready_back`, lift -0.25 m) | the skill refuses otherwise |
    | the server answers | `curl -s http://127.0.0.1:11450/health` |
    | **Connections -> AI**, card `vla`: your server URL and alias | the default alias is `sg2-bin` |
    | a person holds the E-STOP, power can be cut | always |

    Type in the dashboard command box:

    | Order | Command | What happens |
    |---|---|---|
    | 1 | `vla_bin::inputs="bin the green bottle", execute=False, log=<folder>` | reads and asks, sends nothing |
    | 2 | press **Arm**, then `vla_bin::inputs="bin the green bottle", seconds=20, require_done=False, log=<folder>` | a short real run |
    | 3 | `vla_bin::inputs="bin the green bottle", log=<folder>` | a full run, at most 70 s |

    The prompt must be the one the model was trained on. `end.txt` in the log folder says why a run ended.

    !!! danger "A dead or hung API does not disarm"
        The motion service has no heartbeat from the API. It stays armed. Use the E-STOP or cut power.

    Two policies switched by task phase use one server that holds both:

    ```bash
    "$PY" -m vlaserve.cli serve sg2-smolvla-1223 sg2-smolvla-rel --port 11450
    ```

    Then `vla_bin_mix::bin the green bottle`, dry run first. Both aliases must be in `models.yaml`.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `the arms are not at a start pose` | another start pose | move to `ready_back` |
    | run stops: target too far | jump stop, 0.6 rad | arms hold; read `steps.csv` |
    | `not armed` or no motion | motion service disarmed | a person presses **Arm** |
    | `vlaserve client not found` | client not importable where the agent runs | keep `vlaserve` next to `aiworker_robot`, or set `AIWORKER_VLASERVE_DIR` |
    | a silent camera stops the run | a camera topic is down | restart the camera on the robot |

    ??? note "Details: first real runs, 2026-12-28"
        2 to 13 runs per model. Too few to rank them. The outcome labels were assigned by an AI agent from recorded images, not
        by a person. See `docs/vla_lessons.md`, section 11.

    <!-- no-diagram: the diagram of section 13 shows the run; the tables give the order -->

=== "Real code"

    ```python linenums="94" title="aiworker_robot/skills/vla_bin.py, lines 94-114 (start_pose_problems)"
    --8<-- "aiworker_robot/skills/vla_bin.py:94:114"
    ```

    ```python linenums="117" title="aiworker_robot/skills/vla_bin.py, lines 117-125 (limit_action)"
    --8<-- "aiworker_robot/skills/vla_bin.py:117:125"
    ```

## 15. Add a new variant

=== "Idea"

    **In one line:** a result counts only if one thing changed and the scoring did not.

    ![New variant: build the set, write the config, wrap the trainer, smoke, queue](img/exp-pipeline-variant.svg)

    | Step | Do this | Copy from |
    |---|---|---|
    | 1. data | write a `build_*.py`; keep the held-out set unchanged | `sg2_1223/build_p119.py` |
    | 2. config | change only dataset, name, seed, steps | `sg2_1223/plan/config_fp32rel.py` |
    | 3. trainer | wrap `lerobot-train`, do not patch the library | `sg2_1223/train_statedrop.py` |
    | 4. scorer | score the served form (absolute joints) | `sg2_1223/plan/eval_lora_rel.py` |
    | 5. smoke | 60 steps plus scoring before the real run | `sg2_1223/plan/chain_p119.sh` |
    | 6. queue | seed 1001 of every kind first, then seed 1002 | `sg2_1223/plan/chain_p119.sh` |
    | 7. results | rows are `eval/<label>__<seed>__<step>.json` | `sg2_1223/make_results.py` |

    ??? note "Details: rules learned the hard way"
        - Read the [ledger](https://github.com/mtbui2010/aiworker_robot/blob/main/docs/vla_lessons.md) before proposing an idea.
        - Fix the scored step before looking: checkpoints of one long run swung between 0.057 and 0.105 rad.
        - Estimate time from a measured step time.
        - The `p119` queue (absolute, relative, phase actions on 119 episodes) is **still running** (2026-12-29).
          Only the absolute run of seed 1001 is scored: see [model changes](model-changes.md#runs-on-119-episodes).

=== "Real code"

    ```bash linenums="78" title="experiments/sg2_1223/plan/chain_p119.sh, lines 78-89 (queue order)"
    --8<-- "experiments/sg2_1223/plan/chain_p119.sh:78:89"
    ```

## Sources and status

!!! note "How far this page was checked"
    **The commands on this page were not run while writing it** (no robot, no GPU, no install). Versions, outputs and times
    were read from the training machine of this project. The training configs below were parsed by LeRobot 0.6.1 on the CPU.
    The scripts in `experiments/` were copied from that machine and **not re-run after the copy**.

| Item | State |
|---|---|
| Code shown from | `experiments/sg2_1223/`, `experiments/analysis/merge_lora.py`, `aiworker_robot/skills/vla_bin.py` |
| Cited | `docs/vla_lessons.md`, `docs/vla_bin.md` |
| Not run | every command on this page |
| Not in the repository | the script that merged the SmolVLA vision LoRA |
| No result yet (2026-12-29) | the `p119` queue, except absolute seed 1001 |

<!-- no-code: sources list -->
