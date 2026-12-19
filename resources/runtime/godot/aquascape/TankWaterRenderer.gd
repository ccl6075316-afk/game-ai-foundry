extends Node3D
## Unified single-pass depth-aware per-tank 3D water volume renderer (priority 123, blend_mix:
## Beer-Lambert absorption, shadows, caustics, smooth in-scattering, and zero-dot silky god-rays).
## Uses unlimited Per-Tank 3D Volume Boxes (`cull_front` proxy meshes -> zero tank cap, zero empty-floor overdraw).
var paint: ShaderMaterial
var quad: MeshInstance3D
var clock := 0.0
var frozen := false
var enabled := true
var count := 0
var tank_clocks: Dictionary = {}
var _proxy_box_mesh: ArrayMesh
var _box_slots: Array[Dictionary] = []
var _empty_planes_24 := PackedVector4Array()
const BOX_VOLUME_SHADER = preload("res://scripts/aquarium/water_shaders/TankWaterVolumeBox.gdshader")
const CAUSTICS_RGB_TEX = preload("res://scripts/aquarium/water_textures/water_caustics_rgb.png")
const Passage = preload("res://scripts/aquarium/passage/PassageRoute.gd")
const ShellDesign = preload("res://scripts/aquarium/tank_design/ShellDesign.gd")
const ShellInterior = preload("res://scripts/aquarium/tank_design/ShellInterior.gd")
const ShellLightingRig = preload("res://scripts/aquarium/tank_design/ShellLightingRig.gd")
const WaterProfile = preload("res://scripts/aquarium/TankWaterProfile.gd")
var dry_route: Dictionary = {}
var dry_path := PackedVector3Array()

func set_dry_route(route: Dictionary, path: PackedVector3Array) -> void:
	dry_route = route.duplicate(true)
	dry_path = path.duplicate()
	if paint != null:
		apply_dry_parameters(paint)
	for slot in _box_slots:
		apply_dry_parameters(slot.add_mat)

func apply_dry_parameters(material: ShaderMaterial) -> void:
	var starts := PackedVector4Array()
	var ends := PackedVector4Array()
	for i in 48:
		starts.append(Vector4(dry_path[i].x, dry_path[i].y, dry_path[i].z, 0) if i < dry_path.size() - 1 else Vector4.ZERO)
		ends.append(Vector4(dry_path[i + 1].x, dry_path[i + 1].y, dry_path[i + 1].z, 0) if i < dry_path.size() - 1 else Vector4.ZERO)
	material.set_shader_parameter("dry_count", maxi(0, dry_path.size() - 1))
	material.set_shader_parameter("dry_a", starts)
	material.set_shader_parameter("dry_b", ends)
	if not dry_route.is_empty():
		material.set_shader_parameter("dry_profile", Vector4(dry_route.width, dry_route.height, 1 if dry_route.section == "arch" else 0, .35))

func _make_screen_quad(node_name: String, mat: ShaderMaterial) -> MeshInstance3D:
	var q := MeshInstance3D.new()
	q.name = node_name
	var mesh := QuadMesh.new()
	mesh.size = Vector2(2, 2)
	q.mesh = mesh
	q.extra_cull_margin = 16384
	q.ignore_occlusion_culling = true
	q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	q.material_override = mat
	add_child(q)
	return q

func _build_proxy_box_mesh() -> ArrayMesh:
	# Outward-facing CCW box spanning X:[-3.09,3.09], Y:[-0.10,3.50], Z:[-1.59,1.59] in local tank space.
	# Used with `cull_front` so back faces cover the tank cleanly from outside, grazing angles, AND inside!
	var bm := BoxMesh.new()
	bm.size = Vector3(6.18, 3.60, 3.18)
	var arrays := bm.get_mesh_arrays()
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	for i in verts.size():
		verts[i] += Vector3(0.0, 1.70, 0.0)
	arrays[Mesh.ARRAY_VERTEX] = verts
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return am

func _ensure_box_slot(idx: int) -> Dictionary:
	while _box_slots.size() <= idx:
		var slot_idx := _box_slots.size()
		var add_mat := ShaderMaterial.new()
		add_mat.shader = BOX_VOLUME_SHADER
		add_mat.set_shader_parameter("caustics_tex", CAUSTICS_RGB_TEX)
		add_mat.render_priority = 123
		apply_dry_parameters(add_mat)

		var add_mi := MeshInstance3D.new()
		add_mi.name = "WaterBox_%d" % slot_idx
		add_mi.mesh = _proxy_box_mesh
		add_mi.extra_cull_margin = 2.0
		add_mi.ignore_occlusion_culling = true
		add_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_mi.material_override = add_mat
		add_mi.visible = false
		add_child(add_mi)

		_box_slots.append({
			"add_mesh": add_mi,
			"add_mat": add_mat,
		})
	return _box_slots[idx]

func _ready() -> void:
	_empty_planes_24.resize(24)
	_proxy_box_mesh = _build_proxy_box_mesh()

	# Minimal quad host preserved for standalone SurveyWater override (reference_gallery/exhibits.gd)
	paint = ShaderMaterial.new()
	quad = _make_screen_quad("TankWaterComposite", paint)
	quad.visible = true

func _shell_water_config(data: Dictionary) -> Dictionary:
	return WaterProfile.from_shell_interior(data.get("interior", {}))

func _advance_tank_clock(key: String, dt: float, speed: float) -> float:
	if frozen:
		return float(tank_clocks.get(key, 0.0))
	var cur := float(tank_clocks.get(key, 0.0))
	cur += dt * clampf(speed, 0.2, 2.5)
	tank_clocks[key] = cur
	return cur

func sync(rows: Array, delta: float = 0.0) -> void:
	var dt := 0.0 if frozen else minf(delta, .05)
	if not frozen:
		clock += dt
	count = 0
	var seen_keys := {}
	for row in rows:
		var config: Dictionary = {}
		var shape_kind := 0.0
		var waterline := 2.775
		var clock_key := ""
		var light_focus := Vector4(0.0, 0.0, 1.0, 0.0)
		var light_gain := 1.0
		var light_tint := Color.WHITE
		var has_custom_tint := false
		var has_custom_lights := false
		var base_light_on := true
		var custom_packed: Dictionary = {}
		var corner_radii := Vector4.ZERO
		var shell_height := -1.0
		var synced_clock := -1.0
		var tank_occ: Dictionary = {}
		var sub_xforms: Array[Transform3D] = []
		var sub_shapes: Array[float] = []
		var sub_planes: Array = []
		var sub_offsets: Array[Vector2] = []
		if row.get("tank") != null:
			var raw_water: Dictionary = row.data.get("water", {})
			if not raw_water.get("enabled", true):
				continue
			var tank_node: Node3D = row.tank
			if not is_instance_valid(tank_node):
				continue
			config = raw_water
			waterline = 2.775 * tank_node.global_basis.y.length()
			shape_kind = float(config.get("shape_kind", 0.0))
			clock_key = str(row.data.get("id", tank_node.get_instance_id()))
			sub_xforms.append(tank_node.global_transform)
			sub_shapes.append(shape_kind)
			sub_planes.append([])
			sub_offsets.append(Vector2.ZERO)
		elif row.get("data", {}).get("kind") == "shell":
			var shell_root: Node3D = row.get("node")
			if not is_instance_valid(shell_root) or not shell_root.is_visible_in_tree():
				continue
			var design: Dictionary = row.data.get("design", {})
			var kind_name: String = str(design.get("kind", ""))
			if kind_name not in ["rect", "ellipse", "custom"]:
				continue
			if not row.data.get("interior", {}).get("passage", {}).is_empty():
				continue
			config = _shell_water_config(row.data)
			if not config.get("enabled", true):
				continue
			var box := ShellDesign.bounds(design)
			shell_height = float(design.height)
			waterline = ShellInterior.effective_waterline(shell_height, row.data.get("interior", {}))
			if box.size.x < 0.1 or box.size.z < 0.1 or waterline < 0.1:
				continue
			var contents_node: Node = shell_root.get_node_or_null("Shell/Contents")
			if contents_node != null:
				if "water_clock" in contents_node:
					synced_clock = float(contents_node.water_clock)
				if contents_node.has_method("get_water_occluders"):
					tank_occ = contents_node.get_water_occluders()
			shape_kind = 1.0 if kind_name == "ellipse" else 0.0
			if kind_name == "rect":
				var rr: Variant = design.get("radii", [0.0, 0.0, 0.0, 0.0])
				if rr is Array and rr.size() == 4:
					corner_radii = Vector4(float(rr[0]), float(rr[1]), float(rr[2]), float(rr[3]))
			if kind_name == "custom":
				var contour := ShellDesign.contour(design)
				var rects := _decompose_rectilinear_slabs(contour)
				if not rects.is_empty():
					for r2: Rect2 in rects:
						var rc := r2.get_center()
						sub_xforms.append(shell_root.global_transform * Transform3D(
							Basis.from_scale(Vector3(r2.size.x / 6.0, waterline / 2.775, r2.size.y / 3.0)),
							Vector3(rc.x, 0.0, rc.y)
						))
						sub_shapes.append(0.0)
						sub_planes.append([])
						sub_offsets.append(rc)
				else:
					var convex_parts := Geometry2D.decompose_polygon_in_convex(contour)
					if convex_parts.is_empty() and contour.size() >= 3:
						convex_parts = [contour]
					for part: PackedVector2Array in convex_parts:
						var built_piece := _build_convex_poly_piece(part, shell_root.global_transform, waterline)
						if not built_piece.is_empty():
							sub_xforms.append(built_piece.xform)
							sub_shapes.append(2.0)
							sub_planes.append(built_piece.planes)
							sub_offsets.append(built_piece.center_xz)
					if sub_xforms.is_empty():
						var center := box.get_center()
						sub_xforms.append(shell_root.global_transform * Transform3D(
							Basis.from_scale(Vector3(box.size.x / 6.0, waterline / 2.775, box.size.z / 3.0)),
							Vector3(center.x, 0.0, center.z)
						))
						sub_shapes.append(0.0)
						sub_planes.append([])
						sub_offsets.append(Vector2(center.x, center.z))
			else:
				var center := box.get_center()
				sub_xforms.append(shell_root.global_transform * Transform3D(
					Basis.from_scale(Vector3(box.size.x / 6.0, waterline / 2.775, box.size.z / 3.0)),
					Vector3(center.x, 0.0, center.z)
				))
				sub_shapes.append(shape_kind)
				sub_planes.append([])
				sub_offsets.append(Vector2(center.x, center.z))
			clock_key = str(row.data.get("id", shell_root.get_instance_id()))
			var interior_dict: Dictionary = row.data.get("interior", {})
			base_light_on = ShellLightingRig.base_light_enabled(interior_dict)
			has_custom_lights = true
			var resolved_lights := ShellLightingRig.resolved_lights(interior_dict)
			var is_hdr := RenderingServer.get_current_rendering_method() != "gl_compatibility"
			if not resolved_lights.is_empty():
				light_focus = ShellLightingRig.optical_focus(resolved_lights)
			custom_packed = ShellLightingRig.pack_custom_lights(interior_dict, Rect2(box.position.x, box.position.z, box.size.x, box.size.z), shell_height, is_hdr)
			var illum := ShellLightingRig.effective_illumination(interior_dict)
			light_gain = float(illum.gain)
			has_custom_tint = light_gain > 0.02
			light_tint = illum.avg_color
		else:
			continue

		seen_keys[clock_key] = true
		var is_raw_exhibit := config.has("extinction") and config.extinction is Vector3
		var speed := float(config.get("current_speed", 1.0))
		var tank_clock := synced_clock if synced_clock >= 0.0 else _advance_tank_clock(clock_key, dt, speed)
		var edge_caustics := clampf(float(config.get("edge_caustics", WaterProfile.DEFAULT.edge_caustics)), 0.0, 1.0)

		var tint := WaterProfile.as_color(config.get("tint", WaterProfile.DEFAULT.tint))
		var scatter_tint := tint
		var norm_lt := Color.WHITE
		if has_custom_tint:
			var lmax := maxf(maxf(light_tint.r, maxf(light_tint.g, light_tint.b)), 0.08)
			norm_lt = Color(
				clampf(light_tint.r / lmax, 0.08, 1.0),
				clampf(light_tint.g / lmax, 0.08, 1.0),
				clampf(light_tint.b / lmax, 0.08, 1.0)
			)
			# Physical radiative transfer: scattered water radiance = water albedo * incident lamp spectrum!
			# White lamps preserve pure water hue; marine cobalt lamps shift seawater to pure royal cobalt automatically.
			scatter_tint = tint.lerp(Color(tint.r * norm_lt.r, tint.g * norm_lt.g, tint.b * norm_lt.b), 0.65)
		var col_v := Vector4(scatter_tint.r, scatter_tint.g, scatter_tint.b, float(config.get("strength", WaterProfile.DEFAULT.strength)))
		var opt_v := Vector4(
			float(config.get("visibility_m", WaterProfile.DEFAULT.visibility_m)),
			float(config.get("reflection", WaterProfile.DEFAULT.reflection)),
			float(config.get("ripple", WaterProfile.DEFAULT.ripple)),
			float(config.get("caustics", WaterProfile.DEFAULT.caustics)) * clampf(light_gain, 0.0, 2.4)
		)
		var wave_amp_m := 0.0
		if config.has("wave_amp_m"):
			wave_amp_m = float(config.wave_amp_m)
		elif is_raw_exhibit:
			wave_amp_m = float(config.get("wave_amp", 0.0))
		else:
			wave_amp_m = WaterProfile.wave_amp_meters(config, waterline, shell_height)
		var raw_shaft := float(config.get("shaft_strength", -1.0))
		var shaft_str := raw_shaft * clampf(light_gain, 0.0, 2.4) if raw_shaft >= 0.0 else -1.0

		var deep_v := Vector4(0.0, 0.0, 0.0, -1.0)
		if config.has("deep_scatter"):
			var dc := WaterProfile.as_color(config.deep_scatter)
			if has_custom_tint:
				dc = dc.lerp(Color(dc.r * norm_lt.r, dc.g * norm_lt.g, dc.b * norm_lt.b), 0.55)
			deep_v = Vector4(dc.r, dc.g, dc.b, float(config.get("vertical_decay", WaterProfile.DEFAULT.vertical_decay)))

		var shaft_v := Vector4.ZERO
		if config.has("shaft_color"):
			var sc := WaterProfile.as_color(config.shaft_color)
			if has_custom_tint:
				sc = sc.lerp(light_tint, 0.45)
			shaft_v = Vector4(sc.r, sc.g, sc.b, float(config.get("caustic_scale", WaterProfile.DEFAULT.caustic_scale)))

		var meniscus := float(config.get("meniscus_strength", 0.0))
		var ext_v := Vector4(0.0, 0.0, 0.0, meniscus)
		if is_raw_exhibit:
			var ext: Vector3 = config.extinction
			ext_v = Vector4(ext.x, ext.y, ext.z, meniscus)
		elif config.has("red_absorption") or config.has("blue_clarity") or config.has("tint"):
			var ext := WaterProfile.extinction_vector(
				float(config.get("red_absorption", WaterProfile.DEFAULT.red_absorption)),
				float(config.get("blue_clarity", WaterProfile.DEFAULT.blue_clarity)),
				tint
			)
			ext_v = Vector4(ext.x, ext.y, ext.z, meniscus)

		var caustic_v := Vector4.ZERO
		if config.has("caustic_color"):
			var cc := WaterProfile.as_color(config.caustic_color)
			if has_custom_tint:
				cc = cc.lerp(light_tint, 0.38)
			caustic_v = Vector4(cc.r, cc.g, cc.b, float(config.get("shaft_decay", WaterProfile.DEFAULT.shaft_decay)))

		# When real per-light custom rig is active, scale volumetric water multiple-scattering brightness
		# monotonically with the tank's real independent lights (0.0 when lights are off + base_light OFF),
		# so deep ocean basins glow luminous blue without having to overexpose bottom sand!
		var glow_floor := 0.05 if base_light_on else 0.0
		var raw_floor := 0.015 if base_light_on else 0.0
		var surf_glow_mul := lerpf(glow_floor, 0.98, clampf(light_gain * 0.82, 0.0, 1.0)) if has_custom_lights else clampf(raw_floor + light_gain * (1.0 - raw_floor), raw_floor, 2.4)
		var surf_glow := clampf(float(config.get("surface_glow", 1.0)) * surf_glow_mul, 0.0 if not base_light_on else 0.015, 2.8)
		var tilt_v := Vector4(float(config.get("light_tilt_x", 0.24)), 1.0, float(config.get("light_tilt_z", 0.14)), surf_glow)
		if config.has("light_tilt") and config.light_tilt is Vector3:
			var lt: Vector3 = config.light_tilt
			tilt_v = Vector4(lt.x, lt.y, lt.z, surf_glow)
		var default_fog := float(config.get("strength", WaterProfile.DEFAULT.strength)) if is_raw_exhibit else float(WaterProfile.DEFAULT.scatter_fog)
		var fog_f := clampf(float(config.get("scatter_fog", default_fog)), 0.0, 1.0)
		var glass_refr_f := clampf(float(config.get("glass_refraction", WaterProfile.DEFAULT.glass_refraction)), 0.0, 1.0)
		var contact_v := Vector4(0.0, edge_caustics, 0.0, glass_refr_f)

		for sub_idx in sub_xforms.size():
			var world_xform: Transform3D = sub_xforms[sub_idx]
			var slot_shape: float = sub_shapes[sub_idx]
			var slot_planes: Array = sub_planes[sub_idx]
			var slab_off: Vector2 = sub_offsets[sub_idx]
			var inv := world_xform.affine_inverse()
			var wx := Vector4(inv.basis.x.x, inv.basis.y.x, inv.basis.z.x, inv.origin.x)
			var wy := Vector4(inv.basis.x.y, inv.basis.y.y, inv.basis.z.y, inv.origin.y)
			var wz := Vector4(inv.basis.x.z, inv.basis.y.z, inv.basis.z.z, inv.origin.z)

			var slot := _ensure_box_slot(count)
			var add_mi: MeshInstance3D = slot.add_mesh
			var add_mat: ShaderMaterial = slot.add_mat
			add_mi.global_transform = world_xform
			add_mi.visible = enabled

			var plane_cnt := 0
			var box_planes := _empty_planes_24
			if slot_shape > 1.5 and not slot_planes.is_empty():
				plane_cnt = mini(slot_planes.size(), 24)
				box_planes = PackedVector4Array()
				box_planes.resize(24)
				for pk in plane_cnt:
					box_planes[pk] = slot_planes[pk]
			elif slot_shape > 1.5:
				slot_shape = 0.0
			var extra_v := Vector4(0.0, slot_shape, wave_amp_m, shaft_str)

			add_mat.set_shader_parameter("water_x", wx)
			add_mat.set_shader_parameter("water_y", wy)
			add_mat.set_shader_parameter("water_z", wz)
			add_mat.set_shader_parameter("water_color", col_v)
			add_mat.set_shader_parameter("water_optics", opt_v)
			add_mat.set_shader_parameter("water_extra", extra_v)
			add_mat.set_shader_parameter("water_extinction", ext_v)
			add_mat.set_shader_parameter("water_contact", contact_v)
			add_mat.set_shader_parameter("water_shaft", shaft_v)
			add_mat.set_shader_parameter("water_light_tilt", tilt_v)
			add_mat.set_shader_parameter("water_radii", corner_radii)
			add_mat.set_shader_parameter("poly_plane_count", plane_cnt)
			add_mat.set_shader_parameter("poly_planes", box_planes)
			add_mat.set_shader_parameter("tank_clock", tank_clock)
			add_mat.set_shader_parameter("water_scatter_fog", fog_f)

			add_mat.set_shader_parameter("water_deep", deep_v)
			add_mat.set_shader_parameter("water_caustic_tint", caustic_v)
			add_mat.set_shader_parameter("water_light_focus", light_focus)

			# Real 3D per-light custom rig (shifted into slab-local meters matching pos_m!)
			var cl_cnt := int(custom_packed.get("count", 0)) if has_custom_lights else 0
			add_mat.set_shader_parameter("custom_light_count", cl_cnt)
			if cl_cnt > 0:
				var raw_lp: PackedVector4Array = custom_packed.pos
				if slab_off.length_squared() > 1e-6:
					var shifted_lp := PackedVector4Array()
					shifted_lp.resize(6)
					for li in 6:
						var lp4 := raw_lp[li]
						shifted_lp[li] = Vector4(lp4.x - slab_off.x, lp4.y, lp4.z - slab_off.y, lp4.w)
					add_mat.set_shader_parameter("custom_light_pos", shifted_lp)
				else:
					add_mat.set_shader_parameter("custom_light_pos", raw_lp)
				add_mat.set_shader_parameter("custom_light_dir", custom_packed.dir)
				add_mat.set_shader_parameter("custom_light_col", custom_packed.col)
				add_mat.set_shader_parameter("custom_light_cone", custom_packed.cone)

			# Upload real-time 3D shadow occluders (up to 32: solid props + live swimming fish)
			var occ_n := mini(int(tank_occ.get("count", 0)), 32)
			if occ_n > 0:
				var raw_cy: PackedVector4Array = tank_occ.centers_yaw
				var raw_hs: PackedVector4Array = tank_occ.half_soft
				var upload_cy := raw_cy
				if slab_off.length_squared() > 1e-6:
					upload_cy = PackedVector4Array()
					upload_cy.resize(32)
					for oi in occ_n:
						var c4 := raw_cy[oi]
						upload_cy[oi] = Vector4(c4.x - slab_off.x, c4.y, c4.z - slab_off.y, c4.w)
				add_mat.set_shader_parameter("occ_cy", upload_cy)
				add_mat.set_shader_parameter("occ_hs", raw_hs)
				add_mat.set_shader_parameter("occ_count", occ_n)
			else:
				add_mat.set_shader_parameter("occ_count", 0)
			count += 1

	for k in tank_clocks.keys():
		if not seen_keys.has(k):
			tank_clocks.erase(k)

	for i in range(count, _box_slots.size()):
		_box_slots[i].add_mesh.visible = false
	if is_instance_valid(quad):
		quad.visible = false

func _build_convex_poly_piece(raw_part: PackedVector2Array, shell_xform: Transform3D, waterline: float) -> Dictionary:
	if raw_part.size() < 3:
		return {}
	var pts := raw_part.duplicate()
	if Geometry2D.is_polygon_clockwise(pts):
		pts.reverse()
	if pts.size() > 24:
		var reduced := PackedVector2Array()
		var n_src := pts.size()
		for k in 24:
			reduced.append(pts[int(floor(float(k) * float(n_src) / 24.0)) % n_src])
		pts = reduced
	var pb := Rect2(pts[0], Vector2.ZERO)
	for v in pts:
		pb = pb.expand(v)
	if pb.size.x < 0.04 or pb.size.y < 0.04:
		return {}
	var pc := pb.get_center()
	var sx := pb.size.x / 6.0
	var sz := pb.size.y / 3.0
	var lpts: Array[Vector2] = []
	var lc := Vector2.ZERO
	for v in pts:
		var lv := Vector2((v.x - pc.x) / sx, (v.y - pc.y) / sz)
		lpts.append(lv)
		lc += lv
	lc /= float(lpts.size())
	var planes: Array[Vector4] = []
	var n := lpts.size()
	for i in n:
		var a := lpts[i]
		var b := lpts[(i + 1) % n]
		var e := b - a
		if e.length_squared() < 1e-8:
			continue
		var nrm := Vector2(e.y, -e.x).normalized()
		if nrm.dot(lc - a) > 0.0:
			nrm = -nrm
		planes.append(Vector4(nrm.x, nrm.y, nrm.dot(a), 0.0))
	if planes.size() < 3:
		return {}
	var piece_xform := shell_xform * Transform3D(
		Basis.from_scale(Vector3(sx, waterline / 2.775, sz)),
		Vector3(pc.x, 0.0, pc.y)
	)
	return {"xform": piece_xform, "planes": planes, "center_xz": pc}


func _decompose_rectilinear_slabs(contour: PackedVector2Array) -> Array[Rect2]:
	# Exact non-overlapping rectangular decomposition for rectilinear custom polygons (e.g., L/T/U tanks).
	var out: Array[Rect2] = []
	var n := contour.size()
	if n < 4:
		return out
	for i in n:
		var a := contour[i]
		var b := contour[(i + 1) % n]
		if absf(a.x - b.x) > 0.015 and absf(a.y - b.y) > 0.015:
			return out
	var ys: Array[float] = []
	for p in contour:
		var found := false
		for yv in ys:
			if absf(yv - p.y) < 0.01:
				found = true
				break
		if not found:
			ys.append(p.y)
	ys.sort()
	for yi in ys.size() - 1:
		var y0 := ys[yi]
		var y1 := ys[yi + 1]
		if y1 - y0 < 0.02:
			continue
		var ym := (y0 + y1) * 0.5
		var xs_hit: Array[float] = []
		for i in n:
			var a := contour[i]
			var b := contour[(i + 1) % n]
			if absf(a.x - b.x) <= 0.015:
				var lo := minf(a.y, b.y)
				var hi := maxf(a.y, b.y)
				if ym > lo and ym < hi:
					xs_hit.append((a.x + b.x) * 0.5)
		xs_hit.sort()
		var k := 0
		while k + 1 < xs_hit.size():
			var x0 := xs_hit[k]
			var x1 := xs_hit[k + 1]
			if x1 - x0 >= 0.05:
				out.append(Rect2(Vector2(x0, y0), Vector2(x1 - x0, y1 - y0)))
			k += 2
	return out
