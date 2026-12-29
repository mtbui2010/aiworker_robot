# Mô phỏng AI Worker: ai chạy trong container nào (MuJoCo, Isaac, scene server)

# The AI Worker sim: who runs in which container (MuJoCo, Isaac, scene server)

Bạn gõ `make run SIM=mujoco` hoặc `make run SIM=issac` và thấy một dòng `RUNNING`. Trang này trả lời một câu: **chương trình nào vừa được bật, ở đâu, bằng môi trường Python nào, trên cổng nào**. Biết điều đó thì bạn biết nhìn log nào khi có lỗi, và biết vì sao hai mô phỏng không đụng nhau.

<sub>*You type `make run SIM=mujoco` or `make run SIM=issac` and see one `RUNNING` line. This page answers one question: **which programs were just started, where, with which Python environment, on which port**. Once you know that, you know which log to open when something fails, and why the two sims do not collide.*</sub>

Ba từ cần biết:

<sub>*Three words you need:*</sub>

- **Container:** một "căn phòng" Docker chứa Ubuntu, ROS 2 và các thư viện. Mã của repo được gắn vào từ ngoài.<br><sub>*Container: a Docker "room" holding Ubuntu, ROS 2 and the libraries. The repo code is mounted in from outside.*</sub>
- **Venv:** một thư mục Python riêng với các gói riêng. Trong container có ba cái: `aiworker_venv`, `mujoco_venv`, `issac_venv`.<br><sub>*Venv: a private Python folder with its own packages. The container has three: `aiworker_venv`, `mujoco_venv`, `issac_venv`.*</sub>
- **Scene server:** chương trình giữ một cảnh mô phỏng (robot, bàn, đồ vật, camera) và trả lời qua HTTP. API của robot_agent chỉ nói chuyện với nó qua HTTP, không chạm vào engine vật lý.<br><sub>*Scene server: the program that holds one simulated scene (robot, bench, items, cameras) and answers over HTTP. The robot_agent API talks to it only over HTTP and never touches the physics engine.*</sub>

Mọi kết quả trong bài là **kết quả chạy thật** của [`tools/sim_overview_demo.py`](tools/sim_overview_demo.py). Nó chạy `make -n` (chỉ in lệnh, không chạy) với `DOCKER=echo`, nên **không có container, cổng, GPU hay robot nào bị đụng tới**.

<sub>*Every result in this page is a **real run** of [`tools/sim_overview_demo.py`](tools/sim_overview_demo.py). It runs `make -n` (print the commands, do not run them) with `DOCKER=echo`, so **no container, port, GPU or robot was touched**.*</sub>

## 1. Một chuỗi: make trên máy, mọi thứ khác trong container / One chain: make on the host, everything else in the container

`make` chạy trên **máy của bạn (host)**. Nó không khởi động Python của mô phỏng. Nó gọi `docker exec` để chạy một script (`run_scene.sh`) **bên trong** container. Script đó bật hai tiến trình: scene server và API.

<sub>*`make` runs on **your machine (the host)**. It does not start the sim's Python. It calls `docker exec` to run one script (`run_scene.sh`) **inside** the container. That script starts two processes: the scene server and the API.*</sub>

![The chain: make run on the host, docker exec, run_scene.sh, then the scene server and the API inside the container](img/en/30_sim_chain.svg)

Hai tiến trình dùng **hai venv khác nhau** trong cùng một container. Scene server dùng venv của engine (`mujoco_venv` hoặc `issac_venv`). API của robot_agent luôn dùng `aiworker_venv`. Vì vậy một gói cài cho engine không làm hỏng API và ngược lại.

<sub>*The two processes use **two different venvs** inside one container. The scene server uses the engine's venv (`mujoco_venv` or `issac_venv`). The robot_agent API always uses `aiworker_venv`. So a package installed for the engine cannot break the API, and the other way round.*</sub>

Script cũng bật scene server **trước**, rồi mới bật API; nếu API không lên thì scene server bị tắt theo, để không còn nửa cặp chạy lơ lửng.

<sub>*The script also starts the scene server **first**, then the API; if the API fails to start, the scene server is stopped too, so no half-started pair is left running.*</sub>

🔗 **Mã nguồn / Code:** [which venv the scene server and the API use](../../sim/scripts/run_scene.sh#L29-L42) ·
[`start_scene`](../../sim/scripts/run_scene.sh#L97-L113) ·
[`start_api`](../../sim/scripts/run_scene.sh#L115-L127) ·
[`start`: scene first, then API, no half pair](../../sim/scripts/run_scene.sh#L129-L143) ·
[`SCENE_CALL`, the `docker exec` line](../../mk/mujoco.mk#L32-L32)

## 2. Hai mô phỏng, hai container / Two sims, two containers

Tên container là `aiworker_<distro>`, với `<distro>` là bản ROS 2: `humble` hoặc `jazzy`. MuJoCo mặc định là `humble`. Isaac Lab cần Python 3.12, nên `SIM=issac` tự chọn `jazzy`. Hệ quả: **hai chế độ chạy trong hai container khác nhau**, mỗi container có cổng và ROS domain riêng.

<sub>*The container name is `aiworker_<distro>`, where `<distro>` is the ROS 2 release: `humble` or `jazzy`. MuJoCo defaults to `humble`. Isaac Lab needs Python 3.12, so `SIM=issac` picks `jazzy` by itself. The result: **the two modes run in two different containers**, each with its own ports and ROS domain.*</sub>

**Dự đoán trước khi chạy:** tôi đoán cả hai chế độ dùng *cùng một* container `aiworker_humble`, chỉ khác venv.

<sub>*Prediction before the run: I guessed both modes use the *same* container `aiworker_humble`, only the venv differs.*</sub>

![Two rows: SIM=mujoco goes to aiworker_humble, mujoco_venv, scene port 22021, API 21021; SIM=issac goes to aiworker_jazzy, issac_venv, scene port 22022, API 21022](img/en/30_sim_modes.svg)

Chạy thật (`python3 docs/explain/tools/sim_overview_demo.py`, `make -n`, không chạy gì):

<sub>*Real run (`make -n`, nothing executed):*</sub>

```text
make run SIM=mujoco
  container : aiworker_humble
  inside    : BACKEND=-  SCENE=workbench_pick_place  PORT=21021  SCENE_PORT=22021  ROS_DISTRO=humble  ROS_DOMAIN_ID=51  MOTION=1
  script    : bash sim/scripts/run_scene.sh start
make run SIM=issac
  container : aiworker_jazzy
  inside    : BACKEND=issac  SCENE=workbench_pick_place  PORT=21022  SCENE_PORT=22022  ROS_DISTRO=jazzy  ROS_DOMAIN_ID=52  MOTION=1
  script    : bash /workdir/aiworker_robot_wt_aw30/sim/scripts/run_scene.sh start
```

Dự đoán **sai**: Isaac chạy trong `aiworker_jazzy`, không phải `aiworker_humble`. Con số khác nhau (cổng 22021 và 22022, domain 51 và 52) có chủ ý: hai container cùng máy không giẫm lên nhau, và cả hai cũng tránh các cổng và domain mà mô phỏng `kcare_sim` dùng (`reserved.txt`, một test kiểm).

<sub>*The prediction was **wrong**: Isaac runs in `aiworker_jazzy`, not `aiworker_humble`. The different numbers (ports 22021 and 22022, domains 51 and 52) are on purpose: two containers on one machine do not step on each other, and both avoid the ports and domains the `kcare_sim` sim uses (`reserved.txt`, checked by a test).*</sub>

Với MuJoCo, `BACKEND` không được đặt: `scene_server.py` đọc `os.environ.get("BACKEND") or "mujoco"`, nên thiếu nghĩa là MuJoCo. Cổng API (21021/21022) và cổng scene (22021/22022, bằng API + 1000) đều đi theo **chế độ**, không theo distro.

<sub>*For MuJoCo, `BACKEND` is not set: `scene_server.py` reads `os.environ.get("BACKEND") or "mujoco"`, so missing means MuJoCo. The API port (21021/21022) and the scene port (22021/22022, API + 1000) both follow the **mode**, not the distro.*</sub>

🔗 **Mã nguồn / Code:** [`humble.env`: ports, domain, python](../../sim/docker/ros/humble.env#L1-L20) ·
[`jazzy.env`](../../sim/docker/ros/jazzy.env#L1-L19) ·
[container name and image](../../mk/container.mk#L14-L20) ·
[ports that kcare_sim uses](../../sim/docker/ros/reserved.txt#L1-L4) ·
[`docs/containers.md`: the family and the ports](../containers.md#L1-L49)

## 3. Trong container có gì: ba venv / What is inside: three venvs

Một container, ba venv, mỗi venv một việc. Hai danh sách gói nằm trong repo này; danh sách thứ ba thì không.

<sub>*One container, three venvs, one job each. Two package lists are in this repo; the third is not.*</sub>

| Venv | Ai dùng / Who uses it | Gói chính / Main packages |
|---|---|---|
| `aiworker_venv` | API của robot_agent<br><sub>*the robot_agent API*</sub> | `fastapi`, `uvicorn`, `pydantic`, `numpy`, `Pillow` (`sim/requirements/robot.txt`) |
| `mujoco_venv` | scene server, `BACKEND=mujoco`<br><sub>*scene server, `BACKEND=mujoco`*</sub> | `mujoco`, `trimesh`, `coacd`, `scipy`, `imageio` (`sim/requirements/mujoco.txt`) |
| `issac_venv` | scene server, `BACKEND=issac`<br><sub>*scene server, `BACKEND=issac`*</sub> | Isaac Lab; danh sách khóa nằm ở robot_body (`mk/isaac.mk`), không phải ở đây<br><sub>*Isaac Lab; the pinned list is robot_body's (`mk/isaac.mk`), not this repo's*</sub> |

Các venv nằm trong **hệ tệp riêng của container** (`/venv`, một volume có tên), không nằm trong thư mục bạn gắn vào. Xóa và tạo lại container không làm mất venv; Docker cần quyền `docker` cho người dùng.

<sub>*The venvs live in the **container's own filesystem** (`/venv`, a named volume), not in a folder you mounted. Recreating the container does not lose the venvs; Docker needs your user in the `docker` group.*</sub>

Image `aiworker:<distro>` do robot_body dựng. Repo này **không có Dockerfile**: nó chỉ khai báo danh sách apt (`common.apt` cộng `<distro>.apt`), danh sách pip và tên venv trong `mk/container.mk`.

<sub>*The image `aiworker:<distro>` is built by robot_body. This repo has **no Dockerfile**: it only declares the apt lists (`common.apt` plus `<distro>.apt`), the pip lists and the venv names in `mk/container.mk`.*</sub>

🔗 **Mã nguồn / Code:** [what the repo declares: apt, venv, pip, data, env](../../mk/container.mk#L21-L36) ·
[`robot.txt`](../../sim/requirements/robot.txt#L1-L10) ·
[`mujoco.txt`](../../sim/requirements/mujoco.txt#L1-L12) ·
[the apt list and why each package](../../sim/docker/ros/common.apt#L1-L12) ·
[the venv table of `docs/containers.md`](../containers.md#L1-L14)

## 4. Scene server: một tệp cảnh, hai engine / Scene server: one scene file, two engines

Cảnh được viết **một lần** bằng tệp MJCF trong `sim/scenes/` (ví dụ `workbench_pick_place.xml`). Nó gồm mô hình robot tải về và `_common.xml` (sàn, đèn). MuJoCo đọc thẳng tệp đó. Isaac dựng sân khấu **từ mô hình MuJoCo đã biên dịch**, rồi từ chối khởi động nếu sân khấu lệch mô hình (kiểm bằng `parity.json`).

<sub>*The scene is written **once** as an MJCF file in `sim/scenes/` (for example `workbench_pick_place.xml`). It includes the downloaded robot model and `_common.xml` (floor, lights). MuJoCo reads that file directly. Isaac builds its stage **from the compiled MuJoCo model**, then refuses to start if the stage differs from the model (checked by `parity.json`).*</sub>

`scene_server.py` là cùng một chương trình cho cả hai engine. Biến `BACKEND` chỉ chọn **driver**: `AiworkerMujocoDriver` hoặc `isaac_driver.build`. Isaac thực chất bọc cùng driver MuJoCo (`isaac_class(AiworkerMujocoDriver)`), nên lệnh, động học và trạng thái là một.

<sub>*`scene_server.py` is the same program for both engines. The `BACKEND` variable only picks the **driver**: `AiworkerMujocoDriver` or `isaac_driver.build`. Isaac wraps the same MuJoCo driver (`isaac_class(AiworkerMujocoDriver)`), so commands, kinematics and state are one thing.*</sub>

Khác biệt về luồng: engine MuJoCo chạy trong thread của nó và HTTP phục vụ ở thread chính (`door.serve_forever()`). Isaac có vòng lặp riêng nên giữ thread chính (`driver.spin(stop)`) và HTTP chạy bên cạnh. Camera cũng khác: MuJoCo (khi `rclpy` import được) đăng ảnh lên topic ROS `/aiworker/<camera>/image_raw`; Isaac không đăng topic nào, API **hỏi ảnh qua HTTP** (`--camera-kind http`).

<sub>*A difference in threads: the MuJoCo engine runs in its own thread and HTTP is served on the main thread (`door.serve_forever()`). Isaac has its own loop, so it keeps the main thread (`driver.spin(stop)`) and HTTP runs beside it. Cameras differ too: MuJoCo (when `rclpy` imports) publishes images on the ROS topic `/aiworker/<camera>/image_raw`; Isaac publishes no topic, and the API **polls the images over HTTP** (`--camera-kind http`).*</sub>

Tuyến HTTP của scene server (cùng cho cả hai): `GET /health`, `/capabilities`, `/state`, `/scene`, `/snapshot.png?camera=`; `POST /command`, `/cancel`, `/estop`. Với `MOTION=1` thêm `/joint_states`, `/tool_pose`, `POST /move_joints`. `make run` mặc định bật `MOTION=1`, nhưng chạy tay `scene_server.py` thì mặc định **tắt** (chỉ là cảnh nền).

<sub>*The scene server's HTTP routes (the same for both): `GET /health`, `/capabilities`, `/state`, `/scene`, `/snapshot.png?camera=`; `POST /command`, `/cancel`, `/estop`. With `MOTION=1` also `/joint_states`, `/tool_pose`, `POST /move_joints`. `make run` turns `MOTION=1` on by default, but running `scene_server.py` by hand defaults to **off** (background scene only).*</sub>

🔗 **Mã nguồn / Code:** [`build_driver`: BACKEND picks the driver](../../sim/scripts/scene_server.py#L55-L70) ·
[`serve`: an engine with its own loop keeps the thread](../../sim/scripts/scene_server.py#L110-L118) ·
[the header: routes and `MOTION`](../../sim/scripts/scene_server.py#L1-L19) ·
[Isaac wraps the MuJoCo driver](../../aiworker_robot/isaac_driver.py#L16-L25) ·
[the scene file includes the robot and `_common.xml`](../../sim/scenes/workbench_pick_place.xml#L1-L6) ·
[`load_scene`](../../sim/scripts/scene_loader.py#L75-L86) ·
[`docs/isaac.md`: live service, parity](../isaac.md#L1-L30)

## 5. Mã nằm ở đâu: gắn vào, chỉ đọc / Where the code lives: mounted, mostly read-only

Container không chứa mã của repo. Thư mục cha của các repo được gắn **chỉ đọc** vào `/workdir`; **checkout chính** của repo này được gắn **ghi được**. Một lần chạy dùng mã của checkout nơi bạn gọi `make` (kể cả worktree) và chỉ ghi vào `$SIM_OUT`, tức `sim/out` của checkout chính. Vì vậy `make status` và `make terminate` ở bất kỳ checkout nào cũng thấy cùng một dịch vụ.

<sub>*The container holds no repo code. The parent folder of the repos is mounted **read-only** at `/workdir`; this repo's **main checkout** is mounted **writable**. A run uses the code of the checkout where you called `make` (a worktree too) and writes only into `$SIM_OUT`, the main checkout's `sim/out`. So `make status` and `make terminate` from any checkout see the same service.*</sub>

Hai đường dẫn khác nhau trong dòng chạy thật ở bước 2 là do điều này: `-w /workdir/aiworker_robot_wt_aw30` là mã đang chạy, còn `SIM_OUT=/workdir/aiworker_robot/sim/out` là chỗ ghi duy nhất. Robot thật không được nối: container không có thiết bị phần cứng.

<sub>*The two different paths in the step 2 run come from this: `-w /workdir/aiworker_robot_wt_aw30` is the running code, `SIM_OUT=/workdir/aiworker_robot/sim/out` is the only place to write. The real robot is not connected: the container has no hardware devices.*</sub>

🔗 **Mã nguồn / Code:** [`docs/containers.md`: mounts](../containers.md#L17-L23) ·
[`SCENE_CODE_ENV`: the code folders the container sees](../../mk/mujoco.mk#L30-L31) ·
[where the output goes: `OUT=` in `run_scene.sh`](../../sim/scripts/run_scene.sh#L43-L51)

## 6. Bạn phải thấy / You should see

Điều kiện: có `make` và `python3`, và repo `robot_body` nằm cạnh repo này (hoặc đưa đường dẫn làm đối số). Không cần Docker.

<sub>*Requirement: `make` and `python3`, and the `robot_body` repo next to this one (or pass its path as an argument). Docker is not needed.*</sub>

```text
python3 docs/explain/tools/sim_overview_demo.py
```

Bạn phải thấy: đúng 6 dòng `make run ...` như bước 2 (hai khối ba dòng), rồi hai dòng `humble.env` / `jazzy.env` (ubuntu 22.04 python 3.10 domain 51 port 22021; ubuntu 24.04 python 3.12 domain 52 port 22021, the env files' mujoco value), rồi hai dòng danh sách gói và dòng `issac_venv: no list in this repo`. Tôi đã chạy đúng lệnh này và nhận được kết quả đó (tệp demo).

<sub>*You should see: exactly the `make run ...` blocks of step 2 (two blocks of three lines), then the `humble.env` / `jazzy.env` lines (ubuntu 22.04 python 3.10 domain 51 port 22021; ubuntu 24.04 python 3.12 domain 52 port 22021, the env files' mujoco value), then two package-list lines and the line `issac_venv: no list in this repo`. I ran exactly this command and got that result (the demo file).*</sub>

## 7. Nếu không thấy / If you do not see it

Ba lỗi thường gặp (đọc từ chữ trong `Makefile`; tôi **chưa** cố tình gây từng lỗi):

<sub>*Three common failures (read from the text of the `Makefile`; I did **not** trigger each on purpose):*</sub>

1. `mk/robot.mk not found in ROBOT_BODY_DIR=...`: repo `robot_body` không nằm cạnh. Truyền đường dẫn: `python3 docs/explain/tools/sim_overview_demo.py <thư mục robot_body>`.<br><sub>*`mk/robot.mk not found in ROBOT_BODY_DIR=...`: the `robot_body` repo is not next to this one. Pass its path as the argument.*</sub>
2. `robot_body ... is too old (no mk/container.mk)` hoặc `no mk/repo.mk`: robot_body quá cũ; cập nhật nó.<br><sub>*`robot_body ... is too old (no mk/container.mk)` or `no mk/repo.mk`: that robot_body is too old; update it.*</sub>
3. `unknown ROBOT=...` hoặc `no sim/docker/ros/<distro>.env`: một biến môi trường `ROBOT` hay `ROS_DISTRO` lạ trong shell của bạn làm `make` từ chối. Bỏ biến đó đi.<br><sub>*`unknown ROBOT=...` or `no sim/docker/ros/<distro>.env`: a stray `ROBOT` or `ROS_DISTRO` variable in your shell makes `make` refuse. Unset it.*</sub>

🔗 **Mã nguồn / Code:** [the `robot_body` checks in the `Makefile`](../../Makefile#L24-L40) ·
[the settings checks in `mk/common.mk`](../../mk/common.mk#L12-L36) ·
[`docs/commands.md`: check without docker](../commands.md#L44-L47)

## 8. Chỗ thực tế không khớp ý tưởng / Where reality does not match the idea

- **Tài liệu `scenes.md` cũ.** Nó nói "chưa có cầu ROS (không có joint states, không có lệnh)" và "Not run: docker container, ROS". Nhưng `run_scene.sh` và `scene_server.py` đã đăng topic camera ROS và, với `MOTION=1`, phục vụ `/joint_states` và lệnh; `docs/isaac.md` ghi Isaac đã chạy thật trong container. Trang này theo code, không theo `scenes.md`.<br><sub>*`scenes.md` is stale. It says "no ROS bridge yet (no joint states, no commands)" and "Not run: docker container, ROS". But `run_scene.sh` and `scene_server.py` publish ROS camera topics and, with `MOTION=1`, serve `/joint_states` and commands; `docs/isaac.md` records Isaac running in the container. This page follows the code, not `scenes.md`.*</sub>
- **Hai cảnh mặc định cho Isaac.** `make run SIM=issac` dùng `workbench_pick_place` (kết quả bước 2), còn `make check SIM=issac` dùng `shelf_to_cart_box` nếu bạn không đặt `SCENE`. Cùng chế độ nhưng hai mặc định khác nhau.<br><sub>*Two default scenes for Isaac. `make run SIM=issac` uses `workbench_pick_place` (the step 2 result), while `make check SIM=issac` uses `shelf_to_cart_box` when you do not set `SCENE`. Same mode, two defaults.*</sub>
- **Hai kiểu đường dẫn script.** Dòng của MuJoCo gọi `bash sim/scripts/run_scene.sh` (tương đối theo `-w`), dòng của Isaac gọi `bash /workdir/<checkout>/sim/scripts/run_scene.sh` (tuyệt đối). Cùng script, hai cách gọi, vì hai macro (`SCENE_CALL` và `ISSAC_LIVE_CALL`) viết riêng.<br><sub>*Two styles of script path. MuJoCo's line calls `bash sim/scripts/run_scene.sh` (relative to `-w`), Isaac's calls `bash /workdir/<checkout>/sim/scripts/run_scene.sh` (absolute). Same script, two calls, because two macros (`SCENE_CALL` and `ISSAC_LIVE_CALL`) are written separately.*</sub>
- **Dự đoán sai ở bước 2** (cùng container) đã ghi ở trên: `docs/containers.md` nói "ONE container" theo từng distro, dễ bị đọc thành "một container cho cả hai chế độ".<br><sub>*The wrong prediction in step 2 (same container) is recorded above: `docs/containers.md` says "ONE container" per distro, which is easy to read as "one container for both modes".*</sub>

🔗 **Mã nguồn / Code:** [`scenes.md` lines on the ROS bridge and "Not run"](../scenes.md#L68-L70) ·
[`ISSAC_SCENE` default](../../mk/issac.mk#L23-L23) ·
[`ISSAC_LIVE_CALL`](../../mk/issac.mk#L53-L53)

## 9. Chưa kiểm / Not checked

- Chưa chạy container, Docker, `run_scene.sh`, scene server, API, MuJoCo hay Isaac. Chỉ `make -n` với `DOCKER=echo` và đọc tệp.<br><sub>*Not run: a container, Docker, `run_scene.sh`, the scene server, the API, MuJoCo or Isaac. Only `make -n` with `DOCKER=echo` and reading files.*</sub>
- Dòng `RUNNING` và thời gian khởi động (Isaac biên dịch shader vài phút lần đầu) lấy từ `docs/isaac.md`, **không** tự đo.<br><sub>*The `RUNNING` line and the start-up times (Isaac compiles shaders for minutes on the first start) come from `docs/isaac.md`, **not** measured by me.*</sub>
- Các câu về luồng (MuJoCo giữ HTTP ở thread chính, Isaac giữ vòng lặp) đọc từ `scene_server.py`, chưa quan sát khi chạy.<br><sub>*The thread statements (MuJoCo serves HTTP on the main thread, Isaac keeps the loop) are read from `scene_server.py`, not observed while running.*</sub>
- Ba lỗi ở bước 7 chưa được gây ra thật.<br><sub>*The three failures of step 7 were not triggered.*</sub>
- Chưa có người mới đọc thử trang này (newcomer read chưa làm).<br><sub>*No newcomer has read this page yet (newcomer read not done).*</sub>

## 10. Nhìn lại / Looking back

- `make` ở host chỉ gọi `docker exec`; mọi tiến trình mô phỏng chạy trong container.<br><sub>*`make` on the host only calls `docker exec`; every sim process runs in the container.*</sub>
- Mỗi lần `run` bật hai tiến trình: scene server (venv của engine) và API (`aiworker_venv`), nói chuyện qua HTTP.<br><sub>*Each `run` starts two processes: the scene server (the engine's venv) and the API (`aiworker_venv`), talking over HTTP.*</sub>
- MuJoCo: `aiworker_humble`, cổng 22021 và 21021. Isaac: `aiworker_jazzy`, cổng 22022 và 21022. Hai container khác nhau.<br><sub>*MuJoCo: `aiworker_humble`, ports 22021 and 21021. Isaac: `aiworker_jazzy`, ports 22022 and 21022. Two different containers.*</sub>
- Một tệp cảnh MJCF; chỉ driver (`BACKEND`) đổi giữa hai engine.<br><sub>*One MJCF scene file; only the driver (`BACKEND`) changes between the two engines.*</sub>

### Tự hỏi / Ask yourself

1. Bạn gõ `make run SIM=issac` và quên đặt `ROS_DISTRO`. Container nào được dùng, và cổng API là bao nhiêu?<br><sub>*You type `make run SIM=issac` and forget `ROS_DISTRO`. Which container is used, and what is the API port?*</sub>
2. Bạn `pip install` một gói vào `mujoco_venv`. API của robot_agent có thấy gói đó không? Vì sao?<br><sub>*You `pip install` a package into `mujoco_venv`. Does the robot_agent API see it? Why?*</sub>
3. Bạn đang ở một worktree và gọi `make run SIM=mujoco`. Mã của checkout nào chạy, và log được ghi vào đâu?<br><sub>*You are in a worktree and call `make run SIM=mujoco`. Whose code runs, and where is the log written?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. `aiworker_jazzy`, vì `SIM=issac` tự chọn `jazzy`; cổng API là `21022` (scene `22022`, domain 52). Bước 2.

<sub>*`aiworker_jazzy`, because `SIM=issac` picks `jazzy` by itself; the API port is `21022` (scene `22022`, domain 52). Step 2.*</sub>

2. Không. API chạy bằng `aiworker_venv`, một venv khác; chỉ scene server dùng `mujoco_venv`. Bước 1 và 3.

<sub>*No. The API runs with `aiworker_venv`, a different venv; only the scene server uses `mujoco_venv`. Steps 1 and 3.*</sub>

3. Mã của **worktree** bạn đang đứng (`-w /workdir/<worktree>`), còn log và tệp pid được ghi vào `sim/out` của **checkout chính** (`SIM_OUT`). Bước 5.

<sub>*The code of the **worktree** you stand in (`-w /workdir/<worktree>`), while the log and pid files go to `sim/out` of the **main checkout** (`SIM_OUT`). Step 5.*</sub>

</details>

### Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Nội dung / What |
|---|---|---|
| [`sim/scripts/run_scene.sh`](../../sim/scripts/run_scene.sh) | 29-143 | venv, `start_scene`, `start_api`, `start` |
| [`sim/scripts/scene_server.py`](../../sim/scripts/scene_server.py) | 55-118 | `build_driver`, `serve` |
| [`mk/container.mk`](../../mk/container.mk) | 14-36 | name, image, venvs, pip lists |
| [`mk/mujoco.mk`](../../mk/mujoco.mk) | 30-32 | `docker exec` of MuJoCo |
| [`mk/issac.mk`](../../mk/issac.mk) | 23-53 | Isaac scene default, live call |
| [`sim/docker/ros/humble.env`](../../sim/docker/ros/humble.env) | 1-20 | ports, domain, python |
| [`aiworker_robot/isaac_driver.py`](../../aiworker_robot/isaac_driver.py) | 16-25 | Isaac wraps the MuJoCo driver |
| [`docs/containers.md`](../containers.md) | 1-49 | the container family |
