extends Node3D
## Depth-aware two-pass water volume (Pass 1: analytic blend_mul absorption at priority 125;
## Pass 2: volumetric scatter/shafts/caustics blend_add at priority 126) shared by up to eight
## transformed tanks (both legacy HallTank3D and player-built shell tanks).
## Preserves all transparent fish bodies/fins (priority 0..2) and glass (priority 4) with zero erasure.
var paint: ShaderMaterial
var paint_mul: ShaderMaterial
var quad: MeshInstance3D
var quad_mul: MeshInstance3D
var clock := 0.0
var frozen := false
var enabled := true
var count := 0
var tank_clocks: Dictionary = {}
const VOLUME_SHADER = preload("res://scripts/aquarium/TankWaterVolume.gdshader")
const VOLUME_MUL_SHADER = preload("res://scripts/aquarium/TankWaterVolumeMul.gdshader")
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
	apply_dry_parameters(paint)
	if paint_mul != null:
		apply_dry_parameters(paint_mul)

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

func _ready() -> void:
	paint_mul = ShaderMaterial.new()
	paint_mul.shader = VOLUME_MUL_SHADER
	paint_mul.render_priority = 125
	quad_mul = _make_screen_quad("TankWaterAbsorption", paint_mul)
	quad_mul.visible = false

	paint = ShaderMaterial.new()
	paint.shader = VOLUME_SHADER
	paint.set_shader_parameter("caustics_tex", CAUSTICS_RGB_TEX)
	paint.render_priority = 126
	quad = _make_screen_quad("TankWaterComposite", paint)

func _shell_water_config(data: Dictionary) -> Dictionary:
	return WaterProfile.from_shell_interior(data.get("interior", {}))

func _advance_tank_clock(key: String, dt: float, speed: float) -> float:
	if frozen:
		return clock
	var cur := float(tank_clocks.get(key, clock))
	cur += dt * clampf(speed, 0.2, 2.5)
	tank_clocks[key] = cur
	return cur

func sync(rows: Array, delta: float = 0.0) -> void:
	var dt := 0.0 if frozen else minf(delta, .05)
	if not frozen:
		clock += dt
	var xs := PackedVector4Array()
	var ys := PackedVector4Array()
	var zs := PackedVector4Array()
	var colors := PackedVector4Array()
	var optics := PackedVector4Array()
	var extras := PackedVector4Array()
	var deeps := PackedVector4Array()
	var shafts := PackedVector4Array()
	var extinctions := PackedVector4Array()
	var caustic_tints := PackedVector4Array()
	var tilts := PackedVector4Array()
	var clocks := PackedFloat32Array()
	var lighting_modes := PackedFloat32Array()
	var light_focuses := PackedVector4Array()
	count = 0
	var seen_keys := {}
	for row in rows:
		if count == 8:
			break
		var inv := Transform3D.IDENTITY
		var config: Dictionary = {}
		var scale_x := 1.0
		var shape_kind := 0.0
		var waterline := 2.775
		var clock_key := ""
		var light_focus := Vector4(0.0, 0.0, 1.0, 0.0)
		var light_gain := 1.0
		var light_tint := Color.WHITE
		var has_custom_tint := false
		if row.get("tank") != null:
			var raw_water: Dictionary = row.data.get("water", {})
			if not raw_water.get("enabled", true):
				continue
			var tank_node: Node3D = row.tank
			if not is_instance_valid(tank_node):
				continue
			inv = tank_node.global_transform.affine_inverse()
			config = raw_water
			scale_x = tank_node.global_basis.x.length()
			waterline = 2.775 * tank_node.global_basis.y.length()
			shape_kind = float(config.get("shape_kind", 0.0))
			clock_key = str(row.data.get("id", tank_node.get_instance_id()))
		elif row.get("data", {}).get("kind") == "shell":
			var shell_root: Node3D = row.get("node")
			if not is_instance_valid(shell_root) or not shell_root.is_visible_in_tree():
				continue
			var design: Dictionary = row.data.get("design", {})
			var kind_name: String = str(design.get("kind", ""))
			if kind_name not in ["rect", "ellipse"]:
				continue
			if not row.data.get("interior", {}).get("passage", {}).is_empty():
				continue
			config = _shell_water_config(row.data)
			if not config.get("enabled", true):
				continue
			var box := ShellDesign.bounds(design)
			waterline = ShellInterior.waterline(float(design.height))
			if box.size.x < 0.1 or box.size.z < 0.1 or waterline < 0.1:
				continue
			var center := box.get_center()
			var local_xform := Transform3D(
				Basis.from_scale(Vector3(box.size.x / 6.0, waterline / 2.775, box.size.z / 3.0)),
				Vector3(center.x, 0.0, center.z)
			)
			var world_xform := shell_root.global_transform * local_xform
			inv = world_xform.affine_inverse()
			scale_x = world_xform.basis.x.length()
			shape_kind = 1.0 if kind_name == "ellipse" else 0.0
			clock_key = str(row.data.get("id", shell_root.get_instance_id()))
			var interior_dict: Dictionary = row.data.get("interior", {})
			var custom_lights: Variant = interior_dict.get("lights", [])
			if custom_lights is Array and not custom_lights.is_empty():
				light_focus = ShellLightingRig.optical_focus(custom_lights)
			var illum := ShellLightingRig.effective_illumination(interior_dict)
			light_gain = float(illum.gain)
			has_custom_tint = bool(illum.has_custom) and light_gain > 0.02
			light_tint = illum.avg_color
		else:
			continue

		seen_keys[clock_key] = true
		var is_raw_exhibit := config.has("extinction") and config.extinction is Vector3
		var speed := float(config.get("current_speed", 1.0))
		clocks.append(_advance_tank_clock(clock_key, dt, speed))

		xs.append(Vector4(inv.basis.x.x, inv.basis.y.x, inv.basis.z.x, inv.origin.x))
		ys.append(Vector4(inv.basis.x.y, inv.basis.y.y, inv.basis.z.y, inv.origin.y))
		zs.append(Vector4(inv.basis.x.z, inv.basis.y.z, inv.basis.z.z, inv.origin.z))
		var tint := WaterProfile.as_color(config.get("tint", WaterProfile.DEFAULT.tint))
		colors.append(Vector4(tint.r, tint.g, tint.b, float(config.get("strength", WaterProfile.DEFAULT.strength))))
		optics.append(Vector4(
			float(config.get("visibility_m", WaterProfile.DEFAULT.visibility_m)),
			float(config.get("reflection", WaterProfile.DEFAULT.reflection)),
			float(config.get("ripple", WaterProfile.DEFAULT.ripple)),
			float(config.get("caustics", WaterProfile.DEFAULT.caustics)) * clampf(light_gain, 0.0, 2.4)
		))

		var wave_amp_m := 0.0
		if config.has("wave_amp_m"):
			wave_amp_m = float(config.wave_amp_m)
		elif is_raw_exhibit:
			wave_amp_m = float(config.get("wave_amp", 0.0))
		else:
			wave_amp_m = float(config.get("wave_amp", WaterProfile.DEFAULT.wave_amp)) * 0.12 * clampf(waterline / 3.0, 0.35, 1.0)
		var raw_shaft := float(config.get("shaft_strength", -1.0))
		var shaft_str := raw_shaft * clampf(light_gain, 0.0, 2.4) if raw_shaft >= 0.0 else -1.0
		extras.append(Vector4(scale_x, shape_kind, wave_amp_m, shaft_str))

		if config.has("deep_scatter"):
			var dc := WaterProfile.as_color(config.deep_scatter)
			deeps.append(Vector4(dc.r, dc.g, dc.b, float(config.get("vertical_decay", WaterProfile.DEFAULT.vertical_decay))))
		else:
			deeps.append(Vector4(0.0, 0.0, 0.0, -1.0))

		if config.has("shaft_color"):
			var sc := WaterProfile.as_color(config.shaft_color)
			if has_custom_tint:
				sc = sc.lerp(light_tint, 0.45)
			shafts.append(Vector4(sc.r, sc.g, sc.b, float(config.get("caustic_scale", WaterProfile.DEFAULT.caustic_scale))))
		else:
			shafts.append(Vector4.ZERO)

		var meniscus := float(config.get("meniscus_strength", 0.0))
		if is_raw_exhibit:
			var ext: Vector3 = config.extinction
			extinctions.append(Vector4(ext.x, ext.y, ext.z, meniscus))
		elif config.has("red_absorption") or config.has("blue_clarity"):
			var ext := WaterProfile.extinction_vector(float(config.get("red_absorption", WaterProfile.DEFAULT.red_absorption)), float(config.get("blue_clarity", WaterProfile.DEFAULT.blue_clarity)))
			extinctions.append(Vector4(ext.x, ext.y, ext.z, meniscus))
		else:
			extinctions.append(Vector4(0.0, 0.0, 0.0, meniscus))

		if config.has("caustic_color"):
			var cc := WaterProfile.as_color(config.caustic_color)
			if has_custom_tint:
				cc = cc.lerp(light_tint, 0.38)
			caustic_tints.append(Vector4(cc.r, cc.g, cc.b, float(config.get("shaft_decay", WaterProfile.DEFAULT.shaft_decay))))
		else:
			caustic_tints.append(Vector4.ZERO)

		var surf_glow := clampf(float(config.get("surface_glow", 1.0)) * clampf(0.015 + light_gain * 0.985, 0.015, 2.4), 0.015, 2.8)
		if config.has("light_tilt") and config.light_tilt is Vector3:
			var lt: Vector3 = config.light_tilt
			tilts.append(Vector4(lt.x, lt.y, lt.z, surf_glow))
		elif config.has("light_tilt_x") or config.has("light_tilt_z") or config.has("surface_glow"):
			tilts.append(Vector4(float(config.get("light_tilt_x", 0.24)), 1.0, float(config.get("light_tilt_z", 0.14)), surf_glow))
		else:
			tilts.append(Vector4.ZERO)
		lighting_modes.append(float(clampi(int(round(float(config.get("lighting_mode", 0)))), 0, 2)))
		light_focuses.append(light_focus)
		count += 1

	for k in tank_clocks.keys():
		if not seen_keys.has(k):
			tank_clocks.erase(k)

	while xs.size() < 8:
		xs.append(Vector4.ZERO)
		ys.append(Vector4.ZERO)
		zs.append(Vector4.ZERO)
		colors.append(Vector4.ZERO)
		optics.append(Vector4.ONE)
		extras.append(Vector4(1.0, 0.0, 0.0, -1.0))
		deeps.append(Vector4(0.0, 0.0, 0.0, -1.0))
		shafts.append(Vector4.ZERO)
		extinctions.append(Vector4.ZERO)
		caustic_tints.append(Vector4.ZERO)
		tilts.append(Vector4.ZERO)
		clocks.append(clock)
		lighting_modes.append(0.0)
		light_focuses.append(Vector4(0.0, 0.0, 1.0, 0.0))

	var active_count := count if enabled else 0
	for mat: ShaderMaterial in [paint, paint_mul]:
		if mat == null:
			continue
		mat.set_shader_parameter("water_count", active_count)
		mat.set_shader_parameter("water_x", xs)
		mat.set_shader_parameter("water_y", ys)
		mat.set_shader_parameter("water_z", zs)
		mat.set_shader_parameter("water_color", colors)
		mat.set_shader_parameter("water_optics", optics)
		mat.set_shader_parameter("water_extra", extras)
		mat.set_shader_parameter("water_extinction", extinctions)
		mat.set_shader_parameter("water_clock", clocks)
		mat.set_shader_parameter("water_has_clock", 1.0)
		mat.set_shader_parameter("clock", clock)

	paint.set_shader_parameter("water_deep", deeps)
	paint.set_shader_parameter("water_shaft", shafts)
	paint.set_shader_parameter("water_caustic_tint", caustic_tints)
	paint.set_shader_parameter("water_light_tilt", tilts)
	paint.set_shader_parameter("water_lighting_mode", lighting_modes)
	paint.set_shader_parameter("water_light_focus", light_focuses)

	var show_vol := enabled and count > 0
	quad.visible = show_vol
	if is_instance_valid(quad_mul):
		quad_mul.visible = show_vol and paint.shader == VOLUME_SHADER

func ray_length(tank: Node3D, origin: Vector3, direction: Vector3, hit_distance: float) -> float:
	# CPU counterpart used to verify the GPU on known world-space samples.
	var inv := tank.global_transform.affine_inverse()
	var p: Vector3 = inv * origin
	var d: Vector3 = inv.basis * direction
	var lo := Vector3(-3, 0, -1.5)
	var hi := Vector3(3, 2.775, 1.5)
	var enter := 0.0
	var leave := hit_distance
	for axis in 3:
		if absf(d[axis]) < .000001:
			if p[axis] < lo[axis] or p[axis] > hi[axis]:
				return 0.0
		else:
			var a: float = (lo[axis] - p[axis]) / d[axis]
			var b: float = (hi[axis] - p[axis]) / d[axis]
			enter = maxf(enter, minf(a, b))
			leave = minf(leave, maxf(a, b))
	if dry_route.is_empty():
		return maxf(0, leave - enter)
	return Passage.wet_length(dry_route, dry_path, origin, direction, Vector2(enter, leave))
