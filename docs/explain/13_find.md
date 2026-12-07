# `find`: tìm vật bằng camera mà không tin nhãn của bộ nhận dạng

# `find`: locating an object with the camera without trusting the detector's label

Bài này dạy bạn **chạy và đọc** một lần `find` trên đường vision, với **bộ nhận dạng giả (fake detector)** và ảnh độ sâu tự dựng. Bạn sẽ thấy vì sao một khung có nhãn "red cube" vẫn có thể bị từ chối.

<sub>*This page teaches you to **run and read** one vision `find`, with a **fake detector** and made-up depth pictures. You will see why a box labelled "red cube" can still be refused.*</sub>

Mọi kết quả trong bài là **chạy thật** của [`tools/find_demo.py`](tools/find_demo.py) (Python của repo, `unittest` giả, không robot, không máy chủ, không mạng). Chưa chạy: bộ nhận dạng thật, camera thật, đầu robot thật (xem phần "Chưa kiểm").

<sub>*Every result in this page is a **real run** of [`tools/find_demo.py`](tools/find_demo.py) (the repo's Python, fakes only, no robot, no server, no network). Not run: the real detector, a real camera, a real head (see "Not checked").*</sub>

## Trước khi bắt đầu: ba từ cần biết / Before you start: three words

- **Bộ nhận dạng (detector):** một thẻ AI (AI card) tên `detector`. Nó nhận ảnh và chữ ("red cube.") rồi trả về các **khung (box)** kèm điểm tin cậy (score).<br><sub>*Detector: an AI card named `detector`. It takes a picture and words ("red cube.") and returns **boxes** with a confidence score.*</sub>
- **Khung (box):** hình chữ nhật trên ảnh quanh thứ mà bộ nhận dạng nghĩ là vật được hỏi. Nó chỉ là **gợi ý**, chưa phải bằng chứng.<br><sub>*Box: a rectangle on the picture around what the detector thinks is the asked object. It is a **hint**, not proof.*</sub>
- **Mặt trên (top):** mặt phẳng phía trên của vật mà camera nhìn từ trên xuống thấy trọn. `find` đo vật qua mặt này.<br><sub>*Top: the flat upper face of the object that a camera looking down sees whole. `find` measures the object through it.*</sub>

## 1. Vấn đề: một nhãn không chứng minh gì / The problem: a label proves nothing

Bộ nhận dạng đặt khung lên thứ **giống nhất** với chữ được hỏi. Hỏi "red cube" khi trên bàn chỉ có hình trụ xanh, nó vẫn có thể đặt một khung lên hình trụ. Nếu robot tin nhãn, nó sẽ đưa tay tới hình trụ.

<sub>*The detector puts a box on whatever looks **nearest** to the words asked. Ask for a "red cube" when the table has only a blue cylinder and it may still box the cylinder. If the robot trusted the label, the arm would reach for the cylinder.*</sub>

Vì vậy `find` coi khung là gợi ý và **kiểm lại** bằng sự thật của robot: kích thước, chiều cao, hình dạng và màu của vật, đã khai báo sẵn. Chuỗi kiểm có năm bước:

<sub>*So `find` treats a box as a hint and **checks** it against the robot's own facts: size, height, shape and colour of the object, declared in advance. The chain has five steps:*</sub>

![The five steps of a vision find: look down, ask once, same thing, depth fits, colour fits](img/en/13_find_gates.svg)

Một vật chỉ được báo là "tìm thấy" khi qua hết các bước. Không qua thì `find` nói **không thấy** và kèm lý do. Không bao giờ nó "đoán" hay lấy sự thật từ mô phỏng khi robot đang chạy.

<sub>*An object is reported "found" only when it passes every step. If not, `find` says **not found** with a reason. It never guesses and never takes the simulator's truth while a robot runs.*</sub>

🔗 **Mã nguồn / Code:** [`find`, the skill that never raises](../../aiworker_robot/skills/find.py#L85-L96) ·
[`_find`, choose vision or truth](../../aiworker_robot/skills/find.py#L63-L71) ·
[`look`, the five steps in order](../../aiworker_robot/skills/_vision.py#L88-L111)

## 2. Thẻ `detector` và các ngưỡng của `FIND_CONFIGS` / The `detector` card and the `FIND_CONFIGS` thresholds

Robot đang chạy chỉ tìm bằng thẻ `detector`. Không có thẻ thì `find` trả mã `unsupported` và dừng; nó **không** quay về sự thật của mô phỏng. Phần khai báo máy chủ, mô hình của thẻ nằm ở bài về thẻ AI (kcare); ở đây chỉ nói về **ngưỡng**.

<sub>*A running robot finds only through the `detector` card. With no card `find` answers code `unsupported` and stops; it does **not** fall back to the simulator's truth. How the card's server and model are declared belongs to the AI-card page (kcare); here we only talk about the **thresholds**.*</sub>

`FIND_CONFIGS` có năm mục. Hai ngưỡng bắt buộc, ba mục còn lại tùy chọn (thiếu mục nào thì bước đó **không làm gì**):

<sub>*`FIND_CONFIGS` has five entries. Two thresholds are required; the other three are optional (leave one out and that step **does nothing**):*</sub>

| Mục / Entry | Giá trị / Value | Ý nghĩa / Meaning |
|---|---|---|
| `box_threshold` | 0.25 | Khung điểm thấp hơn bị bỏ.<br><sub>*A box scoring lower is dropped.*</sub> |
| `text_threshold` | 0.2 | Ngưỡng thứ hai của bộ nhận dạng, gửi theo yêu cầu.<br><sub>*The detector's second floor, sent with the request.*</sub> |
| `trials` | 2 | Số ảnh tối đa cho tên chưa tìm thấy (1 đến 5).<br><sub>*Pictures at most for names not yet found (1 to 5).*</sub> |
| `look_head_ry` | 35 | Độ cúi đầu trước khi nhìn.<br><sub>*Head pitch before looking.*</sub> |
| `colour_hues_deg` | `red`, `yellow`, `blue` | Dải sắc độ (hue) cho bước màu.<br><sub>*Hue ranges for the colour step.*</sub> |

Ngưỡng nằm ngoài [0, 1] hoặc không phải số thì `find` trả `software` kèm tên mục lỗi, trước khi hỏi bộ nhận dạng. Số liệu ở trên là bản trong repo, đo bằng grounded-sam **chỉ trong mô phỏng MuJoCo** (nhãn `assumed` trong file khai báo).

<sub>*A threshold outside [0, 1] or not a number makes `find` answer `software` with the name of the bad entry, before the detector is asked. The numbers above are the repo's, measured with grounded-sam **in the MuJoCo simulation only** (labelled `assumed` in the declaration file).*</sub>

🔗 **Mã nguồn / Code:** [`FIND_CONFIGS` values](../../aiworker_robot/configs/tasks.py#L59-L68) ·
[`_settings`, the checked copy](../../aiworker_robot/skills/_vision.py#L140-L160) ·
[`declared_detector`, the card or an error](../../aiworker_robot/skills/_vision.py#L57-L71)

## 3. Nhìn xuống và hỏi một lần / Look down and ask once

Với camera đầu (`head_cam`), `find` trước tiên cúi **chỉ đầu** xuống `look_head_ry` độ (tay và thân nâng không cử động). Rồi nó chụp một ảnh RGB-D (màu và độ sâu).

<sub>*With the head camera (`head_cam`), `find` first tilts **only the head** down by `look_head_ry` degrees (arms and lift never move). Then it takes one RGB-D picture (colour plus depth).*</sub>

Điểm quan trọng: dù bạn chỉ hỏi `cube`, nó hỏi bộ nhận dạng **mọi tên đã biết trong một yêu cầu**: `red cube. blue cylinder. yellow block. red cylinder. blue box.` Các tên **cạnh tranh** nhau: một hình trụ đỏ có thể được chấm điểm cao hơn khi mang nhãn "red cube", và bước sau sẽ phân xử.

<sub>*Important: even if you ask only for `cube`, it asks the detector for **every known name in one request**: `red cube. blue cylinder. yellow block. red cylinder. blue box.` The names **compete**: a red cylinder may score higher under the label "red cube", and the later steps settle it.*</sub>

Tên bạn gõ phải có trong bảng tên của robot; tên lạ bị từ chối ngay (`unsupported`), không đoán. Ảnh mới được chụp lại cho tên chưa thấy, tối đa `trials` lần.

<sub>*The name you type must be in the robot's name table; an unknown name is refused at once (`unsupported`), never guessed. A fresh picture is taken again for names not yet found, up to `trials` times.*</sub>

🔗 **Mã nguồn / Code:** [`tilt_head`](../../aiworker_robot/skills/_vision.py#L114-L121) ·
[`known`, the name table check](../../aiworker_robot/skills/_vision.py#L124-L137) ·
[`_seen`, one request for all names](../../aiworker_robot/skills/_vision.py#L175-L189) ·
[the five names](../../aiworker_robot/configs/sage_namemap.py#L23-L29)

## 4. Cùng một vật không? Điểm số và gộp khung / Same thing? Score and merging boxes

Bộ nhận dạng có thể đặt nhiều khung lên **cùng một vật** với các nhãn khác nhau. `find` làm ba việc nhỏ. Bỏ khung điểm dưới `box_threshold`. Gán nhãn về đúng một tên đã hỏi (nhãn trùng, hoặc tên dài nhất chứa nó). Gộp các khung chồng nhau từ một nửa trở lên (IoU 0.5) thành **một vật**.

<sub>*The detector may put several boxes on the **same object** under different labels. `find` does three small things. It drops boxes scoring below `box_threshold`. It maps a label to one asked name (the same label, or the longest name that contains it). It merges boxes that overlap by half or more (IoU 0.5) into **one thing**.*</sub>

Mỗi vật sau đó có thể mang nhiều tên ứng viên. Chỉ các tên **khớp với sự thật đã khai báo** mới ở lại; trong số đó, tên có điểm cao nhất thắng. Một tên thua thì không "giành" vật của tên khác.

<sub>*Each thing may then carry several candidate names. Only names that **fit the declared facts** stay; of those, the best label score wins. A losing name does not "steal" another name's thing.*</sub>

🔗 **Mã nguồn / Code:** [`label_owner`](../../aiworker_robot/skills/_identify.py#L13-L19) ·
[`things`, floor and merge](../../aiworker_robot/skills/_identify.py#L31-L45) ·
[`identify`, who wins](../../aiworker_robot/skills/_identify.py#L59-L74)

## 5. Độ sâu: vật có đúng kích thước, chiều cao, hình dạng không / Depth: does it have the right size, height and shape

Với mỗi khung, `find` lấy các điểm độ sâu bên trong, tìm **mặt trên**, rồi so với sự thật khai báo trong [`grasp.json`](../../aiworker_robot/configs/grasp.json#L17-L18): `width_m`, `top_m`, `bottom_m`, `shape`. Tâm vật = giữa mặt trên cho x và y; z = độ cao mặt trên trừ `top_m`.

<sub>*For each box, `find` takes the depth points inside, finds the **top**, and compares it with the facts declared in [`grasp.json`](../../aiworker_robot/configs/grasp.json#L17-L18): `width_m`, `top_m`, `bottom_m`, `shape`. The centre is the middle of the top for x and y; z is the top's height minus `top_m`.*</sub>

Bốn kiểm tra, mỗi cái ném `NotSeen` với lý do bằng chữ:

<sub>*Four checks; each raises `NotSeen` with a reason in words:*</sub>

| Kiểm tra / Check | Dung sai / Tolerance | Ví dụ lý do / Example reason |
|---|---|---|
| Mặt trên không tràn ra ngoài khung<br><sub>*The top does not go on outside the box*</sub> | 0.012 m | "the top surface goes on outside the box"<br><sub>*(the code's own words)*</sub> |
| Bề rộng mặt trên đúng khai báo<br><sub>*Width of the top matches*</sub> | 0.012 m | "hidden, cut off or not this object" |
| Chiều cao so với mặt bàn quanh vật<br><sub>*Height above the surface around it*</sub> | 0.008 m | "it stands 0.080 m high, the object is 0.040 m" |
| Tròn hay vuông (độ lấp đầy vòng tròn)<br><sub>*Round or square (how much of its circle it fills)*</sub> | 0.9 | "the top is box, the object is round" |

Điều kiện: vật được **giả định đứng thẳng**, giống lúc sinh ra trong cảnh. Hàm này chỉ dùng thư viện chuẩn, nên test được không cần robot.

<sub>*Condition: the object is **assumed upright**, as spawned in the scene. The module uses only the standard library, so it is testable without a robot.*</sub>

🔗 **Mã nguồn / Code:** [`seen_top`, the whole check](../../aiworker_robot/skills/_locate3d.py#L41-L57) ·
[the tolerances](../../aiworker_robot/skills/_locate3d.py#L15-L27) ·
[`_check_height`](../../aiworker_robot/skills/_locate3d.py#L145-L149) ·
[`_check_shape`](../../aiworker_robot/skills/_locate3d.py#L169-L177)

## 6. Màu: mặt trên có đúng màu khai báo không / Colour: is the top the declared colour

Vật có thể đúng kích thước mà sai màu (một khối xanh cỡ khối đỏ). Bước cuối đếm **bao nhiêu phần trăm điểm ảnh của mặt trên** có sắc độ trong dải của màu khai báo. Phải đạt ít nhất **60 %** (`MIN_SHARE`), và điểm ảnh phải đủ đậm màu (độ bão hòa từ 0.35). Dải đỏ `[340, 15]` đi vòng qua 0 độ.

<sub>*An object can have the right size and the wrong colour (a blue block the size of the red one). The last step counts **what share of the top's pixels** has a hue inside the declared colour's range. It must reach at least **60 %** (`MIN_SHARE`), and a pixel must be saturated enough (0.35 or more). The red range `[340, 15]` wraps through 0 degrees.*</sub>

Màu của từng vật là dữ liệu: `colour` trong `grasp.json`, dải sắc độ trong `FIND_CONFIGS`. Màu không có dải (ví dụ `cardboard`) thì **không được kiểm**.

<sub>*Each object's colour is data: `colour` in `grasp.json`, the hue ranges in `FIND_CONFIGS`. A colour with no range (for example `cardboard`) is **not checked**.*</sub>

🔗 **Mã nguồn / Code:** [`share_of`](../../aiworker_robot/skills/_colour.py#L18-L28) ·
[`_fit`, where the colour is used](../../aiworker_robot/skills/_identify.py#L48-L56) ·
[the constants](../../aiworker_robot/skills/_colour.py#L4-L5)

## 7. Chạy thật với bộ nhận dạng giả / The real run with the fake detector

Bộ nhận dạng giả của test ([`fake_detector.py`](../../tests/fake_detector.py#L32-L57)) trả đúng khung ta bảo nó trả. Nó đóng giả `robot_agent` trong `sys.modules` nên không cần máy chủ. Ảnh độ sâu là cảnh tự dựng: bàn gỗ ở z = 0.72 m, camera nhìn thẳng xuống từ 1.5 m.

<sub>*The test's fake detector ([`fake_detector.py`](../../tests/fake_detector.py#L32-L57)) returns exactly the boxes we tell it to. It stands in for `robot_agent` in `sys.modules`, so no server is needed. The depth pictures are made-up scenes: a wooden table at z = 0.72 m, the camera looking straight down from 1.5 m.*</sub>

**Dự đoán trước khi chạy (viết từ khi đọc code):** (1) khung đúng trên khối đỏ: tìm thấy ở `[0.455, 0.14, 0.74]` (z = mặt trên 0.76 trừ `top_m` 0.02); (2) khối cùng cỡ nhưng sơn xanh: bị từ chối vì màu; (3) hình trụ cao 8 cm bị gắn nhãn "red cube": bị từ chối vì chiều cao ("0.080 m, object 0.040 m"); (4) điểm 0.2 dưới ngưỡng 0.25: không thấy, không lý do.

<sub>***Prediction before the run (written from reading the code):** (1) a correct box on the red cube: found at `[0.455, 0.14, 0.74]` (z = top 0.76 minus `top_m` 0.02); (2) a same-size cube painted blue: refused by colour; (3) an 8 cm cylinder labelled "red cube": refused by height ("0.080 m, object 0.040 m"); (4) score 0.2 under the 0.25 floor: not found, no reason.*</sub>

Kết quả (lệnh: `PYTHONPATH=.:<thư mục robot_body> python docs/explain/tools/find_demo.py`, `trials` = 2):

<sub>*Result (command: `PYTHONPATH=.:<folder of robot_body> python docs/explain/tools/find_demo.py`, `trials` = 2):*</sub>

| Ca / Case | Số lần hỏi / Requests | Kết quả / Result |
|---|---|---|
| 1. khung đúng trên khối đỏ<br><sub>*correct box on the red cube*</sub> | 1 | `isdone=True`, `cube at 0.455, 0.140, 0.740 (score 0.90)` |
| 2. khối sơn xanh, nhãn "red cube"<br><sub>*blue-painted cube, label "red cube"*</sub> | 2 | `absent`: `only 0 % of its top is red` |
| 3. hình trụ xanh cao 8 cm, nhãn "red cube"<br><sub>*8 cm blue cylinder, label "red cube"*</sub> | 2 | `absent`: `it stands 0.080 m high, the object is 0.040 m` |
| 4. điểm 0.2 < 0.25<br><sub>*score 0.2 < 0.25*</sub> | 2 | `absent`: `cube not found` |
| 5. không có khung nào<br><sub>*no box at all*</sub> | 2 | `absent`: `cube not found` |
| 6. ba vật, ba tên<br><sub>*three things, three names*</sub> | 1 | cube, cylinder, block đều thấy, điểm 0.60 / 0.50 / 0.40 |
| 7. không có thẻ `detector`<br><sub>*no `detector` card*</sub> | 0 | `unsupported`: `the AI card 'detector' is not configured` |
| 8. `box_threshold` bị thiếu<br><sub>*`box_threshold` missing*</sub> | 0 | `software`: `FIND_CONFIGS box_threshold must be a finite number, got None` |

Phần màu riêng (ca 9): trên khối xanh, tỉ lệ điểm ảnh **xanh = 0.95**, đỏ 0.00, vàng 0.00 (mẫu 1849 điểm ảnh, lấy cả khung nên có lẫn vài điểm bàn).

<sub>*The colour step alone (case 9): on the blue cube, the share of **blue = 0.95**, red 0.00, yellow 0.00 (a sample of 1849 pixels, taken from the whole box so a few table pixels are mixed in).*</sub>

**Dự đoán đúng ở kết quả, sai ở một chỗ:** tôi không dự đoán số lần hỏi. Các ca thất bại hỏi **hai lần** vì `trials` = 2: một khung bị từ chối không làm `find` dừng sớm, nó chụp ảnh mới cho tên chưa thấy. (Trong demo cả hai lần dùng cùng một ảnh giả.) Lần chạy đầu của ca 9 cũng cho 0 điểm ảnh: lỗi của **demo** (tôi chọn nhầm vùng ảnh), đã sửa; code của repo không sai.

<sub>***The predictions were right on the results, wrong in one place:** I did not predict the number of requests. The failing cases ask **twice** because `trials` = 2: a refused box does not stop `find` early, it takes a new picture for names not yet found. (In the demo both pictures are the same made-up picture.) The first run of case 9 also gave 0 pixels: a bug in the **demo** (I picked the wrong picture area), fixed; the repo's code was fine.*</sub>

Các test của repo giữ cùng luật: `python -B -m unittest tests.test_find_vision tests.test_find_identity tests.test_locate3d` chạy 57 test, tất cả đạt (cùng bản repo này, ~12 giây).

<sub>*The repo's tests keep the same rules: `python -B -m unittest tests.test_find_vision tests.test_find_identity tests.test_locate3d` ran 57 tests, all passed (same repo version, about 12 seconds).*</sub>

🔗 **Mã nguồn / Code:** [`tools/find_demo.py`](tools/find_demo.py#L35-L63) ·
[`FakeDetector`](../../tests/fake_detector.py#L32-L57) ·
[the false-positive tests](../../tests/test_find_identity.py#L84-L109) ·
[the competition tests](../../tests/test_find_identity.py#L111-L140)

## 8. Bạn phải thấy / You should see

Từ thư mục gốc của repo (cần `robot_body` import được):

<sub>*From the repo root (`robot_body` must be importable):*</sub>

```
PYTHONPATH=.:<folder of robot_body> python docs/explain/tools/find_demo.py
```

Dòng đầu: `FIND_CONFIGS thresholds: box 0.25, text 0.2, trials 2`. Ca 1: `isdone=True`, `cube at 0.455, 0.140, 0.740 (score 0.90)`. Ca 2: `cube not found: only 0 % of its top is red`. Ca 7: `code=unsupported`.

<sub>*First line: `FIND_CONFIGS thresholds: box 0.25, text 0.2, trials 2`. Case 1: `isdone=True`, `cube at 0.455, 0.140, 0.740 (score 0.90)`. Case 2: `cube not found: only 0 % of its top is red`. Case 7: `code=unsupported`.*</sub>

**Bài tập nhỏ:** chạy lại với ngưỡng cao hơn điểm khung (0.9), ví dụ `python docs/explain/tools/find_demo.py 0.95`. Dự đoán: ca 1 sẽ không thấy. Kết quả thật: `asked the detector 2 time(s); isdone=False code=absent`, `cube not found`.

<sub>***Small exercise:** run again with a threshold above the box's score (0.9), for example `python docs/explain/tools/find_demo.py 0.95`. Prediction: case 1 will not be found. Real result: `asked the detector 2 time(s); isdone=False code=absent`, `cube not found`.*</sub>

## 9. Nếu không thấy / If you do not see it

1. `ModuleNotFoundError: robot_body` → thêm thư mục chứa gói `robot_body` vào `PYTHONPATH` (xem `ROBOT_BODY_DIR` trong `Makefile`).<br><sub>*`ModuleNotFoundError: robot_body` → add the folder that holds the `robot_body` package to `PYTHONPATH` (see `ROBOT_BODY_DIR` in the `Makefile`).*</sub>
2. `ModuleNotFoundError: offline_guard` hoặc `fake_arm` → chạy từ **thư mục gốc repo**; demo tự thêm `tests/` vào đường dẫn dựa theo vị trí của nó.<br><sub>*`ModuleNotFoundError: offline_guard` or `fake_arm` → run from the **repo root**; the demo adds `tests/` to the path from its own location.*</sub>
3. Ca 1 báo `not found` thay vì tìm thấy → bạn đã sửa `FIND_CONFIGS` hoặc `grasp.json`; ca 1 cần `box_threshold` ≤ 0.9 và màu `red` có trong `colour_hues_deg`.<br><sub>*Case 1 says `not found` instead of found → you changed `FIND_CONFIGS` or `grasp.json`; case 1 needs `box_threshold` ≤ 0.9 and `red` present in `colour_hues_deg`.*</sub>

🔗 **Mã nguồn / Code:** [the `make test` command](../../Makefile#L76-L78) ·
[`offline_guard`, why nothing reaches a service](../../tests/offline_guard.py#L1-L14)

## 10. Chỗ thực tế không khớp ý tưởng / Where reality does not match the idea

- **Thiếu dải màu thì màu im lặng không được kiểm.** `colour_hues_deg` thiếu hoặc rỗng thì `find` vẫn trả "tìm thấy" mà không báo gì về màu. Đó là thiết kế ("không có dữ liệu thì tính năng không làm gì") nhưng làm mất một lớp bảo vệ mà không ai thấy.<br><sub>*With no hue ranges the colour is silently not checked. If `colour_hues_deg` is missing or empty, `find` still answers "found" and says nothing about colour. That is by design ("no data = the feature does nothing") but a safety layer disappears unseen.*</sub>
- **Chỉ năm tên tìm được dù có chín vật.** Bảng tên chỉ có 5 mục; `grasp.json` có 9 vật. `red cylinder` luôn ra `pick_red_cyl_1`, `blue box` luôn ra `pick_blue_box_1`; `pick_red_cyl_2`, `pick_blue_box_2`, `pick_tote`, `pick_load` không thể được `find` bằng camera theo tên.<br><sub>*Only five names can be found though nine objects are declared. The name table has 5 entries; `grasp.json` has 9 objects. `red cylinder` always means `pick_red_cyl_1`, `blue box` always `pick_blue_box_1`; the other four cannot be found by name with the camera.*</sub>
- **Lý do không thấy không đồng đều.** Ca 2 và 3 nói lý do (màu, chiều cao) nhưng ca 4 (điểm dưới ngưỡng) và ca 5 (không khung) chỉ nói "not found". Người dùng không phân biệt được "bộ nhận dạng không thấy" với "điểm quá thấp".<br><sub>*The reason for "not found" is uneven. Cases 2 and 3 give a reason (colour, height) but case 4 (score under the floor) and case 5 (no box) both say only "not found". A user cannot tell "the detector saw nothing" from "the score was too low".*</sub>
- **Khung bị từ chối vẫn tốn ảnh thứ hai.** Một khung sai màu hoặc sai chiều cao không dừng vòng `trials`; với thật, mỗi ảnh là một lần gọi máy chủ.<br><sub>*A refused box still costs a second picture. A wrong-colour or wrong-height box does not stop the `trials` loop; on a real robot each picture is a server call.*</sub>
- **Ngưỡng đo trong mô phỏng.** Các ngưỡng 0.25 / 0.2 và dải sắc độ là `assumed`, đo bằng grounded-sam trong MuJoCo; chưa có đo trên robot thật.<br><sub>*Thresholds were measured in simulation. The 0.25 / 0.2 thresholds and the hue ranges are `assumed`, measured with grounded-sam in MuJoCo; nothing measured on a real robot yet.*</sub>

## 11. Chưa kiểm / Not checked

- Bộ nhận dạng thật (visionserve, grounded-sam), JPEG thật: demo đặt sẵn điểm ảnh RGB, nên đoạn giải mã bằng Pillow **chưa chạy**.<br><sub>*The real detector (visionserve, grounded-sam) and a real JPEG: the demo pre-sets the RGB pixels, so the Pillow decode path was **not run**.*</sub>
- Camera và đầu robot thật; `tilt_head` bị thay bằng hàm rỗng trong demo.<br><sub>*A real camera and head; `tilt_head` is replaced by an empty function in the demo.*</sub>
- Đường `find` bằng sự thật mô phỏng (không có robot chạy) và chuyện nhiều khung chồng nhau của cùng một vật: có trong test, chưa chạy trong demo.<br><sub>*The simulator-truth `find` path (no robot running) and several overlapping boxes on one object: covered by tests, not run in the demo.*</sub>
- Bài đọc thử của người mới: chưa làm (newcomer read not done).<br><sub>*Newcomer read: not done.*</sub>

## 12. Nhìn lại / Looking back

- Khung của bộ nhận dạng là **gợi ý**; `find` kiểm lại bằng kích thước, chiều cao, hình dạng, màu đã khai báo.<br><sub>*A detector box is a **hint**; `find` checks it against the declared size, height, shape and colour.*</sub>
- Một yêu cầu cho mọi tên đã biết, để các tên cạnh tranh; tên khớp sự thật và có điểm cao nhất thắng.<br><sub>*One request for every known name so the names compete; the name that fits the facts with the best score wins.*</sub>
- Không có thẻ `detector` hoặc ngưỡng hỏng: lỗi rõ ràng, không bao giờ lấy sự thật mô phỏng khi robot chạy.<br><sub>*No `detector` card or a bad threshold: a clear error, never the simulator's truth while a robot runs.*</sub>

<details>
<summary>Câu hỏi tự kiểm tra / Ask-yourself questions</summary>

1. Detector đặt khung điểm 0.9 lên một khối xanh bằng cỡ khối đỏ, nhãn "red cube". `find` trả gì và bước nào từ chối?<br><sub>*The detector puts a 0.9 box labelled "red cube" on a blue block of the red cube's size. What does `find` answer and which step refuses?*</sub>
2. Bạn muốn `find` chỉ nhận khung điểm từ 0.5 trở lên. Sửa mục nào, và điều gì xảy ra nếu bạn gõ `1.5`?<br><sub>*You want `find` to accept only boxes scoring 0.5 or more. Which entry do you change, and what happens if you type `1.5`?*</sub>
3. Vì sao `find` hỏi mọi tên trong một yêu cầu thay vì chỉ tên bạn gõ?<br><sub>*Why does `find` ask for every name in one request instead of only the name you typed?*</sub>

**Đáp án / Answers**

1. Mã `absent`, lý do `cube not found: only 0 % of its top is red`. Bước 5 (màu) từ chối; kích thước và chiều cao qua được (ca 2).<br><sub>*Code `absent`, reason `cube not found: only 0 % of its top is red`. Step 5 (colour) refuses; size and height pass (case 2).*</sub>
2. Sửa `box_threshold` trong `FIND_CONFIGS`. Gõ `1.5` thì `find` trả `software`: `FIND_CONFIGS box_threshold must be from 0 to 1, got 1.5`, và không hỏi bộ nhận dạng (kiểm bởi test `test_bad_thresholds_are_an_error`; ca 8 của demo cho thấy trường hợp thiếu giá trị).<br><sub>*Change `box_threshold` in `FIND_CONFIGS`. Typing `1.5` makes `find` answer `software`: `FIND_CONFIGS box_threshold must be from 0 to 1, got 1.5`, and the detector is not asked (checked by the test `test_bad_thresholds_are_an_error`; demo case 8 shows the missing-value case).*</sub>
3. Để các tên cạnh tranh: một vật được hỏi dưới nhãn sai vẫn có thể nhận nhãn đúng với điểm khác, và bước chọn sẽ gán vật cho tên khớp sự thật tốt nhất, nên nhãn sai điểm cao không che mất vật thật.<br><sub>*So the names compete: an object asked under a wrong label can still get the right label with another score, and the choosing step gives the object to the name that fits the facts best, so a wrong label with a high score does not hide the real object.*</sub>

</details>

## Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Nội dung / What |
|---|---|---|
| [`skills/find.py`](../../aiworker_robot/skills/find.py#L1-L96) | 96 | Kỹ năng `find`, đường sự thật cho script<br><sub>*the `find` skill, the truth path for scripts*</sub> |
| [`skills/_vision.py`](../../aiworker_robot/skills/_vision.py#L1-L211) | 211 | Thẻ, ngưỡng, ảnh, vòng `look`<br><sub>*card, thresholds, picture, the `look` loop*</sub> |
| [`skills/_identify.py`](../../aiworker_robot/skills/_identify.py#L1-L74) | 74 | Gộp khung, chọn tên thắng<br><sub>*merge boxes, pick the winning name*</sub> |
| [`skills/_locate3d.py`](../../aiworker_robot/skills/_locate3d.py#L1-L177) | 177 | Tâm vật từ độ sâu, bốn kiểm tra<br><sub>*object centre from depth, four checks*</sub> |
| [`skills/_colour.py`](../../aiworker_robot/skills/_colour.py#L1-L28) | 28 | Tỉ lệ màu của mặt trên<br><sub>*colour share of the top*</sub> |
| [`tests/fake_detector.py`](../../tests/fake_detector.py#L1-L88) | 88 | Bộ nhận dạng giả<br><sub>*the fake detector*</sub> |
| [`tools/find_demo.py`](tools/find_demo.py) | 9 ca / cases | Bài chạy thật của trang này<br><sub>*the real run of this page*</sub> |
