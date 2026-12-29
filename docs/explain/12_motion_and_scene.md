# Cho tay robot cử động qua máy chủ cảnh: kỹ năng, client và cửa HTTP

# Moving the robot arm through the scene server: skill, client and HTTP door

Bạn gõ `movel dz=-0.1` ("hạ tay 10 cm"). Lệnh đó đi qua đâu để tới robot, và khi hỏng thì bạn thấy gì? Bài này cho bạn **tự chạy** đường đó trên một robot **giả** và đọc từng bước.

<sub>*You type `movel dz=-0.1` ("lower the hand 10 cm"). Where does that command travel to reach the robot, and what do you see when it fails? In this page you **run** that road yourself on a **fake** robot and read each step.*</sub>

Ba từ cần biết:

<sub>*Three words you need:*</sub>

- **Kỹ năng (skill):** một hàm nhỏ như `movel`, `lift`, `grip`. Nó luôn trả lời `{isdone, msg, code}` và không bao giờ ném lỗi.<br><sub>*Skill: a small function such as `movel`, `lift`, `grip`. It always answers `{isdone, msg, code}` and never raises.*</sub>
- **Máy chủ cảnh (scene server):** một dịch vụ HTTP giữ cảnh mô phỏng và robot. Cả chuyển động, cảnh lẫn camera đều do nó phục vụ.<br><sub>*Scene server: one HTTP service that holds the simulated scene and the robot. Motion, scene and cameras all come from it.*</sub>
- **Tư thế tay (tool pose):** vị trí `[x, y, z]` (mét) và hướng (quaternion) của đầu tay, trong hệ trục của đế robot.<br><sub>*Tool pose: the position `[x, y, z]` (metres) and the orientation (quaternion) of the hand, in the robot base frame.*</sub>

Mọi kết quả trong bài là **chạy thật** bằng [`tools/motion_scene_demo.py`](tools/motion_scene_demo.py) với robot giả [`tests/fake_motion_server.py`](../../tests/fake_motion_server.py). Không đụng sim, robot, docker hay cổng dịch vụ thật; mọi socket khác bị chặn bởi `offline_guard`.

<sub>*Every result here is a **real run** of [`tools/motion_scene_demo.py`](tools/motion_scene_demo.py) against the fake robot [`tests/fake_motion_server.py`](../../tests/fake_motion_server.py). No sim, robot, docker or real service port was touched; every other socket is blocked by `offline_guard`.*</sub>

## 1. Đường đi của một lệnh / The road of one command

Kỹ năng không nói chuyện với robot trực tiếp. Nó nhờ `MotionClient`, client gửi HTTP tới máy chủ cảnh, máy chủ chuyển cho robot (MuJoCo hoặc robot giả).

<sub>*A skill does not talk to the robot directly. It asks `MotionClient`, the client sends HTTP to the scene server, and the server passes it to the robot (MuJoCo or the fake).*</sub>

![The road of a command: skill, MotionClient, HTTP, scene server, robot](img/en/12_motion_path.svg)

Chỉ có **hai** đường HTTP được dùng: đọc `GET /state` (và `GET /tool_pose` vì API thống nhất không có tư thế tay), ghi `POST /command`. Địa chỉ lấy từ biến `AIWORKER_SCENE_URL`, mặc định cổng 22021.

<sub>*Only **two** kinds of HTTP call are used: reads `GET /state` (and `GET /tool_pose`, because the unified API has no tool pose) and writes `POST /command`. The address comes from `AIWORKER_SCENE_URL`, default port 22021.*</sub>

🔗 **Mã nguồn / Code:** [`MotionClient`](../../aiworker_robot/skills/_motion_client.py#L66-L77) · [`scene_url`](../../aiworker_robot/skills/_motion_client.py#L28-L30) · [bảng kỹ năng / skill table: `docs/motion_skills.md`](../../docs/motion_skills.md#L1-L22)

## 2. Đọc tư thế tay / Reading the tool pose

Kỹ năng `arm_pose` chỉ đọc. Nó đổi quaternion thành ba góc độ (rx, ry, rz).

<sub>*The skill `arm_pose` only reads. It turns the quaternion into three angles in degrees (rx, ry, rz).*</sub>

**Dự đoán / Prediction:** robot giả để tay trái ở `[0.3, 0.2, 0.9]`, không xoay, nên mong đợi `[0.3, 0.2, 0.9, 0, 0, 0]`.

<sub>*The fake keeps the left hand at `[0.3, 0.2, 0.9]`, not rotated, so expect `[0.3, 0.2, 0.9, 0, 0, 0]`.*</sub>

**Kết quả / Result (đúng / right):**

```
arm_pose left   {'isdone': True, 'msg': 'left tool pose [0.3, 0.2, 0.9, 0.0, 0.0, 0.0]', 'pose': [0.3, 0.2, 0.9, 0.0, 0.0, 0.0], ...}
```

🔗 **Mã nguồn / Code:** [`arm_pose`](../../aiworker_robot/skills/arm.py#L37-L44) · [`MotionClient.tool_pose`](../../aiworker_robot/skills/_motion_client.py#L92-L96) · [phía máy chủ / server side: `MotionProvider.tool_pose`](../../sim/scripts/motion_provider.py#L65-L67)

## 3. Di chuyển: đọc trước, gửi sau / Moving: read first, then send

`movel dz=-0.1` cần biết tay đang ở đâu mới cộng được `-0.1`. Nên nó **đọc** tư thế trước, tính đích, rồi gửi **một** lệnh đường thẳng. Bạn chỉ nói "bớt 10 cm", client biết "đích là z = 0.8".

<sub>*`movel dz=-0.1` must know where the hand is before it can add `-0.1`. So it **reads** the pose, computes the target, then sends **one** straight-line command. You say "10 cm less"; the client works out "target is z = 0.8".*</sub>

**Dự đoán / Prediction:** đích `[0.3, 0.2, 0.8]`; trên dây có một `GET /tool_pose` rồi một `POST /command`.

<sub>*Target `[0.3, 0.2, 0.8]`; on the wire one `GET /tool_pose` then one `POST /command`.*</sub>

**Kết quả / Result:** đích đúng. Nhưng danh sách yêu cầu có **hai** `GET /tool_pose`, **dự đoán sai về số đếm**: danh sách cộng dồn từ bước 2 (`arm_pose` đã đọc một lần). Bản thân `movel` chỉ đọc một lần.

<sub>*The target is right. But the request list has **two** `GET /tool_pose`: **my count prediction was wrong**, the list is cumulative from step 2 (`arm_pose` already read once). `movel` itself reads once.*</sub>

```
the move the server got   ('/move_cartesian', {'position': [0.3, 0.2, 0.8], 'quaternion': [0.0, 0.0, 0.0, 1.0], 'arm': 'left', 'speed_scale': 1.0})
requests (GET/POST path)  [('GET', '/tool_pose'), ('GET', '/tool_pose'), ('POST', '/command')]
```

Chữ `/move_cartesian` là tên **cũ** mà robot giả dùng để ghi sổ; trên dây lệnh là `POST /command` với `move_linear`.

<sub>*`/move_cartesian` is the **old** name the fake uses for its log; on the wire the command is `POST /command` with `move_linear`.*</sub>

🔗 **Mã nguồn / Code:** [`movel`](../../aiworker_robot/skills/arm.py#L96-L111) · [`movet` (hệ trục của tay / tool frame)](../../aiworker_robot/skills/arm.py#L114-L125) · [`_move_tool`](../../aiworker_robot/skills/arm.py#L149-L151) · [`MotionClient._move`](../../aiworker_robot/skills/_motion_client.py#L111-L121)

## 4. Lỗi là một kết quả, không phải ngoại lệ / A failure is a result, not an exception

Kỹ năng không làm sập agent. Mỗi kiểu hỏng cho một `code` để agent đọc.

<sub>*A skill never crashes the agent. Every kind of failure gives a `code` the agent can read.*</sub>

**Dự đoán / Prediction:** gõ sai tên tham số (`dzz`) thì bị từ chối **trước khi** gửi gì; `lift 5.0` vượt giới hạn thì `unreachable` và khớp không đổi; robot bị chặn thì `blocked`; máy chủ tắt thì `hw_fault`.

<sub>*A typo (`dzz`) is refused **before** anything is sent; `lift 5.0` over the limit gives `unreachable` and the joint does not change; a blocked robot gives `blocked`; a server that is down gives `hw_fault`.*</sub>

**Kết quả / Result (cả bốn đúng / all four right):**

| Tình huống / Case | `code` | Thông điệp / Message |
|---|---|---|
| `movel` với `dzz` / with `dzz` | `software` | `unknown parameter(s) dzz (known: x, y, z, ...)`; 0 yêu cầu mới<br><sub>*0 new requests*</sub> |
| `lift 5.0` | `unreachable` | `lift_joint = 5.0000 is outside [-0.5, 0.0]`; khớp vẫn `0.0`<br><sub>*the joint stays `0.0`*</sub> |
| robot bị chặn<br><sub>*robot blocked*</sub> | `blocked` | `lift failed (aborted): a joint was pushed` |
| máy chủ tắt<br><sub>*server down*</sub> | `hw_fault` | `motion server not reachable at ...` |

Không có giới hạn nào bị cắt ngầm: vượt giới hạn là **từ chối**, không phải "đi tới chỗ gần nhất".

<sub>*Nothing is clipped silently: past a limit means **rejected**, not "go to the nearest allowed place".*</sub>

🔗 **Mã nguồn / Code:** [`lift`, `_move_lift`](../../aiworker_robot/skills/lift.py#L10-L40) · [`MotionClient._reply`](../../aiworker_robot/skills/_motion_client.py#L117-L121) · [giới hạn đã biết / Limits to know: `docs/motion_skills.md`](../../docs/motion_skills.md#L1-L40)

## 5. Cửa HTTP của máy chủ cảnh / The HTTP door of the scene server

Máy chủ cảnh là một "cửa" HTTP vào robot. Ngoài API thống nhất, nó giữ các đường cũ cho bảng điều khiển và camera: `/scene`, `/snapshot.png`, `POST /camera/<tên>`; với `MOTION=1` thì thêm `/joint_states`, `/tool_pose`. Không có `MOTION=1`, các đường chuyển động trả 404, và client thêm gợi ý "is the scene server running with MOTION=1?".

<sub>*The scene server is an HTTP "door" into the robot. Besides the unified API it keeps the old routes for the dashboard and cameras: `/scene`, `/snapshot.png`, `POST /camera/<name>`; with `MOTION=1` also `/joint_states`, `/tool_pose`. Without `MOTION=1` the motion routes answer 404 and the client adds the hint "is the scene server running with MOTION=1?".*</sub>

Làm sao biết đổi cửa không làm hỏng ai? Có **bản ghi** các câu trả lời cũ, và một test chạy lại đúng các yêu cầu đó. **Dự đoán / Prediction:** 9 yêu cầu ghi lại, camera hoặc đường lạ thì 404, còn lại 200. **Kết quả / Result (đúng / right):**

<sub>*How do we know changing the door broke nobody? There is a **recording** of the old answers and a test that replays the same requests.*</sub>

```
door GET /health 200 | GET /scene 200 | GET /snapshot.png?camera=head_cam 200 | GET /snapshot.png 200
door GET /snapshot.png?camera=nope 404 | GET /nothing 404 | POST /camera/head_cam 200
door POST /camera/nope 404 | POST /elsewhere 404
```

Chạy test chính thức (`tests.test_http_door_parity` và `tests.test_motion_client`): 17 test, OK, 8,4 s. Test `test_motion_off_hint`, `test_motion_cancel` và `test_motion_provider` (20 test, OK) giữ phần gợi ý 404 và hủy lệnh.

<sub>*The official tests (`tests.test_http_door_parity` and `tests.test_motion_client`): 17 tests, OK, 8.4 s. `test_motion_off_hint`, `test_motion_cancel` and `test_motion_provider` (20 tests, OK) keep the 404 hint and the cancel behaviour.*</sub>

🔗 **Mã nguồn / Code:** [`AiworkerService.routes`](../../aiworker_robot/service.py#L67-L74) · [`build_door`](../../sim/scripts/scene_server.py#L77-L92) · [`scene_info`](../../aiworker_robot/skills/scene.py#L22-L29) · [ghi chú thiết kế / design note: `docs/http_door.md`](../../docs/http_door.md#L1-L12) · [`test_http_door_parity`](../../tests/test_http_door_parity.py#L133-L145)

## Bạn phải thấy / You should see

Từ thư mục gốc repo (cần `robot_body` cạnh repo, như `make test`):

<sub>*From the repo root (needs `robot_body` next to the repo, as `make test` does):*</sub>

```
PYTHONPATH=.:../robot_body python -B docs/explain/tools/motion_scene_demo.py
```

Bạn phải thấy 22 dòng, mở đầu bằng `server http://<loopback>:<cổng ngẫu nhiên>` và bước `movel dz=-0.1` có `'position': [0.3, 0.2, 0.8]`, rồi `lift 5.0 m` kết thúc bằng `'code': 'unreachable'`. Cổng khác nhau mỗi lần; mọi thứ khác giống nhau.

<sub>*You should see 22 lines, starting with `server http://<loopback>:<random port>`, the `movel dz=-0.1` step showing `'position': [0.3, 0.2, 0.8]`, and `lift 5.0 m` ending with `'code': 'unreachable'`. The port differs each run; everything else is the same.*</sub>

## Nếu không thấy / If you do not see it

1. `ModuleNotFoundError: robot_body`: bạn chưa đặt `PYTHONPATH` tới thư mục `robot_body`.<br><sub>*`ModuleNotFoundError: robot_body`: `PYTHONPATH` does not point to the `robot_body` folder.*</sub>
2. `Connection refused ... blocked by the test guard`: có bước gọi tới địa chỉ khác (như cổng 22021 thật). Demo chỉ được nói chuyện với robot giả của nó; bước "server down" **cố ý** in dòng này.<br><sub>*`Connection refused ... blocked by the test guard`: something called another address (such as the real port 22021). The demo may only talk to its own fake; the "server down" step prints this line **on purpose**.*</sub>
3. `ImportError` hoặc `No module named yaml`: dùng Python có `pyyaml` (môi trường `sym`), vì robot giả đọc `profile/ffw_bg2.yaml`.<br><sub>*`ImportError` or `No module named yaml`: use a Python that has `pyyaml` (the `sym` environment); the fake reads `profile/ffw_bg2.yaml`.*</sub>

## Chỗ thực tế khác ý tưởng / Where reality does not match the idea

- `docs/http_door.md` còn phần "Plan (later rounds)" viết như việc **sắp làm**, trong khi dòng đầu cùng tệp nói cửa đã xong. Bảng `/health` ghi 3 khóa, nhưng thật có thêm khóa thống nhất.<br><sub>*`docs/http_door.md` still has "Plan (later rounds)" written as future work while its first line says the door is done. Its `/health` row lists 3 keys, but the real reply has more unified keys.*</sub>
- `movel` đọc tư thế rồi mới gửi lệnh: hai yêu cầu riêng. Nếu tay bị đẩy giữa hai bước thì đích tính từ vị trí cũ. Mình **chưa** thử trường hợp này.<br><sub>*`movel` reads the pose and then sends the command: two separate requests. If the hand is pushed between them the target is computed from the old position. I did **not** try this case.*</sub>
- Tên `/move_cartesian`, `/move_joints` còn trong robot giả, trong docstring của `service.py` và `motion_provider.py`, nhưng client chỉ dùng `POST /command`. Người đọc dễ tưởng client gọi các đường đó.<br><sub>*The names `/move_cartesian`, `/move_joints` live on in the fake and in the docstrings of `service.py` and `motion_provider.py`, but the client only uses `POST /command`. A reader may think the client calls them.*</sub>
- Robot giả **luôn** có `/tool_pose` và không có `/scene`; máy chủ thật thì `/tool_pose` cần `MOTION=1`. Demo vì vậy cho `scene_info` thất bại 404 (`hw_fault`), điều không xảy ra với máy chủ thật.<br><sub>*The fake **always** has `/tool_pose` and has no `/scene`; the real server needs `MOTION=1` for `/tool_pose`. So the demo makes `scene_info` fail with 404 (`hw_fault`), which does not happen on the real server.*</sub>

## Chưa kiểm tra / Not checked

- Máy chủ cảnh thật (MuJoCo, Isaac), robot thật, docker, cổng 22021 và 21020-21022: **chưa chạy**, ngoài giới hạn của bài.<br><sub>*The real scene server (MuJoCo, Isaac), the real robot, docker, port 22021 and 21020-21022: **not run**, out of scope.*</sub>
- Bản ghi `http_door_real_replies.json` (cảnh thật, cổng 23021) chỉ được phát lại bằng test, mình không ghi lại.<br><sub>*The recording `http_door_real_replies.json` (real scene, port 23021) was only replayed by the test; I did not record it again.*</sub>
- Hủy lệnh sau 600 s và e-stop: chỉ đọc tài liệu và chạy test, **không** chạy trong demo.<br><sub>*The 600 s cancel and the e-stop: read in the docs and covered by tests, **not** run in the demo.*</sub>
- Đọc thử bởi người mới (newcomer read): **chưa làm**.<br><sub>*Newcomer read: **not done**.*</sub>

## Nhìn lại / Looking back

- Kỹ năng → `MotionClient` → HTTP → máy chủ cảnh → robot; chỉ hai kiểu gọi: đọc và `POST /command`.<br><sub>*Skill, `MotionClient`, HTTP, scene server, robot; only two kinds of call: read and `POST /command`.*</sub>
- `movel` đọc tư thế rồi gửi một lệnh đường thẳng.<br><sub>*`movel` reads the pose and sends one straight-line command.*</sub>
- Lỗi là kết quả có `code`; vượt giới hạn là từ chối, không cắt.<br><sub>*A failure is a result with a `code`; past a limit is rejected, never clipped.*</sub>
- Cửa HTTP được giữ đúng nhờ bản ghi và test phát lại.<br><sub>*The HTTP door stays correct thanks to a recording and a replay test.*</sub>

## Tự hỏi / Ask yourself

1. Vì sao `movel dz=-0.1` cần một `GET /tool_pose` trước khi gửi lệnh?
2. Gõ `lift 5.0`: khớp có bị kéo tới `0.0` (giới hạn trên) không? Agent nhận `code` nào?
3. Máy chủ tắt: kỹ năng ném lỗi hay trả kết quả? Với `code` nào?

<sub>*1. Why does `movel dz=-0.1` need a `GET /tool_pose` before it sends the command? 2. You type `lift 5.0`: is the joint pulled to `0.0` (the upper limit)? Which `code` does the agent get? 3. The server is down: does the skill raise or return a result? With which `code`?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. Vì `dz` là phần cộng thêm; chỉ biết đích khi biết vị trí hiện tại.<br><sub>*Because `dz` is an amount to add; the target is known only when the present position is known.*</sub>
2. Không. Lệnh bị từ chối, khớp vẫn `0.0`, `code` là `unreachable`.<br><sub>*No. The command is rejected, the joint stays `0.0`, the `code` is `unreachable`.*</sub>
3. Trả kết quả `isdone: False` với `code` `hw_fault`; không ném lỗi.<br><sub>*It returns `isdone: False` with `code` `hw_fault`; it does not raise.*</sub>

</details>

---

## Phụ lục: tra trong code / Appendix: find it in the code

| Ý trong bài / Idea in this text | Tên trong code / Name in code | Tệp và dòng / File and lines |
|---|---|---|
| client chung<br><sub>*the shared client*</sub> | `MotionClient` | [`skills/_motion_client.py:66-77`](../../aiworker_robot/skills/_motion_client.py#L66-L77) |
| đọc tư thế tay<br><sub>*read the tool pose*</sub> | `tool_pose` | [`skills/_motion_client.py:92-96`](../../aiworker_robot/skills/_motion_client.py#L92-L96) |
| gửi lệnh, đọc kết quả<br><sub>*send a command, read the result*</sub> | `_move`, `_reply` | [`skills/_motion_client.py:111-121`](../../aiworker_robot/skills/_motion_client.py#L111-L121) |
| đường thẳng trong hệ đế<br><sub>*straight line in the base frame*</sub> | `movel` | [`skills/arm.py:96-111`](../../aiworker_robot/skills/arm.py#L96-L111) |
| nâng thân<br><sub>*the lift*</sub> | `lift`, `_move_lift` | [`skills/lift.py:10-40`](../../aiworker_robot/skills/lift.py#L10-L40) |
| đọc cảnh<br><sub>*read the scene*</sub> | `scene_info` | [`skills/scene.py:22-29`](../../aiworker_robot/skills/scene.py#L22-L29) |
| các đường của cửa<br><sub>*the door routes*</sub> | `AiworkerService.routes` | [`service.py:67-74`](../../aiworker_robot/service.py#L67-L74) |
| dựng cửa<br><sub>*build the door*</sub> | `build_door` | [`sim/scripts/scene_server.py:77-92`](../../sim/scripts/scene_server.py#L77-L92) |
| robot giả<br><sub>*the fake robot*</sub> | `FakeRobot`, `_Handler` | [`tests/fake_motion_server.py:53-65`](../../tests/fake_motion_server.py#L53-L65) |
| test phát lại cửa<br><sub>*door replay test*</sub> | `HttpDoorParity` | [`tests/test_http_door_parity.py:133-145`](../../tests/test_http_door_parity.py#L133-L145) |

**Chạy lại / Run it again:** `PYTHONPATH=.:../robot_body python -B docs/explain/tools/motion_scene_demo.py`

Link là đường dẫn tương đối trong repo. Số dòng đúng tại thời điểm viết (07-12-2026).

<sub>*Links are relative paths in the repo. Line numbers are correct at the time of writing (2026-12-07).*</sub>
