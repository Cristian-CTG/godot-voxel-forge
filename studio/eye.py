"""Second look at a picture and a photo of the piece: finds the exact framing and says where, and in what, they still differ.

It runs apart from the studio because it needs libraries: uv run --with numpy,pillow,scipy,onnxruntime eye.py
What each measure is for (tested on planted faults): meaning sees shapes that are missing or wrong; colour, tones; light, how bright;
sparks, small things that stand out by light or colour, such as eyes, runes and buckles; detail, how much fine drawing there is. No single one sees everything.
"""
import hashlib
import json
import math
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blueprint
import cameras

MODEL = "https://huggingface.co/onnx-community/dinov2-small/resolve/main/onnx/model.onnx"      # DINOv2 small, Apache 2.0, 88 MB
SIDE = 32      # patches in each direction
KINDS = ("meaning", "colour", "light", "sparks", "detail")
TELL = {"meaning": "another shape or drawing", "colour": "another tone", "light": "", "sparks": "", "detail": ""}
_net = None


def net():
    global _net
    if _net is None:
        import onnxruntime as ort
        try:
            ort.preload_dlls()
        except Exception:
            pass
        home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "godot-voxel-forge"
        path = Path(os.environ.get("VOXEL_FORGE_EYE") or home / "dinov2-small.onnx")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(".part")
            urllib.request.urlretrieve(MODEL, part)
            part.rename(path)
        o = ort.SessionOptions()
        o.log_severity_level = 3
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")      # as fast, with much less processor: Godot works at the same time
        o.intra_op_num_threads = max(1, (os.cpu_count() or 2) // 2)      # two pictures at once, each with half of the threads, take a third less
        _net = ort.InferenceSession(str(path), o, providers=[p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()])
    return _net


def patches(im, side=None):
    """What each patch shows, as a direction: two patches that show the same thing point the same way, whatever their pixels."""
    return many_patches([im], side or SIDE)[0]


class Memory:
    """What the network saw in the picture, from one call to the next: the picture does not change, and it is half of the work."""
    def __init__(self, path):
        self.path, self.had, self.used = path, {}, {}
        try:
            with np.load(path) as f:
                self.had = {k: f[k] for k in f.files}
        except Exception:      # none yet, or cut short
            pass

    def patches(self, ims, side):
        keys = [hashlib.sha1(im.convert("RGB").tobytes() + repr((im.size, side, MODEL)).encode()).hexdigest() for im in ims]
        new = [i for i, k in enumerate(keys) if k not in self.had]
        for i, f in zip(new, many_patches([ims[i].convert("RGB") for i in new], side) if new else []):
            self.had[keys[i]] = f.astype(np.float16)
        self.used.update({k: self.had[k] for k in keys})
        return [self.had[k].astype(np.float32) for k in keys]

    def save(self):
        if self.path:
            np.savez(str(self.path), **self.used)


def many_patches(ims, side):
    """The same for several pictures at once."""
    n, out = side * 14, []
    for i in range(0, len(ims), 8):
        x = np.stack([(np.asarray(im.resize((n, n), Image.BICUBIC), np.float32) / 255 - [.485, .456, .406]) / [.229, .224, .225] for im in ims[i:i + 8]])
        f = net().run(None, {net().get_inputs()[0].name: x.transpose(0, 3, 1, 2).astype(np.float32)})[0][:, 1:]
        out.append(f / np.linalg.norm(f, axis=2, keepdims=True))
    return np.concatenate(out)


def oklab(im):
    a = np.asarray(im, float) / 255
    a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    l, m, s = np.cbrt(a @ np.array([[.4122214708, .2119034982, .0883024619], [.5363325363, .6806995451, .2817188376], [.0514459929, .1073969566, .6299787005]])).transpose(2, 0, 1)
    return np.stack([.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s], -1)


def total(score):
    """One number. Shape counts double: it is what agreed with the person who judged; the other four, alone, did not."""
    return (sum(score.values()) + score["meaning"]) / (len(score) + 1)


def linear(im):
    a = np.asarray(im.convert("RGB"), float) / 255
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def light_of(ref, mask, here, photos):
    """The light of a picture: the mix of one sun and of what comes from everywhere that makes the piece look like it.

    photos(suns) -> the piece under each of those suns; None instead of a sun: only its paint. Light adds up, so the mix is solved and not guessed.
    Shadows are in the photos: without them a cube, that shows three faces, does not say where the sun is. here: direction to the camera.
    Returns {to, sun, ambient} in linear light, or None.
    """
    def ready(im):
        a = np.asarray(im.convert("RGBA"), float)
        v = linear(im)
        return np.stack([nd.gaussian_filter(v[..., c], 1.5) for c in range(3)], 2), a[..., 3] > 127

    see = ready(ref)[0]
    paint, cut = ready(photos([None])[0])
    ok = nd.binary_erosion(cut, iterations=3) & (paint.max(2) > .004)
    if mask is not None:
        ok &= nd.binary_erosion(mask, iterations=3)
    if ok.sum() < 400:
        return None
    at = np.flatnonzero(ok.ravel())
    at = at[np.random.default_rng(0).permutation(len(at))[:6000]]
    see, p = see.reshape(-1, 3)[at], paint.reshape(-1, 3)[at]
    white = (1.0, 1.0, 1.0)

    def judge(ways):
        out = []
        for d, im in zip(ways, photos([{"to": [float(v) for v in d], "sun": white, "ambient": (0.0, 0.0, 0.0)} for d in ways])):
            k = ready(im)[0].reshape(-1, 3)[at]
            amb, sun, bad = np.zeros(3), np.zeros(3), 0.0
            for c in range(3):
                x, trust = np.array([.5, .5]), np.ones(len(at))
                for _ in range(6):
                    g = trust / (p[:, c] * x[0] + k[:, c] * x[1] + .03)      # a dark error is seen more than a light one
                    A = np.stack([p[:, c], k[:, c]], 1) * g[:, None]
                    b = see[:, c] * g
                    M = A.T @ A + np.eye(2) * 1e-6
                    x = np.linalg.solve(M, A.T @ b)
                    if x[1] < 0:
                        x = np.array([A[:, 0] @ b / M[0, 0], 0.0])
                    if x[0] < .03:
                        x = np.array([.03, max(0.0, A[:, 1] @ (b - A[:, 0] * .03) / M[1, 1])])
                    now = p[:, c] * x[0] + k[:, c] * x[1]
                    r = np.abs(see[:, c] - now) / (now + .03)
                    trust = 1 / np.sqrt(np.maximum(1, r / .15))      # other paint and lights of its own pull little
                amb[c], sun[c] = x
                bad += np.minimum(r, .6).mean()
            out.append((bad / 3, d, amb, sun))
        return out

    turn = math.atan2(here[0], here[2])
    way = lambda a, h: np.array([math.sin(turn + a) * math.cos(h), math.sin(h), math.cos(turn + a) * math.cos(h)])
    got = judge([way(math.radians(a), math.radians(h)) for h in (15, 40, 65) for a in range(0, 360, 30)] + [way(0, math.radians(89))])
    for wide in (14, 7, 3.5):
        got.sort(key=lambda t: t[0])
        near = []
        for _, d, _, _ in got[:3 if wide > 10 else 1]:
            h, a = math.asin(min(1, d[1])), math.atan2(d[0], d[2]) - turn
            w = math.radians(wide)
            near += [way(a + i * w / max(.3, math.cos(h)), min(1.55, max(.05, h + j * w))) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]
        got += judge(near)
    got.sort(key=lambda t: t[0])
    bad, d, amb, sun = got[0]
    alike_ = [t[1] for t in got if t[0] < bad * 1.06 + .002]      # others that explain it as well: how sure the direction is
    return {"to": d.tolist(), "sun": sun.tolist(), "ambient": amb.tolist(), "left": float(bad), "doubt": float(max(math.degrees(math.acos(min(1, max(-1, d @ o)))) for o in alike_))}


class Seen:
    """n: patches in each direction. f: what they show, if it is known. fig: where the thing is, if it is known."""
    def __init__(self, im, back=None, n=SIDE, f=None, fig=None):
        self.im, self.n = im.convert("RGB"), n
        self.f = patches(self.im, n) if f is None else f
        q = n * 12
        self.lab = oklab(self.im.resize((q, q), Image.LANCZOS))
        if back is None and fig is None:      # the plain colour of the border
            edge = np.concatenate([self.lab[:6].reshape(-1, 3), self.lab[-6:].reshape(-1, 3), self.lab[:, :6].reshape(-1, 3), self.lab[:, -6:].reshape(-1, 3)])
            near = [(np.linalg.norm(edge - c, axis=1) < .035).sum() for c in edge[::7]]
            back = edge[::7][int(np.argmax(near))]
        self.back = back
        self.fig = nd.binary_opening(np.linalg.norm(self.lab - back, axis=-1) > .06, np.ones((3, 3))) if fig is None else np.asarray(Image.fromarray(fig).resize((q, q)))
        cut = lambda a: a.reshape(n, 12, n, 12, *a.shape[2:]).swapaxes(1, 2).reshape(n * n, 144, *a.shape[2:])
        self.on = cut(self.fig).mean(1) > (.5 if fig is None else .3)
        t = cut(self.lab)
        self.tone = np.median(t, axis=1)
        self.spark = np.percentile(t[..., 0], 94, axis=1)
        fine = np.abs(self.lab[..., 0] - nd.gaussian_filter(self.lab[..., 0], 2.5))
        self.fine = cut(fine).mean(1)


def alike(a, b):
    return float((a.f * b).sum(1)[a.on].mean())


def compare(a, b):
    """Maps SIDE x SIDE, 0 the same and 1 quite different, and one number for each measure."""
    n = a.n
    yy, xx = np.divmod(np.arange(n * n), n)
    near = np.maximum(np.abs(yy[:, None] - yy), np.abs(xx[:, None] - xx)) <= 1      # a patch may be one place away
    s = np.where(near, a.f @ b.f.T, -1).max(1)
    both = a.on & b.on
    d = {"meaning": np.clip((.92 - s) / .55, 0, 1), "colour": np.clip(np.linalg.norm(a.tone[:, 1:] - b.tone[:, 1:], axis=1) / .10, 0, 1) * both,
         "light": np.clip(np.abs(a.tone[:, 0] - b.tone[:, 0]) / .25, 0, 1) * both}
    soft = lambda v, how: how(v.reshape(n, n)).ravel()
    # small lights: the brightest around, so that being one patch away is not a fault
    top = lambda v: soft(v, lambda q: nd.maximum_filter(q, 3))
    d["sparks"] = np.clip(np.abs(top(a.spark - a.tone[:, 0]) - top(b.spark - b.tone[:, 0])) / .30, 0, 1) * both
    blur = lambda v: soft(v, lambda q: nd.gaussian_filter(q, 1.2))
    d["detail"] = np.clip(np.abs(np.log((blur(a.fine) + .004) / (blur(b.fine) + .004))) / 1.2, 0, 1) * both
    any_ = a.on | b.on
    for k in d:
        d[k] = d[k] * any_
    score = {k: 100 * (1 - float(d[k][any_].mean())) for k in d}
    each = lambda l: 100 * sum(min(t[2], 1) * t[3] for t in l) / sum(t[3] for t in l)
    l = [each(q) for q in (lamps(a, b), spots(a, b)) if q]      # an average of the brightness said that a face without eyes was closer: each light counts for itself
    score["sparks"] = sum(l) / len(l) if l else 100.0
    return d, score


# --- part by part: an average hides a buckle that is missing, or eyes without pupils ------------------------------------------
LITTLE = 16      # patches in each direction of the picture of one part


def group(name):
    """finger_Index_Left -> finger_Left: what is too small alone is judged with its sisters"""
    w = name.replace(".", "_").split("_")
    return w[0] + next(("_" + q for q in w[1:] if q in ("Left", "Right", "L", "R")), "")


def places(ids, names):
    """Where each part is seen: {name: (mask, box)}. ids: picture with one colour for each part, as studio.gd paints it"""
    a = np.asarray(ids.convert("RGBA")).astype(int)
    which = np.round(a[..., :3] / 8).astype(int) - 1
    which = np.where(a[..., 3] < 128, -1, which[..., 0] + which[..., 1] * 31 + which[..., 2] * 961 - 1)
    h, w = which.shape
    least = max(150, .0022 * h * w)
    own = {}
    for i in np.unique(which):
        if 0 <= i < len(names):
            own.setdefault(names[i], np.zeros((h, w), bool))[which == i] = True
    out = {}
    for k, m in own.items():
        out.setdefault(k if m.sum() >= least else group(k), np.zeros((h, w), bool))[m] = True
    done = {}
    for k, m in out.items():
        if m.sum() < least * .25:      # hardly seen from here
            continue
        m = nd.binary_dilation(m, iterations=max(1, round(h / 400)))      # its border counts
        y, x = np.where(m.any(1))[0], np.where(m.any(0))[0]
        r = max(8, .12 * max(y[-1] - y[0], x[-1] - x[0]))
        # never very narrow: the network sees it square
        wide, high = max(x[-1] - x[0] + 2 * r, (y[-1] - y[0]) * .5), max(y[-1] - y[0] + 2 * r, (x[-1] - x[0]) * .5)
        cx, cy = (x[0] + x[-1]) / 2, (y[0] + y[-1]) / 2
        done[k] = (m, (max(0, int(cx - wide / 2)), max(0, int(cy - high / 2)), min(w, int(cx + wide / 2) + 1), min(h, int(cy + high / 2) + 1)))
    return done


def parted(im, where, memory=None):
    """Each part of a picture, looked at from near"""
    ims = [im.crop(b) for _, b in where.values()]
    f = memory.patches(ims, LITTLE) if memory else many_patches(ims, LITTLE)
    with ThreadPoolExecutor(4) as many:
        seen = list(many.map(lambda a: Seen(a[1], n=LITTLE, f=a[2], fig=a[0][0][a[0][1][1]:a[0][1][3], a[0][1][0]:a[0][1][2]]), zip(where.values(), ims, f)))
    return dict(zip(where, seen))


def by_part(a, b):
    """{part: (number, what is different in words)}"""
    out = {}
    keys = [k for k in a if a[k].on.sum() >= 3]
    with ThreadPoolExecutor(4) as many:
        scores = list(many.map(lambda k: compare(a[k], b[k])[1], keys))
    for k, score in zip(keys, scores):
        on = a[k].on
        say = []
        ta, tb = np.median(a[k].tone[on], 0), np.median(b[k].tone[on], 0)
        if score["meaning"] < 62:
            say.append("another shape or drawing")
        if abs(ta[0] - tb[0]) > .04:
            say.append("darker" if tb[0] < ta[0] else "lighter")
        if np.linalg.norm(ta[1:] - tb[1:]) > .025:
            say.append(f"another tone: {hexed(tb)}, the reference {hexed(ta)}")
        fa, fb = a[k].fine[on].mean(), b[k].fine[on].mean()
        if max(fa, fb) / (min(fa, fb) + 1e-6) > 1.4:
            say.append("less detail" if fb < fa else "more detail")
        out[k] = (total(score), say)
    return out


def clean(im, alpha=None):
    """The picture without its decoration (grid, frame, letters): what is not the thing becomes plain background. Also the outline."""
    try:
        mask, back, level = blueprint.figure(im)
        if alpha is not None:
            mask, level = alpha, min(level, 20)
    except blueprint.Wrong:
        return im, None, None
    share = mask.mean()
    if not .03 < share < .9:      # a photo with a real background: better not to touch it
        return im, None, None
    a = np.asarray(im, float).copy()
    a[~nd.binary_dilation(nd.binary_fill_holes(mask), iterations=2)] = back      # what is inside stays: it can be a dark face
    return Image.fromarray(a.astype(np.uint8)), mask, level


def on_paper(path, back):
    """A photo of the piece over the background of the picture, and its exact outline: dark clothes on a dark background are not guessed."""
    im = Image.open(path)
    if back is None or "A" not in im.getbands():
        return im.convert("RGB")
    a = np.asarray(im.convert("RGBA"), float)
    cut = a[..., 3] > 127
    if cut.all() or not cut.any():      # it brought its own scene
        return im.convert("RGB")
    k = a[..., 3:] / 255
    out = Image.fromarray((a[..., :3] * k + np.asarray(back) * (1 - k)).clip(0, 255).astype(np.uint8))
    out.cut = cut
    return out


def touches(mask):
    """Is the thing cut by the border? Then its outline does not say where its middle is."""
    return max(mask[:2].mean(), mask[-2:].mean(), mask[:, :2].mean(), mask[:, -2:].mean()) > .08


def outline(im, level):
    """Outline of a photo of the piece, against its own plain background."""
    if getattr(im, "cut", None) is not None:
        return im.cut
    a = np.asarray(im, float)
    edge = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    return np.linalg.norm(a - np.median(edge, axis=0), axis=2) > level


def refine(ref, start, shoot, mask=None, level=None, flat=False, sure=False):
    """start: (yaw, up, pixels per metre, x, y of the middle of the piece). shoot([q]) -> pictures. Returns the best and its likeness."""
    w, h = ref.im.size
    small = {}
    tiny = SIDE // 2      # to get near, small photos are enough, and they take a quarter of the time
    f = patches(ref.im, tiny)
    on = ref.on.reshape(tiny, 2, tiny, 2).mean((1, 3)).ravel() > .5

    def value(im, near):
        v = alike(ref, patches(im)) if near or not on.any() else float((f * patches(im, tiny)).sum(1)[on].mean())
        if mask is None:
            return v
        if im.size not in small:
            small[im.size] = np.asarray(Image.fromarray(mask).resize(im.size))
        m, o = small[im.size], outline(im, level)
        # where it ends helps to place it; with much weight, the camera turns to hide the faults of the piece
        return v + (1.0 if flat else .25) * (m & o).sum() / max(1, (m | o).sum())

    seen = {}
    many = ThreadPoolExecutor(2)
    net()

    def look(l, near=False):      # some places are reached by two ways
        key = lambda q: (near, *(round(c, 3) for c in q))
        new = list({key(q): q for q in l if key(q) not in seen}.items())
        ahead = {}
        for (k, _), im in zip(new, shoot([q for _, q in new], not near) if new else []):
            ahead[k] = many.submit(value, im, near)
        seen.update({k: v.result() for k, v in ahead.items()})
        return [seen[key(q)] for q in l]

    # first the size and the place, around what was said
    def lay(q):
        """Moves and scales it until its outline lies over the one of the picture"""
        for _ in range(3):
            o = outline(shoot([q], True)[0], level)
            if not o.any():
                return q
            big = np.asarray(Image.fromarray(mask).resize((o.shape[1], o.shape[0])))
            k = w / o.shape[1]
            (ay, ax), (by, bx) = [[c.mean() * k for c in np.where(z)] for z in (big, o)]
            z = float(np.clip(math.sqrt(big.sum() / o.sum()), .4, 2.5))
            q = (q[0], q[1], q[2] * z, ax + (q[3] - bx) * z, ay + (q[4] - by) * z)
            if abs(z - 1) < .02 and math.hypot(ax - bx, ay - by) < .01 * w:
                break
        return q

    laid = mask is not None and not touches(mask)
    if laid:
        start = lay(start)
    yaw, up, s, x, y = start
    first = [start] if laid and sure else [(yaw, up, s * z, w / 2 + (x - w / 2) * z + i * w * .16, h / 2 + (y - h / 2) * z + j * h * .16) for z in ((.85, 1.0, 1.18) if laid else (.72, .85, 1.0, 1.18, 1.4)) for i in (-1, 0, 1) for j in (-1, 0, 1)]
    v = look(first)
    order = np.argsort(v)[::-1][:3]
    pool = [(v[i], first[i]) for i in order]
    last = False
    for dy, du, dz, dp in (((7, 0, 1.06, .04),) if sure else ((12, 8, 1.12, .07), (7, 5, 1.06, .04))) + ((4, 3, 1.03, .02), (2, 1.5, 1.015, .01)):
        near = dy < 5
        if near != last:
            last = near      # the numbers of small photos are not comparable with those of large ones
            pool = list(zip(look([q for _, q in pool], near), [q for _, q in pool]))
        for again in range(2):
            trial = []
            for _, q in pool:
                for a, b, z, i, j in (() if flat or sure and dy > 5 else ((dy, 0, 1, 0, 0), (-dy, 0, 1, 0, 0), (0, du, 1, 0, 0), (0, -du, 1, 0, 0))) + ((0, 0, dz, 0, 0), (0, 0, 1 / dz, 0, 0), (0, 0, 1, dp, 0), (0, 0, 1, -dp, 0), (0, 0, 1, 0, dp), (0, 0, 1, 0, -dp)):
                    trial.append((q[0] + a, max(-60, min(88, q[1] + b)), q[2] * z, w / 2 + (q[3] - w / 2) * z + i * w, h / 2 + (q[4] - h / 2) * z + j * h))
            v = look(trial, near)
            pool = sorted(pool + list(zip(v, trial)), key=lambda t: -t[0])
            pool = pool[:2 if dy > 5 else 1]
    return pool[0][1], pool[0][0]


def lens(q, w, h, mid):
    """Camera of cameras.py from those five numbers."""
    m = cameras.looking(q[0], q[1])
    return (m, q[2], (q[3] - w / 2) / q[2] - sum(a * b for a, b in zip(m[0], mid)), (h / 2 - q[4]) / q[2] - sum(a * b for a, b in zip(m[1], mid)), 0.0)


def lamps(a, b):
    """Small lights of the reference (eyes, runes, sparks), one by one: an average hides them. [(x, y, share that yours has)], of 0 to 1"""
    n = a.lab.shape[0]
    over = lambda s: s.lab[..., 0] - nd.gaussian_filter(s.lab[..., 0], n / 24)
    ra, rb = over(a), over(b)
    names, many = nd.label(ra > max(.14, np.percentile(ra[a.fig], 97) * .8 if a.fig.any() else 1))
    out = []
    for i, cut in enumerate(nd.find_objects(names)):
        here = names[cut] == i + 1
        if here.sum() < (n / 90) ** 2 or max(here.shape) > n / 5:
            continue
        r = n // 26
        wide = tuple(slice(max(0, c.start - r), c.stop + r) for c in cut)
        want = np.percentile(ra[cut][here], 80)
        k = min(here.sum(), rb[wide].size)
        have = np.sort(rb[wide].ravel())[-int(k):].mean()
        cy, cx = [(c.start + c.stop) / 2 / n for c in cut]
        out.append((cx, cy, float(np.clip(have / want, 0, 1.5)), float(want * here.sum())))
    return sorted(out, key=lambda t: -t[3])[:12]


def spots(a, b):
    """Small spots that stand out by their colour and not by their light: orange eyes, buckles, cheeks. As lamps: [(x, y, share that yours has, weight)]"""
    n = a.lab.shape[0]

    def over(s):      # against what is around, without the background
        f = s.fig.astype(float)
        w = nd.gaussian_filter(f, n / 24) + 1e-6
        ab = s.lab[..., 1:]
        return np.stack([(ab[..., i] - nd.gaussian_filter(ab[..., i] * f, n / 24) / w) * f for i in (0, 1)], -1)

    ra, rb = over(a), over(b)
    inner = nd.binary_erosion(a.fig, iterations=max(1, n // 130))      # the border mixes with the background
    names, _ = nd.label((np.linalg.norm(ra, axis=2) > .035) & inner)
    out = []
    for i, cut in enumerate(nd.find_objects(names)):
        here = names[cut] == i + 1
        if here.sum() < (n / 90) ** 2 or max(here.shape) > n / 5:
            continue
        mean = ra[cut][here].mean(0)
        want = np.linalg.norm(mean)
        if want < .03:
            continue
        r = n // 40
        wide = tuple(slice(max(0, c.start - r), c.stop + r) for c in cut)
        along = np.sort((rb[wide] @ (mean / want)).ravel())[-int(min(here.sum(), rb[wide].shape[0] * rb[wide].shape[1])):]
        cy, cx = [(c.start + c.stop) / 2 / n for c in cut]
        out.append((cx, cy, float(np.clip(along.mean() / want, 0, 1.5)), float(want * here.sum())))
    return sorted(out, key=lambda t: -t[3])[:16]


def zones(maps, on, many=4):
    """The places with most difference, apart from each other: [(row, column, sum, {kind: how much})], in patches."""
    n, r = SIDE, 4
    total = sum(maps[k] for k in KINDS).reshape(n, n)
    box = nd.uniform_filter(total, 2 * r + 1, mode="constant")
    out = []
    for _ in range(many):
        i, j = np.unravel_index(int(np.argmax(box)), box.shape)
        if box[i, j] < .35:
            break
        i, j = min(max(i, r), n - r - 1), min(max(j, r), n - r - 1)
        cut = (slice(i - r, i + r + 1), slice(j - r, j + r + 1))
        out.append((i, j, float(box[i, j]), {k: float(maps[k].reshape(n, n)[cut].mean()) for k in KINDS}))
        box[max(0, i - 2 * r):i + 2 * r + 1, max(0, j - 2 * r):j + 2 * r + 1] = -1
    return out


def words(a, b, z, usual):
    """What is different there, in words and numbers."""
    n, r = SIDE, 4
    i, j, _, much = z
    cell = [y * n + x for y in range(i - r, i + r + 1) for x in range(j - r, j + r + 1)]
    cell = [c for c in cell if a.on[c] and b.on[c]]
    out = []
    if much["meaning"] > max(.16, usual * 1.25):
        out.append("another shape or drawing")
    if not cell:
        return out + ["only one of them has something here"]
    ta, tb = np.median(a.tone[cell], 0), np.median(b.tone[cell], 0)
    if abs(ta[0] - tb[0]) > .035:
        out.append(f"yours is {'darker' if tb[0] < ta[0] else 'lighter'} ({tb[0]:.2f} against {ta[0]:.2f})")
    ca, cb = np.hypot(*ta[1:]), np.hypot(*tb[1:])
    if abs(ca - cb) > .018:
        out.append(f"yours is {'greyer' if cb < ca else 'more vivid'} ({cb:.2f} against {ca:.2f})")
    turn = math.degrees(math.atan2(tb[2], tb[1]) - math.atan2(ta[2], ta[1]))
    turn = (turn + 180) % 360 - 180
    if min(ca, cb) > .03 and abs(turn) > 12:
        out.append(f"another hue: median {hexed(tb)}, the reference {hexed(ta)}")
    sa, sb = a.spark[cell].max(), b.spark[cell].max()
    if abs(sa - sb) > .07:
        out.append("its brightest point is " + ("missing or weaker" if sb < sa else "stronger") + f" ({sb:.2f} against {sa:.2f})")
    fa, fb = a.fine[cell].mean(), b.fine[cell].mean()
    if max(fa, fb) / (min(fa, fb) + 1e-6) > 1.35:
        out.append(f"{'less' if fb < fa else 'more'} fine detail (x{fb / max(fa, 1e-6):.2f})")
    return out or ["small differences of everything"]


def hexed(lab):
    l, a, b = lab
    q = np.array([l + .3963377774 * a + .2158037573 * b, l - .1055613458 * a - .0638541728 * b, l - .0894841775 * a - 1.291485548 * b]) ** 3
    c = np.array([[4.0767416621, -3.3077115913, .2309699292], [-1.2684380046, 2.6097574011, -.3413193965], [-.0041960863, -.7034186147, 1.707614701]]) @ q
    c = np.clip(c, 0, 1)
    c = np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)
    return "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in c)


def sheet(a, b, maps, found, out, size=460, near=()):
    """Top: reference, yours, edges of the reference over yours, where they differ. Middle: the same squinting, in 4 greys. Below: each zone, enlarged."""
    w, h = a.im.size
    k = size / max(w, h)
    one = (int(w * k), int(h * k))
    A, B = a.im.resize(one, Image.LANCZOS), b.im.resize(one, Image.LANCZOS)
    font = ImageFont.load_default(15)

    def grey(im):
        l = nd.gaussian_filter(oklab(im)[..., 0], size / 90)
        steps = np.percentile(a.lab[..., 0][a.fig] if a.fig.any() else a.lab[..., 0], (25, 50, 75))      # of the thing: a large background would take all the greys
        return Image.fromarray((np.digitize(l, steps) * 75 + 15).astype(np.uint8)).convert("RGB")

    g = nd.gaussian_filter(oklab(A)[..., 0], 1.0)
    e = np.hypot(*np.gradient(g))
    line = e > np.percentile(e, 91)
    over = (np.asarray(B, float) * .62).astype(np.uint8)
    over[line] = (90, 255, 140)
    heat = sum(maps[q] for q in KINDS).reshape(SIDE, SIDE)
    low, high = np.percentile(heat[heat > 0], (35, 97)) if (heat > 0).any() else (0, 1)      # only what stands out
    heat = np.asarray(Image.fromarray((np.clip((heat - low) / max(high - low, .2), 0, 1) * 255).astype(np.uint8)).resize(one, Image.BICUBIC), float) / 255
    hot = np.asarray(B.convert("L").convert("RGB"), float) * .45
    hot = hot + heat[..., None] * np.array([255, 120, 20])
    hot = Image.fromarray(np.clip(hot, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(hot)
    for i, z in enumerate(found):
        x0, y0, x1, y1 = ((z[1] - 4) / SIDE * one[0], (z[0] - 4) / SIDE * one[1], (z[1] + 5) / SIDE * one[0], (z[0] + 5) / SIDE * one[1])
        d.rectangle((x0, y0, x1, y1), outline=(255, 255, 255), width=2)
        d.text((x0 + 5, y0 + 2), str(i + 1), font=font, fill=(255, 255, 255))
    small = one[0] * 2 // 4
    rows = [[("REFERENCE", A), ("YOURS, same framing", B)], [("edges of the reference over yours", Image.fromarray(over)), ("where they differ", hot)]]
    tall = 24 + one[1] + 24 + small * 2 + 16
    paper = Image.new("RGB", (one[0] * 4 + 30, tall + (24 + 2 * 190 + 12 if near else 0)), (24, 24, 28))
    p = ImageDraw.Draw(paper)
    for i, (t, im) in enumerate(rows[0] + rows[1]):
        paper.paste(im, (i * (one[0] + 10), 24))
        p.text((i * (one[0] + 10) + 4, 3), t, font=font, fill=(235, 235, 235))
    y = 24 + one[1] + 24
    q = one[0] // 2
    ga, gb = grey(A).resize((q * 2 // 2, int(q * one[1] / one[0]))), grey(B).resize((q, int(q * one[1] / one[0])))
    p.text((4, y - 21), "squinting: reference, yours", font=font, fill=(235, 235, 235))
    paper.paste(ga, (0, y))
    paper.paste(gb, (q + 4, y))
    x = one[0] + 10
    for i, z in enumerate(found):      # reference above, yours below
        c = (int((z[1] - 4) / SIDE * w), int((z[0] - 4) / SIDE * h), int((z[1] + 5) / SIDE * w), int((z[0] + 5) / SIDE * h))
        p.text((x + 4, y - 21), f"{i + 1}: reference / yours", font=font, fill=(235, 235, 235))
        paper.paste(a.im.crop(c).resize((small, small), Image.LANCZOS), (x, y))
        paper.paste(b.im.crop(c).resize((small, small), Image.LANCZOS), (x, y + small + 6))
        x += small + 10
    x = 0
    for name, number, p0, p1 in near:      # the worst parts, each one from near
        wide = min(300, round(190 * p0.width / p0.height))
        if x + wide > paper.width:
            break
        p.text((x + 4, tall + 3), f"{name[:max(6, wide // 9)]} {number:.0f}", font=font, fill=(255, 214, 150))
        for i, im in enumerate((p0, p1)):
            paper.paste(im.resize((wide, 190), Image.LANCZOS), (x, tall + 24 + i * 196))
        x += wide + 10
    paper.save(out)


def main():
    """Talks with the studio in lines of JSON: it asks for photos and ends with the answer."""
    out = sys.stdout
    ask = json.loads(sys.stdin.readline())
    im = Image.open(ask["reference"])
    alpha = im.convert("RGBA").getchannel("A") if "A" in im.getbands() or "transparency" in im.info else None
    im = im.convert("RGB")
    if ask.get("zone"):
        box = tuple(int(v) for v in ask["zone"])
        im, alpha = im.crop(box), alpha and alpha.crop(box)
    sharp = im
    k = min(1.0, 900 / max(im.size))
    if k < 1:
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    if alpha is not None:
        alpha = np.asarray(alpha.resize(im.size)) > 127
        alpha = None if alpha.all() or not alpha.any() else alpha
    full = im
    im, mask, level = clean(im, alpha)      # without decoration it finds the camera better; with it, it judges better
    px = np.asarray(im)
    back = None if mask is None else np.median(px[~mask], axis=0)
    ref = None if ask.get("known") else Seen(im)      # only to look for the framing
    w, h = im.size
    mid = ask["middle"]

    light = ask.get("light")

    def shoot(l, tiny=False, large=False, how=None, lit=None, suns=None):
        z = large if large else min(1.0, SIDE * (7 if tiny else 14) / max(w, h))
        size = (round(w * z), round(h * z))
        cams = [cameras.save(lens((q[0], q[1], q[2] * z, q[3] * z, q[4] * z), *size, mid), size) for q in l]
        print(json.dumps({"shoot": cams, "size": size, "how": how, "light": lit, "suns": suns}), file=out, flush=True)
        got = json.loads(sys.stdin.readline())
        return [Image.open(p).copy() if how or suns else on_paper(p, back) for p in got["pictures"]]

    if ask.get("known"):
        q, v = ask["known"], None
    else:
        s = h * .62 / ask["tall"] * ask.get("closer", 1.0)
        # what is in the middle of the picture, seen from there
        m = cameras.looking(ask["yaw"], ask["up"])
        at = ask.get("at") or mid
        d = [a - b for a, b in zip(at, mid)]
        start = (ask["yaw"], ask["up"], s, w / 2 - s * sum(a * b for a, b in zip(m[0], d)), h / 2 + s * sum(a * b for a, b in zip(m[1], d)))
        if ask.get("start"):
            start = (*ask["start"][:2], *(c * k for c in ask["start"][2:]))
        q, v = refine(ref, start, shoot, mask, level, ask.get("flat", False), bool(ask.get("start")))
    if ask.get("relight") and light is None:
        m = cameras.looking(q[0], q[1])
        small = im.resize((round(w * z), round(h * z)), Image.LANCZOS) if (z := min(1.0, SIDE * 14 / max(w, h))) < 1 else im
        light = light_of(small, None if mask is None else np.asarray(Image.fromarray(mask).resize(small.size)), m[2], lambda l: shoot([q], how="albedo") if l == [None] else shoot([q] * len(l), suns=l))
    lit = light if ask.get("relight") else None
    photo = shoot([q], large=1.0, lit=lit)[0]
    memory = Memory(ask.get("memory"))
    ref = Seen(full, f=memory.patches([full], SIDE)[0])
    mine = Seen(photo)
    maps, score = compare(ref, mine)
    found = zones(maps, ref.on)
    weak = [t for t in lamps(ref, mine) if t[2] < .55]
    parts, near = {}, []
    if len(ask.get("names") or []) > 2:
        z = min(1800 / max(w, h), max(1.0, sharp.width / w))      # as large as the picture allows
        ids = shoot([q], large=z, how="id")[0]
        where = places(ids, ask["names"])
        big = sharp.resize(ids.size, Image.LANCZOS) if sharp.size != ids.size else sharp
        want = parted(big, where, memory)
        photos = lambda l: [p.resize(ids.size) if p.size != ids.size else p for p in shoot(l, large=z, lit=lit)]
        now = photos([q])[0]
        got = by_part(want, parted(now, where, memory))      # a part that did not change is not looked at again
        noise = ask.get("noise") or {}
        if any(p not in noise for p in got):      # how much each number moves when nothing changes but the framing, by less than what the eye sees
            tries = [by_part(want, parted(p, where)) for p in photos([(q[0], q[1], q[2] * s, q[3] + i * w, q[4] + j * h) for s, i, j in ((1.006, 0, 0), (.994, 0, 0), (1, .003, .002), (1, -.003, -.002))])]
            noise = {p: float(np.std([got[p][0]] + [t[p][0] for t in tries if p in t])) for p in got}
        before = None
        if ask.get("last") and Path(ask["last"]).is_file():
            before = Image.open(ask["last"]).convert("RGB")
            before = None if before.size != now.size else np.asarray(before, float)
        flat = np.asarray(now.convert("RGB"), float)
        for p, (n, say) in got.items():
            m = where[p][0]
            parts[p] = {"is": n, "say": say, "noise": noise[p], "changed": None if before is None else float((np.abs(flat[m] - before[m]).max(1) > 24).mean())}
        if ask.get("last"):
            now.convert("RGB").save(ask["last"])
        near = [(p, parts[p]["is"], big.crop(where[p][1]), now.crop(where[p][1])) for p in sorted(parts, key=lambda p: parts[p]["is"])[:8]]
    memory.save()
    sheet(ref, mine, maps, found, ask["out"], near=near)
    print(json.dumps({"done": {"parts": parts, "camera": q, "light": light, "like": alike(ref, mine.f), "outline": None if mask is None else float((mask & (o := outline(photo, level))).sum() / (mask | o).sum()), "score": score, "total": total(score),
        "spots": [{"at": [round(t[0] * w / k), round(t[1] * h / k)], "has": t[2]} for t in spots(ref, mine) if t[2] < .6], "lamps": [{"at": [round(t[0] * w / k), round(t[1] * h / k)], "has": t[2]} for t in weak], "zones": [{"at": [round((z[1] + .5) / SIDE * w / k), round((z[0] + .5) / SIDE * h / k)], "much": z[2], "say": words(ref, mine, z, float(maps["meaning"][ref.on].mean()))} for z in found]}}), file=out, flush=True)


if __name__ == "__main__":
    main()
