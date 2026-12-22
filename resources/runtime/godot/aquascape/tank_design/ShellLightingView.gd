extends Node3D
## Dedicated per-tank lighting controller child of ShellContentsView.
## Owns: unified 0..6 independent lamps (Spot / Point / Area / Directional),
## edit-mode 3D lamp gizmos & 360-degree aim-line handles, gallery spill light,
## and 6-light shader rig packing for water volume, backdrop, and Mie bubble scattering.

const WaterProfile := preload("../TankWaterProfile.gd")
const LightingRig := preload("ShellLightingRig.gd")

var light_layer := 1
var editing := false
var selected_light_index := -1
var show_light_gizmos := false

var spill_light := OmniLight3D.new()
var spill_base_energy := 0.0

var custom_lights_root := Node3D.new()
var custom_light_entries: Array[Dictionary] = []

func setup(layer_mask: int) -> void:
	name = "ShellLightingView"
	light_layer = layer_mask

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
	var is_hdr := RenderingServer.get_current_rendering_method() != "gl_compatibility"
	# Calibrated for physical 0m-clear Beer-Lambert water + ACES tonemapping:
	# gentle height compensation for standard tanks (<=11.5m untouched!), plus tall mega-tank compensation (>11.5m)
	# so overhead spotlights hung 16-20m up still illuminate mid-water fish & reefs cleanly!
	var tall_boost := 1.0 + pow(maxf(height - 11.5, 0.0) / 7.0, 1.25) * 0.90
	var dist_scale := clampf(pow(maxf(height, 1.5) / 2.5, 0.34), 0.88, 1.80) * tall_boost
	var base_curve := pow(clampf(base_bright / 1.5, 0.0, 2.0), 1.15) * 1.15
	var local_gain := base_curve * lerpf(0.90, 1.15, glow_t) * dist_scale * (16.0 if is_hdr else 14.0)
	var dir_gain := base_curve * lerpf(0.90, 1.15, glow_t) * (3.8 if is_hdr else 3.1)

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
		var p_e := LightingRig.physical_energy(float(item.energy))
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
			sl.spot_angle = clampf(float(item.angle), 14.0, 86.0)
			sl.spot_range = eff_h + height * 1.15 + span_xz * 0.95 + 4.5
			if kind == "area":
				# Soft broad panel wash: wide feathered edge, gentle falloff, soft shadow
				sl.light_energy = p_e * local_gain * 0.58
				sl.spot_angle_attenuation = 0.22
				sl.spot_attenuation = 0.30
				sl.shadow_blur = 6.0
				sl.shadow_opacity = 0.38
			else:
				# Punchy focused theatrical spotlight: concentrated core, crisp beam edge, strong whiteout headroom
				sl.light_energy = p_e * local_gain * 1.38
				sl.spot_angle_attenuation = 1.65
				sl.spot_attenuation = 0.55
				sl.shadow_blur = 2.6
				sl.shadow_opacity = 0.72
			var want_shadow := on and bool(item.shadow) and sin(deg_to_rad(float(item.pitch))) < 0.15 and shadow_used < LightingRig.MAX_SHADOW_LIGHTS
			sl.shadow_enabled = want_shadow
			# Never fade out actual tank illumination in wide hall/orthographic views (only fade far shadow maps!)
			sl.distance_fade_enabled = want_shadow
			sl.distance_fade_begin = 400.0
			sl.distance_fade_shadow = maxf(span_xz * 2.4, 64.0)
			sl.distance_fade_length = 20.0
			if want_shadow:
				shadow_used += 1
		elif l_node is OmniLight3D:
			var ol := l_node as OmniLight3D
			# True local underwater orb/lantern: tight inverse-square-like falloff right around the bulb
			ol.light_energy = p_e * local_gain * 0.92
			ol.omni_range = clampf(maxf(height * 0.95, span_xz * 0.58), 3.0, 18.0)
			ol.omni_attenuation = 1.15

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
	var surf_glow := clampf(float(water_config.get("surface_glow", 1.0)), 0.0, 2.0)
	var glow_t := clampf(surf_glow / 2.0, 0.0, 1.0)
	var base_bright := float(bed.get("brightness", 1.0))
	var cx := box.get_center().x

	var illum := LightingRig.effective_illumination(bed)
	var is_hdr := RenderingServer.get_current_rendering_method() != "gl_compatibility"
	_sync_custom_lights(LightingRig.resolved_lights(bed), box, height, base_bright, glow_t)

	var spill_amt := clampf(float(water_config.get("gallery_spill", 0.0)), 0.0, 1.0)
	var water_on := bool(water_config.get("enabled", true))
	var eff_gain := float(illum.gain)
	spill_base_energy = spill_amt * 3.4 * clampf(eff_gain, 0.0, 1.6) * (0.55 if is_hdr else 1.0) if water_on else 0.0
	spill_light.visible = spill_base_energy > 0.01
	if spill_light.visible:
		spill_light.position = Vector3(cx, minf(height * 0.46, 2.3), box.end.y + 1.25)
		spill_light.omni_range = clampf(box.size.x * 0.95 + 4.0, 5.5, 18.0)
		spill_light.light_color = WaterProfile.as_color(water_config.get("tint", WaterProfile.DEFAULT.tint), Color("2f829c"))
		spill_light.light_energy = spill_base_energy

	return illum

func pack_shader_lights(bed: Dictionary, box: Rect2, height: float, _eff_gain: float = 1.0) -> Dictionary:
	var is_hdr := RenderingServer.get_current_rendering_method() != "gl_compatibility"
	return LightingRig.pack_custom_lights(bed, box, height, is_hdr)

func advance_spill(water_clock: float) -> void:
	if spill_light.visible:
		spill_light.light_energy = spill_base_energy * (0.91 + 0.09 * sin(water_clock * 1.45))

func has_active_spill() -> bool:
	return spill_light.visible
