extends Node
## Studio-lit transparent 3D catalog thumbnails for every hall build asset & tool.
signal preview_ready(id: String, texture: Texture2D)
var complete := false

static func tool_icon(id: String) -> Texture2D:
	var image := Image.create(64, 48, false, Image.FORMAT_RGBA8)
	image.fill(Color(0, 0, 0, 0))
	for y in 48:
		for x in 64:
			var mark := false
			match id:
				"pour": mark = (y > 20 and y < 41 and abs(x - 32) < (y - 18)) or (abs(x - 32) < 2 and y > 5 and y < 15)
				"remove": mark = (abs(y - 15) < 2 and abs(x - 32) < 13) or (y > 28 and y < 37 and x > 15 and x < 49)
				"smooth": mark = x > 10 and x < 54 and (abs(y - 15) < 2 or abs(y - 25) < 2 or abs(y - 35) < 2)
				"paint": mark = (abs(x + y - 56) < 6 and x > 18 and x < 44) or (y > 34 and y < 40 and x > 10 and x < 54)
				_: mark = x > 23 and x < 38 and y > 7 and y < 37 and x - 23 < (y - 5) * 0.6
			if mark:
				image.set_pixel(x, y, Color("#1677e8"))
	return ImageTexture.create_from_image(image)


func _mat(col: Color, rough := 0.55, emit := 0.0, alpha := 1.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(col.r, col.g, col.b, alpha)
	m.roughness = rough
	if alpha < 0.99:
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	if emit > 0.0:
		m.emission_enabled = true
		m.emission = col
		m.emission_energy_multiplier = emit
	return m


func _build_tool_diorama(id: String, projection, world: Node3D) -> Dictionary:
	var node := Node3D.new()
	world.add_child(node)
	var stone := _mat(Color("#dde6ef"), 0.72)
	var stone_alt := _mat(Color("#c5d5e4"), 0.72)
	var wood := _mat(Color("#a86d42"), 0.58)
	var aqua := _mat(Color("#00b4cc"), 0.35, 0.28)
	var blue := _mat(Color("#1b82f0"), 0.35, 0.22)
	var cobalt := _mat(Color("#124899"), 0.35, 0.20)
	var emerald := _mat(Color("#12b886"), 0.35, 0.35)
	var coral := _mat(Color("#f05252"), 0.35, 0.30)
	var amber := _mat(Color("#f59e0b"), 0.35, 0.45)
	var cream := _mat(Color("#f4efe6"), 0.65)
	var dark := _mat(Color("#2a3e54"), 0.55)
	var bounds := AABB(Vector3(-2.6, -0.3, -2.6), Vector3(5.2, 2.4, 5.2))

	match id:
		"parcel":
			# 2x2 sunlit terrazzo expansion tiles + glowing aqua "+" expansion beacon
			for gx in [-1.25, 1.25]:
				for gz in [-1.25, 1.25]:
					var is_new: bool = gx > 0 and gz > 0
					projection._box(node, Vector3(gx, 0.0, gz), Vector3(2.25, 0.28, 2.25), aqua if is_new else stone)
			projection._box(node, Vector3(1.25, 0.45, 1.25), Vector3(1.45, 0.22, 0.36), emerald)
			projection._box(node, Vector3(1.25, 0.45, 1.25), Vector3(0.36, 0.22, 1.45), emerald)
			bounds = AABB(Vector3(-2.5, -0.2, -2.5), Vector3(5.0, 1.4, 5.0))

		"parcel_erase":
			# Single plot tile with bold coral removal frame & cross
			projection._box(node, Vector3(0, 0.0, 0), Vector3(4.2, 0.28, 4.2), stone_alt)
			for side in [Vector3(0, 0.16, 2.0), Vector3(0, 0.16, -2.0)]:
				projection._box(node, side, Vector3(4.2, 0.14, 0.22), coral)
			for side in [Vector3(2.0, 0.16, 0), Vector3(-2.0, 0.16, 0)]:
				projection._box(node, side, Vector3(0.22, 0.14, 4.2), coral)
			var bar1 := MeshInstance3D.new()
			bar1.mesh = BoxMesh.new()
			(bar1.mesh as BoxMesh).size = Vector3(2.6, 0.22, 0.42)
			bar1.material_override = coral
			bar1.position = Vector3(0, 0.35, 0)
			bar1.rotation_degrees.y = 45.0
			node.add_child(bar1)
			var bar2 := bar1.duplicate() as MeshInstance3D
			bar2.rotation_degrees.y = -45.0
			node.add_child(bar2)
			bounds = AABB(Vector3(-2.4, -0.2, -2.4), Vector3(4.8, 1.3, 4.8))

		"parcel_height":
			# Iconic 3-stepped multi-height architectural towers (1F / 3F / 6F)!
			projection._box(node, Vector3(-1.55, 0.55, 0.7), Vector3(1.35, 1.1, 2.4), cream)
			projection._box(node, Vector3(-1.55, 1.14, 0.7), Vector3(1.42, 0.12, 2.46), amber)
			projection._box(node, Vector3(0.0, 1.35, 0.1), Vector3(1.35, 2.7, 2.4), aqua)
			projection._box(node, Vector3(0.0, 2.74, 0.1), Vector3(1.42, 0.12, 2.46), _mat(Color("#9ef3ff"), 0.2, 0.5))
			projection._box(node, Vector3(1.55, 2.15, -0.5), Vector3(1.35, 4.3, 2.4), blue)
			projection._box(node, Vector3(1.55, 4.34, -0.5), Vector3(1.42, 0.12, 2.46), _mat(Color("#cfe8ff"), 0.2, 0.4))
			bounds = AABB(Vector3(-2.4, 0.0, -2.0), Vector3(4.8, 4.6, 4.2))

		"finish_brush":
			# 2x2 multi-material swatch palette (walnut / cream marble / aqua mosaic / slate) + 3D paint roller!
			projection._box(node, Vector3(-1.15, 0.0, -1.15), Vector3(2.15, 0.26, 2.15), wood)
			projection._box(node, Vector3(1.15, 0.0, -1.15), Vector3(2.15, 0.26, 2.15), cream)
			projection._box(node, Vector3(-1.15, 0.0, 1.15), Vector3(2.15, 0.26, 2.15), aqua)
			projection._box(node, Vector3(1.15, 0.0, 1.15), Vector3(2.15, 0.26, 2.15), dark)
			# Floating diagonal paint roller
			var roller := Node3D.new()
			roller.position = Vector3(0.15, 1.15, 0.15)
			roller.rotation_degrees = Vector3(12, -32, -24)
			node.add_child(roller)
			projection._box(roller, Vector3(0, 0.35, 0), Vector3(1.65, 0.55, 0.55), coral)
			projection._box(roller, Vector3(0.95, 0.05, 0), Vector3(0.16, 0.65, 0.16), dark)
			projection._box(roller, Vector3(0.55, -0.45, 0), Vector3(0.28, 1.05, 0.28), amber)
			bounds = AABB(Vector3(-2.4, -0.2, -2.4), Vector3(4.8, 2.4, 4.8))

		"finish":
			# Rectangular zone fill: 3x3 floor tiles with luminous blue marquee border
			for ix in [-1, 0, 1]:
				for iz in [-1, 0, 1]:
					projection._box(node, Vector3(ix * 1.4, 0.0, iz * 1.4), Vector3(1.28, 0.24, 1.28), wood if (ix + iz) % 2 == 0 else cream)
			for side in [Vector3(0, 0.22, 2.15), Vector3(0, 0.22, -2.15)]:
				projection._box(node, side, Vector3(4.45, 0.18, 0.22), blue)
			for side in [Vector3(2.15, 0.22, 0), Vector3(-2.15, 0.22, 0)]:
				projection._box(node, side, Vector3(0.22, 0.18, 4.45), blue)
			bounds = AABB(Vector3(-2.4, -0.2, -2.4), Vector3(4.8, 1.2, 4.8))

		"finish_erase":
			# Half walnut wood -> half reset clean stone + coral eraser block
			projection._box(node, Vector3(-1.1, 0.0, 0.0), Vector3(2.1, 0.26, 4.2), wood)
			projection._box(node, Vector3(1.1, 0.0, 0.0), Vector3(2.1, 0.26, 4.2), stone)
			var eraser := Node3D.new()
			eraser.position = Vector3(0.2, 0.72, 0.2)
			eraser.rotation_degrees = Vector3(0, -25, -18)
			node.add_child(eraser)
			projection._box(eraser, Vector3(0, 0, 0), Vector3(1.4, 0.55, 0.85), coral)
			projection._box(eraser, Vector3(-0.45, 0, 0), Vector3(0.55, 0.58, 0.88), cream)
			bounds = AABB(Vector3(-2.4, -0.2, -2.4), Vector3(4.8, 1.8, 4.8))

		"floor":
			# Elevated 2F mezzanine deck on 4 sleek steel columns + bright aqua +
			projection._box(node, Vector3(0, 0.0, 0), Vector3(4.2, 0.16, 4.2), stone_alt)
			for cx in [-1.65, 1.65]:
				for cz in [-1.65, 1.65]:
					projection._box(node, Vector3(cx, 1.05, cz), Vector3(0.24, 2.0, 0.24), dark)
			projection._box(node, Vector3(0, 2.1, 0), Vector3(4.2, 0.26, 4.2), cream)
			projection._box(node, Vector3(0, 2.38, 0), Vector3(1.5, 0.18, 0.36), emerald)
			projection._box(node, Vector3(0, 2.38, 0), Vector3(0.36, 0.18, 1.5), emerald)
			bounds = AABB(Vector3(-2.3, -0.1, -2.3), Vector3(4.6, 2.8, 4.6))

		"floor_erase":
			# Elevated 2F mezzanine deck with coral removal rim & X
			projection._box(node, Vector3(0, 0.0, 0), Vector3(4.0, 0.14, 4.0), stone_alt)
			for cx in [-1.6, 1.6]:
				for cz in [-1.6, 1.6]:
					projection._box(node, Vector3(cx, 0.95, cz), Vector3(0.2, 1.8, 0.2), dark)
			projection._box(node, Vector3(0, 1.9, 0), Vector3(4.0, 0.22, 4.0), _mat(Color("#f7d4d4"), 0.5, 0.0, 0.85))
			var x1 := MeshInstance3D.new()
			x1.mesh = BoxMesh.new()
			(x1.mesh as BoxMesh).size = Vector3(2.4, 0.2, 0.38)
			x1.material_override = coral
			x1.position = Vector3(0, 2.16, 0)
			x1.rotation_degrees.y = 45.0
			node.add_child(x1)
			var x2 := x1.duplicate() as MeshInstance3D
			x2.rotation_degrees.y = -45.0
			node.add_child(x2)
			bounds = AABB(Vector3(-2.3, -0.1, -2.3), Vector3(4.6, 2.6, 4.6))

		"ceiling":
			# Architectural warm slatted ceiling canopy with 3 glowing downlights
			for cx in [-1.7, 1.7]:
				for cz in [-1.7, 1.7]:
					projection._box(node, Vector3(cx, 0.95, cz), Vector3(0.18, 1.9, 0.18), stone_alt)
			projection._box(node, Vector3(0, 2.05, 0), Vector3(4.2, 0.24, 4.2), dark)
			for sx in [-1.35, -0.45, 0.45, 1.35]:
				projection._box(node, Vector3(sx, 1.88, 0), Vector3(0.32, 0.14, 3.8), wood)
			for lx in [-1.1, 0.0, 1.1]:
				projection._box(node, Vector3(lx, 1.76, 0), Vector3(0.36, 0.1, 0.36), amber)
			bounds = AABB(Vector3(-2.3, 0.0, -2.3), Vector3(4.6, 2.5, 4.6))

		"ceiling_erase":
			# Open skylight roof frame with coral cross
			for cx in [-1.65, 1.65]:
				for cz in [-1.65, 1.65]:
					projection._box(node, Vector3(cx, 0.9, cz), Vector3(0.18, 1.8, 0.18), stone_alt)
			for side in [Vector3(0, 1.88, 1.7), Vector3(0, 1.88, -1.7)]:
				projection._box(node, side, Vector3(3.6, 0.2, 0.22), cobalt)
			for side in [Vector3(1.7, 1.88, 0), Vector3(-1.7, 1.88, 0)]:
				projection._box(node, side, Vector3(0.22, 0.2, 3.6), cobalt)
			var c1 := MeshInstance3D.new()
			c1.mesh = BoxMesh.new()
			(c1.mesh as BoxMesh).size = Vector3(2.2, 0.18, 0.34)
			c1.material_override = coral
			c1.position = Vector3(0, 1.92, 0)
			c1.rotation_degrees.y = 45.0
			node.add_child(c1)
			var c2 := c1.duplicate() as MeshInstance3D
			c2.rotation_degrees.y = -45.0
			node.add_child(c2)
			bounds = AABB(Vector3(-2.2, 0.0, -2.2), Vector3(4.4, 2.3, 4.4))

		_:
			projection._box(node, Vector3(0, 0.0, 0), Vector3(4.0, 0.25, 4.0), stone)
			bounds = AABB(Vector3(-2.2, -0.2, -2.2), Vector3(4.4, 1.2, 4.4))

	return {"node": node, "bounds": bounds}


func generate(host: Control, items: Array) -> void:
	if not is_inside_tree():
		return
	var tree := get_tree()
	var view := SubViewport.new()
	view.size = Vector2i(256, 176)
	view.own_world_3d = true
	view.transparent_bg = true
	view.msaa_3d = Viewport.MSAA_4X
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(view)

	var world := Node3D.new()
	view.add_child(world)
	var lighting = preload("res://scripts/aquarium/HallLighting.gd").new()
	world.add_child(lighting)
	lighting.environment.environment.background_mode = Environment.BG_COLOR
	lighting.environment.environment.background_color = Color(0, 0, 0, 0)
	lighting.environment.environment.ambient_light_color = Color("#eef6ff")
	lighting.environment.environment.ambient_light_energy = 1.35
	var rim := DirectionalLight3D.new()
	rim.light_color = Color("#ffffff")
	rim.light_energy = 0.85
	rim.rotation_degrees = Vector3(-38, 140, 0)
	world.add_child(rim)

	var projection = preload("res://scripts/aquarium/hall/HallSceneProjection.gd").new(world, host.layout_rules, host._surface, lighting)
	projection.wall_paint = host.wall_paint
	var camera := Camera3D.new()
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.near = 0.02
	camera.far = 80
	world.add_child(camera)

	var tool_ids := ["parcel", "parcel_erase", "parcel_height", "floor", "floor_erase", "finish", "finish_brush", "finish_brush_erase", "finish_erase", "ceiling", "ceiling_erase"]
	for item in items:
		var node: Node3D
		var bounds: AABB
		if item.id in tool_ids:
			var built := _build_tool_diorama(item.id, projection, world)
			node = built.node
			bounds = built.bounds
		else:
			var kind: String = "tank" if item.id.begins_with("tank_") else ("wall" if item.id in ["wall", "door", "window", "half_wall", "wall_wainscot", "wall_pilaster", "wall_recessed", "wall_rock"] else ("column" if item.id == "column_round" else item.id))
			var data: Dictionary = {"id": "thumbnail-" + item.id, "kind": kind, "name": "预览", "at": [0.0, 0.0], "yaw": 0.0, "scale": 1.0}
			if kind == "tank":
				data.scale = [0.5, 0.65, 1.0][int(item.id.trim_prefix("tank_"))]
				data.fish_count = 0
				data.content = {}
			if kind == "column":
				data.round = item.id == "column_round"
			if kind == "wall":
				data.length = 4.0
				data.door = item.id == "door"
				data.wall_profile = {"wall_wainscot": "wainscot", "half_wall": "wainscot", "wall_pilaster": "pilaster", "wall_recessed": "recessed", "wall_rock": "rock"}.get(item.id, "plain")
			if item.id == "wall_rock":
				data.wall_finish = 5
			if item.id == "half_wall":
				data.height = 1.2
			if item.id == "window":
				data.opening = "window"
				data.opening_width = 1.8
				data.opening_height = 1.5
				data.sill = 1.0
			var row: Dictionary = projection._create(data)
			node = row.node
			bounds = host._transform(data) * host._bounds(data)
			# Add a crisp luminous water prism inside module tanks so Small/Medium/Standard pop!
			if kind == "tank":
				var wsz := bounds.size * Vector3(0.88, 0.56, 0.84)
				var wctr := bounds.get_center() + Vector3(0, bounds.size.y * 0.12, 0)
				projection._box(node, wctr, wsz, _mat(Color("#12b2e0"), 0.12, 0.35, 0.68))

		var center := bounds.get_center()
		var span := maxf(bounds.size.x * 0.82, maxf(bounds.size.y * 1.15, bounds.size.z * 0.82))
		camera.size = span * 1.28 + 0.35
		camera.position = center + Vector3(8.5, 6.8, 10.5)
		camera.look_at(center)
		for i in 3:
			await tree.process_frame
			if not is_inside_tree():
				return
		await RenderingServer.frame_post_draw
		if not is_inside_tree():
			return
		preview_ready.emit(item.id, ImageTexture.create_from_image(view.get_texture().get_image()))
		node.hide()
		node.queue_free()
	complete = true
	view.queue_free()
