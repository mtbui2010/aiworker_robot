"""`check.py box`: crop of the bin from the last head frame of every run.
`check.py seq RUN FIRST LAST [STEP]`: head (and right wrist) frames of one run, to judge a moment frame by frame."""
import glob
import sys

from PIL import Image, ImageDraw

from common import OUT, load, run_dirs


def box_sheet():
    runs = [load(f) for f in run_dirs()]
    cell = (260, 200)
    sheet = Image.new("RGB", (cell[0] * 7, cell[1] * ((len(runs) + 6) // 7)), "black")
    draw = ImageDraw.Draw(sheet)
    for n, run in enumerate(runs):
        heads = sorted(glob.glob(run["folder"] + "/images/*_head.jpg"))
        image = Image.open(heads[-1])
        w, h = image.size
        crop = image.crop((int(w * .42), int(h * .42), int(w * .97), int(h * 1.0))).resize(cell)
        x, y = n % 7 * cell[0], n // 7 * cell[1]
        sheet.paste(crop, (x, y))
        draw.rectangle([x, y, x + 60, y + 14], fill="white")
        draw.text((x + 3, y + 2), run["run"], fill="black")
    sheet.save(OUT + "/sheets/box_end.jpg", quality=88)


def sequence(name, first, last, step=1):
    run = load([f for f in run_dirs() if "_" + name + "_" in f][0])
    indices = list(range(first, min(last, run["n_obs"] - 1) + 1, step))
    sheet = Image.new("RGB", (320 * min(len(indices), 6), 360 * ((len(indices) + 5) // 6)), "black")
    draw = ImageDraw.Draw(sheet)
    for n, index in enumerate(indices):
        x, y = n % 6 * 320, n // 6 * 360
        for row, camera in enumerate(("head", "wrist_r")):
            image = Image.open("%s/images/%04d_%s.jpg" % (run["folder"], index, camera)).resize((320, 180))
            sheet.paste(image, (x, y + row * 180))
        draw.rectangle([x, y, x + 90, y + 14], fill="white")
        draw.text((x + 3, y + 2), "%s #%d" % (name, index), fill="black")
    sheet.save("%s/sheets/seq_%s_%d.jpg" % (OUT, name, first), quality=85)


if sys.argv[1] == "box":
    box_sheet()
else:
    sequence(sys.argv[2], *map(int, sys.argv[3:]))
