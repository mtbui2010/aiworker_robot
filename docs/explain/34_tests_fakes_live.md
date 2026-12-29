# Test không bao giờ chạm sim thật: robot giả, máy dò giả, rào chắn và bài thử sống

# Why the tests never touch a real sim: fake arm, fake detector, a guard and the live smoke

Bạn viết một kỹ năng (skill) mới cho robot. Bạn muốn biết nó có chạy đúng không, **mà không bật sim, không bật máy chủ AI, không chạm robot thật**. Bài này cho bạn thấy cách bộ test của repo làm được điều đó, và cách **cố ý làm hỏng** một test để chắc là nó thật sự đỏ.

<sub>*You write a new robot skill. You want to know if it works, **without starting a sim, an AI server or touching a real robot**. This page shows how the tests of this repo do that, and how to **break a test on purpose** to be sure it really turns red.*</sub>

Ba từ cần biết:

<sub>*Three words to know:*</sub>

- **Đồ giả (fake):** một vật thay thế nhỏ, chạy trong bộ nhớ, trả lời như vật thật nhưng ghi lại mọi cuộc gọi.<br><sub>*Fake: a small stand-in that runs in memory, answers like the real thing and records every call.*</sub>
- **Rào chắn (guard):** đoạn code chặn mọi kết nối mạng TCP ra ngoài, trừ cổng do chính test mở.<br><sub>*Guard: code that blocks every outgoing TCP connection, except to ports the test itself opened.*</sub>
- **Bài thử sống (live smoke):** một script **tách riêng**, chạy tay, bật dịch vụ robot thật trên cổng loopback và thử một lượt. Nó **không** thuộc bộ test thường.<br><sub>*Live smoke: a **separate** script, run by hand, that starts the real robot service on a loopback port and tries it once. It is **not** part of the normal suite.*</sub>

Mọi kết quả trong bài là **lần chạy thật** của [`tools/tests_fakes_demo.py`](tools/tests_fakes_demo.py) (Python `sym`, `robot_body` và `robot_agent` trên `PYTHONPATH`). Không docker, không sim, không robot, không mạng. [`tests/live_smoke.py`](../../tests/live_smoke.py) **chưa chạy** (xem cuối bài).

<sub>*Every result here is a **real run** of [`tools/tests_fakes_demo.py`](tools/tests_fakes_demo.py) (Python `sym`, `robot_body` and `robot_agent` on `PYTHONPATH`). No docker, no sim, no robot, no network. [`tests/live_smoke.py`](../../tests/live_smoke.py) was **not run** (see the end).*</sub>

## Bạn phải thấy / You should see

Từ thư mục gốc của repo:

<sub>*From the root of the repo:*</sub>

```
PYTHONPATH=../robot_body:../robot_agent python3 docs/explain/tools/tests_fakes_demo.py
python3 -B -m unittest tests.test_pick_hold_check      # with PYTHONPATH=../robot_body
```

Bạn phải thấy bốn phần `== 1. the guard`, `== 2. one pick on FakeArm`, `== 2b. FakeDetector`, `== 3. broken on purpose`. Dòng cuối của test thật là `OK`; ba lần làm hỏng cố ý phải cho `FAILED`.

<sub>*You must see four parts: `== 1. the guard`, `== 2. one pick on FakeArm`, `== 2b. FakeDetector`, `== 3. broken on purpose`. The real test ends with `OK`; the three deliberate breaks must end with `FAILED`.*</sub>

**Nếu không thấy:** ba lỗi hay gặp.

<sub>***If you do not see it:** three common failures.*</sub>

- `ModuleNotFoundError: No module named 'robot_body'`: thiếu `PYTHONPATH` tới thư mục chứa `robot_body`. Tôi thấy lỗi này khi chạy `tests.test_pick_hold_check` mà không đặt nó (không lần ra import nào gây ra).<br><sub>*Missing `PYTHONPATH` to the folder that holds `robot_body`. I saw it when I ran `tests.test_pick_hold_check` without it (I did not trace which import causes it).*</sub>
- `ImportError: Failed to import test module`: bạn chạy từ thư mục khác gốc repo, nên `tests/` không nằm trên đường dẫn.<br><sub>*You ran from a folder other than the repo root, so `tests/` is not on the path.*</sub>
- Python hệ thống thiếu `yaml`: [`fake_motion_server.py`](../../tests/fake_motion_server.py#L18) cần PyYAML. Dùng môi trường có nó (ở đây: `sym`).<br><sub>*The system Python lacks `yaml`: `fake_motion_server.py` needs PyYAML. Use an environment that has it (here: `sym`). Not run on a Python without it.*</sub>

![A test calls the skill code, the skill code talks to a fake, the real sim is never reached](img/en/34_fakes_and_guard.svg)

## 1. Rào chắn: mạng bị chặn trước khi test chạy / The guard: the network is shut before a test runs

Vấn đề: nếu một test lỡ gọi dịch vụ thật (cổng `21020`, `21021`, Ollama `11434`...), nó có thể làm robot cử động hoặc tốn tài nguyên chung. Giải pháp không dựa vào việc "nhớ cẩn thận" mà là **chặn bằng code**: dòng đầu tiên của mỗi file test là `import offline_guard`, và chỉ cần import là rào chắn bật.

<sub>*The problem: if a test slips and calls a real service (port `21020`, `21021`, Ollama `11434`...), it could move a robot or use a shared resource. The answer is not "remember to be careful" but a **block in code**: the first line of every test file is `import offline_guard`, and importing is enough to switch the guard on.*</sub>

Rào chắn làm hai việc: (1) đặt biến địa chỉ dịch vụ trỏ vào cổng chết số 1 của loopback, (2) thay `socket.connect` để chỉ cho kết nối tới một cổng loopback mà **chính tiến trình này đã `bind`**. Mọi thứ khác bị từ chối như cổng đóng.

<sub>*The guard does two things: (1) it points the service address variables at the dead port 1 of loopback, (2) it replaces `socket.connect` so only a loopback port that **this very process has bound** is let through. Everything else is refused like a closed port.*</sub>

**Dự đoán trước khi chạy:** kết nối tới `21020` và tới một máy lạ (cổng 80) đều bị từ chối trước khi gửi byte nào; `connect_ex` trả `111`; còn một máy chủ do tiến trình tự mở thì nối được.

<sub>*Prediction before the run: a connect to `21020` and to a foreign host (port 80) are both refused before any byte is sent; `connect_ex` returns `111`; a server the process opened itself can be reached.*</sub>

Kết quả:

<sub>*Result:*</sub>

```
env AIWORKER_SCENE_URL = http://127.0.0.1:1
('127.0.0.1', 21020) -> [Errno 111] Connection refused: 127.0.0.1:21020 blocked by the test guard (tests/offline_guard.py)
('192.0.2.1', 80) -> [Errno 111] Connection refused: 192.0.2.1:80 blocked by the test guard (tests/offline_guard.py)
connect_ex 21021 -> 111 (111 = ECONNREFUSED)
own server on port 57295 -> connected (allowed)
```

Chú ý: lệnh bị từ chối **trước** khi hệ điều hành gửi gì, nên không có gói tin nào ra khỏi máy. Cổng `57295` do hệ điều hành chọn mỗi lần một khác.

<sub>*Note: the call is refused **before** the operating system sends anything, so no packet leaves the machine. Port `57295` is chosen by the OS and differs on every run.*</sub>

Ai bảo đảm mọi file test đều import rào chắn? Chính một test: [`test_offline_guard.py`](../../tests/test_offline_guard.py#L106-L117) quét cả thư mục `tests/` và liệt kê file nào quên `import offline_guard` (hoặc import module khác trước nó). Cũng có [`tests/__init__.py`](../../tests/__init__.py#L1-L7) bật nó khi test được gọi theo kiểu `-m unittest tests.x`.

<sub>*Who makes sure every test file imports the guard? A test: `test_offline_guard.py` scans the whole `tests/` folder and lists any file that forgot `import offline_guard` (or imported another module before it). `tests/__init__.py` also switches it on when a test is started as `-m unittest tests.x`.*</sub>

🔗 **Mã nguồn / Code:** [`is_allowed`](../../tests/offline_guard.py#L35-L39) ·
[`guarded_connect`](../../tests/offline_guard.py#L53-L56) ·
[`install`](../../tests/offline_guard.py#L65-L73) ·
[the scan of the suite](../../tests/test_offline_guard.py#L106-L117)

## 2. Robot giả: kỹ năng nói chuyện với một thứ ghi sổ / The fake arm: the skill talks to something that keeps a log

Ý mới: thay vì robot, kỹ năng `pick` được nối với **`FakeArm`**. Nó giữ danh sách vật trong cảnh, trạng thái kẹp, và một danh sách `calls` ghi **mọi lệnh theo thứ tự**. Test chỉ cần hỏi "đã di chuyển gì, theo thứ tự nào?".

<sub>*New idea: instead of a robot, the skill `pick` is connected to **`FakeArm`**. It holds the items of the scene, the gripper state and a `calls` list that records **every command in order**. A test only has to ask "what moved, in which order?".*</sub>

[`FakeArm.install(test)`](../../tests/fake_arm.py#L74-L81) dùng `mock.patch` để đổi hai chỗ: `pick._primitives` (các lệnh di chuyển) và `find.scene_info` (đọc cảnh). Khi test xong, `addCleanup` trả lại như cũ. Hai công tắc `fail` và `on_call` cho phép làm một lệnh nào đó **hỏng** hoặc **có tác dụng phụ** (vật tuột khỏi tay).

<sub>*`FakeArm.install(test)` uses `mock.patch` to swap two places: `pick._primitives` (the motion commands) and `find.scene_info` (reading the scene). When the test ends, `addCleanup` puts them back. Two switches, `fail` and `on_call`, let you make a chosen command **fail** or **have a side effect** (the object slips out).*</sub>

**Dự đoán:** `pick` trả `isdone=True` và có chuyển động. Số lệnh chính xác tôi **không** ghi trước; dưới đây là lần chạy đầu tiên.

<sub>***Prediction:** `pick` returns `isdone=True` and some motion. I did **not** write the exact number of calls beforehand; below is the first run.*</sub>

```
pick -> True | picked pick_cube with the left arm
   ('movej', 'left', 'ready')
   ('grip', 'left', 'open')
   ('movel', 'left', (0.68, 0.22, 0.84, 180.0, 0.0, 0.0))
   ('movel', 'left', (0.68, 0.22, 0.74, 180.0, 0.0, 0.0))
   ('grip', 'left', 'close')
   ('movel', 'left', (0.68, 0.22, 0.84, 180.0, 0.0, 0.0))
motions: 6 | every call: 9
```

Chú ý: vật ở `z = 0.74`, tay xuống `0.74` rồi nâng lại `0.84` (10 cm trên). Ba lệnh còn lại trong 9 là đọc (`find`, `arm_pose`, `joints`).

<sub>*Note: the object is at `z = 0.74`; the hand goes down to `0.74` and lifts to `0.84` (10 cm above). The other three of the 9 calls are reads (`find`, `arm_pose`, `joints`).*</sub>

🔗 **Mã nguồn / Code:** [`class FakeArm`](../../tests/fake_arm.py#L16-L27) ·
[`_run`: log, then fail or succeed](../../tests/fake_arm.py#L28-L36) ·
[`install`](../../tests/fake_arm.py#L74-L81) ·
[`pick` and `_primitives`](../../aiworker_robot/skills/pick.py#L23-L30)

## 3. Máy dò giả: không cần máy chủ thị giác / The fake detector: no vision server

Ý mới: `find` bằng thị giác hỏi một "thẻ AI" tên `detector` của `robot_agent`. Thẻ thật cần máy chủ. [`FakeDetector.install`](../../tests/fake_detector.py#L45-L88) nhét các module `robot_agent` giả vào `sys.modules` **chỉ trong một test**, nên test không cần cài `robot_agent` và không cần máy chủ.

<sub>*New idea: a vision `find` asks an "AI card" named `detector` from `robot_agent`. A real card needs a server. `FakeDetector.install` puts fake `robot_agent` modules into `sys.modules` **for one test only**, so the test needs neither `robot_agent` nor a server.*</sub>

Bạn đưa vào một hàm `answer(words, image)`; nó quyết định máy dò "thấy" gì. Bộ công tắc `declared`, `broken`, `running` cho phép thử ba ca lỗi: không có thẻ, thẻ hỏng, và script chạy ngoài agent.

<sub>*You give it a function `answer(words, image)`; it decides what the detector "sees". The switches `declared`, `broken` and `running` let you test three failure cases: no card, a broken card, and a script running outside an agent.*</sub>

**Dự đoán:** tôi **không** ghi dự đoán trước cho phần này; dưới đây là lần chạy đầu tiên.

<sub>***Prediction:** I did **not** write a prediction beforehand for this part; below is the first run.*</sub>

```
detections: [('red cube', [10, 20, 40, 40], 0.9)]
asked: [('detector', 'detector')] | calls: [{'box_threshold': 0.35, 'prompt': 'red cube. green ball.'}]
```

Chú ý: câu hỏi `"a. b."` được tách thành hai tên, nên `answer` được gọi hai lần; chỉ `red cube` trả kết quả.

<sub>*Note: the prompt `"a. b."` is split into two names, so `answer` is called twice; only `red cube` returns a result.*</sub>

🔗 **Mã nguồn / Code:** [`FakeDetector`](../../tests/fake_detector.py#L32-L44) ·
[`seen`: box to wire format](../../tests/fake_detector.py#L14-L18) ·
[`install`](../../tests/fake_detector.py#L45-L88)

## 4. Máy chủ chuyển động giả: HTTP thật, robot giả / The fake motion server: real HTTP, fake robot

Ý mới: có kỹ năng nói chuyện với dịch vụ robot qua **HTTP** (`MotionClient`). Để thử cả đường HTTP mà không có dịch vụ thật, [`FakeMotionTest`](../../tests/fake_motion_server.py#L220-L237) mở một `ThreadingHTTPServer` trên cổng loopback **do hệ điều hành chọn** (`port 0`), rồi đặt `AIWORKER_SCENE_URL` trỏ vào nó. Rào chắn cho phép việc này vì cổng đó do chính tiến trình `bind`.

<sub>*New idea: some skills talk to the robot service over **HTTP** (`MotionClient`). To test the HTTP path without the real service, `FakeMotionTest` opens a `ThreadingHTTPServer` on a loopback port **chosen by the OS** (`port 0`), then points `AIWORKER_SCENE_URL` at it. The guard allows this because the process itself bound that port.*</sub>

Đằng sau là [`FakeRobot`](../../tests/fake_motion_server.py#L53-L66): khớp nằm trong bộ nhớ, di chuyển "đến nơi ngay", **từ chối đích ngoài giới hạn** (đọc từ hồ sơ robot `profile/ffw_bg2.yaml`), và [`received`](../../tests/fake_motion_server.py#L199-L202) giữ **mọi** POST kể cả cái bị từ chối, nên "không có gì di chuyển" có thể kiểm là "thậm chí không có yêu cầu nào".

<sub>*Behind it is `FakeRobot`: joints live in memory, a move "arrives" at once, it **rejects targets past a limit** (read from the robot profile `profile/ffw_bg2.yaml`), and `received` keeps **every** POST, even a refused one, so "nothing moved" can be checked as "nothing was even asked".*</sub>

Một test cho thấy điều đó: [`test_motion_client.py`](../../tests/test_motion_client.py#L12-L14) đặt `robot.joints['lift_joint'] = -0.25`, gọi `MotionClient().joint_state()` và đọc lại `-0.25`. Test **không đổi** nếu bạn chạy nó trên máy khác, vì cổng là cổng tạm.

<sub>*One test shows it: `test_motion_client.py` sets `robot.joints['lift_joint'] = -0.25`, calls `MotionClient().joint_state()` and reads `-0.25` back. The test does **not change** on another machine, because the port is a temporary one.*</sub>

🔗 **Mã nguồn / Code:** [`FakeRobot`](../../tests/fake_motion_server.py#L53-L66) ·
[`_inside`: the limit check](../../tests/fake_motion_server.py#L98-L104) ·
[`FakeMotionTest.setUp`](../../tests/fake_motion_server.py#L220-L231)

## 5. Cố ý làm hỏng: bản sao tạm / Break it on purpose: a scratch copy

Ý mới: một test xanh chưa chứng minh gì cho đến khi bạn **thấy nó đỏ** lúc code sai. Demo chép cả repo (trừ `.git`) vào một thư mục tạm, sửa **bản sao**, chạy lại, rồi xóa. Repo thật không bị sửa.

<sub>*New idea: a green test proves nothing until you **see it turn red** when the code is wrong. The demo copies the whole repo (without `.git`) into a temp folder, edits the **copy**, runs again, then deletes it. The real repo is never edited.*</sub>

**Dự đoán (trước khi chạy), bốn ca:**

<sub>***Prediction (before the run), four cases:***</sub>

- A, bản sao nguyên vẹn: xanh.<br><sub>*A, untouched copy: green.*</sub>
- B, `HOLD_RAD = CLOSED_RAD` trong `fake_arm.py` (ngón tay luôn khép vào khoảng không): cả hai test trong `test_pick_hold_check` và vài test ở `test_pick_messages` đỏ.<br><sub>*B, `HOLD_RAD = CLOSED_RAD` in `fake_arm.py` (the fingers always close on nothing): both tests of `test_pick_hold_check` and some in `test_pick_messages` turn red.*</sub>
- C, bỏ dòng `socket.socket.connect = guarded_connect`: test `Installed` đỏ.<br><sub>*C, remove the line `socket.socket.connect = guarded_connect`: the `Installed` test turns red.*</sub>
- D, thêm một file test không import rào chắn: bài quét liệt kê tên file đó.<br><sub>*D, add a test file that does not import the guard: the scan names that file.*</sub>

Kết quả: A, C, D **đúng**. B **sai một phần**: chỉ **một** test đỏ, và là test trong `test_pick_messages`; hai test của `test_pick_hold_check` vẫn **xanh**.

<sub>*Result: A, C, D **right**. B **partly wrong**: only **one** test turned red, in `test_pick_messages`; the two tests of `test_pick_hold_check` stayed **green**.*</sub>

```
A. untouched copy -> exit 0              Ran 2 tests ... OK
B. fake_arm: HOLD_RAD = CLOSED_RAD -> exit 1
    AssertionError: 'GRASP_FAILED' != 'DROPPED'      (test_object_lost_on_the_way)   Ran 7 tests ... FAILED (failures=1)
C. guard without the connect patch -> exit 1
    AssertionError: <method 'connect' of '_socket.socket' objects> is not <function guarded_connect ...>   FAILED (failures=1)
D. a test file without the guard import -> exit 1
    'tests/test_forgot_guard.py'  ...  add `import offline_guard` before the other imports   FAILED (failures=1)
```

Vì sao B còn xanh hai test? Hai test đó đều khẳng định **"pick không báo đã nhặt được"**. Khi ngón tay khép vào khoảng không, pick cũng không báo đã nhặt, nên chúng xanh **vì lý do khác** lý do dự định (vật tuột sau lúc nâng). Tôi chưa kiểm sâu hơn; xem phần "Chỗ thực tế khác ý tưởng".

<sub>*Why did two tests stay green in B? Both assert that **"pick does not report picked"**. When the fingers close on nothing, pick also does not report picked, so they pass for a **different reason** than the one intended (the object slipping after the lift). I did not dig deeper; see "Where reality does not match the idea".*</sub>

Chú ý về ca C và D: C chỉ chạy **một** test không kết nối gì (`Installed`). Tôi **không** gỡ rào chắn rồi chạy cả bộ, vì khi đó test có thể thật sự chạm cổng sim (ngoài giới hạn của bài này).

<sub>*Note about C and D: C runs **one** test that connects to nothing (`Installed`). I did **not** remove the guard and run the whole suite, because then a test could really touch a sim port (off limits for this page).*</sub>

🔗 **Mã nguồn / Code:** [the demo, part 3](tools/tests_fakes_demo.py#L87-L113) ·
[`HOLD_RAD`](../../tests/fake_arm.py#L12-L13) ·
[`Installed`](../../tests/test_offline_guard.py#L28-L35)

## 6. Bài thử sống: nơi duy nhất chạm dịch vụ thật / The live smoke: the only place that touches a real service

Ý mới: các đồ giả chỉ chứng minh kỹ năng đúng **với đồ giả**. Còn dịch vụ thật có làm đúng không, phải thử một lần. Việc đó làm [`tests/live_smoke.py`](../../tests/live_smoke.py#L1-L11). Tên file **không** bắt đầu bằng `test`, nên `unittest discover` không bao giờ nhặt nó; bạn gọi nó bằng tay hoặc qua `make check SIM=mujoco`.

<sub>*New idea: fakes only prove the skills are right **against fakes**. Whether the real service does the right thing must be tried once. That is the job of `tests/live_smoke.py`. Its file name does **not** start with `test`, so `unittest discover` never picks it up; you call it by hand or through `make check SIM=mujoco`.*</sub>

Nó bật dịch vụ của chính nó trên cổng loopback, kiểm sức khỏe, khả năng, trạng thái, **một** lệnh di chuyển, **một** lệnh bị từ chối, **một** lần hủy, dừng khẩn cấp có khóa, rồi tắt sạch. Mỗi kiểm in một dòng `ok ...`; cuối cùng là `ok live smoke` hoặc `FAILED live smoke: <lý do>`.

<sub>*It starts its own service on a loopback port, checks health, capabilities, state, **one** move, **one** rejected move, **one** cancel, the latched emergency stop, then a clean stop. Each check prints one `ok ...` line; the end is `ok live smoke` or `FAILED live smoke: <why>`.*</sub>

Với `--url`, nó thử một dịch vụ **đã chạy** mà không bật hay tắt gì. Đây là lý do phải **hỏi chủ** trước khi chạy: bài này dùng sim thật nên tôi không chạy nó. Tôi chỉ chạy `--help` (in ra cách dùng).

<sub>*With `--url`, it tries a service that **already runs** and starts or stops nothing. This is why you must **ask the owner** before running it: it uses a real sim, so I did not run it. I only ran `--help` (it prints the usage).*</sub>

🔗 **Mã nguồn / Code:** [`Service`: its own process](../../tests/live_smoke.py#L67-L91) ·
[`check_commands`](../../tests/live_smoke.py#L103-L112) ·
[`main`](../../tests/live_smoke.py#L179-L218) ·
[`make check` runs it](../../mk/mujoco.mk#L43-L47) ·
[the description](../../docs/motion_sim.md#L43-L44)

## Nhìn lại / Looking back

- Rào chắn chặn mạng bằng **code**, và một test kiểm mọi file test đều import nó.<br><sub>*The guard blocks the network with **code**, and a test checks that every test file imports it.*</sub>
- Đồ giả **ghi sổ** mọi lệnh; test hỏi sổ thay vì hỏi robot.<br><sub>*Fakes **keep a log** of every command; a test asks the log, not a robot.*</sub>
- Một test chỉ đáng tin khi bạn đã **thấy nó đỏ** trên code sai.<br><sub>*A test is trustworthy only after you have **seen it red** on wrong code.*</sub>
- Bài thử sống là chỗ duy nhất chạm thật, và nó nằm ngoài bộ test thường.<br><sub>*The live smoke is the only place that touches the real thing, and it is outside the normal suite.*</sub>

## Tự hỏi / Ask yourself

1. Một test mới gọi `scene_info()` mà tác giả quên đặt cổng. Điều gì xảy ra? <br><sub>*A new test calls `scene_info()` and its author forgot to set a port. What happens?*</sub>
2. Vì sao `FakeMotionTest` được phép mở máy chủ HTTP mà rào chắn không chặn? <br><sub>*Why may `FakeMotionTest` open an HTTP server that the guard does not block?*</sub>
3. Test `pick` xanh với `FakeArm`. Có chắc `pick` chạy đúng trên robot thật không? <br><sub>*The `pick` test is green with `FakeArm`. Is it certain `pick` works on the real robot?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. Địa chỉ mặc định là cổng chết số 1 của loopback, và `connect` tới đó cũng bị rào chắn từ chối (`blocked by the test guard`). Kỹ năng trả `isdone=False` với thông báo đó. Test `test_a_skill_call_cannot_connect_to_the_default_address` kiểm đúng điều này.<br><sub>*The default address is the dead port 1 of loopback, and a `connect` there is also refused by the guard (`blocked by the test guard`). The skill returns `isdone=False` with that message. The test `test_a_skill_call_cannot_connect_to_the_default_address` checks exactly this.*</sub>
2. Vì cổng do **chính tiến trình** `bind` (cổng `0` = hệ điều hành chọn), và rào chắn nhớ mọi cổng như vậy trong `_own_ports`. Cổng sim như `21020` chưa từng được `bind` ở đây nên bị từ chối.<br><sub>*Because the port is **bound by the process itself** (port `0` = the OS picks), and the guard remembers every such port in `_own_ports`. A sim port such as `21020` was never bound here, so it is refused.*</sub>
3. Không. Đồ giả chỉ chứng minh kỹ năng đúng với đồ giả. Phải có bài thử sống (và robot thật) để biết dịch vụ thật khớp với đồ giả; bài này **không** chạy nó.<br><sub>*No. Fakes only prove the skill is right against fakes. Only the live smoke (and a real robot) tells whether the real service matches the fake; this page did **not** run it.*</sub>

</details>

## Chỗ thực tế khác ý tưởng / Where reality does not match the idea

- **Test xanh vì lý do sai (ca B):** hai test của `test_pick_hold_check` vẫn xanh khi đồ giả bị hỏng. Chúng chứng minh "pick không báo đã nhặt", không chứng minh "vật tuột sau lúc nâng". Đây là điểm yếu của test, chưa sửa (bài này chỉ viết tài liệu).<br><sub>*Tests green for the wrong reason (case B): the two tests of `test_pick_hold_check` stay green when the fake is broken. They prove "pick does not report picked", not "the object slipped after the lift". This is a weakness of the test, not fixed (this page is documentation only).*</sub>
- **Rào chắn chỉ chặn TCP trong tiến trình này:** tiến trình con chỉ nhận biến môi trường, và thư viện C tự mở socket thì không bị chặn (chính [docstring](../../tests/offline_guard.py#L9) nói vậy). Tôi không thử một socket UDP hay unix socket, nên **không biết** chúng có bị chặn (đọc code: `_is_tcp` chỉ xét TCP).<br><sub>*The guard blocks TCP only, in this process: child processes only get the environment variables, and C libraries that open sockets themselves are not blocked (the docstring says so). I did not try a UDP or unix socket, so I **do not know**; by reading the code, `_is_tcp` looks at TCP only.*</sub>
- **Một số test cần `robot_body` chỉ để import:** `tests.test_pick_hold_check` lỗi `No module named 'robot_body'` nếu thiếu `PYTHONPATH`, dù nó chỉ dùng `FakeArm`. Tôi chưa lần ra import nào gây ra.<br><sub>*Some tests need `robot_body` just to import: `tests.test_pick_hold_check` fails with `No module named 'robot_body'` without `PYTHONPATH`, although it only uses `FakeArm`. I did not trace which import does it.*</sub>
- **Đồ giả có thể lệch dịch vụ thật:** `fake_motion_server.py` tự nhận trong docstring rằng `test_skill_service.py` mới là nơi kiểm kỹ năng với dịch vụ thật. Tôi không chạy test đó.<br><sub>*The fakes can drift from the real service: the docstring of `fake_motion_server.py` itself says `test_skill_service.py` is where the skills are checked against the real one. I did not run that test.*</sub>

## Chưa kiểm / Not checked

- `tests/live_smoke.py` **chưa chạy** (cần MuJoCo và bật một dịch vụ); chỉ chạy `--help`.<br><sub>*`tests/live_smoke.py` was **not run** (it needs MuJoCo and starts a service); only `--help` was run.*</sub>
- Bộ test đầy đủ (`make ci`, khoảng vài phút) **chưa chạy**; chỉ chạy `test_hold_evidence` và `test_offline_guard` (24 test, OK), `test_pick_hold_check` (2 test, OK) và các ca trong phần 5.<br><sub>*The full suite (`make ci`) was **not run**; only `test_hold_evidence` with `test_offline_guard` (24 tests, OK), `test_pick_hold_check` (2 tests, OK) and the cases of part 5 were run.*</sub>
- Chưa chạy khi bỏ rào chắn hoàn toàn, và chưa thử socket UDP/unix.<br><sub>*Not run with the guard fully removed, and no UDP/unix socket was tried.*</sub>
- Chưa có người đọc thử (newcomer read) cho trang này.<br><sub>*No newcomer read of this page yet.*</sub>

## Phụ lục: file và dòng / Appendix: files and lines

| File | Dòng / Lines | Vai trò / Role |
|---|---|---|
| [`tests/offline_guard.py`](../../tests/offline_guard.py#L1-L76) | 1-76 | Rào chắn mạng<br><sub>*The network guard*</sub> |
| [`tests/test_offline_guard.py`](../../tests/test_offline_guard.py#L1-L137) | 1-137 | Test của rào chắn và bài quét<br><sub>*Tests of the guard and the scan*</sub> |
| [`tests/fake_arm.py`](../../tests/fake_arm.py#L1-L81) | 1-81 | Robot giả cho find / pick / place<br><sub>*Fake arm for find / pick / place*</sub> |
| [`tests/fake_detector.py`](../../tests/fake_detector.py#L1-L88) | 1-88 | Thẻ máy dò giả<br><sub>*Fake detector card*</sub> |
| [`tests/fake_motion_server.py`](../../tests/fake_motion_server.py#L1-L237) | 1-237 | Dịch vụ robot giả qua HTTP<br><sub>*Fake robot service over HTTP*</sub> |
| [`tests/live_smoke.py`](../../tests/live_smoke.py#L1-L218) | 1-218 | Bài thử sống (chạy tay)<br><sub>*Live smoke (run by hand)*</sub> |
| [`tools/tests_fakes_demo.py`](tools/tests_fakes_demo.py) | demo | Lần chạy thật của bài<br><sub>*The real run of this page*</sub> |
