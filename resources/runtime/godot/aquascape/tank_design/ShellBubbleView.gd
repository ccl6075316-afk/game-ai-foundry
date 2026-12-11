extends Node3D
## Dedicated per-tank bubble hardware & live water-surface ripple controller child of ShellContentsView.
## Owns: 3D PBR underwater emitter hardware models (stone_disc / air_bar / reef_vent),
## edit-mode selection rings & ghost markers, and ShellGlass.gdshader ripple_events[16] updates.

const BubbleRig := preload("ShellBubbleRig.gd")

var light_layer := 1
var editing := false
var selected_bubble_index := -1
var show_bubble_gizmos := false

var entries: Array[Dictionary] = []
var emitters_cache: Array = []
var fx_cache: Dictionary = BubbleRig.DEFAULT_FX.duplicate(true)
var tank_box_cache := Rect2()
var tank_waterline_cache := 2.4

func setup(layer_mask: int) -> void:
	name = "ShellBubbleView"
	light_layer = layer_mask

func set_selected_bubble(index: int, show_gizmos: bool = true) -> void:
	selected_bubble_index = index
	show_bubble_gizmos = show_gizmos and editing
	_update_highlights()

func _update_highlights() -> void:
	var edit_vis := editing and show_bubble_gizmos
	visible = not entries.is_empty()
	for i in entries.size():
		var e: Dictionary = entries[i]
		var is_sel := (i == selected_bubble_index)
		var is_hidden_model := str(e.get("model", "stone_disc")) == "hidden"
		var is_enabled := bool(e.get("enabled", true))
		if e.has("hardware") and is_instance_valid(e.hardware):
			e.hardware.visible = (not is_hidden_model) and (is_enabled or edit_vis)
		if e.has("edit_marker") and is_instance_valid(e.edit_marker):
			e.edit_marker.visible = edit_vis and (is_hidden_model or not is_enabled)
		if e.has("ring") and is_instance_valid(e.ring):
			e.ring.visible = edit_vis and is_sel
		if e.has("holder") and is_instance_valid(e.holder):
			e.holder.scale = Vector3.ONE * (1.12 if (edit_vis and is_sel) else 1.0)

func _build_hardware(model_kind: String) -> Dictionary:
	var hw := Node3D.new()
	var bar_root: Node3D = null

	var mat_slate := StandardMaterial3D.new()
	mat_slate.albedo_color = Color("#343c44")
	mat_slate.roughness = 0.82
	mat_slate.metallic = 0.08

	var mat_steel := StandardMaterial3D.new()
	mat_steel.albedo_color = Color("#8f9ba6")
	mat_steel.roughness = 0.30
	mat_steel.metallic = 0.78

	var mat_stone := StandardMaterial3D.new()
	mat_stone.albedo_color = Color("#84a2ad")
	mat_stone.roughness = 0.92
	mat_stone.metallic = 0.02

	var mat_rock := StandardMaterial3D.new()
	mat_rock.albedo_color = Color("#464d52")
	mat_rock.roughness = 0.94
	mat_rock.metallic = 0.03

	if model_kind == "stone_disc":
		var base := MeshInstance3D.new()
		var c1 := CylinderMesh.new()
		c1.top_radius = 0.21
		c1.bottom_radius = 0.24
		c1.height = 0.052
		c1.radial_segments = 20
		base.mesh = c1
		base.position.y = 0.026
		base.material_override = mat_slate
		base.layers = light_layer | 1
		hw.add_child(base)

		var bezel := MeshInstance3D.new()
		var tr := TorusMesh.new()
		tr.inner_radius = 0.175
		tr.outer_radius = 0.215
		tr.rings = 20
		tr.ring_segments = 8
		bezel.mesh = tr
		bezel.position.y = 0.052
		bezel.material_override = mat_steel
		bezel.layers = light_layer | 1
		hw.add_child(bezel)

		var plate := MeshInstance3D.new()
		var c2 := CylinderMesh.new()
		c2.top_radius = 0.175
		c2.bottom_radius = 0.18
		c2.height = 0.018
		c2.radial_segments = 18
		plate.mesh = c2
		plate.position.y = 0.056
		plate.material_override = mat_stone
		plate.layers = light_layer | 1
		hw.add_child(plate)

		var hose := MeshInstance3D.new()
		var hc := CylinderMesh.new()
		hc.top_radius = 0.018
		hc.bottom_radius = 0.018
		hc.height = 0.14
		hc.radial_segments = 8
		hose.mesh = hc
		hose.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		hose.position = Vector3(-0.24, 0.024, 0.0)
		hose.material_override = mat_slate
		hose.layers = light_layer | 1
		hw.add_child(hose)
	elif model_kind == "air_bar":
		bar_root = Node3D.new()
		hw.add_child(bar_root)
		var tube := MeshInstance3D.new()
		var tc := CylinderMesh.new()
		tc.top_radius = 0.036
		tc.bottom_radius = 0.036
		tc.height = 1.0
		tc.radial_segments = 14
		tube.mesh = tc
		tube.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		tube.position.y = 0.045
		tube.material_override = mat_steel
		tube.layers = light_layer | 1
		bar_root.add_child(tube)

		var strip := MeshInstance3D.new()
		var sb := BoxMesh.new()
		sb.size = Vector3(0.94, 0.016, 0.034)
		strip.mesh = sb
		strip.position.y = 0.078
		strip.material_override = mat_stone
		strip.layers = light_layer | 1
		bar_root.add_child(strip)

		for sx in [-0.46, 0.46]:
			var foot := MeshInstance3D.new()
			var fb := BoxMesh.new()
			fb.size = Vector3(0.09, 0.055, 0.13)
			foot.mesh = fb
			foot.position = Vector3(sx, 0.028, 0.0)
			foot.material_override = mat_slate
			foot.layers = light_layer | 1
			bar_root.add_child(foot)
	elif model_kind == "reef_vent":
		var lobes := [
			[Vector3(-0.14, 0.045, 0.05), Vector3(0.20, 0.10, 0.17)],
			[Vector3(0.15, 0.042, 0.04), Vector3(0.18, 0.09, 0.16)],
			[Vector3(0.02, 0.050, -0.12), Vector3(0.22, 0.11, 0.16)],
			[Vector3(-0.04, 0.032, 0.14), Vector3(0.16, 0.075, 0.13)],
		]
		for lobe in lobes:
			var r_mesh := MeshInstance3D.new()
			var sp := SphereMesh.new()
			sp.radius = 1.0
			sp.height = 2.0
			sp.radial_segments = 12
			sp.rings = 6
			r_mesh.mesh = sp
			r_mesh.position = lobe[0]
			r_mesh.scale = lobe[1]
			r_mesh.material_override = mat_rock
			r_mesh.layers = light_layer | 1
			hw.add_child(r_mesh)

		var vent_core := MeshInstance3D.new()
		var vc := CylinderMesh.new()
		vc.top_radius = 0.095
		vc.bottom_radius = 0.115
		vc.height = 0.024
		vc.radial_segments = 12
		vent_core.mesh = vc
		vent_core.position.y = 0.020
		var vmat := StandardMaterial3D.new()
		vmat.albedo_color = Color("#18232b")
		vmat.roughness = 0.98
		vent_core.material_override = vmat
		vent_core.layers = light_layer | 1
		hw.add_child(vent_core)

	return {"hardware": hw, "bar_root": bar_root}

func sync(raw_bubbles: Array, raw_fx: Dictionary, box: Rect2, sand_y: float, wl: float, is_editing: bool) -> void:
	editing = is_editing
	emitters_cache = BubbleRig.normalized_list(raw_bubbles)
	fx_cache = BubbleRig.normalized_fx(raw_fx)
	tank_box_cache = box
	tank_waterline_cache = wl

	if emitters_cache.is_empty():
		for e in entries:
			if e.has("holder") and is_instance_valid(e.holder):
				e.holder.queue_free()
		entries.clear()
		visible = false
		return

	var need_rebuild := entries.size() != emitters_cache.size()
	if not need_rebuild:
		for i in emitters_cache.size():
			if str(entries[i].kind) != str(emitters_cache[i].kind) or str(entries[i].model) != str(emitters_cache[i].model):
				need_rebuild = true
				break

	if need_rebuild:
		for e in entries:
			if e.has("holder") and is_instance_valid(e.holder):
				e.holder.queue_free()
		entries.clear()
		for item in emitters_cache:
			var kind := str(item.kind)
			var model_kind := str(item.get("model", BubbleRig.default_model_for_kind(kind)))
			var holder := Node3D.new()
			add_child(holder)

			var built := _build_hardware(model_kind)
			var hw: Node3D = built.hardware
			holder.add_child(hw)

			var marker := MeshInstance3D.new()
			if kind == "curtain":
				var bar := BoxMesh.new()
				bar.size = Vector3(1.0, 0.06, 0.12)
				marker.mesh = bar
			else:
				var disc := CylinderMesh.new()
				disc.top_radius = 0.20
				disc.bottom_radius = 0.22
				disc.height = 0.06
				disc.radial_segments = 16
				marker.mesh = disc
			var bmat := StandardMaterial3D.new()
			bmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			bmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			bmat.albedo_color = Color(0.49, 0.96, 1.0, 0.58)
			marker.material_override = bmat
			marker.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			marker.visible = false
			holder.add_child(marker)

			var ring := MeshInstance3D.new()
			var tor := TorusMesh.new()
			tor.inner_radius = 0.29
			tor.outer_radius = 0.35
			tor.rings = 18
			tor.ring_segments = 8
			ring.mesh = tor
			ring.position.y = 0.04
			var rmat := StandardMaterial3D.new()
			rmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			rmat.albedo_color = Color("#ffd55a")
			ring.material_override = rmat
			ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			ring.visible = false
			holder.add_child(ring)

			entries.append({
				"kind": kind,
				"model": model_kind,
				"enabled": bool(item.enabled),
				"holder": holder,
				"hardware": hw,
				"bar_root": built.bar_root,
				"edit_marker": marker,
				"bmat": bmat,
				"ring": ring,
			})

	for i in emitters_cache.size():
		var item: Dictionary = emitters_cache[i]
		var e: Dictionary = entries[i]
		e["enabled"] = bool(item.enabled)
		var holder: Node3D = e.holder
		holder.position = BubbleRig.local_position(item, box, sand_y, wl)
		holder.rotation_degrees = Vector3(0.0, float(item.yaw), 0.0)
		var bw := clampf(float(item.width) * box.size.x, 0.38, maxf(0.40, box.size.x - 0.16))
		if e.bar_root != null and is_instance_valid(e.bar_root):
			(e.bar_root as Node3D).scale = Vector3(bw, 1.0, 1.0)
		if str(item.kind) == "curtain":
			(e.edit_marker as MeshInstance3D).scale = Vector3(bw, 1.0, 1.0)
		var col := Color(str(item.color))
		(e.bmat as StandardMaterial3D).albedo_color = Color(col.r, col.g, col.b, 0.58) if bool(item.enabled) else Color(0.36, 0.40, 0.45, 0.48)
	_update_highlights()

func update_surface_ripples(surface_mats: Array[ShaderMaterial], water_enabled: bool, water_clock: float, fish_skims: PackedVector4Array) -> void:
	if surface_mats.is_empty():
		return
	var strength := clampf(float(fx_cache.get("surface_ripples", 0.80)), 0.0, 1.0)
	var events := PackedVector4Array()
	if water_enabled and strength > 0.01 and is_inside_tree():
		var xf := global_transform
		var box := tank_box_cache
		var wl := tank_waterline_cache
		for idx in emitters_cache.size():
			if events.size() >= 12:
				break
			var em: Dictionary = emitters_cache[idx]
			if not bool(em.get("enabled", true)) or float(em.get("density", 0.0)) <= 0.01:
				continue
			var kind := str(em.kind)
			var dens := float(em.density)
			var spd := float(em.speed)
			var size_s := float(em.size)
			var center_local := Vector2(box.position.x + box.size.x * float(em.u), box.position.y + box.size.y * float(em.v))
			var yaw_rad := deg_to_rad(float(em.yaw))
			var rot_x := Vector2(cos(yaw_rad), sin(yaw_rad))
			if kind == "curtain":
				var half_w := maxf(0.25, float(em.width) * box.size.x * 0.44)
				for s_i in 3:
					if events.size() >= 12:
						break
					var p2 := center_local + rot_x * (lerpf(-0.78, 0.78, float(s_i) / 2.0) * half_w)
					var wp := xf * Vector3(p2.x, wl, p2.y)
					var cyc := fposmod(water_clock * (0.42 + spd * 0.28) + float(idx) * 0.37 + float(s_i) * 0.33, 1.0)
					events.append(Vector4(wp.x, wp.z, 0.08 + cyc * (0.82 + size_s * 0.25), sin(cyc * PI) * (0.20 + 0.24 * dens) * strength))
			elif kind == "plume":
				for k_i in 2:
					if events.size() >= 12:
						break
					var wp := xf * Vector3(center_local.x, wl, center_local.y)
					var cyc := fposmod(water_clock * (0.50 + spd * 0.32) + float(idx) * 0.41 + float(k_i) * 0.50, 1.0)
					var burst := 0.55 + 0.45 * cos(water_clock * 2.4 + float(idx) * 1.7)
					events.append(Vector4(wp.x, wp.z, 0.10 + cyc * (1.28 + size_s * 0.35), sin(cyc * PI) * (0.34 + 0.32 * dens) * burst * strength))
			elif kind == "mist":
				var wp := xf * Vector3(center_local.x, wl, center_local.y)
				var cyc := fposmod(water_clock * (0.34 + spd * 0.22) + float(idx) * 0.29, 1.0)
				events.append(Vector4(wp.x, wp.z, 0.12 + cyc * 0.95, sin(cyc * PI) * (0.12 + 0.14 * dens) * strength))
			else:
				for k_i in 2:
					if events.size() >= 12:
						break
					var wp := xf * Vector3(center_local.x, wl, center_local.y)
					var cyc := fposmod(water_clock * (0.46 + spd * 0.30) + float(idx) * 0.31 + float(k_i) * 0.50, 1.0)
					events.append(Vector4(wp.x, wp.z, 0.08 + cyc * (0.98 + size_s * 0.25), sin(cyc * PI) * (0.26 + 0.28 * dens) * strength))
		for skim in fish_skims:
			if events.size() >= 16:
				break
			var wp := xf * Vector3(skim.x, wl, skim.y)
			events.append(Vector4(wp.x, wp.z, skim.z, skim.w * strength))

	var count := events.size()
	while events.size() < 16:
		events.append(Vector4.ZERO)
	for sm in surface_mats:
		if sm != null:
			sm.set_shader_parameter("ripple_count", count)
			sm.set_shader_parameter("ripple_events", events)
