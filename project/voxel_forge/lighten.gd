extends RefCounted
## Joins the faces of a mesh made of cubes: neighbouring flat rectangles that look the same become one.
## The work is done by a small native program (native/lighten, in Rust), so it is an offline step: bake the result, do not call it from a running game.
##   var got := Lighten.mesh(m)        # [lighter mesh, triangles before, triangles after, what the program said]
##   Lighten.node(n, 50.0, .08)        # every mesh below n. 50 degrees: round shapes, whose faces lean a little each; the light then turns from corner to corner.
##                                     # .08: the drawing of two neighbours may be that far, in cubes, from continuing exactly
const F := 14      # floats per corner: place, normal, colour, uv, uv2

## Where the program is: set it here, or in VOXEL_FORGE_LIGHTEN. The studio sets it by itself
static var bin := ""
static func program() -> String:
	for p: String in [bin, OS.get_environment("VOXEL_FORGE_LIGHTEN")]: if p and FileAccess.file_exists(p): return p
	return ""

## A surface as the program reads it. Empty if it is not a plain list of triangles with normals
static func pack(ar: Array) -> PackedByteArray:
	if ar[Mesh.ARRAY_INDEX] != null or ar[Mesh.ARRAY_VERTEX] == null or ar[Mesh.ARRAY_NORMAL] == null: return PackedByteArray()
	var v: PackedVector3Array = ar[Mesh.ARRAY_VERTEX]
	var n: PackedVector3Array = ar[Mesh.ARRAY_NORMAL]
	var c: PackedColorArray = ar[Mesh.ARRAY_COLOR] if ar[Mesh.ARRAY_COLOR] != null else PackedColorArray()
	var uv: PackedVector2Array = ar[Mesh.ARRAY_TEX_UV] if ar[Mesh.ARRAY_TEX_UV] != null else PackedVector2Array()
	var uv2: PackedVector2Array = ar[Mesh.ARRAY_TEX_UV2] if ar[Mesh.ARRAY_TEX_UV2] != null else PackedVector2Array()
	var f := PackedFloat32Array()
	f.resize(v.size() * F)
	for i in v.size():
		var o := i * F
		f[o] = v[i].x; f[o + 1] = v[i].y; f[o + 2] = v[i].z
		f[o + 3] = n[i].x; f[o + 4] = n[i].y; f[o + 5] = n[i].z
		if c: f[o + 6] = c[i].r; f[o + 7] = c[i].g; f[o + 8] = c[i].b; f[o + 9] = c[i].a
		if uv: f[o + 10] = uv[i].x; f[o + 11] = uv[i].y
		if uv2: f[o + 12] = uv2[i].x; f[o + 13] = uv2[i].y
	var out := PackedByteArray()
	out.resize(4)
	out.encode_u32(0, v.size() / 3)
	out.append_array(f.to_byte_array())
	return out
## And back. `like`, the surface it came from: what it did not have is not invented
static func unpack(b: PackedByteArray, like: Array) -> Array:
	var f := b.slice(4).to_float32_array()
	var many := f.size() / F
	var v := PackedVector3Array(); v.resize(many)
	var n := PackedVector3Array(); n.resize(many)
	var c := PackedColorArray(); c.resize(many)
	var uv := PackedVector2Array(); uv.resize(many)
	var uv2 := PackedVector2Array(); uv2.resize(many)
	for i in many:
		var o := i * F
		v[i] = Vector3(f[o], f[o + 1], f[o + 2])
		n[i] = Vector3(f[o + 3], f[o + 4], f[o + 5])
		c[i] = Color(f[o + 6], f[o + 7], f[o + 8], f[o + 9])
		uv[i] = Vector2(f[o + 10], f[o + 11])
		uv2[i] = Vector2(f[o + 12], f[o + 13])
	var ar := []
	ar.resize(Mesh.ARRAY_MAX)
	ar[Mesh.ARRAY_VERTEX] = v
	ar[Mesh.ARRAY_NORMAL] = n
	if like[Mesh.ARRAY_COLOR] != null: ar[Mesh.ARRAY_COLOR] = c
	if like[Mesh.ARRAY_TEX_UV] != null: ar[Mesh.ARRAY_TEX_UV] = uv
	if like[Mesh.ARRAY_TEX_UV2] != null: ar[Mesh.ARRAY_TEX_UV2] = uv2
	if like[Mesh.ARRAY_TANGENT] != null and like[Mesh.ARRAY_TEX_UV] != null:      # without them, a normal map shades wrong
		var t := SurfaceTool.new()
		t.create_from_arrays(ar)
		t.generate_tangents()
		ar = t.commit_to_arrays()
	return ar
## [lighter mesh, triangles before, triangles after, what was said]. The same mesh comes back if the program is missing or a surface is not of cubes
static func mesh(m: Mesh, smooth := 0.0, uv := 0.0) -> Array:
	var exe := program()
	var before := 0
	var after := 0
	var said := []
	var out := ArrayMesh.new()
	if exe.is_empty(): return [m, 0, 0, ["The program is not built: cargo build --release in native/lighten"]]
	var dir := OS.get_cache_dir().path_join("voxel-forge-lighten-%d" % OS.get_process_id())
	DirAccess.make_dir_recursive_absolute(dir)
	for i in m.get_surface_count():
		var ar := m.surface_get_arrays(i)
		var tris: int = (ar[Mesh.ARRAY_INDEX].size() if ar[Mesh.ARRAY_INDEX] != null else (ar[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()) / 3
		before += tris
		var data := pack(ar)
		var now := ar
		# what the program does not carry would be lost. The tangents are made again from the uv
		var more := [Mesh.ARRAY_BONES, Mesh.ARRAY_CUSTOM0, Mesh.ARRAY_CUSTOM1, Mesh.ARRAY_CUSTOM2, Mesh.ARRAY_CUSTOM3].any(func(k: int) -> bool: return ar[k] != null)
		if data and not more:
			var a := dir.path_join("in.bin")
			var b := dir.path_join("out.bin")
			var f := FileAccess.open(a, FileAccess.WRITE)
			f.store_buffer(data)
			f.close()
			var got := []
			if OS.execute(exe, [a, b, "--smooth", str(smooth), "--uv", str(uv)], got, true) == 0 and FileAccess.file_exists(b):
				var less := unpack(FileAccess.get_file_as_bytes(b), ar)
				if (less[Mesh.ARRAY_VERTEX] as PackedVector3Array).size() / 3 < tris: now = less      # nothing to gain: it stays exactly as it was
				said.append("".join(got).strip_edges())
				DirAccess.remove_absolute(b)
			else: said.append("surface %d: the program failed: %s" % [i, "".join(got).strip_edges()])
			DirAccess.remove_absolute(a)
		else: said.append("surface %d: left as it is (indexed, skinned, with data of its own or without normals)" % i)
		after += (now[Mesh.ARRAY_INDEX].size() if now[Mesh.ARRAY_INDEX] != null else (now[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()) / 3
		out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, now)
		out.surface_set_material(i, m.surface_get_material(i))
	DirAccess.remove_absolute(dir)
	return [out, before, after, said]
## Every mesh below n, in place. Equal meshes are done once. Returns [triangles before, after, what was said]
static func node(n: Node, smooth := 0.0, uv := 0.0) -> Array:
	var done := {}
	var before := 0
	var after := 0
	var said := []
	var all: Array = n.find_children("*", "MeshInstance3D", true, false)
	if n is MeshInstance3D: all.append(n)
	for o: MeshInstance3D in all:
		if o.mesh == null: continue
		if not done.has(o.mesh):
			done[o.mesh] = mesh(o.mesh, smooth, uv)
			said.append_array(done[o.mesh][3])
		var got: Array = done[o.mesh]
		var tops := []
		for i in o.mesh.get_surface_count(): tops.append(o.get_surface_override_material(i))
		o.mesh = got[0]
		for i in tops.size(): if tops[i]: o.set_surface_override_material(i, tops[i])
		before += got[1]
		after += got[2]
	return [before, after, said]
