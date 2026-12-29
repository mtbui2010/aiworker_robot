# `aiworker_robot`, bắt đầu từ đây: bản đồ cả repo

# `aiworker_robot`, start here: the map of the whole repo

Đây là repo **thực hành**: mỗi trang dạy bạn **làm** một việc. Trang này là bản đồ. Nó cho biết có gì, ở đâu, và bạn sẽ thấy gì khi chạy thử. Mỗi bước chỉ thêm **một** ý mới.

<sub>*This is the **practice** repo: every page teaches you to **do** something. This page is the map. It tells you what exists, where it is, and what you will see when you run it. Each step adds only **one** new idea.*</sub>

Hình vẽ bằng tiếng Anh. Mỗi đoạn viết hai lần: tiếng Việt trước, rồi tiếng Anh (chữ nhỏ, nghiêng). Mọi trang của loạt này đã có và được liên kết; trang nào còn ghi "planned" (dự kiến) là chưa có, nên chưa có link.

<sub>*Figures are in English. Every paragraph is written twice: Vietnamese first, then English (smaller, italic). Every page of this series exists and is linked; a page still marked "planned" does not exist yet, so it has no link.*</sub>

| Bước<br><sub>*Step*</sub> | Câu hỏi<br><sub>*Question*</sub> |
|---|---|
| [1](#1-gói-này-để-làm-gì--what-is-this-package-for) | Repo này để làm gì?<br><sub>*What is this repo for?*</sub> |
| [2](#2-bức-tranh-lớn--the-big-picture) | Ai gọi ai, qua cổng nào?<br><sub>*Who calls whom, on which port?*</sub> |
| [3](#3-mỗi-thư-mục-một-dòng--every-folder-in-one-line) | Mỗi thư mục là gì?<br><sub>*What is each folder?*</sub> |
| [4](#4-ba-thẻ-ai--the-three-ai-cards) | Ba thẻ AI là gì?<br><sub>*What are the three AI cards?*</sub> |
| [5](#5-thừa-hưởng-từ-đâu--what-it-inherits) | Cái gì mượn từ repo khác?<br><sub>*What is borrowed from other repos?*</sub> |
| [6](#6-bạn-phải-thấy--you-should-see) | Chạy thử một lệnh, thấy gì?<br><sub>*Run one command: what do you see?*</sub> |
| [7](#7-nhìn-lại--looking-back) | Nhớ được gì?<br><sub>*What should you remember?*</sub> |

## Các trang của loạt này / The pages of this series

Bảng dưới liệt kê mọi trang, theo thứ tự số, mỗi trang một dòng lấy từ phần mở đầu của chính nó. Chọn lộ trình ở bảng kế tiếp.

<sub>*The table lists every page in number order, one line each taken from the page's own opening. Pick a path in the next table.*</sub>

| Trang<br><sub>*Page*</sub> | Một dòng<br><sub>*One line*</sub> |
|---|---|
| [00](00_start_here.md) | Bản đồ cả repo (trang này).<br><sub>*The map of the whole repo (this page).*</sub> |
| [01](01_run_it.md) | Ba lệnh `make install`, `make run`, `make terminate-mujoco` và cách đọc dòng cuối mà lệnh thứ hai in ra.<br><sub>*Three commands and how to read the last line the second one prints.*</sub> |
| [10](10_anatomy_of_a_skill.md) | Mở một kỹ năng (`grip`) ra: khai báo, tham số, kết quả, mã lỗi, test trên máy chủ giả.<br><sub>*Open one skill (`grip`): declaration, arguments, result, failure code, a test on a fake server.*</sub> |
| [11](11_write_your_first_skill.md) | Bài tập: thêm kỹ năng đầu tiên (kể tên các chỗ đặt đồ), từ tệp trống đến gọi qua API và có test.<br><sub>*Exercise: add your first skill (tell the place names), from an empty file to an API call and a guarding test.*</sub> |
| [12](12_motion_and_scene.md) | Lệnh `movel dz=-0.1` đi qua kỹ năng, client và cửa HTTP tới máy chủ cảnh; chạy trên robot giả.<br><sub>*How `movel dz=-0.1` travels through skill, client and HTTP door to the scene server, on a fake robot.*</sub> |
| [13](13_find.md) | Chạy và đọc một lần `find` với bộ nhận dạng giả: vì sao khung nhãn "red cube" vẫn có thể bị từ chối.<br><sub>*Run and read one `find` with a fake detector: why a box labelled "red cube" can still be refused.*</sub> |
| [14](14_pick_and_place.md) | Chạy và đọc `pick` và `place` trên tay giả; dự đoán viết trước mỗi ca.<br><sub>*Run and read `pick` and `place` on a fake arm; the prediction is written before each case.*</sub> |
| [20](20_config_and_cards.md) | Cấu hình chung, cấu hình riêng từng nơi (site) và thẻ AI: dựng nơi thứ hai, đổi một số.<br><sub>*Common and site config and the AI cards: set up a second site, change one number.*</sub> |
| [21](21_robot_profile.md) | Hồ sơ robot: mỗi con số đến từ đâu (`sourced` hay `assumed`) và tin đến đâu.<br><sub>*The robot profile: where each number comes from (`sourced` or `assumed`) and how far to trust it.*</sub> |
| [30](30_sim_overview.md) | Mô phỏng: `make run SIM=...` bật chương trình nào, ở container nào, venv nào, cổng nào.<br><sub>*The sim: which programs `make run SIM=...` starts, in which container, venv and port.*</sub> |
| [31](31_scenes_and_assets.md) | Bài tập: thêm một quả bóng vào cảnh bằng một lần sửa tệp, rồi thấy nó ở danh sách vật, test và manifest.<br><sub>*Exercise: add a ball to a scene with one file edit, then see it in the object list, a test and the manifest.*</sub> |
| [32](32_mujoco_driver_and_cameras.md) | Chạy robot mô phỏng trong tiến trình Python, lấy một ảnh camera đầu và xem ảnh được gửi đi thế nào.<br><sub>*Run a simulated robot in your own Python process, take a head-camera picture and see how it is sent.*</sub> |
| [33](33_isaac_path.md) | Dựng driver Isaac trên thế giới giả và thấy nó từ chối khi cảnh Isaac lệch cảnh MuJoCo; phần cần Isaac thật ghi "chưa chạy".<br><sub>*Build the Isaac driver on a fake world and watch it refuse when the scene drifts; what needs real Isaac is marked not run.*</sub> |
| [34](34_tests_fakes_live.md) | Vì sao test không chạm sim thật: robot giả, máy dò giả, rào chắn, bài thử sống; cố ý làm hỏng một test.<br><sub>*Why tests never touch a real sim: fake arm, fake detector, the guard, the live smoke; break a test on purpose.*</sub> |

## Lộ trình đọc / Reading paths

Bốn kiểu người đọc. Đọc theo thứ tự trong cột giữa: mỗi trang giả định các trang đứng trước nó.

<sub>*Four kinds of reader. Read in the order of the middle column: each page assumes the pages before it.*</sub>

| Bạn là<br><sub>*You are*</sub> | Thứ tự<br><sub>*Order*</sub> | Vì sao thứ tự này<br><sub>*Why this order*</sub> |
|---|---|---|
| Người học: làm các bài tập<br><sub>*Learner: do the exercises*</sub> | [01](01_run_it.md), [11](11_write_your_first_skill.md), [31](31_scenes_and_assets.md) | Chạy được repo, rồi hai bài tập: thêm một kỹ năng, thêm một vật vào cảnh. Nên đọc trang này trước và [10](10_anatomy_of_a_skill.md) trước bài 11 nếu chưa biết một kỹ năng gồm những mảnh nào.<br><sub>*Run the repo, then two exercises: add a skill, add an object to a scene. Read this page first, and [10](10_anatomy_of_a_skill.md) before 11 if you do not yet know the parts of a skill.*</sub> |
| Người viết kỹ năng<br><sub>*Skill author*</sub> | [10](10_anatomy_of_a_skill.md), [11](11_write_your_first_skill.md), [12](12_motion_and_scene.md), [13](13_find.md), [14](14_pick_and_place.md) | Từ một kỹ năng đơn, tới viết kỹ năng mới, tới đường chuyển động, rồi hai kỹ năng ghép (`find`, rồi `pick` và `place`, vốn dùng `find`).<br><sub>*From one skill, to writing a new one, to the motion road, then the composite skills (`find`, then `pick` and `place`, which use `find`).*</sub> |
| Người làm mô phỏng<br><sub>*Simulator person*</sub> | [30](30_sim_overview.md), [31](31_scenes_and_assets.md), [32](32_mujoco_driver_and_cameras.md), [33](33_isaac_path.md), [34](34_tests_fakes_live.md) | Ai chạy trong container nào, rồi cảnh, driver và camera, đường Isaac, cuối cùng cách test tránh chạm sim thật.<br><sub>*Who runs in which container, then scenes, driver and cameras, the Isaac path, and last how tests avoid the real sim.*</sub> |
| Người vận hành cấu hình và thẻ<br><sub>*Operator of config and cards*</sub> | [20](20_config_and_cards.md), [21](21_robot_profile.md) | Cấu hình và thẻ AI trước, rồi hồ sơ robot mà cấu hình dựa vào.<br><sub>*Config and AI cards first, then the robot profile the config relies on.*</sub> |

## Trước khi bắt đầu: ba từ cần biết / Before you start: three words

- **Gói robot (robot package):** một repo chỉ chứa riêng một robot: danh sách kỹ năng, hồ sơ, cảnh mô phỏng. Phần dùng chung nằm ở repo khác.<br><sub>*Robot package: a repo that holds one robot only: its skills, profile and simulated scenes. What is shared lives in other repos.*</sub>

- **Kỹ năng (skill):** một việc robot làm được, như `pick` (nhặt) hay `lift` (nâng).<br><sub>*Skill: one thing the robot can do, such as `pick` or `lift`.*</sub>

- **Thẻ AI (AI card):** một dòng cấu hình nói "mô hình AI này chạy ở địa chỉ kia". Robot hỏi thẻ khi cần nhìn hoặc nghe.<br><sub>*AI card: one line of settings that says "this AI model runs at that address". The robot asks the card when it needs to see or listen.*</sub>

## 1. Gói này để làm gì / What is this package for

Hãy tưởng tượng bạn muốn robot nhặt một khối trên bàn rồi đặt lên tấm thảm xanh. Bạn cần ba thứ: một robot cụ thể (ROBOTIS AI Worker, bản FFW-BG2), một thế giới để thử trước khi chạm robot thật, và một bộ kỹ năng nối hai thứ đó với "bộ não".

<sub>*Imagine you want a robot to pick up a block from a table and put it on a green mat. You need three things: a specific robot (the ROBOTIS AI Worker, variant FFW-BG2), a world to try things in before touching the real robot, and a set of skills that connect the two to the "brain".*</sub>

`aiworker_robot` là **gói robot** cho đúng robot đó. Nó giữ: khai báo robot, hồ sơ, 16 kỹ năng thật cộng `move_to`, ba cảnh mô phỏng MuJoCo, và test. Nó **không** tự viết bộ não hay các quy tắc an toàn chung: những thứ đó mượn từ `robot_agent` và `robot_body` (bước 5).

<sub>*`aiworker_robot` is the **robot package** for exactly that robot. It holds: the robot declaration, the profile, the skills (16 real ones plus `move_to`), three MuJoCo scenes, and the tests. It does **not** write the brain or the shared safety rules itself: those are borrowed from `robot_agent` and `robot_body` (step 5).*</sub>

Robot thật **chưa** có trình khởi động trong repo này: `make run` không có `SIM` bị từ chối và không chạm gì. Chỉ có mô phỏng chạy được.

<sub>*The real robot has **no** launcher in this repo yet: `make run` without `SIM` is refused and touches nothing. Only the simulation runs.*</sub>

🔗 **Mã nguồn / Code:** [purpose and run rules, `CLAUDE.md`](../../CLAUDE.md#L1-L9) ·
[`README.md`](../../README.md#L1-L22) ·
[the one declaration, `robot.yaml`](../../robot.yaml#L1-L8)

## 2. Bức tranh lớn / The big picture

Đọc hình từ trái sang phải. Bảng điều khiển (dashboard) gọi API ở cổng **21021**. API chạy các kỹ năng; kỹ năng gọi **scene server** (máy chủ cảnh) ở cổng **22021**; scene server chạy MuJoCo.

<sub>*Read the figure from left to right. The dashboard calls the API on port **21021**. The API runs the skills; a skill calls the **scene server** on port **22021**; the scene server runs MuJoCo.*</sub>

![Who calls whom: dashboard, robot_agent API, 17 skills, scene server, MuJoCo, Isaac and the real robot](img/en/00_big_picture.svg)

Bốn số cổng cần nhớ. Số 21020 và 21022 chỉ là chỗ dành sẵn, bạn **không** mở chúng khi làm các trang này.

<sub>*Four port numbers to remember. 21020 and 21022 are only reserved places; you do **not** open them in these pages.*</sub>

| Cổng<br><sub>*Port*</sub> | Là gì<br><sub>*What it is*</sub> |
|---|---|
| 21020 | API của robot thật: chưa có trình khởi động, bị từ chối<br><sub>*the real robot's API: no launcher yet, refused*</sub> |
| 21021 | API của mô phỏng MuJoCo (cả hai bản ROS humble và jazzy)<br><sub>*the API of the MuJoCo simulation (both ROS releases, humble and jazzy)*</sub> |
| 21022 | API của mô phỏng Isaac<br><sub>*the API of the Isaac simulation*</sub> |
| 22021 | scene server của MuJoCo (Isaac dùng 22022)<br><sub>*the scene server of MuJoCo (Isaac uses 22022)*</sub> |

Hai số mặc định nằm trong code: API `21021` và scene `22021`. Makefile mới là nơi chọn số thật khi chạy, theo chế độ `SIM`.

<sub>*Two defaults sit in the code: API `21021` and scene `22021`. The Makefile is what picks the real numbers at run time, by the `SIM` mode.*</sub>

🔗 **Mã nguồn / Code:** [`DEFAULT_API_PORT` in `serve.py`](../../aiworker_robot/serve.py#L23-L24) ·
[`DEFAULT_SCENE_PORT` in `site.py`](../../aiworker_robot/site.py#L14-L14) ·
[the port table in `make help`](../../Makefile#L62-L68) ·
[`docs/api.md`, the API and the scene server](../api.md#L3-L11)

## 3. Mỗi thư mục một dòng / Every folder in one line

Năm thư mục đáng biết. Cột cuối cho biết nơi đọc thêm.

<sub>*Five folders are worth knowing. The last column says where to read more.*</sub>

| Thư mục<br><sub>*Folder*</sub> | Một dòng<br><sub>*One line*</sub> | Đọc thêm<br><sub>*Read more*</sub> |
|---|---|---|
| `aiworker_robot/` | code Python của robot: `serve.py` (API), `service.py` (cửa HTTP), `site.py` (cấu hình site), `skills/` (kỹ năng), `configs/` (bảng kỹ năng, thẻ AI, nhãn)<br><sub>*the robot's Python code: `serve.py` (API), `service.py` (HTTP door), `site.py` (site config), `skills/` (skills), `configs/` (skill table, AI cards, labels)*</sub> | [docs/motion_skills.md](../motion_skills.md), [docs/pick_place.md](../pick_place.md) |
| `sim/` | cảnh MuJoCo (`scenes/`), scene server (`scripts/`), docker, mô hình robot (`models.yaml`)<br><sub>*MuJoCo scenes (`scenes/`), the scene server (`scripts/`), docker, the robot models (`models.yaml`)*</sub> | [docs/scenes.md](../scenes.md), [docs/containers.md](../containers.md) |
| `profile/` | hồ sơ `ffw_bg2.yaml`: khớp, giới hạn, mỗi số có `sourced` hoặc `assumed`<br><sub>*the profile `ffw_bg2.yaml`: joints, limits, each number marked `sourced` or `assumed`*</sub> | [docs/profiles.md](../profiles.md) |
| `variants/` | ba biến thể robot; chỉ `ffw_bg2` chạy được, `ffw_sg2` và `ffw_sh5` là khung (skeleton)<br><sub>*three robot variants; only `ffw_bg2` runs, `ffw_sg2` and `ffw_sh5` are skeletons*</sub> | [docs/ROBOT_CARD.md](../ROBOT_CARD.md) |
| `tests/` | 95 tệp `test_*.py`, chạy bằng `make test`; chặn cả việc chạm vào cổng đang chạy<br><sub>*95 `test_*.py` files, run by `make test`; they also block any touch of a running port*</sub> | [34_tests_fakes_live.md](34_tests_fakes_live.md) |

Còn ba thứ ở gốc repo: `robot.yaml` (khai báo duy nhất, mọi biến thể kế thừa từ đó), `Makefile` cùng `mk/` (các lệnh), và `docs/` (tài liệu tham khảo).

<sub>*Three more things at the root: `robot.yaml` (the one declaration, every variant extends it), the `Makefile` with `mk/` (the commands), and `docs/` (reference notes).*</sub>

Biến thể chạy được chỉ có `ffw_bg2`. Nếu bạn gõ `make run ROBOT=ffw_sg2`, lệnh bị từ chối vì khai báo ghi `status: skeleton`.

<sub>*Only `ffw_bg2` runs. If you type `make run ROBOT=ffw_sg2`, it is refused because the declaration says `status: skeleton`.*</sub>

🔗 **Mã nguồn / Code:** [skill table `SKILL_CONFIGS`](../../aiworker_robot/configs/skills_config.py#L6-L24) ·
[`AiworkerService`](../../aiworker_robot/service.py#L55-L62) ·
[`write_site`](../../aiworker_robot/site.py#L34-L40) ·
[the scenes table](../scenes.md#L5-L9) ·
[`models.yaml`](../../sim/models.yaml#L10-L23) ·
[`variants/ffw_sg2.yaml`](../../variants/ffw_sg2.yaml#L1-L6) ·
[profile header](../../profile/ffw_bg2.yaml#L1-L5)

## 4. Ba thẻ AI / The three AI cards

Robot cần mô hình AI để hiểu lời nói, nhìn ảnh và tìm vật. Mô hình không nằm trong repo này. Repo chỉ khai báo **ba thẻ**; người dùng sửa địa chỉ trong dashboard.

<sub>*The robot needs AI models to understand speech, read pictures and find objects. The models are not in this repo. The repo only declares **three cards**; the user edits the addresses in the dashboard.*</sub>

| Thẻ<br><sub>*Card*</sub> | Dùng để<br><sub>*Used for*</sub> | Địa chỉ mặc định<br><sub>*Default address*</sub> |
|---|---|---|
| `vlm` | hiểu ảnh và lệnh (thẻ bắt buộc của mọi robot; tên cũ `llm` vẫn dùng được)<br><sub>*understands pictures and commands (the mandatory card of every robot; the old name `llm` still works)*</sub> | `localhost:11434` (ollama) |
| `stt` | chuyển giọng nói thành chữ<br><sub>*speech to text*</sub> | `localhost:8000` |
| `detector` | tìm vật theo từ mở (kỹ năng `find`, `pick`)<br><sub>*finds objects by open words (skills `find`, `pick`)*</sub> | `localhost:11435` (grounded-sam) |

Xóa thẻ `detector` thì `find`, `pick`, `place` trả lời "not configured" và **không** di chuyển gì. Đây là cách thiếu dữ liệu thì tính năng tự tắt.

<sub>*Delete the `detector` card and `find`, `pick` and `place` answer "not configured" and move **nothing**. This is how missing data switches a feature off.*</sub>

Các địa chỉ trên là dịch vụ dùng chung trên máy (ollama, vision server). Các trang thực hành **không** gọi chúng; chúng dùng bản giả (fake).

<sub>*The addresses above are shared services on the machine (ollama, the vision server). The practice pages do **not** call them; they use fakes.*</sub>

🔗 **Mã nguồn / Code:** [`AI_CARDS`](../../aiworker_robot/configs/tasks.py#L15-L24) ·
[the `detector` card and `find`](../pick_place.md#L46-L50) ·
[the guard that blocks real ports in tests](../../tests/test_offline_guard.py#L24-L24)

## 5. Thừa hưởng từ đâu / What it inherits

Gói robot mỏng vì mượn hai repo. `robot_agent` là **bộ não** (kế hoạch, chạy kỹ năng, API, thẻ AI). `robot_body` là **thân** (giới hạn khớp, kiểm an toàn, cửa HTTP, lệnh `make run`). Hai repo này có trang giải thích riêng.

<sub>*The robot package is thin because it borrows from two repos. `robot_agent` is the **brain** (planning, running skills, the API, AI cards). `robot_body` is the **body** (joint limits, safety checks, the HTTP door, the `make run` commands). Both have their own explanation pages.*</sub>

| Mượn gì<br><sub>*What is borrowed*</sub> | Từ đâu<br><sub>*From where*</sub> | Trang giải thích<br><sub>*Explanation page*</sub> |
|---|---|---|
| API, vòng lặp kế hoạch, thẻ AI<br><sub>*the API, the planning loop, AI cards*</sub> | `robot_agent` | `robot_agent/docs/explain/00_start_here.md`, `14_api_and_dashboard.md`, `22_ai_cards.md` |
| hợp đồng `RobotAdapter` và `Manifest`<br><sub>*the `RobotAdapter` and `Manifest` contract*</sub> | `robot_agent` | `robot_agent/docs/explain/10_contract.md` |
| hồ sơ robot, giới hạn khớp<br><sub>*the robot profile, joint limits*</sub> | `robot_body` | `robot_body/docs/explain/01_robot_profile.md` |
| backend MuJoCo, kiểm an toàn, chốt dừng khẩn<br><sub>*the MuJoCo backend, safety checks, the emergency-stop latch*</sub> | `robot_body` | `robot_body/docs/explain/02_backend.md`, `31_code_safety.md` |
| cửa HTTP, khởi động API, `make run` / `make terminate`<br><sub>*the HTTP door, API start-up, `make run` / `make terminate`*</sub> | `robot_body` | `robot_body/docs/explain/00_start_here.md` |

Cách mượn nằm trong vài dòng đáng nhớ. `serve.py` import `robot_body.launch` để khởi động; `service.py` kế thừa `RobotService` của `robot_body`; `adapter.py` kế thừa `NamemapAdapter` của `robot_agent`. Chiều ngược lại không có: lõi `robot_agent` không biết tên robot này.

<sub>*The borrowing shows in a few lines. `serve.py` imports `robot_body.launch` to start; `service.py` extends `RobotService` of `robot_body`; `adapter.py` extends `NamemapAdapter` of `robot_agent`. The opposite direction does not exist: the `robot_agent` core does not know this robot's name.*</sub>

Hai repo kia nằm cạnh repo này (hoặc đặt biến `ROBOT_BODY_DIR`). Không có `robot_body`, `make test` vẫn chạy nhưng các test về Makefile bị bỏ qua và `make ci` thất bại.

<sub>*The two other repos sit next to this one (or set `ROBOT_BODY_DIR`). Without `robot_body`, `make test` still runs but the Makefile tests are skipped and `make ci` fails.*</sub>

🔗 **Mã nguồn / Code:** [`serve.py` imports](../../aiworker_robot/serve.py#L17-L21) ·
[`service.py` imports](../../aiworker_robot/service.py#L15-L22) ·
[`Adapter`](../../aiworker_robot/configs/adapter.py#L7-L21) ·
[how `ROBOT_BODY_DIR` is found](../../Makefile#L8-L11) ·
[what is shared and what is declared here](../../CLAUDE.md#L5-L7)

## 6. Bạn phải thấy / You should see

Chạy một lệnh chỉ đọc file: nó liệt kê biến thể, bảng kỹ năng, thẻ AI, cổng mặc định và cảnh. Không cần docker, ROS hay mạng, và **không** mở cổng nào. Lệnh (chạy ở gốc repo, `robot_body` nằm cạnh):

<sub>*Run one command that only reads files: it lists the variants, the skill table, the AI cards, the default ports and the scenes. No docker, ROS or network is needed, and it opens **no** port. The command (run at the repo root, with `robot_body` next to it):*</sub>

**Dự đoán trước khi chạy / Prediction:** 3 biến thể (1 supported, 2 skeleton); 16 kỹ năng (khớp với `docs/api.md`); 3 thẻ AI; cổng 21021 và 22021; 3 cảnh.

<sub>*Prediction before the run: 3 variants (1 supported, 2 skeletons); 16 skills (matching `docs/api.md`); 3 AI cards; ports 21021 and 22021; 3 scenes.*</sub>

```text
$ PYTHONPATH=.:../robot_body python -B docs/explain/tools/start_demo.py
variant ffw_bg2  status=supported extends=../robot.yaml
variant ffw_sg2  status=skeleton  extends=../robot.yaml
variant ffw_sh5  status=skeleton  extends=../robot.yaml
skills in SKILL_CONFIGS: 17; in manifest.yaml: 17; same set: True
card vlm      kind=vlms    server=http://127.0.0.1:11434
card stt      kind=voices  server=http://127.0.0.1:8000
card detector kind=visions server=http://127.0.0.1:11435
API default port: 21021 | scene default port: 22021
scenes: ['bin_sorting', 'shelf_to_cart_box', 'workbench_pick_place']
profile ffw_bg2 loads; top-level keys: 13
```

**Dự đoán sai một chỗ:** tôi đoán 16 kỹ năng, kết quả là **17**. Thêm `move_to` (robot không có bánh nên nó chỉ gọi tên một chỗ, không di chuyển). `docs/api.md` vẫn ghi 16: xem mục "Chỗ thực tế khác ý tưởng". Ngoài ra, bảng và manifest khớp nhau (cùng một tập tên). Lần chạy này dùng Python 3 trong môi trường `sym` ngày 07-12-2026.

<sub>*The prediction was wrong in one place: I guessed 16 skills, the result is **17**. The extra one is `move_to` (the robot has no wheels, so it only names a place and moves nothing). `docs/api.md` still says 16: see "Where reality does not match the idea". The table and the manifest agree (the same set of names). This run used Python 3 of the `sym` environment on 2026-12-07.*</sub>

**Nếu không thấy** (ba lỗi hay gặp):

<sub>***If you do not see it** (three common failures):*</sub>

1. `ModuleNotFoundError: No module named 'robot_body'`: `robot_body` không nằm cạnh repo hoặc chưa đưa vào `PYTHONPATH`. Đã gặp thật khi bỏ `PYTHONPATH`.<br><sub>*`robot_body` is not next to the repo or not on `PYTHONPATH`. Seen for real when `PYTHONPATH` is left out.*</sub>
2. `ModuleNotFoundError: No module named 'yaml'`: Python bạn dùng thiếu PyYAML. **Chưa chạy** để thấy chữ này; đây là suy từ dòng `import yaml` đầu script.<br><sub>*The Python you use has no PyYAML. **Not run** to see this text; it is inferred from the `import yaml` line at the top of the script.*</sub>
3. Số kỹ năng khác 17 hay thẻ khác 3: ai đó đã sửa `skills_config.py` hoặc `tasks.py`. Đó không phải lỗi môi trường mà là thay đổi code; xem `git log` của hai tệp.<br><sub>*A skill count other than 17 or a card count other than 3: somebody changed `skills_config.py` or `tasks.py`. That is a code change, not an environment fault; read `git log` of the two files.*</sub>

Sau khi thấy đúng, thử một nhóm test nhỏ (bốn tệp, khoảng 2 giây, **không** phải cả `make test`):

<sub>*After you see the right output, try a small group of tests (four files, about 2 seconds, **not** the whole `make test`):*</sub>

```text
$ PYTHONPATH=.:../robot_body:../robot_agent python -B -m pytest -q -p no:cacheprovider \
    tests/test_declaration.py tests/test_serve_port.py tests/test_profile.py tests/test_skill_contract.py
33 passed in 2.27s
```

🔗 **Mã nguồn / Code:** [`start_demo.py`](tools/start_demo.py#L1-L6) ·
[`tests/test_declaration.py`](../../tests/test_declaration.py#L20-L30) ·
[`tests/test_serve_port.py`](../../tests/test_serve_port.py#L1-L12)

## 7. Nhìn lại / Looking back

- `aiworker_robot` là **gói robot** mỏng cho ROBOTIS AI Worker; chỉ mô phỏng MuJoCo chạy được, robot thật chưa có launcher.<br><sub>*`aiworker_robot` is a thin **robot package** for the ROBOTIS AI Worker; only the MuJoCo simulation runs, the real robot has no launcher.*</sub>

- Đường đi: dashboard, API **21021**, kỹ năng, scene server **22021**, MuJoCo. Cổng 21020 (thật) và 21022 (Isaac) chỉ là chỗ dành sẵn.<br><sub>*The path: dashboard, API **21021**, skills, scene server **22021**, MuJoCo. Ports 21020 (real) and 21022 (Isaac) are only reserved places.*</sub>

- Ba thẻ AI (`vlm`, `stt`, `detector`) là cấu hình; bỏ `detector` thì `find` / `pick` / `place` không làm gì. Não mượn `robot_agent`, thân mượn `robot_body`.<br><sub>*Three AI cards (`vlm`, `stt`, `detector`) are settings; drop `detector` and `find` / `pick` / `place` do nothing. The brain is borrowed from `robot_agent`, the body from `robot_body`.*</sub>

### Tự hỏi / Ask yourself

1. Bạn mở dashboard và thêm robot `http://localhost:21021`. Dịch vụ nào đang nghe cổng 21021, và dịch vụ nào đứng sau nó ở cổng 22021?<br><sub>*You open the dashboard and add the robot `http://localhost:21021`. Which service listens on port 21021, and which stands behind it on 22021?*</sub>

   <details><summary>Đáp án / Answers</summary>

   21021 là API của `robot_agent` (khởi động bằng `python -m aiworker_robot.serve`); kỹ năng của repo này gọi scene server ở 22021, nơi MuJoCo chạy.

   <sub>*21021 is the `robot_agent` API (started by `python -m aiworker_robot.serve`); this repo's skills call the scene server on 22021, where MuJoCo runs.*</sub>

   </details>

2. Bạn xóa thẻ `detector` trong dashboard rồi bảo robot nhặt khối. Chuyện gì xảy ra, và robot có cử động không?<br><sub>*You delete the `detector` card in the dashboard and tell the robot to pick the block. What happens, and does the robot move?*</sub>

   <details><summary>Đáp án / Answers</summary>

   `find` trả lời "not configured" (mã `unsupported`); `pick` và `place` thất bại với cùng lý do **trước khi** di chuyển, nên robot không cử động.

   <sub>*`find` answers "not configured" (code `unsupported`); `pick` and `place` fail with the same reason **before** anything moves, so the robot does not move.*</sub>

   </details>

3. Bạn gõ `make run ROBOT=ffw_sh5`. Nó chạy hay bị từ chối, và tệp nào cho biết điều đó?<br><sub>*You type `make run ROBOT=ffw_sh5`. Does it run or is it refused, and which file tells you?*</sub>

   <details><summary>Đáp án / Answers</summary>

   Bị từ chối: `variants/ffw_sh5.yaml` ghi `status: skeleton` (chưa có khả năng bàn tay năm ngón). Chỉ `ffw_bg2` là `supported`. Phần "bị từ chối" lấy từ lời ghi trong tệp, **chưa chạy** lệnh `make run` để xác nhận.

   <sub>*Refused: `variants/ffw_sh5.yaml` says `status: skeleton` (no five-finger hand capability yet). Only `ffw_bg2` is `supported`. The "refused" part comes from what the file says; the `make run` command was **not run** to confirm it.*</sub>

   </details>

### Chỗ thực tế khác ý tưởng / Where reality does not match the idea

Ý tưởng là "một repo mỏng, mọi thứ rõ ràng". Đọc code thấy:

<sub>*The idea is "one thin repo, everything clear". Reading the code shows:*</sub>

1. **Tài liệu lệch số kỹ năng.** `docs/api.md` ghi 16 kỹ năng; bảng `SKILL_CONFIGS` và manifest đều có 17 (thêm `move_to`). Lỗi nhỏ, chưa sửa vì trang này chỉ viết tài liệu.<br><sub>***Docs disagree on the skill count.** `docs/api.md` says 16 skills; the `SKILL_CONFIGS` table and the manifest both have 17 (`move_to` is extra). A small error, not fixed because this page only writes documentation.*</sub>

   ([api.md](../api.md#L17-L17) · [`SKILL_CONFIGS`](../../aiworker_robot/configs/skills_config.py#L6-L24))

2. **Số cổng nằm ở nhiều nơi.** 21021 và 22021 xuất hiện trong `serve.py`, `site.py`, `_motion_client.py`, `Makefile` và nhiều test, mỗi nơi một lần viết tay. Nếu đổi số, phải sửa nhiều chỗ; chưa đếm hết.<br><sub>***Port numbers live in many places.** 21021 and 22021 appear in `serve.py`, `site.py`, `_motion_client.py`, the `Makefile` and many tests, each written by hand. A changed number means many edits; not fully counted.*</sub>

   ([`serve.py`](../../aiworker_robot/serve.py#L23-L24) · [`site.py`](../../aiworker_robot/site.py#L14-L14) · [`_motion_client.py`](../../aiworker_robot/skills/_motion_client.py#L16-L16))

3. **Hồ sơ ghi hai nơi.** Giới hạn khớp có trong `robot.yaml` và trong `profile/ffw_bg2.yaml`; một test giữ hai bản bằng nhau thay vì có một bản duy nhất.<br><sub>***The profile facts are written twice.** Joint limits are in `robot.yaml` and in `profile/ffw_bg2.yaml`; a test keeps the two equal instead of having one single copy.*</sub>

   ([`robot.yaml`](../../robot.yaml#L1-L5) · [`profile/ffw_bg2.yaml`](../../profile/ffw_bg2.yaml#L1-L5))

4. **Địa chỉ thẻ AI viết cứng trong code.** `AI_CARDS` ghi sẵn `localhost:11434`, `8000`, `11435` và tên mô hình; chúng được gắn nhãn là chọn của chủ repo (`assumed`), không phải sự thật về robot.<br><sub>***AI card addresses are hard-coded.** `AI_CARDS` holds `localhost:11434`, `8000`, `11435` and the model names; they are labelled as the owner's choice (`assumed`), not a fact about the robot.*</sub>

   ([`AI_CARDS`](../../aiworker_robot/configs/tasks.py#L11-L24))

Chưa chạy cho trang này: docker, MuJoCo, Isaac, robot thật, `make run`, `make test` đầy đủ, mọi cổng 21020-21022 và 22021. Chưa kiểm: lệnh `make run ROBOT=ffw_sg2` có thật sự bị từ chối không (chỉ đọc tệp biến thể). Chưa chạy đọc thử bởi người mới.

<sub>*Not run for this page: docker, MuJoCo, Isaac, the real robot, `make run`, the full `make test`, any of the ports 21020-21022 and 22021. Not checked: whether `make run ROBOT=ffw_sg2` is really refused (only the variant file was read). The newcomer read was not done.*</sub>

---

## Phụ lục: tra trong code / Appendix: find it in the code

| Ý trong bài<br><sub>*Idea in this text*</sub> | Tên trong code<br><sub>*Name in code*</sub> | Tệp và dòng<br><sub>*File and lines*</sub> |
|---|---|---|
| bảng kỹ năng<br><sub>*the skill table*</sub> | `SKILL_CONFIGS` | [`configs/skills_config.py:6-24`](../../aiworker_robot/configs/skills_config.py#L6-L24) |
| ba thẻ AI<br><sub>*the three AI cards*</sub> | `AI_CARDS` | [`configs/tasks.py:15-24`](../../aiworker_robot/configs/tasks.py#L15-L24) |
| cổng API mặc định<br><sub>*the default API port*</sub> | `DEFAULT_API_PORT` | [`serve.py:23-24`](../../aiworker_robot/serve.py#L23-L24) |
| cổng scene mặc định<br><sub>*the default scene port*</sub> | `DEFAULT_SCENE_PORT` | [`site.py:14`](../../aiworker_robot/site.py#L14-L14) |
| khởi động API<br><sub>*API start-up*</sub> | `main` | [`serve.py:48-62`](../../aiworker_robot/serve.py#L48-L62) |
| cửa HTTP của robot<br><sub>*the robot's HTTP door*</sub> | `AiworkerService` | [`service.py:55-62`](../../aiworker_robot/service.py#L55-L62) |
| cầu nối với robot_agent<br><sub>*the bridge to robot_agent*</sub> | `Adapter` | [`configs/adapter.py:16-21`](../../aiworker_robot/configs/adapter.py#L16-L21) |
| khai báo duy nhất<br><sub>*the one declaration*</sub> | `robot.yaml` | [`robot.yaml:1-8`](../../robot.yaml#L1-L8) |
| biến thể chưa làm<br><sub>*an unbuilt variant*</sub> | `ffw_sg2` | [`variants/ffw_sg2.yaml:1-6`](../../variants/ffw_sg2.yaml#L1-L6) |
| bản đồ mô hình robot<br><sub>*the robot model map*</sub> | `models.yaml` | [`sim/models.yaml:10-23`](../../sim/models.yaml#L10-L23) |
| chặn cổng thật trong test<br><sub>*real ports blocked in tests*</sub> | `SERVICE_PORTS` | [`tests/test_offline_guard.py:24`](../../tests/test_offline_guard.py#L24-L24) |
| bảng cổng trong `make help`<br><sub>*the port table in `make help`*</sub> | `help` | [`Makefile:62-68`](../../Makefile#L62-L68) |

Kiểm link của trang này: `python docs/explain/tools/check_links.py docs/explain/00_start_here.md`

<sub>*Check the links of this page: `python docs/explain/tools/check_links.py docs/explain/00_start_here.md`*</sub>

Link là đường dẫn tương đối trên máy. Số dòng đúng tại thời điểm viết (07-12-2026).

<sub>*Links are relative paths on your machine. Line numbers are correct at the time of writing (2026-12-07).*</sub>
