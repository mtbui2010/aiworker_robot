# Cấu hình chung, cấu hình riêng từng nơi và thẻ AI của AI Worker

# Common and site config, and the AI cards of the AI Worker

Trang 20 của phần thực hành. Sau trang này bạn tự dựng được một "nơi" (site) thứ hai cho robot, đổi **một** số của nó mà không chép cả cấu hình, và biết robot lấy máy chủ AI ở đâu.

<sub>*Page 20 of the practice part. After it you can set up a second "site" for the robot, change **one** number there without copying the whole config, and you know where the robot gets its AI servers.*</sub>

Mọi kết quả dưới đây là **chạy thật** bằng [`tools/config_cards_demo.py`](tools/config_cards_demo.py), trong một thư mục tạm. Không robot, không docker, không mạng, không máy chủ mô hình. Mỗi ca có **dự đoán viết trước**; ca nào dự đoán sai thì trang nói rõ.

<sub>*Every result below is a **real run** of [`tools/config_cards_demo.py`](tools/config_cards_demo.py) in a temporary folder. No robot, no docker, no network, no model server. Each case has a **prediction written first**; where it was wrong, the page says so.*</sub>

Mã nguồn của `robot_agent`, `robot_body` và `kcare_robot` được **gọi tên, không gắn liên kết**: các tệp đó (lớp cấu hình, thẻ AI, `new_robot.md`) chưa được đẩy lên kho chung khi viết trang này.

<sub>*Code of `robot_agent`, `robot_body` and `kcare_robot` is **named, not linked**: those files (config layers, AI cards, `new_robot.md`) were not yet pushed to the shared repository when this page was written.*</sub>

| Bước<br><sub>*Step*</sub> | Câu hỏi<br><sub>*Question*</sub> |
|---|---|
| 1 | Hai nơi cùng một robot: chép hay chỉ ghi chỗ khác?<br><sub>*Two sites, one robot: copy, or write only the difference?*</sub> |
| 2 | Có những tệp nào, mỗi tệp chứa gì?<br><sub>*Which files exist and what is in each?*</sub> |
| 3 | Gộp theo khóa hoạt động ra sao?<br><sub>*How does the per-key merge work?*</sub> |
| 4 | Nhóm bắt buộc bị thiếu thì sao?<br><sub>*What if a required group is missing?*</sub> |
| 5 | Thẻ AI là gì, robot này có thẻ nào?<br><sub>*What is an AI card, which cards has this robot?*</sub> |
| 6 | Một lần khởi động thật tạo ra gì?<br><sub>*What does a real start create?*</sub> |
| 7 | So với kcare thì khác ở đâu?<br><sub>*How does it differ from kcare?*</sub> |
| 8 | `make new-robot` sinh ra gì?<br><sub>*What does `make new-robot` generate?*</sub> |
| 9 | Bạn phải thấy gì, nếu không thấy thì sao?<br><sub>*What you should see, and if you do not*</sub> |

## Trước khi bắt đầu: ba từ cần biết / Before you start: three words

- **Nhóm cấu hình (config group):** một bảng số có tên, ví dụ `FIND_CONFIGS` (ngưỡng khi tìm vật) hay `ENV` (các chỗ có tên trong cảnh).<br><sub>*Config group: a named table of numbers, such as `FIND_CONFIGS` (thresholds for finding objects) or `ENV` (the named places of the scene).*</sub>
- **Lớp chung và lớp của nơi (common layer, site layer):** lớp chung là tệp mọi nơi dùng chung; lớp của nơi chỉ ghi những khóa khác đi.<br><sub>*Common layer and site layer: the common layer is one file every site shares; the site layer lists only the keys that differ.*</sub>
- **Thẻ AI (AI card):** tên của một vai trò AI (ví dụ `detector`) cùng danh sách máy chủ theo thứ tự ưu tiên. Kỹ năng chỉ gọi tên thẻ, không bao giờ gọi địa chỉ hay tên mô hình.<br><sub>*AI card: the name of an AI role (for example `detector`) with an ordered list of servers. A skill calls only the card name, never an address or a model name.*</sub>

## 1. Vấn đề: hai nơi, một robot / The problem: two sites, one robot

Bạn có robot AI Worker ở phòng thí nghiệm A. Bạn mang nó sang phòng B, nơi chỉ khác một con số (số lần chụp ảnh khi tìm vật). Nếu chép cả bộ cấu hình sang B, hai bản sẽ lệch dần: sửa một ngưỡng ở A mà quên B.

<sub>*You have the AI Worker in lab A. You move it to lab B, where only one number differs (how many pictures to take when looking for an object). If you copy the whole config to B, the two copies drift apart: you fix a threshold in A and forget B.*</sub>

Cách của repo này: **một tệp chung** cho những gì mọi nơi giống nhau, và mỗi nơi chỉ có một tệp nhỏ ghi **chỗ khác**. Bật bằng một dòng `CONFIG_LAYERS` trong `tasks.py`. Phần luật gộp nằm ở `robot_agent`, repo này chỉ khai báo.

<sub>*This repo's way: **one common file** for what all sites share, and a small file per site that holds only **what differs**. It is switched on by one line, `CONFIG_LAYERS`, in `tasks.py`. The merge rules live in `robot_agent`; this repo only declares.*</sub>

![The config merge: tasks.py, common file, site file, merge per key, what a skill reads](img/en/20_config_merge.svg)

Thứ tự ưu tiên: lớp của nơi thắng lớp chung; lớp chung thắng giá trị trong `tasks.py`. Bước 5 trong hình: kỹ năng đọc kết quả đã gộp, mỗi lần đọc.

<sub>*Order of priority: the site layer beats the common layer; the common layer beats the value in `tasks.py`. Step 5 in the figure: a skill reads the merged result, at every read.*</sub>

<sub>**Mã nguồn / Code:** [`CONFIG_LAYERS` in tasks.py](../../aiworker_robot/configs/tasks.py#L9) · [section "Config layers" of api.md](../api.md#config-layers-common-and-site)</sub>

## 2. Ba tệp: tasks.py, tệp chung, tệp của nơi / Three files: tasks.py, the common file, the site file

**Dự đoán:** lần khởi động đầu tiên ghi hai tệp: `common/skill_configs.json` (chỉ có `FIND_CONFIGS`) và `locations/aiworker_sim/skill_configs_override.json` (chỉ có `ENV`).

<sub>***Prediction:** the first start writes two files: `common/skill_configs.json` (only `FIND_CONFIGS`) and `locations/aiworker_sim/skill_configs_override.json` (only `ENV`).*</sub>

**Kết quả (ca 1 và 2):** đúng về hai tệp đó và nội dung của chúng: tệp chung có nhóm `['FIND_CONFIGS']`, tệp của nơi có nhóm `['ENV']` với ba chỗ `green mat`, `left bench spot`, `centre bench spot`. Nhưng danh sách tệp đầy đủ **dài hơn** dự đoán: còn `common/buttons.json`, `common/button_groups.json` và `locations/aiworker_sim/connections.json` (nút bấm và bốn camera, do `write_folder` của `robot_body` ghi). Dự đoán của tôi chỉ nghĩ tới tệp cấu hình.

<sub>***Result (cases 1 and 2):** right about the two files and what they hold: the common file has the groups `['FIND_CONFIGS']`, the site file has `['ENV']` with the three places `green mat`, `left bench spot`, `centre bench spot`. But the full list of files is **longer** than predicted: also `common/buttons.json`, `common/button_groups.json` and `locations/aiworker_sim/connections.json` (buttons and the four cameras, written by `robot_body`'s `write_folder`). My prediction only thought of config files.*</sub>

Vì sao `ENV` ở riêng từng nơi? Vì đó là các chỗ có tên **trong cảnh của nơi đó**; nó nằm trong danh sách `required` (bắt buộc, chỉ của nơi). `FIND_CONFIGS` thì mọi nơi giống nhau nên là lớp chung. Hàm `write_layers` chỉ tạo tệp **khi chưa có**: tệp đã có là của người dùng, không bao giờ bị ghi đè.

<sub>*Why is `ENV` per site? It holds the named places **of that site's scene**, so it is in the `required` list (site-only). `FIND_CONFIGS` is the same everywhere, so it is the common layer. `write_layers` creates a file **only when it is absent**: a file that is there is the user's and is never overwritten.*</sub>

<sub>**Mã nguồn / Code:** [`SHARED_GROUPS`](../../aiworker_robot/site.py#L16) · [`write_layers`](../../aiworker_robot/site.py#L42-L51) · [test: the site file keeps only what differs](../../tests/test_config_layers.py#L36-L38)</sub>

## 3. Gộp theo khóa / The per-key merge

**Dự đoán (ca 3):** ở nơi đầu tiên (không ghi đè gì), `FIND_CONFIGS` hiệu lực bằng đúng giá trị trong `tasks.py`, "7 khóa".

<sub>***Prediction (case 3):** at the first site (nothing overridden), the effective `FIND_CONFIGS` equals the value in `tasks.py`, "7 keys".*</sub>

**Kết quả:** `equal to tasks: True`, nhưng nhóm có **5 khóa**, không phải 7 (`box_threshold`, `text_threshold`, `look_head_ry`, `trials`, `colour_hues_deg`). Tôi đếm sai; phần "bằng nhau" thì đúng, và đó là điều test `test_the_effective_config_equals_the_tasks_values` giữ.

<sub>***Result:** `equal to tasks: True`, but the group has **5 keys**, not 7 (`box_threshold`, `text_threshold`, `look_head_ry`, `trials`, `colour_hues_deg`). I counted wrong; the "equal" part was right, and it is what the test `test_the_effective_config_equals_the_tasks_values` guards.*</sub>

Bây giờ tạo nơi thứ hai `lab2` với tệp riêng:

<sub>*Now make a second site, `lab2`, with its own file:*</sub>

```json
{"ENV": {},
 "FIND_CONFIGS": {"trials": 3, "look_head_ry": null, "colour_hues_deg": {"red": [350, 10]}}}
```

**Dự đoán (ca 4):** `trials` thành 3; `look_head_ry` biến mất (`null` xoá khóa); `colour_hues_deg` chỉ còn `red` (một bảng lồng bên trong bị **thay cả**, không gộp tiếp); các khóa còn lại giữ như lớp chung.

<sub>***Prediction (case 4):** `trials` becomes 3; `look_head_ry` is gone (`null` deletes the key); `colour_hues_deg` keeps only `red` (a nested table is **replaced whole**, not merged again); the other keys stay as in the common layer.*</sub>

**Kết quả:** đúng cả bốn điểm: `trials: 3`, `look_head_ry present: False`, `colour_hues_deg: {'red': [350, 10]}` (mất `yellow` và `blue`), `box_threshold: 0.25`. Các khóa còn lại: `box_threshold, colour_hues_deg, text_threshold, trials`. Hàm làm việc đó chỉ vài dòng: với mỗi khóa của nơi, `None` thì xoá, giá trị khác thì thay cả khóa.

<sub>***Result:** right on all four points: `trials: 3`, `look_head_ry present: False`, `colour_hues_deg: {'red': [350, 10]}` (`yellow` and `blue` are lost), `box_threshold: 0.25`. Keys left: `box_threshold, colour_hues_deg, text_threshold, trials`. The function that does it is a few lines: for each site key, `None` deletes, any other value replaces the whole key.*</sub>

<sub>**Mã nguồn / Code:** `merge_keys` and `resolve` in robot_agent · the rules in docs/common_config.md · [test: a site key overrides one key](../../tests/test_config_layers.py#L46-L54)</sub>

## 4. Nhóm bắt buộc bị thiếu, và sửa tệp chung ảnh hưởng ai / A missing required group, and who a common edit touches

**Dự đoán (ca 5, 6, 7):** `lab2` có `ENV` (dù rỗng) nên `missing: []`, và `shadowed` liệt kê 3 khóa nó ghi đè. Một thư mục nơi **không có tệp nào** bị báo `missing: ['ENV']` nhưng không lỗi. Sửa `FIND_CONFIGS` chung ảnh hưởng: kế thừa `[aiworker_sim, bare]`, ghi đè `[lab2]`.

<sub>***Prediction (cases 5, 6, 7):** `lab2` has `ENV` (even empty) so `missing: []`, and `shadowed` lists the 3 keys it overrides. A site folder with **no file at all** is reported `missing: ['ENV']` but raises no error. Editing the common `FIND_CONFIGS` affects: inheriting `[aiworker_sim, bare]`, overriding `[lab2]`.*</sub>

**Kết quả:** đúng cả ba. `shadowed = {'FIND_CONFIGS': ['trials', 'look_head_ry', 'colour_hues_deg']}`, `common_readonly: False`; thư mục `bare`: `missing: ['ENV']`, `ENV` rơi về giá trị `tasks.py`, `FIND_CONFIGS` bằng lớp chung; tác động đúng như dự đoán. Ca 8: kỹ năng đọc được đúng hai nhóm, `['ENV', 'FIND_CONFIGS']`, vì AI Worker không khai báo nhóm nào khác.

<sub>***Result:** all three right. `shadowed = {'FIND_CONFIGS': ['trials', 'look_head_ry', 'colour_hues_deg']}`, `common_readonly: False`; folder `bare`: `missing: ['ENV']`, `ENV` falls back to the `tasks.py` value, `FIND_CONFIGS` equals the common one; the impact is as predicted. Case 8: a skill can read exactly two groups, `['ENV', 'FIND_CONFIGS']`, because the AI Worker declares no others.*</sub>

Nhóm bắt buộc thiếu chỉ là **cảnh báo** (một dòng log), không chặn khởi động. Điều này tiện khi mới dựng, nhưng cũng nghĩa là quên `ENV` thì robot vẫn chạy với giá trị trong `tasks.py`.

<sub>*A missing required group is only a **warning** (one log line); it does not block the start. That is handy while setting up, but it also means that if you forget `ENV` the robot still runs on the `tasks.py` value.*</sub>

<sub>**Mã nguồn / Code:** `layers_view`, `missing_required`, `shadowed_keys` in robot_agent · [`GET /skill-configs/layers` answers 200](../../tests/test_config_layers.py#L63-L75)</sub>

## 5. Thẻ AI: ba thẻ của robot này / AI cards: the three cards of this robot

Vấn đề: robot cần ba loại AI (hiểu câu, nghe tiếng, nhìn tìm vật). Nếu mỗi kỹ năng tự ghi địa chỉ máy chủ, đổi một máy chủ phải sửa nhiều chỗ, và có chỗ lọt sót. Quy tắc R13 của `robot_body`: **mọi máy chủ AI đi qua một thẻ**, không có chỗ nào khác ghi tên máy chủ.

<sub>*The problem: the robot needs three kinds of AI (understand sentences, hear speech, look for objects). If each skill writes its own server address, changing one server means many edits, and one gets missed. Rule R13 of `robot_body`: **every AI server goes through a card**; no other place names a server.*</sub>

![From AI_CARDS to a server: declared, created at start, saved as a connection, a skill names the card, the first line up serves](img/en/20_cards_flow.svg)

**Dự đoán (ca 9, 10):** `robot_agent` đọc ra ba thẻ: `vlm` (loại `vlms`, bí danh `llm`), `stt` (`voices`), `detector` (`visions`, kỹ năng `find` và `pick`), mỗi thẻ một dòng máy chủ.

<sub>***Prediction (cases 9, 10):** `robot_agent` reads three cards: `vlm` (kind `vlms`, alias `llm`), `stt` (`voices`), `detector` (`visions`, skills `find` and `pick`), one server line each.*</sub>

**Kết quả:** đúng.

| Thẻ<br><sub>*Card*</sub> | Loại<br><sub>*Kind*</sub> | Máy chủ và mô hình<br><sub>*Server and model*</sub> |
|---|---|---|
| `vlm` (bí danh `llm`)<br><sub>*alias `llm`*</sub> | `vlms` | `localhost:11434`, `qwen3-vl:8b-instruct` |
| `stt` | `voices` | `localhost:8000`, `deepdml/faster-whisper-large-v3-turbo-ct2` |
| `detector` | `visions` | `localhost:11435`, `grounded-sam` |

Ba địa chỉ là cổng quen thuộc của máy này, đánh dấu `assumed` (giả định) trong `tasks.py`: chưa ai đo cho robot thật. `vlm` là thẻ **bắt buộc**: không có nó thì `ai('vlm')` báo `CardNotConfigured`. Không có chỗ lùi ngầm sang một máy chủ nằm ngoài thẻ. Một thẻ được tạo thành một mục trong `connections.json` (ca 10): `{'type': 'visions', 'name': 'detector', 'config': {'agent_name': 'detector', 'servers': [{'url': ..., 'model': 'grounded-sam', 'enabled': True}]}}`.

<sub>*The three addresses are this machine's usual ports, marked `assumed` in `tasks.py`: nobody measured them for the real robot. `vlm` is the **mandatory** card: without it `ai('vlm')` raises `CardNotConfigured`. There is no hidden retreat to a server outside the card. A card is created as an entry of `connections.json` (case 10): `{'type': 'visions', 'name': 'detector', 'config': {'agent_name': 'detector', 'servers': [{'url': ..., 'model': 'grounded-sam', 'enabled': True}]}}`.*</sub>

Kỹ năng tìm vật gọi đúng một dòng: `ai('detector', kind='visions')`. Thẻ bị xoá thì `find` trả "chưa cấu hình" thay vì đoán (đọc từ code, chưa chạy).

<sub>*The find skill calls `ai('detector', kind='visions')`. If the card is deleted, `find` answers "not configured" instead of guessing (read from the code, not run).*</sub>

<sub>**Mã nguồn / Code:** [`AI_CARDS` in tasks.py](../../aiworker_robot/configs/tasks.py#L15-L24) · [the detector call in `_vision.py`](../../aiworker_robot/skills/_vision.py#L57-L72) · `declared_cards` and `new_item` in robot_agent · the card contract: robot_agent docs/ai_cards.md</sub>

## 6. Một lần khởi động thật / A real start

**Dự đoán (ca 11):** khởi động API trên một thư mục mới: `GET /skill-configs/layers` trả 200, `missing: []`, nhóm chung có `FIND_CONFIGS`; `connections.json` có thêm `vlm`, `stt`, `detector`; `ai_cards.json` ghi `migrated`.

<sub>***Prediction (case 11):** start the API on a fresh folder: `GET /skill-configs/layers` answers 200, `missing: []`, the common groups hold `FIND_CONFIGS`; `connections.json` gains `vlm`, `stt`, `detector`; `ai_cards.json` records `migrated`.*</sub>

**Kết quả:** đúng: `status: 200`, `missing: []`, `common groups: ['FIND_CONFIGS']`, ba thẻ `vlm (vlms)`, `stt (voices)`, `detector (visions)` đã được tạo, `ai_cards.json = {'migrated': True}`. Log có ba dòng `Restored 'vlm' (vlms) - ok` (không hỏi máy chủ nào; chỉ dựng mục) và bốn camera `error: Cannot resolve: <data_interface>` vì demo tắt ROS (`ROBOT_AGENT_ROS=off`). Lỗi camera đó là mong đợi ở đây, không phải lỗi của lớp cấu hình.

<sub>***Result:** right: `status: 200`, `missing: []`, `common groups: ['FIND_CONFIGS']`, the three cards `vlm (vlms)`, `stt (voices)`, `detector (visions)` were created, `ai_cards.json = {'migrated': True}`. The log has three `Restored 'vlm' (vlms) - ok` lines (no server was asked; the entries are only built) and four camera lines `error: Cannot resolve: <data_interface>` because the demo turns ROS off (`ROBOT_AGENT_ROS=off`). That camera error is expected here and not a fault of the config layers.*</sub>

Demo nạp `tests/offline_guard.py` trước tiên: một kết nối TCP tới thứ mà tiến trình không tự mở sẽ bị từ chối, nên dù có sơ suất cũng không chạm được dịch vụ trên máy. Vì thế demo **không** gọi `GET /ai/cards` (nó sẽ dò máy chủ): chưa chạy.

<sub>*The demo imports `tests/offline_guard.py` first: a TCP connect to anything the process did not open itself is refused, so even a slip could not reach a service on this machine. That is also why the demo does **not** call `GET /ai/cards` (it probes servers): not run.*</sub>

<sub>**Mã nguồn / Code:** [`write_site`](../../aiworker_robot/site.py#L34-L39) · [`offline_guard.py`](../../tests/offline_guard.py#L1-L15) · `write_folder` in robot_body</sub>

## 7. So với kcare / Compared with kcare

kcare là robot đầu tiên dùng cả hai cơ chế, nên là mốc để so.

<sub>*kcare is the first robot that uses both mechanisms, so it is the yardstick.*</sub>

**Dự đoán (ca 12):** cùng các khóa của `CONFIG_LAYERS`; kcare: bắt buộc `ENV` và `MAP`, 12 nhóm chung, **6** thẻ; AI Worker: bắt buộc `ENV`, 1 nhóm chung, 3 thẻ.

<sub>***Prediction (case 12):** the same `CONFIG_LAYERS` keys; kcare: required `ENV` and `MAP`, 12 common groups, **6** cards; AI Worker: required `ENV`, 1 common group, 3 cards.*</sub>

**Kết quả:** đúng, trừ số thẻ của kcare: là **5**, không phải 6 (`llm` chỉ còn là bí danh của `vlm`, không còn là thẻ riêng; tôi lấy 6 từ một dòng CHANGELOG cũ).

<sub>***Result:** right, except kcare's card count: it is **5**, not 6 (`llm` is now only an alias of `vlm`, no longer a card of its own; I took 6 from an older CHANGELOG line).*</sub>

| | kcare | AI Worker |
|---|---|---|
| `required` | `ENV`, `MAP` | `ENV` |
| Nhóm chung<br><sub>*Common groups*</sub> | 12 | 1 (`FIND_CONFIGS`) |
| Tệp chung nằm ở đâu<br><sub>*Where the common file lives*</sub> | tệp có sẵn trong repo (`configs/common/skill_configs.json`)<br><sub>*a file shipped in the repo*</sub> | không có sẵn: `write_layers` ghi từ `tasks.py` lần đầu<br><sub>*not shipped: `write_layers` writes it from `tasks.py` at first start*</sub> |
| Thẻ<br><sub>*Cards*</sub> | `vlm`, `stt`, `detector`, `vla_stack`, `vla_act` | `vlm`, `stt`, `detector` |
| Kỹ năng ghi trên thẻ<br><sub>*Skills listed on a card*</sub> | có (`vlm`: `llm, qa, find, vlm_ask`) | chỉ `detector` (`find, pick`) |
| Mô hình `vlm`, `stt`<br><sub>*`vlm`, `stt` model*</sub> | `qwen3-vl:8b-instruct`, whisper large-v3-turbo | giống hệt<br><sub>*identical*</sub> |
| Mô hình `detector`<br><sub>*`detector` model*</sub> | `rfdetr-gdino-sam-etri` | `grounded-sam` |

**Dự đoán (ca 13):** `vlm` và `stt` cùng mô hình ở hai robot; `detector` khác. Kết quả: đúng.

<sub>***Prediction (case 13):** `vlm` and `stt` have the same model in both robots; `detector` differs. Result: right.*</sub>

Hai robot dùng chung **cùng cơ chế**, chỉ khác dữ liệu: nhiều nhóm hơn, nhiều thẻ hơn, và (ở kcare) tệp chung đi kèm repo. Đó đúng là ý của quy tắc: lõi không biết tên robot, robot chỉ khai báo.

<sub>*The two robots share **the same mechanism** and differ only in data: more groups, more cards, and (in kcare) the common file ships with the repo. That is the point of the rule: the core knows no robot name, the robot only declares.*</sub>

<sub>**Mã nguồn / Code:** `CONFIG_LAYERS` and `AI_CARDS` of kcare · [`AI_CARDS` of the AI Worker](../../aiworker_robot/configs/tasks.py#L15-L24)</sub>

## 8. `make new-robot` sinh ra gì / What `make new-robot` generates

Khi dựng robot thứ tư, bạn không chép tay hai phần này. Lệnh `make new-robot NAME=<tên>` trong `robot_body` ghi sẵn chúng. Demo chạy đúng lệnh Python đứng sau nó (`python -m robot_body.newrobot demo_arm --dir <thư mục tạm>`).

<sub>*When you build a fourth robot you do not copy these two parts by hand. `make new-robot NAME=<name>` in `robot_body` writes them for you. The demo runs the Python command behind it (`python -m robot_body.newrobot demo_arm --dir <temporary folder>`).*</sub>

**Dự đoán (ca 14):** mã thoát 0; thư mục `configs/` có `tasks.py`, `skill_configs.json`, `skill_configs_override.json`; ba thẻ **giống hệt** AI Worker.

<sub>***Prediction (case 14):** exit code 0; `configs/` holds `tasks.py`, `skill_configs.json`, `skill_configs_override.json`; three cards **identical** to the AI Worker's.*</sub>

**Kết quả:** đúng về mã thoát và ba tệp; `CONFIG_LAYERS` là `{'merge': True, 'required': ['ENV'], 'common_file': 'skill_configs.json'}`; tên ba thẻ trùng (`vlm`, `detector`, `stt`). **Sai** ở "giống hệt": thẻ `detector` của khuôn **không** ghi `skills` (AI Worker ghi `find, pick`). Tệp chung của robot mới là `{'MOBILE_CONFIGS': {'arrive_tol_m': 0.3}}`, tệp của nơi là `{'ENV': {}}`.

<sub>***Result:** right on the exit code and the three files; `CONFIG_LAYERS` is `{'merge': True, 'required': ['ENV'], 'common_file': 'skill_configs.json'}`; the three card names match (`vlm`, `detector`, `stt`). **Wrong** on "identical": the template's `detector` card has **no** `skills` (the AI Worker lists `find, pick`). The new robot's common file is `{'MOBILE_CONFIGS': {'arrive_tol_m': 0.3}}`, its site file `{'ENV': {}}`.*</sub>

Khác AI Worker ở một điểm đáng nhớ: robot sinh ra **mang sẵn** hai tệp JSON trong gói; `write_folder` chép chúng vào thư mục chạy khi chưa có. AI Worker không mang sẵn tệp chung mà tự ghi từ `tasks.py`.

<sub>*One difference from the AI Worker is worth remembering: a generated robot **ships** the two JSON files in its package; `write_folder` copies them into the run folder when they are absent. The AI Worker does not ship a common file; it writes it from `tasks.py`.*</sub>

<sub>**Mã nguồn / Code:** the page docs/new_robot.md of robot_body · the template tasks.py · rule R13</sub>

## 9. Bạn phải thấy / You should see

Bài tập: dựng nơi `lab2` như ở bước 3 và đọc cấu hình đã gộp. Các bước đã được chạy thật trong demo (ca 4); bạn chạy lại bằng:

<sub>*Exercise: set up the site `lab2` as in step 3 and read the merged config. The steps were run for real in the demo (case 4); you re-run them with:*</sub>

```bash
# in the aiworker_robot checkout; robot_agent and robot_body are the folders beside it
PYTHONPATH=.:../robot_agent:../robot_body python docs/explain/tools/config_cards_demo.py layers
```

Bạn phải thấy các dòng sau (trích; cả ca 4 và 5):

<sub>*You should see these lines (excerpt; cases 4 and 5):*</sub>

```text
== 4. merged config of site lab2 (trials 3, look_head_ry null, colour_hues_deg replaced whole)
result    : {'trials': 3, 'look_head_ry present': False, 'colour_hues_deg': {'red': [350, 10]}, 'box_threshold': 0.25, 'keys now': ['box_threshold', 'colour_hues_deg', 'text_threshold', 'trials']}
== 5. the panel view of lab2 (GET /skill-configs/layers body, built by ConfigManager.layers_view)
result    : {'missing': [], 'shadowed': {'FIND_CONFIGS': ['trials', 'look_head_ry', 'colour_hues_deg']}, 'common_readonly': False, 'required': ['ENV']}
```

Chạy `... config_cards_demo.py` không tham số để xem cả 14 ca. Bộ test của chủ đề: `python -m pytest tests/test_config_layers.py`, kết quả đã thấy khi viết trang: `7 passed`.

<sub>*Run `... config_cards_demo.py` with no argument to see all 14 cases. The topic's test suite: `python -m pytest tests/test_config_layers.py`, seen while writing this page: `7 passed`.*</sub>

### Nếu không thấy / If you do not see it

1. `ModuleNotFoundError: No module named 'robot_body'`: demo cần `robot_body` trên `PYTHONPATH` (đã chạy thử khi bỏ nó đi, và thấy đúng lỗi này).<br><sub>*`ModuleNotFoundError: No module named 'robot_body'`: the demo needs `robot_body` on `PYTHONPATH` (I tried it without, and saw exactly this error).*</sub>
2. Bạn sửa `FIND_CONFIGS` trong `tasks.py` mà robot không đổi: tệp chung đã được ghi ở lần khởi động đầu và **không bị ghi lại** (test `test_a_second_start_keeps_the_users_edits`). Sửa tệp chung, hoặc xoá nó để ghi lại từ `tasks.py`.<br><sub>*You edit `FIND_CONFIGS` in `tasks.py` and the robot does not change: the common file was written at the first start and is **not rewritten** (test `test_a_second_start_keeps_the_users_edits`). Edit the common file, or delete it so it is written again from `tasks.py`.*</sub>
3. Log báo `required config group ENV is missing`: nơi đó không có tệp `skill_configs_override.json` chứa `ENV` (ca 6: `missing: ['ENV']`). Robot vẫn chạy bằng `ENV` của `tasks.py`; thêm `"ENV": {}` vào tệp của nơi để hết cảnh báo.<br><sub>*The log says `required config group ENV is missing`: that site has no `skill_configs_override.json` holding `ENV` (case 6: `missing: ['ENV']`). The robot still runs on the `tasks.py` `ENV`; add `"ENV": {}` to the site file to silence it.*</sub>

<sub>**Mã nguồn / Code:** [the demo](tools/config_cards_demo.py#L1-L10) · [test: a second start keeps the user's edits](../../tests/test_config_layers.py#L56-L61)</sub>

## Chỗ thực tế không khớp với ý tưởng / Where reality does not match the idea

- **Nhóm nào là "chung" nằm ở hai nơi.** `required` ở `tasks.py`, còn danh sách nhóm chung `SHARED_GROUPS` lại ở `site.py`. Thêm một nhóm chung mới phải sửa `site.py`; quên thì nhóm đó không vào tệp chung. Chỉ test `test_the_common_file_holds_the_shared_groups...` canh phần này cho `FIND_CONFIGS`.<br><sub>*Which groups are "common" lives in two places. `required` is in `tasks.py`, while the common list `SHARED_GROUPS` is in `site.py`. Adding a new common group means editing `site.py`; forget it and the group never reaches the common file. Only the test `test_the_common_file_holds_the_shared_groups...` guards this, for `FIND_CONFIGS` alone.*</sub>
- **Ba cách có tệp chung.** kcare mang tệp sẵn trong repo, khuôn `new-robot` mang tệp JSON sẵn, AI Worker tự ghi từ `tasks.py`. Cùng một ý, ba đường; sửa `tasks.py` có tác dụng ở AI Worker chỉ cho tới lần khởi động đầu (mục 9, lỗi 2).<br><sub>*Three ways to get the common file. kcare ships the file in the repo, the `new-robot` template ships JSON files, the AI Worker writes it from `tasks.py`. One idea, three roads; editing `tasks.py` has an effect in the AI Worker only until the first start (section 9, failure 2).*</sub>
- **Khuôn và AI Worker lệch nhau ở thẻ `detector`** (khuôn không có `skills`), và AI Worker chỉ ghi `skills` cho `detector`, không cho `vlm` và `stt` như kcare. Với thẻ không ghi `skills` thì bảng điều khiển không biết kỹ năng nào dùng nó (đọc từ doc, chưa nhìn bảng điều khiển).<br><sub>*The template and the AI Worker differ on the `detector` card (the template has no `skills`), and the AI Worker lists `skills` only for `detector`, not for `vlm` and `stt` as kcare does. For a card without `skills` the dashboard cannot tell which skill uses it (read from the docs; the dashboard was not looked at).*</sub>
- **Chú thích trong `tasks.py` nói** "xoá thẻ thì find, pick và place trả chưa cấu hình", nhưng `skills` của `detector` chỉ liệt kê `find`, `pick`. Tôi chưa chạy `place` để xem; hai chỗ có thể lệch nhau.<br><sub>*The comment in `tasks.py` says* "delete the card and find, pick and place answer not configured", *but the `skills` of `detector` lists only `find` and `pick`. I did not run `place` to see; the two may disagree.*</sub>
- **Lớp chung của AI Worker mỏng:** chỉ một nhóm (`FIND_CONFIGS`), so với 12 nhóm của kcare. Các nhóm khác của robot_agent (`GRIP_CONFIGS`, `ARM_CONFIGS`...) robot này không khai báo, nên ca 8 chỉ thấy hai nhóm.<br><sub>*The AI Worker's common layer is thin: one group (`FIND_CONFIGS`) against kcare's 12. The other robot_agent groups (`GRIP_CONFIGS`, `ARM_CONFIGS`...) are not declared by this robot, so case 8 shows only two groups.*</sub>
- **Bốn dự đoán sai** trong trang này: danh sách tệp đầy đủ (ca 1), số khóa `FIND_CONFIGS` (ca 3: 5 chứ không phải 7), số thẻ của kcare (ca 12: 5 chứ không phải 6), và "giống hệt" của khuôn (ca 14).<br><sub>*Four predictions were wrong on this page: the full file list (case 1), the number of `FIND_CONFIGS` keys (case 3: 5, not 7), kcare's card count (case 12: 5, not 6), and the template being "identical" (case 14).*</sub>

<sub>**Mã nguồn / Code:** [`SHARED_GROUPS` and `write_layers`](../../aiworker_robot/site.py#L16-L51) · [the cards of the AI Worker](../../aiworker_robot/configs/tasks.py#L11-L24)</sub>

## Chưa kiểm tra / Not checked

- `GET /ai/cards` và cảnh báo thẻ của bảng điều khiển: gọi nó dò máy chủ ở cổng 11434, 11435, 8000, là dịch vụ dùng chung nên **chưa chạy**.<br><sub>*`GET /ai/cards` and the dashboard card warnings: calling it probes servers on ports 11434, 11435, 8000, shared services, so **not run**.*</sub>
- Một máy chủ AI thật phục vụ thẻ (thứ tự dòng, chuyển dòng khi lỗi): chưa chạy; trang chỉ nói theo `docs/ai_cards.md`.<br><sub>*A real AI server serving a card (line order, switching on failure): not run; the page only follows `docs/ai_cards.md`.*</sub>
- Bộ test do `make new-robot` sinh ra và `make test` đầy đủ của repo này: chưa chạy (chỉ chạy `tests/test_config_layers.py`: 7 passed).<br><sub>*The tests generated by `make new-robot` and the full `make test` of this repo: not run (only `tests/test_config_layers.py`: 7 passed).*</sub>
- Robot thật, Isaac, docker, bảng điều khiển trên trình duyệt, ghi tệp chung từ bảng điều khiển (`PUT /skill-configs/common/...`): chưa chạy.<br><sub>*The real robot, Isaac, docker, the browser dashboard, writing the common file from the dashboard (`PUT /skill-configs/common/...`): not run.*</sub>
- Đọc thử bởi người mới (newcomer read): chưa làm.<br><sub>*Newcomer read: not done.*</sub>

<sub>**Mã nguồn / Code:** [the topic's tests](../../tests/test_config_layers.py#L1-L14)</sub>

## Nhìn lại / Looking back

- Một tệp chung, mỗi nơi chỉ ghi chỗ khác; `null` xoá khóa, giá trị khác thay **cả** khóa (kể cả bảng lồng).<br><sub>*One common file, each site writes only what differs; `null` deletes a key, any other value replaces the **whole** key (nested tables too).*</sub>
- `ENV` là nhóm bắt buộc của từng nơi; thiếu thì chỉ cảnh báo.<br><sub>*`ENV` is each site's required group; missing is only a warning.*</sub>
- Mọi máy chủ AI nằm trong thẻ `AI_CARDS`; `vlm` bắt buộc; kỹ năng chỉ gọi tên thẻ.<br><sub>*Every AI server sits in an `AI_CARDS` card; `vlm` is mandatory; a skill calls only the card name.*</sub>
- `make new-robot` ghi sẵn cả hai phần cho robot mới; kcare và AI Worker khác nhau ở dữ liệu, không ở cơ chế.<br><sub>*`make new-robot` writes both parts for a new robot; kcare and the AI Worker differ in data, not in mechanism.*</sub>

## Tự hỏi / Ask yourself

1. Nơi `lab2` ghi `"colour_hues_deg": {"red": [350, 10]}`. Robot còn nhận ra màu vàng không?<br><sub>*Site `lab2` writes `"colour_hues_deg": {"red": [350, 10]}`. Does the robot still recognise yellow?*</sub>
2. Bạn muốn đổi `trials` cho **mọi** nơi nhưng đã chạy robot một lần. Sửa `tasks.py` có đủ không? Cần sửa gì?<br><sub>*You want to change `trials` for **every** site but the robot ran once already. Is editing `tasks.py` enough? What must you edit?*</sub>
3. Bạn thêm một máy chủ phát hiện vật thứ hai. Kỹ năng `find` có phải sửa không, và thêm vào đâu?<br><sub>*You add a second object-detection server. Does the `find` skill need changing, and where do you add it?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. Không. Bảng `colour_hues_deg` bị thay cả; chỉ còn `red`, nên `yellow` và `blue` không còn được kiểm tra màu (ca 4: một màu không có trong bảng thì không được kiểm). Muốn giữ, ghi cả ba màu.<br><sub>*No. The `colour_hues_deg` table is replaced whole; only `red` is left, so `yellow` and `blue` are no longer colour-checked (case 4; a colour not in the table is not checked). To keep them, write all three.*</sub>
2. Chưa đủ: tệp chung đã có từ lần đầu và không bị ghi lại. Sửa `common/skill_configs.json` (hoặc xoá nó để ghi lại từ `tasks.py`); nơi nào có khóa riêng `trials` thì vẫn giữ giá trị của nó (xem `common_impact`, ca 7).<br><sub>*Not enough: the common file exists since the first start and is not rewritten. Edit `common/skill_configs.json` (or delete it to be rewritten from `tasks.py`); a site with its own `trials` key keeps its value (see `common_impact`, case 7).*</sub>
3. Không sửa `find`. Thêm một dòng máy chủ vào thẻ `detector` (bảng điều khiển hoặc `AI_CARDS`); thứ tự dòng là thứ tự ưu tiên, dòng đầu không với tới được thì dòng sau phục vụ.<br><sub>*`find` is not changed. Add a server line to the `detector` card (dashboard or `AI_CARDS`); the line order is the priority, and if the first cannot be reached the next one serves.*</sub>

</details>

## Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Nội dung<br><sub>*What*</sub> |
|---|---|---|
| [`aiworker_robot/configs/tasks.py`](../../aiworker_robot/configs/tasks.py#L9) | 9 | `CONFIG_LAYERS` |
| [`aiworker_robot/configs/tasks.py`](../../aiworker_robot/configs/tasks.py#L15-L24) | 15-24 | `AI_CARDS` |
| [`aiworker_robot/site.py`](../../aiworker_robot/site.py#L42-L51) | 42-51 | `write_layers` |
| [`tests/test_config_layers.py`](../../tests/test_config_layers.py#L15-L75) | 15-75 | 7 tests |
| [`tools/config_cards_demo.py`](tools/config_cards_demo.py) | 1-190 | the demo (14 cases)<br><sub>*the demo (14 cases)*</sub> |
| [`tools/diagrams_config_cards.py`](tools/diagrams_config_cards.py) | 1-61 | the two figures<br><sub>*the two figures*</sub> |
