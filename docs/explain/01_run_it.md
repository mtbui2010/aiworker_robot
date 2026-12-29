# `aiworker_robot`, chạy thử: `make install`, `make run`, `make terminate-mujoco`

# `aiworker_robot`, run it: `make install`, `make run`, `make terminate-mujoco`

Bạn có repo trong tay và muốn thấy robot mô phỏng chạy. Trang này dạy **ba lệnh** và cách đọc **dòng cuối** mà lệnh thứ hai in ra. Mỗi bước chỉ thêm **một** ý mới.

<sub>*You have the repo and you want to see the simulated robot run. This page teaches **three commands** and how to read the **last line** that the second one prints. Each step adds only **one** new idea.*</sub>

Trang này **không chạy docker và không chạy mô phỏng**. Các lệnh `make install`, `make run SIM=mujoco`, `make terminate-mujoco` được đọc từ Makefile và tài liệu, nên được ghi là **chưa chạy (not run)**. Chỉ có hai thứ đã chạy thật: `make -n` (in lệnh, không thi hành) và hai lệnh bị từ chối từ sớm trong [`tools/run_it_demo.py`](tools/run_it_demo.py).

<sub>*This page **did not run docker and did not run the simulator**. The commands `make install`, `make run SIM=mujoco` and `make terminate-mujoco` are read from the Makefile and the docs, so they are marked **not run**. Only two things really ran: `make -n` (prints the commands, does not execute them) and two commands that are refused early, in [`tools/run_it_demo.py`](tools/run_it_demo.py).*</sub>

| Bước<br><sub>*Step*</sub> | Câu hỏi<br><sub>*Question*</sub> |
|---|---|
| [1](#1-bức-tranh-ba-lệnh--the-picture-three-commands) | Ba lệnh nối với nhau thế nào?<br><sub>*How do the three commands fit?*</sub> |
| [2](#2-make-install-dựng-chỗ-chạy--make-install-builds-the-place-to-run) | `make install` làm gì?<br><sub>*What does `make install` do?*</sub> |
| [3](#3-make-run-simmujoco-khởi-động-hai-máy-chủ--make-run-simmujoco-starts-two-servers) | `make run SIM=mujoco` làm gì, theo thứ tự nào?<br><sub>*What does `make run SIM=mujoco` do, in which order?*</sub> |
| [4](#4-đọc-running-và-failed--reading-running-and-failed) | Dòng cuối nói gì?<br><sub>*What does the last line say?*</sub> |
| [5](#5-make-terminate-mujoco-dừng-đúng-cái-mình-đã-bật--make-terminate-mujoco-stops-what-we-started) | Dừng bằng cách nào?<br><sub>*How do I stop it?*</sub> |
| [6](#6-mỗi-từ-make-một-dòng--every-make-word-in-one-line) | Mỗi từ `make` là gì?<br><sub>*What is each `make` word?*</sub> |
| [7](#7-bạn-phải-thấy--you-should-see) | Tôi phải thấy gì, và nếu không thấy?<br><sub>*What must I see, and if not?*</sub> |
| [8](#8-chỗ-thực-tế-không-khớp-với-ý-tưởng--where-reality-does-not-match-the-idea) | Chỗ nào khác với ý tưởng?<br><sub>*Where does reality differ?*</sub> |
| [9](#9-nhìn-lại--looking-back) | Nhớ được gì?<br><sub>*What should you remember?*</sub> |

## Trước khi bắt đầu: ba từ cần biết / Before you start: three words

- **Container (hộp chạy):** một "máy ảo nhẹ" của docker. Trong hộp có ROS 2 và mọi thư viện. Tên hộp là `aiworker_humble` (hoặc `aiworker_jazzy`).<br><sub>*Container: a light "virtual machine" of docker. It holds ROS 2 and every library. The box is named `aiworker_humble` (or `aiworker_jazzy`).*</sub>
- **Hai máy chủ (server):** `make run` bật **hai** chương trình trong hộp: máy chủ **cảnh (scene)** giữ thế giới MuJoCo (cổng `22021`), và máy chủ **API** để chương trình khác ra lệnh cho robot (cổng `21021`).<br><sub>*Two servers: `make run` starts **two** programs in the box: the **scene** server that holds the MuJoCo world (port `22021`), and the **API** server that other programs use to command the robot (port `21021`).*</sub>
- **Phán quyết (verdict):** dòng cuối của `make run`, hoặc `RUNNING` hoặc `FAILED`. Nó **được kiểm tra**, không phải lời hứa.<br><sub>*Verdict: the last line of `make run`, either `RUNNING` or `FAILED`. It is **checked**, not hoped for.*</sub>

## 1. Bức tranh: ba lệnh / The picture: three commands

Bạn gõ ba lệnh theo thứ tự: dựng chỗ chạy, bật, tắt. Lệnh thứ hai kết thúc bằng một dòng cho biết nó có thật sự chạy hay không.

<sub>*You type three commands in order: build the place to run, switch on, switch off. The second one ends with a line that says whether it really runs.*</sub>

![The three commands: install, run, the verdict line, terminate](img/en/01_run_flow.svg)

Ba lệnh có trong [README](../../README.md#L15-L19). Phần lớn công việc không nằm trong repo này mà nằm trong repo `robot_body` (các tệp `mk/robot.mk`, `mk/sim_flow.mk`, `mk/run_verdict.mk`). Repo này chỉ khai báo: tên hộp, cổng, cảnh nào, kiểm tra gì. Vì thế Makefile của repo này ngắn, và báo lỗi rõ nếu không tìm thấy `robot_body`.

<sub>*The three commands are in the [README](../../README.md#L15-L19). Most of the work is not in this repo but in the `robot_body` repo (its files `mk/robot.mk`, `mk/sim_flow.mk`, `mk/run_verdict.mk`). This repo only declares: the box name, the ports, which scene, what to check. That is why this Makefile is short, and why it fails with a clear message when `robot_body` is not found.*</sub>

🔗 **Mã nguồn / Code:** [the Makefile: where `robot_body` is found and the verdict is wired](../../Makefile#L8-L17) ·
[the shared parts it includes](../../Makefile#L40-L61)

## 2. `make install` dựng chỗ chạy / `make install` builds the place to run

Lần đầu, máy bạn chưa có hộp. `make install` tạo nó. Dự đoán trước (từ tài liệu): nó dựng **ảnh (image)** `aiworker:humble` (khoảng 3 GB), tạo hộp `aiworker_humble`, rồi tạo môi trường Python `aiworker_venv` **bên trong hộp**. Lệnh này **chưa chạy (not run)**.

<sub>*The first time, your machine has no box. `make install` creates it. Prediction first (from the docs): it builds the **image** `aiworker:humble` (about 3 GB), creates the box `aiworker_humble`, then makes the Python environment `aiworker_venv` **inside the box**. This command was **not run**.*</sub>

Điều tôi đã chạy là `make -n install`. Nó chỉ in lệnh, không thi hành. Kết quả: **một** lệnh dài, gọi `container.sh install` của `robot_body`, kèm danh sách biến như `IMAGE="aiworker:humble"`, `SIM_CONTAINER="aiworker_humble"`, `SIM_IMAGE_SIZE="about 3 GB"`. Dự đoán đúng: Makefile chỉ **khai báo**, việc thật do `robot_body`.

<sub>*What I did run is `make -n install`. It only prints the command and does not execute it. Result: **one** long command that calls `container.sh install` of `robot_body`, with a list of variables such as `IMAGE="aiworker:humble"`, `SIM_CONTAINER="aiworker_humble"`, `SIM_IMAGE_SIZE="about 3 GB"`. The prediction was right: the Makefile only **declares**, `robot_body` does the work.*</sub>

Thêm `SIM=mujoco` thì có thêm `mujoco_venv` (khoảng 0,5 GB cả hai venv). Nếu bạn quên `make install`, `make run` tự cài những gì còn thiếu (bước 3), chỉ chậm hơn lần đầu.

<sub>*Adding `SIM=mujoco` also makes `mujoco_venv` (about 0.5 GB for both venvs). If you forget `make install`, `make run` installs what is missing (step 3), just slower the first time.*</sub>

🔗 **Mã nguồn / Code:** [`venv-aiworker`, the target behind plain `make install`](../../mk/container.mk#L56-L61) ·
[names and sizes](../../mk/container.mk#L15-L38) ·
[what `install` does, in words](../../docs/commands.md#L23)

## 3. `make run SIM=mujoco` khởi động hai máy chủ / `make run SIM=mujoco` starts two servers

Thiếu `SIM=...` thì `make run` hiểu là **robot thật** và từ chối (bước 4). Có `SIM=mujoco` thì nó chạy một chuỗi bước **theo thứ tự cố định**, mỗi bước là một dòng trong cùng một công thức (recipe) nên `make -j` không đảo thứ tự được.

<sub>*Without `SIM=...`, `make run` means the **real robot** and refuses (step 4). With `SIM=mujoco` it runs a chain of steps **in a fixed order**; each step is a line of the same recipe, so `make -j` cannot reorder them.*</sub>

Dự đoán: kiểm tra khai báo robot, tải mô hình (nếu thiếu), đảm bảo hộp, dừng lần chạy cũ, kiểm tra cổng, rồi bật hai máy chủ. Tôi chạy `make -n run SIM=mujoco` và đọc thứ tự các lệnh (kết quả này đúng với dự đoán, chỉ có thêm một lệnh `guard` kiểm tra hộp ở đầu):

<sub>*Prediction: check the robot declaration, download the model (if missing), make sure the box exists, stop the old run, check the ports, then start the two servers. I ran `make -n run SIM=mujoco` and read the order of the commands (the result matches, with one extra `guard` command that checks the box at the start):*</sub>

| # | Việc<br><sub>*What*</sub> | Lệnh trong `make -n`<br><sub>*Command seen in `make -n`*</sub> |
|---|---|---|
| 1 | Robot khai báo có hợp lệ không<br><sub>*Is the declared robot valid?*</sub> | `python3 -m robot_body.unified.declaration robot.yaml --robot ffw_bg2 --backend mujoco` |
| 2 | Docker có trả lời không<br><sub>*Does docker answer?*</sub> | `container.sh guard` |
| 3 | Tải mô hình robot một lần<br><sub>*Download the robot model once*</sub> | `make ... fetch-models` rồi `bash sim/scripts/fetch_models.sh` |
| 4 | Đảm bảo hộp và hai venv<br><sub>*Make sure the box and the two venvs exist*</sub> | `container.sh ensure-mujoco` |
| 5 | Dừng lần chạy cũ của chính mình<br><sub>*Stop our own previous run*</sub> | `docker exec ... run_scene.sh stop` |
| 6 | Cổng `22021` và `21021` có ai khác giữ không<br><sub>*Does anybody else hold ports `22021` and `21021`?*</sub> | `python3 -m robot_body.ports.owner kill --ask --port <p>` |
| 7 | Bật máy chủ cảnh và API<br><sub>*Start the scene server and the API*</sub> | `docker exec ... run_scene.sh start` |

Nhiều thứ có thể chỉnh trên dòng lệnh: `SCENE=` (cảnh, mặc định `workbench_pick_place`), `PORT=`, `ROS_DISTRO=humble|jazzy`, `MOTION=0` (tắt việc đọc và điều khiển khớp), `FETCH_MODELS=0` (không tải), `AUTO_INSTALL=0` (chỉ kiểm tra, không cài gì). `MOTION` mặc định **bật** khi chạy bằng `make run`, và chỉ mở trên `localhost` (chỉ máy bạn).

<sub>*Many things can be set on the command line: `SCENE=` (the scene, default `workbench_pick_place`), `PORT=`, `ROS_DISTRO=humble|jazzy`, `MOTION=0` (turn off joint reads and moves), `FETCH_MODELS=0` (no download), `AUTO_INSTALL=0` (only check, install nothing). `MOTION` is **on** by default under `make run`, and it is open only on `localhost` (this machine only).*</sub>

Lần chạy đầu **chậm** và **cần mạng**: nó dựng ảnh, chạy pip và tải mô hình. Tôi **chưa** đo thời gian này.

<sub>*The first run is **slow** and **needs the network**: it builds the image, runs pip and downloads the model. I have **not** measured that time.*</sub>

🔗 **Mã nguồn / Code:** [hooks of the run flow: `SIM_PRE_mujoco`, `SIM_PORTS_mujoco`](../../mk/mujoco.mk#L55-L63) ·
[`declared-robot`](../../mk/mujoco.mk#L38-L40) ·
[what `run` does, in words](../../docs/commands.md#L36) ·
[the port guard, in words](../../docs/commands.md#L38)

## 4. Đọc RUNNING và FAILED / Reading RUNNING and FAILED

`make run` không chỉ in "đã bật". Nó chạy lại chính nó **dưới một công cụ phán quyết**, rồi hỏi hai máy chủ: API trả lời ở `/skills` chưa, máy chủ cảnh trả lời ở `/health` chưa. Chỉ khi **cả hai** trả lời thì dòng cuối mới là `RUNNING`. Quá 30 giây không trả lời thì là `FAILED`.

<sub>*`make run` does not just print "started". It runs itself again **under a verdict tool**, then asks both servers: does the API answer at `/skills`, does the scene server answer at `/health`. Only when **both** answer is the last line `RUNNING`. No answer after 30 seconds gives `FAILED`.*</sub>

Dạng của dòng, lấy từ một tệp log mà lần chạy thật trước đó để lại trong thư mục `run/` (tôi **đọc** tệp này, **không** chạy lại; đường dẫn máy đã bỏ):

<sub>*The shape of the line, taken from a log file that an earlier real run left in the `run/` folder (I **read** this file, I did **not** run it again; machine paths removed):*</sub>

```text
scene workbench_pick_place on :22021 (pid 4553)
API on :21021 (pid 4623)
RUNNING aiworker mujoco: API http://127.0.0.1:21021, scene http://127.0.0.1:22021, motion on (loopback only), log aiworker_humble:/workdir/aiworker_robot/sim/out/api_21021_humble.log, stop: make terminate-mujoco
control: this machine only; trusted dashboards: http://localhost:3007, http://127.0.0.1:3007
```

Đọc từng phần: `API ...:21021` là nơi ra lệnh; `scene ...:22021` là máy chủ cảnh; `motion on (loopback only)` là điều khiển khớp bật, nhưng chỉ nhận từ máy này; `log ...` là nơi xem lỗi; `stop: make terminate-mujoco` là lệnh dừng. Hai dòng `control: ...` in **sau** dòng `RUNNING`.

<sub>*Reading it part by part: `API ...:21021` is where you send commands; `scene ...:22021` is the scene server; `motion on (loopback only)` means joint control is on but accepted only from this machine; `log ...` is where to look for errors; `stop: make terminate-mujoco` is the stop command. The two `control: ...` lines come **after** the `RUNNING` line.*</sub>

Còn `FAILED` thì sao? Tôi **chạy thật** hai lệnh bị từ chối trước khi đụng tới docker hay cổng nào. Dự đoán: cả hai kết thúc bằng một dòng `FAILED aiworker <chế độ>: <lý do>` và mã thoát khác 0. Kết quả của `python3 docs/explain/tools/run_it_demo.py` (đường dẫn máy rút gọn thành `<workdir>`):

<sub>*What about `FAILED`? I **really ran** two commands that are refused before they touch docker or any port. Prediction: both end with a line `FAILED aiworker <mode>: <reason>` and a non-zero exit code. Result of `python3 docs/explain/tools/run_it_demo.py` (machine paths shortened to `<workdir>`):*</sub>

```text
$ make run -> exit 2
    FAILED aiworker real: <workdir>/robot_body/mk/robot.mk:65: *** real robot: no launcher wired yet (needs robot_body HardwareBackend transport); use SIM=<mujoco|issac> or make sim (the real robot API port: 21020).  Stop., log <workdir>/.../run/last-run-real.log
    make: *** [<workdir>/robot_body/mk/run_verdict.mk:32: run] Error 2
$ make run SIM=bogus -> exit 2
    FAILED aiworker bogus: <workdir>/robot_body/mk/robot.mk:57: *** unknown SIM=bogus: valid: mujoco issac.  Stop., log <workdir>/.../run/last-run-bogus.log
    make: *** [<workdir>/robot_body/mk/run_verdict.mk:32: run] Error 2
```

Dự đoán **đúng**. Hai điều cần nhớ khi đọc. Một: chữ sau `aiworker` là **chế độ bạn gõ**, nên lỗi gõ `bogus` cũng thành chữ `bogus` trong dòng. Hai: sau dòng `FAILED`, chính GNU make còn in thêm dòng `make: *** ... Error 2`; dòng đó **không tắt được**. Dòng `FAILED` mới là câu trả lời; toàn bộ lần chạy nằm trong `run/last-run-<chế độ>.log`.

<sub>*The prediction was **right**. Two things to remember when reading. One: the word after `aiworker` is the **mode you typed**, so the typo `bogus` also becomes `bogus` in the line. Two: after the `FAILED` line, GNU make itself prints one more line `make: *** ... Error 2`; that line **cannot be switched off**. The `FAILED` line is the answer; the whole run is in `run/last-run-<mode>.log`.*</sub>

Ghi chú: ở chế độ thật (không `SIM`), repo này **chưa có bộ khởi động**, nên `make run` luôn `FAILED`. Đó là đúng thiết kế hiện tại, không phải lỗi của bạn.

<sub>*Note: for the real robot (no `SIM`) this repo has **no launcher yet**, so `make run` always gives `FAILED`. That is the current design, not your mistake.*</sub>

🔗 **Mã nguồn / Code:** [what the verdict checks: `RUN_SPEC_mujoco`](../../mk/mujoco.mk#L72-L86) ·
[verdict mode and goals in the Makefile](../../Makefile#L12-L17) ·
[the verdict in words](../../docs/commands.md#L48-L56) ·
[the test that holds the real-robot `FAILED`](../../tests/test_run_verdict.py#L146-L151)

## 5. `make terminate-mujoco` dừng đúng cái mình đã bật / `make terminate-mujoco` stops what we started

Có hai cách dừng, và chúng **khác nhau**.

<sub>*There are two ways to stop, and they are **different**.*</sub>

- `make terminate-mujoco`: dừng **hai máy chủ của chính bạn** bằng tệp pid (`sim/out/scene_<cổng>.pid`, `sim/out/api_<cổng>_<distro>.pid`). Hộp **vẫn còn**. Nếu hộp không chạy thì nó chỉ nói "nothing to stop". Lệnh này **chưa chạy (not run)**.<br><sub>*`make terminate-mujoco`: stops **your own two servers** through pid files (`sim/out/scene_<port>.pid`, `sim/out/api_<port>_<distro>.pid`). The box **stays**. If the box is not running it only says "nothing to stop". This command was **not run**.*</sub>
- `make terminate 21021 22021`: dừng **bất kỳ** tiến trình nào đang nghe trên cổng đó, kể cả của người khác. Cổng là bắt buộc: `make terminate` một mình chỉ in cách dùng và thoát với mã 2.<br><sub>*`make terminate 21021 22021`: stops **any** process that listens on that port, also somebody else's. The port is required: `make terminate` alone prints a usage line and exits with code 2.*</sub>

Hãy dùng cách đầu cho sim của bạn. Cách hai là công cụ mạnh, dành cho khi cổng bị kẹt.

<sub>*Use the first way for your own sim. The second is a strong tool, for when a port is stuck.*</sub>

🔗 **Mã nguồn / Code:** [`terminate` and the ports, in words](../../docs/commands.md#L37) ·
[README, stop rules](../../README.md#L22-L24) ·
[the container stays: `container-up`](../../mk/container.mk#L52-L55)

## 6. Mỗi từ `make` một dòng / Every `make` word in one line

Danh sách này lấy từ `make help` (**đã chạy**, không cần docker). Các từ nằm trong `Makefile` và `mk/*.mk` của repo này, trừ những từ ghi "(robot_body)".

<sub>*This list comes from `make help` (**run**, no docker needed). The words live in this repo's `Makefile` and `mk/*.mk`, except those marked "(robot_body)".*</sub>

| Từ<br><sub>*Word*</sub> | Việc<br><sub>*What it does*</sub> | Cần docker?<br><sub>*Needs docker?*</sub> |
|---|---|---|
| `help` | in danh sách<br><sub>*prints this list*</sub> | không<br><sub>*no*</sub> |
| `test` / `ci` | test đơn vị không docker, không ROS; `ci` coi thiếu `robot_body` là lỗi<br><sub>*unit tests without docker or ROS; `ci` treats a missing `robot_body` as a failure*</sub> | không<br><sub>*no*</sub> |
| `install` (robot_body) | hộp và `aiworker_venv`<br><sub>*the box and `aiworker_venv`*</sub> | có<br><sub>*yes*</sub> |
| `container-image`, `container-up` | dựng ảnh; tạo hoặc bật hộp<br><sub>*build the image; create or start the box*</sub> | có<br><sub>*yes*</sub> |
| `venv-aiworker`, `venv-mujoco` | tạo venv trong hộp (`build-mujoco` là tên cũ của `venv-mujoco`)<br><sub>*make a venv inside the box (`build-mujoco` is the old name of `venv-mujoco`)*</sub> | có<br><sub>*yes*</sub> |
| `fetch-models` | tải mô hình robot ROBOTIS một lần (cần git, mạng)<br><sub>*download the ROBOTIS robot models once (needs git, network)*</sub> | không<br><sub>*no*</sub> |
| `check-deps` (robot_body) | liệt kê venv có và thiếu gì; không đổi gì<br><sub>*lists what the venvs have and miss; changes nothing*</sub> | có<br><sub>*yes*</sub> |
| `run SIM=mujoco` (robot_body) | bước 3 ở trên<br><sub>*step 3 above*</sub> | có<br><sub>*yes*</sub> |
| `status`, `logs` (robot_body) | hỏi script cảnh trong hộp; cũng cần `SIM`<br><sub>*ask the scene script in the box; also need `SIM`*</sub> | có<br><sub>*yes*</sub> |
| `terminate-mujoco` | bước 5 ở trên<br><sub>*step 5 above*</sub> | có<br><sub>*yes*</sub> |
| `terminate <cổng>` (robot_body) | dừng mọi thứ nghe trên cổng<br><sub>*stops whatever listens on the port*</sub> | không<br><sub>*no*</sub> |
| `check` | thử một lần (khởi động, một lệnh đi, một lệnh bị từ chối, hủy, tắt) bằng `tests/live_smoke.py`, cần Python có `mujoco`<br><sub>*one-shot test (start, one move, one rejected move, cancel, stop) with `tests/live_smoke.py`; needs a Python that has `mujoco`*</sub> | không<br><sub>*no*</sub> |
| `api-list`, `api-add`, `api-set`, `api-delete` (robot_body) | danh sách bảng điều khiển được tin và địa chỉ mở API<br><sub>*the trusted dashboards and the API host*</sub> | không<br><sub>*no*</sub> |
| `check-robot`, `compare-robot` (robot_body) | thẻ robot: còn thiếu gì; so với repo khác<br><sub>*robot card: what is missing; compare with another repo*</sub> | không<br><sub>*no*</sub> |

Từ `sim` là cách viết ngắn của `run SIM=mujoco` (kèm `sim-status`, `sim-logs`, `sim-terminate`), theo [commands.md](../../docs/commands.md#L1-L19).

<sub>*The word `sim` is a short way to write `run SIM=mujoco` (with `sim-status`, `sim-logs`, `sim-terminate`), per [commands.md](../../docs/commands.md#L1-L19).*</sub>

🔗 **Mã nguồn / Code:** [`help` and `test`](../../Makefile#L62-L80) ·
[`check-mujoco`](../../mk/mujoco.mk#L41-L47) ·
[the targets, in words](../../docs/commands.md#L21-L41)

## 7. Bạn phải thấy / You should see

**Bạn phải thấy / You should see** (lệnh **chưa chạy (not run)** trên máy này; đây là điều tài liệu và log cũ nói):

<sub>*(commands **not run** on this machine; this is what the docs and an earlier log say):*</sub>

```bash
make install            # a long build the first time; no verdict line (only `run` has one)
make run SIM=mujoco     # last lines: RUNNING aiworker mujoco: API http://127.0.0.1:21021, scene http://127.0.0.1:22021, ... stop: make terminate-mujoco
make terminate-mujoco   # prints that it stopped the API and the scene server
```

Thêm một cách tự kiểm: sau `RUNNING`, mở `http://localhost:21021/skills` (cổng API). Tôi **chưa** thử. Phán quyết đã làm đúng việc này với `/skills` rồi.

<sub>*One more self-check: after `RUNNING`, open `http://localhost:21021/skills` (the API port). I did **not** try it. The verdict already did exactly this with `/skills`.*</sub>

**Nếu không thấy / If you do not see it** (ba lỗi hay gặp, lấy từ chữ báo lỗi trong Makefile và `robot_body`; **chưa** gây lỗi thật để thử):

<sub>*(three common failures, taken from the error texts in the Makefile and `robot_body`; I did **not** cause them for real):*</sub>

1. `mk/robot.mk not found in ROBOT_BODY_DIR=...`: Makefile không tìm thấy `robot_body`. Đặt `ROBOT_BODY_DIR=<thư mục chứa gói robot_body>`, hoặc để `robot_body` cạnh repo này.<br><sub>*`mk/robot.mk not found in ROBOT_BODY_DIR=...`: the Makefile cannot find `robot_body`. Set `ROBOT_BODY_DIR=<folder that holds the package robot_body>`, or put `robot_body` next to this repo.*</sub>
2. `Docker does not answer, so whether aiworker_humble runs is not known`: docker không chạy, hoặc user của bạn không nằm trong nhóm `docker` (README yêu cầu điều này). Sửa docker trước, rồi chạy lại.<br><sub>*`Docker does not answer, so whether aiworker_humble runs is not known`: docker is not running, or your user is not in the `docker` group (the README requires it). Fix docker first, then run again.*</sub>
3. `port 21021 is held by another process: aiworker mujoco not started (that process is left alone)`: một chương trình lạ đang giữ cổng. Trên terminal, `make run` hỏi bạn có dừng nó không. Không có terminal thì nó chỉ in gợi ý `make terminate <cổng>`; `YES=1` dừng luôn không hỏi.<br><sub>*`port 21021 is held by another process: aiworker mujoco not started (that process is left alone)`: a foreign program holds the port. On a terminal, `make run` asks whether to stop it. Without a terminal it only prints the hint `make terminate <port>`; `YES=1` stops it without asking.*</sub>

🔗 **Mã nguồn / Code:** [`ROBOT_BODY_DIR` and the errors of the Makefile](../../Makefile#L9-L33) ·
[the port-busy rules](../../docs/commands.md#L38-L40) ·
[tests of the verdict (fake docker)](../../tests/test_run_verdict.py#L1-L1)

## 8. Chỗ thực tế không khớp với ý tưởng / Where reality does not match the idea

- **Tải về nặng hơn tưởng.** `docs/commands.md` nói mô hình robot "khoảng 85 MB", còn `mk/mujoco.mk` nói "khoảng 240 MB trên đĩa". Có thể cả hai đúng (tải so với giải nén), nhưng tôi **không kiểm**, và hai chỗ không nói chung một con số.<br><sub>*The download is heavier than it sounds. `docs/commands.md` says the robot model is "about 85 MB", while `mk/mujoco.mk` says "about 240 MB on disk". Both may be right (download vs unpacked), but I did **not** check, and the two places do not give one number.*</sub>
- **`make terminate <cổng>` giết cả tiến trình của người khác.** Đó là quyết định của chủ repo, nhưng với người mới nó nguy hiểm hơn tên của nó. Dùng `terminate-mujoco` cho sim của mình.<br><sub>*`make terminate <port>` also kills other people's processes. That is the owner's decision, but for a newcomer it is more dangerous than its name suggests. Use `terminate-mujoco` for your own sim.*</sub>
- **Dòng `FAILED` đi cùng dòng `make: *** ... Error 2`** và in cả đường dẫn máy. Đây là hạn chế đã được ghi trong tài liệu của `robot_body`, không sửa được ở repo này.<br><sub>*The `FAILED` line comes with a second line from make itself (`Error 2`), and it prints machine paths. This limit is documented in `robot_body` and cannot be fixed in this repo.*</sub>
- **`make install` không đủ để chạy mô phỏng nhanh.** `make install` (không `SIM`) chỉ tạo `aiworker_venv`; `mujoco_venv` và mô hình robot chỉ đến ở lần `make run` đầu, nên lần chạy đầu vẫn chậm dù bạn đã cài. Dùng `make install SIM=mujoco` để cài trước phần venv.<br><sub>*`make install` is not enough for a fast first run. `make install` (no `SIM`) makes only `aiworker_venv`; `mujoco_venv` and the robot model arrive only at the first `make run`, so the first run is still slow even after install. Use `make install SIM=mujoco` to install the venv part first.*</sub>

**Chưa kiểm (not checked):** `make install`, `make run SIM=mujoco`, `make terminate-mujoco` thật; thời gian lần chạy đầu; việc tải mô hình; `ROS_DISTRO=jazzy`; `SIM=issac` (cần GPU và gói Isaac, ngoài phạm vi trang này); dòng `RUNNING` trên máy bạn (ví dụ ở bước 4 là từ log cũ); đọc thử bởi người mới (newcomer read) **chưa làm**.

<sub>*Not checked: `make install`, `make run SIM=mujoco` and `make terminate-mujoco` for real; the time of the first run; the model download; `ROS_DISTRO=jazzy`; `SIM=issac` (needs a GPU and the Isaac packages, outside this page); the `RUNNING` line on your machine (the example in step 4 comes from an old log); the newcomer read was **not done**.*</sub>

🔗 **Mã nguồn / Code:** [the download size comment](../../mk/mujoco.mk#L51-L55) ·
[the `terminate` decision](../../docs/commands.md#L37) ·
[the sizes in `container.mk`](../../mk/container.mk#L36-L38)

## 9. Nhìn lại / Looking back

- Ba lệnh: `make install` (dựng), `make run SIM=mujoco` (bật hai máy chủ), `make terminate-mujoco` (tắt).<br><sub>*Three commands: `make install` (build), `make run SIM=mujoco` (start two servers), `make terminate-mujoco` (stop).*</sub>
- Dòng cuối của `make run` là `RUNNING` hoặc `FAILED` và đã được kiểm tra bằng `/skills` và `/health`.<br><sub>*The last line of `make run` is `RUNNING` or `FAILED` and it is checked through `/skills` and `/health`.*</sub>
- Không có `SIM` nghĩa là robot thật, và hiện chưa có bộ khởi động nên luôn `FAILED`.<br><sub>*No `SIM` means the real robot, and there is no launcher yet, so it always gives `FAILED`.*</sub>
- Dừng sim của mình bằng `terminate-mujoco`, đừng dùng `terminate <cổng>` trừ khi cổng bị kẹt.<br><sub>*Stop your own sim with `terminate-mujoco`; use `terminate <port>` only when a port is stuck.*</sub>

**Ba câu tự hỏi / Three questions to ask yourself**

<sub>*Answer from the page only; the answers are below.*</sub>

1. Bạn gõ `make run` (không `SIM`). Dòng cuối là gì, và docker có bị gọi không?<br><sub>*You type `make run` (no `SIM`). What is the last line, and is docker called?*</sub>
2. Bạn thấy `RUNNING` nhưng sau đó thử `make terminate-mujoco` và muốn bật lại. Hộp có mất không? Lệnh nào bật lại?<br><sub>*You saw `RUNNING`, then ran `make terminate-mujoco` and want to start again. Is the box lost? Which command starts again?*</sub>
3. `make run SIM=mujoco` in ra `FAILED ... port 21021 is held by another process`. Bạn nên làm gì trước khi dùng `YES=1`?<br><sub>*`make run SIM=mujoco` prints `FAILED ... port 21021 is held by another process`. What should you do before using `YES=1`?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. `FAILED aiworker real: ... real robot: no launcher wired yet ...`, mã thoát 2. Docker **không** được gọi: lỗi xảy ra khi make đọc Makefile (kết quả thật ở bước 4).<br><sub>*`FAILED aiworker real: ... real robot: no launcher wired yet ...`, exit code 2. Docker is **not** called: the error happens while make reads the Makefile (real result in step 4).*</sub>
2. Hộp **không mất**: `terminate-mujoco` chỉ dừng hai máy chủ, hộp vẫn còn. Chạy lại `make run SIM=mujoco`; lần này nhanh hơn vì hộp và venv đã có (bước 3 và 5, theo tài liệu, **chưa chạy**).<br><sub>*The box is **not lost**: `terminate-mujoco` only stops the two servers, the box stays. Run `make run SIM=mujoco` again; this time it is faster because the box and venvs exist (steps 3 and 5, per the docs, **not run**).*</sub>
3. Xem ai đang giữ cổng: `make run` đã liệt kê tiến trình đó (pid, người dùng, lệnh). Nếu chắc là của bạn thì dùng `YES=1` hoặc `make terminate 21021`; nếu của người khác thì để yên và đổi `PORT=`.<br><sub>*Look at who holds the port: `make run` already lists that process (pid, user, command). If you are sure it is yours, use `YES=1` or `make terminate 21021`; if it is somebody else's, leave it alone and change `PORT=`.*</sub>

</details>

## Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Nội dung<br><sub>*Content*</sub> |
|---|---|---|
| [`README.md`](../../README.md#L15-L24) | 15-24 | ba lệnh<br><sub>*the three commands*</sub> |
| [`Makefile`](../../Makefile#L8-L61) | 8-61 | tìm `robot_body`, nối phán quyết, include<br><sub>*finds `robot_body`, wires the verdict, includes*</sub> |
| [`mk/mujoco.mk`](../../mk/mujoco.mk#L38-L86) | 38-86 | hook của luồng chạy, `RUN_SPEC_mujoco`<br><sub>*run-flow hooks, `RUN_SPEC_mujoco`*</sub> |
| [`mk/container.mk`](../../mk/container.mk#L15-L61) | 15-61 | tên hộp, venv, `install`<br><sub>*box names, venvs, `install`*</sub> |
| [`docs/commands.md`](../../docs/commands.md#L21-L56) | 21-56 | mô tả từng từ và phán quyết<br><sub>*each word and the verdict, in words*</sub> |
| [`tools/run_it_demo.py`](tools/run_it_demo.py) | cả tệp<br><sub>*whole file*</sub> | hai lệnh `FAILED` thật<br><sub>*two real `FAILED` commands*</sub> |
| [`tools/diagrams_run_it.py`](tools/diagrams_run_it.py) | cả tệp<br><sub>*whole file*</sub> | vẽ hình bước 1<br><sub>*draws the figure of step 1*</sub> |
