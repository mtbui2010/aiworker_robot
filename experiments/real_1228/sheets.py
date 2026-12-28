"""Contact sheets: per run the head / left wrist / right wrist frames at the key moments, two runs per sheet."""
import os

from PIL import Image, ImageDraw

from common import OUT, closings, load, obs_at, run_dirs

CELL = (320, 180)


def moments(run):
    """(label, observation index) at: start, left close, after the lift, right close, after the left opened, end."""
    last = max(run["n_obs"] - 1, 0)
    left, right = closings(run, 7), closings(run, 15)
    picks = [("start", 0)]
    first = left[0][0] if left else None
    # the longest right closing is the handover one (short blips are ignored)
    main_right = max(right, key=lambda c: (c[1] or len(run["t"])) - c[0]) if right else None
    picks.append(("L close", obs_at(run, first + 6) if first is not None else last // 3))
    picks.append(("L close+3s", obs_at(run, first + 50) if first is not None else last // 2))
    picks.append(("R close", obs_at(run, main_right[0] + 8) if main_right else last * 2 // 3))
    opened = left[0][1] if left and left[0][1] is not None else None
    picks.append(("L open+1s", obs_at(run, opened + 15) if opened is not None else last * 5 // 6))
    picks.append(("end", last))
    return picks


def strip(run):
    canvas = Image.new("RGB", (CELL[0] * 6, CELL[1] * 3 + 18), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((4, 3), "%s  %s  %s" % (run["run"], run["model"], "CANCELLED" if run["cancelled"] else ""), fill="black")
    for column, (label, index) in enumerate(moments(run)):
        for row, camera in enumerate(("head", "wrist_l", "wrist_r")):
            path = "%s/images/%04d_%s.jpg" % (run["folder"], index, camera)
            if os.path.exists(path):
                canvas.paste(Image.open(path).resize(CELL), (column * CELL[0], 18 + row * CELL[1]))
        draw.rectangle([column * CELL[0], 18, column * CELL[0] + 100, 32], fill="white")
        draw.text((column * CELL[0] + 3, 20), "%s #%d" % (label, index), fill="red")
    return canvas


if __name__ == "__main__":
    os.makedirs(OUT + "/sheets", exist_ok=True)
    runs = [r for r in map(load, run_dirs()) if r["n_obs"]]
    for number in range(0, len(runs), 2):
        parts = [strip(r) for r in runs[number:number + 2]]
        sheet = Image.new("RGB", (parts[0].width, sum(p.height + 6 for p in parts)), "black")
        y = 0
        for part in parts:
            sheet.paste(part, (0, y))
            y += part.height + 6
        sheet.save(OUT + "/sheets/sheet_%02d.jpg" % (number // 2), quality=85)
    print(len(runs), "runs", (len(runs) + 1) // 2, "sheets")
