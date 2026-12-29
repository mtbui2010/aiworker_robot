# Đường đi Isaac của AI Worker: cái gì chạy được, cái gì chưa chạy

# The Isaac path of the AI Worker: what is supported and what was not run

Trang này dạy bạn **làm** một việc: dựng driver Isaac của AI Worker bằng một "thế giới giả", rồi tận mắt thấy nó **từ chối** khi cảnh Isaac lệch khỏi cảnh MuJoCo. Không cần Isaac, GPU, docker hay mạng. Phần cần Isaac thật được ghi rõ là **chưa chạy**.

<sub>*This page teaches you to **do** one thing: build the AI Worker's Isaac driver on a fake world, then see it **refuse** when the Isaac scene drifts from the MuJoCo scene. No Isaac, GPU, docker or network is needed. The parts that need real Isaac are marked **not run**.*</sub>

Mọi kết quả trong bài là **chạy thật** của [`tools/isaac_path_demo.py`](tools/isaac_path_demo.py) (5 ca, dự đoán viết trước) và của 50 test có sẵn của repo. Không chạy docker, container mô phỏng, Isaac, và không dùng các cổng 21020-21022, 22021, 22041.

<sub>*Every result here is a **real run** of [`tools/isaac_path_demo.py`](tools/isaac_path_demo.py) (5 cases, predictions written first) and of 50 existing tests of this repo. No docker, no sim container, no Isaac and none of the ports 21020-21022, 22021, 22041 was used.*</sub>

## Trước khi bắt đầu: ba từ cần biết / Before you start: three words

- **Driver (bộ điều khiển):** phần code nhận lệnh, giữ trạng thái robot và trả kết quả. Ở đây driver Isaac **là** driver MuJoCo cộng thêm một động cơ vật lý khác.<br><sub>*Driver: the code that takes commands, keeps the robot's state and returns results. Here the Isaac driver **is** the MuJoCo driver plus another physics engine.*</sub>
- **Stage (cảnh dựng):** thế giới 3D mà Isaac đang giữ: robot, bàn, vật, camera.<br><sub>*Stage: the 3D world Isaac holds: robot, bench, items, cameras.*</sub>
- **Parity (kiểm khớp):** so từng vật trong cảnh dựng với cảnh MuJoCo. Lệch dù 1 cm thì không phục vụ.<br><sub>*Parity: compare every thing on the stage with the MuJoCo scene. Off by even 1 cm means: do not serve.*</sub>

## 1. Vấn đề và ý tưởng: một nguồn cảnh duy nhất / The problem and the idea: one source of the scene

Nếu mô phỏng MuJoCo và Isaac mỗi bên có một bản cảnh riêng, sớm muộn hai bản sẽ lệch nhau. Khi đó "chạy được trên MuJoCo" không còn nói gì về Isaac.

<sub>*If the MuJoCo and the Isaac simulations each had their own copy of the scene, the copies would drift apart. Then "it works on MuJoCo" would say nothing about Isaac.*</sub>

Repo chọn cách ngược lại: chỉ có **một** tệp cảnh. MuJoCo biên dịch nó. Isaac **dựng cảnh từ mô hình MuJoCo đã biên dịch**, rồi kiểm khớp. Nếu khác, tiến trình dừng với mã 1.

<sub>*The repo does the opposite: there is **one** scene file. MuJoCo compiles it. Isaac **builds its stage from the compiled MuJoCo model**, then checks parity. If they differ, the process ends with status 1.*</sub>

![The scene file, the MuJoCo model, the Isaac stage, the parity check, serve or refuse](img/en/33_isaac_path.svg)

Con số "100 vật" là của cảnh `workbench_pick_place` (kết quả bước 3 bên dưới); cảnh khác có số khác.

<sub>*The "100 things" is for the scene `workbench_pick_place` (result of step 3 below); another scene gives another number.*</sub>

🔗 **Mã nguồn / Code:** [`robot.yaml`, backend `issac` dùng cùng cảnh với `mujoco`](../../robot.yaml#L203-L213) · [`docs/isaac.md`, đoạn "The live service"](../isaac.md#L3-L44)

## 2. Hai đường Isaac, không phải một / Two Isaac paths, not one

`docs/isaac.md` nói về **hai** việc khác nhau. Dễ nhầm, vì cả hai đều gọi là `SIM=issac`.

<sub>*`docs/isaac.md` talks about **two** different things. Easy to mix up, because both are called `SIM=issac`.*</sub>

| | Dịch vụ sống<br><sub>*Live service*</sub> | Bản xem một lần<br><sub>*One-shot view*</sub> |
|---|---|---|
| lệnh<br><sub>*command*</sub> | `make run SIM=issac` | `make check SIM=issac` |
| code | [`aiworker_robot/isaac_driver.py`](../../aiworker_robot/isaac_driver.py#L16-L25) + động cơ của robot_body | [`sim/isaac/issac_view.py`](../../sim/isaac/issac_view.py) |
| cảnh lấy từ<br><sub>*scene comes from*</sub> | mô hình MuJoCo đã biên dịch<br><sub>*the compiled MuJoCo model*</sub> | tệp MJCF qua `MjcfConverter`<br><sub>*the MJCF file through `MjcfConverter`*</sub> |
| có API, camera, lệnh?<br><sub>*API, cameras, commands?*</sub> | có (cổng 22022 và 21022)<br><sub>*yes (ports 22022 and 21022)*</sub> | không, chỉ ghi `view.json`<br><sub>*no, only writes `view.json`*</sub> |
| trang này chạy<br><sub>*this page ran*</sub> | phần driver, với thế giới giả<br><sub>*the driver part, with a fake world*</sub> | chỉ test chạy khô<br><sub>*only the dry-run tests*</sub> |

Trang này nói về cột trái. Cột phải chỉ có test chạy khô (`make -n`) và test thuần Python; chạy thật nó cần Isaac Lab.

<sub>*This page is about the left column. The right column has only dry-run (`make -n`) tests and pure-Python tests; to run it for real you need Isaac Lab.*</sub>

🔗 **Mã nguồn / Code:** [`docs/isaac.md`, bản xem một lần](../isaac.md#L46-L58) · [`tests/test_isaac_files.py`](../../tests/test_isaac_files.py#L27-L38)

## 3. Đọc `isaac_driver.py`: 25 dòng / Reading `isaac_driver.py`: 25 lines

Cả tệp chỉ có một hàm `build`. Nó làm ba việc nhỏ rồi giao cho robot_body.

<sub>*The whole file is one function, `build`. It does three small things, then hands over to robot_body.*</sub>

1. Chọn cảnh: biến môi trường `SCENE`, nếu không có thì cảnh khai trong `robot.yaml`.<br><sub>*Pick the scene: the `SCENE` environment variable, else the scene declared in `robot.yaml`.*</sub>
2. Tạo một lớp mới bằng `isaac_class(AiworkerMujocoDriver)`: lớp đó là driver MuJoCo của robot **cộng** phần vật lý Isaac. Lệnh, động học, trạng thái, mã lỗi là **cùng một code** với MuJoCo.<br><sub>*Make a new class with `isaac_class(AiworkerMujocoDriver)`: the robot's MuJoCo driver **plus** the Isaac physics. Commands, kinematics, state and error codes are the **same code** as in MuJoCo.*</sub>
3. Nếu có `ISSAC_OUT`, ghi tệp bằng chứng (`parity.json`, `perf.json`) vào đó, rồi gọi `start_isaac`.<br><sub>*If `ISSAC_OUT` is set, write the evidence files (`parity.json`, `perf.json`) there, then call `start_isaac`.*</sub>

`start_isaac` (trong robot_body, không phải repo này) dựng thế giới, chụp ảnh đầu tiên, rồi gọi kiểm khớp. Tham số `world_factory` là chỗ test cắm một thế giới giả vào chỗ Isaac thật.

<sub>*`start_isaac` (in robot_body, not in this repo) builds the world, takes the first pictures, then runs the parity check. The `world_factory` argument is where tests plug in a fake world in place of real Isaac.*</sub>

Hệ quả quan trọng: **repo này không định nghĩa cảnh, vật hay camera của Isaac** (docstring của tệp nói đúng điều đó). Mọi thứ đó đến từ mô hình MuJoCo.

<sub>*An important consequence: **this repo defines no scene, object or camera of Isaac** (the file's docstring says so). All of it comes from the MuJoCo model.*</sub>

🔗 **Mã nguồn / Code:** [`build()`, dòng 16-25](../../aiworker_robot/isaac_driver.py#L16-L25) · [nơi scene server gọi nó](../../sim/scripts/scene_server.py#L55-L60)

## 4. Bạn phải thấy / You should see

**Dự đoán trước khi chạy:** ca 1 dựng được driver với 0 khác biệt; ca 2 chọn đúng `bin_sorting.xml`; ca 3 bị từ chối vì lệch 1 cm; ca 4 báo thiếu `isaaclab`; ca 5 báo không hỗ trợ depth.

<sub>***Prediction before the run:** case 1 builds the driver with 0 differences; case 2 picks `bin_sorting.xml`; case 3 is refused for a 1 cm drift; case 4 reports `isaaclab` missing; case 5 reports depth unsupported.*</sub>

Lệnh (cần Python có `mujoco`; robot_body và robot_agent nằm cạnh repo này; cảnh đã tải bằng `make fetch-models`):

<sub>*Command (needs a Python with `mujoco`; robot_body and robot_agent next to this repo; scenes fetched with `make fetch-models`):*</sub>

```
PYTHONPATH=<robot_body>:<robot_agent> python docs/explain/tools/isaac_path_demo.py
```

Kết quả thật (cắt gọn; mujoco 3.17.0, cảnh `workbench_pick_place`):

<sub>*Real result (trimmed; mujoco 3.17.0, scene `workbench_pick_place`):*</sub>

```
PARITY compared=100 differences=0
1. build with a fake world   -> class=IsaacAiworkerMujocoDriver is_mujoco_driver=True device=isaac
                                scene=workbench_pick_place.xml compared=100 differences=0 files=['parity.json']  match: True
PARITY compared=113 differences=0
2. SCENE=bin_sorting         -> bin_sorting.xml                                                                  match: True
PARITY compared=100 differences=1
PARITY moved geom world/0: pos expected [-0.019353, 0.00016, 0.310922], found [-0.009352999999999998, 0.00016, 0.310922]
FAILED isaac start: the Isaac stage differs from the scene: moved geom world/0: ...
3. a stage that differs by 1 cm -> DriverError: the Isaac stage differs from the scene: moved geom world/0 ...    match: True
FAILED isaac start: No module named 'isaaclab'
4. the real world, no Isaac Lab -> ModuleNotFoundError: No module named 'isaaclab'                              match: True
5. colour + depth shot          -> RgbdUnsupported: RGB-D (depth) is not supported by the isaac backend         match: True
```

Cả 5 dự đoán **đúng**, không ca nào sai. Ca 3 là ca đáng nhìn: ta xê dịch một hình 1 cm trong cảnh giả và driver từ chối, nêu tên hình và vị trí. Ca 4 **không phải lỗi**: không có Isaac Lab thì `FAILED isaac start` là kết quả đúng.

<sub>*All 5 predictions were **right**; none was wrong. Case 3 is the one to look at: we shifted one shape by 1 cm in the fake stage and the driver refused, naming the shape and the position. Case 4 is **not a bug**: without Isaac Lab, `FAILED isaac start` is the right answer.*</sub>

Ngoài demo, bộ test liên quan chạy xanh: `tests.test_issac_live`, `test_isaac_files`, `test_isaac_mjcf`, `test_isaac_shared`: **50 test, OK, 74 giây** (mujoco 3.17.0, robot_body và robot_agent trên `PYTHONPATH`, không docker).

<sub>*Besides the demo, the related tests ran green: `tests.test_issac_live`, `test_isaac_files`, `test_isaac_mjcf`, `test_isaac_shared`: **50 tests, OK, 74 seconds** (mujoco 3.17.0, robot_body and robot_agent on `PYTHONPATH`, no docker).*</sub>

🔗 **Mã nguồn / Code:** [`tools/isaac_path_demo.py`](tools/isaac_path_demo.py) · [`FakeWorld` của test](../../tests/test_issac_live.py#L36-L84) · [`Driver`: parity ghi ra tệp](../../tests/test_issac_live.py#L96-L107)

## 5. Nếu không thấy / If you do not see it

1. **`ModuleNotFoundError: robot_body` hoặc `mujoco`.** Dùng Python có `mujoco` và đặt `PYTHONPATH` tới robot_body và robot_agent.<br><sub>*`ModuleNotFoundError: robot_body` or `mujoco`. Use a Python that has `mujoco` and put robot_body and robot_agent on `PYTHONPATH`.*</sub>
2. **Test bị bỏ qua (skip) với "needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run".** Chạy `make fetch-models` để có `sim/third_party`; demo cần các tệp mô hình đó.<br><sub>*Tests are skipped with "needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run". Run `make fetch-models` to get `sim/third_party`; the demo needs those model files.*</sub>
3. **Số `compared` khác 100.** Bình thường: nó phụ thuộc cảnh (ca 2 cho 113). Chỉ cần `differences=0`.<br><sub>*The `compared` number is not 100. Normal: it depends on the scene (case 2 gives 113). Only `differences=0` matters.*</sub>

🔗 **Mã nguồn / Code:** [`tests/body_needed.py`, lời nhắn khi thiếu robot_body](../../tests/body_needed.py#L13-L14) · [`tests/test_issac_live.py`, điều kiện `READY`](../../tests/test_issac_live.py#L28-L33)

## 6. Cái gì được hỗ trợ, cái gì không / What is and is not supported

| Việc<br><sub>*Thing*</sub> | Tình trạng<br><sub>*Status*</sub> | Bằng chứng<br><sub>*Evidence*</sub> |
|---|---|---|
| lệnh, giới hạn, mã lỗi như MuJoCo<br><sub>*commands, limits, error codes as in MuJoCo*</sub> | cùng code; chạy với thế giới giả<br><sub>*same code; run with a fake world*</sub> | ca 1, 5 test<br><sub>*case 1, 5 tests*</sub> |
| cảnh Isaac lệch cảnh MuJoCo<br><sub>*Isaac stage differs from the MuJoCo scene*</sub> | bị từ chối, thoát mã 1<br><sub>*refused, exit 1*</sub> | ca 3, `ExitStatus`<br><sub>*case 3, `ExitStatus`*</sub> |
| chọn cảnh bằng `SCENE`<br><sub>*choose scene with `SCENE`*</sub> | chạy<br><sub>*run*</sub> | ca 2<br><sub>*case 2*</sub> |
| ảnh màu (RGB) từ camera<br><sub>*colour (RGB) pictures from cameras*</sub> | có, nhưng đo thật chỉ trong tài liệu<br><sub>*yes, but measured for real only per the docs*</sub> | `docs/isaac.md` (3.0 khung/giây/camera)<br><sub>*`docs/isaac.md` (3.0 frames/s per camera)*</sub> |
| ảnh màu + độ sâu (RGB-D)<br><sub>*colour + depth (RGB-D)*</sub> | **không hỗ trợ**, trả 501<br><sub>***not supported**, answers 501*</sub> | ca 5<br><sub>*case 5*</sub> |
| `find`, `pick`, `place` (cần depth)<br><sub>*`find`, `pick`, `place` (need depth)*</sub> | **không làm được** trên Isaac<br><sub>***cannot be done** on Isaac*</sub> | `CHANGELOG.md`, dòng "has no depth"<br><sub>*`CHANGELOG.md`, the "has no depth" line*</sub> |
| đổi cảnh khi đang chạy<br><sub>*change scene while running*</sub> | **không**: phải khởi động lại<br><sub>***no**: restart needed*</sub> | robot_body báo "another scene needs a restart"<br><sub>*robot_body says "another scene needs a restart"*</sub> |
| humble (Python 3.10)<br><sub>*humble (Python 3.10)*</sub> | không có bản ghim; phải tự đặt `ISSAC_SPEC`<br><sub>*no pins; `ISSAC_SPEC` must be set by hand*</sub> | `docs/isaac.md`, "Pins"<br><sub>*`docs/isaac.md`, "Pins"*</sub> |

Lý do depth: `rgbd` của driver MuJoCo từ chối mọi `device` khác `mujoco`, vì ảnh MuJoCo không phải thứ Isaac nhìn thấy.

<sub>*Why no depth: the MuJoCo driver's `rgbd` refuses any `device` other than `mujoco`, because a MuJoCo picture is not what Isaac sees.*</sub>

🔗 **Mã nguồn / Code:** [`rgbd()` từ chối `device` khác `mujoco`](../../aiworker_robot/mujoco_driver.py#L123-L128) · [`CHANGELOG.md`, "SIM=issac has no depth"](../../CHANGELOG.md#L93) · [`docs/isaac.md`, Pins](../isaac.md#L77-L81)

## 7. Nhìn lại / Looking back

- Isaac ở đây **không có cảnh riêng**: nó dựng từ mô hình MuJoCo và bị kiểm khớp.<br><sub>*Isaac here has **no scene of its own**: it is built from the MuJoCo model and checked for parity.*</sub>
- `isaac_driver.py` chỉ 25 dòng vì driver Isaac **là** driver MuJoCo cộng vật lý khác.<br><sub>*`isaac_driver.py` is only 25 lines because the Isaac driver **is** the MuJoCo driver plus other physics.*</sub>
- Lệch là **không phục vụ** (thoát mã 1), không phải cảnh báo.<br><sub>*A difference means **do not serve** (exit 1), not a warning.*</sub>
- Không có depth, nên không có `pick` / `place` trên Isaac.<br><sub>*No depth, so no `pick` / `place` on Isaac.*</sub>
- Trang này chạy thế giới giả, **không** chạy Isaac thật.<br><sub>*This page ran a fake world, **not** real Isaac.*</sub>

## Tự hỏi / Ask yourself

1. Vì sao `isaac_driver.py` không có tên cảnh, vật hay camera nào?
2. Nếu stage Isaac lệch cảnh MuJoCo 1 cm, điều gì xảy ra, và tiến trình thoát với mã nào?
3. Vì sao `pick` không chạy được trên Isaac?

<sub>*1. Why does `isaac_driver.py` hold no scene, object or camera name? 2. If the Isaac stage drifts 1 cm from the MuJoCo scene, what happens, and with which exit code does the process end? 3. Why can `pick` not run on Isaac?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. Vì cảnh được dựng từ mô hình MuJoCo đã biên dịch; chỗ duy nhất định nghĩa cảnh là tệp trong `sim/scenes`.

<sub>*Because the stage is built from the compiled MuJoCo model; the only place that defines a scene is the file in `sim/scenes`.*</sub>

2. Kiểm khớp thấy 1 khác biệt, in `PARITY moved geom ...` và `FAILED isaac start`, ném `DriverError`, và tiến trình kết thúc với mã 1 (ca 3).

<sub>*The parity check finds 1 difference, prints `PARITY moved geom ...` and `FAILED isaac start`, raises `DriverError`, and the process ends with status 1 (case 3).*</sub>

3. `pick` cần ảnh độ sâu để tìm vật; driver từ chối `rgbd` khi `device` không phải `mujoco` (ca 5), nên `find`, và theo đó `pick`/`place`, không làm được.

<sub>*`pick` needs a depth picture to find the item; the driver refuses `rgbd` when `device` is not `mujoco` (case 5), so `find`, and with it `pick`/`place`, cannot be done.*</sub>

</details>

## Chỗ thực tế không khớp ý tưởng / Where reality does not match the idea

1. **Tên `ISSAC_OUT` có hai nghĩa.** Trong `mk/issac.mk` nó là thư mục của bản xem một lần (`$ISSAC_RUN_OUT/view`); trong `run_scene.sh` và `isaac_driver.py` nó là thư mục của dịch vụ sống (`parity.json`). Đọc lướt rất dễ nhầm.<br><sub>***`ISSAC_OUT` means two things.** In `mk/issac.mk` it is the folder of the one-shot view (`$ISSAC_RUN_OUT/view`); in `run_scene.sh` and `isaac_driver.py` it is the folder of the live service (`parity.json`). Easy to confuse when skimming.*</sub>
2. **Cảnh mặc định khác nhau.** Dịch vụ sống mặc định `workbench_pick_place`; `make check SIM=issac` mặc định `shelf_to_cart_box`. Cùng chữ `SIM=issac`, hai cảnh khác.<br><sub>***The default scenes differ.** The live service defaults to `workbench_pick_place`; `make check SIM=issac` defaults to `shelf_to_cart_box`. Same words `SIM=issac`, two different scenes.*</sub>
3. **Hai đường Isaac, hai bộ code, một tệp tài liệu.** Bản xem một lần có phần chuyển MJCF-sang-USD và phần drive riêng (`issac_view.py`), còn dịch vụ sống dùng engine của robot_body. `docs/isaac.md` trộn cả hai; phần "Not run" ở cuối chỉ nói về bản xem một lần.<br><sub>***Two Isaac paths, two bodies of code, one doc file.** The one-shot view has its own MJCF-to-USD conversion and drives (`issac_view.py`), while the live service uses robot_body's engine. `docs/isaac.md` mixes both; its closing "Not run" part is only about the one-shot view.*</sub>
4. **Các số đo (3.0 khung/giây, tỉ lệ thời gian thực 1.0, suite 10/10) chỉ có trong tài liệu**, đo ngày 2026-12-03 và 2026-12-04 trong container có GPU. Tôi **không** đo lại. Con số "100 vật so sánh" thì tôi tái tạo được, nhưng trên thế giới giả, nên nó chứng minh bước kiểm khớp, không chứng minh Isaac thật khớp.<br><sub>***The measurements (3.0 frames/s, real-time factor 1.0, suite 10/10) exist only in the docs**, measured 2026-12-03 and 2026-12-04 in a container with a GPU. I did **not** measure again. The "100 things compared" I could reproduce, but on a fake world, so it proves the parity step, not that real Isaac matches.*</sub>
5. **Thế giới giả không cử động**, nên trang này không chứng minh Isaac thật làm theo lệnh. Test của repo (`FakeWorld` có chuyển động) kiểm đường lệnh, không kiểm vật lý.<br><sub>***The fake world does not move**, so this page does not prove that real Isaac follows commands. The repo's tests (a `FakeWorld` that moves) check the command path, not physics.*</sub>

🔗 **Mã nguồn / Code:** [`mk/issac.mk`, `ISSAC_OUT`](../../mk/issac.mk#L29-L31) · [`run_scene.sh`, `ISSAC_OUT`](../../sim/scripts/run_scene.sh#L104) · [`docs/isaac.md`, "Not run"](../isaac.md#L121-L122)

**Chưa chạy / Not run:** Isaac Sim và Isaac Lab thật; GPU; docker và container `aiworker_jazzy`; `make run SIM=issac` và `make check SIM=issac` (chỉ có test chạy khô của repo); chuyển URDF-sang-USD; chế độ GUI; cài pip 29 GB; việc đo khung hình và tỉ lệ thời gian thực; `tests/live_smoke.py`; `sim/isaac/evidence.py`; `live_suite.py` trên Isaac thật. Chưa có bản đọc thử của người mới (newcomer read).

<sub>***Not run:** real Isaac Sim and Isaac Lab; the GPU; docker and the container `aiworker_jazzy`; `make run SIM=issac` and `make check SIM=issac` (only the repo's dry-run tests exist); URDF-to-USD conversion; GUI mode; the 29 GB pip install; the frame-rate and real-time-factor measurements; `tests/live_smoke.py`; `sim/isaac/evidence.py`; `live_suite.py` on real Isaac. No newcomer read yet.*</sub>

**Chạy lại / Run it again:** `PYTHONPATH=<robot_body>:<robot_agent> python docs/explain/tools/isaac_path_demo.py`

---

## Phụ lục: tra trong code / Appendix: find it in the code

| Ý trong bài / Idea in this text | Tên trong code / Name in code | Tệp và dòng / File and lines |
|---|---|---|
| nhà máy driver Isaac<br><sub>*the Isaac driver factory*</sub> | `build` | [`aiworker_robot/isaac_driver.py:16-25`](../../aiworker_robot/isaac_driver.py#L16-L25) |
| chọn cảnh<br><sub>*choosing the scene*</sub> | `scene = scene or ...` | [`aiworker_robot/isaac_driver.py:20-21`](../../aiworker_robot/isaac_driver.py#L20-L21) |
| backend `issac`<br><sub>*the `issac` backend*</sub> | `backends.issac` | [`robot.yaml:203-213`](../../robot.yaml#L203-L213) |
| scene server gọi `build`<br><sub>*the scene server calls `build`*</sub> | `build_driver` | [`sim/scripts/scene_server.py:55-60`](../../sim/scripts/scene_server.py#L55-L60) |
| từ chối depth<br><sub>*depth refused*</sub> | `rgbd`, `RgbdUnsupported` | [`aiworker_robot/mujoco_driver.py:123-128`](../../aiworker_robot/mujoco_driver.py#L123-L128) |
| thế giới giả của test<br><sub>*the test's fake world*</sub> | `FakeWorld` | [`tests/test_issac_live.py:36-84`](../../tests/test_issac_live.py#L36-L84) |
| mã thoát khi lỗi<br><sub>*exit status on failure*</sub> | `ExitStatus` | [`tests/test_issac_live.py:147-199`](../../tests/test_issac_live.py#L147-L199) |
| bản xem một lần<br><sub>*the one-shot view*</sub> | `issac_view.py` | [`sim/isaac/issac_view.py`](../../sim/isaac/issac_view.py) |
| tên khớp MuJoCo, không cần Isaac<br><sub>*names agree with MuJoCo, no Isaac needed*</sub> | `scene_source.py` | [`tests/test_isaac_mjcf.py:70-85`](../../tests/test_isaac_mjcf.py#L70-L85) |
| tài liệu gốc<br><sub>*the source document*</sub> | `docs/isaac.md` | [`docs/isaac.md`](../isaac.md) |

Link là đường dẫn tương đối trong repo. Số dòng đúng tại thời điểm viết (07-12-2026). Các phần robot_body (`isaac_class`, `start_isaac`, kiểm khớp) được nêu bằng tên, không có link vì nằm ngoài repo.

<sub>*Links are relative paths inside the repo. Line numbers are correct at the time of writing (2026-12-07). The robot_body parts (`isaac_class`, `start_isaac`, the parity check) are named without links because they live outside this repo.*</sub>
