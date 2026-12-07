#!/usr/bin/env python3
"""Art from the illustration library (available-images/) for the A4 handbook.

Every variant follows the edge rule: art is crisp only where it bleeds off the trim, and every
edge that meets text or paper fades with a smooth, gently irregular mask.

  vignette  in-text illustration inside a column or in the page centre: fades on all sides
            (shape "rect" = soft rounded rectangle, "oval" = ellipse for the centre pieces)
  cutout    an object spot painted on black: the black is keyed out so the object sits on the
            paper, with a soft contact shadow
  plate     bottom plate that fills the space under a chapter's last lines: bleeds off the foot
            and both page sides, fades only at the top where it meets the text
"""
import glob, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
LIB = os.path.join(REPO, "available-images")
OUT = os.path.join(HERE, "img")
os.makedirs(OUT, exist_ok=True)
PAPER = np.array([238, 227, 203], np.float32)


def lib(n):
    """Library image by catalogue number."""
    hits = glob.glob(os.path.join(LIB, "*", "originals", f"{int(n):03d}-*.png"))
    if not hits:
        raise SystemExit(f"art {n} not found in available-images/")
    return hits[0]


def fractal(h, w, octaves=3, base=2, seed=0, persist=0.5):
    r = np.random.default_rng(seed)
    acc, amp, tot = np.zeros((h, w), np.float32), 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        small = r.random((max(2, int(n * h / max(h, w))) + 1, max(2, int(n * w / max(h, w))) + 1)).astype(np.float32)
        im = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        acc += amp * (np.asarray(im, np.float32) / 255 - 0.5)
        tot += amp
        amp *= persist
    return acc / tot


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def _load(n, crop=None, maxw=1400):
    im = Image.open(lib(n)).convert("RGB")
    if crop:
        W, H = im.size
        im = im.crop((int(crop[0] * W), int(crop[1] * H), int(crop[2] * W), int(crop[3] * H)))
    if im.width > maxw:
        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    return im


def _save(im, a, out, tint=0.45):
    arr = np.asarray(im, np.float32)
    k = ((1 - a) ** 2)[..., None] * tint      # warm the fading edge towards the paper colour
    arr = arr * (1 - k) + PAPER * k
    p = os.path.join(OUT, out + ".png")
    Image.fromarray(np.dstack([arr, a * 255]).clip(0, 255).astype(np.uint8), "RGBA").save(p, optimize=True)
    return p


def vignette(n, out, crop=None, shape="rect", width=0.16, seed=1, maxw=1400):
    im = _load(n, crop, maxw)
    w, h = im.size
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    noise = fractal(h, w, 3, 2, seed)
    if shape == "oval":
        u, v = (x + 0.5) / w * 2 - 1, (y + 0.5) / h * 2 - 1
        r = np.sqrt(u * u + v * v)
        a = smooth(1.0, 1.0 - 2.2 * width, r + 0.10 * noise)
    else:
        s = min(w, h)
        d = np.minimum.reduce([x / s, (w - 1 - x) / s, y / s, (h - 1 - y) / s])
        a = smooth(0.01, width, d + 0.05 * noise)
    return _save(im, a, out)


def cutout(n, out, maxw=900, pad=0.02, thresh=7, close=9):
    """Key the pure-black studio background out of an object spot."""
    im = _load(n, None, maxw)
    arr = np.asarray(im, np.float32)
    lum = arr.max(axis=2)
    # background = dark pixels connected to the border (keeps dark parts inside the object)
    obj = Image.fromarray(((lum >= thresh) * 255).astype(np.uint8))
    obj = obj.filter(ImageFilter.MaxFilter(close)).filter(ImageFilter.MinFilter(close))   # seal thin gaps
    dark = Image.fromarray(255 - np.asarray(obj))
    w, h = im.size
    big = Image.new("L", (w + 2, h + 2), 255)
    big.paste(dark, (1, 1))
    ImageDraw.floodfill(big, (0, 0), 128)
    bg = (np.asarray(big)[1:-1, 1:-1] == 128)
    m = Image.fromarray(((~bg) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    a = np.asarray(m, np.float32) / 255
    # trim to the object, with a little room
    ys, xs = np.where(a > 0.05)
    p = int(pad * max(w, h))
    x0, x1, y0, y1 = max(xs.min() - p, 0), min(xs.max() + p, w), max(ys.min() - p, 0), min(ys.max() + p, h)
    rgb = arr[y0:y1, x0:x1]
    a = a[y0:y1, x0:x1]
    # contact shadow, offset down-right, so the object sits on the page
    sh = Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(10))
    sh = np.roll(np.roll(np.asarray(sh, np.float32) / 255, 8, 0), 6, 1) * 0.32
    shade = np.array([120, 92, 60], np.float32)
    A = a + sh * (1 - a)
    col = (rgb * a[..., None] + shade * (sh * (1 - a))[..., None]) / np.maximum(A, 1e-4)[..., None]
    pth = os.path.join(OUT, out + ".png")
    Image.fromarray(np.dstack([col, A * 255]).clip(0, 255).astype(np.uint8), "RGBA").save(pth, optimize=True)
    return pth


def plate(n, out, w_pt, h_pt, focus=0.5, fade_pt=70, sides="t", seed=3, px_per_pt=2.6):
    """Crop a library image to w_pt x h_pt (points) and fade the given sides (t/l/r/b)."""
    im = Image.open(lib(n)).convert("RGB")
    W, H = im.size
    ar = w_pt / h_pt
    if W / H > ar:   # too wide: crop sides around the horizontal centre
        cw = H * ar
        x0 = (W - cw) / 2
        box = (x0, 0, x0 + cw, H)
    else:            # too tall: crop a band around `focus`
        ch = W / ar
        y0 = min(max(focus * H - ch / 2, 0), H - ch)
        box = (0, y0, W, y0 + ch)
    im = im.crop(tuple(int(round(v)) for v in box))
    tw = min(int(w_pt * px_per_pt), 1800)
    im = im.resize((tw, max(1, round(tw / ar))), Image.LANCZOS)
    w, h = im.size
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    f = fade_pt * w / w_pt
    noise = fractal(h, w, 3, 2, seed) * f * 0.35
    d = np.full((h, w), 1e9, np.float32)
    if "t" in sides: d = np.minimum(d, y)
    if "b" in sides: d = np.minimum(d, h - 1 - y)
    if "l" in sides: d = np.minimum(d, x)
    if "r" in sides: d = np.minimum(d, w - 1 - x)
    a = smooth(0.02 * f, f, d + noise)
    return _save(im, a, out)


def corner(n, out, side="right", p=3.0, seed=5, maxw=1400, aspect=None):
    """Corner piece: crisp where it bleeds off the outer edge and the foot, fading towards the
    text along a rounded (superelliptic) edge, so the text wraps it in a curve."""
    im = _load(n, None, maxw)
    if aspect and im.height > im.width * aspect:      # crop to the frame, keeping the lower part
        ch = int(im.width * aspect)
        im = im.crop((0, im.height - ch - (im.height - ch) // 3, im.width, im.height - (im.height - ch) // 3))
    w, h = im.size
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    u = (w - 1 - x) / w if side == "right" else x / w       # 0 at the outer edge
    v = (h - 1 - y) / h                                     # 0 at the foot
    r = (u ** p + v ** p) ** (1 / p)
    a = smooth(1.0, 0.70, r + 0.07 * fractal(h, w, 3, 2, seed))
    return _save(im, a, out)


def flat(out, w, h, rgba):
    """Flat probe picture (layout probes only)."""
    p = os.path.join(OUT, out + ".png")
    Image.new("RGBA", (w, h), rgba).save(p)
    return p
