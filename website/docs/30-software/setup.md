# Set up the AI Worker package, from a bare Ubuntu PC

**Level: Use.** For anyone setting up a new PC. Read the warning first, then go section by section.

**In one sentence:** go from an empty Ubuntu PC and an assembled FFW-SG2 to a simulator you can drive, then the real robot.

!!! warning "Read this first"
    - `make run` **without** `SIM=` talks to the **real robot**. For a simulator write `SIM=mujoco` or `make sim`.
    - The motion service starts **DISARMED**. Only a person presses **Arm**.
    - Keep the robot network private. Always have a way to cut the robot's power.
    - **Not run:** the commands on this page were not run while writing it. Quoted output comes from earlier log files. `make help` is the one exception.

| Word | Meaning |
|---|---|
| Container | a closed Linux environment run by Docker; all robot software runs inside one |
| Image | the template a container is made from |
| venv | a private folder of Python packages |
| ROS 2 | the robot's messaging system; **Humble** and **Jazzy** are two releases |
| Skill | one thing the robot can do, run by name |
| `<workdir>` | the one folder that holds all the repositories |

Order of work:

![From a bare PC to the real robot](img/exp-setup-bare.svg)

*Teal: the folder layout everything depends on. Orange: real hardware, last.*

Run modes and `make` internals are also in the [demo page](https://mtbui2010.github.io/robot_agent/60-demos/aiworker-robot/).

## 1. Check the PC

=== "Idea"

    **Why:** a full disk or a missing GPU shows up late, in the middle of a long build.

    | Need | Amount | Source |
    |---|---|---|
    | OS | Ubuntu 24.04 (the PC used here runs 24.04.5). Other releases: not verified | this PC |
    | Disk, MuJoCo sim | image about 3 GB, venvs about 0.5 GB, robot model about 240 MB | `mk/container.mk`, `fetch_models.sh` |
    | Disk, Isaac Sim | about 29 GB more | `docs/isaac.md`, the install notice |
    | Disk, recordings | about 70-130 MB per demonstration (60 episodes = 7.7 GB, 33 = 4.3 GB) | measured on two datasets |
    | GPU | NVIDIA. Needed for Isaac and for serving a policy (about 10 GB of GPU memory for pi0.5). MuJoCo without a GPU: not verified | `docs/isaac.md`, `docs/vla_bin.md` |
    | RAM, CPU | not verified | - |
    | Network | internet for the install; one cable to the robot | - |
    | Time | not measured. The first build downloads several GB | - |

    ```bash
    lsb_release -ds          # Ubuntu release
    df -h ~                  # free disk
    nproc; free -h           # CPU cores, memory
    lspci | grep -i nvidia   # is there an NVIDIA GPU
    ```

    **Check:** `lspci` prints a line with `NVIDIA` if you have a GPU.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    The sizes `make` prints before a build:

    ```make linenums="38" title="aiworker_robot/mk/container.mk, lines 38-40 (sizes)"
    --8<-- "mk/container.mk:38:40"
    ```

## 2. Install the host packages

**Why:** the host only needs tools to fetch code and to call Docker. ROS 2 is **not** needed on the host.

| Package | Used for |
|---|---|
| `git`, `curl` | clone, download |
| `make` | every command in these pages |
| `python3`, `python3-yaml` | `make` reads ports and the robot declaration with Python |
| `python3-numpy`, `python3-pil` | `make test` on the host |

```bash
sudo apt-get update
sudo apt-get install -y git curl make python3 python3-yaml python3-numpy python3-pil
```

**You should see:** Expected: `apt-get` ends without `E:` lines.

**Check:**

```bash
git --version; make --version | head -1; python3 -c 'import yaml, numpy, PIL; print("ok")'
```

The last command prints `ok`. This package list was not tried on a bare PC.

<!-- no-code: host packages only, no repository file lists them -->

## 3. NVIDIA driver

**Why:** the container, Isaac and the policy server use the GPU. Skip this section on a PC without one.

```bash
sudo ubuntu-drivers install
sudo reboot
nvidia-smi
```

**You should see:** Expected: a table with the GPU name and a driver version. The PC used here runs driver `580.178.04`. The minimum version is not verified.

Vendor guide (not tried here): [Ubuntu: install NVIDIA drivers](https://documentation.ubuntu.com/server/how-to/graphics/install-nvidia-drivers/).

| Symptom | Likely cause | Fix |
|---|---|---|
| `nvidia-smi: command not found` | driver not installed | run `sudo ubuntu-drivers devices`, then install the recommended package |
| `couldn't communicate with the NVIDIA driver` | no reboot, or Secure Boot blocks the module | reboot; enroll the key or turn Secure Boot off |

<!-- no-code: vendor commands only -->

## 4. Docker

**Why:** the image, the container and the sims are all Docker.

These are Docker's own commands ([Install on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)). They were not run here; follow the vendor page if they differ.

```bash
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Allow your user to run Docker without `sudo` ([post-install](https://docs.docker.com/engine/install/linux-postinstall/)). This gives the user root-level power on the PC.

```bash
sudo usermod -aG docker $USER
# log out and in again, then:
docker run --rm hello-world
docker compose version
```

**You should see:** Expected: `Hello from Docker!` and a Compose version. The PC used here has Docker 29.10.1 and Compose 5.8.1.

With a GPU, add the NVIDIA Container Toolkit ([vendor guide](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), not run here):

```bash
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker     # stops running containers: do it before any work
```

**Check:** `docker info --format '{{json .Runtimes}}'` contains `nvidia`. The container script adds the GPU only when it finds this word (`BOX_GPU=auto`; `1` forces, `0` disables).

| Symptom | Cause | Fix |
|---|---|---|
| `permission denied ... /var/run/docker.sock` | not in the `docker` group yet | log out and in again |
| no `nvidia` in the runtimes | toolkit not configured | run `nvidia-ctk runtime configure`, restart Docker |

<!-- no-code: vendor commands only -->

## 5. Clone the repositories

=== "Idea"

    **Why:** the `Makefile` of this repository finds its helpers in the **folders next to it**.

    ![Repositories and who uses whom](img/exp-setup-stack.svg)

    *Teal: the repository this page sets up.*

    | Folder | Gives | Needed for |
    |---|---|---|
    | `aiworker_robot` | robot profile, skills, scenes, `Makefile` | everything |
    | `robot_body` | shared `run / status / logs / terminate`, ports, container files | `install`, `run`, `ci` |
    | `robot_agent` | the API the dashboard talks to | `run` |
    | `embodiplan` | planners and action rules | `run` |
    | `robotapp` | the dashboard web page | [dashboard](dashboard-and-demos.md) |
    | `robot_teleop` | recorder, leader arms, export | [recording](dashboard-and-demos.md) |
    | `vlaserve` | serves a trained policy | the `vla_bin` skill |
    | `visionserve` | detector client and server | `find`, `pick` with vision |

    ```bash
    mkdir -p ~/workdir && cd ~/workdir          # this is <workdir>; any folder works
    for r in aiworker_robot robot_body robot_agent embodiplan robotapp robot_teleop vlaserve visionserve; do
      git clone https://github.com/mtbui2010/$r.git
    done
    mkdir -p aiworker_data/hf_cache             # data folder; make it yourself so that your user owns it
    ```

    **You should see:** Expected: eight folders plus `aiworker_data`. Whether every repository is public was not checked.

    ```text
    <workdir>/
      aiworker_robot/      robot_body/       robot_agent/     embodiplan/
      robotapp/            robot_teleop/     vlaserve/        visionserve/
      aiworker_data/       recordings, datasets, model cache
      env and machine files: see section 6
    ```

    **Check:** `ls robot_body/mk/robot.mk robot_body/mk/container.mk robot_body/mk/repo.mk` prints three paths.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `mk/robot.mk not found in ROBOT_BODY_DIR=...` | `robot_body` is not next to this repository | clone it there, or set `ROBOT_BODY_DIR=<folder that holds the package robot_body>` |
    | `robot_body ... is too old` | old checkout | `git -C robot_body pull` |

    `makekit` (a small shared Makefile kit) is optional. `robot_teleop` prints a note without it and still runs. Where to get it is not verified.

=== "Real code"

    ```make linenums="7" title="aiworker_robot/Makefile, lines 7-10 (where robot_body is found)"
    --8<-- "Makefile:7:10"
    ```

    ```make linenums="26" title="aiworker_robot/Makefile, lines 26-36 (what a missing or old robot_body says)"
    --8<-- "Makefile:26:36"
    ```

## 6. Environment and config files

=== "Idea"

    **Why:** machine-specific values must not be committed. Defaults work for the simulator.

    | File | In git? | Holds | When you need it |
    |---|---|---|---|
    | `aiworker_robot/sim/docker/ros/<distro>.env` | yes | ROS domain, scene port, version pins, robot network defaults | read only |
    | `aiworker_robot/env.local.mk` | no | your overrides of any `make` variable | real robot with another address |
    | `<workdir>/robot_teleop_local.yaml` | no (outside repos) | this machine's recorder and pedal settings | [recording](dashboard-and-demos.md) |
    | `~/.config/vlaserve/models.yaml` | no | names of your trained policies | [policy server](dashboard-and-demos.md) |
    | `aiworker_robot/run/last-run-<mode>.log` | no | full log of the last `make run` | when it says `FAILED` |

    The robot network values in the repository belong to the robot this was built on. Write your own in `env.local.mk`:

    ```make
    # aiworker_robot/env.local.mk
    REAL_ZENOH_ENDPOINT = tcp/<robot-ip>:7447
    ```

    | Variable | Default | Meaning |
    |---|---|---|
    | `SIM` | empty = real robot | `mujoco` or `issac` |
    | `ROS_DISTRO` | `humble`; `run/status/logs` of the real robot: `jazzy` | ROS 2 release of the container |
    | `ROBOT` | `ffw_sg2` (`SIM=issac`: `ffw_bg2`) | robot variant |
    | `SCENE` | `workbench_pick_place` | simulator scene |
    | `PORT`, `SCENE_PORT` | from the registry, by the SIM mode | change them for a second copy |
    | `ROS_DOMAIN_ID` | real robot 30; sim from the release file | the ROS domain, see below |
    | `AIWORKER_DATA_ROOT` | `<workdir>/aiworker_data` | mounted as `/nas` in the container |
    | `DOCKER` | `docker` | `DOCKER=echo` prints instead of running |

    **The ROS domain** is `ROS_DOMAIN_ID`, the name ROS users know.

    | How you give it | Real robot | Simulator |
    |---|---|---|
    | on the `make` line: `make run ROS_DOMAIN_ID=31` | 31 | 31; 30 is refused |
    | exported in the shell | used, and the first line says it is set | ignored |
    | not given | 30 | `RUN_DOMAIN_ID` of `sim/docker/ros/<distro>.env` |

    A shell often exports the robot's domain. A simulator that took it could move the real robot.
    For a simulator this number is the **container's** domain. The SG2 sim's own ROS topics stay on 41 (40 + port slot).
    The older names `ROS_ID` and `REAL_DOMAIN_ID` still work.

    ??? note "Details: a second copy beside another one"
        Give `SIM_CONTAINER`, `IMAGE`, `BOX_VOLUME_PREFIX`, `PORT`, `SCENE_PORT`, `ROS_DOMAIN_ID` on **every** `make` line (`docs/containers.md`).

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```make linenums="53" title="aiworker_robot/mk/common.mk, lines 53-66 (run settings)"
    --8<-- "mk/common.mk:53:66"
    ```

    ```make linenums="29" title="aiworker_robot/mk/container.mk, lines 29-34 (data folder and mounts)"
    --8<-- "mk/container.mk:29:34"
    ```

## 7. The robot profile

=== "Idea"

    **Why:** every limit, pose and topic of the robot is data in these files. Check them before the real robot.

    | File | Holds |
    |---|---|
    | `robot.yaml` | the family: tolerances, timeouts, grippers, safety; default variant |
    | `variants/ffw_sg2.yaml` | the SG2 (**default**): base, joints, tool points |
    | `variants/ffw_bg2.yaml` | the BG2: select with `ROBOT=ffw_bg2` |
    | `profile/ffw_sg2.yaml` | joint limits, poses, finger angles, camera topics |

    SG2 and BG2 use the same ports and ROS domain. **Never run both.**



    Every value carries `source`: `sourced` (taken from a named file) or `assumed` (our guess). Many SG2 limits are `assumed`, not measured on the robot.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    How the Python side reads a profile:

    ```python linenums="39" title="aiworker_robot/aiworker_robot/profile.py, lines 39-52 (load_body)"
    --8<-- "aiworker_robot/profile.py:39:52"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="11" title="aiworker_robot/robot.yaml, lines 11-12 (the default variant)"
    --8<-- "robot.yaml:11:12"
    ```

    ```yaml linenums="26" title="aiworker_robot/variants/ffw_sg2.yaml, lines 26-34 (own profile and tool point)"
    --8<-- "variants/ffw_sg2.yaml:26:34"
    ```

## 8. Test, then install

=== "Idea"

    **Why:** the tests need no Docker and no ROS. They find a broken layout in minutes.

    ```bash
    cd ~/workdir/aiworker_robot
    make help          # the list of targets
    make test          # unit tests
    ```

    **You should see:** `make help` starts with this line (run while writing):

    ```text
    make run|status|logs = the REAL robot FFW-SG2 (container aiworker_jazzy, rmw_zenoh_cpp, API 21020, motion service 22020, starts DISARMED; ...
    ```

    Expected for `make test`: a Python `unittest` report of about 1200 tests (`docs/MAP.md`), ending `OK`.

    !!! note "Known state at commit `00e19a7`"
        `tests/test_manipulation_pack.py` was run alone while writing: **2 of its 7 tests fail**. It pins an old list of skills that is shorter than the current table. The full suite was not run.

    Now build. **Why:** this makes the image, the container and the venvs.

    ```bash
    make -n install SIM=mujoco DOCKER=echo   # optional: print what it would do
    make install                             # image aiworker:humble, container aiworker_humble, aiworker_venv
    make install SIM=mujoco                  # adds mujoco_venv
    make check-deps SIM=mujoco               # lists what is missing; changes nothing
    ```

    **You should see** (lines from an earlier run):

    ```text
    [deps] present client vlaserve from /workdir/vlaserve (mujoco_venv)
    [deps] mujoco_venv: 19 present, 0 missing
    [container] ready: container aiworker_humble, SIM=mujoco
    ```

    **Check:** `docker ps` lists `aiworker_humble`.


    | Symptom | Cause | Fix |
    |---|---|---|
    | download or `apt` errors during the build | network | run the same command again; it resumes |
    | container "made with another configuration" | mounts or settings changed | `make install RECREATE=1` (venvs are kept) |
    | `0 missing` is not reached | a sibling folder is absent | clone it (section 5), install again |
    | every API request fails with `get_logger` TypeError | a newer `opentelemetry-api` | the pin in `sim/requirements/robot.txt` fixes it; reinstall |

    ??? note "Details: no container, install into your own Python"
        `make install USE_CURRENT=1` or `make install PYTHON=/path/bin/python`. The conda base and the system Python are refused unless `FORCE=1`. ROS 2 and the apt packages of `sim/docker/ros/*.apt` are then your job.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```make linenums="99" title="aiworker_robot/Makefile, lines 99-103 (the test command)"
    --8<-- "Makefile:99:103"
    ```

    ```make linenums="22" title="aiworker_robot/mk/container.mk, lines 22-36 (what the image and venvs get)"
    --8<-- "mk/container.mk:22:36"
    ```

## 9. Every make target

=== "Idea"

    **Why:** one place to look up what a command does before you type it.

    | Target | Does | Moves the robot? |
    |---|---|---|
    | `help` | list targets | no |
    | `test`, `ci` | unit tests; `ci` fails when `robot_body` is missing | no |
    | `install`, `build-mujoco`, `build-issac` | image, container, venvs | no |
    | `check-deps` | list present and missing packages | no |
    | `container-image`, `container-up` | only the image; only the container (add `ROS_DISTRO=jazzy` for the real robot) | no |
    | `venv-aiworker`, `venv-mujoco`, `venv-issac` | one venv | no |
    | `fetch-models` | download the MuJoCo robot models | no |
    | `run`, `run SIM=...` | start the servers | no command is sent; a real robot stays DISARMED |
    | `sim`, `sim-status`, `sim-logs`, `sim-terminate` | the MuJoCo forms of run, status, logs, terminate | no |
    | `status`, `logs` | what runs; its logs | no |
    | `terminate <port>` | stop **any** process on that port, also another user's | no |
    | `terminate-mujoco`, `terminate-issac` | stop only what `run` started | no |
    | `check [SIM=...]` | one-shot sim test (MuJoCo form tests the **BG2**) | sim only |
    | `sim-sg2` | SG2 motion service on a MuJoCo link, no Docker (`PY=`) | sim only |
    | `doctor` | read-only environment check (`OFFLINE=1`) | no |
    | `check-profile`, `check-robot`, `compare-robot` | static checks of the robot declaration | no |
    | `api-list`, `api-add`, `api-delete`, `api-set`, `admin` | which dashboards may command this API, and on which address | no |
    | `wheels` | fetch Python packages the robot PC lacks | no |
    | `mount`, `mount-status`, `unmount` | share `<workdir>` with the robot PC over sshfs | no |
    | `joints-mirror` | mirror 7 joint angles to the other arm | no |
    | `bin-data-clean` | cleaned copy of recorded episodes | no |

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```make linenums="110" title="aiworker_robot/Makefile, lines 110-124 (targets declared here)"
    --8<-- "Makefile:110:124"
    ```

    ```make linenums="65" title="aiworker_robot/mk/mujoco.mk, lines 65-71 (fetch-models)"
    --8<-- "mk/mujoco.mk:65:71"
    ```

## 10. MuJoCo simulation (start here)

=== "Idea"

    **Why:** the SG2 sim runs the **same motion service** as the real robot: same routes, same safety layer. Mistakes are free.

    ```bash
    make run SIM=mujoco          # same as: make sim
    make status SIM=mujoco
    curl -s http://localhost:21021/skills | head -c 300
    ```

    **You should see** (from an earlier run; addresses shortened):

    ```text
    scene workbench_pick_place on :22021 (pid 491)
    API on :21021 (pid 568)
    RUNNING aiworker mujoco: API http://<host>:21021, scene http://<host>:22021, motion on (loopback only), ROS: on domain 41, ...
    control: this machine only; trusted dashboards: http://localhost:3007, ...
    ```

    **Check:** the line starts with `RUNNING`, and `curl` prints a list of skills. To move the sim, open the [dashboard](dashboard-and-demos.md) and press **Arm** first.

    Logs and stop:

    ```bash
    make logs SIM=mujoco
    make terminate-mujoco
    ```

    The first `run` downloads the ROBOTIS robot model (needs network). The full log is `run/last-run-mujoco.log`.

    | Symptom | Cause | Fix |
    |---|---|---|
    | last line starts `FAILED` | see the lines above it | open `run/last-run-mujoco.log` |
    | port busy, `stop it and continue?` | another process holds 21021 or 22021 | press Enter to cancel, find the owner; `s` stops it |
    | every move answers `disarmed` | the service starts DISARMED | press **Arm** |
    | scene refuses to start: model missing | download skipped or failed | `make fetch-models` |

    Without Docker, on a Python that has `mujoco`, run `make sim-sg2 PY=<python with mujoco>` (port 9013).


    ??? note "Details: speed, BG2, Jazzy"
        - The SG2 sim runs `SIM_RATE` sim seconds per wall second. Unset = 2; `1` = real time.
        - `ROBOT=ffw_bg2` runs the BG2. `ROS_DISTRO=jazzy` uses `aiworker_jazzy`; the scene port stays 22021.
        - `docs/commands.md` says the model download is about 85 MB; `fetch_models.sh` says about 240 MB on disk.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```make linenums="73" title="aiworker_robot/mk/mujoco.mk, lines 73-77 (hooks of the run flow)"
    --8<-- "mk/mujoco.mk:73:77"
    ```

    ```make linenums="59" title="aiworker_robot/mk/mujoco.mk, lines 59-61 (make sim-sg2)"
    --8<-- "mk/mujoco.mk:59:61"
    ```

## 11. Isaac Sim (optional)

=== "Idea"

    **Why:** photo-like rendering. Skip it for a first setup.

    | Step | Command | You should see |
    |---|---|---|
    | 1 | `make install SIM=issac ROS_DISTRO=jazzy` | `issac_venv`; about 29 GB |
    | 2 | `make check SIM=issac ROS_DISTRO=jazzy` | ends `FINISHED`, writes `view.json` |
    | 3 | `make run SIM=issac ROS_DISTRO=jazzy` | `RUNNING aiworker issac: ...`, API 21022 |
    | 4 | `make terminate-issac` | both servers stopped |

    - It is spelled `issac` in this repository.
    - **Isaac runs the BG2**, not the SG2.
    - One Isaac at a time, and not beside a training job: `run` refuses a busy GPU unless `GPU_SHARE=1`.
    - NVIDIA's licence applies. See `docs/isaac.md`.


    ??? note "Details: what was measured (2026-12-03, `docs/isaac.md`)"
        On an RTX PRO 5000, `workbench_pick_place`: parity 100 compared / 0 differences, 3.0 frames/s on each of 4 cameras, real-time factor 1.0, behaviour suite 10/10.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```make linenums="19" title="aiworker_robot/mk/issac.mk, lines 19-23 (the settings)"
    --8<-- "mk/issac.mk:19:23"
    ```

## 12. The real robot

!!! danger "Before you connect"
    - Clear people and objects. The robot **moves** when its own software starts.
    - Have a way to cut power within reach, and test it.
    - One controller at a time: ROBOTIS Physical AI Manager **or** this dashboard. No code enforces this.
    - The real-robot steps come from `docs/real_robot.md`, which says parts of it were never run on a robot.

=== "Idea"

    ![Which command starts what](img/exp-setup-run.svg)

    *Orange: real hardware. Teal: the quickest simulator. Not drawn: the real API also connects to the robot's router.*

    Vendor guide for the robot itself (not checked here): [ROBOTIS, External ROS 2 Communication](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/in_depth_guide/external_ros2_communication).

    ### 12.1 Network

    **Why:** the PC talks to a message router on the robot (**Zenoh**, port 7447).

    ```bash
    nmcli device status          # find the name of the wired port
    sudo nmcli con add type ethernet ifname <port-name> con-name sg2 ipv4.method manual ipv4.addresses <pc-ip>/24
    sudo nmcli con up sg2
    ping -c 1 <robot-ip>
    ```

    `<pc-ip>` must be in the same subnet as `<robot-ip>`. **You should see:** `1 received`. The robot's address comes from your robot's setup (vendor guide).

    ### 12.2 Robot software, on the robot

    **Why:** the controllers run on the robot PC. Log in with the account that came with the robot.

    ```bash
    # on the robot, inside its ai_worker container
    ros2 run rmw_zenoh_cpp rmw_zenohd            # terminal 1, if no router runs yet
    ros2 launch ffw_bringup ffw_sg2_follower_ai.launch.py    # terminal 2; Ctrl+C stops the robot software
    ```

    **You should see:** Expected: the arms move to the all-zero start pose (about 5 s).

    ### 12.3 PC container, for Jazzy

    **Why:** the AI Worker is ROS 2 **Jazzy**. `make install` alone builds **Humble**, so name the release.

    ```bash
    cd ~/workdir/aiworker_robot
    make install ROS_DISTRO=jazzy              # container aiworker_jazzy + aiworker_venv
    make install SIM=mujoco ROS_DISTRO=jazzy   # mujoco_venv: straight-line moves need it
    ```

    `docs/real_robot.md` says `make container-up`. Without `ROS_DISTRO=jazzy` that command makes `aiworker_humble`, and it installs no venv.

    ### 12.4 Start

    `make run` starts two processes: the motion service (HTTP on 22020, this PC only), then the API (HTTP on 21020).
    Each one connects **out** to the robot's Zenoh router ([who connects to whom](../20-hardware/computers.md#5-where-our-servers-run)).

    !!! danger "A dead API does not disarm"
        No heartbeat exists between the two. If the API dies or hangs, the armed service stays armed and a sent move goes on
        ([what to do](../20-hardware/safety.md#if-the-api-dies-or-hangs)).

    !!! warning "The API listens on the whole network by default"
        `make run` binds `0.0.0.0`. Before the first run, put `API_HOST = 127.0.0.1` in `env.local.mk`, unless another
        machine must reach the dashboard, and keep the robot network private.


    ```bash
    make run
    make status
    ```

    **You should see** (from an earlier run, shortened):

    ```text
    aiworker real: runner=container (...); domain 30, rmw_zenoh_cpp, router tcp/<robot-ip>:7447
    real motion service on :22020 (pid ...)
    API on :21020 (pid ...)
    RUNNING aiworker real: API http://<host>:21020, scene http://<host>:22020, real robot (ffw_sg2, ...), the service starts DISARMED on loopback, ...
    ```

    **Check:** `make status` shows `armed: false`. Then check that data arrives:

    ```bash
    docker exec -it aiworker_jazzy bash
    source /opt/ros/jazzy/setup.bash
    export RMW_IMPLEMENTATION=rmw_zenoh_cpp ROS_DOMAIN_ID=30
    export ZENOH_CONFIG_OVERRIDE='transport/shared_memory/enabled=true;mode="client";connect/endpoints=["tcp/<robot-ip>:7447"]'
    ros2 daemon stop; ros2 topic echo /joint_states --once
    ```

    Expected: one message with joint names and positions.

    The real API may listen on your local network. To keep it on this PC only: `make api-set HOST=127.0.0.1`.



    ### 12.5 First move and finish

    | Step | Do | Check |
    |---|---|---|
    | 1 | Read first: dashboard button **Safety status** | `disarmed`, not stale |
    | 2 | Press **Arm** (nothing else drives the robot) | `armed` |
    | 3 | One small move, for example head **down** | the head moves slowly; **STOP** works |
    | 4 | **Disarm** | moves are refused again |
    | 5 | `make terminate 21020 22020` | ports free |
    | 6 | Ctrl+C in the robot's launch terminal | robot software stopped |

    | Symptom | Cause | Fix |
    |---|---|---|
    | `container aiworker_jazzy is not running` | not built | section 12.3 |
    | `API environment missing` | venv not made | `make install ROS_DISTRO=jazzy` |
    | `rmw_zenoh_cpp is not in this image` | old image | rebuild: `make install ROS_DISTRO=jazzy RECREATE=1` |
    | runs, but no joint states | wrong router address, or router not running | check `REAL_ZENOH_ENDPOINT`; section 12.2 |
    | data dropped, logs say `exceeding delta` | robot clock and PC clock differ by more than 0.5 s | synchronise both clocks, restart the router |
    | Arm refused | e-stop latched, link down or stale state | `make logs`; release the e-stop, check the network |
    | grip buttons refused on the robot | finger angles are `assumed` | measure them, or set `allow_assumed_limits: true` in the profile |

    ??? note "Details: running on the robot PC, motion mode"
        - `make run` also works on the robot PC itself: it makes `aiworker_jazzy` from the robot's image. That container runs as root; stop it with `docker stop aiworker_jazzy`. Missing Python packages come from `aiworker_data/wheels` (`make wheels` on a PC with internet).
        - The default is `http` (a second server on 22020). The first sentence of `docs/real_robot.md` still says "inside it". The code wins.
        - `docs/real_robot.md` asks for a `robot_body` branch `ros-all`. The `robot_body` main checkout used here already has the needed function.

=== "Real code"

    ```make linenums="110" title="aiworker_robot/mk/real.mk, lines 110-116 (the real start, from the lab PC)"
    --8<-- "mk/real.mk:110:116"
    ```

    ```bash linenums="53" title="aiworker_robot/sim/scripts/run_real.sh, lines 53-56 (motion mode and speed caps)"
    --8<-- "sim/scripts/run_real.sh:53:56"
    ```

## 13. Status, logs, stop

=== "Idea"

    **Why:** always know what is running before you start something.

    | Want | Command | Note |
    |---|---|---|
    | What runs | `make status [SIM=...]` | real adds the safety state |
    | Logs | `make logs [SIM=...]` | |
    | Stop my sim | `make terminate-mujoco`, `make terminate-issac` | by pid file, never a stranger |
    | Free a port | `make terminate <port>` | stops **any** process on it |

    | Robot | API | Second server |
    |---|---|---|
    | Real SG2 | 21020 | motion service 22020 |
    | MuJoCo | 21021 | scene 22021 |
    | Isaac | 21022 | scene 22022 |

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```make linenums="73" title="aiworker_robot/Makefile, lines 73-82 (what make help says)"
    --8<-- "Makefile:73:82"
    ```

## 14. Problems we met

| Symptom | Cause | Fix (commit) |
|---|---|---|
| Robot PC container could not import the image's Python | normal user, image made for root | run as root (`9552b05`) |
| Robot PC had no internet for missing libraries | container without network | wheels installed on `make run` (`e76d2e3`) |
| Policy client failed on the robot PC | `msgpack` missing | added (`33a36dd`) |
| A straight move did not work on the real service | service ran a Python without `mujoco` | use the `mujoco_venv` Python (`ce44eff`) |
| Dashboard "forward" moved the hand toward the body | SG2 tool +z points back to the wrist | +dz now goes out along the fingers (`29baf30`) |
| UI lift move "succeeded" but the lift did not move | the leader's joystick was publishing head and lift | switch it off; `make pedal-run HEADLIFT=ui` (`robot_teleop`) |
| `make run` waited on the old API | open connections kept it alive | stops after 2 s, waits for an episode save (`4d684c3`) |
| Motion service slow to end | SIGTERM handling | leaves at most 3 s later (`f9dbaa4`) |

<!-- no-code: history table, each fix is named by its commit -->

## Sources and status

<!-- no-code: sources list -->

`aiworker_robot`: `README.md`, `Makefile`, `mk/*.mk`, `sim/scripts/`, `docs/commands.md`, `docs/containers.md`, `docs/isaac.md`, `docs/real_robot.md`, `run/last-run-*.log`, `git log`; `robot_body` `docker/`, `mk/sh/`; `robot_teleop` `scripts/`. **Not verified:** the whole install on a bare PC, the driver and Docker steps, the real-robot network commands.

Next: [Dashboard control and recording demonstrations](dashboard-and-demos.md).
