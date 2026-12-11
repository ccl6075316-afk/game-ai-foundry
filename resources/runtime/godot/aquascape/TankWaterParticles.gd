extends MultiMeshInstance3D
## GPU underwater particle suite (pure GDScript orchestrator — all GLSL lives in water_shaders/):
## - Suspended Marine Snow motes (1 Draw Call, up to 360 instances)
## - Legacy Micro-Bubble Curtain (0 Draw Calls when custom emitters are active)
## - 6-Emitter Customizable Aquarium Bubble System (1 Draw Call, up to 1,200 Mie-lit bubbles)
## - Surface-Break Capillary Foam / Pop Rings (1 Draw Call, 96 instances)
## - Dynamic Fish/Creature Swim-Wake Micro-Bubbles (1 Draw Call, 320-slot GPU ring buffer)

const WaterProfile := preload("res://scripts/aquarium/TankWaterProfile.gd")
const BubbleRig := preload("res://scripts/aquarium/tank_design/ShellBubbleRig.gd")

const MOTE_SHADER := preload("res://scripts/aquarium/water_shaders/WaterMotes.gdshader")
const LEGACY_BUBBLE_SHADER := preload("res://scripts/aquarium/water_shaders/WaterLegacyBubbles.gdshader")
const CUSTOM_BUBBLE_SHADER := preload("res://scripts/aquarium/water_shaders/WaterCustomBubbles.gdshader")
const SURFACE_RING_SHADER := preload("res://scripts/aquarium/water_shaders/WaterSurfaceRings.gdshader")
const WAKE_BUBBLE_SHADER := preload("res://scripts/aquarium/water_shaders/WaterWakeBubbles.gdshader")

const MAX_MOTES := 360
const MAX_BUBBLES := 144
const EMITTER_SLOTS := 6
const BUBBLES_PER_EMITTER := 200
const MAX_CUSTOM_BUBBLES := EMITTER_SLOTS * BUBBLES_PER_EMITTER
const RINGS_PER_EMITTER := 16
const MAX_SURFACE_RINGS := EMITTER_SLOTS * RINGS_PER_EMITTER
const MAX_WAKE_BUBBLES := 320
const LIGHT_SLOTS := 6

var _mat: ShaderMaterial
var _bubble_node: MultiMeshInstance3D
var _bubble_mat: ShaderMaterial
var _custom_bubble_node: MultiMeshInstance3D
var _custom_bubble_mat: ShaderMaterial
var _surface_ring_node: MultiMeshInstance3D
var _surface_ring_mat: ShaderMaterial
var _wake_bubble_node: MultiMeshInstance3D
var _wake_bubble_mat: ShaderMaterial

var _clock := 0.0
var _speed := 1.0
var _bounds_key := AABB()
var _is_ellipse := false
var _bubble_fx: Dictionary = BubbleRig.DEFAULT_FX.duplicate(true)
var _wake_cursor := 0
var _wake_emit_accum := 0.0
var _wake_rng := RandomNumberGenerator.new()
var _wake_any_live := false
var _water_enabled := true

func _make_layer(node_name: String, shader: Shader, quad: QuadMesh, capacity: int, priority: int) -> Dictionary:
	var mat := ShaderMaterial.new()
	mat.shader = shader
	mat.render_priority = priority
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = quad
	mm.instance_count = capacity
	mm.visible_instance_count = 0
	var node := MultiMeshInstance3D.new()
	node.name = node_name
	node.multimesh = mm
	node.material_override = mat
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	node.visible = false
	add_child(node)
	return {"node": node, "mat": mat, "mm": mm}

func _ready() -> void:
	name = "TankWaterParticles"
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_wake_rng.seed = 20261212

	var quad := QuadMesh.new()
	quad.size = Vector2.ONE

	# 1. Suspended Marine Snow motes (self)
	_mat = ShaderMaterial.new()
	_mat.shader = MOTE_SHADER
	_mat.render_priority = 127
	material_override = _mat
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = quad
	mm.instance_count = MAX_MOTES
	mm.visible_instance_count = 0
	var rng := RandomNumberGenerator.new()
	rng.seed = 20261209
	for i in MAX_MOTES:
		mm.set_instance_transform(i, Transform3D.IDENTITY)
		mm.set_instance_custom_data(i, Color(rng.randf(), rng.randf_range(0.016, 0.036), rng.randf_range(0.08, 0.24), rng.randf_range(0.06, 0.94)))
	multimesh = mm

	# 2. Legacy micro-bubble curtain
	var leg := _make_layer("MicroBubbleCurtain", LEGACY_BUBBLE_SHADER, quad, MAX_BUBBLES, 127)
	_bubble_node = leg.node
	_bubble_mat = leg.mat
	for i in MAX_BUBBLES:
		var is_big := (i % 5) == 0
		var bsize := rng.randf_range(0.026, 0.048) if is_big else rng.randf_range(0.012, 0.024)
		leg.mm.set_instance_transform(i, Transform3D.IDENTITY)
		leg.mm.set_instance_custom_data(i, Color(rng.randf(), bsize, rng.randf_range(0.50, 0.92), 0.25 if (i % 2) == 0 else 0.75))

	# 3. Customizable 6-emitter bubble system
	var cust := _make_layer("CustomBubbleSystem", CUSTOM_BUBBLE_SHADER, quad, MAX_CUSTOM_BUBBLES, 127)
	_custom_bubble_node = cust.node
	_custom_bubble_mat = cust.mat
	var rng_b := RandomNumberGenerator.new()
	rng_b.seed = 20261211
	for slot in EMITTER_SLOTS:
		for j in BUBBLES_PER_EMITTER:
			var idx := slot * BUBBLES_PER_EMITTER + j
			var sub_scale := rng_b.randf_range(0.90, 1.38) if (j % 4) == 0 else rng_b.randf_range(0.32, 0.76)
			cust.mm.set_instance_transform(idx, Transform3D.IDENTITY)
			cust.mm.set_instance_custom_data(idx, Color(rng_b.randf(), sub_scale, float(j) / float(BUBBLES_PER_EMITTER), float(slot)))

	# 4. Surface-break pop & capillary micro-foam rings
	var ring := _make_layer("BubbleSurfaceRings", SURFACE_RING_SHADER, quad, MAX_SURFACE_RINGS, 126)
	_surface_ring_node = ring.node
	_surface_ring_mat = ring.mat
	for slot in EMITTER_SLOTS:
		for j in RINGS_PER_EMITTER:
			var idx := slot * RINGS_PER_EMITTER + j
			var span_u := lerpf(-0.92, 0.92, (float(j) + 0.5) / float(RINGS_PER_EMITTER))
			ring.mm.set_instance_transform(idx, Transform3D.IDENTITY)
			ring.mm.set_instance_custom_data(idx, Color(rng_b.randf(), span_u, float(j) / float(RINGS_PER_EMITTER), float(slot)))

	# 5. Dynamic fish swim-wake bubble ring buffer
	var wake := _make_layer("FishWakeBubbleSystem", WAKE_BUBBLE_SHADER, quad, MAX_WAKE_BUBBLES, 127)
	_wake_bubble_node = wake.node
	_wake_bubble_mat = wake.mat
	for i in MAX_WAKE_BUBBLES:
		wake.mm.set_instance_transform(i, Transform3D.IDENTITY)
		wake.mm.set_instance_custom_data(i, Color(-10.0, 0.0, 0.5, 0.0))

	visible = false

func sync_lights(light_count: int, l_pos: PackedVector4Array, l_dir: PackedVector4Array, l_col: PackedVector4Array, l_cone: PackedVector4Array) -> void:
	var n := clampi(light_count, 0, LIGHT_SLOTS)
	for mat: ShaderMaterial in [_custom_bubble_mat, _wake_bubble_mat]:
		if mat == null:
			continue
		mat.set_shader_parameter("light_count", n)
		mat.set_shader_parameter("light_pos", l_pos)
		mat.set_shader_parameter("light_dir", l_dir)
		mat.set_shader_parameter("light_col", l_col)
		mat.set_shader_parameter("light_cone", l_cone)

func sync_config(bounds_local: AABB, water_cfg: Dictionary, ellipse: bool = false, custom_bubbles: Array = [], light_gain: float = 1.0, light_tint: Color = Color.WHITE, bubble_fx: Dictionary = {}) -> void:
	if multimesh == null or _mat == null:
		return
	var cfg := WaterProfile.normalized(water_cfg) if not water_cfg.is_empty() else WaterProfile.DEFAULT
	_water_enabled = bool(cfg.get("enabled", true))
	_bubble_fx = BubbleRig.normalized_fx(bubble_fx)
	var density := clampf(float(cfg.get("particle_density", 0.30)), 0.0, 1.0)
	var bubbles := clampf(float(cfg.get("bubble_curtain", 0.0)), 0.0, 1.0)
	var fish_wake := clampf(float(_bubble_fx.get("fish_wake", 0.65)), 0.0, 1.0)
	var surf_ripples := clampf(float(_bubble_fx.get("surface_ripples", 0.80)), 0.0, 1.0)
	var irid := clampf(float(_bubble_fx.get("iridescence", 0.35)), 0.0, 1.0)
	_speed = clampf(float(cfg.get("current_speed", 1.0)), 0.2, 2.5)

	if not _water_enabled or bounds_local.size.x < 0.1 or bounds_local.size.y < 0.1 or bounds_local.size.z < 0.1:
		multimesh.visible_instance_count = 0
		for n_node: MultiMeshInstance3D in [_bubble_node, _custom_bubble_node, _surface_ring_node, _wake_bubble_node]:
			if is_instance_valid(n_node):
				n_node.multimesh.visible_instance_count = 0
				n_node.visible = false
		visible = false
		return

	if bounds_local != _bounds_key or ellipse != _is_ellipse:
		_bounds_key = bounds_local
		_is_ellipse = ellipse
		custom_aabb = bounds_local.grow(0.35)
		_mat.set_shader_parameter("box_min", bounds_local.position)
		_mat.set_shader_parameter("box_size", bounds_local.size)
		_mat.set_shader_parameter("is_ellipse", 1.0 if ellipse else 0.0)
		for pair in [[_bubble_node, _bubble_mat], [_custom_bubble_node, _custom_bubble_mat], [_surface_ring_node, _surface_ring_mat], [_wake_bubble_node, _wake_bubble_mat]]:
			var nd: MultiMeshInstance3D = pair[0]
			var sm: ShaderMaterial = pair[1]
			if is_instance_valid(nd) and sm != null:
				nd.custom_aabb = bounds_local.grow(0.50)
				sm.set_shader_parameter("box_min", bounds_local.position)
				sm.set_shader_parameter("box_size", bounds_local.size)

	var volume := bounds_local.size.x * bounds_local.size.y * bounds_local.size.z
	var base_count := clampi(int(round(volume * 11.0)), 54, MAX_MOTES)
	var target_motes := clampi(int(round(float(base_count) * density)), 0, MAX_MOTES) if density > 0.005 else 0
	multimesh.visible_instance_count = target_motes

	var norm_emitters := BubbleRig.normalized_list(custom_bubbles)
	var active_emitters := 0
	var e_pos := PackedVector4Array()
	var e_par := PackedVector4Array()
	var e_sty := PackedVector4Array()
	var e_col := PackedVector4Array()
	for i in EMITTER_SLOTS:
		if i < norm_emitters.size():
			var em: Dictionary = norm_emitters[i]
			var em_on := bool(em.get("enabled", true)) and float(em.get("density", 0.0)) > 0.005
			if em_on:
				active_emitters += 1
			e_pos.append(Vector4(float(em.u), float(em.v), float(em.y_frac), 1.0 if em_on else 0.0))
			e_par.append(Vector4(float(em.width), deg_to_rad(float(em.yaw)), float(em.size), float(em.speed)))
			e_sty.append(Vector4(BubbleRig.kind_to_id(str(em.kind)), float(em.density), 0.0, 0.0))
			var ec := WaterProfile.as_color(em.color, Color("dff8ff"))
			e_col.append(Vector4(ec.r, ec.g, ec.b, 1.0))
		else:
			e_pos.append(Vector4(0.5, 0.5, 0.0, 0.0))
			e_par.append(Vector4(0.2, 0.0, 0.6, 1.0))
			e_sty.append(Vector4(0.0, 0.0, 0.0, 0.0))
			e_col.append(Vector4(0.88, 0.97, 1.0, 1.0))

	var clamped_gain := clampf(light_gain, 0.0, 2.4)
	for em_mat: ShaderMaterial in [_custom_bubble_mat, _surface_ring_mat]:
		if em_mat == null:
			continue
		em_mat.set_shader_parameter("emitter_pos", e_pos)
		em_mat.set_shader_parameter("emitter_param", e_par)
		em_mat.set_shader_parameter("emitter_style", e_sty)
		em_mat.set_shader_parameter("emitter_color", e_col)
		em_mat.set_shader_parameter("light_gain", clamped_gain)
		em_mat.set_shader_parameter("light_tint", light_tint)

	if is_instance_valid(_custom_bubble_node) and _custom_bubble_mat != null:
		_custom_bubble_mat.set_shader_parameter("iridescence", irid)
		var visible_custom := mini(norm_emitters.size(), EMITTER_SLOTS) * BUBBLES_PER_EMITTER if active_emitters > 0 else 0
		_custom_bubble_node.multimesh.visible_instance_count = visible_custom
		_custom_bubble_node.visible = visible_custom > 0

	if is_instance_valid(_surface_ring_node) and _surface_ring_mat != null:
		_surface_ring_mat.set_shader_parameter("ripple_strength", surf_ripples)
		var visible_rings := mini(norm_emitters.size(), EMITTER_SLOTS) * RINGS_PER_EMITTER if (active_emitters > 0 and surf_ripples > 0.01) else 0
		_surface_ring_node.multimesh.visible_instance_count = visible_rings
		_surface_ring_node.visible = visible_rings > 0

	if is_instance_valid(_wake_bubble_node) and _wake_bubble_mat != null:
		_wake_bubble_mat.set_shader_parameter("light_gain", clamped_gain)
		_wake_bubble_mat.set_shader_parameter("light_tint", light_tint)
		_wake_bubble_mat.set_shader_parameter("wake_alpha", fish_wake * 0.88)
		_wake_bubble_mat.set_shader_parameter("iridescence", irid)
		if fish_wake <= 0.005:
			_wake_bubble_node.visible = false
			_wake_bubble_node.multimesh.visible_instance_count = 0
		elif _wake_any_live:
			_wake_bubble_node.visible = true
			_wake_bubble_node.multimesh.visible_instance_count = MAX_WAKE_BUBBLES

	var target_bubbles := clampi(int(round(float(MAX_BUBBLES) * bubbles)), 0, MAX_BUBBLES) if (norm_emitters.is_empty() and bubbles > 0.005) else 0
	if is_instance_valid(_bubble_node):
		_bubble_node.multimesh.visible_instance_count = target_bubbles
		_bubble_node.visible = target_bubbles > 0

	visible = (target_motes > 0) or (target_bubbles > 0) or (active_emitters > 0) or (fish_wake > 0.005)

	var tint := WaterProfile.as_color(cfg.get("tint", WaterProfile.DEFAULT.tint), Color("2f829c"))
	var shaft := WaterProfile.as_color(cfg.get("shaft_color", WaterProfile.DEFAULT.shaft_color), Color("c4e4ea"))
	_mat.set_shader_parameter("mote_color", tint.lerp(shaft, 0.72).lightened(0.12))
	_mat.set_shader_parameter("visibility_m", float(cfg.get("visibility_m", 8.0)))
	_mat.set_shader_parameter("density_alpha", lerpf(0.24, 0.62, density) * clampf(0.15 + light_gain * 0.85, 0.12, 1.5))
	if _bubble_mat != null:
		_bubble_mat.set_shader_parameter("bubble_tint", shaft.lightened(0.15))
		_bubble_mat.set_shader_parameter("bubble_alpha", lerpf(0.35, 0.76, bubbles) * clampf(0.15 + light_gain * 0.85, 0.12, 1.5))

func emit_fish_wake_bubbles(swimmers: Array, positions: PackedVector3Array, velocities: PackedVector3Array, forwards: PackedVector3Array, bank_rolls: PackedFloat32Array, gait_drives: PackedFloat32Array, waterline: float, delta: float) -> PackedVector4Array:
	var surface_skims := PackedVector4Array()
	var wake_strength := clampf(float(_bubble_fx.get("fish_wake", 0.65)), 0.0, 1.0)
	if not _water_enabled or wake_strength <= 0.005 or not is_instance_valid(_wake_bubble_node) or swimmers.is_empty():
		return surface_skims
	var wmm := _wake_bubble_node.multimesh
	if wmm == null:
		return surface_skims

	_wake_emit_accum += minf(delta, 0.05) * lerpf(10.0, 42.0, wake_strength)
	var budget := clampi(int(floor(_wake_emit_accum)), 0, 8)
	if budget > 0:
		_wake_emit_accum -= float(budget)

	var spawned := 0
	var count := swimmers.size()
	var start_i := _wake_rng.randi_range(0, maxi(0, count - 1)) if count > 1 else 0
	for k in count:
		var entry: Dictionary = swimmers[(start_i + k) % count]
		var pidx := int(entry.get("patrol_index", -1))
		if pidx < 0 or pidx >= positions.size():
			continue
		var pos := positions[pidx]
		var vel := velocities[pidx] if pidx < velocities.size() else Vector3.ZERO
		var fwd := forwards[pidx] if pidx < forwards.size() else Vector3.RIGHT
		var bank := absf(bank_rolls[pidx]) if pidx < bank_rolls.size() else 0.0
		var drive := gait_drives[pidx] if pidx < gait_drives.size() else 0.5
		var length_m := maxf(0.12, float(entry.get("length", 0.45)))

		var depth_below := waterline - pos.y
		if depth_below >= -0.05 and depth_below < 0.48 and surface_skims.size() < 4:
			var skim_amp := clampf((1.0 - depth_below / 0.48) * clampf(vel.length() * 0.7 + length_m * 0.25, 0.15, 1.0), 0.08, 0.65)
			surface_skims.append(Vector4(pos.x, pos.z, clampf(0.12 + length_m * 0.32, 0.14, 0.55), skim_amp))

		if spawned >= budget:
			continue
		var activity := clampf(vel.length() * 0.55 + bank * 1.45 + drive * 0.35 + clampf(length_m * 0.32, 0.0, 0.75), 0.12, 1.8)
		if _wake_rng.randf() > clampf(activity * 0.52 * wake_strength, 0.06, 0.92):
			continue

		var from_tail := _wake_rng.randf() < 0.75
		var fwd_n := fwd.normalized() if fwd.length_squared() > 0.0001 else Vector3.RIGHT
		var side_n := fwd_n.cross(Vector3.UP)
		if side_n.length_squared() < 0.0001:
			side_n = Vector3.FORWARD
		side_n = side_n.normalized()
		var jitter := side_n * _wake_rng.randf_range(-0.08, 0.08) * length_m + Vector3(0.0, _wake_rng.randf_range(-0.04, 0.05) * length_m, 0.0)
		var spawn_pos := pos - fwd_n * (length_m * (0.44 if from_tail else -0.14)) + jitter
		spawn_pos.y = clampf(spawn_pos.y, _bounds_key.position.y + 0.04, waterline - 0.06)

		var diam := clampf(length_m * _wake_rng.randf_range(0.018, 0.042), 0.014, 0.068)
		var rise := minf(_wake_rng.randf_range(0.28, 0.62) * (1.0 + clampf(diam * 6.0, 0.0, 0.6)), maxf(waterline - 0.03 - spawn_pos.y, 0.15) / 2.6)

		wmm.set_instance_transform(_wake_cursor, Transform3D(Basis.IDENTITY, spawn_pos))
		wmm.set_instance_custom_data(_wake_cursor, Color(_clock + 0.001, diam, rise, _wake_rng.randf()))
		_wake_cursor = (_wake_cursor + 1) % MAX_WAKE_BUBBLES
		spawned += 1
		_wake_any_live = true

	if _wake_any_live and not _wake_bubble_node.visible:
		_wake_bubble_node.visible = true
		wmm.visible_instance_count = MAX_WAKE_BUBBLES
	return surface_skims

func advance(delta: float) -> void:
	if not visible or _mat == null:
		return
	_clock += minf(delta, 0.05) * _speed
	_mat.set_shader_parameter("clock", _clock)
	for pair in [[_bubble_node, _bubble_mat], [_custom_bubble_node, _custom_bubble_mat], [_surface_ring_node, _surface_ring_mat], [_wake_bubble_node, _wake_bubble_mat]]:
		var nd: MultiMeshInstance3D = pair[0]
		var sm: ShaderMaterial = pair[1]
		if sm != null and is_instance_valid(nd) and nd.visible:
			sm.set_shader_parameter("clock", _clock)
	if _wake_bubble_mat != null and is_instance_valid(_wake_bubble_node) and _wake_bubble_node.visible and is_inside_tree():
		_wake_bubble_mat.set_shader_parameter("tank_inv_xform", global_transform.affine_inverse())
