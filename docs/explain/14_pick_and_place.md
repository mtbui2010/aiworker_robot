# `pick` và `place`: robot nhấc một vật và đặt xuống, chạy thử trên tay giả

# `pick` and `place`: the robot lifts an object and puts it down, tried on a fake arm

Bài này dạy bạn **chạy và đọc** hai kỹ năng `pick` và `place`, không cần robot, mô phỏng hay mạng. Mỗi bước thêm **một** ý. Tên trong code chỉ xuất hiện sau khi ý đã rõ.

<sub>*This page teaches you to **run and read** the two skills `pick` and `place`, with no robot, no simulator and no network. Each step adds **one** idea. A name from the code appears only after the idea is clear.*</sub>

Mọi kết quả trong bài là **lần chạy thật** của [`tools/pick_place_demo.py`](tools/pick_place_demo.py) trên **tay giả (fake arm)** của các test. Với mỗi ca, dự đoán được viết **trước** khi chạy. Chỗ nào dự đoán sai thì bài nói rõ.

<sub>*Every result in this page is a **real run** of [`tools/pick_place_demo.py`](tools/pick_place_demo.py) on the **fake arm** of the tests. For each case the prediction was written **before** the run. Where a prediction was wrong, the page says so.*</sub>

## Trước khi bắt đầu: ba từ cần biết / Before you start: three words

- **Điểm kẹp (grasp point):** chỗ trên vật mà hai ngón tay phải khép lại. Robot đi tới điểm này, không phải tới mặt vật.<br><sub>*Grasp point: the spot on the object where the two fingers must close. The robot goes to this point, not to the surface of the object.*</sub>
- **Độ nghiêng (pitch):** góc nghiêng về phía trước của bàn tay khi đi xuống. 0 độ là thẳng đứng từ trên xuống.<br><sub>*Pitch: how far the hand is tilted forward on the way down. 0 degrees is straight down from above.*</sub>
- **Tay giả (fake arm):** một đối tượng trong `tests/fake_arm.py` đóng vai robot: nó chỉ **ghi lại** mọi lệnh di chuyển theo thứ tự, và không có vật lý.<br><sub>*Fake arm: an object in `tests/fake_arm.py` that plays the robot: it only **records** every move command in order, and has no physics.*</sub>

## 1. Vấn đề: năm bước, và mỗi bước có thể thất bại / The problem: five steps, and each one can fail

Muốn nhấc một khối lập phương, robot phải biết nó ở đâu, đưa tay tới, khép ngón, nhấc lên, rồi **kiểm tra** là tay không rỗng. Không có cảm biến lực hay chạm, nên "đang cầm" chỉ có nghĩa là lệnh khép ngón **dừng sớm** vì có vật chắn ở giữa.

<sub>*To lift a cube, the robot must know where it is, bring the hand there, close the fingers, lift, and then **check** that the hand is not empty. There is no force or touch sensor, so "holding" only means that the close command **stopped short** because something is in between.*</sub>

![The five steps of pick: find, stance and open, above, down, close lift and check](img/en/14_pick_steps.svg)

Chạy demo, ca đầu tiên cho đúng thứ tự này. **Dự đoán:** các lệnh là `find > joints > movej > grip open > movel > movel > grip close > movel > joints`, tay tới độ cao 0.84, hạ xuống 0.74, rồi nhấc lại 0.84.

<sub>*Run the demo; the first case shows exactly this order. **Prediction:** the calls are `find > joints > movej > grip open > movel > movel > grip close > movel > joints`, the hand goes to height 0.84, down to 0.74, then up to 0.84 again.*</sub>

```text
--- pick cube, left side
result    : isdone=True arm=left pitch=0.0; calls find > joints > movej > grip open > movel > movel > grip close > movel > joints; z [0.84, 0.74, 0.84]
match     : yes
```

Đúng như dự đoán. Hai điều nhỏ: khối ở bên **trái** (y > 0) nên tay trái được chọn, và `find` chạy trước tiên rồi `joints` đọc xem tay có đang cầm gì không.

<sub>*As predicted. Two small things: the cube is on the **left** (y > 0) so the left arm is chosen, and `find` runs first, then `joints` reads whether a hand already holds something.*</sub>

🔗 **Mã nguồn / Code:** [`_attempt`, one grasp from find to lift](../../aiworker_robot/skills/pick.py#L267-L287) ·
[`pick`, the skill and its parameters](../../aiworker_robot/skills/pick.py#L289-L301) ·
[the same list in words: `docs/pick_place.md`](../pick_place.md#L1-L20)

## 2. Điểm kẹp nằm ở đâu / Where the grasp point is

Vật thấp (khối 4 cm) thì kẹp ngay giữa. Vật cao thì ngón tay không được chạm đỉnh, nên điểm kẹp **hạ xuống dưới đỉnh**. Quy tắc nằm trong một hàm nhỏ: điểm kẹp cao hơn gốc vật một đoạn `đỉnh - độ sâu ngón`, nhưng không âm.

<sub>*A low object (the 4 cm cube) is gripped at its middle. A tall object must not be touched at its top by the fingers, so the grasp point is **lowered below the top**. The rule is one small function: the grasp point is `top - finger depth` above the object origin, but never negative.*</sub>

Số liệu nằm trong dữ liệu, không nằm trong code ([`configs/grasp.json`](../../aiworker_robot/configs/grasp.json#L7-L16)): độ sâu ngón `finger_depth_m` 0.035, và khối nặng 0.6 kg tự khai báo `grasp_depth_m` 0.015 vì kẹp thấp hơn thì nó bị trượt ra.

<sub>*The numbers are data, not code ([`configs/grasp.json`](../../aiworker_robot/configs/grasp.json#L7-L16)): finger depth `finger_depth_m` is 0.035, and the 0.6 kg block declares its own `grasp_depth_m` of 0.015, because gripped lower it slides out.*</sub>

**Dự đoán:** khối lập phương: đỉnh 0.02 < 0.035 nên không nâng, điểm kẹp là chính tâm (z 0.74). Khối nặng ở z 0.77: 0.05 - 0.015 = 0.035 nên điểm kẹp 0.805, trên đó 10 cm là 0.905, và dùng tay **phải** (y < 0).

<sub>***Prediction:** cube: top 0.02 < 0.035 so no raise, the grasp point is its centre (z 0.74). Block at z 0.77: 0.05 - 0.015 = 0.035 so the grasp point is 0.805, 10 cm above that is 0.905, and the **right** arm is used (y < 0).*</sub>

```text
--- pick block (0.6 kg, declares grasp_depth_m 0.015)
result    : arm=right z [0.905, 0.805, 0.905]
match     : yes
```

🔗 **Mã nguồn / Code:** [`grasp_offset`](../../aiworker_robot/skills/_grasp.py#L35-L40) ·
[`side_of`, the arm on the side of the object](../../aiworker_robot/skills/_grasp.py#L30-L32) ·
[the data: `configs/grasp.json`](../../aiworker_robot/configs/grasp.json#L7-L28)

## 3. Đi xuống nghiêng / Going down tilted

Tay thẳng đứng không với tới các vật trên bàn ở phía trước (kiểm tra động học offline của mô hình mô phỏng). Nên `pick` thử **thẳng đứng trước**, rồi nghiêng dần 30, 45, 60, 75 độ về phía trước, tới khi **đường đi xuống** được nhận.

<sub>*A straight-down hand cannot reach the items on the bench ahead (an offline kinematic check of the simulator model). So `pick` tries **straight down first**, then tilts forward 30, 45, 60, 75 degrees, until the **way down** is accepted.*</sub>

Khi nghiêng, miếng đệm của ngón nằm sau điểm công cụ 12 mm, nên điểm công cụ phải đi **xa thêm** `12 mm × sin(độ nghiêng)` để miếng đệm gặp đúng vật. **Dự đoán:** 0, 6.0, 8.5, 10.4, 11.6 mm cho 0, 30, 45, 60, 75 độ.

<sub>*When tilted, the finger pads sit 12 mm behind the tool point, so the tool point must go **further** by `12 mm × sin(pitch)` for the pads to meet the object. **Prediction:** 0, 6.0, 8.5, 10.4, 11.6 mm for 0, 30, 45, 60, 75 degrees.*</sub>

```text
--- forward shift of the tool point so the pads (12 mm behind it) meet the object
result    : [0.0, 6.0, 8.5, 10.4, 11.6] mm
```

Ca thứ hai làm cho đường xuống bị từ chối ở 0 và 30 độ (tay giả trả lỗi, không có mã). **Dự đoán:** `pick` dùng 45 độ, và sau mỗi lần từ chối tay quay lại điểm phía trên trước khi thử góc kế.

<sub>*The second case makes the way down refused at 0 and 30 degrees (the fake arm returns an error with no code). **Prediction:** `pick` uses 45 degrees, and after each refusal the arm goes back to the point above before the next tilt.*</sub>

```text
--- pick cube, the way down refused at pitch 0 and 30
result    : isdone=True pitch_deg=45.0; moves (ry): [0.0, 0.0, 0.0, -30.0, -30.0, -30.0, -45.0, -45.0, -45.0]
```

Mỗi góc có ba lệnh (phía trên, xuống, và nâng lên hoặc quay lại phía trên): đúng 9 lệnh. Đúng dự đoán.

<sub>*Each tilt has three moves (above, down, and then up or back above): 9 moves in all. As predicted.*</sub>

🔗 **Mã nguồn / Code:** [`_approach`, the loop over the tilts](../../aiworker_robot/skills/pick.py#L168-L190) ·
[`over_pads`, the forward shift](../../aiworker_robot/skills/_grasp.py#L54-L64) ·
[`tool_down`](../../aiworker_robot/skills/_grasp.py#L49-L51) ·
[the assumptions in words: `docs/pick_place.md`](../pick_place.md#L125-L129)

## 4. Khi có lỗi: mã lỗi quyết định có thử tiếp không / When something fails: the code decides whether to go on

Chỉ ba mã cho phép đi tiếp sau một bước đi xuống hỏng: `""` (không nêu mã), `blocked`, `unreachable`. Mọi mã khác (`hw_fault`, `estop`, `timeout` ...) thì `pick` **dừng ngay, không ra thêm lệnh nào**, và nói tay bị bỏ lại ở đâu. Lý do: sau lỗi phần cứng, đi tiếp là đoán mò.

<sub>*Only three codes allow going on after a failed way down: `""` (no code), `blocked`, `unreachable`. Every other code (`hw_fault`, `estop`, `timeout` ...) makes `pick` **stop at once, with no further command**, and say where the arm was left. The reason: after a hardware fault, going on is guessing.*</sub>

**Dự đoán:** nếu đường xuống trả `hw_fault`, kỹ năng kết thúc với mã đó và đúng 4 lệnh di chuyển đã được gửi (về `ready`, mở, phía trên, xuống).

<sub>***Prediction:** if the way down answers `hw_fault`, the skill ends with that code and exactly 4 move commands were sent (to `ready`, open, above, down).*</sub>

```text
--- pick cube, the way down ends with hw_fault
result    : isdone=False code=hw_fault; motions=4; msg: pick: the way down failed: driver fault; no further motion commanded, the left arm was lef...
```

Đúng. Còn nếu **tay đóng mà chẳng có gì** (rỗng sau khi nhấc), đó là lỗi khác: một lần *trượt (miss)*. `pick` mở tay, về tư thế nghỉ, nhìn lại và thử **một lần nữa** (`pick_trials` = 2). **Dự đoán:** 2 lần `find`, kết quả `grasp_failed`.

<sub>*Correct. But if **the hand closes on nothing** (empty after the lift), that is a different failure: a *miss*. `pick` opens the hand, goes to the rest pose, looks again and tries **once more** (`pick_trials` = 2). **Prediction:** 2 finds, result `grasp_failed`.*</sub>

```text
--- pick cube, the hand closes on nothing
result    : isdone=False code=grasp_failed; finds=2
```

Trong lần chạy này tôi chặn `time.sleep` để khỏi đợi 4 giây `hold_check_s` mỗi lần (nếu không, một ca mất 8 giây).

<sub>*In this run I patched `time.sleep` so the demo does not wait the 4 s `hold_check_s` each time (otherwise one case takes 8 seconds).*</sub>

🔗 **Mã nguồn / Code:** [`_end_unless_may_move_on`](../../aiworker_robot/skills/pick.py#L147-L153) ·
[`_close_and_lift`, close, lift, wait, judge](../../aiworker_robot/skills/pick.py#L212-L236) ·
[`_pick`, the trials](../../aiworker_robot/skills/pick.py#L239-L264) ·
[`holds`, what "holding" means](../../aiworker_robot/skills/_grasp.py#L73-L87)

## 5. Đứng ở đâu trước khi kẹp / Where the robot stands before it grips

Robot có thân nâng (lift) phải đứng ở một **tư thế chuẩn (stance)**: thân hạ xuống -0.5 m và tay ở tư thế `pick_ready`, vì ở các độ cao khác vật nằm ngoài tầm với. Bộ lập kế hoạch là một hàm thuần: vào là trạng thái, ra là danh sách bước.

<sub>*A robot with a lift must stand in a **stance**: lift lowered to -0.5 m and the arms in the `pick_ready` pose, because at other heights the items are out of reach. The planner is a pure function: state in, list of steps out.*</sub>

**Dự đoán:** từ thân ở -0.2 và tay lệch tư thế: nâng lên 0.0, đưa cả hai tay về `pick_ready`, hạ xuống -0.5; nếu tay trái đang cầm thì chỉ tay phải di chuyển (không bao giờ làm rơi vật đang cầm).

<sub>***Prediction:** from the lift at -0.2 and arms out of pose: raise to 0.0, move both arms to `pick_ready`, lower to -0.5; if the left hand holds something only the right arm moves (never drop what is held).*</sub>

```text
--- stance plan from lift -0.2 (travel 0.0, pick -0.5)
result    : free [('lift', 0.0), ('movej', 'left'), ('movej', 'right'), ('lift', -0.5)]; left full [('lift', 0.0), ('movej', 'right'), ('lift', -0.5)]
```

Đúng. Nhưng lần đầu tôi đưa vào một trạng thái **chỉ có thân nâng** và dự đoán cũng "nâng, hai tay, hạ". **Dự đoán đó sai:** kết quả chỉ là `[('lift', 0.0), ('lift', -0.5)]`, không có `movej` nào. Một tay mà trạng thái **không báo khớp nào** bị coi là *đã ở đúng tư thế*. Xem mục "Chỗ thực tế không khớp ý tưởng".

<sub>*Correct. But the first time I fed it a state with **only the lift** and predicted the same "raise, two arms, lower". **That prediction was wrong:** the result is just `[('lift', 0.0), ('lift', -0.5)]`, no `movej`. An arm whose joints the state **does not report** counts as *already in pose*. See "Where reality does not match the idea".*</sub>

🔗 **Mã nguồn / Code:** [`plan`](../../aiworker_robot/skills/_stance.py#L19-L31) ·
[`_in_pose`](../../aiworker_robot/skills/_stance.py#L13-L16) ·
[`_prepare`, runs the steps](../../aiworker_robot/skills/pick.py#L83-L98) ·
[the stance data](../../aiworker_robot/configs/grasp.json#L16-L16) ·
[its tests](../../tests/test_pick_stance.py#L55-L80)

## 6. Đặt xuống: toạ độ hoặc một chỗ có tên / Placing: coordinates or a named place

`place` cần một tay **đang cầm**. Đích là `x,y,z` (nơi **tâm** vật sẽ nằm) hoặc một cái tên. Tay giữ **nguyên hướng** lúc kẹp để vật vẫn thẳng đứng. Độ cao thả = đích + phần vật treo dưới điểm kẹp + khe hở 0.01 m (`clearance_m`).

<sub>*`place` needs an arm that **holds** something. The target is `x,y,z` (where the **centre** of the object ends up) or a name. The hand keeps the **orientation** of the grasp so the object stays upright. Release height = target + how far the object hangs below the grasp point + the 0.01 m gap (`clearance_m`).*</sub>

**Dự đoán (toạ độ):** `place cube>>0.7,0.1,0.8` với tay nghiêng 45 độ: z công cụ = 0.8 + 0.01 = 0.81 (khối được kẹp ở tâm nên phần treo = 0), x dịch 0.0085.

<sub>***Prediction (coordinates):** `place cube>>0.7,0.1,0.8` with the hand tilted 45 degrees: tool z = 0.8 + 0.01 = 0.81 (the cube was gripped at its centre, so the hang is 0), x shifted by 0.0085.*</sub>

```text
--- place cube at x,y,z = 0.7, 0.1, 0.8 (gripper tilted 45 deg)
result    : isdone=True target=[0.7, 0.1, 0.8] moves [(0.7085, 0.1, 0.91, -45.0), (0.7085, 0.1, 0.81, -45.0), (0.7085, 0.1, 0.91, -45.0)]
```

**Chỗ có tên** nằm trong `ENV` ([`configs/tasks.py`](../../aiworker_robot/configs/tasks.py#L33-L57)): mỗi chỗ có `point` với `z` = độ cao **mặt bàn**. Vật được đặt **đứng** trên mặt: tâm = mặt + nửa chiều cao. **Dự đoán** cho `left bench spot` (z 0.72, khối cao nửa 0.02): tâm 0.74, công cụ 0.75, y 0.32, x 0.6885.

<sub>*A **named place** lives in `ENV` ([`configs/tasks.py`](../../aiworker_robot/configs/tasks.py#L33-L57)): each has a `point` whose `z` is the height of the **surface**. The object is put **standing** on it: centre = surface + half height. **Prediction** for `left bench spot` (z 0.72, cube half height 0.02): centre 0.74, tool 0.75, y 0.32, x 0.6885.*</sub>

```text
--- place cube on "left bench spot" (surface z 0.72)
result    : isdone=True target=[0.68, 0.32, 0.74] moves [(0.6885, 0.32, 0.85, -45.0), (0.6885, 0.32, 0.75, -45.0), (0.6885, 0.32, 0.85, -45.0)]
```

Tên lạ (`nowhere`) không phải chỗ khai báo, nên `place` đi tìm một **vật** tên đó, không thấy, và dừng **trước khi di chuyển** (0 lệnh). Đúng dự đoán.

<sub>*An unknown name (`nowhere`) is not a declared place, so `place` looks for an **object** of that name, finds none, and stops **before moving** (0 commands). As predicted.*</sub>

🔗 **Mã nguồn / Code:** [`_release_point`](../../aiworker_robot/skills/pick.py#L331-L348) ·
[`_lower_and_release`](../../aiworker_robot/skills/pick.py#L351-L386) ·
[`_place`](../../aiworker_robot/skills/pick.py#L389-L407) ·
[`lookup` and `centre_on`](../../aiworker_robot/skills/_places.py#L29-L70) ·
[named places: `docs/pick_place.md`](../pick_place.md#L22-L43)

## 7. Mục tiêu 2 cm / The 2 cm target

Chủ dự án đặt một điểm đạt: trong mô phỏng, `find` rồi `pick` phải kẹp được vật và **sai vị trí tối đa 2 cm** (quyết định 17 trong `docs/MAP.md` của robot_agent). Hằng số là `LIMIT_M = 0.02` trong [`tests/test_find_sim.py`](../../tests/test_find_sim.py#L29-L29), và nó đo **tâm mà `find` báo** so với toạ độ thật của cảnh.

<sub>*The project owner set a pass mark: in simulation, `find` then `pick` must grasp the object with a **position error of at most 2 cm** (decision 17 in robot_agent's `docs/MAP.md`). The constant is `LIMIT_M = 0.02` in [`tests/test_find_sim.py`](../../tests/test_find_sim.py#L29-L29), and it measures the **centre that `find` reports** against the true scene position.*</sub>

Hai câu hỏi mà tay giả **trả lời được**. Một: `pick` có sửa lỗi của `find` không? **Dự đoán:** không; nếu `find` lệch 2 cm theo y thì điểm đi xuống lệch đúng +0.02 theo y, x và z không đổi.

<sub>*Two questions the fake arm **can answer**. One: does `pick` correct the error of `find`? **Prediction:** no; if `find` is 2 cm off along y, the way-down point moves exactly +0.02 in y, with x and z unchanged.*</sub>

```text
--- find 2 cm off along y
result    : exact (0.68, 0.22, 0.74), 2 cm off (0.68, 0.24, 0.74)
```

Đúng. Hai: lệch 2 cm theo y thì bàn tay đang mở còn lọt không? Hai ngón khép theo trục y, tay mở rộng 107.6 mm. **Dự đoán:** chỗ trống mỗi bên = (107.6 - bề rộng) / 2 mm: khối 33.8, trụ và hộp 60 mm là 23.8, trụ đỏ 28.8, và `tote`/`load` bị từ chối vì rộng hơn tay.

<sub>*Correct. Two: with a 2 cm error along y, does the open hand still fit? The fingers close along y and the open hand is 107.6 mm wide. **Prediction:** room per side = (107.6 - width) / 2 mm: cube 33.8, the 60 mm cylinder and boxes 23.8, red cylinder 28.8, and `tote` / `load` refused because they are wider than the hand.*</sub>

| Vật / Object | Bề rộng / Width (mm) | Chỗ trống mỗi bên / Room per side (mm) |
|---|---|---|
| `pick_cube` | 40.0 | 33.8 |
| `pick_red_cyl_1`, `pick_red_cyl_2` | 50.0 | 28.8 |
| `pick_cylinder`, `pick_block`, `pick_blue_box_1`, `pick_blue_box_2` | 60.0 | 23.8 |
| `pick_tote`, `pick_load` | 400.0, 200.0 | refused (wider than 107.6 mm) |

Vậy với mọi vật kẹp được, 2 cm lệch theo y vẫn còn dư 3.8 mm hoặc hơn. Đây là một phép tính từ dữ liệu, **không phải phép đo trong mô phỏng**: nó chỉ nói rằng 2 cm không làm tay mở trượt khỏi vật theo trục y. Với x và z tôi **chưa tính**.

<sub>*So for every graspable object, a 2 cm error along y still leaves 3.8 mm or more to spare. This is arithmetic from the data, **not a measurement in the simulator**: it only says that 2 cm does not make the open hand miss the object along y. For x and z I **did not compute** anything.*</sub>

Chưa chạy được phép đo thật: bốn test của `test_find_sim.py` đều **bị bỏ qua (skipped)** trên máy này vì thiếu tệp mô hình robot (`sim/scripts/fetch_models.sh` cần mạng). Con số 2 cm của `find` trên mô phỏng, vì thế, **bài này không kiểm lại**; xem `docs/pick_place.md` cho số đo cũ (1.8 mm, 4-11 mm).

<sub>*The real measurement could not be run: all four tests of `test_find_sim.py` are **skipped** on this machine because the robot model files are missing (`sim/scripts/fetch_models.sh` needs the network). So the 2 cm figure of `find` in simulation is **not re-checked by this page**; see `docs/pick_place.md` for the older numbers (1.8 mm, 4-11 mm).*</sub>

🔗 **Mã nguồn / Code:** [`test_find_sim.py`: the 2 cm test](../../tests/test_find_sim.py#L92-L112) ·
[`gripper_max_width_m` and the object sizes](../../aiworker_robot/configs/grasp.json#L7-L28) ·
[measured numbers: `docs/pick_place.md`](../pick_place.md#L140-L155)

## 8. Làm thử: bạn phải thấy / Try it: you should see

Chạy trong thư mục gốc của repo (cần `robot_body` và `robot_agent` cạnh repo; Python của môi trường `sym`).

<sub>*Run in the root folder of the repo (`robot_body` and `robot_agent` must sit next to it; Python of the `sym` environment).*</sub>

### Bạn phải thấy / You should see

```text
PYTHONPATH=.:../robot_body:../robot_agent python -B docs/explain/tools/pick_place_demo.py
...
=== 13 cases, 0 predictions wrong
```

Chạy các test dùng tay giả (đã chạy: 63 test `test_pick*` trong 76 giây, 32 `test_places`, 3 `test_grasp_data`, 20 `test_place_skill`, 2 `test_place_hang`, tất cả OK):

<sub>*Run the tests that use the fake arm (run: 63 `test_pick*` tests in 76 seconds, 32 `test_places`, 3 `test_grasp_data`, 20 `test_place_skill`, 2 `test_place_hang`, all OK):*</sub>

```text
PYTHONPATH=.:../robot_body:../robot_agent python -B -m unittest discover -s tests -p "test_pick*.py"
Ran 63 tests in 76.072s
OK
```

**Bài tập:** đặt khối ở `0.72, 0.12, 0.8` bằng `place(inputs='cube>>0.72,0.12,0.8')` trên tay giả đang cầm (xem `case_place_point` trong demo). **Dự đoán:** x 0.7285, y 0.12, z công cụ 0.81, phía trên 0.91. **Đã chạy:** `(0.7285, 0.12, 0.91, -45.0)`, `(0.7285, 0.12, 0.81, -45.0)`, `(0.7285, 0.12, 0.91, -45.0)`: khớp.

<sub>***Exercise:** put the cube at `0.72, 0.12, 0.8` with `place(inputs='cube>>0.72,0.12,0.8')` on a fake arm that holds it (see `case_place_point` in the demo). **Prediction:** x 0.7285, y 0.12, tool z 0.81, above 0.91. **Run:** `(0.7285, 0.12, 0.91, -45.0)`, `(0.7285, 0.12, 0.81, -45.0)`, `(0.7285, 0.12, 0.91, -45.0)`: it matches.*</sub>

### Nếu không thấy / If you do not see it

1. `ModuleNotFoundError: robot_body` (hoặc `robot_agent`): `PYTHONPATH` thiếu thư mục của chúng; thêm `../robot_body:../robot_agent`.<br><sub>*`ModuleNotFoundError: robot_body` (or `robot_agent`): `PYTHONPATH` lacks their folders; add `../robot_body:../robot_agent`.*</sub>
2. Test chạy rất lâu: nhiều test `pick` chờ thật 4 giây `hold_check_s` (theo cách tôi đọc code; tôi không đo từng test). 76 giây cho 63 test là bình thường.<br><sub>*The tests are slow: many `pick` tests wait the real 4 s of `hold_check_s` (as I read the code; I did not time each test). 76 seconds for 63 tests is normal.*</sub>
3. `test_find_sim` báo `skipped`: thiếu tệp mô hình robot, không phải lỗi. Cần `sim/scripts/fetch_models.sh` (có mạng) trước.<br><sub>*`test_find_sim` says `skipped`: the robot model files are missing, not a bug. `sim/scripts/fetch_models.sh` (needs network) must run first.*</sub>

## 9. Nhìn lại / Looking back

- `pick` là chuỗi: nhìn, về tư thế chuẩn, mở, phía trên, xuống, khép, nhấc, chờ, kiểm.<br><sub>*`pick` is a chain: look, stance, open, above, down, close, lift, wait, check.*</sub>
- Điểm kẹp, độ nghiêng, các khe hở đều là **dữ liệu** trong `grasp.json`, mỗi số ghi `sourced` hoặc `assumed`.<br><sub>*Grasp point, tilts and gaps are **data** in `grasp.json`, each number marked `sourced` or `assumed`.*</sub>
- Lỗi phần cứng thì dừng; chỉ lỗi "không với tới" hay "bị chặn" mới thử góc khác.<br><sub>*A hardware fault stops; only "cannot reach" or "blocked" tries another tilt.*</sub>
- `place` đặt **tâm** vật tại đích; chỗ có tên thì vật đứng trên mặt.<br><sub>*`place` puts the **centre** of the object at the target; a named place means standing on its surface.*</sub>
- 2 cm là điểm đạt của `find`; `pick` tin `find` và không sửa.<br><sub>*2 cm is the pass mark of `find`; `pick` trusts `find` and does not correct it.*</sub>

### Ba câu tự hỏi / Three questions to ask yourself

<details>
<summary>1. Khối nặng 0.6 kg có đỉnh cao 0.05 và khai báo <code>grasp_depth_m</code> 0.015. Vật nằm ở z 0.77. Điểm kẹp và độ cao "phía trên" là bao nhiêu? / The 0.6 kg block has top 0.05 and declares <code>grasp_depth_m</code> 0.015, at z 0.77. What are the grasp point and the "above" height?</summary>

Điểm kẹp = 0.77 + (0.05 - 0.015) = 0.805; phía trên 10 cm = 0.905 (demo: `[0.905, 0.805, 0.905]`).

<sub>*Grasp point = 0.77 + (0.05 - 0.015) = 0.805; 10 cm above = 0.905 (demo: `[0.905, 0.805, 0.905]`).*</sub>
</details>

<details>
<summary>2. Đường xuống trả <code>hw_fault</code> ở 0 độ. <code>pick</code> có thử 30 độ không? Còn nếu mã là <code>unreachable</code>? / The way down answers <code>hw_fault</code> at 0 degrees. Does <code>pick</code> try 30? And if the code is <code>unreachable</code>?</summary>

Không với `hw_fault`: nó không nằm trong ba mã cho đi tiếp, nên `pick` dừng, không ra thêm lệnh. Với `unreachable` thì có: quay lại phía trên rồi thử 30 độ.

<sub>*Not for `hw_fault`: it is not one of the three codes that allow going on, so `pick` stops with no further command. For `unreachable` yes: it goes back above and tries 30.*</sub>
</details>

<details>
<summary>3. <code>find</code> lệch 2 cm theo y. Tay mở 107.6 mm có còn bao được khối 60 mm không, và <code>pick</code> có sửa lỗi đó không? / <code>find</code> is 2 cm off along y. Does the 107.6 mm open hand still enclose a 60 mm block, and does <code>pick</code> correct the error?</summary>

Còn: chỗ trống mỗi bên là 23.8 mm, lớn hơn 20 mm (chỉ theo trục y, từ phép tính). `pick` không sửa: điểm xuống lệch đúng 0.02 (demo `find 2 cm off along y`).

<sub>*It still fits: room per side is 23.8 mm, more than 20 mm (along y only, from arithmetic). `pick` does not correct it: the way-down point moves by exactly 0.02 (demo `find 2 cm off along y`).*</sub>
</details>

## Chỗ thực tế không khớp ý tưởng / Where reality does not match the idea

- **Tay không báo khớp nào = "đã đúng tư thế".** `_in_pose` chỉ so các khớp **có trong** trạng thái; thiếu khớp thì `all()` trên danh sách rỗng là đúng. Trạng thái chỉ có thân nâng cho kế hoạch không có `movej`. Trên robot thật trạng thái đầy đủ nên ít khi gặp, nhưng code **không từ chối** trạng thái thiếu. Tôi không sửa code, chỉ ghi lại.<br><sub>*An arm that reports no joint counts as "already in pose". `_in_pose` compares only the joints **present** in the state; with none, `all()` over an empty list is true. A state with only the lift yields a plan with no `movej`. On a real robot the state is complete so it is rarely met, but the code **does not refuse** an incomplete state. I did not change code, only recorded it.*</sub>
- **Hai số "2 cm" khác nhau.** Điểm đạt 2 cm là sai số vị trí của `find`; còn `docs/pick_place.md` cũng nói "kẹp ở vật thấp làm tay nâng khoảng 2 cm" (hiệu ứng khi khép ngón). Chúng không liên quan nhau.<br><sub>*Two different "2 cm" figures. The 2 cm pass mark is the position error of `find`; `docs/pick_place.md` also says "closing on a low object lifts the hand about 2 cm" (an effect of closing the fingers). They are unrelated.*</sub>
- **Bảng đo trong `docs/pick_place.md` cũ hơn code.** Bảng ghi khối nặng "không kẹp được", trong khi đoạn "Why the 0.6 kg block..." ngay dưới nói đã sửa (11/11 lần nhấc được). Tài liệu tự nói bảng cũ; tôi chưa đo lại.<br><sub>*The measured table in `docs/pick_place.md` is older than the code. It says the 0.6 kg block is "not picked", while the section "Why the 0.6 kg block..." just above says it is fixed (11 of 11 lifted). The doc itself says the table is older; I did not re-measure.*</sub>
- **Tay giả không có mã lỗi thật.** Lỗi do tôi bơm vào không mang mã, nên chúng đi qua cổng `""` (được đi tiếp); `hw_fault` tôi chèn bằng tay. Mã lỗi của robot thật không được thử ở đây.<br><sub>*The fake arm has no real error codes. Errors I injected carry no code, so they pass through the `""` gate (may go on); I added `hw_fault` by hand. Real robot error codes were not tried here.*</sub>

## Chưa kiểm tra / Not checked

- Cả bốn test `test_find_sim.py` (vị trí 2 cm và `find` rồi `pick` trong vật lý) **bị bỏ qua**; không có tệp mô hình. Số đo 1.8 mm, 4-11 mm trong `docs/pick_place.md` **chưa chạy lại**.<br><sub>*All four tests of `test_find_sim.py` (the 2 cm position and `find` then `pick` in physics) were **skipped**; no model files. The 1.8 mm and 4-11 mm figures in `docs/pick_place.md` were **not re-run**.*</sub>
- Vật lý thật của việc kẹp (trượt, 0.6 kg), robot thật, bộ phát hiện (detector) thật: **không** chạy.<br><sub>*Real grasping physics (slipping, 0.6 kg), the real robot, the real detector: **not** run.*</sub>
- Chỉ có chỗ trống theo trục y được tính; x và z, và hướng nghiêng, chưa tính.<br><sub>*Only the room along y was computed; x, z and the tilt direction were not.*</sub>
- Newcomer read (người mới đọc thử): chưa làm.<br><sub>*Newcomer read: not done.*</sub>

## Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Nội dung / What |
|---|---|---|
| [`skills/pick.py`](../../aiworker_robot/skills/pick.py#L1-L417) | 1-417 | pick, place, grasp_succeed |
| [`skills/_grasp.py`](../../aiworker_robot/skills/_grasp.py#L1-L112) | 1-112 | grasp geometry, holds, place inputs |
| [`skills/_places.py`](../../aiworker_robot/skills/_places.py#L1-L70) | 1-70 | named places (ENV) |
| [`skills/_stance.py`](../../aiworker_robot/skills/_stance.py#L1-L31) | 1-31 | stance plan |
| [`configs/grasp.json`](../../aiworker_robot/configs/grasp.json#L1-L28) | 1-28 | grasp facts, sourced / assumed |
| [`docs/pick_place.md`](../pick_place.md#L1-L166) | 1-166 | the reference page |
| [`tests/fake_arm.py`](../../tests/fake_arm.py#L1-L80) | 1-80 | the fake arm |
| [`tools/pick_place_demo.py`](tools/pick_place_demo.py) | whole file | the real run of this page |
| [`tools/diagrams_pick_place.py`](tools/diagrams_pick_place.py) | whole file | the figure |
