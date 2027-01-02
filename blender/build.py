"""What runs inside Blender. studio/soft.py calls it:   blender -b --factory-startup --python build.py -- ask.json
ask: {piece, style, out, size, look, clip, picture, library, clear, libs, said}. Everything it finds goes to the file `said`"""
import importlib.util, json, math, struct, sys, time
from pathlib import Path

ASK = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent), *([ASK["libs"]] if ASK.get("libs") else [])]
import bpy
import numpy as np
from mathutils import Matrix, Vector
from soft import motion, paint, shape

TONES = (1.0, .955, 1.04, .91)      # low poly: the same paint, with the small differences of its faces
WARM = (.50, .50, .60)      # drawing: what is left of the colour in the shade
ROW = 1 / 64      # drawing: a row of plain colours, over the picture
HAVE = {"PAINT": {}, "BONES": {}, "LOOKS": {}, "CLIPS": {}, "HANG": {}, "GLOW": {}, "PLAIN": set(), "STROKES": [], "PATCHES": [], "STRIPES": [], "DIRT": {}, "BLUSH": [], "FRECKLES": [], "GRAIN": {}, "SHEEN": {}, "SAME": [], "LIT": set(), "ROOM": {}, "VIEWS": {}, "TAKE_OFF": set(), "FLOOR": True, "TRIS": 0, "HEAD": None, "LINE_OF_CONTACT": .0023, "STYLE": "toon"}


class Trouble(Exception):
    pass


def read(path):
    """The piece: a Python file. What it does not say has its usual value"""
    sys.path.insert(0, str(Path(path).parent))
    spec = importlib.util.spec_from_file_location("piece", path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    for k, v in HAVE.items():
        if not hasattr(m, k): setattr(m, k, type(v)(v) if isinstance(v, (dict, set, list)) else v)
    if not callable(getattr(m, "build", None)): raise Trouble("the piece needs a function build() that gives {name: Body}")
    m.PAINT = {"ink": "#1f1713", **m.PAINT}; m.PLAIN = set(m.PLAIN) | {"ink"}; m.LIT = set(m.LIT)
    if not hasattr(m, "LINE"): m.LINE = lambda name: .004
    return m


def gather(piece):
    """Its bodies, checked before anything is drawn: a name that does not exist is said with its part"""
    bodies = piece.build()
    bodies = bodies if isinstance(bodies, dict) else {"body": bodies}
    if callable(getattr(piece, "face", None)): bodies["face"] = piece.face()
    known = set(piece.BONES) | {b[:-1] + "R" for b in piece.BONES if b.endswith(".L")}; cut = 0
    for name, b in bodies.items():
        if not b.f: raise Trouble(f"{name} is empty")
        for i, c in enumerate(b.c):
            if c not in piece.PAINT: raise Trouble(f"{name}, part '{b.names[b.pid[i]]}': the colour '{c}' is not in PAINT")
        for i, w in enumerate(b.w):
            for k in w:
                if k not in known and piece.BONES: raise Trouble(f"{name}: a part follows the bone '{k}', and it is not in BONES")
            if len(w) > 4: b.w[i] = dict(sorted(w.items(), key=lambda x: -x[1])[:4]); cut += 1
    for c in piece.PLAIN:
        if c not in piece.PAINT: raise Trouble(f"PLAIN names '{c}', and it is not in PAINT")
    if len(piece.PLAIN) > 32: raise Trouble("PLAIN can have 32 colours at most")
    return bodies, cut


def facets(b):
    """Low poly: each face in triangles, with the diagonal to one side or the other"""
    f, c, s, pid = [], [], [], []
    for i, q in enumerate(b.f):
        if b.pid[i] < 0: continue
        if len(q) == 4:
            k = shape.noise("d", i, len(b.f)) > 0; t = [[q[0], q[1], q[2]], [q[0], q[2], q[3]]] if k else [[q[0], q[1], q[3]], [q[1], q[2], q[3]]]
        else: t = [q]
        f += t; c += [b.c[i]] * len(t); s += [b.soft[i]] * len(t); pid += [b.pid[i]] * len(t)
    b.f, b.c, b.soft, b.pid = f, c, s, pid


def striped(piece, b):
    """Low poly: the bands and patches of the paint, to whole faces"""
    mid = np.array([sum((b.v[j] for j in q), Vector()) / len(q) for q in b.f]); parts = np.array([b.names[i] for i in b.pid])
    for names, axis, lo, hi, bands in piece.STRIPES:
        q, _ = paint.halves(mid, mid, axis.endswith(".L")); x = (paint.along(piece, axis, q) - lo) / (hi - lo); tot = sum(s for s, _ in bands)
        for i in np.nonzero(np.isin(parts, names.split()) & (x >= 0) & (x < 1))[0]:
            at = x[i] * tot
            for s, c in bands:
                if at < s: b.c[i] = c; break
                at -= s


def mesh(b, name, arm, flat):
    keep = [i for i, q in enumerate(b.f) if b.soft[i] or sum(((b.v[q[k]] - b.v[q[0]]).cross(b.v[q[k + 1]] - b.v[q[0]])).length for k in range(1, len(q) - 1)) > 1e-8]
    b.f, b.c, b.soft, b.pid = [[x[i] for i in keep] for x in (b.f, b.c, b.soft, b.pid)]
    me = bpy.data.meshes.new(name); me.from_pydata([(p.x, -p.y, p.z) for p in b.v], [], [tuple(reversed(q)) for q in b.f]); me.uv_layers.new(name="UV"); me.update()
    me.polygons.foreach_set("use_smooth", [not flat or s for s in b.soft])
    if not flat: me.set_sharp_from_angle(angle=math.radians(48))
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if arm:
        groups = {}
        for i, w in enumerate(b.w):
            s = sum(w.values())
            for k, x in w.items():
                if k not in groups: groups[k] = o.vertex_groups.new(name=k)
                groups[k].add([i], x / s, "REPLACE")
        o.parent = arm; o.modifiers.new("Armature", "ARMATURE").object = arm
    return o


def egg(o, b, head, much):
    """The face takes its light from its place, as an egg: the light never carves it"""
    me, (x, f, z) = o.data, head; ns = []
    for g in me.polygons:
        for l in g.loop_indices:
            p, n = me.vertices[me.loops[l].vertex_index].co, me.corner_normals[l].vector
            if b.soft[g.index] and n.y < -.1: n = (Vector(((p.x - x) * 6, -1, (p.z - z) * 1.2)).normalized() * much + Vector(n) * (1 - much)).normalized()
            ns.append(Vector(n))
    me.normals_split_custom_set(ns)


def picture(name, a):
    h, w = a.shape[:2]; im = bpy.data.images.new(name, w, h); im.pixels.foreach_set(np.dstack([a, np.ones((h, w))]).astype(np.float32).ravel()); im.file_format = "PNG"; im.pack()
    return im


def unwrap(piece, objs, bodies):
    """Every painted face gets its own place, in copies that have only those: the faces that are not selected would take room too. ROOM: what is looked at from near gets more"""
    spot = {c: ((i + .5) / 32, 1 - ROW / 2) for i, c in enumerate(sorted(piece.PLAIN))}; tmp, which = [], []
    for o, b in zip(objs, bodies):
        k = [i for i in range(len(b.f)) if b.pid[i] >= 0 and b.c[i] not in piece.PLAIN]; which.append(k); uv = o.data.uv_layers[0].data
        for g in o.data.polygons:
            if b.c[g.index] in spot:
                for l in g.loop_indices: uv[l].uv = spot[b.c[g.index]]
        me = bpy.data.meshes.new("tmp"); me.from_pydata([v.co[:] for v in o.data.vertices], [], [tuple(o.data.polygons[i].vertices) for i in k]); me.uv_layers.new(name="UV")
        t = bpy.data.objects.new("tmp", me); bpy.context.scene.collection.objects.link(t); tmp.append(t)
    full = [t for t, k in zip(tmp, which) if k]
    if full:
        bpy.ops.object.select_all(action="DESELECT")
        for t in full: t.select_set(True)
        bpy.context.view_layer.objects.active = full[0]
        def edit(f):
            bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.select_all(action="SELECT"); f(); bpy.ops.object.mode_set(mode="OBJECT")
        edit(lambda: bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=0.0))
        for t, b, k in zip(tmp, bodies, which):
            uv = t.data.uv_layers[0].data
            for g, i in zip(t.data.polygons, k):
                for l in g.loop_indices: uv[l].uv = uv[l].uv * piece.ROOM.get(b.names[b.pid[i]], 1.0)
        edit(lambda: bpy.ops.uv.pack_islands(rotate=True, margin_method="ADD", margin=.002, shape_method="CONCAVE"))
    for o, t, k in zip(objs, tmp, which):
        uv, src = o.data.uv_layers[0].data, t.data.uv_layers[0].data
        for g, i in zip(t.data.polygons, k):
            for l, q in zip(g.loop_indices, o.data.polygons[i].loop_indices): uv[q].uv = (src[l].uv.x, src[l].uv.y * (1 - ROW * 1.5))
        bpy.data.objects.remove(t)


def drawn(piece, objs, bodies, size):
    """Style toon: one painted picture"""
    unwrap(piece, objs, list(bodies.values()))
    data = [(b, [[tuple(o.data.uv_layers[0].data[l].uv) for l in reversed(g.loop_indices)] for g in o.data.polygons], n in piece.TAKE_OFF) for o, (n, b) in zip(objs, bodies.items())]
    a, g = paint.bake(piece, data, size); r = int(size * ROW); a[size - r:] = 0; g[size - r:] = 0
    for i, k in enumerate(sorted(piece.PLAIN)):
        a[size - r:, i * size // 32:(i + 1) * size // 32] = paint.rgb(piece.PAINT[k]); g[size - r:, i * size // 32:(i + 1) * size // 32] = paint.rgb(piece.PAINT[k]) * piece.GLOW.get(k, 0)
    return [picture("paint", a)] + ([picture("glow", g[2::4, 2::4])] if g.any() else [])


def squares(piece, objs, bodies):
    """Style lowpoly: a small picture with a square for each colour and tone, and the shade of the corners in the points"""
    used = sorted({c for b in bodies.values() for c in b.c}); n = len(TONES); cell, across = 4, 16; rows = 2 ** math.ceil(math.log2(max(1, math.ceil(len(used) * n / across)))); H, W = rows * cell, across * cell
    a, g = np.zeros((H, W, 3)), np.zeros((H, W, 3))
    for i in range(len(used) * n):
        y, x = i // across * cell, i % across * cell; c = paint.rgb(piece.PAINT[used[i // n]]); a[y:y + cell, x:x + cell] = np.clip(c * TONES[i % n], 0, 1); g[y:y + cell, x:x + cell] = c * piece.GLOW.get(used[i // n], 0)
    for o, b in zip(objs, bodies.values()):
        uv = o.data.uv_layers[0].data
        for q in o.data.polygons:
            m = q.center; t = 0 if b.c[q.index] in piece.PLAIN or b.soft[q.index] else (0, 0, 1, 2, 0, 1, 2, 3)[int((shape.noise("tone", round(m.x, 3), round(m.y, 3), round(m.z, 3)) * .5 + .5) * 7.99)]
            i = used.index(b.c[q.index]) * n + t
            for l in q.loop_indices: uv[l].uv = ((i % across + .5) * cell / W, (i // across + .5) * cell / H)
    corners(objs, bodies)
    return [picture("paint", a)] + ([picture("glow", g)] if g.any() else [])


def corners(objs, bodies, far=.14, much=.62, rays=32):
    from mathutils.bvhtree import BVHTree
    far *= min(1, max(v.co.z for o in objs for v in o.data.vertices) / 1.7 + .2); v, f = [], []
    for o in objs:
        k = len(v); v += [p.co for p in o.data.vertices]; f += [[k + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(v, f); ways = [Vector((math.cos(i * 2.399963) * r, math.sin(i * 2.399963) * r, z)) for i in range(rays) for z in [1 - (i + .5) / rays] for r in [math.sqrt(1 - z * z)]]
    for o, b in zip(objs, bodies.values()):
        me = o.data; c = me.color_attributes.new("Shade", "BYTE_COLOR", "CORNER"); done = {}
        for g in me.polygons:
            n = g.normal
            if n.length < .5: continue
            u = n.orthogonal().normalized(); s = n.cross(u)
            for l in g.loop_indices:
                i = me.loops[l].vertex_index; k = (i, round(n.x, 2), round(n.y, 2), round(n.z, 2))
                if k not in done:
                    p = me.vertices[i].co.lerp(g.center, .12) + n * .0015; hit = tot = 0
                    for w in ways:
                        h = tree.ray_cast(p, u * w.x + s * w.y + n * w.z, far); tot += w.z
                        if h[0]: hit += w.z * (1 - h[3] / far) ** .5
                    done[k] = 1 - much * hit / tot * (.5 if b.soft[g.index] else 1)
                x = done[k]; c.data[l].color = (x, x, x, 1)


def materials(name, ims, toon):
    """The one that is exported, the one that draws it here, and the one of the face"""
    m = bpy.data.materials.new(name); m.use_backface_culling = True; N, T = m.node_tree.nodes, m.node_tree.links; p = next(n for n in N if n.type == "BSDF_PRINCIPLED"); p.inputs["Roughness"].default_value = 1 if toon else .82
    p.inputs["Emission Strength"].default_value = 1 if len(ims) > 1 else 0; p.inputs["Specular IOR Level"].default_value = 0 if toon else .5
    for im, to in zip(ims, ("Base Color", "Emission Color")):
        t = N.new("ShaderNodeTexImage"); t.image = im; t.interpolation = "Linear" if toon else "Closest"
        if to == "Base Color" and not toon:
            x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs[0].default_value = 1; c = N.new("ShaderNodeVertexColor"); c.layer_name = "Shade"
            T.new(t.outputs[0], x.inputs[6]); T.new(c.outputs[0], x.inputs[7]); T.new(x.outputs[2], p.inputs[to])
        else: T.new(t.outputs[0], p.inputs[to])
    if not toon: return m, m, m
    out = [m]
    for dark in ((*WARM, 1), (1, 1, 1, 1)):
        q = bpy.data.materials.new("toon"); q.use_backface_culling = q.use_backface_culling_shadow = True; N, T = q.node_tree.nodes, q.node_tree.links; N.clear(); new = lambda k: N.new("ShaderNode" + k)
        t, d, s, r, x, e, o = new("TexImage"), new("BsdfDiffuse"), new("ShaderToRGB"), new("ValToRGB"), new("Mix"), new("Emission"), new("OutputMaterial"); t.image = ims[0]; d.inputs[0].default_value = (1, 1, 1, 1)
        r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = .17, .21; r.color_ramp.elements[0].color = dark; x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs[0].default_value = 1
        for a, b in ((d.outputs[0], s.inputs[0]), (s.outputs[0], r.inputs[0]), (r.outputs[0], x.inputs[6]), (t.outputs[0], x.inputs[7]), (x.outputs[2], e.inputs[0]), (e.outputs[0], o.inputs[0])): T.new(a, b)
        out.append(q)
    return out


def library(path):
    """Clips of another file, with its skeleton"""
    old, acts = set(bpy.data.objects), set(bpy.data.actions); bpy.ops.import_scene.gltf(filepath=path); new = [o for o in bpy.data.objects if o not in old]; arm = next((o for o in new if o.type == "ARMATURE"), None)
    if not arm: raise Trouble(f"{Path(path).name} has no skeleton")
    for a in set(bpy.data.actions) - acts: a["vf_owner"], a["vf_clip"] = arm.name, a.name.rsplit(".", 1)[0] if a.name[-4:-3] == "." and a.name[-3:].isdigit() else a.name
    if arm.animation_data:
        for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
    motion.rest(arm)
    return arm, new


def soles(bodies):
    """The points of each foot"""
    out = {}
    for b in bodies.values():
        for v, w in zip(b.v, b.w):
            k = max(w, key=w.get) if w else ""
            if k.split(".")[0] in ("Foot", "FF", "FFB"): out.setdefault(k, []).append(Vector((v.x, -v.y, v.z)))
    return out


def clips(piece, arm, path, feet, only=None):
    """CLIPS: {name: {"from": clip of the library} or {"keys":, "seconds":} or {"gait":, "seconds":}, and for all: loop, back, face, open. Those of a library also plant (True)"""
    lib, new, lack, made = None, [], [], {}
    for name, q in piece.CLIPS.items():
        if only and name != only and name not in str(piece.CLIPS[only].get("base")): continue
        if "from" in q:
            if not path: lack.append(name); continue
            if not lib: lib, new = library(path)
            if q["from"] not in motion.clips(lib): raise Trouble(f"clip {name}: the library has no '{q['from']}'. It has: {', '.join(sorted(motion.clips(lib)))}")
            motion.retarget(lib, q["from"], arm, name)
            if "UpperArm.L" not in lib.data.bones: motion.hands(lib, q["from"], arm, name)
        elif "gait" in q: motion.gait(arm, name, q["seconds"], q["gait"], q.get("body"), q.get("base"), q.get("shoulder"))
        elif "keys" in q: motion.animate(arm, name, q["keys"], q["seconds"], q.get("base"), q.get("loop", False), q.get("lag"))
        else: raise Trouble(f"clip {name}: it needs from, gait or keys")
        motion.posture(arm, name, q.get("back"), q.get("face"))
        if q.get("open"):
            for s, k in (("L", -1), ("R", 1)): motion.turn(arm, name, f"UpperArm.{s}", (0, k * q["open"], 0))
        if "from" in q and piece.FLOOR and q.get("plant", True): motion.plant(arm, name, feet)
        made[name] = bool(q.get("loop", "gait" in q))
    for o in new: bpy.data.objects.remove(o, do_unlink=True)
    return made, lack


def export(path, arm, objs, made, toon):
    """One .glb, with the clips as tracks. A drawing says so in its extras, for the viewer and for shaders"""
    if arm:
        ad = arm.animation_data_create(); ad.action = None; have = motion.clips(arm)
        for n in made:
            t = ad.nla_tracks.new(); t.name = n; s = t.strips.new(n, 0, have[n]); s.action_slot = have[n].slots[0]
        motion.rest(arm) if not made else None
    bpy.ops.object.select_all(action="DESELECT")
    for o in [*objs, *([arm] if arm else [])]: o.select_set(True)
    bpy.context.view_layer.objects.active = arm or objs[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=False, export_animations=bool(made), export_animation_mode="NLA_TRACKS", export_optimize_animation_size=True, export_yup=True, export_image_format="AUTO", export_influence_nb=4, export_all_influences=False)
    if arm:
        for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
    d = Path(path).read_bytes(); n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); rest = d[20 + n:]
    j["asset"]["generator"] = "godot-voxel-forge soft, with " + j["asset"].get("generator", "Blender")
    if toon:
        for m in j["materials"]: m["extras"] = {"toon": list(WARM)}
        for m in j["meshes"]:
            if m["name"] == "face": m.setdefault("extras", {})["lit"] = True
    t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4)
    Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(t) + len(rest)) + struct.pack("<I4s", len(t), b"JSON") + t + rest)


def photo(turn, up, mid, tall, size, toon):
    """Flat photo: turn 0 is the front, 90 its left side. The light goes with the camera"""
    sc = bpy.context.scene
    if not sc.camera:
        sc.render.engine = "BLENDER_EEVEE"; sc.view_settings.view_transform = "Standard"; sc.eevee.taa_render_samples = 16; sc.render.film_transparent = True
        sc.camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(sc.camera); sc.camera.data.type = "ORTHO"
        for n, e in (("sun", 3.14 if toon else 2.3), ("fill", 0 if toon else .45)):
            l = bpy.data.objects.new(n, bpy.data.lights.new(n, "SUN")); l.data.energy = e; l.data.angle = .01 if toon else .35; sc.collection.objects.link(l)
        sc.world = bpy.data.worlds.new("w"); bg = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (.27, .27, .27, 1); bg.inputs[1].default_value = 0 if toon else 1
    w, h = size; c = sc.camera; sc.render.resolution_x, sc.render.resolution_y = size; c.data.ortho_scale = tall * max(1, w / h); c.data.clip_end = tall * 20 + 10
    a, e = math.radians(turn), math.radians(up); d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    c.matrix_world = Matrix.Translation(Vector((mid[0], -mid[1], mid[2])) + d * (tall * 4 + 1)) @ (-d).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    for n, tilt, r in (("sun", 44 if toon else 48, -38 if toon else -28), ("fill", 62, 60)): bpy.data.objects[n].rotation_euler = (math.radians(tilt), 0, math.radians(r + turn))
    f = Path(ASK["said"]).with_name("one.png"); sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"; sc.render.filepath = str(f); bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(str(f), check_existing=False); q = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(q); bpy.data.images.remove(im); q = q.reshape(h, w, 4); back = np.array((246, 239, 224) if toon else (150, 152, 158)) / 255
    return q[..., :3] * q[..., 3:] + back * (1 - q[..., 3:])


def sheet(shots, across, path):
    h, w = shots[0].shape[:2]; rows = -(-len(shots) // across); o = np.full((rows * h, across * w, 3), .16)
    for i, s in enumerate(shots): y = (rows - 1 - i // across) * h; x = i % across * w; o[y:y + h, x:x + w] = s
    im = picture("sheet", o); im.filepath_raw = path; im.save()


def looks(piece, arm, objs, made, what, toon):
    """What is asked to see: sheet, head, looks (expressions), clips or one clip"""
    zs = [v.co for o in objs for v in o.data.vertices]; lo = [min(c[i] for c in zs) for i in range(3)]; hi = [max(c[i] for c in zs) for i in range(3)]; high = hi[2] - lo[2]; wide = max(hi[0] - lo[0], hi[1] - lo[1]); mid = ((lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2); span = max(high, wide * 1.15) * 1.08
    if arm: motion.rest(arm)
    face_ = next((o for o in objs if o.data.shape_keys), None); K = face_.data.shape_keys.key_blocks if face_ else []
    def put(n):
        for q in K[1:]: q.value = float(q.name == n)
    if what in ("head", "looks"):
        if not piece.HEAD: raise Trouble("to look at the head the piece has to say where it is: HEAD = (x, f, z, size), in metres")
        hx, hf, hz, hs = piece.HEAD; at = (hx, hf, hz); hats = [o for o in objs if o.name in piece.TAKE_OFF]
        if what == "looks":
            out = []
            for k in ("", *piece.LOOKS): put(k); out.append(photo(14, 0, at, hs, (320, 320), toon))
            put(""); return out, 5
        out = []
        for bare in ((False, True) if hats else (False,)):
            for o in hats: o.hide_render = bare
            out += [photo(t, u, at, hs, (300, 300), toon) for t, u in [(k * 30, 0) for k in range(12)] + [(0, 15), (0, 30), (0, 45), (30, 30), (0, -25), (30, -25)]]
        for o in hats: o.hide_render = False
        return out, 6
    if what == "clips":
        if not made: raise Trouble("the piece has no clips")
        names = [ASK["clip"]] if ASK.get("clip") else list(made); out = []
        for n in names:
            k = motion.length(arm, n)[1]
            for i in range(8): motion.show(arm, n, round(k * i / (8 if made[n] else 7))); m = arm.pose.bones[0].matrix.to_translation(); out.append(photo(50, 8, (m.x, -m.y, mid[2]), span * 1.2, (230, 290), toon))
        motion.rest(arm); return out, 8
    return [photo(t, u, mid, span, (480, 560), toon) for t, u in ((0, 0), (90, 0), (180, 0), (35, 15))], 4


def measure(piece, arm, objs, made, points):
    """What can be measured, and a person would say later: (to fix, to know)"""
    fix, note = [], []; low = min(v.co.z for o in objs for v in o.data.vertices[:points[o.name]])      # without the line of ink, which goes around the sole too
    if piece.FLOOR and abs(low) > .004: fix.append(f"it should stand on the ground, and its lowest point is at {low:.3f} m")
    B = arm.data.bones if arm else []
    for c in made:
        rel = motion._rel(arm); fr = motion.sample(arm, c)
        if made[c]:
            a, b = motion.fk(arm, fr[0], rel), motion.fk(arm, fr[-1], rel); d, n = max(((a[x].to_translation() - b[x].to_translation()).length, x) for x in a)
            if d > .01: fix.append(f"clip {c}: it should repeat, and {n} jumps {d * 100:.0f} cm from its end to its beginning")
        if all(b in B for b in ("Body", "Neck", "Head")):
            back, face = motion.lean(arm, c)
            if "face" not in piece.CLIPS[c] and abs(face) > 10: fix.append(f"clip {c}: the face looks {abs(face):.0f} degrees {'down' if face > 0 else 'up'}. If it is not on purpose: \"face\": 0")
        deep = (0, 0)
        for i in range(0, len(fr), max(1, len(fr) // 12)):
            motion.show(arm, c, i); dg = bpy.context.evaluated_depsgraph_get()
            for o in objs:
                e = o.evaluated_get(dg); m = e.to_mesh(); q = np.empty(len(m.vertices) * 3, np.float32); m.vertices.foreach_get("co", q); deep = min(deep, (float(q[2:points[o.name] * 3:3].min()) - min(low, 0), i)); e.to_mesh_clear()
        if piece.FLOOR and deep[0] < -.02: fix.append(f"clip {c}: something sinks {-deep[0] * 100:.0f} cm into the ground, at {deep[1] / 30:.2f} s")
    if arm: motion.rest(arm)
    return fix, note


def main():
    t0 = time.time(); piece = read(ASK["piece"]); style = ASK.get("style") or piece.STYLE; toon = style == "toon"
    if style not in ("toon", "lowpoly"): raise Trouble("style can be toon or lowpoly")
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.context.scene.render.fps = motion.FPS
    bodies, cut = gather(piece); name = Path(ASK["piece"]).stem; points = {n: len(b.v) for n, b in bodies.items()}
    for n, b in bodies.items():
        if toon: b.ink(piece.LINE)
        else: facets(b); striped(piece, b)
    arm = motion.rig(name, piece.BONES) if piece.BONES else None
    if toon: full = {n: len(b.v) for n, b in bodies.items()}
    objs = [mesh(b, n, arm, not toon) for n, b in bodies.items()]
    ims = drawn(piece, objs, bodies, int(ASK.get("size") or 1024)) if toon else squares(piece, objs, bodies); real, here, lit = materials(name, ims, toon)
    for o, b in zip(objs, bodies.values()):
        o.data.materials.append(lit if o.name == "face" else here)
        if any(b.soft) and piece.HEAD: egg(o, b, piece.HEAD[:3], .88 if toon else .80)
    if "face" in bodies and piece.LOOKS:
        f = objs[-1]; f.shape_key_add(name="Basis")
        for k, q in piece.LOOKS.items():
            b = piece.face(**q); b.ink(piece.LINE) if toon else None
            if len(b.v) != len(f.data.vertices): raise Trouble(f"expression {k}: it has {len(b.v)} points and the calm face {len(f.data.vertices)}. Every expression needs the same points in the same order")
            s = f.shape_key_add(name=k); s.value = 0.0; s.data.foreach_set("co", [x for p in b.v for x in (p.x, -p.y, p.z)])
    made, lack = ({}, [])
    if piece.CLIPS and not arm: raise Trouble("CLIPS need BONES")
    if arm and not ASK.get("still"):
        made, lack = clips(piece, arm, ASK.get("library"), soles(bodies))
        if ASK.get("clear"):
            from soft import clear
            clear.fix(arm, list(made), verbose=False)
        for n, loop in made.items():
            if piece.HANG: motion.hang(arm, n, piece.HANG, loop)
    t1 = time.time(); fix, note = measure(piece, arm, objs, made, points)
    zs = np.array([v.co for o in objs for v in o.data.vertices[:points[o.name]]]); tris = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs}; line = sum(len(q) - 2 for b in bodies.values() for q, i in zip(b.f, b.pid) if i < 0)
    each = {}
    for b in bodies.values():
        for q, i in zip(b.f, b.pid):
            if i >= 0: each[b.names[i] or "?"] = each.get(b.names[i] or "?", 0) + len(q) - 2
    if piece.TRIS and sum(tris.values()) > piece.TRIS: fix.append(f"{sum(tris.values())} triangles, and TRIS says {piece.TRIS}")
    if cut: note.append(f"{cut} points followed more than 4 bones: only the 4 strongest stay")
    if ASK.get("out"):
        for o in objs: o.data.materials[0] = real
        export(ASK["out"], arm, objs, made, toon)
        for o in objs: o.data.materials[0] = lit if o.name == "face" else here
    t2 = time.time(); bad = None
    if ASK.get("picture"):
        if ASK.get("clip") and ASK["clip"] not in made: raise Trouble(f"there is no clip {ASK['clip']}. There are: {', '.join(made) or 'none'}")
        try: sheet(*looks(piece, arm, objs, made, ASK.get("look") or "sheet", toon), ASK["picture"])
        except RuntimeError as e: bad = str(e)
    return {"ok": True, "style": style, "size": (zs.max(0) - zs.min(0)).round(3).tolist(), "triangles": tris, "line": line, "parts": sorted(each.items(), key=lambda x: -x[1]), "bones": len(arm.data.bones) if arm else 0, "clips": {n: motion.length(arm, n)[1] / motion.FPS for n in made}, "lack": lack, "looks": list(piece.LOOKS), "drawing": list(ims[0].size), "fix": fix, "notes": note, "no_picture": bad, "times": [round(x, 1) for x in (t1 - t0, t2 - t1, time.time() - t2)]}


if __name__ == "__main__":
    import traceback
    try: said = main()
    except Trouble as e: said = {"ok": False, "text": str(e)}
    except Exception as e:      # an error of the piece, with its line
        at = [f for f in traceback.extract_tb(e.__traceback__) if Path(f.filename).resolve() == Path(ASK["piece"]).resolve()]
        said = {"ok": False, "text": f"{Path(ASK['piece']).name}" + (f", line {at[-1].lineno}: {at[-1].line}\n" if at else f", line {e.lineno}: " if isinstance(e, SyntaxError) and e.lineno else ": ") + f"{type(e).__name__}: {e}" + ("" if at or isinstance(e, SyntaxError) else "\n" + traceback.format_exc()[-900:])}
    Path(ASK["said"]).write_text(json.dumps(said), encoding="utf-8")
