extends "res://scripts/aquarium/MarineShowcase.gd"
## Embeddable exhibit: the hall owns camera, environment, input and UI.
const FishOptics := preload("res://scripts/aquarium/FishUnderwaterOptics.gd")
const WaterProfile := preload("res://scripts/aquarium/TankWaterProfile.gd")
const WaterParticles := preload("res://scripts/aquarium/TankWaterParticles.gd")
var fish_limit := 8
var initial_content: Dictionary = {}
var content_snapshot: Dictionary = {}
var exterior_base: MeshInstance3D
var exterior_rim: Array = []
var backdrop_paint: ShaderMaterial
var fish_visuals: Node3D
var water_particles: MultiMeshInstance3D
var water_config: Dictionary = WaterProfile.DEFAULT.duplicate(true)
var water_clock := 0.0
var water_speed := 1.0

func _ready() -> void:
	layout = JSON.parse_string(FileAccess.get_file_as_string(LAYOUT))
	_environment()
	_substrate()
	_ornaments()
	if not initial_content.is_empty():
		apply_content(initial_content)
	_fish()
	sync_water(water_config)
	_step(0)

func _environment() -> void:
	var rim := _solid(Color("48747c"))
	exterior_base = _box(Vector3(0, -.22, 0), Vector3(6.16, .40, 3.16), _solid(Color("132e38")))
	exterior_rim.append(_box(Vector3(0, -.012, 0), Vector3(6.04, .025, 3.04), rim))
	backdrop_paint = ShaderMaterial.new()
	backdrop_paint.shader = load("res://scripts/aquarium/MarineBackdrop.gdshader")
	_box(Vector3(0, 1.40, -1.52), Vector3(6.03, 2.8, .025), backdrop_paint)
	for y in [0.0, 2.8]:
		for z in [-1.50, 1.50]:
			exterior_rim.append(_box(Vector3(0, y, z), Vector3(6.08, .028, .028), rim))
		for x in [-3.0, 3.0]:
			exterior_rim.append(_box(Vector3(x, y, 0), Vector3(.028, .028, 3.04), rim))
	for x in [-3.0, 3.0]:
		for z in [-1.5, 1.5]:
			exterior_rim.append(_box(Vector3(x, 1.4, z), Vector3(.022, 2.8, .022), rim))
	var plane := PlaneMesh.new()
	plane.size = Vector2(6, 3)
	var surface := MeshInstance3D.new()
	surface.mesh = plane
	surface.position.y = 2.775
	water_paint = ShaderMaterial.new()
	water_paint.shader = load("res://shaders/aquarium_lab_surface.gdshader")
	# The shared water-volume pass handles the surface interface and interior.
	water_paint.set_shader_parameter("strength", 0.0)
	water_paint.set_shader_parameter("pixel_size", .045)
	surface.material_override = water_paint
	add_child(surface)
	water_particles = WaterParticles.new()
	add_child(water_particles)

func apply_exterior_materials(base: Material, rim: Material) -> void:
	exterior_base.material_override = base
	for mesh in exterior_rim:
		mesh.material_override = rim

func _ui() -> void:
	pass

func _camera() -> void:
	pass

func _unhandled_input(_event: InputEvent) -> void:
	pass

func _fish() -> void:
	if fish_limit <= 0:
		return
	factory = load("res://scripts/aquarium/AquariumFishStock.gd").new()
	var fish_parent := fish_visuals if is_instance_valid(fish_visuals) else self
	var species := ["red_emperor", "red_seabream", "black_seabream", "yellow_croaker"]
	var trans_on := bool(water_config.get("fish_translucency", true))
	for i in fish_limit:
		var id: String = species[i % species.size()]
		var row: Dictionary = factory.add_stock(fish_parent, id, Vector3.ZERO, i * .37)
		if row.is_empty():
			continue
		row["bounds"] = _model_bounds(row.model)
		row["lane"] = i % 3
		row["phase"] = float(i) / maxi(1, fish_limit)
		row["optics"] = FishOptics.wrap_model(row.model, id, 2.775, 0.14, trans_on)
		fish.append(row)

func sync_water(config: Dictionary) -> void:
	water_config = WaterProfile.normalized(config)
	water_speed = clampf(float(water_config.get("current_speed", 1.0)), 0.2, 2.5)
	if is_instance_valid(water_particles):
		var bounds := AABB(Vector3(-2.90, 0.16, -1.40), Vector3(5.80, 2.52, 2.80))
		water_particles.sync_config(bounds, water_config, false)
	var rig := get_node_or_null("ExhibitLighting")
	if rig != null:
		var water_on := bool(water_config.get("enabled", true))
		var surf_glow := clampf(float(water_config.get("surface_glow", 1.0)), 0.4, 1.8) if water_on else 1.0
		for child in rig.get_children():
			if child is SpotLight3D and child.name.begins_with("TankTop"):
				if not child.has_meta("base_energy"):
					child.set_meta("base_energy", child.light_energy)
				child.light_energy = float(child.get_meta("base_energy")) * surf_glow
		var spill_node := rig.get_node_or_null("BlueSpill") as OmniLight3D
		if spill_node != null:
			var base_col: Color = spill_node.get_meta("base_color", spill_node.light_color)
			var base_en: float = float(spill_node.get_meta("base_energy", 0.0))
			var base_rng: float = float(spill_node.get_meta("base_range", 4.0))
			var spill_amt := clampf(float(water_config.get("gallery_spill", 0.0)), 0.0, 1.0)
			if spill_amt > 0.005 and water_on:
				spill_node.light_color = Color(str(water_config.get("tint", WaterProfile.DEFAULT.tint)))
				spill_node.light_energy = maxf(base_en, spill_amt * 2.4)
				spill_node.omni_range = maxf(base_rng, 6.5)
			else:
				spill_node.light_color = base_col
				spill_node.light_energy = base_en
				spill_node.omni_range = base_rng
	var origin := global_position if is_inside_tree() else Vector3.ZERO
	for row in fish:
		if row.has("optics"):
			FishOptics.sync_tank_water(row.optics, water_config, 2.775, 0.14, water_clock, origin, Vector2(3.0, 1.5))

func _step(delta: float) -> void:
	super._step(delta)
	water_clock += delta * water_speed
	if is_instance_valid(water_particles):
		water_particles.advance(delta)
	var origin := global_position if is_inside_tree() else Vector3.ZERO
	for row in fish:
		if row.has("optics"):
			FishOptics.set_clock(row.optics, water_clock)
			FishOptics.set_tank_origin(row.optics, origin)

func set_fish_count(count: int) -> void:
	for row in fish:
		row.carrier.hide()
		row.carrier.queue_free()
	fish.clear()
	if is_instance_valid(factory):
		factory.free()
	factory = null
	fish_limit = clampi(count, 0, 15)
	_fish()
	sync_water(water_config)

func content_state() -> Dictionary:
	if not content_snapshot.is_empty():
		return content_snapshot.duplicate(true)
	var rocks: Array = []
	for row in props:
		var p: Vector3 = row.node.position / 5
		rocks.append({"id": row.id, "position": [p.x, p.y, p.z], "scale": row.node.scale.x / 5, "yaw": row.node.rotation.y})
	return {"schema_version": 3, "sand": "fine_sand", "grid": [bed.NX, bed.NZ], "heights": Array(bed.heights), "materials": Array(bed.material_ids), "selected_substrate": bed.active_material, "rocks": rocks}

func apply_content(state: Dictionary) -> void:
	# Keep authored edit coordinates; repeated float32 render transform
	# conversion must not drift the saved document or break undo equality.
	content_snapshot = state.duplicate(true)
	bed.heights = PackedFloat32Array(state.heights)
	bed.material_ids = PackedByteArray(state.materials)
	bed.active_material = int(state.get("selected_substrate", 0))
	bed.rebuild_all()
	for row in props:
		row.node.hide()
		row.node.queue_free()
	props.clear()
	for row in state.rocks:
		var spec: Dictionary = specs[row.id]
		var model: Node3D = (load(spec.model) as PackedScene).instantiate()
		add_child(model)
		var box := _model_bounds(model)
		if not paints.has(row.id):
			var paint := ShaderMaterial.new()
			paint.shader = load("res://scripts/aquarium/DecorThreeViewArtwork.gdshader")
			for view in ["front", "right", "top"]:
				paint.set_shader_parameter(view + "_art", load(spec.material_dir + "/" + row.id + "-" + view + ".png"))
			var d: Dictionary = spec.projection_bounds
			paint.set_shader_parameter("projection_size", Vector3(d.width, d.height, d.depth))
			paint.set_shader_parameter("radial_jar", row.id == "terracotta_jar")
			paint.set_shader_parameter("right_art_on_rear", row.id == "coconut_shelter")
			paints[row.id] = paint
		for mesh in model.find_children("*", "MeshInstance3D", true, false):
			for s in mesh.mesh.get_surface_count():
				mesh.set_surface_override_material(s, paints[row.id])
		model.scale = Vector3.ONE * float(row.scale) * 5
		preload("res://scripts/aquarium/editor/PropTransform.gd").apply(model, row, 5.0)
		model.position = Vector3(float(row.position[0]), float(row.position[1]), float(row.position[2])) * 5
		props.append({"id": row.id, "node": model, "bounds": box})
