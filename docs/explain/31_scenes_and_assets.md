# Bài tập: cảnh và tài nguyên mô phỏng, thêm một vật vào cảnh

# Exercise: scenes and assets, add one object to a scene

Bạn muốn robot gắp một quả bóng, nhưng trên bàn thí nghiệm chỉ có khối lập phương, hình trụ và khối chữ nhật. Bài này hướng dẫn thêm quả bóng vào **cảnh (scene)** bằng một lần sửa tệp văn bản, rồi **nhìn thấy** nó ở ba nơi: danh sách vật gắp được, bài test và tệp manifest. Không cần docker, không cần chạy sim, không dùng cổng mạng nào.

<sub>*You want the robot to pick up a ball, but the test bench only has a cube, a cylinder and a block. This page adds a ball to a **scene** with one edit of a text file, then lets you **see** it in three places: the list of items the robot may grasp, a test, and the manifest file. No docker, no sim run, no network port.*</sub>

Mọi kết quả trong bài là **kết quả chạy thật** của [`tools/scenes_assets_demo.py`](tools/scenes_assets_demo.py) và của các test trong repo, với MuJoCo 3.17 chạy trực tiếp (không container). Tệp cảnh thật của repo không bị sửa: demo làm việc trên một bản sao tạm.

<sub>*Every result on this page is a **real run** of [`tools/scenes_assets_demo.py`](tools/scenes_assets_demo.py) and of the repo's tests, with MuJoCo 3.17 run directly (no container). The repo's real scene files are not edited: the demo works on a temporary copy.*</sub>

## Ba từ cần biết / Three words

- **Cảnh (scene):** một tệp XML (MJCF) mô tả bàn, đồ vật và robot. Ví dụ `workbench_pick_place.xml`.<br><sub>*Scene: one XML file (MJCF) that describes the bench, the objects and the robot. For example `workbench_pick_place.xml`.*</sub>
- **Tài nguyên (asset):** tệp mà cảnh cần nhưng không nằm trong cảnh, ở đây là các tệp lưới 3D (mesh) của robot, tải về từ kho ROBOTIS.<br><sub>*Asset: a file the scene needs but does not contain, here the 3D mesh files of the robot, downloaded from the ROBOTIS repository.*</sub>
- **Tệp khóa (lock):** `sim/assets.lock` ghi **đúng bản (commit)** của kho mô hình robot, để mọi máy tải cùng một thứ.<br><sub>*Lock: `sim/assets.lock` records the **exact commit** of the robot model repository, so every machine downloads the same thing.*</sub>

## 1. Ý tưởng: cảnh là văn bản, robot đọc theo quy ước tên / The idea: a scene is text, the robot reads it by a naming rule

Một cảnh không có mã Python. Nó chỉ liệt kê các thân (body) và hình khối (geom). Quy ước duy nhất để robot biết thứ gì **gắp được**: thân có tên bắt đầu bằng `pick_` và có khớp tự do (free joint). Thêm một thân như vậy là đủ để nó xuất hiện trong danh sách vật gắp được. Không cần đăng ký ở đâu khác.

<sub>*A scene holds no Python. It only lists bodies and geoms. The one rule that tells the robot what is **graspable**: a body whose name starts with `pick_` and that has a free joint. Adding such a body is enough for it to appear in the list of graspable items. There is nothing else to register.*</sub>

![The chain of one edit: scene file, compile, pick_* list, tests, manifest](img/en/31_scene_edit_chain.svg)

Hình chỉ là thứ tự đọc: ô 1 là việc bạn làm, các ô 2-5 là nơi nhìn thấy kết quả. Ô 4 (test) và ô 5 (manifest) không phụ thuộc nhau, chúng cùng đọc kết quả biên dịch.

<sub>*The figure is only a reading order: box 1 is what you do, boxes 2-5 are where you see the result. Boxes 4 (tests) and 5 (manifest) do not depend on each other; both read the compiled result.*</sub>

🔗 **Mã nguồn / Code:** [`pick_*` bodies in the workbench scene](../../sim/scenes/workbench_pick_place.xml#L22-L35) ·
[`graspable_bodies`: the `pick_` rule](../../sim/scripts/scene_loader.py#L95-L102) ·
[`docs/scenes.md`, the three scenes](../scenes.md#L1-L14)

## 2. Tệp khóa: robot lấy mô hình nào / The lock file: which robot model

Đoán trước: `assets.lock` ngắn, mỗi dòng một kho mô hình, năm cột, không phải bản sao của mô hình.

<sub>*Prediction: `assets.lock` is short, one line per model repository, five columns, and not a copy of the model.*</sub>

Chạy phần A của demo cho thấy đúng thế. Tệp có 3 dòng, một dòng là dữ liệu:

<sub>*Part A of the demo confirms it. The file has 3 lines, one of them data:*</sub>

```
== A: sim/assets.lock (comment lines start with #)
  comment: # Upstream model repositories used by the scenes (written by hand after sim/scripts/fetch_models.sh).
  comment: # name  url  commit  license  fetched
  name=robotis_mujoco_menagerie
  commit=d8344c0dbe7a00208d0301111523dde65efc174a
  licence=Apache-2.0 fetched=2026-12-02
```

Script `fetch_models.sh` đọc cột 3 (commit), tải đúng bản đó vào `sim/third_party/` (thư mục này bị git bỏ qua, khoảng 240 MB). Muốn đổi mô hình: sửa commit trong tệp khóa rồi chạy lại script. Phần tải **chưa chạy** trong bài này (cần mạng), mình dùng thư mục `third_party` có sẵn trong checkout chính.

<sub>*The script `fetch_models.sh` reads column 3 (the commit) and downloads exactly that commit into `sim/third_party/` (git-ignored, about 240 MB). To change the model: edit the commit in the lock file and run the script again. The download was **not run** here (it needs the network); I used the `third_party` folder that already exists in the main checkout.*</sub>

🔗 **Mã nguồn / Code:** [`assets.lock`](../../sim/assets.lock#L1-L3) ·
[`fetch_models.sh`: read the commit, check it out](../../sim/scripts/fetch_models.sh#L14-L27) ·
[`models.yaml`: which file is which robot variant](../../sim/models.yaml#L1-L12)

## 3. Một cảnh gồm những tệp nào / Which files make up a scene

Cảnh `include` mô hình robot, mô hình robot lại gọi các tệp lưới. Muốn biết cảnh **thật sự** gồm gì, `scene_sources` đi theo từng `include` và từng tệp lưới, rồi tính một dấu vân tay (hash, sha256) cho mỗi tệp. Hai tệp có nội dung khác nhau thì hash khác nhau.

<sub>*A scene `include`s the robot model, and the robot model calls the mesh files. To know what a scene **really** consists of, `scene_sources` follows every `include` and every mesh file, then computes a fingerprint (hash, sha256) for each file. Two files with different content have different hashes.*</sub>

Đoán trước: ít nhất 3 tệp XML (cảnh, `_common.xml`, mô hình robot) cộng các tệp lưới. Mình **không** đoán trước số lượng tệp lưới. Kết quả phần B:

<sub>*Prediction: at least 3 XML files (the scene, `_common.xml`, the robot model) plus the mesh files. I did **not** predict the number of mesh files. Part B result:*</sub>

```
== B: 26 files make the scene workbench_pick_place; the first 8 and the scene itself:
  f4900f6174  _common.xml
  92886f418f  workbench_pick_place.xml
  089f3c0008  ../third_party/robotis_mujoco_menagerie/robotis_ffw/assets/ffw_b/arm_l_link1.stl
  ...
  ... 23 mesh files in all
  92886f418f  workbench_pick_place.xml
```

26 tệp = 3 XML + 23 lưới. (Hash là 10 ký tự đầu; các hash này đổi khi tệp đổi.)

<sub>*26 files = 3 XML + 23 meshes. (Each hash is shown as its first 10 characters; these hashes change when a file changes.)*</sub>

🔗 **Mã nguồn / Code:** [`scene_sources` (robot_body) used by the repo](../../aiworker_robot/scene_files.py#L1-L4) ·
[`test_scene_files.py`: a changed asset changes only its hash](../../tests/test_scene_files.py#L47-L52)

## 4. Bài tập: thêm `pick_ball` / The exercise: add `pick_ball`

Đây là phần bạn làm. Mở `sim/scenes/workbench_pick_place.xml`, thêm đoạn này ngay trước dòng `<camera name="overview" .../>`:

<sub>*This is the part you do. Open `sim/scenes/workbench_pick_place.xml` and add this just before the line `<camera name="overview" .../>`:*</sub>

```xml
    <body name="pick_ball" pos="0.70 -0.05 0.76">
      <freejoint/>
      <geom type="sphere" size="0.03" mass="0.1" material="blue_item"/>
    </body>
```

Mặt bàn cao `z = 0.72`, bán kính bóng `0.03`; thả từ `z = 0.76` nên bóng rơi xuống mặt bàn. Khối lượng `0.1 kg`, dưới mức 3 kg mỗi tay.

<sub>*The bench top is at `z = 0.72` and the ball radius is `0.03`; it is dropped from `z = 0.76`, so it falls onto the bench. The mass is `0.1 kg`, under the 3 kg per-hand rating.*</sub>

Đoán trước: danh sách vật gắp được có 3 → 4 phần tử, quả bóng nặng 0,1 kg, và tất cả test cảnh vẫn xanh. Mình thật sự sửa tệp trong worktree, chạy, rồi hoàn tác (`git` báo sạch). Phần C của demo làm cùng việc trên bản sao:

<sub>*Prediction: the graspable list goes from 3 to 4 items, the ball weighs 0.1 kg, and all scene tests stay green. I really edited the file in the worktree, ran, then reverted (`git` reported clean). Part C of the demo does the same on a copy:*</sub>

```
== C: add pick_ball to the copy of the scene
  before: {'pick_cube': 0.08, 'pick_cylinder': 0.25, 'pick_block': 0.6}
  after:  {'pick_cube': 0.08, 'pick_cylinder': 0.25, 'pick_block': 0.6, 'pick_ball': 0.1}
  driver.items() pick_ball: {'mass_kg': 0.1, 'pos': [0.7, -0.05, 0.76]}
```

Dòng cuối là thứ mà đường dẫn `/scene` của dịch vụ robot trả về cho kỹ năng gắp: tên, khối lượng và vị trí lúc bắt đầu. Test thật với tệp đã sửa:

<sub>*The last line is what the robot service's `/scene` route hands to the pick skill: the name, the mass and the start position. The real tests with the edited file:*</sub>

```
$ python -B -m unittest tests.test_scenes tests.test_scene_manifest tests.test_isaac_mjcf
Ran 22 tests in 2.971s
OK
```

Đoán trước thứ hai: nếu đổi `mass="0.1"` thành `mass="4.0"` (quá 3 kg mỗi tay) thì test phải đỏ. Chạy `python -B -m unittest tests.test_scenes`:

<sub>*Second prediction: if `mass="0.1"` becomes `mass="4.0"` (over 3 kg per hand), a test must turn red. Running `python -B -m unittest tests.test_scenes`:*</sub>

```
FAIL: test_each_scene_loads_with_robot_and_graspable_item (...) (scene='workbench_pick_place')
AssertionError: False is not true : pick_ball mass 4.0 kg
FAILED (failures=1)
```

Đúng như đoán. Test không biết tên `pick_ball`; nó duyệt **mọi** thân `pick_*` nên bắt được vật mới mà không cần sửa test.

<sub>*As predicted. The test does not know the name `pick_ball`; it walks **every** `pick_*` body, so it catches the new object without any change to the test.*</sub>

🔗 **Mã nguồn / Code:** [the scene test: every `pick_*` mass at most 3 kg](../../tests/test_scenes.py#L35-L44) ·
[`driver.items()`: the `/scene` answer](../../aiworker_robot/mujoco_driver.py#L183-L188) ·
[the demo: insert the body, then compile](tools/scenes_assets_demo.py#L41-L48)

## 5. Tệp manifest: biết khi nào phải dựng lại / The manifest file: knowing when to rebuild

Một engine khác (Isaac) dựng sân khấu từ **manifest**: một tệp JSON ghi các thân, geom và camera của mô hình đã biên dịch, kèm hash của mọi tệp tạo nên cảnh (cảnh, `scene_loader.py`, `assets.lock`). Mỗi lần dịch vụ khởi động, `refresh` so hash cũ với hash hiện tại: giống thì giữ, khác thì dựng lại và nói **tệp nào** đổi.

<sub>*Another engine (Isaac) builds its stage from the **manifest**: a JSON file with the bodies, geoms and cameras of the compiled model, plus the hash of every file the scene is made of (scene, `scene_loader.py`, `assets.lock`). Each time the service starts, `refresh` compares the stored hash with the current one: same means keep, different means rebuild and say **which file** changed.*</sub>

Đoán trước: gọi lần 1 là "built", lần 2 là "up to date", sau khi thêm bóng là "rebuilt" và chỉ nêu tên tệp cảnh; sau khi đổi một ký tự trong `assets.lock` thì chỉ nêu `assets.lock`. Phần D:

<sub>*Prediction: call 1 says "built", call 2 "up to date", after the ball is added "rebuilt" naming only the scene file; after one character of `assets.lock` changes, only `assets.lock` is named. Part D:*</sub>

```
== D: scene_manifest.refresh
  1 first call  : scene manifest built: <sim>/manifest/workbench_pick_place.json
  2 second call : scene manifest up to date: <sim>/manifest/workbench_pick_place.json
  3 after edit  : scene manifest rebuilt (changed: workbench_pick_place.xml): <sim>/manifest/workbench_pick_place.json
    pick_ball in the manifest bodies: True
    keys: ['bodies', 'cameras', 'geoms', 'hash', 'sources']
  4 new lock    : scene manifest rebuilt (changed: assets.lock): <sim>/manifest/workbench_pick_place.json
```

Cả bốn dòng đúng như đoán. Khi chạy dịch vụ thật, tệp nằm ở `sim/out/manifest/<cảnh>.json`; demo ghi vào thư mục tạm.

<sub>*All four lines were as predicted. In the real service the file is `sim/out/manifest/<scene>.json`; the demo writes into a temporary folder.*</sub>

🔗 **Mã nguồn / Code:** [`refresh` and `_why`](../../aiworker_robot/scene_manifest.py#L10-L40) ·
[`manifest_sources`: scene files + loader + lock](../../aiworker_robot/mujoco_driver.py#L86-L102) ·
[`test_scene_manifest.py`: built, up to date, rebuilt](../../tests/test_scene_manifest.py#L46-L56) ·
[`docs/motion_sim.md`, the manifest](../motion_sim.md#L46-L48)

## Bạn phải thấy / You should see

Điều kiện: đã chạy `bash sim/scripts/fetch_models.sh` (cần mạng, lần đầu), Python có `mujoco` (môi trường sim của repo), `robot_body` nằm cạnh repo.

<sub>*Preconditions: `bash sim/scripts/fetch_models.sh` has run (needs the network, first time only), a Python with `mujoco` (the repo's sim environment), and `robot_body` next to the repo.*</sub>

Lệnh (từ thư mục gốc repo, thay `python` bằng Python có mujoco):

<sub>*Command (from the repo root, with `python` being the one that has mujoco):*</sub>

```
PYTHONPATH=.:../robot_body python docs/explain/tools/scenes_assets_demo.py C
```

Kết quả mong đợi: ba dòng của phần C ở mục 4, trong đó dòng `after:` có thêm `'pick_ball': 0.1`. Muốn chạy thật trên tệp cảnh của bạn: thêm đoạn XML ở mục 4 rồi chạy `PYTHONPATH=.:../robot_body python -B -m unittest tests.test_scenes`, kết quả `Ran 6 tests ... OK`. Phần demo `D` in bốn dòng manifest như ở mục 5.

<sub>*Expected: the three lines of part C in section 4, where the `after:` line also has `'pick_ball': 0.1`. To run it on your own scene file: add the XML of section 4, then run `PYTHONPATH=.:../robot_body python -B -m unittest tests.test_scenes`, result `Ran 6 tests ... OK`. Demo part `D` prints the four manifest lines of section 5.*</sub>

## Nếu không thấy / If you do not see it

1. Test báo `skipped` hoặc `needs mujoco and sim/scripts/fetch_models.sh to have run`: chưa có `sim/third_party` hoặc Python không có `mujoco`. Chạy `bash sim/scripts/fetch_models.sh` và dùng Python của môi trường sim.<br><sub>*Tests say `skipped` or `needs mujoco and sim/scripts/fetch_models.sh to have run`: `sim/third_party` is missing or the Python has no `mujoco`. Run `bash sim/scripts/fetch_models.sh` and use the sim environment's Python.*</sub>
2. Thiếu `pick_ball` trong danh sách: tên không bắt đầu bằng `pick_` hoặc quên `<freejoint/>` (không có khớp tự do thì thân không rơi và không di chuyển được). Kiểm tra tên trong tệp.<br><sub>*`pick_ball` is missing from the list: the name does not start with `pick_`, or `<freejoint/>` was left out (without a free joint the body cannot fall or be moved). Check the name in the file.*</sub>
3. Test `test_scene_manifest` bị bỏ qua với thông báo `robot_body not found`: đặt `ROBOT_BODY_DIR=<thư mục chứa gói robot_body>` hoặc `PYTHONPATH` như lệnh trên.<br><sub>*`test_scene_manifest` is skipped with `robot_body not found`: set `ROBOT_BODY_DIR=<folder that holds the package robot_body>` or the `PYTHONPATH` as in the command above.*</sub>

🔗 **Mã nguồn / Code:** [`models_available`: what makes the scene tests skip](../../sim/scripts/scene_loader.py#L38-L40) ·
[`needs_body`: the skip message](../../tests/body_needed.py#L28-L38)

## Chỗ thực tế không khớp ý tưởng / Where reality does not match the idea

- **Bảng vật trong tài liệu viết tay.** [`docs/scenes.md`](../scenes.md#L6-L10) liệt kê vật của từng cảnh (cube, cylinder, block) bằng tay. Không test nào so bảng này với tệp cảnh, nên sau khi thêm `pick_ball` bảng sẽ cũ mà không ai báo. (Đọc mã, không chạy.)<br><sub>*The item table in the docs is hand-written. `docs/scenes.md` lists the items of each scene by hand. No test compares this table with the scene file, so after `pick_ball` is added the table is stale and nobody is told. (Read from the code, not run.)*</sub>
- **Test cảnh chỉ kiểm khối lượng và độ cao.** [`test_scenes.py`](../../tests/test_scenes.py#L35-L44) chỉ đòi `0 < mass <= 3 kg` và vật không rơi xuống sàn (`z > 0.3` sau 200 bước). Một quả bóng đặt chồng vào khối lập phương, hay ngoài tầm với của tay, vẫn qua test. (Đọc mã, chưa thử.)<br><sub>*The scene test checks only mass and height. It demands `0 < mass <= 3 kg` and that the item does not fall to the floor (`z > 0.3` after 200 steps). A ball placed inside the cube, or out of the hands' reach, would still pass. (Read from the code, not tried.)*</sub>
- **Tệp khóa có cột không dùng.** Script chỉ đọc cột 3; cột ngày `fetched` không được dùng. Vì manifest băm cả tệp khóa, sửa chỉ ngày cũng làm manifest bị dựng lại dù mô hình không đổi. (Đọc mã; phần D chỉ thử đổi commit.)<br><sub>*The lock file has a column nobody reads. The script reads column 3 only; the `fetched` date is unused. Because the manifest hashes the whole lock file, editing only the date would also rebuild the manifest although the model did not change. (Read from the code; part D only tried a commit change.)*</sub>
- **Các test khác ghi cứng ba vật.** Ví dụ [`test_place_skill.py`](../../tests/test_place_skill.py#L10) có danh sách `pick_cube`, `pick_cylinder`, `pick_block` riêng; thêm bóng không làm chúng đỏ, và chúng cũng không biết đến bóng.<br><sub>*Other tests hard-code the three items. For example `test_place_skill.py` has its own list of `pick_cube`, `pick_cylinder`, `pick_block`; adding a ball does not turn them red, and they do not know the ball.*</sub>

## Chưa kiểm tra / Not checked

- `bash sim/scripts/fetch_models.sh` (tải thật, cần mạng): chưa chạy.<br><sub>*`bash sim/scripts/fetch_models.sh` (the real download, needs the network): not run.*</sub>
- Docker, container sim, Isaac, vẽ ảnh (render) cảnh có bóng, gắp thật quả bóng bằng robot: chưa chạy; bài này không chứng minh robot gắp được bóng.<br><sub>*Docker, the sim container, Isaac, rendering a picture of the scene with the ball, and the robot really grasping the ball: not run; this page does not prove the robot can grasp the ball.*</sub>
- Phần `tests.test_isaac_mjcf` chạy ở dạng thấy trong lần chạy 22 test; việc Isaac thật đọc tệp cảnh mới: chưa chạy.<br><sub>*`tests.test_isaac_mjcf` ran as part of the 22 tests; Isaac itself reading the new scene file: not run.*</sub>
- Bài chưa qua bước đọc thử của người mới (newcomer read).<br><sub>*The page has not had a newcomer read.*</sub>

## Nhìn lại / Looking back

- Cảnh là văn bản; vật gắp được là thân tên `pick_*` có khớp tự do.<br><sub>*A scene is text; a graspable item is a body named `pick_*` with a free joint.*</sub>
- `assets.lock` ghi bản mô hình robot; `fetch_models.sh` tải đúng bản đó.<br><sub>*`assets.lock` records the robot model version; `fetch_models.sh` downloads exactly it.*</sub>
- Test duyệt mọi `pick_*` nên bắt khối lượng quá 3 kg mà không cần sửa test.<br><sub>*The test walks every `pick_*`, so it catches a mass over 3 kg without editing a test.*</sub>
- Manifest lưu hash các tệp nguồn; đổi một tệp thì manifest dựng lại và nêu tên tệp.<br><sub>*The manifest stores the hashes of the source files; change one file and the manifest is rebuilt and names it.*</sub>

## Tự hỏi / Ask yourself

1. Bạn đặt tên thân là `ball_1` thay vì `pick_ball`. Điều gì xảy ra, và test nào báo?<br><sub>*You name the body `ball_1` instead of `pick_ball`. What happens, and which test says so?*</sub>
2. Bạn đổi `assets.lock` sang commit mới nhưng chưa tải lại `third_party`. Manifest làm gì?<br><sub>*You change `assets.lock` to a new commit but do not re-download `third_party`. What does the manifest do?*</sub>
3. Vì sao thân `target_mat` (tấm thảm) không có khớp tự do và không tên `pick_`?<br><sub>*Why has the mat `target_mat` no free joint and no `pick_` name?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. Thân vẫn được biên dịch và rơi xuống bàn, nhưng `graspable_bodies` không liệt kê nó, nên robot không coi nó là vật gắp được. Không test nào báo, vì test chỉ duyệt các thân `pick_*` (xem mục "Chỗ thực tế không khớp").<br><sub>*The body still compiles and falls onto the bench, but `graspable_bodies` does not list it, so the robot does not treat it as graspable. No test says so, because the tests only walk the `pick_*` bodies (see the section "Where reality does not match").*</sub>
2. Manifest băm văn bản tệp khóa, nên nó thấy `assets.lock` đổi và dựng lại, nêu `assets.lock` (như bước 4 của phần D). Các tệp lưới không đổi nên chúng không bị nêu tên. Việc mô hình thật chưa được tải lại thì manifest không biết. (Suy từ mã và phần D; chưa thử trường hợp này.)<br><sub>*The manifest hashes the text of the lock file, so it sees `assets.lock` change and rebuilds, naming `assets.lock` (as in step 4 of part D). The mesh files did not change, so they are not named. The manifest does not know that the real model was not re-downloaded. (Inferred from the code and part D; this exact case was not tried.)*</sub>
3. Nó chỉ là hình để nhìn (`contype="0"`, không va chạm) và là đích đặt vật, không phải thứ để gắp. Có khớp tự do thì nó sẽ trôi khỏi bàn.<br><sub>*It is only a picture to look at (`contype="0"`, no collision) and the place target, not something to grasp. With a free joint it would drift off the bench.*</sub>

</details>

## Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Việc / What |
|---|---|---|
| [`sim/scenes/workbench_pick_place.xml`](../../sim/scenes/workbench_pick_place.xml#L1-L38) | 1-38 | Cảnh bàn thí nghiệm<br><sub>*The workbench scene*</sub> |
| [`sim/assets.lock`](../../sim/assets.lock#L1-L3) | 1-3 | Bản khóa của mô hình robot<br><sub>*The locked robot model commit*</sub> |
| [`sim/scripts/fetch_models.sh`](../../sim/scripts/fetch_models.sh#L1-L28) | 1-28 | Tải đúng bản đã khóa<br><sub>*Downloads the locked commit*</sub> |
| [`sim/scripts/scene_loader.py`](../../sim/scripts/scene_loader.py#L95-L102) | 95-102 | `graspable_bodies`: luật `pick_`<br><sub>*`graspable_bodies`: the `pick_` rule*</sub> |
| [`aiworker_robot/scene_manifest.py`](../../aiworker_robot/scene_manifest.py#L10-L40) | 10-40 | `refresh`: dựng lại khi hash khác<br><sub>*`refresh`: rebuild when a hash differs*</sub> |
| [`aiworker_robot/mujoco_driver.py`](../../aiworker_robot/mujoco_driver.py#L86-L102) | 86-102 | Nguồn của manifest<br><sub>*The manifest sources*</sub> |
| [`tests/test_scenes.py`](../../tests/test_scenes.py#L35-L44) | 35-44 | Test khối lượng mỗi `pick_*`<br><sub>*The mass test of every `pick_*`*</sub> |
| [`tests/test_scene_manifest.py`](../../tests/test_scene_manifest.py#L46-L56) | 46-56 | Test dựng lại manifest<br><sub>*The manifest rebuild test*</sub> |
| [`tools/scenes_assets_demo.py`](tools/scenes_assets_demo.py#L1-L10) | 1-10 | Demo chạy thật của bài<br><sub>*The real run of this page*</sub> |
