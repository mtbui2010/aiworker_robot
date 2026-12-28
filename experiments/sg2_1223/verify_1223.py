"""Check the built sets against the sources and draw what to look at.

usage: verify_1223.py
Checks: counts and task; state/action equal to the source at the kept frames (every episode); no held-out episode in the train
set. Writes data_1223/check/frames.jpg (head and both wrists at the start, at the grasp and near the end; 2 v5 and 3 12-23
episodes, read back from the built sets) and data_1223/check/joints.png (left gripper and largest-moving left joints, state and
action over the ORIGINAL frames with the cut ranges shaded).
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from PIL import Image, ImageDraw

import trim_plan as T

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
DATA = FT / 'data_1223'
SOURCES = {'v5': FT / 'data_v5/lerobot/sg2_bin_v5_green', 'new': DATA / 'lerobot/sg2_bin_1223_green'}
CAMS = ('head', 'wrist_l', 'wrist_r')
SETS = ('sg2_1223_train', 'sg2_1223_heldout')


def main():
    mapping = json.loads((DATA / 'mapping.json').read_text())
    source = {name: T.load(root) for name, root in SOURCES.items()}
    out = DATA / 'check'
    out.mkdir(exist_ok=True)
    trained = {(m['source'], m['old']) for m in mapping['sg2_1223_train']}
    assert not trained & {(m['source'], m['old']) for m in mapping['sg2_1223_heldout']}, 'held-out episode in the train set'
    for name in SETS:
        built = T.load(DATA / 'lerobot' / name)
        worst = 0.0
        for m in mapping[name]:
            state, action = source[m['source']][m['old']]
            keep = T.plan(state, action)[0]
            new_state, new_action = built[m['new']]
            assert len(new_state) == int(keep.sum()) == m['frames_after']
            worst = max(worst, np.abs(new_state - state[keep]).max(), np.abs(new_action - action[keep]).max())
        print('%s: %d episodes, %d frames, state/action max difference to source %.2e' % (
            name, len(built), sum(len(s) for s, _ in built.values()), worst))

    picks = [('sg2_1223_train', 'v5', 0), ('sg2_1223_heldout', 'v5', 0), ('sg2_1223_train', 'new', 0),
             ('sg2_1223_train', 'new', 13), ('sg2_1223_heldout', 'new', 5)]
    rows = []
    for name, src, nth in picks:
        m = [x for x in mapping[name] if x['source'] == src][nth]
        data = LeRobotDataset('local/' + name, root=DATA / 'lerobot' / name, video_backend='pyav')
        assert list(data.meta.tasks.index) == [mapping['task']]
        start = int(sum(data.meta.episodes['length'][:m['new']]))
        state = T.load(DATA / 'lerobot' / name)[m['new']][0]
        row = Image.new('RGB', (3 * (424 + 180 + 180), 240), 'white')
        for k, frame in enumerate((0, T.grasp_frame(state), len(state) - 15)):
            item = data[start + frame]
            x = k * 784
            for cam, width in zip(CAMS, (424, 180, 180)):
                array = (item['observation.images.' + cam].permute(1, 2, 0).numpy() * 255).astype(np.uint8)
                row.paste(Image.fromarray(array).resize((width, 240)), (x, 0))
                x += width
            ImageDraw.Draw(row).text((k * 784 + 4, 4), '%s %s frame %d' % (name[9:], m['raw'], frame), fill=(255, 0, 0))
        rows.append(row)
    sheet = Image.new('RGB', (rows[0].width, 244 * len(rows)), 'black')
    for i, row in enumerate(rows):
        sheet.paste(row, (0, 244 * i))
    sheet.save(out / 'frames.jpg', quality=85)

    # plots over the original frames of the two most-cut episodes of each source
    every = [m for name in SETS for m in mapping[name]]
    chosen = []
    for src in ('v5', 'new'):
        chosen += sorted((m for m in every if m['source'] == src), key=lambda m: m['frames_after'] - m['frames_before'])[:2]
    plot = Image.new('RGB', (1200, 220 * len(chosen)), 'white')
    draw = ImageDraw.Draw(plot)
    for row, m in enumerate(chosen):
        state, action = source[m['source']][m['old']]
        n, top = len(state), 220 * row
        px = lambda i: int(i * 1199 / (n - 1))  # noqa: E731
        for a, b in m['cut']:
            draw.rectangle([px(a), top + 18, px(b), top + 214], fill=(255, 215, 215))
        joints = [7] + list(np.argsort(-np.ptp(state[:, :7], axis=0))[:2])
        lo, hi = min(state[:, joints].min(), action[:, joints].min()), max(state[:, joints].max(), action[:, joints].max())
        for j, colour in zip(joints, ((0, 0, 0), (0, 90, 220), (0, 150, 60))):
            for values, shade in ((action, 0.5), (state, 1.0)):
                c = tuple(int(255 - (255 - v) * shade) for v in colour)
                draw.line([(px(i), int(top + 212 - (values[i, j] - lo) / (hi - lo) * 190)) for i in range(n)], fill=c, width=2)
        draw.text((4, top + 4), '%s: %d -> %d frames (red = cut). black gripper_l, blue joint%d, green joint%d; dark state, light action' % (
            m['raw'], m['frames_before'], m['frames_after'], joints[1] + 1, joints[2] + 1), fill=(0, 0, 0))
    plot.save(out / 'joints.png')
    print('wrote', out / 'frames.jpg', out / 'joints.png')


if __name__ == '__main__':
    main()
