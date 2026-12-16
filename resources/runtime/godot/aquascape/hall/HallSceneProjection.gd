extends RefCounted
## Materialize a document into live geometry. No UI, history or file writes.
const Architecture=preload("HallArchitecture.gd")
var architecture_view: Node3D
const WaterProfile=preload("res://scripts/aquarium/TankWaterProfile.gd")
const Footprint=preload("res://scripts/aquarium/HallFootprint.gd")
const WallJoints=preload("HallWallJoints.gd")
const Storeys=preload("res://scripts/aquarium/hall/HallStoreys.gd")
var world: Node3D
var rules: RefCounted
var surface: Callable
var hall_lighting: Node3D
var wall_paint: StandardMaterial3D
var default_wall_finish := 0
var exterior_options: Dictionary={}
var exterior_tint_materials: Array=[]
var wall_materials := {}
var room_geometry: Node3D
var floor_geometry: Node3D
var floor_guides: Node3D
var lower_floor_reference: Node3D
var reference_floor_paint: StandardMaterial3D
var reference_wall_paint: StandardMaterial3D
var reference_object_paint: StandardMaterial3D
var reference_tank_rim_paint: StandardMaterial3D

func _init(scene_world: Node3D,layout_rules: RefCounted,material_factory: Callable,lighting: Node3D) -> void:
    world=scene_world;rules=layout_rules;surface=material_factory;hall_lighting=lighting

func _surface(color: Color,art: String,art_tint: Color=Color.TRANSPARENT) -> StandardMaterial3D:
    return surface.call(color,art,art_tint)

func _bounds(data: Dictionary) -> AABB:
    return rules._bounds(data)

func _transform(data: Dictionary) -> Transform3D:
    return rules._transform(data)

func _box(parent: Node3D,at: Vector3,size: Vector3,paint: Material) -> MeshInstance3D:
    var node := MeshInstance3D.new();var box := BoxMesh.new();box.size=size
    node.mesh=box;node.material_override=paint;node.position=at;parent.add_child(node)
    return node

func _collision(parent: Node3D,at: Vector3,size: Vector3,layer:=1) -> StaticBody3D:
    var body := StaticBody3D.new();body.collision_layer=layer;body.collision_mask=0;parent.add_child(body)
    var shape := CollisionShape3D.new();var box := BoxShape3D.new();box.size=size
    shape.shape=box;shape.position=at;body.add_child(shape)
    return body

func _clear_geometry(node: Node3D) -> void:
    for child in node.get_children():
        if child is StaticBody3D:child.collision_layer=0
        node.remove_child(child);child.queue_free()

func _update_shell(row: Dictionary,data: Dictionary) -> void:
    var mesh: MeshInstance3D=row.node.get_node("Shell")
    mesh.mesh=preload("../tank_design/FinishedShell.gd").build(data)
    var contents := mesh.get_node_or_null("Contents")
    if contents==null:
        contents=preload("../tank_design/ShellContentsView.gd").new()
        contents.name="Contents"
        mesh.add_child(contents)
    contents.sync(data,data.get("interior",preload("../tank_design/FinishedShell.gd").DEFAULT_BED))
    var cladding: Node = row.node.get_node_or_null("Cladding")
    if cladding==null:
        cladding=preload("../tank_design/ShellCladdingView.gd").new()
        cladding.name="Cladding"
        row.node.add_child(cladding)
    cladding.sync(data,_transform(data))
    var bounds := _bounds(data)
    var collision: CollisionShape3D=row.body.get_child(0)
    collision.shape.size=bounds.size
    collision.position=bounds.get_center()
    for child in world.get_children():
        if child is CharacterBody3D:
            if data.get("interior",{}).get("passage",{}).is_empty():
                child.remove_collision_exception_with(row.body)
            else:
                child.add_collision_exception_with(row.body)

func _create(data: Dictionary) -> Dictionary:
    var root := Node3D.new();root.name=data.id;world.add_child(root)
    var tank
    if data.kind=="tank":
        tank=load("res://scripts/aquarium/HallTank3D.gd").new()
        tank.fish_limit=int(data.fish_count);tank.initial_content=data.get("content",{}).duplicate(true)
        var exhibit_origin := Node3D.new();exhibit_origin.position.y=.43;root.add_child(exhibit_origin)
        # Fish can remain visible over the translucent lower-storey tank frame.
        var fish_visuals := Node3D.new();fish_visuals.name="FishVisuals";exhibit_origin.add_child(fish_visuals)
        tank.fish_visuals=fish_visuals;exhibit_origin.add_child(tank)
        tank.apply_exterior_materials(_surface(Color("132e38"),"hall_floor",Color("456e79")),_surface(Color("48747c"),"hall_wall"))
        hall_lighting.attach_tank(tank)
    elif data.kind=="shell":
        var shell := MeshInstance3D.new()
        shell.name="Shell"
        root.add_child(shell)
    elif data.kind=="wall":
        _wall_geometry(root,data)
    elif data.kind=="stair":
        _stair_geometry(root,data)
    elif data.kind=="column":
        var width := float(data.get("width",.6))
        var h := Architecture.height(data)
        if data.get("round",false):
            var node := MeshInstance3D.new();var mesh := CylinderMesh.new()
            mesh.top_radius=width*.5;mesh.bottom_radius=width*.5;mesh.height=h;mesh.radial_segments=16
            node.mesh=mesh;node.material_override=wall_paint;node.position.y=h*.5;root.add_child(node)
        else:_box(root,Vector3(0,h*.5,0),Vector3(width,h,width),wall_paint)
    elif data.kind=="bench":
        var bench_glb: Node3D = preload("../hall_cladding/HallPbrLoader.gd").instantiate_glb("res://assets/hall-pbr-v1/props/prop_viewing_bench.glb")
        bench_glb.scale = Vector3(2.0 / 2.4, 1.0, 1.0)
        root.add_child(bench_glb)
        # Soft grounded Contact AO shadow directly beneath the bench so it sits with physical weight
        var ao_mi := MeshInstance3D.new()
        var ao_plane := PlaneMesh.new()
        ao_plane.size = Vector2(2.15, 0.86)
        ao_mi.mesh = ao_plane
        var ao_mat := StandardMaterial3D.new()
        ao_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
        ao_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
        ao_mat.albedo_color = Color(0.02, 0.04, 0.06, 0.32)
        ao_mi.material_override = ao_mat
        ao_mi.position = Vector3(0.0, 0.008, 0.0)
        ao_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        root.add_child(ao_mi)
    else:
        _box(root,Vector3(0,.36,0),Vector3(1.0,.72,1.0),_surface(Color("526c70"),"hall_floor",Color("a8b9b8")))
        var catalog: Array=JSON.parse_string(FileAccess.get_file_as_string("res://assets/aquascape-decor-v1/catalog.json")).assets
        for spec in catalog:
            if spec.id!="stone_lantern":continue
            var model: Node3D=(load(spec.model) as PackedScene).instantiate();root.add_child(model)
            var paint := ShaderMaterial.new();paint.shader=load("res://scripts/aquarium/ThreeViewArtwork.gdshader")
            for v in ["front","right","top"]:paint.set_shader_parameter(v+"_art",load(spec.material_dir+"/stone_lantern-"+v+".png"))
            var d: Dictionary=spec.projection_bounds;paint.set_shader_parameter("projection_size",Vector3(d.width,d.height,d.depth))
            for mesh in model.find_children("*","MeshInstance3D",true,false):
                for s in mesh.mesh.get_surface_count():mesh.set_surface_override_material(s,paint)
            model.scale=Vector3.ONE*2;model.position.y=.72
    var box := _bounds(data)
    var body: StaticBody3D
    if data.kind=="wall":body=root.get_meta("wall_body")
    elif data.kind=="stair":body=root.get_meta("stair_body")
    else:body=_collision(root,box.get_center(),box.size,2);body.set_meta("hall_id",data.id)
    var row := {"data":data.duplicate(true),"node":root,"body":body,"tank":tank}
    if data.kind=="shell":_update_shell(row,data)
    if data.kind=="tank":
        row.data.water=WaterProfile.normalized(data.get("water",{}))
        tank.sync_water(row.data.water)
    root.transform=_transform(data)
    return row

func _stair_geometry(root: Node3D,data: Dictionary) -> void:
    var tread := _surface(Color("708681"),"hall_floor",Color("b3c1bd"))
    var edge := _surface(Color("34515b"),"hall_wall")
    edge.emission_enabled=true;edge.emission=Color("5f8c90");edge.emission_energy_multiplier=.32
    var steps := 20
    var half_run := Storeys.RUN*.5
    var half_width := Storeys.WIDTH*.5
    var depth := Storeys.RUN/steps
    var rise := Storeys.HEIGHT/steps
    for i in steps:
        var x := -half_run+(float(i)+.5)*depth
        var top := (i+1)*rise
        _box(root,Vector3(x,top*.5,0),Vector3(depth,top,Storeys.WIDTH),tread)
        _box(root,Vector3(x-depth*.5+.025,top+.008,0),Vector3(.05,.015,Storeys.WIDTH),edge)
    var body := StaticBody3D.new()
    body.collision_layer=2;body.collision_mask=0;body.set_meta("hall_id",data.id)
    root.add_child(body);root.set_meta("stair_body",body)
    # A continuous collision surface lets CharacterBody3D traverse the full flight.
    var ramp := ConvexPolygonShape3D.new()
    var points := PackedVector3Array()
    for z in [-half_width,half_width]:
        points.append(Vector3(-half_run,-.05,z))
        points.append(Vector3(half_run,-.05,z))
        points.append(Vector3(half_run,Storeys.HEIGHT,z))
        points.append(Vector3(-half_run,0,z))
    ramp.points=points
    var ramp_shape := CollisionShape3D.new();ramp_shape.shape=ramp;body.add_child(ramp_shape)
    var angle := atan2(Storeys.HEIGHT,Storeys.RUN)
    var rail_length := Vector2(Storeys.RUN,Storeys.HEIGHT).length()
    for side in [-1,1]:
        var z: float=side*(half_width-.045)
        var rail := _box(root,Vector3(0,Storeys.HEIGHT*.5+Storeys.RAIL-.05,z),Vector3(rail_length,.09,.10),edge)
        rail.rotation.z=angle
        for i in 6:
            var t := float(i)/5
            _box(root,Vector3(lerpf(-half_run+.07,half_run-.07,t),
                Storeys.HEIGHT*t+Storeys.RAIL*.5,z),Vector3(.07,Storeys.RAIL,.07),edge)
        var barrier := CollisionShape3D.new();var barrier_box := BoxShape3D.new()
        barrier_box.size=Vector3(rail_length,.94,.10);barrier.shape=barrier_box
        barrier.position=Vector3(0,Storeys.HEIGHT*.5+.5,z);barrier.rotation.z=angle;body.add_child(barrier)

func rebuild_floors(tiles: Array,floor_paint: Material) -> void:
    if not is_instance_valid(floor_geometry):
        floor_geometry=Node3D.new();floor_geometry.name="UpperFloorSlabs";world.add_child(floor_geometry)
    _clear_geometry(floor_geometry)
    var strips := {}
    for tile in tiles:
        var cell := Storeys.key(tile)
        var row := Vector2i(cell.y,cell.z)
        if not strips.has(row):strips[row]=[]
        strips[row].append(cell.x)
    var levels := {}
    for row: Vector2i in strips:
        if not levels.has(row.x):
            var level := Node3D.new();level.set_meta("level",row.x);floor_geometry.add_child(level)
            levels[row.x]=level
        var xs: Array=strips[row]
        xs.sort()
        var start: int=xs[0]
        for i in range(1,xs.size()+1):
            if i<xs.size() and xs[i]==xs[i-1]+1:continue
            var width: float=xs[i-1]-start+1
            var size := Vector3(width,Storeys.SLAB,1)
            var p := Vector3(start+width*.5,Storeys.elevation(row.x)-Storeys.SLAB*.5,row.y+.5)
            _box(levels[row.x],p,size,floor_paint)
            _collision(levels[row.x],p,size)
            if i<xs.size():start=xs[i]

func show_floors(storey: int,editing: bool) -> void:
    room_geometry.visible=not editing or storey==0
    if is_instance_valid(floor_geometry):
        for node in floor_geometry.get_children():
            node.visible=not editing or int(node.get_meta("level"))==storey

func show_floor_below(storey: int,editing: bool,objects: Array) -> void:
    if not is_instance_valid(lower_floor_reference):
        lower_floor_reference=Node3D.new();lower_floor_reference.name="LowerFloorReference"
        world.add_child(lower_floor_reference)
        reference_floor_paint=_reference_paint(Color(.29,.41,.55,.28),-30)
        reference_wall_paint=_reference_paint(Color(.40,.50,.61,.27),-29)
        reference_object_paint=_reference_paint(Color(.35,.48,.52,.32),-28)
        reference_tank_rim_paint=_reference_paint(Color(.44,.64,.69,.53),-27)
    _clear_geometry(lower_floor_reference)
    lower_floor_reference.visible=editing and storey>0
    if not lower_floor_reference.visible:return

    var below := storey-1
    if below==0:
        for source in room_geometry.get_children():
            if source.has_meta("exterior_wall") or source.has_meta("museum_arch"):
                for mesh in source.find_children("*","MeshInstance3D",true,false):_reference_mesh(mesh,reference_wall_paint)
                continue
            if not source is MeshInstance3D or source.name=="LowGuideLight":continue
            if not source.mesh is BoxMesh:
                _reference_mesh(source,reference_wall_paint)
                continue
            # Keep the taller ground perimeter below the active construction plane.
            var size: Vector3=source.mesh.size
            var at: Vector3=source.position
            var excess := maxf(0,at.y+size.y*.5-Storeys.HEIGHT)
            size.y-=excess;at.y-=excess*.5
            var paint := reference_floor_paint if at.y<0 else reference_wall_paint
            var copy := _box(lower_floor_reference,at,size,paint)
            copy.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    elif is_instance_valid(floor_geometry):
        for level in floor_geometry.get_children():
            if int(level.get_meta("level"))!=below:continue
            for source in level.get_children():
                if source is MeshInstance3D:_reference_mesh(source,reference_floor_paint)

    for row in objects:
        if Storeys.level(row.data)!=below or row.data.kind=="stair":continue
        if row.tank!=null:
            # Keep the tank footprint and frame readable without the live water composite.
            _reference_mesh(row.tank.exterior_base,reference_object_paint)
            for rim in row.tank.exterior_rim:_reference_mesh(rim,reference_tank_rim_paint)
            for source in row.tank.get_children():
                if source is MeshInstance3D and source.material_override==row.tank.water_paint:
                    _reference_mesh(source,reference_floor_paint)
        else:
            var paint := reference_wall_paint if row.data.kind=="wall" else reference_object_paint
            for source in row.node.find_children("*","MeshInstance3D",true,false):
                _reference_mesh(source,paint)

func _reference_paint(color: Color,priority: int) -> StandardMaterial3D:
    var paint := StandardMaterial3D.new()
    paint.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    paint.transparency=BaseMaterial3D.TRANSPARENCY_ALPHA
    paint.albedo_color=color
    paint.render_priority=priority
    return paint

func _reference_mesh(source: MeshInstance3D,paint: Material) -> void:
    var copy := MeshInstance3D.new()
    copy.mesh=source.mesh;copy.material_override=paint
    copy.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    lower_floor_reference.add_child(copy)
    copy.global_transform=source.global_transform

func show_floor_guides(storey: int,editing: bool,parcels: Array,objects: Array,tiles: Dictionary) -> void:
    if not is_instance_valid(floor_guides):
        floor_guides=Node3D.new();floor_guides.name="FloorBuildGuides";world.add_child(floor_guides)
    _clear_geometry(floor_guides)
    if not editing or storey==0:return
    var y := Storeys.elevation(storey)+.018
    var paint := StandardMaterial3D.new()
    paint.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    paint.transparency=BaseMaterial3D.TRANSPARENCY_ALPHA
    paint.albedo_color=Color(.39,.65,.71,.38)
    var grid := ImmediateMesh.new();grid.surface_begin(Mesh.PRIMITIVE_LINES,paint)
    for cell in parcels:
        var p := Footprint.rect(cell)
        for x in range(int(p.position.x),int(p.end.x)+1):
            grid.surface_add_vertex(Vector3(x,y,p.position.y));grid.surface_add_vertex(Vector3(x,y,p.end.y))
        for z in range(int(p.position.y),int(p.end.y)+1):
            grid.surface_add_vertex(Vector3(p.position.x,y,z));grid.surface_add_vertex(Vector3(p.end.x,y,z))
    grid.surface_end()
    var lines := MeshInstance3D.new();lines.mesh=grid
    lines.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF;floor_guides.add_child(lines)
    var outline_vertices: Array[Vector3]=[]
    for spot: Vector3i in tiles:
        if spot.y!=storey:continue
        var p := Vector3(spot.x,y+.012,spot.z)
        for side in [[Vector3i(-1,0,0),Vector3.ZERO,Vector3.BACK],
            [Vector3i(1,0,0),Vector3.RIGHT,Vector3(1,0,1)],
            [Vector3i(0,0,-1),Vector3.ZERO,Vector3.RIGHT],
            [Vector3i(0,0,1),Vector3.BACK,Vector3(1,0,1)]]:
            if tiles.has(spot+side[0]):continue
            outline_vertices.append(p+side[1]);outline_vertices.append(p+side[2])
    if not outline_vertices.is_empty():
        var border := paint.duplicate() as StandardMaterial3D
        border.albedo_color=Color(.46,.87,.77,.92)
        var outline := ImmediateMesh.new();outline.surface_begin(Mesh.PRIMITIVE_LINES,border)
        for vertex in outline_vertices:outline.surface_add_vertex(vertex)
        outline.surface_end()
        var border_mesh := MeshInstance3D.new();border_mesh.mesh=outline
        border_mesh.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF;floor_guides.add_child(border_mesh)
    var marker := paint.duplicate() as StandardMaterial3D;marker.albedo_color=Color(.97,.72,.36,.58)
    for row in objects:
        var data: Dictionary=row.data
        if data.kind!="stair" or Storeys.level(data)+1!=storey:continue
        for spot in Storeys.cells_in(_transform(data)*Storeys.stair_landing(true),storey):
            if tiles.has(spot):continue
            var guide := _box(floor_guides,Vector3(spot.x+.5,y+.01,spot.z+.5),Vector3(.92,.018,.92),marker)
            guide.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func wall_material(index: int) -> Material:
    if index<0:index=default_wall_finish
    if index==0:return wall_paint
    if not wall_materials.has(index):
        var material := ShaderMaterial.new();material.shader=preload("HallWallMaterial.gdshader")
        material.set_shader_parameter("artwork",load(Architecture.WALL_TEXTURES[index]))
        material.set_shader_parameter("repeat_metres",Architecture.WALL_REPEATS[index])
        material.set_shader_parameter("blend_axes",index==5)
        material.set_shader_parameter("rock_shading",index==5)
        material.set_shader_parameter("wall_roughness",0.54 if index==5 else (0.68 if index in [13,14,15] else 0.62))
        material.set_shader_parameter("wall_specular",0.50 if index==5 else 0.38)
        wall_materials[index]=material
    return wall_materials[index]

func _wall_geometry(root: Node3D,data: Dictionary,ends:=Vector2.ZERO) -> void:
    var body := StaticBody3D.new();body.collision_layer=2;body.collision_mask=0
    body.set_meta("hall_id",data.id);root.add_child(body)
    root.set_meta("wall_body",body)
    root.set_meta("wall_profile",[data.duplicate(true),ends,default_wall_finish])
    if data.get("wall_profile", "plain")=="rock":
        var geometry := preload("HallRockWall.gd").build(data,ends)
        var shape := CollisionShape3D.new();shape.shape=geometry.shape;body.add_child(shape)
        var node := MeshInstance3D.new();node.mesh=geometry.mesh
        node.material_override=wall_material(int(data.get("wall_finish",5)))
        root.add_child(node);return
    var parts := preload("HallWallForm.gd").parts(data,ends)
    var main: Material=wall_material(int(data.get("wall_finish",-1)))
    var trim: Material=main if int(data.get("trim_finish",-1))<0 else wall_material(int(data.trim_finish))
    var groups := {false:[],true:[]}
    for part in parts:
        var shape := CollisionShape3D.new();var box := BoxShape3D.new();box.size=part.size
        shape.shape=box;shape.position=part.at;body.add_child(shape)
    for face in preload("HallWallForm.gd").exposed_faces(parts):
        groups[face.trim if trim!=main else false].append(face)
    for is_trim in groups:
        if groups[is_trim].is_empty():continue
        var surface_tool := SurfaceTool.new();surface_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
        for face in groups[is_trim]:preload("HallWallForm.gd").emit_face(surface_tool,face)
        var node := MeshInstance3D.new();node.mesh=surface_tool.commit()
        node.material_override=trim if is_trim else main
        root.add_child(node)

func _join_walls(rows: Array) -> void:
    var walls := rows.filter(func(row):return row.data.kind=="wall")
    var parts := walls.map(func(row):return WallJoints.wall(row.data))
    var joins := WallJoints.offsets(parts)
    for i in walls.size():
        var row: Dictionary=walls[i]
        if row.node.get_meta("wall_profile")==[row.data,joins[i],default_wall_finish]:continue
        _clear_geometry(row.node)
        _wall_geometry(row.node,row.data,joins[i])
        row.body=row.node.get_meta("wall_body")

func rebuild_room(parcels: Array,editing: bool,floor_paint: Material,room_wall_paint: StandardMaterial3D) -> void:
    wall_paint=room_wall_paint
    if not is_instance_valid(room_geometry):room_geometry=Node3D.new();world.add_child(room_geometry)
    _clear_geometry(room_geometry);exterior_tint_materials.clear()
    var trim := _surface(Color("24434c"),"hall_wall")
    var boundaries: Array=[]
    var parts: Array=[]
    for cell in parcels:
        var rect: Rect2=Footprint.rect(cell)
        var center := rect.get_center()
        _box(room_geometry,Vector3(center.x,-.12,center.y),Vector3(6,.24,7),floor_paint)
        _collision(room_geometry,Vector3(center.x,-.12,center.y),Vector3(6,.24,7))
        var edges := [[[-1,0],Vector3(rect.position.x,2.3,center.y),Vector3(.2,4.6,7)],[[1,0],Vector3(rect.end.x,2.3,center.y),Vector3(.2,4.6,7)],[[0,-1],Vector3(center.x,2.3,rect.position.y),Vector3(6,4.6,.2)],[[0,1],Vector3(center.x,2.3,rect.end.y),Vector3(6,4.6,.2)]]
        for edge in edges:
            if Footprint.has(parcels,[cell[0]+edge[0][0],cell[1]+edge[0][1]]):continue
            var pos: Vector3=edge[1]
            var half := Vector2(edge[2].x*.5,0) if edge[0][0]==0 else Vector2(0,edge[2].z*.5)
            var mid := Vector2(pos.x,pos.z)
            var height := .65 if editing and edge[0]==[0,1] else 4.6
            boundaries.append(edge)
            parts.append(WallJoints.segment(mid-half,mid+half,0,height))
    if floor_paint is ShaderMaterial and not parcels.is_empty():
        var ext: Rect2 = Footprint.extent(parcels)
        (floor_paint as ShaderMaterial).set_shader_parameter("hall_bounds", Vector4(ext.position.x, ext.position.y, ext.end.x, ext.end.y))
    var ext_profile: String = str(exterior_options.get("profile", "plain"))
    if ext_profile=="rock":
        _rock_perimeter(parcels,editing);return
    if ext_profile=="modern":
        var theme_id: String = str(exterior_options.get("theme", "sumida_slate"))
        preload("HallMuseumPerimeter.gd").build_modern(room_geometry, parcels, editing, theme_id, Callable(self, "_collision"))
        return
    if ext_profile=="coastal":
        preload("HallMuseumPerimeter.gd").build_coastal(room_geometry, parcels, editing, Callable(self, "_collision"))
        return
    if ext_profile=="smooth_coastal":
        preload("HallMuseumPerimeter.gd").build_smooth_coastal(room_geometry, parcels, editing, Callable(self, "_collision"))
        return
    if ext_profile=="smooth_gallery":
        preload("HallMuseumPerimeter.gd").build_smooth_gallery(room_geometry, parcels, editing, Callable(self, "_collision"))
        return
    if ext_profile=="smooth_sumida":
        preload("HallMuseumPerimeter.gd").build_smooth_sumida(room_geometry, parcels, editing, Callable(self, "_collision"))
        return
    if ext_profile=="smooth_abyss":
        preload("HallMuseumPerimeter.gd").build_smooth_abyss(room_geometry, parcels, editing, Callable(self, "_collision"))
        return
    if ext_profile=="acnh":
        preload("HallMuseumPerimeter.gd").build_acnh(room_geometry, parcels, editing, Callable(self, "_collision"))
        return
    if ext_profile=="museum":
        var theme_id: String = str(exterior_options.get("theme", "teal_oak"))
        preload("HallMuseumPerimeter.gd").build(room_geometry, parcels, editing, theme_id, Callable(self, "_collision"))
        return
    var joins := WallJoints.offsets(parts)
    for i in boundaries.size():
        var edge: Array=boundaries[i]
        var pos: Vector3=edge[1]
        var size: Vector3=edge[2]
        _collision(room_geometry,pos,size)
        var axis := 0 if parts[i].axis==0 else 2
        var ends := joins[i]
        pos[axis]+=(ends.y-ends.x)*.05
        size[axis]+=(ends.x+ends.y)*.1
        size.y=parts[i].height
        pos.y=size.y*.5
        _box(room_geometry,pos,size,wall_material(-1))
        pos[axis]+=(ends.y-ends.x)*.005
        size[axis]+=(ends.x+ends.y)*.01
        size[2-axis]=.22
        size.y=.16
        pos.y=.08
        _box(room_geometry,pos,size,trim)
        var guide_pos: Vector3=edge[1]-Vector3(edge[0][0],0,edge[0][1])*.116
        guide_pos.y=.23
        var guide_size := Vector3(.022,.035,.52) if axis==2 else Vector3(.52,.035,.022)
        hall_lighting.add_guide(room_geometry,guide_pos,guide_size)

func _rock_perimeter(parcels: Array,editing: bool) -> void:
    var paint: Material=wall_material(int(exterior_options.get("finish",5)))
    if paint is StandardMaterial3D:
        var wrapped := ShaderMaterial.new();wrapped.shader=preload("HallWallMaterial.gdshader")
        wrapped.set_shader_parameter("artwork",paint.albedo_texture)
        wrapped.set_shader_parameter("artwork_tint",paint.albedo_color);paint=wrapped
    var cut_material: ShaderMaterial=paint.duplicate();cut_material.set_shader_parameter("cut_height",.65)
    if int(exterior_options.get("finish",5))==0:exterior_tint_materials=[paint,cut_material]
    for data in preload("HallExteriorWall.gd").walls(parcels,exterior_options):
        var holder := Node3D.new();room_geometry.add_child(holder);holder.transform=_transform(data)
        holder.set_meta("exterior_wall",data.id)
        _wall_geometry(holder,data,data._wall_ends)
        var body: StaticBody3D=holder.get_meta("wall_body");body.collision_layer=1;body.remove_meta("hall_id")
        for mesh in holder.find_children("*","MeshInstance3D",false,false):
            mesh.material_override=cut_material if editing and data._cutaway else paint

func refresh_exterior_tint() -> void:
    for material in exterior_tint_materials:material.set_shader_parameter("artwork_tint",wall_paint.albedo_color)

func apply_layout(objects: Array,state: Dictionary,change: Dictionary={}) -> Array:
    var retained: Array=[]
    var walls_changed := change.is_empty()
    for data in state.objects:
        var found: Dictionary={}
        for row in objects:
            if row.data.id==data.id and row.data.kind==data.kind:found=row;break
        if found.is_empty():
            found=_create(data)
            if data.kind=="wall":walls_changed=true
        elif change.is_empty() or (change.get("kind")=="patch" and change.get("id")==data.id):
            var fields: Array=change.get("fields",[])
            if data.kind=="column":
                found.node.hide();found.body.collision_layer=0;found.node.queue_free()
                found=_create(data)
            if data.kind=="tank":
                if (change.is_empty() or "fish_count" in fields) and int(data.fish_count)!=int(found.data.fish_count):found.tank.set_fish_count(int(data.fish_count))
                if (change.is_empty() or "content" in fields) and not data.get("content",{}).is_empty() and JSON.stringify(found.tank.content_state())!=JSON.stringify(data.content):found.tank.apply_content(data.content)
            if data.kind=="shell" and (found.data.design!=data.design or found.data.get("interior")!=data.get("interior") or found.data.get("cladding")!=data.get("cladding")):_update_shell(found,data)
            found.data=data.duplicate(true);found.node.transform=_transform(data)
            if data.kind=="shell":
                var cld: Node = found.node.get_node_or_null("Cladding")
                if cld!=null:cld.update_clip_boxes(found.node.transform)
            if data.kind=="wall":walls_changed=true
        if data.kind=="tank":
            found.data.water=WaterProfile.normalized(data.get("water",{}))
            found.tank.sync_water(found.data.water)
        retained.append(found)
    for row in objects:
        if not retained.has(row):
            if row.data.kind=="wall":walls_changed=true
            row.node.hide();row.body.collision_layer=0;row.node.queue_free()
    if walls_changed:_join_walls(retained)
    return retained

func initial_contents(rows: Array) -> Dictionary:
    var contents: Dictionary={}
    for row in rows:
        if row.tank!=null and row.data.content.is_empty():contents[row.data.id]=row.tank.content_state()
    return contents
