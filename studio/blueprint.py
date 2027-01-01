"""From flat views of the same thing (front, side, top) to cubes: size of the cube, views matched to each other, and the volume that fits them all.

Runs apart from the studio because it needs libraries: uv run --with numpy,pillow,scipy blueprint.py ASK.json
What it gives is the largest body that has those outlines. A hollow that no outline shows (an eye socket, a dent) is not in it: that is for the agent.
"""
import json
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

# view: (horizontal axis, its sign to the right of the picture, vertical axis, its sign upwards). x: left of the thing, y: up, z: its front
VIEWS = {"front": (0, 1, 1, 1), "back": (0, -1, 1, 1), "left": (2, -1, 1, 1), "right": (2, 1, 1, 1), "top": (0, 1, 2, -1), "top_head_up": (0, -1, 2, 1)}
LYING = {"top_head_left": Image.Transpose.ROTATE_90, "top_head_right": Image.Transpose.ROTATE_270}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


class Wrong(Exception):
    pass


def opened(m, k):
    """Opening with a square of side k, by rows and then by columns: many times faster than all at once."""
    for f in (nd.minimum_filter1d, nd.maximum_filter1d):
        for ax in (0, 1):
            m = f(m, k, axis=ax, mode="constant", origin=0 if f is nd.minimum_filter1d or k % 2 else -1)
    return m


LENIENT = .93      # nearer 1 gives up to 2 % better borders in things that glow, and loses half of a grey robot on grey


def figure(im):
    """Which pixels are the thing: what is unlike the background, without its thin lines, in one piece."""
    a = np.asarray(im, float)
    h, w = a.shape[:2]
    t = max(3, min(h, w) // 60)
    edge = np.concatenate([a[:t].reshape(-1, 3), a[-t:].reshape(-1, 3), a[:, :t].reshape(-1, 3), a[:, -t:].reshape(-1, 3)])
    back = np.median(edge, axis=0)
    far = np.linalg.norm(a - back, axis=2)
    # sharp, for its own contrast: a grey arm on a grey background has a faint edge, but a dry one; a glow never has
    slope = nd.gaussian_gradient_magnitude(far, 1.2)
    span = far
    low = far
    for ax in (0, 1):
        span, low = nd.maximum_filter1d(span, 9, axis=ax), nd.minimum_filter1d(low, 9, axis=ax)
    slope = slope / np.maximum(span - low, 12)
    tried = []
    for level in np.linspace(12, 130, 30):
        m = opened((far > level).astype(np.uint8), t + 1) > 0
        names, n = nd.label(m)
        if not n:
            continue
        sizes = nd.sum(m, names, range(1, n + 1))
        m = np.isin(names, 1 + np.where(sizes > sizes.max() * .02)[0])
        line = m ^ nd.binary_erosion(m, border_value=1)
        if not line.any():
            continue
        tried.append((slope[line].mean(), level, m))
    if not tried:
        raise Wrong("no figure stands out from the background")
    top = max(v[0] for v in tried)
    best = next(v for v in tried if v[0] > top * LENIENT)      # the lowest of the good ones: it loses less of the thing
    return best[2], back, best[1]


def steps(im, mask):
    """How much the picture changes between each column and the next, and the same by rows, inside the figure."""
    g = np.asarray(im.convert("L"), float)
    near = nd.binary_dilation(mask, iterations=3)
    dx = np.abs(np.diff(g, axis=1)) * (near[:, 1:] | near[:, :-1])
    dy = np.abs(np.diff(g, axis=0)) * (near[1:] | near[:-1])
    out = []
    for d, ax in ((dx, 0), (dy, 1)):
        # long straight changes are edges of cubes; texture is not
        long = nd.uniform_filter1d(d, 9, axis=ax)
        v = np.sort(long, axis=ax)
        v = v[-max(8, v.shape[0] // 8):].mean(0) if ax == 0 else v[:, -max(8, v.shape[1] // 8):].mean(1)
        v = v - nd.median_filter(v, 41)
        out.append(np.clip(v, 0, None))
    return out


def comb(v, p):
    """(how well a comb of that period falls on the changes, its start)"""
    n = len(v)
    k = np.exp(-2j * np.pi * np.arange(n) / p)
    s = (v * k).sum() / (v.sum() + 1e-9)
    return abs(s), (-np.angle(s) / (2 * np.pi) * p) % p


def cell_size(all_steps, low=5.0, high=60.0):
    """The period that explains all the views at once. Half and double also fit a little: the candidates are given too."""
    ps = np.exp(np.arange(np.log(low), np.log(high), .002))
    tot = np.zeros(len(ps))
    for v in all_steps:
        tot += np.array([comb(v, p)[0] for p in ps]) * (1 - np.clip(ps / len(v) * 3, 0, 1) * .5)
    tot /= len(all_steps)
    peaks = [i for i in range(1, len(ps) - 1) if tot[i] > tot[i - 1] and tot[i] >= tot[i + 1]]
    peaks.sort(key=lambda i: -tot[i])
    return [(float(ps[i]), float(tot[i])) for i in peaks[:6]]


def read_view(im, mask, size, starts=None, middle=None):
    """Cells of a view: filled or not, its colour and where the first one is."""
    sx, sy = steps(im, mask)
    x0, y0 = (comb(sx, size)[1] + .5, comb(sy, size)[1] + .5) if starts is None else starts
    if middle is not None:      # a thing with two equal halves: its middle is surer than the lines. True: it falls between two cubes
        xs = np.where(mask.any(0))[0]
        x0 = (xs[0] + xs[-1] + 1) / 2 - (0 if middle else size / 2)
    a = np.asarray(im, float)
    h, w = mask.shape
    x0 -= np.ceil(x0 / size) * size
    y0 -= np.ceil(y0 / size) * size
    nx, ny = int(np.ceil((w - x0) / size)), int(np.ceil((h - y0) / size))
    full = np.zeros((ny, nx))
    col = np.zeros((ny, nx, 3))
    for j in range(ny):
        for i in range(nx):
            l, r, t, b = [int(round(v)) for v in (x0 + i * size, x0 + (i + 1) * size, y0 + j * size, y0 + (j + 1) * size)]
            if r <= 0 or b <= 0 or l >= w or t >= h:
                continue
            cut = (slice(max(0, t), min(h, b)), slice(max(0, l), min(w, r)))
            full[j, i] = mask[cut].sum() / size ** 2
            m = max(1, int(size * .22))      # without its border, that is drawn lighter
            inner = (slice(max(0, t + m), max(1, min(h, b - m))), slice(max(0, l + m), max(1, min(w, r - m))))
            q = a[inner].reshape(-1, 3)
            if len(q):
                col[j, i] = np.median(q, axis=0)
    on = full > .5
    if not on.any():
        raise Wrong("nothing left at that cube size")
    ys, xs = np.where(on)
    cut = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    return {"on": on[cut], "full": full[cut], "col": col[cut], "from": (x0 + xs.min() * size, y0 + ys.min() * size), "doubt": float(((full > .2) & (full < .8)).sum() / max(1, on.sum()))}


def to_space(view, name):
    """Turns a drawing so that its first index grows with its own axis, and the second too."""
    ha, hs, va, vs = VIEWS[name]
    out = {}
    for k in ("on", "full", "col"):
        q = view[k]
        q = q[::-1] if vs > 0 else q      # rows go down in a picture
        q = q[:, ::-1] if hs < 0 else q
        out[k] = np.swapaxes(q, 0, 1)      # [horizontal, vertical]
    return out, ha, va


def match(a, b):
    """Shift of b that makes two outlines read along the same axis agree best. a and b: thickness at each place."""
    best = None
    for s in range(-len(b) + 1, len(a)):
        lo, hi = min(0, s), max(len(a), s + len(b))
        p, q = np.zeros(hi - lo), np.zeros(hi - lo)
        p[-lo:len(a) - lo] = a > 0
        q[s - lo:s - lo + len(b)] = b > 0
        miss = np.abs(p - q).sum()
        # the steps of one usually are steps of the other
        da, db = np.abs(np.diff(np.pad(a.astype(float), 1))) > 0, np.abs(np.diff(np.pad(b.astype(float), 1))) > 0
        l = max(0, s)
        r = min(len(da), s + len(db))
        same = (da[l:r] & db[l - s:r - s]).sum() if r > l else 0
        v = miss - same * .15
        if best is None or v < best[0]:
            best = (v, s, int(miss))
    return best[1], best[2]


def solve(views, mirror=True, parts=None):
    """views: {name: cells}. Returns the cells [x, y, z], where each view sits, and how well the body keeps each outline."""
    space = {}
    for name, v in views.items():
        space[name], ha, va = to_space(v, name)
        space[name].update(h=ha, v=va)
    order = sorted(space, key=lambda n: -space[n]["on"].sum())
    main = "front" if "front" in space else order[0]
    at = {main: {space[main]["h"]: 0, space[main]["v"]: 0}}
    notes = []
    todo = [n for n in space if n != main]
    while todo:
        moved = False
        for n in list(todo):
            s = space[n]
            got = {}
            for ax, along in ((s["h"], 1), (s["v"], 0)):
                for m in at:
                    o = space[m]
                    if ax in (o["h"], o["v"]):
                        pa = o["on"].sum(1 if o["h"] == ax else 0)
                        pb = s["on"].sum(1 if s["h"] == ax else 0)
                        d, miss = match(pa, pb)
                        if mirror and ax == 0:      # their middles are the same place, whatever the edges say
                            d, miss = (len(pa) - len(pb)) // 2, abs(len(pa) - len(pb))
                        if ax not in got:
                            got[ax] = at[m][ax] + d
                            if miss:
                                notes.append(f"{n} and {m} disagree in {miss} cubes along {'xyz'[ax]}: {len(pb)} against {len(pa)}")
            if not got:
                continue
            for ax in (s["h"], s["v"]):
                got.setdefault(ax, 0)
            at[n] = got
            todo.remove(n)
            moved = True
        if not moved:
            break
    lo, hi = [0] * 3, [0] * 3
    for ax in range(3):
        ends = [(at[n][ax], at[n][ax] + space[n]["on"].shape[0 if space[n]["h"] == ax else 1]) for n in at if ax in at[n]]
        if not ends:
            raise Wrong(f"no view shows the length along {'xyz'[ax]}: give one more")
        lo[ax], hi[ax] = min(e[0] for e in ends), max(e[1] for e in ends)
    shape = [hi[i] - lo[i] for i in range(3)]
    grids = {}
    for n in at:
        s = space[n]
        g = np.zeros((shape[s["h"]], shape[s["v"]]))
        c = np.zeros((*g.shape, 3))
        i, j = at[n][s["h"]] - lo[s["h"]], at[n][s["v"]] - lo[s["v"]]
        g[i:i + s["full"].shape[0], j:j + s["full"].shape[1]] = s["full"]
        c[i:i + s["full"].shape[0], j:j + s["full"].shape[1]] = s["col"]
        if mirror and s["h"] == 0:      # both halves say the same thing: together they are more certain
            both = (g + g[::-1]) / 2
            lean = np.abs((g > .5).astype(int) - (g[::-1] > .5)).sum()
            if lean:
                notes.append(f"{n}: its two halves differ in {lean} cubes; the mean of both is used")
            g = both
        grids[n] = {"on": g > (.5 if not mirror or s["h"] else .45), "col": c, "h": s["h"], "v": s["v"]}
    body = np.ones(shape, bool)
    for n, g in grids.items():
        body &= spread(g["on"], g, shape)
    keep = {}
    for n, g in grids.items():
        seen = body.any(axis=3 - g["h"] - g["v"])
        seen = seen if g["h"] < g["v"] else seen.T
        keep[n] = (int((g["on"] & ~seen).sum()), int(g["on"].sum()))
    return body, grids, lo, notes, keep


def spread(m, g, shape):
    """A drawing, repeated along the axis that it does not show."""
    q = m if g["h"] < g["v"] else np.swapaxes(m, 0, 1)
    return np.broadcast_to(np.expand_dims(q, 3 - g["h"] - g["v"]), shape)


def drawing(view, tones, pal):
    """The cells of a view in letters, as it is seen."""
    out = []
    ny, nx = view["on"].shape
    out.append("     " + "".join(str(i // 10) if i % 10 == 0 else " " for i in range(nx)))
    out.append("     " + "".join(str(i % 10) for i in range(nx)))
    for j in range(ny):
        out.append(f"{ny - 1 - j:4d} " + "".join(LETTERS[tones[j, i]] if view["on"][j, i] else "." for i in range(nx)))
    return out


def palette(cols, many=10):
    """The main colours, by k-means. Returns the centres from dark to light and the one of each."""
    x = np.asarray(cols, float)
    rng = np.random.default_rng(0)
    c = [x[rng.integers(len(x))]]
    for _ in range(min(many, len(np.unique(x.round(-1), axis=0))) - 1):
        d = np.min([((x - q) ** 2).sum(1) for q in c], axis=0)
        c.append(x[d.argmax()])
    c = np.array(c)
    for _ in range(25):
        i = ((x[:, None] - c[None]) ** 2).sum(2).argmin(1)
        c = np.array([x[i == k].mean(0) if (i == k).any() else c[k] for k in range(len(c))])
    o = np.argsort(c @ [.3, .59, .11])
    back = np.argsort(o)
    i = ((x[:, None] - c[None]) ** 2).sum(2).argmin(1)
    return c[o], back[i]


def run(ask):
    im = Image.open(ask["reference"]).convert("RGB")
    views = {}
    for name, zone in ask["views"].items():
        if name not in VIEWS and name not in LYING:
            raise Wrong("views can be: " + ", ".join([*VIEWS, *LYING]))
        cut = im.crop(tuple(int(v) for v in zone))
        if name in LYING:      # seen from above, with its head to one side: turned until the head is down
            name, cut = "top", cut.transpose(LYING[name])
        views[name] = cut
    cut = {n: figure(v) for n, v in views.items()}
    found = cell_size([s for n in views for s in steps(views[n], cut[n][0])])
    text = []
    if ask.get("cube"):
        size = float(ask["cube"])
    else:
        size = found[0][0]
    text.append(f"Cube: {size:.2f} pixels" + (", as you said. The lines of the picture suggest: " if ask.get("cube") else ". Other sizes that also fit: ") + ", ".join(f"{p:.1f} ({v / found[0][1] * 100:.0f} %)" for p, v in found if abs(p - size) > .5))
    sure = found[0][1]
    if sure < .45:
        text.append(f"NOT A CLEAN GRID ({sure:.2f} of 1): the cubes of this picture are not all the same size, which is usual when an AI drew it. Do not trust that size. Decide how many cubes wide the thing is, and give cube = its width in pixels / that number")
    if ask.get("split", 1) > 1:
        size /= ask["split"]
        text.append(f"Read in {ask['split']} parts of each cube: {size:.2f} pixels")
    halves = ask.get("mirror", True)
    even = ask.get("even", True if ask.get("split", 1) % 2 == 0 else None)
    cells = {}
    for n in views:
        if halves and VIEWS[n][0] == 0:
            if even is None:      # between two cubes or in the middle of one: what leaves fewer half filled
                two = [read_view(views[n], cut[n][0], size, middle=m) for m in (True, False)]
                cells[n] = min(two, key=lambda v: v["doubt"])
                even = two[0] is cells[n]
            else:
                cells[n] = read_view(views[n], cut[n][0], size, middle=even)
        else:
            cells[n] = read_view(views[n], cut[n][0], size)
    for n, v in cells.items():
        text.append(f"{n}: {v['on'].shape[1]} x {v['on'].shape[0]} cubes" + (f", with {v['doubt'] * 100:.0f} % of half filled ones: the size or the place of the cubes may be wrong" if v["doubt"] > .12 else ""))
    body, grids, lo, notes, keep = solve(cells, ask.get("mirror", True))
    text += notes
    for n, (lost, all_) in keep.items():
        if lost:
            text.append(f"  {n}: {lost} of its {all_} cubes do not fit with the other views" + (". Much: a view may be turned the other way, or not be flat" if lost > all_ * .12 else ""))
    # colours seen on each side
    sides = {"front": (2, 1), "back": (2, -1), "left": (0, 1), "right": (0, -1), "top": (1, 1), "top_head_up": (1, 1)}
    seen = []
    for n, g in grids.items():
        ax, way = sides[n]
        q = body if way < 0 else np.flip(body, ax)
        first = q.argmax(ax)
        first = first if way < 0 else body.shape[ax] - 1 - first
        any_ = body.any(ax)
        for p in zip(*np.where(any_)):
            pos = list(p)
            pos.insert(ax, first[p])
            seen.append((n, tuple(pos), g["col"][pos[g["h"]], pos[g["v"]]]))
    # A picture has texture, light and borders: copied cell by cell they become stripes. So: calm tones, and apart what stands out (eyes, signs)
    calm, marks = {}, {}
    for n, g in grids.items():
        ok = g["on"] & (g["col"].sum(2) > 0)
        at = nd.distance_transform_edt(~ok, return_distances=False, return_indices=True)
        full = g["col"][tuple(at)]
        calm[n] = np.stack([nd.median_filter(full[..., i], 5, mode="nearest") for i in range(3)], 2)
        wide = np.stack([nd.median_filter(full[..., i], 9, mode="nearest") for i in range(3)], 2)
        more = (full - wide) @ [.3, .59, .11]
        inner = nd.binary_erosion(g["on"], np.ones((3, 3)))
        m = inner & (more > ask.get("marks", 26))
        names, k = nd.label(m, np.ones((3, 3)))
        if k:
            big = nd.sum(m, names, range(1, k + 1))
            m = np.isin(names, 1 + np.where(big >= 3)[0])
        marks[n] = m
    signs = [(n, p, c) for n, p, c in seen if marks["left" if n == "right" and n not in grids else n][mirrored(n, p, grids, body.shape)]]
    seen = [(n, p, calm["left" if n == "right" and n not in grids else n][mirrored(n, p, grids, body.shape)]) for n, p, c in seen]
    cols, which = palette([s[2] for s in seen], ask.get("colours", 6))
    tones, kind = palette([s[2] for s in signs], ask.get("sign_colours", 3)) if signs else (np.zeros((0, 3)), [])
    which = list(which)
    signs = [(n, p, len(cols) + int(k)) for (n, p, _), k in zip(signs, kind)]
    cols = np.concatenate([cols, tones])
    if halves and not any(n in grids for n in ("right", "back")) or halves and "right" not in grids:      # the side that was not drawn is a copy
        seen += [("right", (body.shape[0] - 1 - p[0], p[1], p[2]), q) for n, p, q in seen if n == "left"]
    return {"size": size, "cells": cells, "body": body, "low": lo, "grids": grids, "text": text, "seen": seen, "colours": cols, "which": which, "signs": signs, "plain": len(cols) - len(tones), "found": found}


def mirrored(n, p, grids, shape):
    """Place of that cell in the drawing of its view. The side that was not drawn is read on the other"""
    if n == "right" and n not in grids:
        n, p = "left", (shape[0] - 1 - p[0], p[1], p[2])
    return p[grids[n]["h"]], p[grids[n]["v"]]


def write(r, path, unit):
    """A file to read and to edit by hand: each floor is a drawing seen from above, with the head down."""
    b = r["body"]
    paint = {}
    for n, p, k in r["signs"]:
        paint.setdefault("top" if n.startswith("top") else n, {}).setdefault(LETTERS[k], []).append([int(v) for v in p])
    near = {}
    for (n, p, _), k in zip(r["seen"], r["which"]):
        near.setdefault(p, []).append(int(k))
    idx = np.zeros(b.shape, int) - 1
    for p, l in near.items():
        idx[p] = sorted(l)[len(l) // 2]
    if (idx >= 0).any():      # the cells that nobody sees take the colour of the nearest one
        at = nd.distance_transform_edt(idx < 0, return_distances=False, return_indices=True)
        idx = idx[tuple(at)]
    floors = ["/".join("".join(LETTERS[idx[x, y, z]] if b[x, y, z] else "." for x in range(b.shape[0])) for z in range(b.shape[2])) for y in range(b.shape[1])]
    json.dump({"cube": unit, "size": [int(v) for v in b.shape], "colours": {LETTERS[i]: "#%02x%02x%02x" % tuple(int(round(v)) for v in c) for i, c in enumerate(r["colours"])}, "floors": floors, "paint": paint}, open(path, "w"), indent=0)


def main():
    ask = json.load(open(sys.argv[1]))
    try:
        r = run(ask)
    except Wrong as e:
        print(json.dumps({"bad": str(e)}))
        return
    b = r["body"]
    unit = ask["tall"] / b.shape[1] if ask.get("tall") else ask.get("unit", .03)
    lines = r["text"]
    lines.append(f"Body: {b.shape[0]} x {b.shape[1]} x {b.shape[2]} cubes (wide, tall, long), {int(b.sum())} filled")
    lines.append(f"Calm colours: {LETTERS[:r['plain']]}. Signs, painted on top: {LETTERS[r['plain']:len(r['colours'])] or 'none'} ({len(r['signs'])} cells)")
    lines.append("Colours, with the light of the picture: " + ", ".join(f"{LETTERS[i]} #%02x%02x%02x" % tuple(int(round(v)) for v in c) for i, c in enumerate(r["colours"])))
    if ask.get("letters"):
        for n, v in r["cells"].items():
            d = ((v["col"][:, :, None] - r["colours"][None, None]) ** 2).sum(3).argmin(2)
            lines += [f"{n}, as it is seen:"] + drawing(v, d, r["colours"])
    if ask.get("save"):
        write(r, ask["save"], unit)
    print(json.dumps({"text": "\n".join(lines), "cells": int(b.sum())}))


if __name__ == "__main__":
    main()
