#!/usr/bin/env python3
"""Crop a product-image region for use inside the HyperFrames composition.

Original product images are often wide collages; each video scene wants one
clean band (a single car view, the brand strip, the sponsor band ...).
Pixel content is 100% from the original photo — this script only crops (and
optionally resizes) it.

Usage:
  python crop_asset.py src.png out.png --box 0,850,1500,1520
  python crop_asset.py src.png out.png --box 16,872,1234,1090 --width 1218
  python crop_asset.py src.png out.png --ratio 5.6 --anchor center   # by aspect ratio instead of box
"""
import argparse
import os
import sys


def main():
    ap = argparse.ArgumentParser(description="Crop (and optionally resize) a region of a product image.")
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--box", default=None, help="x0,y0,x1,y1 in source pixels (left, top, right, bottom)")
    ap.add_argument("--ratio", type=float, default=None, help="crop to this width/height ratio instead of --box (needs --anchor)")
    ap.add_argument("--anchor", default="center", choices=["center", "top", "bottom", "left", "right"], help="which side to keep with --ratio")
    ap.add_argument("--width", type=int, default=None, help="resize output to this width (keeps aspect)")
    ap.add_argument("--quality", type=int, default=92, help="JPEG quality when dst ends with .jpg")
    a = ap.parse_args()
    try:
        from PIL import Image
    except ImportError:
        sys.stderr.write("error: Pillow is required (python -m pip install pillow)\n")
        raise SystemExit(2)
    if not os.path.isfile(a.src):
        sys.stderr.write("error: source not found: %s\n" % a.src)
        raise SystemExit(2)
    im = Image.open(a.src)
    W, H = im.size
    if a.box:
        try:
            x0, y0, x1, y1 = [int(round(float(v))) for v in a.box.split(",")]
        except Exception:
            sys.stderr.write("error: --box must be x0,y0,x1,y1\n")
            raise SystemExit(2)
    elif a.ratio:
        r = a.ratio
        if W / H > r:                      # source wider than target -> crop width
            nw = int(round(H * r))
            if a.anchor == "left":
                x0 = 0
            elif a.anchor == "right":
                x0 = W - nw
            else:
                x0 = (W - nw) // 2
            x1, y0, y1 = x0 + nw, 0, H
        else:                              # source taller -> crop height
            nh = int(round(W / r))
            if a.anchor == "top":
                y0 = 0
            elif a.anchor == "bottom":
                y0 = H - nh
            else:
                y0 = (H - nh) // 2
            y1, x0, x1 = y0 + nh, 0, W
    else:
        sys.stderr.write("error: give --box or --ratio\n")
        raise SystemExit(2)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W, x1), min(H, y1)
    if x1 <= x0 or y1 <= y0:
        sys.stderr.write("error: empty crop box inside %dx%d\n" % (W, H))
        raise SystemExit(2)
    out = im.crop((x0, y0, x1, y1))
    if a.width and out.width != a.width:
        out = out.resize((a.width, max(1, int(round(out.height * a.width / out.width)))), Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(a.dst)), exist_ok=True)
    if a.dst.lower().endswith((".jpg", ".jpeg")):
        out.convert("RGB").save(a.dst, quality=a.quality)
    else:
        out.save(a.dst)
    print("cropped %s (%dx%d) -> %s (%dx%d)" % (a.src, W, H, a.dst, out.width, out.height))


if __name__ == "__main__":
    main()
