"""Measures of a thing from one 3/4 picture: corners, and along which axis each edge between them runs. Plain Python, no libraries.

Nobody has to guess a coordinate. Seen from far away, the slopes of the edges that run along x and along z give the turn and the height of the
camera; then the place of every corner comes out of a linear system, and the whole is given the real height.
"""
import math

import cameras

AXES = "xyz"


class Wrong(Exception):
    pass


def runs(m, ax):
    """Direction in the picture (y down) of something that goes towards greater ax."""
    c = AXES.index(ax)
    return m[0][c], -m[1][c]


def off(m, ax, v):
    """Degrees between an edge of the picture and that axis, no matter which way it goes."""
    d = runs(m, ax)
    a, b = math.hypot(*d), math.hypot(*v)
    if a < .05 or b < 1e-6:
        return 90.0
    return math.degrees(math.asin(min(1.0, abs(d[0] * v[1] - d[1] * v[0]) / a / b)))


def angles(edges, near):
    """(turn, height) with which the edges run best along their axes, around what was said. An edge with the wrong axis must not drag it: it counts by its error, not by its square."""
    def cost(y, u):
        m = cameras.looking(y, u)
        t = 0.0
        for ax, v in edges:
            long = math.hypot(*v)
            t += min(off(m, ax, v) * min(long, 250), 25 * min(long, 250))
        return t / sum(min(math.hypot(*v), 250) for _, v in edges) + .004 * (abs(y - near[0]) + abs(u - near[1]))
    best = min((cost(near[0] + i * 3, near[1] + j * 3), near[0] + i * 3, near[1] + j * 3) for i in range(-13, 14) for j in range(-10, 11) if 2 <= near[1] + j * 3 <= 85)
    step = 1.5
    while step > .05:
        new = min((cost(best[1] + i * step, max(1, min(88, best[2] + j * step))), best[1] + i * step, max(1, min(88, best[2] + j * step))) for i in (-1, 0, 1) for j in (-1, 0, 1))
        if new[0] < best[0] - 1e-9:
            best = new
        else:
            step /= 2
    return best


def solve(size, points, edges, ground, near, tall, middle=None, mirror=None):
    """points {name: [px, py]}; edges [[a, b, axis]]; ground: names with y = 0; middle {name: "x", "z" or "xz"}: it is in the middle of the thing in that axis.
    Returns {cam, points {name: [x, y, z]}, far {name: pixels}, wrong [..], turn, up, lost [..]}"""
    w, h = size
    if not points or not edges:
        raise Wrong("give points and edges")
    for a, b, ax in edges:
        if ax not in AXES:
            raise Wrong(f"the edge {a} - {b} has the axis '{ax}'. It can be x (across the front of the thing), y (up) or z (from its back to its front)")
    every = {*points, *(n for e in edges for n in e[:2])}      # without pixel: a corner that is not seen, like the ground under a post
    for n in [*ground, *(middle or {})]:
        if n not in every:
            raise Wrong(f"'{n}' is in no point and in no edge")
    if not ground:
        raise Wrong("ground: say at least one point that is on the ground")
    way = [(ax, [points[b][i] - points[a][i] for i in (0, 1)] if a in points and b in points else [0.0, 0.0]) for a, b, ax in edges]
    if any(not any(ax == q and math.hypot(*v) >= 8 for ax, v in way) for q in "xz"):
        raise Wrong("at least one edge along x and another along z are needed: they say from where it is seen. Two of each are better")
    _, turn, up = angles([q for q in way if math.hypot(*q[1]) >= 8], near)
    m = cameras.looking(turn, up)
    wrong, good = [], []

    def loose_end(names):
        text = "the marks do not fix the thing."
        if wrong:
            text += " These edges do not run along the axis that was said, and were left out: " + "; ".join(f"{q['edge'][0]} - {q['edge'][1]} ({q['edge'][2]}, {q['turn']:.0f} degrees off" + (f", it runs like {q['like']}" if q["like"] else "") + ")" for q in wrong) + ". Check those corners with look."
        return Wrong(text + (" Nothing joins these to the ground: " + ", ".join(sorted(names)) if names else ""))
    for (a, b, ax), (_, v) in zip(edges, way):
        t, long = off(m, ax, v), math.hypot(*v)
        if long >= 8 and t > max(5.0, math.degrees(math.atan2(7.0, long))):
            best = min(AXES, key=lambda q: off(m, q, v))
            d = runs(m, ax)
            k = (v[0] * d[0] + v[1] * d[1]) / (d[0] ** 2 + d[1] ** 2 or 1)
            wrong.append({"edge": [a, b, ax], "turn": t, "there": [points[a][0] + d[0] * k, points[a][1] + d[1] * k], "like": best if off(m, best, v) < 4 and best != ax else None})
        else:
            good.append((a, b, ax))
    # points joined by an edge share the other two coordinates: each group is one unknown
    group = [{n: n for n in every} for _ in AXES]

    def top(c, n):
        while group[c][n] != n:
            n = group[c][n]
        return n
    for a, b, ax in good:
        for c in range(3):
            if AXES[c] != ax:
                group[c][top(c, a)] = top(c, b)
    for n in ground[1:]:
        group[1][top(1, n)] = top(1, ground[0])
    # only what hangs from the ground by edges has a place
    tied, grew = {ground[0]}, True
    while grew:
        grew = False
        for a, b, _ in good:
            if (a in tied) != (b in tied):
                tied |= {a, b}
                grew = True
    for n in ground[1:]:      # on the ground, two numbers of the picture give its two coordinates
        tied.add(n)
    grew = True
    while grew:
        grew = False
        for a, b, _ in good:
            if (a in tied) != (b in tied):
                tied |= {a, b}
                grew = True
    zero = {(c, top(c, ground[0])) for c in range(3)}
    names = sorted({(c, top(c, n)) for n in tied for c in range(3)} - zero)
    at = {q: i + 2 for i, q in enumerate(names)}      # 0 and 1: where the first one falls in the picture
    size_ = len(names) + 2
    trust = {n: 1.0 for n in tied}
    x = None
    for turn_ in range(12):
        A = [[0.0] * size_ for _ in range(size_)]
        B = [0.0] * size_
        for n in tied & set(points):
            for r in (0, 1):
                row = {r: 1.0}
                for c in range(3):
                    i = at.get((c, top(c, n)))
                    if i is not None:
                        row[i] = row.get(i, 0.0) + (m[0][c] if r == 0 else -m[1][c])
                for i, p in row.items():
                    B[i] += p * points[n][r] * trust[n]
                    for j, q in row.items():
                        A[i][j] += p * q * trust[n]
        for i in range(size_):
            A[i][i] += 1e-7
        if turn_ == 0:      # what nothing fixes must not come out as a number
            loose = set()
            for q, i in at.items():
                e = cameras.solve_linear(A, [1.0 if j == i else 0.0 for j in range(size_)])
                if e is None or e[i] > 400:
                    loose.add(q)
        x = cameras.solve_linear(A, B)
        if x is None:
            raise loose_end(every - tied)
        place = {n: [x[at[(c, top(c, n))]] if (c, top(c, n)) in at else 0.0 for c in range(3)] for n in tied}
        far = {n: math.dist(points[n], [x[0] + sum(m[0][c] * place[n][c] for c in range(3)), x[1] - sum(m[1][c] * place[n][c] for c in range(3))]) for n in tied & set(points)}
        trust = {n: 1 / max(1.0, far[n] / 3.0) for n in far}
    for n in [n for n in place if any((c, top(c, n)) in loose for c in range(3))]:
        del place[n]
        far.pop(n, None)
    if len(place) < 3:
        raise loose_end(every - set(place))
    # the middle of what is marked is the origin
    mid = [(min(p[c] for p in place.values()) + max(p[c] for p in place.values())) / 2 if c != 1 else 0.0 for c in range(3)]
    pairs = [(place[a][0] + place[b][0]) / 2 for a, b in mirror or [] if a in place and b in place]
    if pairs:
        mid[0] = sum(pairs) / len(pairs)
    for n in place:
        place[n] = [p - q for p, q in zip(place[n], mid)]
    zx, zy = x[0] + sum(m[0][c] * mid[c] for c in range(3)), x[1] - sum(m[1][c] * mid[c] for c in range(3))
    clash = []      # a slope can look parallel to an axis by chance: what was said of the middle gives it away
    wide = [max(p[c] for p in place.values()) - min(p[c] for p in place.values()) for c in range(3)]
    for a, b in mirror or []:
        if a in place and b in place and (abs(place[a][0] + place[b][0]) > .12 * wide[0] or max(abs(place[a][c] - place[b][c]) for c in (1, 2)) > .08 * max(wide)):
            clash.append(f"'{a}' and '{b}' are said to be the same on both sides, and they come out in different places")
    for n, where in (middle or {}).items():
        if n in place:
            out = [q for q in where if abs(place[n]["xyz".index(q)]) > .12 * max(wide)]
            if out:
                clash.append(f"'{n}' is said to be in the middle in {' and '.join(out)}, and its edges put it at " + ", ".join(f"{q} {place[n]['xyz'.index(q)] * tall / max(p[1] for p in place.values()):+.2f}" for q in out) + ": one of its edges is a slope that looks like an axis from here. Remove it (null)")
            continue
        free = [c for c in range(3) if not (AXES[c] in where)]
        u, v = points[n][0] - zx, -(points[n][1] - zy)
        if len(free) == 1:
            c = free[0]
            t = (m[0][c] * u + m[1][c] * v) / (m[0][c] ** 2 + m[1][c] ** 2)
            p = [t if i == c else 0.0 for i in range(3)]
        elif len(free) == 2:
            a, b = free
            d = m[0][a] * m[1][b] - m[0][b] * m[1][a]
            if abs(d) < .05:
                continue
            p = [0.0] * 3
            p[a], p[b] = (u * m[1][b] - v * m[0][b]) / d, (v * m[0][a] - u * m[1][a]) / d
        else:
            continue
        place[n] = p
        far[n] = math.dist((u, v), (sum(m[0][c] * p[c] for c in range(3)), sum(m[1][c] * p[c] for c in range(3))))
    high = max(p[1] for p in place.values())
    if high < 1:
        raise Wrong("nothing marked is above the ground: mark the top too, joined by an edge along y or with middle")
    k = tall / high
    for n in place:
        place[n] = [v * k for v in place[n]]
    s = 1 / k
    cam = (m, s, (zx - w / 2) / s, (h / 2 - zy) / s, 0.0)
    return {"cam": cam, "points": place, "far": far, "wrong": wrong, "clash": clash, "turn": turn, "up": up, "lost": sorted(every - set(place)), "good": good}
