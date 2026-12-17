"""Tile images into a labeled contact sheet.

usage: python scripts/contact_sheet.py out.png img1.png img2.png ... [--cols 3] [--width 640] [--title "..."]
       [--labels "first|second|..."]
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def sheet(out, paths, cols=3, width=640, title=None, labels=None, bg=(246, 245, 242)):
    ims = [Image.open(p).convert("RGB") for p in paths]
    cell_h = max(int(width * im.height / im.width) for im in ims)
    pad, lab = 16, 26
    top = 56 if title else pad
    rows = (len(ims) + cols - 1) // cols
    W = cols * width + (cols + 1) * pad
    H = top + rows * (cell_h + lab + pad)
    canvas = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(canvas)
    if title:
        d.text((pad, 16), title, fill=(30, 30, 30), font=font(24))
    f = font(15)
    for k, im in enumerate(ims):
        r, c = divmod(k, cols)
        h = int(width * im.height / im.width)
        im = im.resize((width, h), Image.LANCZOS)
        x = pad + c * (width + pad)
        y = top + r * (cell_h + lab + pad)
        canvas.paste(im, (x, y))
        name = labels[k] if labels else os.path.splitext(os.path.basename(paths[k]))[0]
        d.text((x, y + h + 4), name, fill=(60, 60, 60), font=f)
    canvas.save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("images", nargs="+")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--title", default=None)
    ap.add_argument("--labels", default=None, help="'|'-separated captions, one per image")
    a = ap.parse_args()
    labels = a.labels.split("|") if a.labels else None
    print(sheet(a.out, a.images, a.cols, a.width, a.title, labels))
