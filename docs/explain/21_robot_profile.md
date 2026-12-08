# Hồ sơ robot: mỗi con số đến từ đâu, và ta tin nó đến đâu

# The robot profile: where each number comes from, and how far we trust it

> **Cập nhật / Update (job sg2-p2):** tệp hồ sơ nay chỉ có một định dạng và một bộ đọc (`load_profile` của robot_body); các số dòng của `profile.py` bên dưới và `tools/robot_profile_demo.py` mô tả bộ đọc cũ, chưa viết lại. Xem `docs/profiles.md`.
> <sub>*The profile file now has one format and one reader (robot_body's `load_profile`); the `profile.py` line numbers below and `tools/robot_profile_demo.py` describe the old reader and are not rewritten yet. See `docs/profiles.md`.*</sub>

Trang 21 của phần thực hành. Bạn cần biết đọc một tệp YAML và chạy một lệnh Python. Không cần robot, không cần mạng, không cần máy chủ.

<sub>*Page 21 of the practice series. You need to read a YAML file and run one Python command. No robot, no network, no server.*</sub>

Mỗi mục thêm **một** ý. Tên trong code chỉ xuất hiện sau khi ý đã được giải thích. Tên tệp và số dòng ở [phụ lục](#phụ-lục-tra-trong-code--appendix-find-it-in-the-code). Hình vẽ bằng tiếng Anh.

<sub>*Each section adds **one** idea. A name from the code appears only after the idea is explained. File names and line numbers are in the [appendix](#phụ-lục-tra-trong-code--appendix-find-it-in-the-code). Figures are in English.*</sub>

| Bước<br><sub>*Step*</sub> | Câu hỏi<br><sub>*Question*</sub> |
|---|---|
| [1](#một-sự-thật-ba-trạng-thái--one-fact-three-states) | Một con số của robot mang những nhãn nào?<br><sub>*Which labels does one robot number carry?*</sub> |
| [2](#bộ-đọc-đọc-trộn-kiểm--the-loader-reads-merges-checks) | Bộ đọc làm gì với tệp?<br><sub>*What does the loader do with the file?*</sub> |
| [3](#ba-tệp-và-cái-gì-nằm-ở-đâu--three-files-and-what-lives-where) | `profile`, `robot.yaml`, `variants/` khác nhau thế nào?<br><sub>*How do `profile`, `robot.yaml` and `variants/` differ?*</sub> |
| [4](#bài-tập-tạo-một-biến-thể-con--exercise-make-a-child-variant) | Tạo một biến thể mới thế nào?<br><sub>*How do you make a new variant?*</sub> |
| [5](#nhìn-lại--looking-back) | Nhớ được gì?<br><sub>*What should you remember?*</sub> |

## Trước khi bắt đầu: ba từ cần biết / Before you start: three words

- **Sự thật (fact):** một con số kèm hai thứ: nó **đến từ đâu** và nó **có chắc không**. Dạng `{value, source, ref}`.<br><sub>*Fact: a number plus two things: **where it came from** and **how sure we are**. The shape is `{value, source, ref}`.*</sub>
- **`sourced` / `assumed`:** `sourced` là đọc được từ một nguồn (tệp, dòng, trang web). `assumed` là ta đoán hoặc chưa biết, và `ref` nói vì sao.<br><sub>*`sourced` / `assumed`: `sourced` was read from a source (file, line, web page). `assumed` is our guess or unknown, and `ref` says why.*</sub>
- **Biến thể (variant):** một kiểu robot trong cùng họ, ví dụ `ffw_bg2` (hai tay, không bánh xe). Biến thể chỉ ghi chỗ **khác** với họ.<br><sub>*Variant: one kind of robot in the same family, for example `ffw_bg2` (two arms, no wheels). A variant writes only what **differs** from the family.*</sub>

## Một sự thật, ba trạng thái / One fact, three states

Hãy hình dung một công thức nấu ăn. Có chỗ ghi "theo sách" (160 độ), có chỗ ghi "tôi đoán" (nấu thêm 5 phút). Nếu mọi con số trông giống nhau, bạn không biết con số nào được phép sửa.
Robot cũng vậy: giới hạn khớp đọc được từ tệp mô hình thì chắc. Tốc độ tối đa là ta tự đặt để an toàn, không phải thông số động cơ.

<sub>*Think of a recipe. Some lines say "from the book" (160 degrees), some say "my guess" (cook 5 minutes longer). If all numbers look the same, you cannot tell which one you may change.
A robot is the same: a joint limit read from the model file is solid. The top speed is a cautious number we chose, not a motor rating.*</sub>

Vì vậy **mỗi** con số trong hồ sơ là một sự thật có ba trạng thái: `sourced`, `assumed`, hoặc `value: null` (chưa biết). Với `null`, tính năng cần nó **tắt** thay vì đoán.

<sub>*So **every** number in the profile is a fact with three states: `sourced`, `assumed`, or `value: null` (unknown). With `null`, a feature that needs it stays **off** instead of guessing.*</sub>

Một khớp thật trong tệp hồ sơ (cùng một khớp, hai nhãn khác nhau):

<sub>*One real joint from the profile file (one joint, two different labels):*</sub>

```yaml
  lower:  {value: -0.5, source: sourced, ref: "...ffw_bg2.xml:41"}   # read from the model file
  max_velocity: {value: 0.05, source: assumed, ref: "our conservative cap, not a motor rating"}
```

**Dự đoán, viết trước lần chạy.** Cây sự thật cũ (`hardware_facts`) có khoảng 40 sự thật, đa số `assumed`, chỉ vài cái `null`.

<sub>***Prediction, written before the run.** The older fact tree (`hardware_facts`) has about 40 facts, most `assumed`, only a few `null`.*</sub>

**Kết quả** (chạy thật [`robot_profile_demo.py`](tools/robot_profile_demo.py), phần 1 và 2, hồ sơ `ffw_bg2` ở commit của nhánh này): `hardware_facts` có **36** sự thật: `14` sourced, `22` assumed, và `13` có giá trị `null` (13 cái `null` đều là `assumed`, vì không có nguồn). Dự đoán "đa số assumed" đúng; "chỉ vài null" **sai**: một phần ba là chưa biết. Phần robot_body của tệp (19 khớp, camera...) có `62` sourced, `44` assumed, `4` null.

<sub>***Result** (real run of [`robot_profile_demo.py`](tools/robot_profile_demo.py), parts 1 and 2, profile `ffw_bg2` at this branch's commit): `hardware_facts` has **36** facts: `14` sourced, `22` assumed, and `13` with value `null` (all 13 `null` ones are `assumed`, since there is no source). "Mostly assumed" was right; "only a few null" was **wrong**: a third is unknown. The robot_body part of the file (19 joints, cameras...) has `62` sourced, `44` assumed, `4` null.*</sub>

Trong 19 khớp, mỗi khớp có 5 trường. Kết quả đếm: `lower`, `upper`, `gain` đều `sourced` (19 trên 19, đọc từ tệp mô hình, có số dòng). `home` và `max_velocity` đều `assumed` (19 trên 19): tệp mô hình không có tư thế nhà, và tốc độ là ta chọn.

<sub>*Each of the 19 joints has 5 fields. The count: `lower`, `upper`, `gain` are all `sourced` (19 of 19, read from the model file, with line numbers). `home` and `max_velocity` are all `assumed` (19 of 19): the model file has no home keyframe, and the speed is our choice.*</sub>

🔗 **Mã nguồn / Code:** [a joint with both labels](../../profile/ffw_bg2.yaml#L7-L33) ·
[the labels `sourced`/`assumed`](../../aiworker_robot/profile.py#L8) ·
[the rule "a number without a label is an error"](../../aiworker_robot/profile.py#L79-L91)

## Bộ đọc: đọc, trộn, kiểm / The loader: reads, merges, checks

Một tệp hồ sơ chưa dùng được ngay. Trước hết ai đó phải đọc nó, ghép với tệp "cha" nếu có, và kiểm xem mọi số có nhãn không. Đó là việc của bộ đọc (loader).

<sub>*A profile file cannot be used straight away. Someone must read it, join it with a "parent" file if there is one, and check that every number has a label. That is the job of the loader.*</sub>

![The loader: read, merge parent, check labels, check required, use](img/en/21_robot_profile_loader.svg)

Bốn bước. (1) Đọc tệp; nếu tệp có khóa `hardware_facts` thì chỉ lấy cây đó. (2) Nếu có dòng `extends:`, đọc tệp cha rồi trộn: **con thắng**, một sự thật của con thay cả sự thật của cha, còn nhóm thì trộn theo khóa. (3) Kiểm nhãn: mọi lá phải là sự thật có `source` hợp lệ và `ref` không rỗng. (4) Kiểm `17` tên bắt buộc có mặt (giá trị được phép `null`).

<sub>*Four steps. (1) Read the file; if it has the key `hardware_facts`, take only that tree. (2) If there is an `extends:` line, read the parent and merge: **the child wins**, a child fact replaces the parent's whole fact, and groups merge by key. (3) Check labels: every leaf must be a fact with a valid `source` and a non-empty `ref`. (4) Check that the `17` required names exist (the value may be `null`).*</sub>

Dùng: `profile.value(p, "arms.joints_per_arm")` trả `7`; nếu sự thật là `null` hay thiếu, nó trả giá trị mặc định (None). `profile.has(p, "lift")` hỏi "robot có khả năng này không".

<sub>*Use: `profile.value(p, "arms.joints_per_arm")` returns `7`; if the fact is `null` or missing, it returns the default (None). `profile.has(p, "lift")` asks "does the robot have this capability".*</sub>

**Dự đoán.** `base_motion` tắt với `ffw_bg2`; một số trần (không có bao `{value, ...}`) bị từ chối và lỗi nêu đúng đường dẫn; `profile.load('ffw_sg2')` thất bại vì không có tệp.

<sub>***Prediction.** `base_motion` is off for `ffw_bg2`; a bare number (no `{value, ...}` wrapper) is refused and the error names the path; `profile.load('ffw_sg2')` fails because there is no file.*</sub>

**Kết quả** (phần 1 và 3 của lần chạy): cả ba **đúng**. Ba bản hỏng cho ba lỗi rõ ràng:

<sub>***Result** (parts 1 and 3 of the run): all three **right**. Three broken copies give three clear errors:*</sub>

| Hỏng thế nào<br><sub>*What was broken*</sub> | Bộ đọc nói<br><sub>*The loader says*</sub> |
|---|---|
| số trần `arms.count: 2`<br><sub>*bare number `arms.count: 2`*</sub> | `arms.count: bare value, wrap it as {value, source, ref}` |
| `ref` rỗng<br><sub>*empty `ref`*</sub> | `arms.count: ref (where the value came from) is required` |
| `base_motion` mà `base.type: none`<br><sub>*`base_motion` with `base.type: none`*</sub> | `capability base_motion needs base.type other than none` |

🔗 **Mã nguồn / Code:** [`load`](../../aiworker_robot/profile.py#L30-L36) ·
[`_resolve` (read + `extends`)](../../aiworker_robot/profile.py#L39-L55) ·
[`merge` (child wins)](../../aiworker_robot/profile.py#L58-L65) ·
[`REQUIRED`](../../aiworker_robot/profile.py#L12-L16) ·
[`value` and `has`](../../aiworker_robot/profile.py#L120-L130) ·
[tests of the errors](../../tests/test_profile.py#L58-L106)

## Ba tệp và cái gì nằm ở đâu / Three files and what lives where

Cùng một robot được mô tả ở ba nơi, mỗi nơi cho một người đọc khác nhau.

<sub>*One robot is described in three places, each for a different reader.*</sub>

![Where a number lives: vendor files, profile, robot.yaml, variant, Declaration](img/en/21_robot_profile_files.svg)

- **`profile/ffw_bg2.yaml` (704 dòng):** nguồn sự thật. Hai phần trong một tệp: phần của robot_body (19 khớp theo thứ tự động cơ trong tệp mô hình, tư thế, camera, cổng) và `hardware_facts:` ở cuối, cây cũ mà `profile.py` đọc.<br><sub>*`profile/ffw_bg2.yaml` (704 lines): the source of facts. Two parts in one file: robot_body's part (19 joints in the model file's actuator order, poses, cameras, ports) and `hardware_facts:` at the end, the older tree that `profile.py` reads.*</sub>
- **`robot.yaml` (214 dòng):** thứ dịch vụ robot được phép ra lệnh: giới hạn khớp, tâm công cụ, kẹp, camera, sai số, thời gian chờ. Nó chép giới hạn từ hồ sơ; `tests/test_declaration.py` hỏng nếu hai nơi lệch nhau.<br><sub>*`robot.yaml` (214 lines): what the robot service may command: joint limits, tool points, grippers, cameras, tolerances, timeouts. It copies limits from the profile; `tests/test_declaration.py` fails if the two drift.*</sub>
- **`variants/<tên>.yaml` (3 tệp, 3 đến 7 dòng):** mỗi tệp bắt đầu bằng `extends: ../robot.yaml` và chỉ ghi chỗ khác, cùng `status`.<br><sub>*`variants/<name>.yaml` (3 files, 3 to 7 lines): each starts with `extends: ../robot.yaml` and writes only the difference, plus `status`.*</sub>

Ba biến thể: `ffw_bg2` là `supported` (chỉ có `extends` và `status`, hai dòng thật). `ffw_sg2` thêm đế swerve, `ffw_sh5` thay kẹp bằng bàn tay năm ngón; cả hai là `skeleton` (khai báo rồi, chưa làm).

<sub>*Three variants: `ffw_bg2` is `supported` (only `extends` and `status`, two real lines). `ffw_sg2` adds a swerve base, `ffw_sh5` swaps the grippers for five-finger hands; both are `skeleton` (declared, not built).*</sub>

**Dự đoán.** `robot.yaml` tải được cho `ffw_bg2` với một danh sách `assumed` dài, còn `ffw_sg2` và `ffw_sh5` bị từ chối ngay lúc tải.

<sub>***Prediction.** `robot.yaml` loads for `ffw_bg2` with a long `assumed` list, while `ffw_sg2` and `ffw_sh5` are refused at load time.*</sub>

**Kết quả** (phần 4 của lần chạy, bộ đọc `load_declaration` của robot_body): `ffw_bg2` tải với `status=supported`, cung cấp `('joints', 'gripper', 'camera')`, `82` giá trị `assumed`. Nửa sau **sai**: `ffw_sg2` và `ffw_sh5` **tải được** (`status=skeleton`); chỉ khi gọi `require_supported()` mới có lỗi `variant ffw_sg2 is a skeleton: it is declared but not implemented; supported variants: ffw_bg2`. `ffw_sg2` có thêm `base`; `ffw_sh5` mất `gripper` và chỉ còn `('joints', 'camera')` (`hands` chưa là khả năng nào được loader biết).

<sub>***Result** (part 4 of the run, robot_body's `load_declaration`): `ffw_bg2` loads with `status=supported`, provides `('joints', 'gripper', 'camera')`, `82` `assumed` values. The second half was **wrong**: `ffw_sg2` and `ffw_sh5` **do load** (`status=skeleton`); only calling `require_supported()` gives the error `variant ffw_sg2 is a skeleton: it is declared but not implemented; supported variants: ffw_bg2`. `ffw_sg2` gains `base`; `ffw_sh5` loses `gripper` and keeps only `('joints', 'camera')` (`hands` is not a capability the loader knows).*</sub>

Đếm trong `robot.yaml`: `126` sự thật, `44` sourced (34 giới hạn của 17 khớp, 2 độ mở kẹp, 8 kích thước ảnh), `82` assumed, `0` null. Con số `82` bằng đúng số `assumed` mà bộ đọc báo.

<sub>*Counting in `robot.yaml`: `126` facts, `44` sourced (34 limits of 17 joints, 2 gripper widths, 8 image sizes), `82` assumed, `0` null. The `82` equals exactly the `assumed` count the loader reports.*</sub>

🔗 **Mã nguồn / Code:** [`robot.yaml` header: what it is](../../robot.yaml#L1-L7) ·
[`variants/ffw_sg2.yaml`](../../variants/ffw_sg2.yaml#L1-L6) ·
[`variants/ffw_sh5.yaml`](../../variants/ffw_sh5.yaml#L1-L7) ·
[skeleton refusal test](../../tests/test_declaration.py#L88-L96) ·
[profile equals declaration](../../tests/test_declaration.py#L37-L47)

## Bài tập: tạo một biến thể con / Exercise: make a child variant

Mục tiêu: một robot giả `demo_swerve` giống `ffw_bg2` nhưng có đế swerve, viết **chỉ chỗ khác**. Bạn làm trong thư mục tạm; không sửa hồ sơ thật.

<sub>*Goal: a pretend robot `demo_swerve` like `ffw_bg2` but with a swerve base, writing **only what differs**. You work in a temp folder; the real profile is not changed.*</sub>

1. Tạo `kid.yaml` cạnh một bản sao của cha, dòng đầu `extends: parent`.<br><sub>*Create `kid.yaml` next to a copy of the parent, first line `extends: parent`.*</sub>
2. Ghi `variant`, `base.type: swerve`, và `capabilities` có `base_motion`. Mỗi cái là một sự thật đủ ba khóa `value`, `source`, `ref`.<br><sub>*Write `variant`, `base.type: swerve`, and `capabilities` with `base_motion`. Each is a fact with all three keys `value`, `source`, `ref`.*</sub>
3. `profile.load("kid", thư_mục)`.<br><sub>*`profile.load("kid", folder)`.*</sub>

Phần 5 của [`robot_profile_demo.py`](tools/robot_profile_demo.py) làm đúng các bước này (16 dòng YAML cho tệp con).

<sub>*Part 5 of [`robot_profile_demo.py`](tools/robot_profile_demo.py) does exactly these steps (16 YAML lines for the child file).*</sub>

**Dự đoán.** Con tải được, `base_motion` bật, `joints_per_arm` thừa kế `7`, nhưng `lift` **tắt**: danh sách khả năng của con thay cả danh sách của cha.

<sub>***Prediction.** The child loads, `base_motion` is on, `joints_per_arm` is inherited as `7`, but `lift` is **off**: the child's capability list replaces the parent's whole list.*</sub>

### Bạn phải thấy / You should see

Chạy từ gốc repo (cần thư mục `robot_body` cạnh repo, hoặc đặt `ROBOT_BODY_DIR`):

<sub>*Run from the repo root (needs a `robot_body` folder next to the repo, or set `ROBOT_BODY_DIR`):*</sub>

```text
python -I docs/explain/tools/robot_profile_demo.py
```

Phần 5 in đúng (kết quả thật, và dự đoán **đúng**):

<sub>*Part 5 prints exactly this (real output, and the prediction was **right**):*</sub>

```text
5. exercise: child profile with 16 lines
   variant          -> demo_swerve
   has base_motion  -> True
   has lift         -> False (the child list replaced the parent's whole)
   joints_per_arm   -> 7 (inherited)
```

Phần 1 bắt đầu bằng dòng `1. profile.load('ffw_bg2'): hardware_facts = 36 facts {'sourced': 14, 'assumed': 22, 'null': 13}`.

<sub>*Part 1 starts with the line `1. profile.load('ffw_bg2'): hardware_facts = 36 facts {'sourced': 14, 'assumed': 22, 'null': 13}`.*</sub>

### Nếu không thấy / If you do not see it

1. `ModuleNotFoundError: No module named 'robot_body'`: phần 4 cần robot_body. Đặt `ROBOT_BODY_DIR=<thư mục chứa gói robot_body>`.<br><sub>*`ModuleNotFoundError: No module named 'robot_body'`: part 4 needs robot_body. Set `ROBOT_BODY_DIR=<folder that holds the package robot_body>`.*</sub>
2. `ProfileError ... bare value, wrap it as {value, source, ref}` trong tệp con: bạn viết `type: swerve` trần. Bọc thành `{value: swerve, source: assumed, ref: "..."}`.<br><sub>*`ProfileError ... bare value ...` in your child file: you wrote `type: swerve` bare. Wrap it as `{value: swerve, source: assumed, ref: "..."}`.*</sub>
3. `capability base_motion needs base.type other than none`: bạn thêm `base_motion` nhưng quên đặt `base.type: swerve`. Con phải sửa cả hai chỗ.<br><sub>*`capability base_motion needs base.type other than none`: you added `base_motion` but forgot `base.type: swerve`. The child must change both places.*</sub>

🔗 **Mã nguồn / Code:** [`merge` (a fact replaces whole)](../../aiworker_robot/profile.py#L58-L65) ·
[`CAPABILITIES`](../../aiworker_robot/profile.py#L10-L11) ·
[the same exercise as a test](../../tests/test_profile.py#L109-L125) ·
[`robot_profile_demo.py` part 5](tools/robot_profile_demo.py#L121-L140)

## Nhìn lại / Looking back

1. Mỗi con số của robot là một sự thật `{value, source, ref}`: `sourced` (có nguồn), `assumed` (đoán), hoặc `null` (chưa biết, tính năng tắt).<br><sub>*Every robot number is a fact `{value, source, ref}`: `sourced`, `assumed`, or `null` (unknown, the feature is off).*</sub>
2. Bộ đọc đọc, trộn với cha (con thắng, sự thật thay cả), rồi kiểm nhãn và `17` tên bắt buộc.<br><sub>*The loader reads, merges with the parent (child wins, a fact is replaced whole), then checks labels and the `17` required names.*</sub>
3. Ba nơi: hồ sơ (nguồn), `robot.yaml` (cho dịch vụ), `variants/` (chỉ chỗ khác); test giữ chúng bằng nhau.<br><sub>*Three places: the profile (source), `robot.yaml` (for the service), `variants/` (only the difference); tests keep them equal.*</sub>
4. Đếm thật: `36` sự thật cũ (`22` assumed, `13` null); `126` sự thật trong `robot.yaml` (`82` assumed). Phần lớn robot này là **giả định**, không phải đo.<br><sub>*Real counts: `36` old facts (`22` assumed, `13` null); `126` facts in `robot.yaml` (`82` assumed). Most of this robot is **assumption**, not measurement.*</sub>

**Tự hỏi / Ask yourself:**

1. Vì sao `lower` của khớp là `sourced` còn `max_velocity` là `assumed`, dù cùng nằm trong một khớp?<br><sub>*Why is a joint's `lower` `sourced` but its `max_velocity` `assumed`, in the same joint?*</sub>
2. Tệp con chỉ ghi `capabilities: {value: [arms_bimanual, base_motion], ...}`. Vì sao robot con mất `lift`?<br><sub>*A child file writes only `capabilities: {value: [arms_bimanual, base_motion], ...}`. Why does the child robot lose `lift`?*</sub>
3. `make run ROBOT=ffw_sg2` bị từ chối, dù `variants/ffw_sg2.yaml` tồn tại và tải được. Cái gì quyết định việc từ chối?<br><sub>*`make run ROBOT=ffw_sg2` is refused, although `variants/ffw_sg2.yaml` exists and loads. What decides the refusal?*</sub>

<details><summary>Đáp án / Answers</summary>

1. `lower` đọc được từ dòng 41 của tệp mô hình. Tốc độ không có trong tệp đó; ta chọn một mức thận trọng, nên phải ghi `assumed` kèm lý do.<br><sub>*`lower` can be read from line 41 of the model file. The speed is not in that file; we chose a cautious value, so it must say `assumed` with the reason.*</sub>
2. Vì một sự thật của con **thay cả** sự thật của cha: danh sách `capabilities` là một giá trị, không trộn từng phần tử. Muốn giữ `lift` phải ghi lại trong danh sách của con.<br><sub>*Because a child fact **replaces the parent's whole**: the `capabilities` list is one value, not merged item by item. To keep `lift`, write it again in the child's list.*</sub>
3. Trường `status: skeleton` trong tệp biến thể. Tải thì được; `require_supported()` mới từ chối và nêu biến thể nào chạy được (`ffw_bg2`).<br><sub>*The field `status: skeleton` in the variant file. Loading works; `require_supported()` refuses and names the variant that works (`ffw_bg2`).*</sub>

</details>

### Chỗ thực tế khác ý tưởng / Where reality does not match the idea

1. **Hai cây trong một tệp, vài số hai lần.** Ý tưởng là "một nơi cho mọi sự thật". Thực tế `profile/ffw_bg2.yaml` có phần robot_body và `hardware_facts`, lặp lại kích thước tác vụ (`policy_action_dim` và `action.dim` đều `17`, tầm nâng, số khớp). Chỉ có test `TwoSectionsAgree` giữ chúng bằng nhau. Và `capabilities` có ở hai nơi với **hai nghĩa**: `[camera]` ở cấp trên, danh sách năm khả năng trong `hardware_facts`.<br><sub>***Two trees in one file, some numbers twice.** The idea was "one place for all facts". In fact `profile/ffw_bg2.yaml` has the robot_body part and `hardware_facts`, repeating some numbers (`policy_action_dim` and `action.dim` are both `17`, the lift range, joint counts). Only the test `TwoSectionsAgree` keeps them equal. And `capabilities` exists in two places with **two meanings**: `[camera]` at the top, a five-item list inside `hardware_facts`.*</sub>
2. **Giới hạn khớp chép ở hai nơi.** `robot.yaml` ghi lại giới hạn, `home`, `max_velocity` của hồ sơ; nếu quên cập nhật cả hai, chỉ test báo.<br><sub>***Joint limits are copied in two places.** `robot.yaml` repeats the profile's limits, `home` and `max_velocity`; if someone forgets to update both, only a test tells.*</sub>
3. **Nhãn `sourced` cho kích thước ảnh nghe quá chắc.** `size_wh: [640, 480]` mang `source: sourced`, nhưng `ref` tự nói "the real camera size is not in our documents": đó là kích thước mà sim phục vụ, không phải kích thước camera thật. Đọc ý nghĩa thì gần `assumed` hơn.<br><sub>***The `sourced` label on the image size sounds too sure.** `size_wh: [640, 480]` carries `source: sourced`, but its `ref` itself says "the real camera size is not in our documents": it is the size the sim serves, not the real camera's. By meaning it is closer to `assumed`.*</sub>
4. **`profile.has()` chưa thấy dùng trong code chạy.** Tìm trong `aiworker_robot/` (grep, một lần) không có chỗ gọi `profile.has`; chỉ test gọi nó. Ý tưởng "kỹ năng cần khả năng thiếu thì tắt" ở đây chủ yếu là quy ước trong tài liệu.<br><sub>***`profile.has()` is not seen in running code.** A search of `aiworker_robot/` (grep, once) finds no call of `profile.has`; only tests call it. The idea "a skill that needs a missing capability is off" is here mostly a convention in the docs.*</sub>
5. **Tài liệu và thực tế lệch ở chỗ thêm biến thể.** `docs/profiles.md` bảo "tạo `profile/<tên>.yaml` với `extends`", nhưng không có `profile/ffw_sg2.yaml` hay `profile/ffw_sh5.yaml`: hai biến thể skeleton chỉ có trong `variants/`, nên `profile.load('ffw_sg2')` thất bại (đã chạy: `profile file not found`).<br><sub>***The docs and reality differ on adding a variant.** `docs/profiles.md` says "create `profile/<name>.yaml` with `extends`", but there is no `profile/ffw_sg2.yaml` or `profile/ffw_sh5.yaml`: the two skeleton variants exist only in `variants/`, so `profile.load('ffw_sg2')` fails (run: `profile file not found`).*</sub>
6. **Một nhãn đã cũ.** `sim.model` là `assumed` và `ref` còn ghi "check when merged" (ghi chú cũ); `sim/models.yaml` đã có `ffw_bg2`. Nhãn chưa được cập nhật.<br><sub>***A stale label.** `sim.model` is `assumed` and its `ref` still says "check when merged" (an old note); `sim/models.yaml` already has `ffw_bg2`. The label was not updated.*</sub>

**Chưa kiểm / Not checked:**

- Mọi giá trị `sourced` trỏ tới trang web của hãng: ta không mở trang (không có mạng), chỉ đọc nhãn.<br><sub>*Every `sourced` value that points to the vendor web page: we did not open the page (no network), only read the label.*</sub>
- Các số dòng của tệp mô hình (`ffw_bg2.xml:41`...): test `test_every_ref_line_holds_the_number_it_cites` làm việc này, ta **không** chạy bộ test đó và không cần tệp mô hình tải về.<br><sub>*The line numbers into the model file (`ffw_bg2.xml:41`...): the test `test_every_ref_line_holds_the_number_it_cites` does that; we did **not** run that suite and did not need the downloaded model file.*</sub>
- Robot thật, Isaac, tư thế `ready` và `pick_ready`, tư thế nhà: chưa chạy, chưa đối chiếu với robot.<br><sub>*The real robot, Isaac, the poses `ready` and `pick_ready`, the home pose: not run, not compared with a robot.*</sub>
- Hình `21_robot_profile_loader.svg`: render bằng cùng bộ vẽ nhưng chỉ nhìn hình thứ nhất.<br><sub>*The figure `21_robot_profile_loader.svg`: rendered by the same tool but only the first figure was looked at.*</sub>
- Đọc thử bởi người mới (newcomer read): chưa làm.<br><sub>*Newcomer read: not done.*</sub>

**Tự chạy / Run it yourself:**

```text
python -I docs/explain/tools/robot_profile_demo.py
python -I docs/explain/tools/diagrams_robot_profile.py PATH/TO/block-diagram/scripts
```

🔗 **Mã nguồn / Code:** [`robot_profile_demo.py`](tools/robot_profile_demo.py) ·
[`diagrams_robot_profile.py`](tools/diagrams_robot_profile.py)

---

## Phụ lục: tra trong code / Appendix: find it in the code

| Ý trong bài<br><sub>*Idea in this text*</sub> | Tên trong code<br><sub>*Name in code*</sub> | Tệp và dòng<br><sub>*File and lines*</sub> |
|---|---|---|
| nhãn nguồn<br><sub>*source labels*</sub> | `SOURCES` | [`profile.py:8`](../../aiworker_robot/profile.py#L8) |
| khả năng hợp lệ<br><sub>*known capabilities*</sub> | `CAPABILITIES` | [`profile.py:10-11`](../../aiworker_robot/profile.py#L10-L11) |
| 17 tên bắt buộc<br><sub>*17 required names*</sub> | `REQUIRED` | [`profile.py:12-16`](../../aiworker_robot/profile.py#L12-L16) |
| đọc và kiểm<br><sub>*read and check*</sub> | `load`, `_resolve`, `check` | [`profile.py:30-76`](../../aiworker_robot/profile.py#L30-L76) |
| con thắng cha<br><sub>*child wins*</sub> | `merge` | [`profile.py:58-65`](../../aiworker_robot/profile.py#L58-L65) |
| lấy giá trị, hỏi khả năng<br><sub>*get a value, ask a capability*</sub> | `value`, `has` | [`profile.py:120-130`](../../aiworker_robot/profile.py#L120-L130) |
| hồ sơ: khớp<br><sub>*profile: joints*</sub> | `joints:` | [`ffw_bg2.yaml:7`](../../profile/ffw_bg2.yaml#L7) |
| hồ sơ: tư thế<br><sub>*profile: poses*</sub> | `poses:` | [`ffw_bg2.yaml:445`](../../profile/ffw_bg2.yaml#L445) |
| hồ sơ: khối chung với 17<br><sub>*profile: the 17 and ports*</sub> | `contract:`, `ports:` | [`ffw_bg2.yaml:500-524`](../../profile/ffw_bg2.yaml#L500-L524) |
| hồ sơ: cây cũ<br><sub>*profile: the older tree*</sub> | `hardware_facts:` | [`ffw_bg2.yaml:528`](../../profile/ffw_bg2.yaml#L528) |
| khai báo cho dịch vụ<br><sub>*declaration for the service*</sub> | `capabilities:` | [`robot.yaml:9-171`](../../robot.yaml#L9-L171) |
| biến thể<br><sub>*variants*</sub> | `extends`, `status` | [`variants/ffw_bg2.yaml:1-3`](../../variants/ffw_bg2.yaml#L1-L3) |
| hồ sơ = khai báo<br><sub>*profile = declaration*</sub> | `DefaultVariant` | [`test_declaration.py:30-47`](../../tests/test_declaration.py#L30-L47) |
| hai cây khớp nhau<br><sub>*two trees agree*</sub> | `TwoSectionsAgree` | [`test_profile_body.py:100-134`](../../tests/test_profile_body.py#L100-L134) |
