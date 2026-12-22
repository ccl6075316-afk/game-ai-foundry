extends Node3D
## Derived geometry only. Ceiling coverage, floor finishes and guards share the layout.
const Storeys=preload("HallStoreys.gd")
const Architecture=preload("HallArchitecture.gd")
var projection: RefCounted
var materials: Array[Material]=[]
var _ceiling_paint: StandardMaterial3D

func _dark_ceiling_material() -> StandardMaterial3D:
    if _ceiling_paint == null:
        _ceiling_paint = StandardMaterial3D.new()
        _ceiling_paint.albedo_color = Color(0.032, 0.044, 0.062)
        _ceiling_paint.roughness = 0.92
        _ceiling_paint.metallic = 0.04
    return _ceiling_paint

func rebuild(layout: Dictionary,source: RefCounted,floor_paint: Material) -> void:
    projection=source
    for child in get_children():
        remove_child(child);child.queue_free()
    if materials.is_empty():
        materials.resize(Architecture.FINISH_NAMES.size());materials[0]=floor_paint
        var slate := ShaderMaterial.new();slate.shader=preload("../reviews/HallExhibitFloor.gdshader");materials[1]=slate
    # Merge adjacent cells into strips rather than one draw call per square metre.
    for field in ["floor_finishes","ceilings"]:
        var strips := {}
        for cell in layout.get(field,[]):
            var key := Vector3(cell[1],cell[2],cell[3])
            if not strips.has(key):strips[key]=[]
            strips[key].append(int(cell[0]))
        for key: Vector3 in strips:
            var xs: Array=strips[key];xs.sort()
            var start: int=xs[0]
            for i in range(1,xs.size()+1):
                if i<xs.size() and xs[i]==xs[i-1]+1:continue
                var width: float=xs[i-1]-start+1
                var holder := Node3D.new();holder.set_meta("level",int(key.x));holder.set_meta("ceiling",field=="ceilings");add_child(holder)
                var ceiling: bool=field=="ceilings"
                var y := Storeys.elevation(int(key.x))+(key.z+.08 if ceiling else .0025)
                var paint: Material=_dark_ceiling_material() if ceiling else _finish_material(int(key.z))
                var size := Vector3(width,.16 if ceiling else .004,1)
                var strip: MeshInstance3D = source._box(holder,Vector3(start+width*.5,y,key.y+.5),size,paint)
                if not ceiling:
                    strip.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
                if ceiling:source._collision(holder,Vector3(start+width*.5,y,key.y+.5),size)
                if i<xs.size():start=xs[i]
    var tiles := Storeys.index(layout.get("floor_tiles",[]))
    var rail_paint: Material=source._surface(Color("405b63"),"hall_wall")
    for cell: Vector3i in tiles:
        for direction in [Vector3i.LEFT,Vector3i.RIGHT,Vector3i.FORWARD,Vector3i.BACK]:
            if tiles.has(cell+direction):continue
            var p := Vector3(cell.x+.5,Storeys.elevation(cell.y),cell.z+.5)+Vector3(direction)*.5
            var stair_exit := false
            for object in layout.objects:
                if object.kind!="stair" or Storeys.level(object)+1!=cell.y:continue
                var local: Vector3=source._transform(object).affine_inverse()*p
                if absf(local.x-Storeys.RUN*.5)<.06 and absf(local.z)<Storeys.WIDTH*.5+.01:stair_exit=true;break
            if stair_exit:continue
            var holder := Node3D.new();holder.set_meta("level",cell.y);holder.set_meta("guard",true);add_child(holder)
            var along := Vector3(0,0,1) if direction.x!=0 else Vector3(1,0,0)
            var size := Vector3(.07,.07,1) if direction.x!=0 else Vector3(1,.07,.07)
            source._box(holder,p+Vector3.UP*1.05,size,rail_paint)
            source._box(holder,p+Vector3.UP*.5,size,rail_paint)
            for sign in [-1,1]:source._box(holder,p+along*sign*.46+Vector3.UP*.52,Vector3(.06,1.04,.06),rail_paint)
            size.y=1.1
            source._collision(holder,p+Vector3.UP*.55,size)

    _batch_guards(rail_paint)

func _finish_material(index: int) -> Material:
    # Load only finishes actually painted in this hall, then reuse across strips.
    if materials[index]==null:
        var paint := ShaderMaterial.new()
        if index >= Architecture.FINISH_SMOOTH_START:
            paint.shader = preload("../HallFloorSmooth.gdshader")
            paint.set_shader_parameter("floor_art", load(Architecture.FINISH_TEXTURES[index]))
            paint.set_shader_parameter("artwork_repeat_metres", Architecture.FINISH_REPEAT_METRES[index])
            paint.set_shader_parameter("uv_repeat", Vector2(2.0, 2.0))
            paint.set_shader_parameter("tile_color", Color.WHITE)
            if index in [22, 25]:
                # Deep indigo / sage-slate viewing walkway: soft velvety satin
                paint.set_shader_parameter("floor_roughness", 0.56)
                paint.set_shader_parameter("floor_specular", 0.32)
                paint.set_shader_parameter("grout_bevel", 0.02)
            elif index in [23, 26, 29]:
                # Silky warm caramel-oak / bleached ash / tropical teak deck wood
                paint.set_shader_parameter("floor_roughness", 0.36)
                paint.set_shader_parameter("floor_specular", 0.52)
                paint.set_shader_parameter("grout_bevel", 0.04 if index == 29 else 0.05)
            elif index in [27, 28, 31, 32]:
                # Honed Sumida terrazzo / Deep ocean slate / Nordic terrazzo / Volcanic basalt
                paint.set_shader_parameter("floor_roughness", 0.30 if index in [31, 32] else 0.28)
                paint.set_shader_parameter("floor_specular", 0.60 if index in [31, 32] else 0.64)
                paint.set_shader_parameter("grout_bevel", 0.06 if index == 31 else 0.08)
            elif index == 30:
                # Warm honed coral limestone travertine
                paint.set_shader_parameter("floor_roughness", 0.40)
                paint.set_shader_parameter("floor_specular", 0.48)
                paint.set_shader_parameter("grout_bevel", 0.06)
            else:
                paint.set_shader_parameter("floor_roughness", 0.38)
                paint.set_shader_parameter("floor_specular", 0.50)
                paint.set_shader_parameter("grout_bevel", 0.08)
            materials[index] = paint
            return materials[index]
        paint.shader=preload("../HallFloor3D.gdshader")
        paint.set_shader_parameter("floor_art",load(Architecture.FINISH_TEXTURES[index]))
        paint.set_shader_parameter("artwork_repeat_metres",Architecture.FINISH_REPEAT_METRES[index])
        if index >= 7:
            paint.set_shader_parameter("pure_art_color", true)
            paint.set_shader_parameter("tile_color", Color(0.95, 0.96, 0.97) if index >= 12 else Color(0.92, 0.91, 0.89))
            paint.set_shader_parameter("anti_tile", index in Architecture.FINISH_ANTI_TILE)
            if index >= 12:
                paint.set_shader_parameter("floor_roughness", 0.34 if index in [12, 13, 15, 18, 19] else 0.56)
                paint.set_shader_parameter("floor_specular", 0.52 if index in [12, 13, 15, 18, 19] else 0.30)
                paint.set_shader_parameter("bevel_normal_strength", 0.14)
            if index == Architecture.FINISH_WAVE_X:
                paint.set_shader_parameter("uv_repeat", Vector2(1.5, 1.0))
                paint.set_shader_parameter("rotate_90", false)
            elif index == Architecture.FINISH_WAVE_Z:
                paint.set_shader_parameter("uv_repeat", Vector2(1.5, 1.0))
                paint.set_shader_parameter("rotate_90", true)
            elif index == Architecture.FINISH_VIEW_STRIP_X:
                paint.set_shader_parameter("uv_repeat", Vector2(2.0, 1.0))
                paint.set_shader_parameter("rotate_90", false)
            elif index == Architecture.FINISH_VIEW_STRIP_Z:
                paint.set_shader_parameter("uv_repeat", Vector2(2.0, 1.0))
                paint.set_shader_parameter("rotate_90", true)
        else:
            paint.set_shader_parameter("tile_color",Color(.4667,.5529,.5451))
        materials[index]=paint
    return materials[index]

func _batch_guards(paint: Material) -> void:
    var instances := {}
    for holder in get_children():
        if not holder.get_meta("guard",false):continue
        var level: int=holder.get_meta("level")
        if not instances.has(level):instances[level]=[]
        for child in holder.get_children():
            if not child is MeshInstance3D:continue
            instances[level].append(Transform3D(child.basis.scaled(child.mesh.size),child.position))
            holder.remove_child(child);child.queue_free()
    for level in instances:
        var holder := Node3D.new();holder.set_meta("level",level);add_child(holder)
        var mesh := BoxMesh.new();mesh.size=Vector3.ONE;mesh.material=paint
        var batch := MultiMesh.new();batch.transform_format=MultiMesh.TRANSFORM_3D;batch.mesh=mesh
        batch.instance_count=instances[level].size()
        for i in batch.instance_count:batch.set_instance_transform(i,instances[level][i])
        var node := MultiMeshInstance3D.new();node.multimesh=batch;holder.add_child(node)

func set_view(level: int,editing: bool) -> void:
    for child in get_children():
        child.visible=not editing or (not child.get_meta("ceiling",false) and child.get_meta("level")==level)
        for body in child.get_children():
            if body is StaticBody3D:body.collision_layer=1 if child.visible else 0
