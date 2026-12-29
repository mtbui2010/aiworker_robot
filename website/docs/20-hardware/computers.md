# Computers and network

**Level: Use.** For whoever sets up the network. Read [Parts of the robot](parts.md) first.

**In one sentence:** every computer, what runs on it, how they talk, and how the code gets there.

!!! note "How this page was written"
    From this repository, the sibling repositories and the ROBOTIS documentation. **The commands were not run** while writing it.
    Facts from the vendor are marked "vendor" and were not checked on this robot.

Words used here:

| Word | Meaning |
|---|---|
| lab PC | your Ubuntu computer at the desk; it runs our software in Docker |
| robot PC | the computer inside the robot |
| container | an isolated Linux environment run by Docker |
| ROS 2 | the robot middleware: programs publish and subscribe to named **topics** |
| RMW | the transport under ROS 2; the robot uses **Zenoh** |
| router | the Zenoh process (`rmw_zenohd`) that every other program connects to |
| ROS domain | a number that keeps two ROS systems apart |
| `<workdir>` | the one folder that holds all the repositories |
| `<robot-ip>` | the robot PC's address on your robot network |

## 1. The computers

<!-- no-code: an overview; the code is in the sections below -->

![The computers and how they talk](img/hw-computers.svg)

*Teal: the computer you install. Orange: the real robot. An arrow goes from who connects to who listens.*

| Computer | Runs | OS | ROS 2 |
|---|---|---|---|
| Browser | the dashboard (`robotapp`) | any | none |
| Lab PC | container `aiworker_jazzy`: robot API (21020), motion service (22020); simulators | Ubuntu 24.04.5 seen on the lab PC | Jazzy, inside the container |
| Robot PC | ROBOTIS container `ai_worker`: Zenoh router, controllers, cameras | Ubuntu 22.04, arm64 | Jazzy, only inside the container |
| GPU machine | the policy server, training, Isaac Sim | Linux with an NVIDIA GPU | not needed for serving |

The GPU machine may be the lab PC itself. The default address of the policy server is on the same computer as the API.

## 2. The robot PC

<!-- no-code: vendor software, not in this repository -->

| Fact | Value | Source |
|---|---|---|
| Computer | NVIDIA Jetson AGX Orin 32 GB | vendor: [Hardware Specification](https://docs.robotis.com/docs/systems/aiworker/overview/hardware_specification) |
| OS | Ubuntu 22.04, arm64 | seen on the lab robot |
| Internet | none on the lab robot | seen on the lab robot |
| Robot software | container `ai_worker`, ROBOTIS `ai_worker` 2.2.8 on 2026-12-09 | `docs/sg2_gripper_measurement.md` |
| Login | user `robotis` | vendor: [Robot PC Access](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/in_depth_guide/robot_pc_access) |

**Why:** you need a shell on the robot PC to start the robot software.

```bash
ssh robotis@ffw-<serial-number>.local      # the serial number is on a sticker on the back of the robot
ssh robotis@<robot-ip>                     # if the name does not resolve
```

Expected: a password prompt, then a shell. The initial password is on the vendor's page above. Change it.

```bash
docker ps --format '{{.Names}}  {{.Image}}'     # on the robot PC
```

Check: the list contains `ai_worker`. If it does not, start it (vendor: [Container Management](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/in_depth_guide/development_environment)):

```bash
cd ~/ai_worker/docker
./container.sh start
./container.sh enter      # a shell inside the container
```

!!! warning
    `./container.sh stop` removes the container. Data kept only inside it is lost (vendor).

## 3. The lab PC

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** A Docker container on the lab PC holds ROS 2 and our Python environments.

    ### What it needs

    | Item | Version seen on the lab PC | Minimum | Disk |
    |---|---|---|---|
    | Ubuntu | 24.04.5 | not verified | |
    | Docker Engine | 29.10.1 | not verified | |
    | Docker Compose | 5.8.1 | not verified | |
    | git | 2.43.0 | not verified | |
    | GNU Make | 4.3 | not verified | |
    | Host `python3` | 3.10 | not verified | |
    | Image `aiworker:jazzy` | | | about 3 GB |
    | `aiworker_venv` + `mujoco_venv` | | | about 0.5 GB |
    | Isaac Sim (optional) | | NVIDIA driver | about 29 GB |

    Sizes come from `mk/container.mk` and the Isaac notice. The time to build the image is not measured. The first build needs the internet.

    ### What is in the container

    | Mount or setting | Value |
    |---|---|
    | `<workdir>` | `/workdir` in the container |
    | `<workdir>/aiworker_data` | `/nas` (datasets, checkpoints) |
    | Network | the host's, so the robot's router is reachable |
    | Hardware devices | none: the robot is reached over the network only |

    Details: [Containers and Isaac](../40-simulation/containers.md). Install steps: [First power-on](first-power-on.md).

=== "Real code"

    ```make linenums="22" title="mk/container.mk, lines 22-30 (what the image and venvs get)"
    --8<-- "mk/container.mk:22:30"
    ```

## 4. Network, ROS 2 and ports

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** The robot speaks Zenoh in ROS domain 30; you set the router address.

    ### ROS settings of the real robot

    The vendor says an external PC must use Zenoh, domain 30, and connect to the router on the robot
    ([External ROS 2 Communication](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/in_depth_guide/external_ros2_communication)).
    The `Makefile` holds the same values (**Real code** tab).

    The router address has a default for one particular lab network. **Set your own.** Make reads `env.local.mk` (kept out of git):

    ```bash
    cd <workdir>/aiworker_robot
    cat >> env.local.mk <<'EOF'
    REAL_ZENOH_ENDPOINT = tcp/<robot-ip>:7447
    EOF
    ```

    Check: `make -n run DOCKER=echo` prints `router tcp/<robot-ip>:7447` in its first line and starts nothing.

    ### Connect the lab PC to the robot

    | Way | What to do | Source |
    |---|---|---|
    | Robot Wi-Fi | join `AIWORKER` + the last four digits of the serial number; the default password is on the vendor's page | vendor: [Diagnostics Guide](https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/diagnostics) |
    | Cable | plug into the robot's LAN port; give the PC a free address in the robot's subnet | used by the lab PC |

    For a cable with a fixed address (not run; pick the address from the vendor's
    [network page](https://docs.robotis.com/docs/systems/aiworker/support/troubleshooting/common/network_connection), outside the router's DHCP range):

    ```bash
    nmcli device status                                   # find the wired interface name
    nmcli connection add type ethernet ifname <interface> con-name robot ipv4.method manual ipv4.addresses <pc-ip>/24
    nmcli connection up robot
    ping -c 3 <robot-ip>
    ```

    Check: three replies, `0% packet loss`.

    !!! danger "Keep the robot network private"
        By default the real robot's API listens on every network interface of the lab PC. Do not attach the robot network
        to a public or shared network. To close the API to this computer only, add `API_HOST = 127.0.0.1` to `env.local.mk`.

    ### Ports

    | Port | What | On |
    |---|---|---|
    | 7447 | Zenoh router | robot PC |
    | 21020 | robot API, real robot | lab PC |
    | 22020 | motion service, real robot (this computer only) | lab PC |
    | 21021 | robot API, MuJoCo | lab PC |
    | 22021 / 22022 | scene server, `SIM=mujoco` / `SIM=issac` | lab PC |
    | 9013 | SG2 sim without Docker (`make sim-sg2`) | lab PC |
    | 21022 | robot API, Isaac | lab PC |
    | 11450 | policy server (`vlaserve`) | GPU machine |
    | 3007 | dashboard dev server (`robotapp`) | lab PC |
    | 3000, 7080 | ROBOTIS Cyclo Manager, Cyclo Intelligence (vendor) | robot PC |
    | 23021 | shadow sim service (`SHADOW=mujoco SIM=mujoco`, a test setup) | lab PC |

    This robot holds port **slot 1** of the shared table (`robot_body` `docs/ports.md`): API = `21000 + 20 x slot + mode`
    (real 0, mujoco 1, issac 2), service = API + 1000. If another program holds a port, `make run` asks before stopping it; without a terminal it fails.

    ### ROS domains

    | Domain | Used by | RMW |
    |---|---|---|
    | 30 | the real robot | `rmw_zenoh_cpp` |
    | 51 / 52 | sim containers, humble / jazzy | `rmw_fastrtps_cpp` |
    | 41 | the SG2 and BG2 sim's ROS topics (this computer only) | `rmw_fastrtps_cpp` |

    The sim refuses domain 30 and any Zenoh setting, so a simulator cannot command the robot. The SG2 and BG2 sims share domain 41 and ports:
    **never run both.**

    30, 51 and 52 are defaults. `ROS_DOMAIN_ID=<n>` changes them, but the real robot also takes it **from your shell**.
    If your shell exports another number, `make run` uses it and no robot topics arrive: check the first line it prints.
    A simulator takes it from the `make` line only ([Setup, section 6](../30-software/setup.md#6-environment-and-config-files)).

=== "Real code"

    ```make linenums="24" title="mk/real.mk, lines 24-26 (profile, middleware, domain)"
    --8<-- "mk/real.mk:24:26"
    ```

## 5. Where our servers run

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **In one line:** `make` picks a runner from what it finds on the computer and starts two processes.

    `make run`, `make status` and `make logs` without `SIM=` choose a **runner** by themselves. The first line of output names it.

    | Runner | When (first that holds) | Stop it with |
    |---|---|---|
    | `container` | a container `aiworker_jazzy` exists on this computer | `make terminate 21020`, then `make terminate 22020` |
    | `robot` | this computer has the `ai_worker` container (it is the robot PC) | `docker stop aiworker_jazzy` |
    | `host` | ROS 2 is installed on this computer, no container | `make terminate 21020`, `make terminate 22020` |

    The motion service is the only part that moves the robot. It runs in one of two shapes:

    | `AIWORKER_MOTION` | Shape | Notes |
    |---|---|---|
    | `http` (default, `sim/scripts/run_real.sh`) | two processes: service on 22020, API on 21020 | the lab setup |
    | `inproc` | the service inside the API, no port 22020 | never run on the robot |

    ### Who listens, who connects (default `http`)

    | Process | Listens (HTTP) | Connects out to |
    |---|---|---|
    | motion service | 22020, this computer only | the Zenoh router (`<robot-ip>:7447`) |
    | robot API | 21020 | the router, the motion service (22020), the policy server |
    | Zenoh router, on the robot PC | 7447 | |

    Each of our two processes is its own Zenoh **client**. Ports 21020 and 22020 carry HTTP only, never ROS.

    The service starts first, then the API. If the API fails to start, the service is stopped too (`robot_body` `mk/sh/real_pair.sh`).
    Later, nothing watches the API: see [If the API dies](safety.md#if-the-api-dies-or-hangs).

=== "Real code"

    ```bash linenums="19" title="sim/scripts/real_runner.sh, lines 19-46 (which runner)"
    --8<-- "sim/scripts/real_runner.sh:19:46"
    ```

    ```bash linenums="53" title="sim/scripts/run_real.sh, lines 53-56 (motion shape and limits)"
    --8<-- "sim/scripts/run_real.sh:53:56"
    ```

    ```bash linenums="88" title="sim/scripts/run_real.sh, lines 88-97 (both processes become Zenoh clients)"
    --8<-- "sim/scripts/run_real.sh:88:97"
    ```

## 6. How the code reaches the robot PC

=== "Idea"

    **In one line:** Show the lab folder on the robot PC, or copy the code.

    You can run everything from the lab PC. Running our servers **on the robot PC** is optional.

    ![How the code reaches the robot PC](img/hw-code-path.svg)

    *The robot PC reads the lab PC's folder live: a change on `main` is what the robot runs at its next restart.*

    | Way | How | Trade-off |
    |---|---|---|
    | Live folder (used in the lab) | the lab PC shows `<workdir>` on the robot PC with `sshfs`, at `~/workdir` | one copy; the link must stay up |
    | Copy | `git clone` or `rsync` onto the robot PC | works alone; you must update it by hand |

    ??? note "Details: the live folder with sshfs"
        The lab uses a small script and a `systemd` user unit on the lab PC. **They are not in this repository.** The idea:

        - the lab PC starts it, so the robot PC holds no key to the lab PC;
        - the local SFTP server is piped to `sshfs` in passive mode on the robot PC;
        - the unit restarts it when the link drops.

        A short version, not run from this page. It needs `openssh-sftp-server` on the lab PC, `sshfs` on the robot PC,
        and `user_allow_other` in the robot PC's `/etc/fuse.conf`:

        ```bash
        pipe=$(mktemp -u); mkfifo -m 600 "$pipe"
        /usr/lib/openssh/sftp-server <"$pipe" \
          | ssh robotis@<robot-ip> "mkdir -p ~/workdir; exec sshfs ':<workdir>' ~/workdir -f -o passive,allow_other" >"$pipe"
        ```

        NFS was tried first and every new file took 45 s.

        After the link reconnects, recreate our container on the robot PC: `docker rm -f aiworker_jazzy`, then `make run`.

    The robot PC has no internet, so fetch the missing Python libraries on the lab PC first:

    ```bash
    cd <workdir>/aiworker_robot
    make wheels          # on the lab PC, with internet: writes <workdir>/aiworker_data/wheels (aarch64)
    ```

    Then, on the robot PC:

    ```bash
    cd ~/workdir/aiworker_robot
    make run
    ```

    | You should see (Expected, from `mk/real.mk`) | Check |
    |---|---|
    | `runner=robot`, router `tcp/127.0.0.1:7447` | set nothing for the router; the robot PC uses itself |
    | `making container aiworker_jazzy from <image> (the image of ai_worker), workdir ...` (first time) | `docker ps` lists `aiworker_jazzy` |
    | `container aiworker_jazzy lacks: ...` then `installed into aiworker_jazzy` | no `a wheel is missing` error |

    Making the container took about 14 s on the lab robot. `ai_worker` itself is only read, never changed.

=== "Real code"

    ```make linenums="89" title="mk/real.mk, lines 89-100 (run on the robot PC)"
    --8<-- "mk/real.mk:89:100"
    ```

## 7. The GPU machine

<!-- no-code: the policy server is the sibling repository vlaserve -->

Only the trained policy, training and Isaac need a GPU. The motion service and the dashboard do not.

| Job | GPU memory measured | Source |
|---|---|---|
| Serve the policy (`sg2-bin`) | about 10 GB | `docs/vla_bin.md` |
| Train pi0.5, expert only, batch 8 | 15.4 GB peak | `docs/real_data_pi05.md` |
| Train pi0.5, everything unfrozen | out of memory on 24 GB | `docs/powerful_machine_plan.md` |

Serve (needs the `vlaserve` checkout, a Python with LeRobot 0.6.1 plus `msgpack fastapi uvicorn[standard]`, and a model alias in
`~/.config/vlaserve/`):

```bash
cd <workdir>/vlaserve && HF_HOME=<ft>/hf HF_HUB_OFFLINE=1 <ft>/lerobot05/bin/python -m vlaserve.cli serve sg2-bin --port 11450
```

`<ft>` is the folder of your training environment. It is not part of this repository. See [Train a policy](../50-train/index.md).

## 8. If it fails

<!-- no-code: a symptom table -->

| Symptom | Cause | Fix |
|---|---|---|
| `ping` gets no reply | wrong network, or the robot router changed its subnet | follow the vendor's [network page](https://docs.robotis.com/docs/systems/aiworker/support/troubleshooting/common/network_connection) |
| `rmw_zenoh_cpp is not in this image` | an image built before the package was added | `make install ROS_DISTRO=jazzy RECREATE=1` |
| No robot topics in the container | wrong router address or domain | check `REAL_ZENOH_ENDPOINT`; domain 30 |
| Robot PC container cannot import Python modules | made for a normal user | `docker rm -f aiworker_jazzy`, then `make run` |
| `no wheel folder ...` on the robot PC | wheels not fetched | `make wheels` on the lab PC |
| `ros2` command never returns | Zenoh tools may ignore the first signal | run it with `timeout -k 2 10 ros2 ...` |

Next: [Controls and safety](safety.md), then [First power-on](first-power-on.md).

## Sources and status

<!-- no-code: sources list -->

| Item | Status |
|---|---|
| Files read | `mk/container.mk`, `mk/real.mk`, `sim/scripts/real_runner.sh`, `sim/scripts/run_real.sh`, `docs/real_robot.md`, `docs/sg2_gripper_measurement.md`, `docs/vla_bin.md`, `docs/real_data_pi05.md`, `docs/powerful_machine_plan.md`; the sibling repositories; the ROBOTIS documentation (vendor, not checked) |
| Not run | every command on this page |
