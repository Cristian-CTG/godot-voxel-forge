"""From marks on one or several pictures to their cameras and to points in space. Plain Python, no libraries.

Each picture has its own camera: turn (3), pixels per metre, shift (2) and perspective (0 is a flat drawing). A point with the same name in two
pictures is the same point, so all of them are solved together. What a picture leaves open comes out with a large margin instead of a made-up number.
"""
import math

FLAT = {"front": (0, 0), "left": (90, 0), "back": (180, 0), "right": (-90, 0), "top": (0, 90)}
SEEN = 1.5      # pixels: how well a mark is placed


def turn(r):
    """Rotation matrix of a turn vector."""
    a = math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2])
    if a < 1e-12:
        return [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    x, y, z = r[0] / a, r[1] / a, r[2] / a
    c, s = math.cos(a), math.sin(a)
    d = 1 - c
    return [[c + x * x * d, x * y * d - z * s, x * z * d + y * s], [y * x * d + z * s, c + y * y * d, y * z * d - x * s], [z * x * d - y * s, z * y * d + x * s, c + z * z * d]]


def unturn(m):
    """Turn vector of a rotation matrix."""
    t = max(-1.0, min(1.0, (m[0][0] + m[1][1] + m[2][2] - 1) / 2))
    a = math.acos(t)
    if a < 1e-9:
        return [0.0, 0.0, 0.0]
    if a > math.pi - 1e-4:      # half a turn: the axis comes from the diagonal
        v = [math.sqrt(max(0.0, (m[i][i] + 1) / 2)) for i in range(3)]
        i = v.index(max(v))
        v = [v[j] if j == i else math.copysign(v[j], m[i][j] + m[j][i]) for j in range(3)]
        return [q * a for q in v]
    k = a / (2 * math.sin(a))
    return [(m[2][1] - m[1][2]) * k, (m[0][2] - m[2][0]) * k, (m[1][0] - m[0][1]) * k]


def looking(yaw, up):
    """Rows: right, up and forward of a camera turned yaw to the left of the thing (+x) and raised up, in degrees."""
    a, b = math.radians(yaw), math.radians(up)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    return [[ca, 0, -sa], [-sa * sb, cb, -ca * sb], [-sa * cb, -sb, -ca * cb]]


def look_pixel(cam, p):
    """Pixel, from the centre, y down. cam: 9 numbers of the rows, scale, tx, ty, k"""
    m, s, tx, ty, k = cam
    w = 1 + k * (m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2])
    w = max(w, .05)
    return s * (m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2] + tx) / w, -s * (m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2] + ty) / w


def camera(v):
    # right, up, forward is left-handed: the turn holds right, up, back
    m = turn(v[:3])
    return ([m[0], m[1], [-m[2][0], -m[2][1], -m[2][2]]], math.exp(max(-12.0, min(16.0, v[3]))), v[4], v[5], min(max(0.0, v[6]), 1e3))


def solve_linear(a, b):
    """Cholesky: a is symmetric. Returns the solution, or None."""
    n = len(b)
    l = [[0.0] * n for _ in range(n)]
    for i in range(n):
        li = l[i]
        for j in range(i + 1):
            lj = l[j]
            t = a[i][j] - sum(li[q] * lj[q] for q in range(j))
            if i == j:
                if t <= 0:
                    return None
                li[i] = math.sqrt(t)
            else:
                li[j] = t / lj[j]
    y = []
    for i in range(n):
        y.append((b[i] - sum(l[i][q] * y[q] for q in range(i))) / l[i][i])
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (y[i] - sum(l[q][i] * x[q] for q in range(i + 1, n))) / l[i][i]
    return x


def descend(f, x, turns=40):
    """Levenberg-Marquardt. f returns the differences."""
    r = f(x)
    cost = sum(q * q for q in r)
    step = 1e-2
    n = len(x)
    a = g = None
    for _ in range(turns):
        cols = []
        for i in range(n):
            h = 1e-6 * max(1.0, abs(x[i]))
            y = list(x)
            y[i] += h
            cols.append([(p - q) / h for p, q in zip(f(y), r)])
        a = [[0.0] * n for _ in range(n)]
        used = [[(q, v) for q, v in enumerate(c) if v] for c in cols]
        for i in range(n):
            for j in range(i + 1):
                cj = cols[j]
                a[i][j] = a[j][i] = sum(v * cj[q] for q, v in used[i])
        g = [-sum(v * r[q] for q, v in used[i]) for i in range(n)]
        better = False
        for _ in range(8):
            m = [row[:] for row in a]
            for i in range(n):
                m[i][i] += step * (a[i][i] + 1e-9)
            d = solve_linear(m, g)
            if d is None:
                step *= 10
                continue
            y = [p + q for p, q in zip(x, d)]
            ry = f(y)
            cy = sum(q * q for q in ry)
            if cy < cost:
                better = cost - cy > 1e-9 * cost
                x, r, cost = y, ry, cy
                step = max(step * .2, 1e-9)
                break
            step *= 6
        if not better:
            break
    return x, r, cost, a


class Set:
    """pictures: [{"size": [w, h], "points": {name: [x, y]}, "axes": {"x": [[x1, y1, x2, y2], ...]}, "view": "front" if it is flat}]. known: {name: [x, y, z], None where unknown}. mirror: [[left, right]]"""

    def __init__(self, pictures, known=None, mirror=None):
        self.pics = pictures
        self.long = False      # True: without perspective, unless it is impossible
        self.known = {k: list(v) for k, v in (known or {}).items()}
        self.twin = {}
        for a, b in mirror or []:
            self.twin[b] = a
            if b in self.known:      # what is known of one is known of the other
                mine = self.known.setdefault(a, [None] * 3)
                for i, q in enumerate(self.known[b]):
                    if q is not None and mine[i] is None:
                        mine[i] = -q if i == 0 else q
        self.names = sorted({self.twin.get(n, n) for p in pictures for n in p.get("points", {})})
        sizes = [abs(q) for v in self.known.values() for q in v if q]
        self.big = max(sizes) if sizes else 1.0

    def point(self, name, free):
        a = self.twin.get(name, name)
        k = self.known.get(a, (None,) * 3)
        f = free.get(a)
        p = [k[i] if k[i] is not None else f[i] for i in range(3)] if f else k
        return [-p[0], p[1], p[2]] if a != name else p

    def differences(self, i, cam, free, soft=True):
        p = self.pics[i]
        w, h = p["size"]
        out = []
        for name, px in p.get("points", {}).items():
            x, y = look_pixel(cam, self.point(name, free))
            dx, dy = (x + w / 2 - px[0]) / SEEN, (y + h / 2 - px[1]) / SEEN
            if soft:      # a wrong mark must not drag the rest
                q = math.hypot(dx, dy)
                t = math.sqrt((2 * 3 * q - 9)) / q if q > 3 else 1.0
                dx, dy = dx * t, dy * t
            out += [dx, dy]
        m, s, _, _, k = cam
        g = k / s
        for ax, lines in p.get("axes", {}).items():
            c = "xyz".index(ax)
            for x1, y1, x2, y2 in lines:
                if math.hypot(x2 - x1, y2 - y1) < 8:      # seen from its end: it points nowhere
                    out += [0.0, 0.0]
                    continue
                x, y = (x1 + x2) / 2 - w / 2, h / 2 - (y1 + y2) / 2
                ex, ey = m[0][c] - x * g * m[2][c], m[1][c] - y * g * m[2][c]
                n = math.hypot(ex, ey) or 1e-9
                long = math.hypot(x2 - x1, y2 - y1) or 1e-9
                f = min(long, 400) / 1.4 / SEEN      # both ends of the edge are marks
                dx, dy = (ex / n - (x2 - x1) / long) * f, (ey / n + (y2 - y1) / long) * f
                q = math.hypot(dx, dy)
                t = math.sqrt((2 * 3 * q - 9)) / q if soft and q > 3 else 1.0
                out += [dx * t, dy * t]
        side = FLAT.get(p.get("view"))
        if side:      # a drawing from the front or the side: turned a degree at most and with hardly any perspective
            want = looking(*side)
            out += [(m[a][b] - want[a][b]) / .02 for a in range(3) for b in range(3)]
        out.append((k * h / s - .04) / .02 if self.long and not side else (k * h / s - (.05 if side else .3)) / (.1 if side else .6))      # ordinary lenses, if nothing says otherwise
        return out

    def names_of(self, idx):
        mine = {self.twin.get(n, n) for i in idx for n in self.pics[i].get("points", {})}
        return [(n, a) for n in sorted(mine) for a in range(3) if self.known.get(n, (None,) * 3)[a] is None]

    def together(self, idx, cams, free, turns):
        """All these pictures at once, from the given start."""
        slots = self.names_of(idx)
        x = [q for i in idx for q in cams[i]] + [free.get(n, [0, 0, 0])[a] for n, a in slots]
        base = len(idx) * 7

        def unpack(v):
            f = {}
            for (n, a), q in zip(slots, v[base:]):
                f.setdefault(n, [0.0] * 3)[a] = q
            return {i: camera(v[j * 7:j * 7 + 7]) for j, i in enumerate(idx)}, f

        def f(v, soft=True):
            c, fr = unpack(v)
            out = []
            for i in idx:
                out += self.differences(i, c[i], fr, soft)
            return out + [q / (self.big * 4) for q in v[base:]]
        x = descend(lambda v: f(v, False), x, 10)[0]      # first everything pulls the same: it does not get stuck halfway
        x, _, cost, a = descend(f, x, turns)
        return x, cost, a, unpack, slots

    def simpler(self):
        """The same without perspective, if the marks allow it. With few marks, one at the wrong corner is explained with a strong lens, and that puts the camera almost inside the thing.

        With marks to spare it is not needed: they already decide, and this would take away a little precision."""
        self.plain = False
        if self.spare >= 3 or all(p.get("view") in FLAT for p in self.pics) or max(c[4] * p["size"][1] / c[1] for c, p in zip(self.cams, self.pics)) < .12:
            return
        s = Set(self.pics, self.known, [[a, b] for b, a in self.twin.items()])
        s.long = True
        try:
            s.solve()
        except (ZeroDivisionError, OverflowError, IndexError, ValueError):
            return
        # both fits measured with the same ruler: without what each one prefers as lens, and with the care of a hand that marks
        hand = max(1.0, .004 * max(max(p["size"]) for p in self.pics) / SEEN)
        cost = lambda o: sum(q * q for i in range(len(o.pics)) for q in o.differences(i, o.cams[i], {n: v[0] for n, v in o.points.items()})[:-1]) / hand ** 2
        if cost(s) < cost(self) + 6:
            for k in ("cams", "points", "errors", "typical", "spare", "turned", "other", "cost"):
                setattr(self, k, getattr(s, k))
            self.long = self.plain = True

    def run(self):
        self.solve()
        self.simpler()
        self.wrong = None
        marks = [(i, n) for i, p in enumerate(self.pics) for n in p.get("points", {})]
        if self.errors and self.errors[0][0] > 5 and self.spare >= 3 and len(marks) <= 60:
            # Something does not fit. The wrong mark is not always the one that ends furthest: it is the one without which the rest agrees
            order = [(i, n) for _, i, n in self.errors][:24]
            best = None
            for i, n in order:
                pics = [{**p, "points": {k: v for k, v in p["points"].items() if (j, k) != (i, n)}} if j == i else p for j, p in enumerate(self.pics)]
                try:
                    s = Set(pics, self.known, [[a, b] for b, a in self.twin.items()])
                    s.long = self.long
                    s.solve(3)
                except (ZeroDivisionError, OverflowError, IndexError, ValueError):
                    continue
                if best is None or s.cost < best[0].cost:
                    best = (s, i, n)
            if best and best[0].cost < self.cost * .15:
                s, i, n = best
                w, h = self.pics[i]["size"]
                there = None
                if n in s.points:
                    q = look_pixel(s.cams[i], s.points[n][0])
                    there = [q[0] + w / 2, q[1] + h / 2]
                self.wrong = (i, n, there)
                for k in ("cams", "points", "errors", "typical", "spare", "turned", "other", "cost"):
                    setattr(self, k, getattr(s, k))
        return self

    def solve(self, keep=5):
        # Several ideas are kept while pictures are added: one alone often allows more than one camera, and the others decide
        order = sorted(range(len(self.pics)), key=lambda i: -self.weight(i))
        ideas = [(0.0, {}, {})]
        for many, i in enumerate(order):
            after = []
            alone = self.starts(i, {}) if self.weight(i) >= 6 else None
            for _, cams, free in ideas:
                for v in alone or self.starts(i, free):
                    idx = sorted([*cams, i])
                    x, cost, _, unpack, _ = self.together(idx, {**cams, i: v}, free, 14)
                    after.append((cost, {q: x[j * 7:j * 7 + 7] for j, q in enumerate(idx)}, unpack(x)[1]))
            after.sort(key=lambda t: t[0])
            ideas = []
            for t in after:
                if all(self.apart(t[1], o[1]) for o in ideas):
                    ideas.append(t)
                if len(ideas) == keep:
                    break
        idx = list(range(len(self.pics)))
        ends = sorted((self.together(idx, cams, free, 60) for _, cams, free in ideas), key=lambda t: t[1])
        x, cost, a, unpack, slots = ends[0]
        self.cost = cost
        base = len(idx) * 7
        self.other = {}
        for e in ends[1:]:      # as good from another side: say so
            if e[1] < cost * 1.3 + 2:
                for i in idx:
                    if i not in self.other and self.apart({i: x[i * 7:i * 7 + 7]}, {i: e[0][i * 7:i * 7 + 7]}):
                        self.other[i] = angles(camera(e[0][i * 7:i * 7 + 7]))

        c, fr = unpack(x)
        c = self.cams = [c[i] for i in idx]
        self.points = {}
        errors = []
        for i in idx:
            w, h = self.pics[i]["size"]
            for name, px in self.pics[i].get("points", {}).items():
                q = look_pixel(c[i], self.point(name, fr))
                errors.append((math.hypot(q[0] + w / 2 - px[0], q[1] + h / 2 - px[1]), i, name))
        self.errors = sorted(errors, reverse=True)
        spread = sorted(e[0] for e in errors)
        self.typical = spread[len(spread) // 2] if spread else 0.0
        many = sum(2 * len(p.get("points", {})) + sum(len(q) for q in p.get("axes", {}).values()) for p in self.pics)
        self.spare = many - len(x)
        wide = max(1.0, self.typical / SEEN)
        margin = self.margins(a, len(x), wide)
        at = {s: margin[base + j] for j, s in enumerate(slots)}
        self.turned = [math.degrees(max(margin[i * 7:i * 7 + 3])) for i in idx]
        for n in sorted({n for p in self.pics for n in p.get("points", {})} | set(self.known)):
            if self.twin.get(n, n) not in self.names:
                continue
            b = self.twin.get(n, n)
            self.points[n] = (self.point(n, fr), [at.get((b, q), 0.0) for q in range(3)])
        return self

    @staticmethod
    def margins(a, n, wide):
        out = []
        m = [row[:] for row in a]
        for i in range(n):
            m[i][i] += 1e-9
        for i in range(n):
            e = [0.0] * n
            e[i] = 1.0
            x = solve_linear(m, e)
            out.append(math.sqrt(max(0.0, x[i])) * wide if x else 9e9)
        return out

    def edges(self):
        """How many degrees each marked edge is turned from where its axis runs in the solved camera: [(degrees, picture, axis, edge)], worst first"""
        out = []
        for i, p in enumerate(self.pics):
            m, s, _, _, k = self.cams[i]
            w, h = p["size"]
            g = k / s
            for ax, lines in p.get("axes", {}).items():
                c = "xyz".index(ax)
                for q in lines:
                    x1, y1, x2, y2 = q
                    long = math.hypot(x2 - x1, y2 - y1)
                    if long < 8:
                        continue
                    x, y = (x1 + x2) / 2 - w / 2, h / 2 - (y1 + y2) / 2
                    ex, ey = m[0][c] - x * g * m[2][c], m[1][c] - y * g * m[2][c]
                    n = math.hypot(ex, ey) or 1e-9
                    turn = math.degrees(math.acos(max(-1.0, min(1.0, (ex * (x2 - x1) - ey * (y2 - y1)) / n / long))))
                    out.append((turn, i, ax, list(q)))
        return sorted(out, key=lambda t: -t[0])

    def bad(self, i):
        """Why the camera of this picture is not good enough to compare through it, or nothing"""
        big = max(self.pics[i]["size"])
        far = sorted(e for e, j, _ in self.errors if j == i)
        why = []
        if far and far[len(far) // 2] > max(6.0, big * .012):
            why.append(f"half of its marks are more than {far[len(far) // 2]:.0f} pixels away")
        if far and far[-1] > max(20.0, big * .045):
            why.append(f"one mark is {far[-1]:.0f} pixels away")
        return ", ".join(why)

    def weak(self):
        """No edges, no flat drawing and few known points: another camera may fit just as well, and the margins do not show it"""
        full = sum(1 for n in self.names if None not in self.known.get(n, (None,) * 3))
        return full < 5 and not any(p.get("view") in FLAT or any(p.get("axes", {}).values()) for p in self.pics)

    def weight(self, i):
        p = self.pics[i]
        full = sum(1 for n in p.get("points", {}) if None not in self.known.get(self.twin.get(n, n), (None,) * 3))
        return full * 3 + sum(len(v) for v in p.get("axes", {}).values()) + .1 * len(p.get("points", {})) + 4 * (p.get("view") in FLAT)

    @staticmethod
    def apart(a, b):
        """Do these two ideas look at something from clearly different places?"""
        for i in a:
            p, q = camera(a[i])[0][2], camera(b[i])[0][2]
            if sum(m * n for m, n in zip(p, q)) < .97:
                return True
        return False

    def starts(self, i, free):
        """The best cameras for this picture, trying from everywhere. Points already found count as known."""
        p = self.pics[i]
        w, h = p["size"]
        slots = [(n, a) for n, a in self.names_of([i]) if n not in free]
        pts = list(p.get("points", {}).values()) or [[w / 2, h / 2]]
        tall = max(max(q[1] for q in pts) - min(q[1] for q in pts), max(q[0] for q in pts) - min(q[0] for q in pts), h * .2)
        s = tall / self.big
        sure = [(n, q) for n, q in p.get("points", {}).items() if self.twin.get(n, n) in free or None not in self.known.get(self.twin.get(n, n), (None,) * 3)]
        near = [q for _, q in sure] or pts
        mx, my = sum(q[0] for q in near) / len(near) - w / 2, h / 2 - sum(q[1] for q in near) / len(near)
        mid = [0.0, 0.0, 0.0]
        if sure:
            have = [self.point(n, free) for n, _ in sure]
            mid = [sum(q[a] for q in have) / len(have) for a in range(3)]
        # points without any help only confuse the first look
        paired = {self.twin[b] for b in self.twin if b in p.get("points", {}) and self.twin[b] in p.get("points", {})}
        useful = {n for n, _ in slots if n in paired or sum(q is not None for q in self.known.get(n, (None,) * 3))}
        slots = [q for q in slots if q[0] in useful]
        small = Set.__new__(Set)
        small.__dict__.update(self.__dict__)
        small.pics = [{**p, "points": {n: q for n, q in p.get("points", {}).items() if self.twin.get(n, n) in useful or any(n == m for m, _ in sure)}}]

        def f(v):
            fr = dict(free)
            for (n, a), q in zip(slots, v[7:]):
                if n not in fr:
                    fr[n] = [0.0] * 3
                fr[n][a] = q
            return small.differences(0, camera(v[:7]), fr) + [q / (self.big * 2) for q in v[7:]]
        tries = []
        for yaw in range(0, 360, 30):
            for up in (-10, 12, 35, 65, 88):
                m = looking(yaw, up)
                r = unturn([m[0], m[1], [-q for q in m[2]]])
                x = r + [math.log(s), mx / s - sum(a * b for a, b in zip(m[0], mid)), my / s - sum(a * b for a, b in zip(m[1], mid)), .3 * s / h] + [0.0] * len(slots)
                x, _, cost, _ = descend(f, x, 5)
                tries.append((cost, x))
        tries.sort(key=lambda t: t[0])
        ends = sorted((descend(f, x, 30) for _, x in tries[:14]), key=lambda t: t[2])
        out = []
        for e in ends:
            if e[2] < ends[0][2] * 3 + 12 and all(self.apart({0: e[0][:7]}, {0: o}) for o in out):
                out.append(e[0][:7])
        return out[:5]


def angles(cam):
    """(degrees to the left of the thing, degrees from above, lens in degrees for a height of h, roll)"""
    m = cam[0]
    b = [-q for q in m[2]]
    return math.degrees(math.atan2(b[0], b[2])), math.degrees(math.asin(max(-1, min(1, b[1]))))


def save(cam, size):
    """What the studio needs to photograph through this camera."""
    m, s, tx, ty, k = cam
    flat = k * size[1] / s < .02
    far = 1 / k if not flat else 40 * size[1] / s
    b = [-q for q in m[2]]
    return {"right": m[0], "up": m[1], "back": b, "at": [-tx * m[0][i] - ty * m[1][i] + far * b[i] for i in range(3)], "flat": flat, "far": far,
            "size": size[1] / s, "fov": math.degrees(2 * math.atan(size[1] / 2 * k / s)) if not flat else 0.0, "raw": [m, s, tx, ty, k], "pixels": list(size)}
