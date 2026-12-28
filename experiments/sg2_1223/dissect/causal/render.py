"""Step 1 (sim python, CPU render): M1 paired sim images of held-out frames, M3 images with the bottle moved.

Bottle place = where the recorded grasp pose puts it (handover.replay); box pose = fitted to the edges of the first real head
frame. writes sim.npz (images in the dataset format), places.json and M1 checks (match.json, side_by_side.jpg).
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = Path(__import__('os').path.expandvars('$WORK_ROOT/aiworker_robot'))
sys.path.insert(0, str(REPO / 'sim'))
from handover import gl  # noqa: E402

gl.setup(False)  # Mesa on the CPU, the GPU stays with the training run
import cv2  # noqa: E402
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from scipy.ndimage import distance_transform_edt  # noqa: E402
from scipy.optimize import minimize  # noqa: E402

from handover import replay, sampling, textures  # noqa: E402
from handover.config import load_config  # noqa: E402
from handover.realism import ImagePipeline  # noqa: E402
from handover.record import Cameras  # noqa: E402
from handover.world import BOTTLE, BOX, build_model, quat_of, view_option, yaw_quat  # noqa: E402

textures.CACHE = HERE / 'assets'  # nothing is written into the repo
CAM_OF = {'head': 'head_cam', 'wrist_l': 'wrist_l_cam', 'wrist_r': 'wrist_r_cam'}
SIZE = {'head': (848, 480), 'wrist_l': (480, 640), 'wrist_r': (480, 640)}
LEADS = (0, 100, 75, 49)
N_PLACES = 16

E = np.load(HERE / 'eps.npz')
META = json.loads((HERE / 'eps.json').read_text())
config = load_config(look='room')
TABLE_Z = config['table']['height_m']
GRASP = np.array(config['task']['grasp_point_link7'])
found, gains = textures.build(config)
model = build_model(config, config['task']['bottle_positions'][0], config['box']['nominal_pose'], found, TABLE_Z)
data = mujoco.MjData(model)
cameras = Cameras(model, config)


def free(name, pos, quat):
    adr = model.joint(model.body(name).jntadr[0]).qposadr[0]
    data.qpos[adr:adr + 3], data.qpos[adr + 3:adr + 7] = pos, quat


def pose(state, body, bottle_xy, box):
    replay.set_robot(model, data, state, body)
    free(BOTTLE, [*bottle_xy, TABLE_Z], [1, 0, 0, 0])
    free(BOX, [box[0], box[1], TABLE_Z + 0.001], yaw_quat(box[2]))
    mujoco.mj_forward(model, data)


def bottle_of(name):
    """Bottle place (world xy) from the left hand 0.2 s after the recorded grasp frame."""
    m = META[name]
    state = E[name + '/state']
    replay.set_robot(model, data, state[min(m['grasp'] + 3, len(state) - 1)], m['body'])
    link = model.body('arm_l_link7').id
    rot = data.xmat[link].reshape(3, 3)
    point = data.xpos[link] + rot @ GRASP
    approach = -rot[:2, 2] / np.linalg.norm(rot[:2, 2])
    return point[:2] + 0.002 * approach


def to_dataset(image, cam):
    """A clean sim render -> the dataset's image: camera look, turn and size as the sim exporter does."""
    name = CAM_OF[cam]
    image = ImagePipeline(config['look'][name], (gains or {}).get(name), {}, name, 0)(image)
    if cam != 'head':
        image = np.ascontiguousarray(np.rot90(image, k=1))
    return cv2.resize(image, SIZE[cam], interpolation=cv2.INTER_AREA)


def render():
    return {cam: to_dataset(cameras.render(data, CAM_OF[cam]), cam) for cam in CAM_OF}


def green_blob(img):
    r, g, b = (img[..., i].astype(int) for i in range(3))
    mask = (g > r + 25) & (g > b + 5) & (g > 60)
    ys, xs = np.nonzero(mask)
    if len(xs) < 150:
        return None
    cx, cy = np.median(xs), np.median(ys)
    keep = (abs(xs - cx) < 60) & (abs(ys - cy) < 60)
    return np.array([xs[keep].mean(), ys[keep].mean()])


def edge_distance(img):
    edges = cv2.Canny(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY), 50, 150)
    return distance_transform_edt(edges == 0)


def project(points, width, height):
    cam = model.camera('head_cam').id
    pos, mat = data.cam_xpos[cam], data.cam_xmat[cam].reshape(3, 3)
    f = height / 2 / np.tan(np.radians(model.cam_fovy[cam]) / 2)
    local = (points - pos) @ mat
    return np.stack([width / 2 + f * local[:, 0] / -local[:, 2], height / 2 - f * local[:, 1] / -local[:, 2]], 1)


def fit_box(name):
    """(x, y, yaw) whose projected box edges lie closest to edges of the first real head frame."""
    m = META[name]
    replay.set_robot(model, data, E[name + '/state'][0], m['body'])
    mujoco.mj_forward(model, data)
    dist = np.minimum(edge_distance(E[name + '/0/head']), 12)
    length, width, height = config['box']['size_m']
    corners = np.array([[sx * length / 2, sy * width / 2, z] for z in (0, height) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    lines = [(i, (i + 1) % 4) for i in range(4)] + [(4 + i, 4 + (i + 1) % 4) for i in range(4)] + [(i, i + 4) for i in range(4)]
    s = np.linspace(0, 1, 40)[:, None]
    local = np.concatenate([corners[a] + s * (corners[b] - corners[a]) for a, b in lines])

    def cost(p):
        c, sn = np.cos(p[2]), np.sin(p[2])
        world = local @ np.array([[c, sn, 0], [-sn, c, 0], [0, 0, 1]]) + [p[0], p[1], TABLE_Z]
        uv = project(world, 848, 480)
        inside = (uv[:, 0] >= 0) & (uv[:, 0] < 847) & (uv[:, 1] >= 0) & (uv[:, 1] < 479)
        d = np.full(len(uv), 12.0)
        d[inside] = dist[uv[inside, 1].astype(int), uv[inside, 0].astype(int)]
        return d.mean()

    starts = [(x, y, yaw) for x in (0.60, 0.65, 0.70) for y in (-0.24, -0.18, -0.12) for yaw in np.linspace(-1.6, 1.6, 17)]
    best = sorted(starts, key=cost)[:8]
    sols = [minimize(cost, b, method='Nelder-Mead', options=dict(maxiter=300)) for b in best]
    sol = min(sols, key=lambda r: r.fun)
    return sol.x.tolist(), float(sol.fun)


def robot_outline(cam):
    """Boundary pixels (dataset format) of the arm geoms as the camera sees them in the current pose."""
    width, height = config['cameras'][CAM_OF[cam]]['size']
    with mujoco.Renderer(model, height=height, width=width) as renderer:
        renderer.enable_segmentation_rendering()
        renderer.update_scene(data, camera=CAM_OF[cam], scene_option=view_option(CAM_OF[cam]))
        seg = renderer.render()[..., 0]
    arms = [g for g in range(model.ngeom) if model.body(model.geom_bodyid[g]).name.startswith(('arm_', 'gripper_', 'camera_'))]
    mask = np.isin(seg, arms).astype(np.uint8) * 255
    if cam != 'head':
        mask = np.ascontiguousarray(np.rot90(mask, k=1))
    mask = cv2.resize(mask, SIZE[cam], interpolation=cv2.INTER_NEAREST)
    outline = cv2.morphologyEx(mask, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    outline[:4] = outline[-4:] = 0
    outline[:, :4] = outline[:, -4:] = 0
    return np.nonzero(outline)


def m1(out):
    rows, sheet = {}, []
    held = [n for n, m in META.items() if m['split'] == 'held']
    for name in held:
        m = META[name]
        xy = bottle_of(name)
        box, cost = fit_box(name)
        row = dict(bottle=xy.tolist(), box=box, box_edge_px=cost, leads={})
        for lead in LEADS:
            index = 0 if lead == 0 else m['grasp'] - lead
            if index < 0 or '%s/%d/head' % (name, lead) not in E:
                continue
            state = E[name + '/state'][index]
            pose(state, m['body'], xy, box)
            images = render()
            check = {}
            for cam, img in images.items():
                real = E['%s/%d/%s' % (name, lead, cam)]
                out['m1/%s/%d/%s' % (name, lead, cam)] = img
                a, b = green_blob(real), green_blob(img)
                check[cam] = dict(bottle_real=None if a is None else a.tolist(), bottle_sim=None if b is None else b.tolist())
                pose(state, m['body'], xy, box)
                ys, xs = robot_outline(cam)
                if len(xs):
                    dist = edge_distance(real)
                    check[cam]['arm_edge_px'] = float(np.median(dist[ys, xs]))
                    check[cam]['arm_edge_px_shift20'] = float(np.median(dist[ys, np.clip(xs + 20, 0, dist.shape[1] - 1)]))
            row['leads'][str(lead)] = check
            if lead == 49:
                tiles = []
                for cam in CAM_OF:
                    real, img = E['%s/%d/%s' % (name, lead, cam)], images[cam]
                    over = (real.astype(int) + img) // 2
                    w = 424 if cam == 'head' else 180
                    tiles += [cv2.resize(t.astype(np.uint8), (w, 240)) for t in (real, img, over)]
                line = np.hstack(tiles)
                cv2.putText(line, name, (6, 18), 0, 0.6, (255, 0, 0), 2)
                sheet.append(line)
        rows[name] = row
        print('m1', name, 'box edge %.1f px' % cost, flush=True)
    (HERE / 'match.json').write_text(json.dumps(rows))
    for i in range(0, len(sheet), 7):
        cv2.imwrite(str(HERE / ('side_by_side_%d.jpg' % (i // 7))), cv2.cvtColor(np.vstack(sheet[i:i + 7]), cv2.COLOR_RGB2BGR))


def m3(out):
    """Bottle at places inside the train hull and outside it, arm at the day's mean pose 49 frames before the grasp."""
    train = [n for n, m in META.items() if m['split'] == 'train' and m['grasp'] is not None and m['grasp'] >= 49]
    real = np.array([bottle_of(n) for n in train])
    polygon = sampling.hull(real)
    cells = json.loads(Path(__import__('os').path.expandvars('$FT_ROOT/data_pos_1224/places.json')).read_text())
    rng = np.random.default_rng(5)
    inside, outside, seed = [], [], 0
    while len(inside) < N_PLACES:
        p = rng.uniform(real.min(0), real.max(0))
        if sampling.inside(p, polygon):
            inside.append(p.tolist())
    while len(outside) < N_PLACES and seed < 2000:
        p = sampling.from_cells(cells['cells'], cells['cell_m'], seed)
        seed += 1
        if not sampling.inside(p, polygon) and np.linalg.norm(real - p, axis=1).min() > 0.04:
            if not outside or np.linalg.norm(np.array(outside) - p, axis=1).min() > 0.035:
                outside.append(p)
    days = {}
    for day in ('2026-12-18', '2026-12-23'):
        names = [n for n in train if META[n]['day'] == day]
        state = np.mean([E[n + '/state'][META[n]['grasp'] - 49] for n in names], 0)
        body = np.mean([META[n]['body'] for n in names], 0).tolist()
        days[day] = dict(state=state.tolist(), body=body)
        for i, xy in enumerate(inside + outside):
            pose(state, body, xy, config['box']['nominal_pose'])
            for cam, img in render().items():
                out['m3/%s/%d/%s' % (day, i, cam)] = img
        print('m3', day, flush=True)
    state_all = np.concatenate([E[n + '/state'] for n in META if META[n]['split'] == 'train']).mean(0)
    near = [float(np.linalg.norm(real - p, axis=1).min()) for p in inside + outside]
    (HERE / 'places.json').write_text(json.dumps(dict(
        inside=inside, outside=outside, days=days, dataset_mean_state=state_all.tolist(), nearest_train_m=near,
        real_train=dict(zip(train, real.tolist())))))
    print('places inside %d outside %d, nearest train (cm) in %.1f out %.1f' % (
        len(inside), len(outside), 100 * np.mean(near[:len(inside)]), 100 * np.mean(near[len(inside):])), flush=True)


if __name__ == '__main__':
    out = {}
    m1(out)
    m3(out)
    np.savez_compressed(HERE / 'sim.npz', **out)
    cameras.close()
