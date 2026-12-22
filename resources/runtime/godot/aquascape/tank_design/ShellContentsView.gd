extends Node3D
## Per-tank runtime scene orchestrator for player-built shells.
## Coordinates modular sub-views:
## - ShellLightingView: default skylight array, 0..6 custom lamps, gizmos, spill light
## - ShellBubbleView: physical PBR emitter hardware models + water surface dynamic ripples
## - TankWaterParticles: GPU motes, Mie-lit bubbles, surface pop rings, fish wake bubbles
## - OceanBackLining, Props, Fish + C# PatrolSolver

const Interior = preload("ShellInterior.gd")
const Algae = preload("StoneAlgae.gd")
const Current = preload("RootedCurrent.gd")
const Design = preload("ShellDesign.gd")
const Passage = preload("ShellPassage.gd")
const Factory = preload("../FishInstanceFactory.gd")
const FishOptics = preload("../FishUnderwaterOptics.gd")
const PropOptics = preload("ShellPropOptics.gd")
const WaterProfile = preload("../TankWaterProfile.gd")
const WaterParticles = preload("../TankWaterParticles.gd")
const LINING_SHADER = preload("../TankLiningBackdrop.gdshader")
const LightingRig = preload("ShellLightingRig.gd")
const LightingViewScript = preload("ShellLightingView.gd")
const BubbleViewScript = preload("ShellBubbleView.gd")
const BubbleRig = preload("ShellBubbleRig.gd")
const PatrolSolver = preload("../patrol/FishPatrolSolver.cs")
const MegaSchoolSolver = preload("../patrol/FishMegaSchoolSolver.cs")
const MegaSchoolShader = preload("../patrol/FishMegaSchoolSwim.gdshader")
const MotionAdapter = preload("../fish_school/FishSchoolMotionAdapter.gd")

static var profiles: Dictionary = {}
var factory: RefCounted
var patrol_solver: RefCounted
var _patrol_roster_sig: Array = []
var mega_solver: RefCounted
var mega_school_root: Node3D
var mega_school_mats: Array[ShaderMaterial] = []
var _mega_school_sig: Array = []

var lighting_view: Node3D
var bubble_view: Node3D
var water_particles: MultiMeshInstance3D
var lining_root: Node3D
var lining_mat: ShaderMaterial
var lining_key: Array = []
var passage: Node3D
var passage_state: Array = []

var props: Array[Dictionary] = []
var swimmers: Array[Dictionary] = []
var elapsed := 0.0
var water_clock := 0.0
var water_speed := 1.0
var water_config: Dictionary = WaterProfile.DEFAULT.duplicate(true)
var light_layer := 0
var editing := false
var tank_waterline_cache := 2.4
var tank_full_wl_cache := 2.4
var tank_sand_y_cache := 0.08
var tank_height_cache := 2.5
var tank_wave_amp_cache := 0.0
var tank_box_cache := Rect2(-3.0, -1.5, 6.0, 3.0)
var tank_bed_cache: Dictionary = {}
var _water_surface_mats: Array[ShaderMaterial] = []
var _glass_mats: Array[ShaderMaterial] = []
var _fish_skim_ripples := PackedVector4Array()
var _prop_occluders: Array[Dictionary] = []

# Compatibility properties forwarded to modular sub-views
var custom_light_entries: Array[Dictionary]:
	get: return lighting_view.custom_light_entries if is_instance_valid(lighting_view) else ([] as Array[Dictionary])

var bubble_gizmo_entries: Array[Dictionary]:
	get: return bubble_view.entries if is_instance_valid(bubble_view) else ([] as Array[Dictionary])

func _ready() -> void:
	# Isolate per-tank lighting to an unoccupied VisualInstance3D layer bit (1..19).
	var occupied := 0
	for other in get_tree().get_nodes_in_group("shell_lamp_receivers"):
		if other.get_viewport() == get_viewport() and not other.is_queued_for_deletion():
			occupied |= other.light_layer
	for bit in range(1, 20):
		if not occupied & (1 << bit):
			light_layer = 1 << bit
			break
	if light_layer == 0:
		var fallback_bit := 1 + (get_tree().get_nodes_in_group("shell_lamp_receivers").size() % 19)
		light_layer = 1 << fallback_bit
	add_to_group("shell_lamp_receivers")
	var parent_mesh := get_parent() as MeshInstance3D
	parent_mesh.layers = light_layer | 1
	parent_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	lighting_view = LightingViewScript.new()
	lighting_view.setup(light_layer)
	add_child(lighting_view)

	bubble_view = BubbleViewScript.new()
	bubble_view.setup(light_layer)
	add_child(bubble_view)

	water_particles = WaterParticles.new()
	add_child(water_particles)

	set_process(false)

func set_selected_light(index: int, show_gizmos: bool = true) -> void:
	if is_instance_valid(lighting_view):
		lighting_view.editing = editing
		lighting_view.set_selected_light(index, show_gizmos)

func set_selected_bubble(index: int, show_gizmos: bool = true) -> void:
	if is_instance_valid(bubble_view):
		bubble_view.editing = editing
		bubble_view.set_selected_bubble(index, show_gizmos)

func _sync_back_lining(data: Dictionary, bed: Dictionary, box: Rect2, height: float, wl: float, illum: Dictionary, packed_lights: Dictionary = {}, base_light_on: bool = true) -> void:
	var route_dict: Dictionary = bed.get("passage", {})
	var want: bool = bool(water_config.get("enabled", true)) and bool(water_config.get("back_lining", false)) and str(data.design.get("kind", "")) == "rect" and route_dict.is_empty()
	if not want:
		if is_instance_valid(lining_root):
			lining_root.visible = false
		return
	var coverage := clampi(int(round(float(water_config.get("lining_coverage", 1)))), 0, 1)
	var radii_sig: Variant = data.design.get("radii", [0.0, 0.0, 0.0, 0.0])
	var geom_key := [box.position, box.size, height, radii_sig, coverage]
	if not is_instance_valid(lining_root) or geom_key != lining_key:
		if is_instance_valid(lining_root):
			remove_child(lining_root)
			lining_root.queue_free()
		lining_root = Node3D.new()
		lining_root.name = "OceanBackLining"
		add_child(lining_root)
		lining_mat = ShaderMaterial.new()
		lining_mat.shader = LINING_SHADER
		var h := maxf(height - 0.02, 0.1)
		var contour := Design.contour(data.design)
		var inset_polys := Geometry2D.offset_polygon(contour, -0.018, Geometry2D.JOIN_MITER)
		var lp: PackedVector2Array = inset_polys[0] if not inset_polys.is_empty() and inset_polys[0].size() >= 3 else contour
		var back_r := 0.0
		var front_r := 0.0
		if radii_sig is Array and radii_sig.size() == 4:
			back_r = maxf(float(radii_sig[0]), float(radii_sig[1]))
			front_r = maxf(float(radii_sig[2]), float(radii_sig[3]))
		var back_z := box.position.y + maxf(0.08, back_r + 0.02)
		var front_z := box.end.y - maxf(0.08, front_r + 0.02)
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		var n_pts := lp.size()
		for i in n_pts:
			var a := lp[i]
			var b := lp[(i + 1) % n_pts]
			var mid_z := (a.y + b.y) * 0.5
			if coverage == 0:
				# Back-only mode: cover ONLY the back (-Z) wall & back rounded corners, leaving left/right glass clear!
				if mid_z > back_z:
					continue
			else:
				# Three-sided mode: keep front viewing window & front rounded corners open; wrap back + left + right!
				if mid_z >= front_z:
					continue
			# Inward-facing quad (cull_back hides it from outside isometric/rear views while showing cleanly from front/inside)
			var v00 := Vector3(a.x, 0.01, a.y)
			var v10 := Vector3(b.x, 0.01, b.y)
			var v11 := Vector3(b.x, h, b.y)
			var v01 := Vector3(a.x, h, a.y)
			var inward_n := Vector3(a.y - b.y, 0.0, b.x - a.x).normalized()
			st.set_normal(inward_n); st.add_vertex(v00)
			st.set_normal(inward_n); st.add_vertex(v01)
			st.set_normal(inward_n); st.add_vertex(v11)
			st.set_normal(inward_n); st.add_vertex(v00)
			st.set_normal(inward_n); st.add_vertex(v11)
			st.set_normal(inward_n); st.add_vertex(v10)
		var mi := MeshInstance3D.new()
		mi.mesh = st.commit()
		mi.material_override = lining_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.layers = light_layer | 1
		lining_root.add_child(mi)
		lining_key = geom_key

	lining_root.visible = true
	var glow := clampf(float(water_config.get("surface_glow", 1.0)), 0.0, 2.0)
	var g_t := clampf(glow / 2.0, 0.0, 1.0)
	var eff_gain := float(illum.gain)
	var l_gain := clampf(0.015 + eff_gain * 0.985, 0.015, 2.8) if base_light_on else clampf(eff_gain, 0.0, 2.8)
	var l_bright := clampf(float(water_config.get("lining_brightness", 1.0)) * l_gain, 0.01 if base_light_on else 0.0, 3.2)
	var l_vig := clampf(float(water_config.get("lining_vignette", 0.35)), 0.0, 1.0)
	var upper: Color
	var mid: Color
	var lower: Color
	if bool(water_config.get("lining_custom_color", false)):
		upper = WaterProfile.as_color(water_config.get("lining_top_color", WaterProfile.DEFAULT.lining_top_color), Color("1d74a8"))
		lower = WaterProfile.as_color(water_config.get("lining_bottom_color", WaterProfile.DEFAULT.lining_bottom_color), Color("061c34"))
		mid = lower.lerp(upper, 0.52)
	else:
		var tint := WaterProfile.as_color(water_config.get("tint", WaterProfile.DEFAULT.tint), Color("2f829c"))
		var deep := WaterProfile.as_color(water_config.get("deep_scatter", WaterProfile.DEFAULT.deep_scatter), Color("0b2a42"))
		upper = deep.lerp(tint, 0.72) * lerpf(0.80, 1.15, g_t)
		mid = deep.lerp(tint, 0.46) * lerpf(0.72, 1.04, g_t)
		lower = deep.lerp(tint, 0.24) * lerpf(0.62, 0.94, g_t)
		if bool(illum.has_custom) and eff_gain > 0.02:
			var avg_c: Color = illum.avg_color
			upper = upper.lerp(upper * avg_c * 1.25, 0.35)
			mid = mid.lerp(mid * avg_c * 1.15, 0.25)
	lining_mat.set_shader_parameter("upper_color", upper)
	lining_mat.set_shader_parameter("mid_color", mid)
	lining_mat.set_shader_parameter("lower_color", lower)
	lining_mat.set_shader_parameter("lining_brightness", l_bright)
	lining_mat.set_shader_parameter("lining_vignette", l_vig)
	lining_mat.set_shader_parameter("tank_height", height)
	lining_mat.set_shader_parameter("waterline", wl)
	lining_mat.set_shader_parameter("wave_amp_m", tank_wave_amp_cache)
	lining_mat.set_shader_parameter("surface_ripple", float(water_config.get("ripple", WaterProfile.DEFAULT.ripple)))
	lining_mat.set_shader_parameter("full_height_backing", bool(water_config.get("lining_custom_color", false)))
	lining_mat.set_shader_parameter("half_xz", Vector2(maxf(box.size.x * 0.5, 0.2), maxf(box.size.y * 0.5, 0.2)))
	lining_mat.set_shader_parameter("tank_origin_world", global_position if is_inside_tree() else Vector3.ZERO)
	var use_custom_lining := bool(illum.has_custom) and int(packed_lights.get("count", 0)) > 0
	lining_mat.set_shader_parameter("custom_light_count", int(packed_lights.get("count", 0)) if use_custom_lining else 0)
	if use_custom_lining:
		lining_mat.set_shader_parameter("custom_light_pos", packed_lights.pos)
		lining_mat.set_shader_parameter("custom_light_dir", packed_lights.dir)
		lining_mat.set_shader_parameter("custom_light_col", packed_lights.col)
		lining_mat.set_shader_parameter("custom_light_cone", packed_lights.cone)

func _sync_water_surface_materials(surf_glow: float, eff_gain: float, wl: float, bed_y: float, has_custom_lights: bool = false, base_light_on: bool = true, packed_lights: Dictionary = {}) -> void:
	_water_surface_mats.clear()
	_glass_mats.clear()
	var parent_mesh := get_parent() as MeshInstance3D
	if parent_mesh == null or parent_mesh.mesh == null:
		return
	var floor_c := 0.06 if base_light_on else 0.0
	var floor_l := 0.03 if base_light_on else 0.0
	var gain_mul := lerpf(floor_c, 0.56, clampf(eff_gain * 0.45, 0.0, 1.0)) if has_custom_lights else clampf(floor_l + eff_gain * (1.0 - floor_l), floor_l, 2.2)
	var ceil_bright := clampf(surf_glow * gain_mul, 0.03 if base_light_on else 0.0, 2.2)
	var finished_cls := preload("FinishedShell.gd")
	for s in parent_mesh.mesh.get_surface_count():
		var sm := parent_mesh.mesh.surface_get_material(s) as ShaderMaterial
		if sm == null:
			continue
		if sm.shader == finished_cls.GLASS_SHADER:
			finished_cls.apply_glass_water_params(sm, water_config, wl, bed_y, ceil_bright, tank_height_cache)
			sm.set_shader_parameter("wave_clock", water_clock)
			sm.set_shader_parameter("tank_bounds", Vector4(tank_box_cache.position.x, tank_box_cache.position.y, tank_box_cache.end.x, tank_box_cache.end.y))
			if bool(sm.get_shader_parameter("water")):
				if not packed_lights.is_empty():
					sm.set_shader_parameter("custom_light_count", int(packed_lights.count))
					sm.set_shader_parameter("custom_light_pos", packed_lights.pos)
					sm.set_shader_parameter("custom_light_dir", packed_lights.dir)
					sm.set_shader_parameter("custom_light_col", packed_lights.col)
					sm.set_shader_parameter("custom_light_cone", packed_lights.cone)
				else:
					sm.set_shader_parameter("custom_light_count", 0)
				_water_surface_mats.append(sm)
			else:
				_glass_mats.append(sm)
		elif sm.shader == finished_cls.SUBSTRATE_WET_SHADER:
			finished_cls.apply_substrate_water_params(sm, water_config, wl, eff_gain, 1.0 if base_light_on else 0.0)

func _update_surface_ripples() -> void:
	if is_instance_valid(bubble_view):
		bubble_view.update_surface_ripples(_water_surface_mats, bool(water_config.get("enabled", true)), water_clock, _fish_skim_ripples)

func sync(data: Dictionary, bed: Dictionary) -> void:
	var route: Dictionary = bed.get("passage", {})
	if [route, data.design] != passage_state:
		if is_instance_valid(passage):
			remove_child(passage)
			passage.queue_free()
		passage = preload("ShellPassageView.gd").new()
		add_child(passage)
		passage.build(route, data.design, editing)
		for mesh: MeshInstance3D in passage.find_children("*", "MeshInstance3D", true, false):
			mesh.layers = light_layer | 1
		passage_state = [route.duplicate(true), data.design.duplicate(true)]

	var box := Interior.bounds(data.design)
	var path := Design.contour(data.design)
	var height: float = data.design.height
	var full_wl := Interior.waterline(height)
	var wl := Interior.effective_waterline(height, bed)
	var sand_y := 0.04 if str(bed.get("substrate", "fine_sand")) == "bare" else float(bed.depth_cm) * .01
	var half_xz := Vector2(maxf(box.size.x * .5, 0.5), maxf(box.size.y * .5, 0.5))
	tank_waterline_cache = wl
	tank_full_wl_cache = full_wl
	tank_sand_y_cache = sand_y
	tank_height_cache = height
	tank_box_cache = box
	tank_bed_cache = bed

	water_config = WaterProfile.from_shell_interior(bed)
	water_speed = clampf(float(water_config.get("current_speed", 1.0)), 0.2, 2.5)
	tank_wave_amp_cache = WaterProfile.wave_amp_meters(water_config, wl, height)
	var surf_glow := clampf(float(water_config.get("surface_glow", 1.0)), 0.0, 2.0)

	# 1. Lighting sub-view (default skylight or 0..6 custom lamps + spill)
	var base_light_on := LightingRig.base_light_enabled(bed)
	var amb_gain := 1.0 if base_light_on else 0.0
	var illum: Dictionary = lighting_view.sync(bed, water_config, box, height, editing)
	var eff_gain := float(illum.gain)

	# 2. Props & Fish reconciliation
	reconcile(props, bed.get("props", []), false)
	reconcile(swimmers, bed.get("fish", []), true)
	for entry in props:
		entry.root.transform = Interior.prop_pose(entry.item, box, path, bed, height, entry.bounds)
		if entry.get("rooted", false) or bool(entry.item.get("algae", false)):
			for mesh: MeshInstance3D in entry.root.find_children("*", "MeshInstance3D", true, false):
				if entry.get("rooted", false):
					mesh.set_instance_shader_parameter("current_speed", water_speed)
				mesh.set_instance_shader_parameter("ambient_base_gain", amb_gain)
		if entry.has("optics"):
			PropOptics.sync_tank_water(entry.optics, water_config, wl, sand_y, tank_wave_amp_cache, water_clock, global_position if is_inside_tree() else Vector3.ZERO, eff_gain, base_light_on)
	_rebuild_prop_occluders()

	# 3. Ocean back-lining & shell water ceiling / optical glass / wettable substrate materials
	var packed_lights: Dictionary = lighting_view.pack_shader_lights(bed, box, height, eff_gain)
	_sync_back_lining(data, bed, box, height, wl, illum, packed_lights, base_light_on)
	_sync_water_surface_materials(surf_glow, eff_gain, wl, sand_y, bool(illum.has_custom), base_light_on, packed_lights)

	# 4. GPU water particles & Mie-lit bubbles + physical bubble hardware & surface ripples
	var raw_bubbles: Array = bed.get("bubbles", [])
	var raw_fx: Dictionary = bed.get("bubble_fx", {})
	if is_instance_valid(water_particles):
		var p_low := maxf(sand_y + 0.06, 0.06)
		var p_h := maxf(wl - p_low - 0.05, 0.1)
		var p_box := AABB(Vector3(box.position.x + 0.06, p_low, box.position.y + 0.06), Vector3(maxf(box.size.x - 0.12, 0.1), p_h, maxf(box.size.y - 0.12, 0.1)))
		water_particles.sync_config(p_box, water_config, str(data.design.get("kind", "")) == "ellipse", raw_bubbles, eff_gain, illum.avg_color, raw_fx)
		water_particles.sync_lights(int(packed_lights.count), packed_lights.pos, packed_lights.dir, packed_lights.col, packed_lights.cone)

	bubble_view.sync(raw_bubbles, raw_fx, box, sand_y, wl, editing)
	_update_surface_ripples()

	# 5. Fish underwater optics & C# patrol solver (strictly clamped below effective waterline)
	var bed_top := sand_y
	for h in bed.get("heights", []):
		bed_top = maxf(bed_top, sand_y + float(h) * full_wl)
	var sub_kind := str(bed.get("substrate", "fine_sand"))
	var bed_bounce_col := Color("d8d0b8")
	if sub_kind in ["reef_rock_bed", "aquasoil_dark"]:
		bed_bounce_col = Color("2e4458")
	elif sub_kind in ["coral_coarse_sand", "crushed_shell_sand", "white_sand_reef_mix", "river_gravel"]:
		bed_bounce_col = Color("b2ae9c")
	for entry in swimmers:
		var p := box.position + box.size * Vector2(entry.item.u, entry.item.v)
		var local_fy := Interior.floor_y(Vector2(entry.item.u, entry.item.v), bed, height)
		var d_m := float(entry.get("dorsal_m", entry.length * 0.14))
		var v_m := float(entry.get("ventral_m", entry.length * 0.11))
		var safe_max_y := wl - d_m - 0.025
		var safe_min_y := local_fy + v_m + 0.015
		var custom_yf := float(entry.item.get("y_frac", -1.0))
		var spawn_y := lerpf(safe_min_y, safe_max_y, clampf(custom_yf, 0.05, 0.92)) if (custom_yf >= 0.0 and safe_min_y <= safe_max_y) else (lerpf(minf(bed_top, safe_max_y), safe_max_y, 0.54) if safe_min_y <= safe_max_y else lerpf(local_fy, wl, 0.50))
		entry.center = Vector3(p.x, clampf(spawn_y, minf(safe_min_y, safe_max_y), maxf(safe_min_y, safe_max_y)), p.y)
		entry.radius = minf(Interior.clearance(p, path) - entry.length * .61, entry.length * 1.4)
		if entry.has("optics"):
			FishOptics.sync_tank_water(entry.optics, water_config, wl, sand_y, water_clock, global_position, half_xz, bed_bounce_col, eff_gain, base_light_on, global_basis)

	var patrol_wl := maxf(sand_y + 0.15, wl - tank_wave_amp_cache * 0.65)
	_sync_patrol(path, box, bed, route, patrol_wl, full_wl, sand_y)
	_sync_mega_schools(path, box, bed, patrol_wl, sand_y, eff_gain, base_light_on)
	_sync_mesh_layers(base_light_on)

	var has_mega: bool = mega_solver != null and int(mega_solver.GetTotalFishCount()) > 0
	var active: bool = bool(water_config.get("enabled", true)) or (not swimmers.is_empty()) or has_mega or (is_instance_valid(water_particles) and water_particles.visible) or bool(lighting_view.has_active_spill()) or (is_instance_valid(lining_root) and lining_root.visible)
	set_process(active)
	if active:
		_process(0.0)

func _sync_patrol(path: PackedVector2Array, box: Rect2, bed: Dictionary, route: Dictionary, wl: float, full_wl: float, sand_y: float) -> void:
	if swimmers.is_empty():
		if patrol_solver != null:
			patrol_solver.ClearFish()
		_patrol_roster_sig.clear()
		return
	if patrol_solver == null:
		patrol_solver = PatrolSolver.new()

	# Scale terrain fractions by full_wl / wl so FishPatrolSolver.FloorY matches physical dunes at any water_level.
	var height_scale := full_wl / maxf(wl, 0.2)
	var packed_heights := PackedFloat32Array()
	for h in bed.get("heights", []):
		packed_heights.append(clampf(float(h) * height_scale, -1.0, 1.0))
	patrol_solver.ConfigureTank(path, wl, sand_y, str(bed.get("substrate", "")) == "bare", packed_heights, Interior.GRID, box)

	var seg_list: Array = []
	var room_list: Array = []
	if not route.is_empty():
		var pts := Passage.points(route)
		for i in maxi(0, pts.size() - 1):
			seg_list.append({
				"a": pts[i],
				"b": pts[i + 1],
				"r_a": Passage.node_radius(route, i),
				"r_b": Passage.segment_width(route, i) * 0.5,
				"wall_height": Passage.WALL_HEIGHT,
			})
		for room in route.get("rooms", []):
			var node_idx := int(room.get("node", 0))
			if node_idx >= 0 and node_idx < pts.size():
				room_list.append({
					"center": pts[node_idx],
					"radius": float(room.get("radius", 1.8)),
					"wall_height": Passage.WALL_HEIGHT,
				})
	patrol_solver.SetPassage(seg_list, room_list)

	var prop_obs: Array = []
	for p_entry in props:
		prop_obs.append({
			"transform": p_entry.root.transform,
			"bounds": p_entry.bounds,
			"soft": bool(p_entry.get("rooted", false)),
			"id": str(p_entry.item.get("id", "")),
		})
	patrol_solver.SetProps(prop_obs)

	var sig: Array = []
	for entry in swimmers:
		sig.append(entry.root.get_instance_id())
	if sig == _patrol_roster_sig:
		return
	_patrol_roster_sig = sig

	patrol_solver.ClearFish()
	for idx in swimmers.size():
		var entry := swimmers[idx]
		var prof: Dictionary = profiles.get(entry.item.id, {})
		var meta: Dictionary = prof.get("locomotion_meta", {})
		var start_pos: Vector3 = entry.root.position if entry.get("patrol_live", false) else entry.center
		var group_id := str(entry.item.get("school", entry.item.get("stock", "")))
		var solver_idx: int = patrol_solver.AddFish({
			"species": str(entry.item.id),
			"length_m": float(entry.length),
			"ventral_m": float(entry.get("ventral_m", float(entry.length) * 0.11)),
			"dorsal_m": float(entry.get("dorsal_m", float(entry.length) * 0.16)),
			"nose_m": float(entry.get("nose_m", float(entry.length) * 0.10)),
			"tail_m": float(entry.get("tail_m", float(entry.length) * 0.88)),
			"half_width_m": float(entry.get("half_width_m", clampf(0.025 + float(entry.length) * 0.125, 0.032, 3.40))),
			"pos": start_pos,
			"yaw": float(entry.phase),
			"group_id": group_id,
			"locomotion_meta": meta,
			"seed": 4096 + idx * 73 + int(round(float(entry.item.get("u", 0.5)) * 1000.0)),
		})
		entry.patrol_index = solver_idx
		entry.patrol_live = true
		var sp_bl := float(meta.get("speed_bl_s", {}).get("cruise", 0.85))
		entry.cruise_speed = clampf(sp_bl * float(entry.length), 0.12, 2.2)

func _sync_mesh_layers(base_light_on: bool) -> void:
	var target_mask := (light_layer | 1) if base_light_on else light_layer
	var parent_mesh := get_parent() as MeshInstance3D
	if parent_mesh != null:
		parent_mesh.layers = target_mask
	if is_instance_valid(lining_root):
		for mi: MeshInstance3D in lining_root.find_children("*", "MeshInstance3D", true, false):
			mi.layers = target_mask
	if is_instance_valid(passage):
		# Dry visitor tunnel walkway always receives hall lighting (layer 1) in addition to tank light_layer
		for mi: MeshInstance3D in passage.find_children("*", "MeshInstance3D", true, false):
			mi.layers = light_layer | 1
	for entry in props:
		if is_instance_valid(entry.root):
			for mi: MeshInstance3D in entry.root.find_children("*", "MeshInstance3D", true, false):
				mi.layers = target_mask
	for entry in swimmers:
		if is_instance_valid(entry.root):
			for mi: MeshInstance3D in entry.root.find_children("*", "MeshInstance3D", true, false):
				mi.layers = target_mask
	if is_instance_valid(mega_school_root):
		for mmi: MultiMeshInstance3D in mega_school_root.find_children("*", "MultiMeshInstance3D", true, false):
			mmi.layers = target_mask
	if is_instance_valid(bubble_view):
		for e in bubble_view.entries:
			if e.has("hardware") and is_instance_valid(e.hardware):
				for mi: MeshInstance3D in e.hardware.find_children("*", "MeshInstance3D", true, false):
					mi.layers = target_mask

func _sync_mega_schools(path: PackedVector2Array, box: Rect2, bed: Dictionary, wl: float, sand_y: float, eff_gain: float = 1.0, base_light_on: bool = true) -> void:
	var specs: Array = bed.get("mega_schools", [])
	if specs.is_empty():
		if is_instance_valid(mega_school_root):
			for mc in mega_school_root.get_children():
				mc.queue_free()
		mega_school_mats.clear()
		if mega_solver != null:
			mega_solver.ClearSchools()
		_mega_school_sig.clear()
		return
	if factory == null:
		factory = Factory.new()
	if profiles.is_empty():
		profiles = factory.load_profiles()
	if not is_instance_valid(mega_school_root):
		mega_school_root = Node3D.new()
		mega_school_root.name = "MegaSchools"
		add_child(mega_school_root)
	if mega_solver == null:
		mega_solver = MegaSchoolSolver.new()
	mega_solver.ConfigureTank(box, wl, sand_y, path)
	var prop_obs: Array = []
	for p_entry in props:
		prop_obs.append({
			"transform": p_entry.root.transform,
			"bounds": p_entry.bounds,
			"soft": bool(p_entry.get("rooted", false)),
			"id": str(p_entry.item.get("id", "")),
		})
	mega_solver.SetProps(prop_obs)
	var sig := [box.position, box.size, snappedf(wl, 0.02), snappedf(sand_y, 0.02), JSON.stringify(specs)]
	if sig != _mega_school_sig:
		_mega_school_sig = sig
		for mc in mega_school_root.get_children():
			mc.queue_free()
		mega_school_mats.clear()
		mega_solver.ClearSchools()
		for mspec in specs:
			if mspec is Dictionary:
				_add_mega_school(mspec, box, wl, sand_y)
	var top_col := WaterProfile.as_color(water_config.get("shaft_color", "88ceff"))
	var deep_col := WaterProfile.as_color(water_config.get("deep_scatter", "052e8c"))
	var c_col := WaterProfile.as_color(water_config.get("caustic_color", "a4dcff"))
	var c_str := float(water_config.get("caustics", 0.62)) if bool(water_config.get("enabled", true)) else 0.0
	var mega_lg := pow(clampf(eff_gain, 0.0, 2.2), 0.58) if eff_gain > 0.0001 else 0.0
	for sm in mega_school_mats:
		if sm != null:
			sm.set_shader_parameter("tank_origin_y", global_position.y if is_inside_tree() else 0.0)
			sm.set_shader_parameter("waterline", wl)
			sm.set_shader_parameter("sand_y", sand_y)
			sm.set_shader_parameter("top_water_light", top_col)
			sm.set_shader_parameter("side_water_ambient", deep_col)
			sm.set_shader_parameter("caustic_color", c_col)
			sm.set_shader_parameter("caustic_strength", c_str)
			sm.set_shader_parameter("light_gain", mega_lg if not base_light_on else clampf(0.05 + mega_lg * 0.95, 0.05, 2.2))
			sm.set_shader_parameter("ambient_base_gain", 1.0 if base_light_on else 0.0)

func _add_mega_school(spec: Dictionary, box: Rect2, wl: float, sand_y: float) -> void:
	var species := str(spec.get("id", "sardine"))
	if not profiles.has(species) or mega_solver == null:
		return
	var prof: Dictionary = profiles[species]
	var file: String = factory.model_path(species)
	var rel = factory._release(file, species)
	var model: Node3D = factory._open(file, species, rel)
	if model == null:
		return
	factory._prepare_model(model, species, rel)
	var meshes := model.find_children("*", "MeshInstance3D", true, false)
	if meshes.is_empty():
		model.free()
		return
	var src_mi := meshes[0] as MeshInstance3D
	if src_mi == null or src_mi.mesh == null:
		model.free()
		return
	var mesh_copy: Mesh = src_mi.mesh.duplicate()
	var raw_len := maxf(0.05, mesh_copy.get_aabb().size.x)
	var mesh_scale := clampf(1.0 / raw_len, 0.05, 20.0)
	var orig_mat := src_mi.get_active_material(0) as BaseMaterial3D
	var sm := ShaderMaterial.new()
	sm.shader = MegaSchoolShader
	var head_sign := float(prof.get("head_sign", 1.0))
	sm.set_shader_parameter("head_sign", head_sign)
	if orig_mat != null:
		sm.set_shader_parameter("has_albedo_tex", orig_mat.albedo_texture != null)
		if orig_mat.albedo_texture != null:
			sm.set_shader_parameter("albedo_tex", orig_mat.albedo_texture)
		sm.set_shader_parameter("albedo_tint", orig_mat.albedo_color)
		var has_n := orig_mat.normal_enabled and orig_mat.normal_texture != null
		sm.set_shader_parameter("has_normal_tex", has_n)
		if has_n:
			sm.set_shader_parameter("normal_tex", orig_mat.normal_texture)
		var orm_tex: Texture2D = orig_mat.roughness_texture if orig_mat.roughness_texture != null else orig_mat.metallic_texture
		sm.set_shader_parameter("has_orm_tex", orm_tex != null)
		if orm_tex != null:
			sm.set_shader_parameter("orm_tex", orm_tex)
		if orig_mat.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
			sm.set_shader_parameter("alpha_scissor", orig_mat.alpha_scissor_threshold)
	model.free()
	mega_school_mats.append(sm)
	var mm := MultiMesh.new()
	mm.mesh = mesh_copy
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.material_override = sm
	mmi.layers = light_layer | 1
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.custom_aabb = AABB(
		Vector3(box.position.x - 2.0, 0.0, box.position.y - 2.0),
		Vector3(box.size.x + 4.0, wl + 2.0, box.size.y + 4.0)
	)
	mega_school_root.add_child(mmi)
	var length_m := clampf(float(prof.get("real_length_cm", 22.0)) / 100.0, 0.05, 1.2)
	var y_lo := clampf(float(spec.get("y_min", sand_y + 0.45)), sand_y + 0.20, maxf(sand_y + 0.35, wl - 0.35))
	var y_hi := clampf(float(spec.get("y_max", wl - 0.45)), y_lo + 0.15, maxf(y_lo + 0.25, wl - 0.15))
	var off_arr = spec.get("offset", [0.0, (y_lo + y_hi) * 0.5, 0.0])
	var ox := float(off_arr[0]) if off_arr is Array and off_arr.size() >= 3 else 0.0
	var oy := float(off_arr[1]) if off_arr is Array and off_arr.size() >= 3 else (y_lo + y_hi) * 0.5
	var oz := float(off_arr[2]) if off_arr is Array and off_arr.size() >= 3 else 0.0
	var center := Vector3(
		clampf(box.get_center().x + ox, box.position.x + 0.8, box.end.x - 0.8),
		clampf(oy, y_lo, y_hi),
		clampf(box.get_center().y + oz, box.position.y + 0.8, box.end.y - 0.8)
	)
	var lm: Dictionary = prof.get("locomotion_meta", {})
	var sp_bl := float(lm.get("speed_bl_s", {}).get("cruise", 2.0))
	var cruise := clampf(sp_bl * length_m * 0.85, 0.22, 1.05)
	mega_solver.AddSchool({
		"species": species,
		"count": int(spec.get("count", 200)),
		"length_m": length_m,
		"mesh_scale": mesh_scale,
		"head_sign": head_sign,
		"cruise_speed": cruise,
		"style": str(spec.get("style", "baitball")),
		"center": center,
		"orbit_rx": clampf(float(spec.get("orbit_rx", box.size.x * 0.34)), 0.6, box.size.x * 0.44),
		"orbit_rz": clampf(float(spec.get("orbit_rz", box.size.y * 0.30)), 0.5, box.size.y * 0.42),
		"orbit_y_min": y_lo,
		"orbit_y_max": y_hi,
		"orbit_phase": float(spec.get("phase", 0.0)),
		"swirl_sign": float(spec.get("swirl", 1.0)),
		"multi_mesh": mm,
	})

func reconcile(entries: Array[Dictionary], items: Array, fish: bool) -> void:
	var remaining := entries.duplicate()
	entries.clear()
	for item in items:
		var index := remaining.find_custom(func(e): return e.item == item)
		if index >= 0:
			entries.append(remaining.pop_at(index))
			continue
		var entry := make_fish(item, entries.size()) if fish else make_prop(item)
		if not entry.is_empty():
			entries.append(entry)
	for old in remaining:
		old.root.hide()
		old.root.queue_free()

func resume_fish_from(other: Node3D) -> void:
	if other == null or other.patrol_solver == null or patrol_solver == null:
		return
	var other_pos: PackedVector3Array = other.patrol_solver.GetPositions()
	var remaining: Array = other.swimmers.duplicate()
	var moved := false
	for entry in swimmers:
		var index := remaining.find_custom(func(e): return e.item == entry.item)
		if index >= 0:
			var src: Dictionary = remaining.pop_at(index)
			var src_idx := int(src.get("patrol_index", -1))
			if src_idx >= 0 and src_idx < other_pos.size():
				entry.root.position = other_pos[src_idx]
				entry.patrol_live = true
				moved = true
	if moved:
		_patrol_roster_sig.clear()

func make_prop(item: Dictionary) -> Dictionary:
	var asset: Dictionary = Interior.assets()[item.id]
	var model: Node3D = (load(asset.model) as PackedScene).instantiate()
	var anchor := Node3D.new()
	add_child(anchor)
	anchor.add_child(model)
	var box := AABB()
	var first := true
	var is_rooted := asset.has("rooted_current")
	for child: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		child.layers = light_layer | 1
		var cname := child.name.to_lower()
		if cname.contains("lod0"):
			child.visibility_range_begin = 0.0
			child.visibility_range_end = 26.0
			child.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_DISABLED
		elif cname.contains("lod1"):
			child.visibility_range_begin = 26.0
			child.visibility_range_end = 54.0
			child.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_DISABLED
		elif cname.contains("lod2"):
			child.visibility_range_begin = 54.0
			child.visibility_range_end = 200.0
			child.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_DISABLED
		if is_rooted:
			Current.apply(child, asset.rooted_current)
			child.set_instance_shader_parameter("current_speed", water_speed)
		var extent: AABB = (anchor.global_transform.affine_inverse() * child.global_transform) * child.get_aabb()
		box = extent if first else box.merge(extent)
		first = false
	if item.get("algae", false) and Interior.supports_algae(item.id):
		for mesh: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
			Algae.apply(mesh)
	var factor := 1.0 / maxf(.001, box.size[box.size.max_axis_index()])
	var original_transform := model.transform
	model.scale *= factor
	model.position -= Vector3(box.get_center().x, box.position.y, box.get_center().z) * factor
	var prop_optics := PropOptics.wrap_model(anchor)
	return {"item": item, "root": anchor, "bounds": (model.transform * original_transform.affine_inverse()) * box, "rooted": is_rooted, "optics": prop_optics}

func _rebuild_prop_occluders() -> void:
	_prop_occluders.clear()
	var cands: Array[Dictionary] = []
	for entry in props:
		if bool(entry.get("rooted", false)):
			continue
		var root_node: Node3D = entry.root
		if not is_instance_valid(root_node):
			continue
		var b: AABB = entry.bounds
		var xform: Transform3D = root_node.transform
		var sx := xform.basis.x.length()
		var sy := xform.basis.y.length()
		var sz := xform.basis.z.length()
		var hx := maxf(0.06, b.size.x * sx * 0.44)
		var hy := maxf(0.06, b.size.y * sy * 0.45)
		var hz := maxf(0.06, b.size.z * sz * 0.44)
		var vol := hx * hy * hz
		if maxf(hx, maxf(hy, hz)) < 0.14 or vol < 0.004:
			continue
		var world_center: Vector3 = xform * b.get_center()
		var yaw := xform.basis.orthonormalized().get_euler().y
		cands.append({
			"vol": vol,
			"cy": Vector4(world_center.x, world_center.y, world_center.z, yaw),
			"hs": Vector4(hx, hy, hz, 0.22),
		})
	cands.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a.vol) > float(b.vol))
	for i in mini(cands.size(), 14):
		_prop_occluders.append(cands[i])

func get_water_occluders() -> Dictionary:
	# Combines top 12 solid props (hs.w > 0 -> overhang shadow + radial ground contact AO)
	# and up to 20 live swimming fish (hs.w < 0 -> PCSS distance-softened fish shadows) into 32 tank-local
	# oriented ellipsoids used by unified TankWaterVolumeBox.
	var cy_arr := PackedVector4Array()
	var hs_arr := PackedVector4Array()
	cy_arr.resize(32)
	hs_arr.resize(32)
	var n := 0
	for p_occ in _prop_occluders:
		if n >= 12:
			break
		cy_arr[n] = p_occ.cy
		hs_arr[n] = p_occ.hs
		n += 1

	var fish_cands: Array[Dictionary] = []
	for entry in swimmers:
		var root_node: Node3D = entry.root
		if not is_instance_valid(root_node):
			continue
		var length_m := float(entry.get("length", 0.4))
		if length_m < 0.06:
			continue
		var pos := root_node.position
		var yaw := root_node.basis.orthonormalized().get_euler().y
		var axial_len := float(entry.get("nose_m", length_m * 0.12)) + float(entry.get("tail_m", length_m * 0.88))
		var hx := clampf(maxf(length_m, axial_len) * 0.46, 0.04, 13.5)
		var hy := clampf((float(entry.get("dorsal_m", length_m * 0.14)) + float(entry.get("ventral_m", length_m * 0.11))) * 0.48, 0.025, 2.8)
		var hz := clampf(float(entry.get("half_width_m", length_m * 0.14)) * 0.94, 0.025, 5.5)
		fish_cands.append({
			"len": length_m,
			"cy": Vector4(pos.x, pos.y, pos.z, yaw),
			"hs": Vector4(hx, hy, hz, -0.26),
		})
	fish_cands.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a.len) > float(b.len))
	for i in mini(fish_cands.size(), 32 - n):
		cy_arr[n] = fish_cands[i].cy
		hs_arr[n] = fish_cands[i].hs
		n += 1

	return {"count": n, "centers_yaw": cy_arr, "half_soft": hs_arr}

func make_fish(item: Dictionary, index: int) -> Dictionary:
	if factory == null:
		factory = Factory.new()
	if profiles.is_empty():
		profiles = factory.load_profiles()
	var length_m := Interior.length_m(item.id)
	var phase := fmod(index * 2.4 + item.u * 7.0, TAU)
	var rig: Dictionary = factory.create_display(self, item.id, length_m, profiles[item.id], Vector3.ZERO, phase)
	if rig.is_empty():
		return {}
	for mesh: MeshInstance3D in rig.model.find_children("*", "MeshInstance3D", true, false):
		mesh.layers = light_layer | 1
	var trans_on := bool(water_config.get("fish_translucency", true))
	var v_ext := _measure_vertical_extents(rig, length_m)
	var adapter := MotionAdapter.new()
	var init_dir := Vector3(cos(phase), 0.0, -sin(phase))
	var adapter_ok := bool(adapter.configure(rig.controller, init_dir).get("ok", false))
	var axial: Vector3 = adapter.measure_axial_extents(length_m) if adapter_ok else Vector3(length_m * 0.10, length_m * 0.88, clampf(0.025 + length_m * 0.125, 0.032, 3.40))
	return {
		"item": item,
		"root": rig.carrier,
		"controller": rig.controller,
		"adapter": adapter if adapter_ok else null,
		"length": length_m,
		"ventral_m": v_ext.x,
		"dorsal_m": v_ext.y,
		"nose_m": axial.x,
		"tail_m": axial.y,
		"half_width_m": axial.z,
		"sign": rig.profile.head_sign,
		"phase": phase,
		"cruise_speed": 0.45,
		"patrol_index": -1,
		"patrol_live": false,
		"optics": FishOptics.wrap_model(rig.model, item.id, 3.0, 0.05, trans_on),
	}

static func _measure_vertical_extents(rig: Dictionary, length_m: float) -> Vector2:
	# Returns Vector2(ventral_m, dorsal_m) measured directly from the 3D fish AABB relative to carrier origin.
	var min_y := INF
	var max_y := -INF
	var inv_carrier: Transform3D = rig.carrier.global_transform.affine_inverse()
	for m: MeshInstance3D in rig.model.find_children("*", "MeshInstance3D", true, false):
		var a: AABB = (inv_carrier * m.global_transform) * m.get_aabb()
		min_y = minf(min_y, a.position.y)
		max_y = maxf(max_y, a.end.y)
	var ventral_m := maxf(0.025, length_m * 0.11) if (not is_finite(min_y) or min_y >= 0.0) else clampf(-min_y * 0.96, 0.02, length_m * 0.36)
	var dorsal_m := maxf(0.035, length_m * 0.16) if (not is_finite(max_y) or max_y <= 0.0) else clampf(max_y * 1.06, 0.03, length_m * 0.45)
	return Vector2(ventral_m, dorsal_m)

func _process(delta: float) -> void:
	if not is_visible_in_tree():
		return
	elapsed += delta
	water_clock += minf(delta, 0.05) * water_speed
	for sm in _water_surface_mats:
		if sm != null:
			sm.set_shader_parameter("wave_clock", water_clock)
	for gm in _glass_mats:
		if gm != null:
			gm.set_shader_parameter("wave_clock", water_clock)
	if is_instance_valid(water_particles):
		water_particles.advance(delta)
	if is_instance_valid(lining_root) and lining_root.visible and lining_mat != null:
		lining_mat.set_shader_parameter("clock", water_clock)
		lining_mat.set_shader_parameter("tank_origin_world", global_position)
	for entry in props:
		if entry.has("optics"):
			PropOptics.set_clock_and_origin(entry.optics, water_clock, global_position)
	if is_instance_valid(lighting_view):
		lighting_view.advance_spill(water_clock)
	var step_dt := minf(delta, 0.05)
	var has_mega: bool = mega_solver != null and int(mega_solver.GetTotalFishCount()) > 0
	if swimmers.is_empty():
		_fish_skim_ripples = PackedVector4Array()
		_update_surface_ripples()
		if has_mega:
			mega_solver.SetHeroObstacles(PackedVector3Array(), PackedVector3Array(), PackedFloat32Array(), PackedFloat32Array())
			if step_dt > 0.0:
				mega_solver.Step(step_dt)
			for sm in mega_school_mats:
				if sm != null:
					sm.set_shader_parameter("clock", water_clock)
					sm.set_shader_parameter("tank_origin_y", global_position.y)
		return

	if patrol_solver != null and step_dt > 0.0:
		patrol_solver.Step(step_dt)
	var positions: PackedVector3Array = patrol_solver.GetPositions() if patrol_solver != null else PackedVector3Array()
	var velocities: PackedVector3Array = patrol_solver.GetVelocities() if patrol_solver != null else PackedVector3Array()
	var forwards: PackedVector3Array = patrol_solver.GetForwards() if patrol_solver != null else PackedVector3Array()
	var bank_rolls: PackedFloat32Array = patrol_solver.GetBankRolls() if patrol_solver != null else PackedFloat32Array()
	var gait_drives: PackedFloat32Array = patrol_solver.GetGaitDrives() if patrol_solver != null else PackedFloat32Array()
	var cruise_speeds: PackedFloat32Array = patrol_solver.GetCruiseSpeeds() if patrol_solver != null else PackedFloat32Array()
	var rest_factors: PackedFloat32Array = patrol_solver.GetRestFactors() if patrol_solver != null else PackedFloat32Array()

	if has_mega:
		var hero_lens := PackedFloat32Array()
		var hero_hws := PackedFloat32Array()
		var hero_noses := PackedFloat32Array()
		var hero_tails := PackedFloat32Array()
		hero_lens.resize(positions.size())
		hero_hws.resize(positions.size())
		hero_noses.resize(positions.size())
		hero_tails.resize(positions.size())
		for entry in swimmers:
			var hi := int(entry.get("patrol_index", -1))
			if hi >= 0 and hi < positions.size():
				var l := float(entry.length)
				hero_lens[hi] = l
				hero_hws[hi] = float(entry.get("half_width_m", l * 0.14))
				hero_noses[hi] = float(entry.get("nose_m", l * 0.10))
				hero_tails[hi] = float(entry.get("tail_m", l * 0.88))
		mega_solver.SetHeroObstaclesDetailed(positions, forwards, hero_lens, hero_hws, hero_noses, hero_tails)
		if step_dt > 0.0:
			mega_solver.Step(step_dt)
		for sm in mega_school_mats:
			if sm != null:
				sm.set_shader_parameter("clock", water_clock)
				sm.set_shader_parameter("tank_origin_y", global_position.y)

	if is_instance_valid(water_particles) and step_dt > 0.0:
		_fish_skim_ripples = water_particles.emit_fish_wake_bubbles(swimmers, positions, velocities, forwards, bank_rolls, gait_drives, tank_waterline_cache, step_dt)
	_update_surface_ripples()

	for entry in swimmers:
		if entry.has("optics"):
			FishOptics.set_clock(entry.optics, water_clock)
			FishOptics.set_tank_origin(entry.optics, global_position, global_basis)
		var idx := int(entry.get("patrol_index", -1))
		if idx >= 0 and idx < positions.size():
			var pos := positions[idx]
			var vel := velocities[idx]
			var fwd := forwards[idx]
			var bank := bank_rolls[idx]
			var drive := gait_drives[idx]
			var rest_f := rest_factors[idx] if idx < rest_factors.size() else 0.0
			var adapter = entry.get("adapter")
			if adapter != null:
				if step_dt > 0.0:
					# Couple visual stroke cadence to real displacement so a temporarily turning/cornered fish never flaps on a treadmill!
					var prev_p: Vector3 = entry.get("last_path_pos", pos)
					var real_spd := pos.distance_to(prev_p) / step_dt
					entry["last_path_pos"] = pos
					var rep_spd := vel.length()
					var obs_dir := (vel / rep_spd) if rep_spd > 0.0001 else fwd
					var eff_spd := minf(rep_spd, maxf(real_spd * 1.15, rep_spd * 0.25)) if rep_spd > 0.05 else rep_spd
					var obs_vel := obs_dir * maxf(eff_spd, 0.002)
					var true_cruise: float = cruise_speeds[idx] if idx < cruise_speeds.size() else float(entry.get("cruise_speed", 0.45))
					adapter.observe(obs_vel, step_dt, bank, drive, true_cruise, rest_f)
				adapter.step(step_dt, 0.85)
				entry.root.transform = Transform3D(adapter.orientation(), adapter.carrier_position(pos))
			else:
				entry.controller.step(step_dt)
				var right := fwd * float(entry.sign)
				var back := right.cross(Vector3.UP)
				if back.length_squared() < 0.0001:
					back = Vector3.BACK
				back = back.normalized()
				var up := back.cross(right).normalized()
				var basis := Basis(right, up, back)
				if absf(bank) > 0.0001:
					basis = Basis(right, bank * float(entry.sign)) * basis
				entry.root.transform = Transform3D(basis.orthonormalized(), pos)
		else:
			entry.controller.step(step_dt)
