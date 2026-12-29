# Bài tập: viết skill đầu tiên cho `aiworker_robot`

# Exercise: write your first skill for `aiworker_robot`

Robot đã biết nhấc và đặt đồ, nhưng bạn muốn nó làm thêm một việc nhỏ: **kể tên các chỗ đặt đồ (place) của nhà máy**. Bài này dẫn bạn thêm đúng một việc đó, từ tệp trống đến lúc gọi nó qua API và có test giữ nó. Mọi bước dưới đây tôi **đã chạy thật** trong một worktree riêng, bằng đồ giả: không robot, không sim, không docker, không mạng.

<sub>*The robot can already pick and place, but you want one more small thing: **tell the names of the places of the factory**. This page walks you through adding exactly that, from an empty file to calling it through the API and a test that guards it. Every step below was **really run** in a separate worktree, with fakes only: no robot, no sim, no docker, no network.*</sub>

Ba từ cần biết:

<sub>*Three words you need:*</sub>

- **Skill:** một hàm Python mà robot_agent gọi theo tên, và hàm đó trả về một từ điển (dict) có `isdone`, `msg`, `code`.<br><sub>*Skill: a Python function that robot_agent calls by name; it returns a dict with `isdone`, `msg`, `code`.*</sub>
- **Bảng skill (`SKILL_CONFIGS`):** danh sách "tên skill -> (module, hàm)". Không có dòng ở đây thì robot không biết skill tồn tại.<br><sub>*Skill table (`SKILL_CONFIGS`): the list "skill name -> (module, function)". Without a line here the robot does not know the skill exists.*</sub>
- **Manifest:** tệp `manifest.yaml` mô tả skill cho bộ lập kế hoạch (planner): nó làm gì, cần gì, có thể lỗi gì.<br><sub>*Manifest: the file `manifest.yaml` that describes the skill to the planner: what it does, what it needs, how it can fail.*</sub>

## 1. Một cuộc gọi đi qua đâu / Where a call travels

Khi bạn gọi `POST /skill/list_places`, tên đi qua bốn chặng rồi quay về dạng một từ điển. Phần **bạn viết** chỉ là chặng 4; các chặng khác đã có sẵn.

<sub>*When you call `POST /skill/list_places`, the name passes four stops and comes back as a dict. The part **you write** is only stop 4; the others already exist.*</sub>

![The path of a skill call: API call, registry, @skill wrapper, your function, answer](img/en/11_skill_call_path.svg)

Chặng 3 (`@skill`) là một lớp bọc: nó kiểm tra tham số và biến mọi lỗi thành `isdone: False` thay vì làm sập robot. Vì vậy hàm của bạn chỉ cần `return` hoặc báo lỗi bằng `fail(...)`.

<sub>*Stop 3 (`@skill`) is a wrapper: it checks the parameters and turns every error into `isdone: False` instead of crashing the robot. So your function only needs to `return`, or report a failure with `fail(...)`.*</sub>

🔗 **Mã nguồn / Code:** [the route `POST /skill/{name}`](https://github.com/mtbui2010/robot_agent/blob/main/robot_agent/api/skills.py) ·
[the registry runs the function](https://github.com/mtbui2010/robot_agent/blob/main/robot_agent/core/skill_registry.py) ·
the `@skill` wrapper (`robot_body/skill/wrapper.py`, no link: not yet on its remote)

## 2. Chuẩn bị / Setup

Làm trong một worktree riêng, không bao giờ trên `main`. Hai thư mục kề bên cần có: `robot_agent` (lõi) và `robot_body` (phần chung).

<sub>*Work in a separate worktree, never on `main`. Two sibling folders must exist: `robot_agent` (the core) and `robot_body` (the shared part).*</sub>

```text
$ cd aiworker_robot                                  # your worktree of this repo
$ export PYTHONPATH="$PWD:../robot_agent:../robot_body"
$ python -B -m unittest tests.test_places tests.test_robot_pack tests.test_manipulation_pack
.................................................
Ran 49 tests in 0.406s
OK
```

Đây là **vạch xuất phát**: 49 test xanh trước khi sửa gì. (`python` là Python của env `sym`: có `fastapi`, `yaml`; chưa có `PIL`.)

<sub>*This is the **starting line**: 49 tests green before any change. (`python` is the Python of env `sym`: it has `fastapi` and `yaml`, but no `PIL`.)*</sub>

🔗 **Mã nguồn / Code:** [how the tests are run: `make test`](../../Makefile#L52-L56) · [the commands page](../commands.md)

## 3. Bước 1: để công cụ dựng khung / Step 1: let the scaffold tool start it

`robot_agent` có sẵn công cụ `new_skill`. **Dự đoán:** nó tạo tệp `skills/list_places.py` và thêm một dòng vào bảng skill, nhưng dòng đó dùng `{_PKG}` mà `skills_config.py` của repo này **không định nghĩa**, nên sẽ hỏng. (Tôi đoán vậy vì hướng dẫn của robot_agent cảnh báo đúng chuyện này.)

<sub>*`robot_agent` ships a tool `new_skill`. **Prediction:** it creates `skills/list_places.py` and adds one line to the skill table, but that line uses `{_PKG}`, which this repo's `skills_config.py` does **not define**, so it will break. (I guessed so because robot_agent's own guide warns about exactly this.)*</sub>

```text
$ python -B -m robot_agent.new_skill aiworker_robot list_places
  Skill 'list_places' scaffolded (template: generic)
  ✓ Created     aiworker_robot/skills/list_places.py
  ✓ Registered  aiworker_robot/configs/skills_config.py

  Next steps:
    1. Restart the agent:  make terminate && make run
    2. Refresh the UI (or click ⟳ in the Skills panel) to pick up the new skill
(the horizontal rule lines of the real output are left out here)
$ git diff aiworker_robot/configs/skills_config.py
+    'list_places': (f'{_PKG}.list_places', 'list_places'),
$ python -B -c "import aiworker_robot.configs.skills_config"
    'list_places': (f'{_PKG}.list_places', 'list_places'),
                       ^^^^
NameError: name '_PKG' is not defined
```

Dự đoán **đúng**: công cụ báo "Registered" nhưng làm cả tệp cấu hình không import được nữa. Nó cũng viết một khung kiểu cũ (`from robot_agent.skills import log_data`, hàm trả `'list_places stub'`) khác kiểu của repo này (`@skill`). Vì vậy tôi **dùng công cụ để lấy khung rồi sửa tay hai chỗ**:

<sub>*The prediction was **right**: the tool says "Registered" yet leaves the config file unimportable. It also writes an old-style stub (`from robot_agent.skills import log_data`, a function that returns `'list_places stub'`) unlike this repo's style (`@skill`). So I **used the tool to get the stub, then fixed two things by hand**:*</sub>

1. Dòng trong bảng skill thành đường dẫn đầy đủ, giống các dòng khác:<br><sub>*the line in the skill table becomes a full path, like the other lines:*</sub>

```python
    'list_places': ('aiworker_robot.skills.list_places', 'list_places'),  # names the places of the site (the exercise)
```

2. Giữ tệp `list_places.py` đúng như công cụ viết (khung), vì bước tiếp theo là **viết test trước**.<br><sub>*Keep `list_places.py` exactly as the tool wrote it (the stub), because the next step is to **write the test first**.*</sub>

🔗 **Mã nguồn / Code:** [`new_skill`: how it registers a line](https://github.com/mtbui2010/robot_agent/blob/main/robot_agent/new_skill.py#L331-L349) ·
[the real skill table](../../aiworker_robot/configs/skills_config.py#L6-L21)

## 4. Bước 2: viết test trước, thấy nó đỏ / Step 2: write the test first, see it red

Test là tệp mới `tests/test_list_places_skill.py` (62 dòng). Nó có hai nhóm: gọi hàm trực tiếp (4 test) và gọi qua API bằng `TestClient` (1 test). Phần quan trọng của nhóm API:

<sub>*The test is the new file `tests/test_list_places_skill.py` (62 lines). It has two groups: calling the function directly (4 tests) and calling it through the API with `TestClient` (1 test). The important part of the API group:*</sub>

```python
app = create_app(PACKAGE, config_dir=site.write_site(tmp.name), location=site.SITE)  # a throw-away site folder
client = TestClient(app, client=(LOOPBACK, 50000))  # commands are accepted from this computer only
self.assertIn('list_places', [skill['name'] for skill in client.get('/skills').json()])  # it is registered
answer = client.post('/skill/list_places', json={})  # the call, as the dashboard makes it
self.assertEqual(answer.json()['places'], list(tasks.ENV))  # all places of the site, in order
```

**Dự đoán:** với khung (luôn trả `isdone: True`, không có khoá `places`) cả 5 test đều đỏ. **Kết quả lần chạy đầu: sai một nửa.** Test API đỏ vì lý do tôi không đoán trước:

<sub>***Prediction:** with the stub (always `isdone: True`, no `places` key) all 5 tests are red. **First run: half wrong.** The API test was red for a reason I had not predicted:*</sub>

```text
AssertionError: 403 != 200 : {"detail": "commands are accepted only from this computer and its local network, not from testclient (stopping stays allowed)", ...}
```

API từ chối lệnh từ máy "testclient". Cách sửa là nói với `TestClient` rằng nó đến từ địa chỉ loopback của chính máy này (dòng thứ hai ở trên; `LOOPBACK` là địa chỉ đó). Chạy lại:

<sub>*The API refuses commands from the host "testclient". The fix is to tell `TestClient` it comes from the loopback address of this computer (the second line above). Run again:*</sub>

```text
$ python -B -m unittest discover -s tests -p test_list_places_skill.py
ERROR: test_a_filter_keeps_only_the_matching_places    KeyError: 'places'
ERROR: test_it_names_every_place_of_the_site           KeyError: 'places'
ERROR: test_post_skill_runs_it_and_get_skills_lists_it KeyError: 'places'
FAIL: test_a_filter_that_matches_nothing_is_a_failure_with_a_code    AssertionError: True is not false
FAIL: test_a_site_without_places_is_a_failure_not_an_empty_list      AssertionError: True is not false
Ran 5 tests in 0.391s
FAILED (failures=2, errors=3)
```

Cả 5 đỏ đúng như đoán. Chú ý: trong lần chạy này `GET /skills` đã thấy `list_places` và `POST` trả 200 (với khung), nên phần "đã đăng ký" đã đúng; chỉ phần **nội dung** là đỏ.

<sub>*All 5 are red as predicted. Note: in this run `GET /skills` already listed `list_places` and `POST` answered 200 (with the stub), so the "registered" part is already right; only the **content** is red.*</sub>

🔗 **Mã nguồn / Code:** [the model test that builds the app the same way: `test_config_layers.py`](../../tests/test_config_layers.py#L63-L73) ·
[the offline guard every test imports first](../../tests/offline_guard.py#L1-L12)

## 5. Bước 3: viết hàm, thấy nó xanh / Step 3: write the function, see it green

Mô hình để nhìn là skill `move_to`, vì nó cũng chỉ đọc danh sách chỗ đặt và không di chuyển gì. Hàm của bài tập (16 dòng):

<sub>*The model to look at is the `move_to` skill, because it also only reads the list of places and moves nothing. The function of the exercise (16 lines):*</sub>

```python
"""list_places: say which named places the site has (ENV of configs/tasks.py). Read only: nothing moves."""
from . import _places
from ._common import fail, skill


@skill
def list_places(node=None, inputs=None, **params):
    """Names of the places of the site; `inputs` = a word the name must contain (optional)."""
    names = _places.names(_places.declared())  # one read of the live ENV
    if not names:
        return fail('absent', 'list_places: this site declares no place')
    word = str(inputs or '').strip().lower()  # an empty word keeps every place
    kept = [name for name in names if word in name.lower()]
    if not kept:
        return fail('absent', 'list_places: no place has %r in its name (places: %s)' % (word, ', '.join(names)))
    return {'isdone': True, 'msg': '%d place(s): %s' % (len(kept), ', '.join(kept)), 'places': kept, 'count': len(kept)}
```

Hai điều cần chú ý: mã lỗi `'absent'` phải là một mã có trong danh sách mã lỗi của robot_agent (và sẽ được khai trong manifest ở bước sau); và `fail(...)` trả về từ điển có `isdone: False`.

<sub>*Two things to notice: the error code `'absent'` must be one of robot_agent's failure codes (and will be declared in the manifest in the next step); and `fail(...)` returns a dict with `isdone: False`.*</sub>

**Dự đoán:** cả 5 test xanh. **Sai.** Kết quả:

<sub>***Prediction:** all 5 tests green. **Wrong.** Result:*</sub>

```text
ERROR: test_a_filter_keeps_only_the_matching_places  KeyError: 'places'
FAIL: test_it_names_every_place_of_the_site   AssertionError: False is not true :
  {'isdone': False, 'msg': 'list_places: this site declares no place', 'code': 'absent', 'ok': False}
Ran 5 tests in 0.393s
FAILED (failures=1, errors=1)
```

Test API **xanh** nhưng hai test gọi hàm trực tiếp **đỏ**: ngoài một agent đang chạy, `_places.declared()` trả rỗng, vì danh sách chỗ đặt (`ENV`) do agent nạp. Hàm đúng; test thiếu bối cảnh. Sửa test, không sửa hàm: cho `declared()` trả `tasks.ENV` trong `setUp` của nhóm gọi trực tiếp.

<sub>*The API test is **green** but the two direct-call tests are **red**: outside a running agent `_places.declared()` returns nothing, because the places (`ENV`) are loaded by the agent. The function is right; the test lacked context. Fix the test, not the function: make `declared()` return `tasks.ENV` in the `setUp` of the direct-call group.*</sub>

```python
def setUp(self):
    # outside a running agent robot_agent holds no ENV: hand the skill the one this robot declares
    self.enterContext(mock.patch('aiworker_robot.skills._places.declared', return_value=tasks.ENV))
```

Test "site không có chỗ đặt" vẫn dùng patch riêng bên trong (cái trong cùng thắng), nên vẫn thử được đường lỗi.

<sub>*The test "a site without places" keeps its own inner patch (the innermost wins), so the failure path is still tested.*</sub>

🔗 **Mã nguồn / Code:** [`move_to`, the model skill](../../aiworker_robot/skills/goto.py#L11-L24) ·
[`declared()` and `names()` in `_places.py`](../../aiworker_robot/skills/_places.py#L11-L18) ·
[the shared helpers `skill`, `fail`](../../aiworker_robot/skills/_common.py#L1-L10)

## 6. Bước 4: khai trong manifest / Step 4: declare it in the manifest

Planner chỉ biết skill qua manifest. Thêm một khối vào `configs/manifest.yaml`, ngay trước `init_arm` (mô hình: [`scene_info`](../../aiworker_robot/configs/manifest.yaml#L36-L46), cũng chỉ đọc):

<sub>*The planner knows a skill only through the manifest. Add one block to `configs/manifest.yaml`, just before `init_arm` (model: [`scene_info`](../../aiworker_robot/configs/manifest.yaml#L36-L46), also read only):*</sub>

```yaml
  # Read only: names the places of the site (ENV); nothing moves (skills/list_places.py).
  - name: list_places
    action: Observe
    description: "Name the places of the site (ENV). `inputs` keeps only the names that contain that word. Nothing moves."
    params:
      type: object
      properties:
        inputs: {type: string, description: "optional word the place name must contain, e.g. 'bench'"}
      required: []
    pre: []
    hold: []
    effects: []
    verify: []
    interruptible: true
    errors: [absent, software]
    version: "1.0"
```

`action: Observe` là hành động có sẵn không đổi trạng thái thế giới, nên `pre`, `hold`, `effects` đều rỗng. Khai `errors` đúng hai mã mà hàm có thể trả: `absent` (không có chỗ nào) và `software` (tham số sai, do lớp bọc `@skill` báo).

<sub>*`action: Observe` is an existing action that does not change the world, so `pre`, `hold` and `effects` are empty. `errors` lists exactly the two codes the function can return: `absent` (no place) and `software` (a bad parameter, reported by the `@skill` wrapper).*</sub>

Sau đó chạy lại các test về bảng skill. **Dự đoán:** bốn test cũ đang **liệt kê chính xác** tập skill sẽ đỏ, vì chúng chưa biết `list_places`. **Đúng:**

<sub>*Then run the tests about the skill table again. **Prediction:** the four old tests that **list the exact set** of skills go red, because they do not know `list_places` yet. **Right:***</sub>

```text
FAIL: test_skill_configs_name_two_real_functions (tests.test_robot_pack.SkillTableTest)
FAIL: test_every_skill_is_registered_and_callable (tests.test_manipulation_pack.SkillTable)
FAIL: test_manifest_declares_the_two_skills (tests.test_robot_pack.ManifestTest)
FAIL: test_skills_lists_the_two_skills (test_serve.ServeTest)
```

Mỗi test chỉ cần thêm `'list_places'` vào tập (một từ trên mỗi dòng, ở 4 chỗ: `tests/test_robot_pack.py` hai chỗ, `tests/test_manipulation_pack.py`, `tests/test_serve.py`). **Lưu ý quy tắc của repo:** `CLAUDE.md` nói "không sửa test cũ để cho qua; hỏi trước". Ở đây việc sửa là chủ ý (thêm một skill thật sự đổi tập skill), nhưng trên repo thật bạn nên hỏi chủ repo trước.

<sub>*Each test only needs `'list_places'` added to its set (one word per line, in 4 places: two in `tests/test_robot_pack.py`, one in `tests/test_manipulation_pack.py`, one in `tests/test_serve.py`). **Note the repo rule:** `CLAUDE.md` says "do not edit an existing test to make it pass; ask first". Here the edit is deliberate (adding a real skill does change the skill set), but on the real repo you should ask the owner first.*</sub>

Một điều đáng ngạc nhiên: ở lần chạy trước khi có khối manifest (bảng skill đã có dòng, manifest chưa), `test_check_manifest_passes` **vẫn xanh**. Kiểm tra manifest không bắt được "skill có trong bảng mà planner không biết".

<sub>*One surprise: in the earlier run before the manifest block existed (the table had the line, the manifest did not), `test_check_manifest_passes` stayed **green**. The manifest check does not catch "a skill in the table that the planner does not know".*</sub>

🔗 **Mã nguồn / Code:** [`move_to` in the manifest, with a precondition](../../aiworker_robot/configs/manifest.yaml#L244-L260) ·
[the exact-set test in `test_robot_pack.py`](../../tests/test_robot_pack.py#L106-L113) ·
[the exact-set test in `test_serve.py`](../../tests/test_serve.py#L122-L125)

## 7. Bước 5: gọi qua API / Step 5: call it through the API

Cùng cách test làm, nhưng in ra cho bạn đọc. Chạy [`tools/11_write_your_first_skill_demo.py`](tools/11_write_your_first_skill_demo.py): nó dựng ứng dụng robot_agent trong bộ nhớ (thư mục site tạm), không mở cổng nào.

<sub>*The same way the test does it, but printed for you to read. Run [`tools/11_write_your_first_skill_demo.py`](tools/11_write_your_first_skill_demo.py): it builds the robot_agent app in memory (a temporary site folder) and opens no port.*</sub>

**Dự đoán:** `GET /skills` có 19 tên (17 skill của repo + `warmup_servers` của lõi + `list_places`); gọi không tham số trả 3 chỗ; `inputs: bench` trả 2 chỗ; `inputs: roof` thất bại với HTTP 4xx. Chạy:

<sub>***Prediction:** `GET /skills` lists 19 names (17 skills of the repo + the core's `warmup_servers` + `list_places`); a call with no parameter returns 3 places; `inputs: bench` returns 2; `inputs: roof` fails with an HTTP 4xx. Run:*</sub>

```text
$ python -B docs/explain/tools/11_write_your_first_skill_demo.py
GET /skills -> 19 skills; list_places listed: True
POST /skill/list_places {} -> 200
    {"isdone": true, "msg": "3 place(s): green mat, left bench spot, centre bench spot", "places": ["green mat", "left bench spot", "centre bench spot"], "count": 3, "ok": true, "code": ""}
POST /skill/list_places {"inputs": "bench"} -> 200
    {"isdone": true, "msg": "2 place(s): left bench spot, centre bench spot", "places": ["left bench spot", "centre bench spot"], "count": 2, "ok": true, "code": ""}
POST /skill/list_places {"inputs": "roof"} -> 200
    {"isdone": false, "msg": "list_places: no place has 'roof' in its name (places: green mat, left bench spot, centre bench spot)", "code": "absent", "ok": false}
```

Ba dự đoán đúng, **một sai**: `roof` trả **HTTP 200**, không phải 4xx. Thất bại của skill nằm trong thân trả lời (`"isdone": false`, `"code": "absent"`), không nằm ở mã HTTP. Ai gọi API phải đọc `isdone`.

<sub>*Three predictions right, **one wrong**: `roof` returns **HTTP 200**, not 4xx. The failure of the skill is in the body of the answer (`"isdone": false`, `"code": "absent"`), not in the HTTP code. Whoever calls the API must read `isdone`.*</sub>

🔗 **Mã nguồn / Code:** [`tools/11_write_your_first_skill_demo.py`](tools/11_write_your_first_skill_demo.py#L1-L40) ·
[the route `POST /skill/{name}`](https://github.com/mtbui2010/robot_agent/blob/main/robot_agent/api/skills.py)

## 8. Bạn phải thấy / You should see

Sau khi làm đủ các bước, hai lệnh này phải cho kết quả như sau.

<sub>*After all steps, these two commands must give the following results.*</sub>

```text
$ python -B -m unittest tests.test_list_places_skill
.....
Ran 5 tests in 0.381s
OK
$ python -B -m unittest tests.test_config_layers tests.test_list_places_skill tests.test_serve
Ran 20 tests in 1.569s
OK
```

Và bộ test đầy đủ với bài tập đã làm xong (`python -B -m unittest discover -s tests`): `Ran 824 tests in 597.432s`, **0 test đỏ (failure)**, 15 lỗi (error), 72 bỏ qua. Cả 15 lỗi đều là `No module named 'PIL'` (xem phần "Chưa kiểm"). Dòng thứ hai ở trên cũng chứng minh test mới **không làm hỏng** test cũ khi chạy cùng một tiến trình.

<sub>*And the whole suite with the exercise done (`python -B -m unittest discover -s tests`): `Ran 824 tests in 597.432s`, **0 failures**, 15 errors, 72 skipped. All 15 errors are `No module named 'PIL'` (see "Not checked"). The second command above also shows that the new test does **not break** old tests when run in the same process.*</sub>

🔗 **Mã nguồn / Code:** [the model test the exercise test copies](../../tests/test_config_layers.py#L63-L73) · [how tests are run](../../Makefile#L52-L56)

## 9. Nếu không thấy / If you do not see it

Ba lỗi hay gặp, mỗi lỗi tôi đã gặp thật:

<sub>*Three common failures; I hit each of them for real:*</sub>

| Thấy gì / What you see | Nguyên nhân / Cause | Cách sửa / Fix |
|---|---|---|
| `NameError: name '_PKG' is not defined` khi import `skills_config`<br><sub>*`NameError ... '_PKG'` when importing `skills_config`*</sub> | `new_skill` viết `{_PKG}` mà tệp này không có<br><sub>*`new_skill` wrote `{_PKG}` and this file has none*</sub> | Dòng thành `('aiworker_robot.skills.list_places', 'list_places')`<br><sub>*Make the line a full path*</sub> |
| `403 ... not from testclient`<br><sub>*`403 ... not from testclient`*</sub> | API chỉ nhận lệnh từ máy này<br><sub>*the API accepts commands from this computer only*</sub> | `TestClient(app, client=(LOOPBACK, 50000))`, `LOOPBACK` = loopback address |
| `this site declares no place` khi gọi hàm trực tiếp<br><sub>*`this site declares no place` on a direct call*</sub> | `ENV` do agent nạp; ngoài agent nó rỗng<br><sub>*`ENV` is loaded by the agent; outside it is empty*</sub> | Patch `_places.declared` trong test (bước 3)<br><sub>*Patch `_places.declared` in the test (step 3)*</sub> |

🔗 **Mã nguồn / Code:** [a test that hands the skills a fake `ENV`](../../tests/test_places.py#L165-L185) · [the guard of the API](https://github.com/mtbui2010/robot_agent/blob/main/robot_agent/api/skills.py)

## 10. Chỗ thực tế không khớp với ý tưởng / Where reality does not match the idea

Những điều dưới đây làm code trông kém hơn; tôi giữ lại để bạn không ngạc nhiên.

<sub>*The points below make the code look worse; I keep them so you are not surprised.*</sub>

- **Đã sửa:** bảng không có `_PKG` giờ nhận đường dẫn đầy đủ, và khung mới chạy được ngay (`make skill-generic NAME=...`). Phần dưới ghi lại lần chạy cũ.<br><sub>*Fixed since: a table without `_PKG` now gets the full path, and the new stub runs at once (`make skill-generic NAME=...`). The text below records the older run.*</sub>
- **`new_skill` có thể làm hỏng cả gói.** Nó in "Registered" nhưng dòng nó thêm làm `skills_config.py` không import được trong repo này (bước 1). Nó cũng không đụng tới `manifest.yaml`.<br><sub>*`new_skill` can break the whole package. It prints "Registered", but the line it adds makes `skills_config.py` unimportable in this repo (step 1). It also does not touch `manifest.yaml`.*</sub>
- **Một skill thiếu trong manifest vẫn qua kiểm tra.** Bảng có dòng, manifest chưa, và `test_check_manifest_passes` vẫn xanh (bước 4).<br><sub>*A skill missing from the manifest still passes the check. The table had the line, the manifest had not, and `test_check_manifest_passes` stayed green (step 4).*</sub>
- **Danh sách skill nằm ở 4 chỗ trong test**, dưới dạng tập chính xác. Thêm một skill thật là sửa 4 chỗ, trái với dòng "không sửa test cũ" của `CLAUDE.md`.<br><sub>*The skill list sits in 4 places in the tests, as exact sets. Adding a real skill means editing 4 places, against the "do not edit an old test" line of `CLAUDE.md`.*</sub>
- **`docs/api.md` nói "16 skills"** ([dòng 17](../api.md#L17)), nhưng `GET /skills` trả 18 trước bài tập (17 + `warmup_servers`) và 19 sau. Tôi **không** sửa trang đó (ngoài phạm vi); chủ repo nên cập nhật.<br><sub>*`docs/api.md` says "16 skills" ([line 17](../api.md#L17)), but `GET /skills` gives 18 before the exercise (17 + `warmup_servers`) and 19 after. I did **not** edit that page (out of scope); the owner should update it.*</sub>
- **Skill thất bại vẫn là HTTP 200** (bước 5): người gọi phải đọc `isdone`.<br><sub>*A failed skill is still HTTP 200 (step 5): callers must read `isdone`.*</sub>
- **`test_config_layers` làm hỏng test sau nó.** Nó đặt lại `_CURRENT` nhưng để cờ `_BOOTED` của robot_agent là `True`, nên một `create_app` thứ hai trong cùng tiến trình ném `RuntimeError: No active AgentState`. Test của tôi chạy xanh một mình nhưng **đỏ sau `test_config_layers`** cho tới khi tôi đặt lại cả `_BOOTED` và `_BOOT_ROBOT_PKG`. Tôi **không** sửa `test_config_layers`.<br><sub>*`test_config_layers` breaks the tests after it. It resets `_CURRENT` but leaves robot_agent's `_BOOTED` flag `True`, so a second `create_app` in the same process raises `RuntimeError: No active AgentState`. My test was green alone but **red after `test_config_layers`** until I reset `_BOOTED` and `_BOOT_ROBOT_PKG` too. I did **not** edit `test_config_layers`.*</sub>

🔗 **Mã nguồn / Code:** [`bootstrap` runs once per process](https://github.com/mtbui2010/robot_agent/blob/main/robot_agent/runtime.py) ·
[the API doc line that is out of date](../api.md#L17)

## 11. Chưa kiểm / Not checked

- **Bộ test đầy đủ có lỗi `PIL`** ở các ca `find_vision` của `test_skill_golden` và `test_skill_shared`: Python env `sym` không có `PIL`. Lỗi này **không liên quan** tới bài tập (`ModuleNotFoundError: No module named 'PIL'`), nhưng tôi **chưa chạy bộ test đầy đủ trên `main` để so sánh số lỗi**.<br><sub>*The full suite has `PIL` errors in the `find_vision` cases of `test_skill_golden` and `test_skill_shared`: the Python of env `sym` has no `PIL`. They are **unrelated** to the exercise (`ModuleNotFoundError: No module named 'PIL'`), but I did **not** run the full suite on `main` to compare the error count.*</sub>
- **Chưa chạy:** `make ci`, `make lint-core`, các script `kit-dev:dev-principles`, robot thật, sim, docker, dashboard thật. Skill này chỉ **đọc danh sách**; nó chưa từng chạy trong một agent thật có cổng mạng.<br><sub>*Not run: `make ci`, `make lint-core`, the `kit-dev:dev-principles` scripts, a real robot, the sim, docker, the real dashboard. This skill only **reads a list**; it never ran inside a real agent with a network port.*</sub>
- **Chưa thử** gọi skill qua kế hoạch (plan) của planner; chỉ thử gọi trực tiếp.<br><sub>*Not tried: calling the skill from a planner plan; only direct calls were tried.*</sub>
- **Chưa có người mới đọc thử** (newcomer read).<br><sub>*No newcomer read has been done.*</sub>

🔗 **Mã nguồn / Code:** [`Makefile` targets `test` and `ci`](../../Makefile#L52-L58)

## 12. Nhìn lại / Looking back

- Một skill = **hàm** (`skills/*.py`) + **dòng trong bảng** (`skills_config.py`) + **khối manifest** (`manifest.yaml`).<br><sub>*A skill = a **function** + a **line in the table** + a **manifest block**.*</sub>
- Công cụ dựng khung chỉ là điểm xuất phát; trong repo này nó **cần sửa tay**.<br><sub>*The scaffold tool is only a starting point; in this repo it **needs a hand fix**.*</sub>
- Viết test trước và nhìn nó đỏ vì **đúng lý do**; ba lần tôi đoán sai chính là chỗ học được nhiều nhất.<br><sub>*Write the test first and watch it go red for the **right reason**; the three times I guessed wrong were where I learned most.*</sub>

## Hỏi tự mình / Ask yourself

1. Bạn thêm `'list_places'` vào `skills_config.py` nhưng quên `manifest.yaml`. Robot có chạy skill được không, và planner có dùng nó không?<br><sub>*You add `'list_places'` to `skills_config.py` but forget `manifest.yaml`. Can the robot run the skill, and will the planner use it?*</sub>
2. Gọi `POST /skill/list_places` với `{"inputs": "roof"}` trả HTTP gì, và làm sao biết nó thất bại?<br><sub>*What does `POST /skill/list_places` with `{"inputs": "roof"}` return over HTTP, and how do you know it failed?*</sub>
3. Test gọi hàm trực tiếp thấy "không có chỗ nào" dù `tasks.ENV` có 3 chỗ. Vì sao, và sửa ở đâu?<br><sub>*The direct-call test says "no place" although `tasks.ENV` has 3. Why, and where do you fix it?*</sub>

<details>
<summary>Đáp án / Answers</summary>

**1.** Robot **chạy được** (bảng skill đủ để gọi qua API), nhưng planner **không biết** nó: manifest là nguồn duy nhất cho planner, và kiểm tra manifest vẫn xanh nên không ai nhắc bạn (bước 4).

<sub>*The robot **can run** it (the table is enough for an API call), but the planner **does not know** it: the manifest is the planner's only source, and the manifest check stays green, so nothing warns you (step 4).*</sub>

**2.** HTTP **200**. Thất bại nằm trong thân: `"isdone": false` và `"code": "absent"` (bước 5).

<sub>*HTTP **200**. The failure is in the body: `"isdone": false` and `"code": "absent"` (step 5).*</sub>

**3.** Ngoài agent đang chạy, `_places.declared()` rỗng vì `ENV` do agent nạp. Sửa **trong test**, bằng patch `declared` trả `tasks.ENV` (bước 3); hàm không sai.

<sub>*Outside a running agent `_places.declared()` is empty because the agent loads `ENV`. Fix it **in the test** by patching `declared` to return `tasks.ENV` (step 3); the function is not wrong.*</sub>

</details>

## Phụ lục: tệp và dòng / Appendix: files and lines

| Tệp / File | Dòng / Lines | Vai trò / Role |
|---|---|---|
| [`aiworker_robot/skills/goto.py`](../../aiworker_robot/skills/goto.py#L11-L24) | 11-24 | Skill mẫu `move_to`<br><sub>*Model skill `move_to`*</sub> |
| [`aiworker_robot/configs/skills_config.py`](../../aiworker_robot/configs/skills_config.py#L6-L21) | 6-21 | Bảng skill<br><sub>*The skill table*</sub> |
| [`aiworker_robot/configs/manifest.yaml`](../../aiworker_robot/configs/manifest.yaml#L36-L46) | 36-46 | Khối mẫu `scene_info`<br><sub>*Model block `scene_info`*</sub> |
| [`aiworker_robot/skills/_places.py`](../../aiworker_robot/skills/_places.py#L11-L18) | 11-18, 50-53 | Đọc `ENV`, `names()`<br><sub>*Reading `ENV`, `names()`*</sub> |
| [`tests/test_config_layers.py`](../../tests/test_config_layers.py#L63-L73) | 63-73 | Mẫu test dựng app<br><sub>*Model test that builds the app*</sub> |
| [`tools/11_write_your_first_skill_demo.py`](tools/11_write_your_first_skill_demo.py#L1-L40) | cả tệp / whole file | Lần chạy thật của bước 5<br><sub>*The real run of step 5*</sub> |
| [`tools/diagrams_write_your_first_skill.py`](tools/diagrams_write_your_first_skill.py#L1-L40) | cả tệp / whole file | Vẽ hình ở mục 1<br><sub>*Draws the figure of section 1*</sub> |

Các tệp bài tập **tạo mới** (`skills/list_places.py`, `tests/test_list_places_skill.py`) và các dòng bạn **thêm** vào `skills_config.py`, `manifest.yaml` và 4 test cũ **không** nằm trong repo trên `main`: bài này chỉ mô tả bài tập, bạn tự làm trong worktree của mình.

<sub>*The files the exercise **creates** (`skills/list_places.py`, `tests/test_list_places_skill.py`) and the lines you **add** to `skills_config.py`, `manifest.yaml` and 4 old tests are **not** in the repo on `main`: this page only describes the exercise, you do it in your own worktree.*</sub>
