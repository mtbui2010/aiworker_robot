# Giải phẫu một kỹ năng: `grip` từ đầu đến cuối

# Anatomy of a skill: `grip` from end to end

Bạn đã chạy được repo này. Bài này mở **một** kỹ năng (skill) ra và chỉ cho bạn từng mảnh: bản khai báo, tham số, kết quả, mã lỗi, và test chạy trên máy chủ giả. Học xong bạn tự viết được test cho một kỹ năng khác.

<sub>*You can already run this repo. This page opens **one** skill and shows every part: the declaration, the arguments, the result, the failure code, and the test that runs on a fake server. After it you can write a test for another skill yourself.*</sub>

Mọi kết quả trong bài là **chạy thật** bằng [`tools/anatomy_demo.py`](tools/anatomy_demo.py) trên **máy chủ chuyển động giả** (`fake_motion_server`). Không có robot, không có container, không đụng cổng của sim, không có mạng. Điều gì không chạy thì bài ghi rõ "chưa chạy".

<sub>*Every result on this page is a **real run** of [`tools/anatomy_demo.py`](tools/anatomy_demo.py) against the **fake motion server** (`fake_motion_server`). No robot, no container, no sim port, no network. Whatever was not run is marked "not run".*</sub>

## Ba từ cần biết / Three words to know

- **Kỹ năng (skill):** một hàm Python robot làm được, ví dụ `grip` mở hoặc đóng kẹp.<br><sub>*Skill: one Python function the robot can do, for example `grip` opens or closes a gripper.*</sub>
- **Bản khai báo (SkillSpec):** một khối dữ liệu mô tả kỹ năng **mà không cần đọc code**: tên, tham số, mã lỗi có thể gặp.<br><sub>*SkillSpec: a block of data that describes the skill **without reading its code**: name, parameters, failure codes it may return.*</sub>
- **Mã lỗi (failure code):** một từ cố định (`blocked`, `unreachable`, `hw_fault`...) nói vì sao kỹ năng thất bại. Bộ não (robot_agent) dựa vào từ này để chọn cách thử lại.<br><sub>*Failure code: one fixed word (`blocked`, `unreachable`, `hw_fault`...) that says why the skill failed. The brain (robot_agent) picks its retry from this word.*</sub>

## 1. Vấn đề: bộ não nói "mở kẹp 60 mm" / The problem: the brain says "open the gripper to 60 mm"

Bộ não chỉ biết một câu: "mở kẹp trái 60 mm". Robot thì cần một lệnh khác hẳn: gửi chiều rộng **0,06 mét** tới máy chủ chuyển động, đợi nó phán xong, rồi báo lại. Kỹ năng là chỗ dịch giữa hai bên.

<sub>*The brain knows one sentence: "open the left gripper to 60 mm". The robot needs something quite different: send a width of **0.06 metres** to the motion server, wait for its verdict, then report. The skill is the translator between the two.*</sub>

Việc dịch có năm mảnh, theo thứ tự lệnh đi qua. Mảnh 3 (đỏ) là chỗ lệnh xấu bị chặn **trước khi** gửi gì đi.

<sub>*The translation has five parts, in the order a command travels. Part 3 (red) is where a bad command is stopped **before** anything is sent.*</sub>

![Five parts of a skill: declaration, name table, check, ask, answer](img/en/10_skill_parts.svg)

🔗 **Mã nguồn / Code:** [`grip`](../../aiworker_robot/skills/grip.py#L11-L29) · [bảng tên / name table](../../aiworker_robot/configs/skills_config.py#L14) · [bản khai báo / declaration](../../aiworker_robot/configs/manifest.yaml#L173-L189)

## 2. Mảnh 1: bản khai báo SkillSpec / Part 1: the SkillSpec

Bản khai báo nằm trong một tệp dữ liệu, không phải trong code. Bộ não đọc nó để biết `grip` nhận gì và có thể trả lỗi gì. Đây là cách nạp nó (phần 1 của demo).

<sub>*The declaration lives in a data file, not in code. The brain reads it to learn what `grip` takes and which errors it may return. This is how it is loaded (part 1 of the demo).*</sub>

**Đoán trước:** `inputs` là tham số bắt buộc duy nhất; `errors` có đúng năm mã như trong tệp. **Kết quả: đúng.**

<sub>***Predicted first:** `inputs` is the only required parameter; `errors` has exactly the five codes of the file. **Result: right.***</sub>

```text
name                       grip
action                     Grip
param_names                ['arm', 'inputs', 'speed']
required_params            ['inputs']
interruptible              False
version                    1.0
errors                     ['unreachable', 'blocked', 'hw_fault', 'timeout', 'software']
```

Hai điều đáng nhớ. Một: `required_params` chỉ có `inputs`, còn `arm` mặc định `left` và `speed` mặc định `1.0`. Hai: danh sách `errors` là **lời hứa** của kỹ năng: ngoài danh sách này không nên có mã nào khác (mục 5 cho thấy lời hứa này bị thủng một chỗ).

<sub>*Two things to remember. One: `required_params` holds only `inputs`; `arm` defaults to `left` and `speed` to `1.0`. Two: the `errors` list is the skill's **promise**: no other code should appear (section 5 shows one place where this promise has a hole).*</sub>

🔗 **Mã nguồn / Code:** [`manifest.yaml`: skill `grip`](../../aiworker_robot/configs/manifest.yaml#L173-L189) · [demo, phần 1 / part 1](tools/anatomy_demo.py#L36-L42) · [`docs/motion_skills.md`](../motion_skills.md#L1-L19)

## 3. Mảnh 2 và 3: tên, rồi kiểm tham số / Parts 2 and 3: the name, then the argument check

`skills_config.py` là một bảng: tên `grip` trỏ tới hàm `grip` trong `skills/grip.py`. Hàm được bọc bởi `@skill`: nó **không bao giờ ném lỗi** và từ chối tham số lạ (gõ sai `forse` không được âm thầm bị bỏ).

<sub>*`skills_config.py` is a table: the name `grip` points to the function `grip` in `skills/grip.py`. The function is wrapped by `@skill`: it **never raises** and refuses an unknown parameter (a typo like `forse` must not be dropped silently).*</sub>

Bên trong, `grip` làm đúng bốn việc theo thứ tự: chọn tay (`arm_name`), đổi `inputs` ra mm (`_wanted_mm`), kiểm tốc độ (`speed_scale`), rồi mới gọi máy chủ. Chữ `open` và `close` không nằm trong code: chúng lấy từ hồ sơ robot (`grippers.opening_mm` = 0 và 107,6 mm).

<sub>*Inside, `grip` does four things in order: pick the arm (`arm_name`), turn `inputs` into mm (`_wanted_mm`), check the speed (`speed_scale`), and only then call the server. The numbers behind `open` and `close` are not in the code: they come from the robot profile (`grippers.opening_mm` = 0 and 107.6 mm).*</sub>

**Đoán trước:** `close` gửi `width: 0.0`, `open` gửi `0.1076`, `53.8` gửi `0.0538` (mm chia 1000). **Kết quả: đúng**, và mỗi lệnh là một `POST /command`:

<sub>***Predicted first:** `close` sends `width: 0.0`, `open` sends `0.1076`, `53.8` sends `0.0538` (mm divided by 1000). **Result: right**, and each call is one `POST /command`:*</sub>

```text
/command   {"capability": "gripper", "command": "move", "params": {"name": "left", "width": 0.0, "speed_scale": 1.0}}
/command   {"capability": "gripper", "command": "move", "params": {"name": "left", "width": 0.1076, "speed_scale": 1.0}}
/command   {"capability": "gripper", "command": "move", "params": {"name": "left", "width": 0.0538, "speed_scale": 1.0}}
```

Một lệnh xấu bị chặn ở mảnh 3 thì **không gửi gì**: `no inputs`, `inputs=wide`, `arm=both` và `force=3` đều cho 0 yêu cầu (bảng ở mục 5).

<sub>*A bad command stopped at part 3 sends **nothing**: `no inputs`, `inputs=wide`, `arm=both` and `force=3` all give 0 requests (table in section 5).*</sub>

🔗 **Mã nguồn / Code:** [`_wanted_mm`](../../aiworker_robot/skills/grip.py#L32-L39) · [`arm_name`](../../aiworker_robot/skills/_common.py#L25-L29) · [`move_gripper`](../../aiworker_robot/skills/_motion_client.py#L107-L109) · [demo, phần 2-3 / parts 2-3](tools/anatomy_demo.py#L44-L56)

## 4. Mảnh 5: kết quả / Part 5: the result

Mọi kỹ năng trả **một từ điển (dict)** có chung hình dạng: `isdone` (xong chưa), `ok` (giống `isdone`), `code` (rỗng khi xong), `msg` (một câu người đọc được). Kỹ năng thêm khóa riêng; `grip` thêm `opening_mm`, `blocked` và `status`.

<sub>*Every skill returns **one dict** of the same shape: `isdone` (finished?), `ok` (the same), `code` (empty when done), `msg` (one sentence a person can read). A skill adds its own keys; `grip` adds `opening_mm`, `blocked` and `status`.*</sub>

```text
inputs='close'  {"blocked": false, "code": "", "isdone": true, "msg": "grip left at 0.0 mm", "ok": true, "opening_mm": 0.0, "status": "succeeded"}
inputs='53.8'   {"blocked": false, "code": "", "isdone": true, "msg": "grip left at 53.8 mm", "ok": true, "opening_mm": 53.8, "status": "succeeded"}
```

`opening_mm` là chiều rộng **thật** máy chủ báo lại, không phải con số bạn xin. Khi máy chủ từ chối, kỹ năng còn hỏi lại vị trí kẹp để `opening_mm` luôn có nghĩa.

<sub>*`opening_mm` is the width the server **reports**, not the number you asked for. When the server refuses, the skill asks where the gripper is so `opening_mm` still means something.*</sub>

🔗 **Mã nguồn / Code:** [`move_result`](../../aiworker_robot/skills/_common.py#L42-L47) · [`grip`, phần kết quả / result part](../../aiworker_robot/skills/grip.py#L18-L29)

## 5. Mã lỗi: năm cách thất bại / Failure codes: five ways to fail

Mỗi cách thất bại cho ra một mã khác, vì bộ não xử lý mỗi mã một kiểu. Đây là **kết quả chạy thật** của phần 4 trong demo; cột cuối là số yêu cầu mà máy chủ giả đã nhận.

<sub>*Each way to fail gives a different code, because the brain treats each code differently. This is the **real output** of part 4 of the demo; the last column is the number of requests the fake server received.*</sub>

![Failure shapes of grip: bad request, refused width, stopped early, motor fault, server down](img/en/10_skill_failures.svg)

| Tình huống / Case | `isdone` | `code` | Yêu cầu / Requests |
|---|---|---|---|
| `inputs` thiếu, `wide`, `arm=both`, tham số lạ<br><sub>*missing `inputs`, `wide`, `arm=both`, unknown parameter*</sub> | False | `software` | 0 |
| 500 mm (rộng hơn kẹp)<br><sub>*500 mm (wider than the gripper)*</sub> | False | `unreachable` | 1 |
| đóng, kẹt ở 39,1 mm (có vật)<br><sub>*close, stops at 39.1 mm (object)*</sub> | **True** | (rỗng / empty), `blocked: true` | 1 |
| động cơ tắt (`aborted`)<br><sub>*motor off (`aborted`)*</sub> | False | `blocked` | 1 |
| đóng bị hủy (`canceled`)<br><sub>*close canceled*</sub> | False | `cancelled` | 1 |
| máy chủ không trả lời<br><sub>*server does not answer*</sub> | False | `hw_fault` | (không tới được / unreachable) |

**Đoán trước:** vật chặn khi đóng là thất bại với mã `blocked`. **Sai.** Kỹ năng coi đó là **thành công** (`isdone: True`) và chỉ gắn cờ `blocked: true`, vì "đóng mà dừng giữa chừng" chính là cách kẹp cầm được đồ. Mã `blocked` chỉ dành cho kẹp **không nhúc nhích** (động cơ tắt).

<sub>***Predicted first:** an object in the way while closing is a failure with code `blocked`. **Wrong.** The skill treats it as a **success** (`isdone: True`) and only sets the flag `blocked: true`, because "closing and stopping halfway" is exactly how a gripper holds something. The code `blocked` is only for a gripper that **does not move at all** (motor off).*</sub>

Mã nằm ở hai chỗ: lỗi do **kỹ năng tự chặn** (`SkillError`, mặc định `software`) và lỗi do **máy chủ phán** (mã máy chủ đi qua nguyên vẹn; không có mã thì thành `hw_fault`). Máy chủ không tới được là `ServiceError`, cũng thành `hw_fault`.

<sub>*The code comes from two places: errors the **skill stops itself** (`SkillError`, default `software`) and verdicts of the **server** (its code passes through unchanged; no code becomes `hw_fault`). A server that cannot be reached is a `ServiceError`, also `hw_fault`.*</sub>

🔗 **Mã nguồn / Code:** [`move_result`](../../aiworker_robot/skills/_common.py#L42-L47) · [`grip`, cờ `blocked` / the `blocked` flag](../../aiworker_robot/skills/grip.py#L23-L28) · [test `Grip`](../../tests/test_skill_body.py#L37-L82)

Ngoài repo này, hai tệp của `robot_body` làm phần việc chung: `robot_body/skill/wrapper.py` (dòng 12-52: `SkillError`, `@skill` không bao giờ ném lỗi, dòng 62-78: `number`, `speed_scale`) và `robot_body/skill/result.py` (dòng 5-24: hình dạng của kết quả; lỗi không mã thành `software`). Danh sách mã chuẩn là `FailureCode` trong `robot_agent/contract/types.py` (dòng 15-33).

<sub>*Outside this repo, two files of `robot_body` do the shared work: `robot_body/skill/wrapper.py` (lines 12-52: `SkillError` and `@skill` that never raises; lines 62-78: `number`, `speed_scale`) and `robot_body/skill/result.py` (lines 5-24: the shape of a result; a failure with no code becomes `software`). The list of standard codes is `FailureCode` in `robot_agent/contract/types.py` (lines 15-33).*</sub>

## 6. Test với `fake_motion_server` / A test with `fake_motion_server`

`fake_motion_server` là một máy chủ HTTP nhỏ chạy trong tiến trình test, trên cổng ngẫu nhiên. Nó nhớ vị trí khớp trong bộ nhớ và có vài **công tắc** để làm hỏng đúng một thứ: `fail_with` (mọi lệnh thất bại), `blocked` (một khớp không qua được vị trí nào đó), `blocked_status` (kẹt thì ghi `aborted` hay `canceled`). Lớp `FakeMotionTest` bật nó trong `setUp` và trỏ `AIWORKER_SCENE_URL` vào đó.

<sub>*`fake_motion_server` is a small HTTP server that runs inside the test process on a random port. It keeps joint positions in memory and has a few **switches** to break exactly one thing: `fail_with` (every command fails), `blocked` (a joint cannot pass some position), `blocked_status` (a stop is reported `aborted` or `canceled`). The class `FakeMotionTest` starts it in `setUp` and points `AIWORKER_SCENE_URL` at it.*</sub>

Chạy các test của `grip` (8 test), cùng hợp đồng chung của mọi kỹ năng (4 test):

<sub>*Run the `grip` tests (8 tests) and the contract every skill shares (4 tests):*</sub>

```text
Ran 8 tests in 3.133s   OK    (tests/test_skill_body.py, -k Grip)
Ran 4 tests in 1.967s   OK    (tests/test_skill_contract.py)
```

Ba test đáng đọc nhất: `test_a_width_the_gripper_does_not_have_is_rejected_not_clipped` (rộng quá thì bị từ chối, không bị cắt cho vừa), `test_closing_that_stops_on_an_object_is_done_and_marked_blocked` (vật chặn: xong và có cờ), `test_bad_requests_move_nothing` (yêu cầu xấu: máy chủ không nhận gì).

<sub>*The three tests worth reading: `test_a_width_the_gripper_does_not_have_is_rejected_not_clipped` (too wide is refused, not clipped to fit), `test_closing_that_stops_on_an_object_is_done_and_marked_blocked` (object: done, with the flag), `test_bad_requests_move_nothing` (a bad request: the server receives nothing).*</sub>

### Bài tập: viết test của bạn, rồi làm nó đỏ / Exercise: write your own test, then make it go red

Test: "mở 60 mm cho tay phải thì kết quả báo 60,0 mm **và** máy chủ nhận `0.06` mét". Rồi cố tình phá kỹ năng (quên đổi mm ra mét) để xem test có đỏ không. Một test chưa từng đỏ thì chưa chứng minh được gì.

<sub>*The test: "open the right hand to 60 mm: the result says 60.0 mm **and** the server receives `0.06` metres". Then break the skill on purpose (forget to turn mm into metres) and see whether the test goes red. A test that has never been red proves nothing.*</sub>

**Đoán trước:** kỹ năng thật xanh; kỹ năng bị phá gửi `60` mét, máy chủ từ chối (`unreachable`) nên test đỏ. **Kết quả: đúng.**

<sub>***Predicted first:** the real skill is green; the broken skill sends `60` metres, the server refuses it (`unreachable`), so the test goes red. **Result: right.***</sub>

```text
real skill                 green
mutated skill              RED: isdone=False code=unreachable
```

🔗 **Mã nguồn / Code:** [`FakeMotionTest`](../../tests/fake_motion_server.py#L220-L237) · [`_gripper` của máy chủ giả / the fake's gripper](../../tests/fake_motion_server.py#L144-L170) · [bài tập / exercise](tools/anatomy_demo.py#L89-L118) · [hợp đồng chung / shared contract](../../tests/test_skill_contract.py#L23-L46)

## Bạn phải thấy / You should see

Từ thư mục gốc của repo (đặt `PYTHONPATH` gồm repo này, `robot_body` và `robot_agent` cạnh nó):

<sub>*From the repo root (set `PYTHONPATH` to this repo plus its sibling `robot_body` and `robot_agent`):*</sub>

```text
python -B docs/explain/tools/anatomy_demo.py             # the walk: 4 blocks "== 1." .. "== 4."
python -B docs/explain/tools/anatomy_demo.py exercise    # two lines: green, then RED
python -B -m unittest discover -s tests -p "test_skill_body.py" -k Grip   # Ran 8 tests ... OK
```

Khối 4 của demo phải có đủ chín dòng (tám tình huống và `server down`); dòng `object in the way` có `True` và `39.1 mm`.

<sub>*Block 4 of the demo must have nine lines (eight cases and `server down`); the line `object in the way` shows `True` and `39.1 mm`.*</sub>

## Nếu không thấy / If you do not see it

- `ModuleNotFoundError: robot_body` (hoặc `robot_agent`): `PYTHONPATH` thiếu thư mục chứa gói đó. Hai repo này phải nằm cạnh repo hiện tại.<br><sub>*`ModuleNotFoundError: robot_body` (or `robot_agent`): `PYTHONPATH` lacks the folder that holds the package. Both repos must sit next to this one.*</sub>
- Dòng `server down` báo `connection refused ... blocked by the test guard` thay vì lỗi mạng khác: đúng. `offline_guard` từ chối mọi kết nối không phải của chính tiến trình; nếu thấy `Ran 0 tests`, bạn đã gõ sai tên `-k`.<br><sub>*The `server down` line says `connection refused ... blocked by the test guard`: that is right. `offline_guard` refuses every connection that is not the process's own; if you see `Ran 0 tests`, the `-k` name is wrong.*</sub>
- Kết quả khác bài ở `opening_mm`: bạn đã sửa hồ sơ `profile/ffw_bg2.yaml` (`grippers.opening_mm`), còn máy chủ giả vẫn dùng 107,6 mm cố định (xem mục dưới).<br><sub>*`opening_mm` differs from this page: you changed `profile/ffw_bg2.yaml` (`grippers.opening_mm`) while the fake server still uses a fixed 107.6 mm (see the next section).*</sub>

## Chỗ thực tế không khớp ý tưởng / Where reality does not match the idea

- **Lời hứa `errors` bị thủng.** Bản khai báo của `grip` không liệt kê `cancelled`, nhưng một lệnh đóng bị hủy trả đúng mã `cancelled` (bảng mục 5, chạy thật). Chưa kiểm xem bộ não có từ chối mã ngoài danh sách hay không.<br><sub>*The `errors` promise has a hole. The declaration of `grip` does not list `cancelled`, yet a canceled close returns exactly `cancelled` (table of section 5, real run). Whether the brain rejects a code outside the list was not checked.*</sub>
- **Hai nghĩa của "blocked".** Mã lỗi `blocked` là "kẹp không nhúc nhích"; cờ `blocked: true` là "kẹp nhúc nhích rồi dừng giữa chừng" và kết quả lại là **thành công**. Dễ đọc nhầm. Dịch vụ cũng không phân biệt được vật với nguyên nhân khác (xem `docs/motion_skills.md`).<br><sub>*Two meanings of "blocked". The failure code `blocked` means "the gripper did not move"; the flag `blocked: true` means "it moved, then stopped halfway" and the result is a **success**. Easy to misread. The service also cannot tell an object from another cause (see `docs/motion_skills.md`).*</sub>
- **Gõ sai bị gọi là `software`.** `FailureCode.SOFTWARE` được định nghĩa là "lỗi của kỹ năng: thử lại không giúp gì". Nhưng `inputs=wide` là lỗi của **người gọi**, và cũng mang mã đó. Không sai về hành vi (không thử lại), chỉ sai về tên.<br><sub>*A typo is called `software`. `FailureCode.SOFTWARE` is defined as "a bug in the skill: retrying cannot help". But `inputs=wide` is the **caller's** mistake and carries the same code. The behaviour is not wrong (no retry); only the name is.*</sub>
- **Số của máy chủ giả chép tay.** `MAX_WIDTH = 0.1076` và `CLOSED_RAD = 1.1` trong `tests/fake_motion_server.py` lặp lại số của hồ sơ (`opening_mm`, `joint_at_closed_rad`; cả hai là `assumed` trong hồ sơ). Hồ sơ đổi mà máy chủ giả không đổi thì test có thể xanh hoặc đỏ vì lý do sai. Chưa có test nào bắt hai bên bằng nhau.<br><sub>*The fake server's numbers are copied by hand. `MAX_WIDTH = 0.1076` and `CLOSED_RAD = 1.1` in `tests/fake_motion_server.py` repeat the profile's numbers (`opening_mm`, `joint_at_closed_rad`; both are `assumed` in the profile). If the profile changes and the fake does not, a test may be green or red for the wrong reason. No test was found that keeps the two equal.*</sub>

**Chưa kiểm tra / Not checked:** kỹ năng chạy trên máy chủ thật hoặc sim (chưa chạy; ngoài phạm vi, cấm cổng của sim) · `tests/test_skill_service.py`, so khớp máy chủ giả với máy chủ thật (chưa chạy) · bộ não gọi `grip` qua vòng lặp thật và dùng `errors` (chưa chạy) · `make ci` đầy đủ (chưa chạy; trang này chỉ thêm tài liệu và hai tệp công cụ) · người mới đọc thử (newcomer read not done).

<sub>*Not checked: the skill on a real server or the sim (not run; out of scope, sim ports are off limits) · `tests/test_skill_service.py`, which compares the fake with the real server (not run) · the brain calling `grip` through its real loop and using `errors` (not run) · a full `make ci` (not run; this page only adds docs and two tool files) · a newcomer read (not done).*</sub>

## Nhìn lại / Looking back

- Một kỹ năng có năm mảnh: khai báo, tên, kiểm tham số, hỏi máy chủ, trả kết quả.<br><sub>*A skill has five parts: declaration, name, argument check, ask the server, return the result.*</sub>
- Yêu cầu xấu bị chặn trước khi gửi gì (0 yêu cầu); máy chủ phán thì mã của nó đi qua nguyên vẹn.<br><sub>*A bad request is stopped before anything is sent (0 requests); a verdict of the server passes its code through unchanged.*</sub>
- Kết quả luôn là một dict `isdone`/`ok`/`code`/`msg`; kỹ năng không bao giờ ném lỗi.<br><sub>*The result is always one dict `isdone`/`ok`/`code`/`msg`; the skill never raises.*</sub>
- Test tốt phải từng đỏ khi kỹ năng bị phá.<br><sub>*A good test has been red when the skill was broken.*</sub>

### Tự hỏi / Ask yourself

1. Vì sao đóng kẹp mà bị vật chặn lại là `isdone: True`?
2. Bạn gọi `grip(None, inputs='open', force=3)`. Máy chủ giả nhận mấy yêu cầu, và mã lỗi là gì?
3. Bạn muốn thêm kỹ năng `wave` vào robot. Kể ba nơi phải sửa để bộ não thấy và gọi được nó.

<sub>*1. Why is closing the gripper on an object `isdone: True`? 2. You call `grip(None, inputs='open', force=3)`. How many requests does the fake server receive, and what is the code? 3. You want to add a skill `wave` to the robot. Name three places to change so the brain sees and can call it.*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. Vì đóng mà dừng giữa chừng sau khi đã nhúc nhích chính là cách kẹp cầm được vật. Kỹ năng báo xong và gắn `blocked: true`; việc kiểm tra "có đang cầm gì không" thuộc về kỹ năng khác (`grasp_succeed`).

<sub>*Because closing and stopping halfway after moving is exactly how the gripper holds something. The skill reports done and sets `blocked: true`; checking "is something held" belongs to another skill (`grasp_succeed`).*</sub>

2. 0 yêu cầu, mã `software`: `@skill` kiểm chữ ký hàm trước khi chạy và từ chối tham số lạ (`bad parameters for grip`).

<sub>*0 requests, code `software`: `@skill` checks the function signature before running and refuses an unknown parameter (`bad parameters for grip`).*</sub>

3. Viết hàm trong `skills/` (với `@skill`), thêm một dòng vào `skills_config.py`, thêm một mục `skills:` vào `manifest.yaml` (tên, tham số, `errors`). Tiếp theo là một test trên `FakeMotionTest`; bài tập ở mục 6 là mẫu.

<sub>*Write the function in `skills/` (with `@skill`), add one line to `skills_config.py`, add one `skills:` entry to `manifest.yaml` (name, parameters, `errors`). Then a test on `FakeMotionTest`; the exercise in section 6 is the template.*</sub>

</details>

## Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Vai trò / Role |
|---|---|---|
| [`aiworker_robot/skills/grip.py`](../../aiworker_robot/skills/grip.py) | 11-47 | kỹ năng<br><sub>*the skill*</sub> |
| [`aiworker_robot/skills/_common.py`](../../aiworker_robot/skills/_common.py) | 25-47 | `arm_name`, `move_result` |
| [`aiworker_robot/skills/_motion_client.py`](../../aiworker_robot/skills/_motion_client.py) | 107-121 | hỏi máy chủ<br><sub>*asks the server*</sub> |
| [`aiworker_robot/configs/manifest.yaml`](../../aiworker_robot/configs/manifest.yaml) | 173-189 | SkillSpec |
| [`aiworker_robot/configs/skills_config.py`](../../aiworker_robot/configs/skills_config.py) | 14 | bảng tên<br><sub>*name table*</sub> |
| [`tests/fake_motion_server.py`](../../tests/fake_motion_server.py) | 144-237 | máy chủ giả<br><sub>*the fake server*</sub> |
| [`tests/test_skill_body.py`](../../tests/test_skill_body.py) | 37-82 | test `Grip` |
| [`tests/test_skill_contract.py`](../../tests/test_skill_contract.py) | 23-46 | hợp đồng chung<br><sub>*shared contract*</sub> |
| [`docs/explain/tools/anatomy_demo.py`](tools/anatomy_demo.py) | cả tệp / whole file | lần chạy thật<br><sub>*the real run*</sub> |
| [`docs/explain/tools/diagrams_anatomy.py`](tools/diagrams_anatomy.py) | cả tệp / whole file | hai hình<br><sub>*the two figures*</sub> |
