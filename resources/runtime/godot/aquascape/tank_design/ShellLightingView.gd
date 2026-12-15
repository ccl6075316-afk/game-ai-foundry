extends Node3D
## Dedicated per-tank lighting controller child of ShellContentsView.
## Owns: default skylight array (modes 0/1/2), customizable 0..6 Unity-style lamps,
## edit-mode 3D lamp gizmos & 360-degree aim-line handles, gallery spill light,
## and 6-light shader rig packing for underwater Mie bubble scattering.

const WaterProfile := preload("../TankWaterProfile.gd")
const LightingRig := preload("ShellLightingRig.gd")

var light_layer := 1
var editing := false
var selected_light_index := -1
var show_light_gizmos := false

var lamp := OmniLight3D.new()
var sun_spot := SpotLight3D.new()
var sun_spot_left := SpotLight3D.new()
var sun_spot_right := SpotLight3D.new()
var spill_light := OmniLight3D.new()
var spill_base_energy := 0.0

var custom_lights_root := Node3D.new()
var custom_light_entries: Array[Dictionary] = []

func setup(layer_mask: int) -> void:
	name = "ShellLightingView"
	light_layer = layer_mask

	lamp.light_cull_mask = light_layer
	add_child(lamp)

	sun_spot.name = "AquariumSkylight"
	sun_spot.light_cull_mask = light_layer
	sun_spot.spot_angle = 68.0
	sun_spot.spot_angle_attenuation = 0.58
	sun_spot.spot_attenuation = 0.65
	sun_spot.shadow_enabled = true
	sun_spot.shadow_blur = 3.4
	sun_spot.shadow_bias = 0.08
	sun_spot.shadow_normal_bias = 1.2
	sun_spot.shadow_opacity = 0.64
	sun_spot.rotation_degrees = Vector3(-82.0, -14.0, 0.0)
	add_child(sun_spot)

	for wing_pair in [[sun_spot_left, "AquariumSkylightLeft"], [sun_spot_right, "AquariumSkylightRight"]]:
		var wing: SpotLight3D = wing_pair[0]
		wing.name = wing_pair[1]
		wing.light_cull_mask = light_layer
		wing.spot_angle = 72.0
		wing.spot_angle_attenuation = 0.45
		wing.spot_attenuation = 0.52
		wing.shadow_enabled = false
		wing.rotation_degrees = Vector3(-86.0, 0.0, 0.0)
		wing.visible = false
		add_child(wing)

	spill_light.name = "ShellGallerySpill"
	spill_light.light_cull_mask = 1
	spill_light.omni_attenuation = 1.35
	spill_light.light_specular = 0.04
	spill_light.shadow_enabled = false
	spill_light.visible = false
	add_child(spill_light)

	custom_lights_root.name = "CustomTankLights"
	add_child(custom_lights_root)

func set_selected_light(index: int, show_gizmos: bool = true) -> void:
	selected_light_index = index
	show_light_gizmos = show_gizmos and editing
	_update_gizmo_highlights()

func _update_gizmo_highlights() -> void:
	var vis := editing and show_light_gizmos
	for i in custom_light_entries.size():
		var e: Dictionary = custom_light_entries[i]
		var is_sel := (i == selected_light_index)
		if e.has("ring") and is_instance_valid(e.ring):
			e.ring.visible = vis and is_sel
		if e.has("aim_group") and is_instance_valid(e.aim_group):
			e.aim_group.visible = vis and is_sel
		if e.has("gizmo") and is_instance_valid(e.gizmo):
			e.gizmo.visible = vis
			e.gizmo.scale = Vector3.ONE * (1.24 if is_sel else 1.0)

func _clear_custom_lights() -> void:
	for e in custom_light_entries:
		if e.has("holder") and is_instance_valid(e.holder):
			e.holder.queue_free()
	custom_light_entries.clear()

func _make_custom_light_entry(kind: String) -> Dictionary:
	var holder := Node3D.new()
	custom_lights_root.add_child(holder)

	var light_node: Light3D
	if kind == "point":
		var ol := OmniLight3D.new()
		ol.omni_attenuation = 0.62
		ol.shadow_enabled = false
		light_node = ol
	elif kind == "directional":
		var dl := DirectionalLight3D.new()
		dl.shadow_blur = 2.8
		dl.shadow_bias = 0.06
		dl.shadow_normal_bias = 1.1
		dl.shadow_opacity = 0.60
		light_node = dl
	else:
		var sl := SpotLight3D.new()
		sl.shadow_blur = 3.2
		sl.shadow_bias = 0.08
		sl.shadow_normal_bias = 1.2
		sl.shadow_opacity = 0.64
		light_node = sl
	light_node.light_cull_mask = light_layer
	holder.add_child(light_node)

	var gizmo := Node3D.new()
	gizmo.visible = editing
	holder.add_child(gizmo)

	var bulb := MeshInstance3D.new()
	if kind == "area":
		var panel := BoxMesh.new()
		panel.size = Vector3(0.55, 0.08, 0.36)
		bulb.mesh = panel
	else:
		var sph := SphereMesh.new()
		sph.radius = 0.20 if kind == "directional" else 0.16
		sph.height = sph.radius * 2.0
		sph.radial_segments = 14
		sph.rings = 8
		bulb.mesh = sph
	var bulb_mat := StandardMaterial3D.new()
	bulb_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bulb_mat.albedo_color = Color("#dff6ff")
	bulb.material_override = bulb_mat
	bulb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	gizmo.add_child(bulb)

	var ring := MeshInstance3D.new()
	var torus := TorusMesh.new()
	torus.inner_radius = 0.26
	torus.outer_radius = 0.32
	torus.rings = 16
	torus.ring_segments = 8
	ring.mesh = torus
	var ring_mat := StandardMaterial3D.new()
	ring_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	ring_mat.albedo_color = Color("#3cf2e6")
	ring.material_override = ring_mat
	ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	ring.visible = false
	gizmo.add_child(ring)

	var stem: MeshInstance3D = null
	var aim_group: Node3D = null
	var aim_line: MeshInstance3D = null
	var aim_handle: MeshInstance3D = null
	if kind != "point":
		stem = MeshInstance3D.new()
		var cyl := CylinderMesh.new()
		cyl.top_radius = 0.03 if kind != "directional" else 0.05
		cyl.bottom_radius = 0.14 if kind != "directional" else 0.05
		cyl.height = 0.78 if kind != "directional" else 0.95
		cyl.radial_segments = 10
		stem.mesh = cyl
		stem.rotation_degrees.x = 90.0
		stem.position = Vector3(0.0, 0.0, -0.45)
		var stem_mat := StandardMaterial3D.new()
		stem_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		stem_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		stem_mat.albedo_color = Color(0.82, 0.96, 1.0, 0.42)
		stem.material_override = stem_mat
		stem.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		gizmo.add_child(stem)

		aim_group = Node3D.new()
		aim_group.visible = false
		holder.add_child(aim_group)

		aim_line = MeshInstance3D.new()
		var line_cyl := CylinderMesh.new()
		line_cyl.top_radius = 0.022
		line_cyl.bottom_radius = 0.022
		line_cyl.height = 1.0
		line_cyl.radial_segments = 8
		aim_line.mesh = line_cyl
		aim_line.rotation_degrees.x = 90.0
		var line_mat := StandardMaterial3D.new()
		line_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		line_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		line_mat.albedo_color = Color(0.45, 0.96, 1.0, 0.88)
		aim_line.material_override = line_mat
		aim_line.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		aim_group.add_child(aim_line)

		aim_handle = MeshInstance3D.new()
		var tip_sph := SphereMesh.new()
		tip_sph.radius = 0.16
		tip_sph.height = 0.32
		tip_sph.radial_segments = 14
		tip_sph.rings = 8
		aim_handle.mesh = tip_sph
		var tip_mat := StandardMaterial3D.new()
		tip_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		tip_mat.albedo_color = Color("#ffd55a")
		aim_handle.material_override = tip_mat
		aim_handle.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		aim_group.add_child(aim_handle)

		var tip_ring := MeshInstance3D.new()
		var tip_tor := TorusMesh.new()
		tip_tor.inner_radius = 0.21
		tip_tor.outer_radius = 0.26
		tip_tor.rings = 16
		tip_tor.ring_segments = 8
		tip_ring.mesh = tip_tor
		tip_ring.rotation_degrees.x = 90.0
		var tr_mat := StandardMaterial3D.new()
		tr_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		tr_mat.albedo_color = Color("#3cf2e6")
		tip_ring.material_override = tr_mat
		tip_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		aim_handle.add_child(tip_ring)

	return {
		"kind": kind,
		"holder": holder,
		"light": light_node,
		"gizmo": gizmo,
		"bulb_mat": bulb_mat,
		"ring": ring,
		"stem": stem,
		"aim_group": aim_group,
		"aim_line": aim_line,
		"aim_handle": aim_handle,
	}

func _sync_custom_lights(raw_lights: Array, box: Rect2, height: float, base_bright: float, glow_t: float) -> bool:
	var lights := LightingRig.normalized_list(raw_lights)
	if lights.is_empty():
		if not custom_light_entries.is_empty():
			_clear_custom_lights()
		return false
	var need_rebuild := custom_light_entries.size() != lights.size()
	if not need_rebuild:
		for i in lights.size():
			if str(custom_light_entries[i].kind) != str(lights[i].kind):
				need_rebuild = true
				break
	if need_rebuild:
		_clear_custom_lights()
		for item in lights:
			custom_light_entries.append(_make_custom_light_entry(str(item.kind)))

	var span_xz := maxf(box.size.x, box.size.y)
	var shadow_used := 0
	var enabled_count := 0
	for item in lights:
		if bool(item.enabled):
			enabled_count += 1
	var is_hdr := RenderingServer.get_current_rendering_method() != "gl_compatibility"
	var multi_damp := 1.0 / sqrt(maxf(float(enabled_count), 1.0))
	var dist_scale := clampf((height + 1.5) * 0.36, 1.2, 3.2)
	var base_curve := pow(clampf(base_bright / 1.5, 0.0, 2.0), 1.25) * 1.12
	var local_gain := base_curve * lerpf(0.84, 1.22, glow_t) * dist_scale * multi_damp * (1.75 if is_hdr else 6.8)
	var dir_gain := base_curve * lerpf(0.84, 1.22, glow_t) * multi_damp * (0.76 if is_hdr else 1.95)

	for i in lights.size():
		var item: Dictionary = lights[i]
		var entry: Dictionary = custom_light_entries[i]
		var holder: Node3D = entry.holder
		var l_node: Light3D = entry.light
		var kind := str(item.kind)
		if kind == "directional":
			holder.position = Vector3(box.get_center().x, LightingRig.local_y(float(item.y_frac), height), box.get_center().y)
			holder.rotation_degrees = Vector3(float(item.pitch), float(item.yaw), 0.0)
		elif kind == "point":
			holder.position = LightingRig.local_position(item, box, height)
			holder.rotation_degrees = Vector3.ZERO
		else:
			holder.position = LightingRig.local_position(item, box, height)
			holder.rotation_degrees = Vector3(float(item.pitch), float(item.yaw), 0.0)
		var eff_h := maxf(holder.position.y, height)
		var col := Color(str(item.color))
		var p_e := LightingRig.perceptual_energy(float(item.energy))
		var on := bool(item.enabled) and base_bright > 0.005 and p_e > 0.00001
		l_node.visible = on
		l_node.light_color = col
		if l_node is DirectionalLight3D:
			var dl := l_node as DirectionalLight3D
			dl.light_energy = p_e * dir_gain
			var want_shadow := on and bool(item.shadow) and shadow_used < LightingRig.MAX_SHADOW_LIGHTS
			dl.shadow_enabled = want_shadow
			if want_shadow:
				shadow_used += 1
		elif l_node is SpotLight3D:
			var sl := l_node as SpotLight3D
			sl.light_energy = p_e * local_gain
			sl.spot_angle = clampf(float(item.angle), 14.0, 86.0)
			sl.spot_range = eff_h + height * 1.2 + span_xz * 1.05 + 4.5
			if kind == "area":
				sl.spot_angle_attenuation = 0.30
				sl.spot_attenuation = 0.34
			else:
				sl.spot_angle_attenuation = 1.05
				sl.spot_attenuation = 0.48
			var want_shadow := on and bool(item.shadow) and sin(deg_to_rad(float(item.pitch))) < 0.15 and shadow_used < LightingRig.MAX_SHADOW_LIGHTS
			sl.shadow_enabled = want_shadow
			if want_shadow:
				shadow_used += 1
		elif l_node is OmniLight3D:
			var ol := l_node as OmniLight3D
			ol.light_energy = p_e * local_gain * 0.65
			ol.omni_range = maxf(span_xz * 1.15, eff_h * 1.65)
			ol.omni_attenuation = 0.58

		var bmat: StandardMaterial3D = entry.bulb_mat
		bmat.albedo_color = col if bool(item.enabled) else Color(0.35, 0.38, 0.42)
		if entry.stem != null and is_instance_valid(entry.stem):
			var smat: StandardMaterial3D = entry.stem.material_override
			smat.albedo_color = Color(col.r, col.g, col.b, 0.44 if bool(item.enabled) else 0.12)
		if entry.get("aim_line") != null and is_instance_valid(entry.aim_line) and is_instance_valid(entry.aim_handle):
			var aim_len := clampf(height * 0.48, 1.4, 3.2)
			(entry.aim_line as MeshInstance3D).scale = Vector3(1.0, aim_len, 1.0)
			(entry.aim_line as MeshInstance3D).position = Vector3(0.0, 0.0, -aim_len * 0.5)
			(entry.aim_handle as MeshInstance3D).position = Vector3(0.0, 0.0, -aim_len)
	_update_gizmo_highlights()
	return true

func sync(bed: Dictionary, water_config: Dictionary, box: Rect2, height: float, is_editing: bool) -> Dictionary:
	editing = is_editing
	var surf_glow := clampf(float(water_config.get("surface_glow", 1.0)), 0.4, 1.8)
	var glow_t := clampf((surf_glow - 0.4) / 1.4, 0.0, 1.0)
	var light_mode := clampi(int(round(float(water_config.get("lighting_mode", 0)))), 0, 2)
	var base_bright := float(bed.get("brightness", 1.0))
	var lamp_tint: Color = {"neutral": Color("#f3faff"), "warm": Color("#ffc27c"), "cool": Color("#8fdcff")}[bed.get("tint", "neutral")]
	var shaft_c := WaterProfile.as_color(water_config.get("shaft_color", WaterProfile.DEFAULT.shaft_color), Color("c4e4ea"))
	var sky_color := lamp_tint.lerp(shaft_c, 0.32)

	var span_xz := maxf(box.size.x, box.size.y)
	var lift_y := maxf(3.8, span_xz * 0.46)
	var fill_y := height + maxf(2.4, span_xz * 0.24)
	var cx := box.get_center().x
	var cz := box.get_center().y
	var lights_on := base_bright > 0.01

	var illum := LightingRig.effective_illumination(bed)
	var eff_gain := float(illum.gain)
	var is_hdr := RenderingServer.get_current_rendering_method() != "gl_compatibility"
	var hdr_def := 0.48 if is_hdr else 1.0
	var has_custom := _sync_custom_lights(bed.get("lights", []), box, height, base_bright, glow_t)

	if has_custom:
		sun_spot.visible = false
		sun_spot_left.visible = false
		sun_spot_right.visible = false
		lamp.position = Vector3(cx, fill_y, cz)
		lamp.omni_range = maxf(box.size.length() * 1.35, fill_y * 1.75)
		lamp.omni_attenuation = .62
		lamp.light_energy = clampf(eff_gain * 0.40, 0.0, 1.9) * lerpf(0.78, 1.25, glow_t) * hdr_def
		lamp.light_color = lamp_tint.lerp(illum.avg_color, 0.45)
	elif light_mode == 0:
		lamp.position = Vector3(cx, fill_y, cz)
		lamp.omni_range = maxf(box.size.length() * 1.35, fill_y * 1.80)
		lamp.omni_attenuation = .60
		lamp.light_energy = base_bright * 0.96 * lerpf(0.80, 1.45, glow_t) * hdr_def
		lamp.light_color = lamp_tint.lerp(shaft_c, 0.20)

		sun_spot.position = Vector3(cx, height + lift_y, cz)
		sun_spot.rotation_degrees = Vector3(-86.0, -8.0, 0.0)
		sun_spot.spot_range = height + lift_y + span_xz * 0.92 + 5.0
		sun_spot.spot_angle = clampf(rad_to_deg(atan2(span_xz * 0.78, height * 0.55 + lift_y)) + 16.0, 62.0, 82.0)
		sun_spot.spot_angle_attenuation = 0.36
		sun_spot.spot_attenuation = 0.46
		sun_spot.shadow_opacity = 0.56
		sun_spot.light_color = sky_color
		sun_spot.light_energy = base_bright * 2.30 * lerpf(0.78, 1.55, glow_t) * hdr_def
		sun_spot.visible = lights_on

		var use_wings := lights_on and box.size.x >= 6.0
		var wing_dx := box.size.x * 0.33
		for pair in [[sun_spot_left, -wing_dx], [sun_spot_right, wing_dx]]:
			var w_light: SpotLight3D = pair[0]
			w_light.visible = use_wings
			if use_wings:
				w_light.position = Vector3(cx + float(pair[1]), height + lift_y * 0.94, cz)
				w_light.spot_range = height + lift_y + span_xz * 0.72 + 4.0
				w_light.spot_angle = 72.0
				w_light.light_color = sky_color
				w_light.light_energy = base_bright * 1.78 * lerpf(0.78, 1.48, glow_t) * hdr_def
	elif light_mode == 1:
		lamp.position = Vector3(cx, fill_y, cz)
		lamp.omni_range = maxf(box.size.length() * 1.05, fill_y * 1.45)
		lamp.omni_attenuation = .86
		lamp.light_energy = base_bright * 0.52 * lerpf(0.70, 1.22, glow_t) * hdr_def
		lamp.light_color = lamp_tint

		sun_spot.position = Vector3(cx + span_xz * 0.04, height + lift_y, cz - span_xz * 0.03)
		sun_spot.rotation_degrees = Vector3(-81.0, -14.0, 0.0)
		sun_spot.spot_range = height + lift_y + span_xz * 0.75 + 4.0
		sun_spot.spot_angle = clampf(rad_to_deg(atan2(span_xz * 0.44, height * 0.65 + lift_y)) + 12.0, 42.0, 58.0)
		sun_spot.spot_angle_attenuation = 1.25
		sun_spot.spot_attenuation = 0.68
		sun_spot.shadow_opacity = 0.68
		sun_spot.light_color = sky_color
		sun_spot.light_energy = base_bright * 2.30 * lerpf(0.74, 1.44, glow_t) * hdr_def
		sun_spot.visible = lights_on
		sun_spot_left.visible = false
		sun_spot_right.visible = false
	else:
		lamp.position = Vector3(cx, fill_y, cz)
		lamp.omni_range = maxf(box.size.length() * 1.30, fill_y * 1.65)
		lamp.omni_attenuation = .58
		lamp.light_energy = base_bright * 1.10 * lerpf(0.78, 1.32, glow_t) * hdr_def
		lamp.light_color = lamp_tint

		sun_spot.position = Vector3(cx, height + lift_y * 1.08, cz)
		sun_spot.rotation_degrees = Vector3(-88.0, 0.0, 0.0)
		sun_spot.spot_range = height + lift_y + span_xz * 0.85 + 4.0
		sun_spot.spot_angle = 78.0
		sun_spot.spot_angle_attenuation = 0.42
		sun_spot.spot_attenuation = 0.54
		sun_spot.shadow_opacity = 0.38
		sun_spot.light_color = lamp_tint
		sun_spot.light_energy = base_bright * 1.35 * lerpf(0.75, 1.25, glow_t) * hdr_def
		sun_spot.visible = lights_on
		sun_spot_left.visible = false
		sun_spot_right.visible = false

	var spill_amt := clampf(float(water_config.get("gallery_spill", 0.0)), 0.0, 1.0)
	var water_on := bool(water_config.get("enabled", true))
	spill_base_energy = spill_amt * (3.6 if light_mode == 0 else 2.8) * (0.55 if is_hdr else 1.0) if water_on else 0.0
	spill_light.visible = spill_base_energy > 0.01
	if spill_light.visible:
		spill_light.position = Vector3(cx, minf(height * 0.46, 2.3), box.end.y + 1.25)
		spill_light.omni_range = clampf(box.size.x * 0.95 + 4.0, 5.5, 18.0)
		spill_light.light_color = WaterProfile.as_color(water_config.get("tint", WaterProfile.DEFAULT.tint), Color("2f829c"))
		spill_light.light_energy = spill_base_energy

	return illum

func pack_shader_lights(bed: Dictionary, box: Rect2, height: float, eff_gain: float) -> Dictionary:
	var l_pos := PackedVector4Array()
	var l_dir := PackedVector4Array()
	var l_col := PackedVector4Array()
	var l_cone := PackedVector4Array()
	var count := 0
	var raw_lights := LightingRig.normalized_list(bed.get("lights", []))
	var span_xz := maxf(box.size.x, box.size.y)
	var is_hdr := RenderingServer.get_current_rendering_method() != "gl_compatibility"
	var hdr_e := 0.68 if is_hdr else 1.0
	if not raw_lights.is_empty():
		var enabled_n := 0
		for item in raw_lights:
			if bool(item.enabled):
				enabled_n += 1
		var damp := 1.0 / sqrt(maxf(float(enabled_n), 1.0))
		for i in mini(raw_lights.size(), 6):
			var item: Dictionary = raw_lights[i]
			var kind := str(item.kind)
			var p_e := LightingRig.perceptual_energy(float(item.energy))
			var on := bool(item.enabled) and p_e > 0.0001 and float(bed.get("brightness", 1.0)) > 0.005
			var pos := Vector3(box.get_center().x, LightingRig.local_y(float(item.y_frac), height), box.get_center().y) if kind == "directional" else LightingRig.local_position(item, box, height)
			var eff_h := maxf(pos.y, height)
			var basis := Basis.from_euler(Vector3(deg_to_rad(float(item.pitch)), deg_to_rad(float(item.yaw)), 0.0))
			var fwd := (-basis.z).normalized()
			var ltype := 0.0
			var range_m := eff_h + height * 1.2 + span_xz * 1.05 + 4.5
			var cos_outer := cos(deg_to_rad(clampf(float(item.angle), 14.0, 86.0)))
			var cos_inner := cos(deg_to_rad(clampf(float(item.angle) * (0.48 if kind == "spot" else 0.78), 6.0, 80.0)))
			var atten_p := 0.55 if kind == "spot" else 0.38
			if kind == "point":
				ltype = 1.0
				range_m = maxf(span_xz * 1.15, eff_h * 1.65)
				atten_p = 0.65
			elif kind == "area":
				ltype = 2.0
			elif kind == "directional":
				ltype = 3.0
			var c := Color(str(item.color))
			if is_hdr:
				c = c.srgb_to_linear()
			l_pos.append(Vector4(pos.x, pos.y, pos.z, ltype))
			l_dir.append(Vector4(fwd.x, fwd.y, fwd.z, range_m))
			l_col.append(Vector4(c.r, c.g, c.b, (p_e * damp * 1.85 * hdr_e) if on else 0.0))
			l_cone.append(Vector4(cos_outer, cos_inner, atten_p, 0.0))
			count += 1
	else:
		for sp_node: SpotLight3D in [sun_spot, sun_spot_left, sun_spot_right]:
			if sp_node != null and sp_node.visible and count < 6:
				var fwd: Vector3 = (-sp_node.basis.z).normalized()
				var ang: float = clampf(sp_node.spot_angle, 24.0, 84.0)
				var c: Color = sp_node.light_color.srgb_to_linear() if is_hdr else sp_node.light_color
				l_pos.append(Vector4(sp_node.position.x, sp_node.position.y, sp_node.position.z, 0.0))
				l_dir.append(Vector4(fwd.x, fwd.y, fwd.z, maxf(sp_node.spot_range, 6.0)))
				l_col.append(Vector4(c.r, c.g, c.b, clampf(eff_gain * 1.15 * hdr_e, 0.0, 2.2)))
				l_cone.append(Vector4(cos(deg_to_rad(ang)), cos(deg_to_rad(ang * 0.55)), 0.45, 0.0))
				count += 1
	while l_pos.size() < 6:
		l_pos.append(Vector4.ZERO)
		l_dir.append(Vector4(0.0, -1.0, 0.0, 10.0))
		l_col.append(Vector4.ZERO)
		l_cone.append(Vector4(0.5, 0.85, 0.5, 0.0))
	return {"count": count, "pos": l_pos, "dir": l_dir, "col": l_col, "cone": l_cone}

func advance_spill(water_clock: float) -> void:
	if spill_light.visible:
		spill_light.light_energy = spill_base_energy * (0.91 + 0.09 * sin(water_clock * 1.45))

func has_active_spill() -> bool:
	return spill_light.visible
