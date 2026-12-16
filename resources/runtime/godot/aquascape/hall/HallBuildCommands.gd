extends RefCounted
## One validated mutation boundary. No input, rendering, live fish or disk access.
const Footprint=preload("res://scripts/aquarium/HallFootprint.gd")
const Storeys=preload("res://scripts/aquarium/hall/HallStoreys.gd")
var document: RefCounted
var rules: RefCounted
var history: RefCounted

func _init(layout: RefCounted,validation: RefCounted,edits: RefCounted) -> void:
    document=layout;rules=validation;history=edits

func execute(kind: String,payload: Dictionary,remember: bool=true,expected_revision: int=-1) -> Dictionary:
    if expected_revision>=0 and expected_revision!=document.revision:return {"ok":false,"error":"布局已改变，请重新预览。"}
    var before: Dictionary=document.snapshot()
    var next: Dictionary=before.duplicate(true)
    var id: String=payload.get("id","")
    var index := -1
    for i in next.objects.size():
        if next.objects[i].id==id:index=i;break
    var fields: Array=[]
    match kind:
        "add":
            if not payload.get("object") is Dictionary:return {"ok":false,"error":"缺少物件数据。"}
            next.objects.append(payload.object.duplicate(true));id=str(payload.object.get("id",""))
            if payload.object.get("kind")=="stair" or payload.object.get("level",0)!=0:
                next.schema_version=3
                next.floor_tiles=next.get("floor_tiles",[])
        "patch":
            if index<0 or not payload.get("patch") is Dictionary:return {"ok":false,"error":"物件已不存在。"}
            if payload.patch.has("id") or payload.patch.has("kind"):return {"ok":false,"error":"不能修改物件标识和种类。"}
            fields=payload.patch.keys()
            for key in fields:next.objects[index][key]=payload.patch[key]
        "remove":
            if index<0:return {"ok":false,"error":"物件已不存在。"}
            next.objects.remove_at(index)
        "expand":
            var cell: Variant=payload.get("cell")
            if not cell is Array or cell.size()!=2:return {"ok":false,"error":"地块坐标无效。"}
            for coordinate in cell:
                if not Footprint.valid_coordinate(coordinate):return {"ok":false,"error":"地块坐标无效。"}
            if not Footprint.can_add(next.parcels,cell):return {"ok":false,"error":"这里已经铺过地块了。"}
            next.parcels.append(payload.cell.duplicate())
            if next.has("parcel_heights") and next.parcel_heights is Dictionary:
                var inherit_h := int(payload.get("height", 0))
                if inherit_h <= 0:
                    inherit_h = 1
                    for nb in Footprint.neighbors(cell):
                        if Footprint.has(next.parcels, nb):
                            inherit_h = maxi(inherit_h, Footprint.parcel_height(next, nb, 1))
                next.parcel_heights[Footprint.parcel_id(cell)] = clampi(inherit_h, 1, Footprint.MAX_PARCEL_STOREYS)
        "shrink":
            var cell: Variant=payload.get("cell")
            if not cell is Array or cell.size()!=2:return {"ok":false,"error":"地块坐标无效。"}
            if not Footprint.can_remove(next.parcels, cell):
                return {"ok":false,"error":"核心初始地块不能拆除，只能拆除向外扩建的空地块。"}
            var target_key := Footprint.key(cell)
            next.parcels = next.parcels.filter(func(c): return Footprint.key(c) != target_key)
            if next.has("parcel_heights") and next.parcel_heights is Dictionary:
                next.parcel_heights.erase(Footprint.parcel_id(cell))
            var rect := Footprint.rect(cell)
            for field in ["floor_finishes", "ceilings", "floor_tiles"]:
                if next.has(field) and next[field] is Array:
                    next[field] = next[field].filter(func(row):
                        var p := Vector2(float(row[0]) + 0.5, float(row[2]) + 0.5)
                        return not rect.has_point(p))
        "parcel_height":
            var cell: Variant=payload.get("cell")
            if not cell is Array or cell.size()!=2:return {"ok":false,"error":"地块坐标无效。"}
            if not Footprint.has(next.parcels, cell):return {"ok":false,"error":"请点击已扩建的场馆地块。"}
            var cur_h := Footprint.parcel_height(next, cell, 1)
            var target_h := int(payload.get("height", cur_h + int(payload.get("delta", 0))))
            target_h = clampi(target_h, 1, Footprint.MAX_PARCEL_STOREYS)
            if target_h == cur_h:
                return {"ok":false,"error":"该地块已经是 %d 层了。" % cur_h}
            var rect := Footprint.rect(cell)
            var max_y_m := float(target_h) * Storeys.HEIGHT
            # Guard against lowering ceiling into tall tanks or upper-floor slabs inside this parcel!
            for tile in next.get("floor_tiles", []):
                var pt := Vector2(float(tile[0]) + 0.5, float(tile[2]) + 0.5)
                if rect.has_point(pt) and int(tile[1]) >= target_h:
                    return {"ok":false,"error":"该地块 %d 层已有楼板，请先拆掉上层楼板再降层高。" % (int(tile[1]) + 1)}
            for obj in next.objects:
                var box: AABB = rules._transform(obj) * rules._bounds(obj)
                var obj_rect := Rect2(Vector2(box.position.x, box.position.z), Vector2(box.size.x, box.size.z))
                if rect.intersects(obj_rect) and box.end.y > max_y_m + 0.05:
                    return {"ok":false,"error":"该地块内有更高物件（如高展缸），需至少保留 %d 层。" % ceili(box.end.y / Storeys.HEIGHT)}
            if not next.has("parcel_heights") or not next.parcel_heights is Dictionary:
                next.parcel_heights = {}
            next.parcel_heights[Footprint.parcel_id(cell)] = target_h
        "style":
            if payload.get("key") not in ["floor_style","wall_style","wall_finish","base_floor_finish"]:return {"ok":false,"error":"未知表面样式。"}
            next[payload.key]=payload.get("value")
        "exterior":
            if not payload.get("patch") is Dictionary:return {"ok":false,"error":"外墙参数无效。"}
            next.exterior_wall=preload("HallExteriorWall.gd").settings(next)
            next.exterior_wall.merge(payload.patch,true)
            if payload.has("wall_finish"):
                next.wall_finish=int(payload.wall_finish)
        "atmosphere":
            if not payload.get("patch") is Dictionary:return {"ok":false,"error":"展厅氛围参数无效。"}
            next.hall_atmosphere=preload("res://scripts/aquarium/HallLighting.gd").normalized_atmosphere(next.get("hall_atmosphere",{}))
            next.hall_atmosphere.merge(payload.patch,true)
        "hall_theme":
            if not payload is Dictionary:return {"ok":false,"error":"展馆主题参数无效。"}
            if payload.has("base_floor_finish"):
                next.base_floor_finish=int(payload.base_floor_finish)
            if payload.has("wall_finish"):
                next.wall_finish=int(payload.wall_finish)
            if payload.has("exterior_wall") and payload.exterior_wall is Dictionary:
                next.exterior_wall=preload("HallExteriorWall.gd").settings(next)
                next.exterior_wall.merge(payload.exterior_wall,true)
            if payload.has("hall_atmosphere") and payload.hall_atmosphere is Dictionary:
                next.hall_atmosphere=preload("res://scripts/aquarium/HallLighting.gd").normalized_atmosphere(payload.hall_atmosphere)
        "apply_tank_frame_all":
            var cld_cls=preload("res://scripts/aquarium/tank_design/ShellCladdingView.gd")
            var f_style: String=str(payload.get("frame_style","none"))
            var r_style: String=str(payload.get("rim_style","auto"))
            if not (f_style in cld_cls.FRAME_STYLES) or not (r_style in cld_cls.RIM_STYLES):
                return {"ok":false,"error":"展缸底座或口沿样式无效。"}
            for obj in next.objects:
                if obj is Dictionary and str(obj.get("kind",""))=="shell":
                    var c: Dictionary=cld_cls.normalized_cladding(obj.get("cladding",{}))
                    c["frame_style"]=f_style
                    c["rim_style"]=r_style
                    obj["cladding"]=c
        "region":
            var proposal := preload("HallArchitecture.gd").region_proposal(next,payload)
            if not proposal.ok:return proposal
            next=proposal.layout
        "clear_floor_finishes":
            var lv: int = int(payload.get("level", 0))
            var kept: Array = []
            var removed := 0
            for row in next.get("floor_finishes", []):
                if int(row[1]) == lv:
                    removed += 1
                else:
                    kept.append(row)
            if removed == 0:
                return {"ok":false,"error":"当前楼层没有局部涂装地材。"}
            next.floor_finishes = kept
        "floor":
            var proposal := floor_proposal(next,payload)
            if not proposal.ok:return proposal
            if not proposal.changed:return {"ok":false,"error":"选区里的地板已经是这个状态。"}
            next=proposal.layout
        _:
            return {"ok":false,"error":"未知建造操作。"}
    rules.placement_error=""
    var content_ids: Array=[id] if kind=="add" or "content" in fields else []
    if not document.commit_command(next,rules,payload,content_ids):return {"ok":false,"error":rules.placement_error if not rules.placement_error.is_empty() else "布局或物件参数无效。"}
    if remember:history.remember(before)
    return {"ok":true,"kind":kind,"id":id,"fields":fields}

func floor_proposal(layout: Dictionary,payload: Dictionary) -> Dictionary:
    var start: Variant=payload.get("start")
    var end: Variant=payload.get("end")
    if not Storeys.valid_tile(start) or not Storeys.valid_tile(end) or start[1]!=end[1] or not payload.get("erase") is bool:
        return {"ok":false,"error":"请选择上层地板范围。"}
    var a := Storeys.key(start)
    var b := Storeys.key(end)
    if a.y>Storeys.top_level(layout):
        return {"ok":false,"error":"先放楼梯，再到上一层铺地板。"}
    var lo := a.min(b)
    var hi := a.max(b)
    var region := AABB(Vector3(lo.x,0,lo.z),Vector3(hi.x-lo.x+1,1,hi.z-lo.z+1))
    if not Footprint.contains(layout.parcels,region,0):
        return {"ok":false,"error":"选区超出已扩建地基。"}
    var tiles := Storeys.index(layout.get("floor_tiles",[]))
    var check_heights: bool = (not payload.erase) and layout.has("parcel_heights") and layout.parcel_heights is Dictionary
    var changed := false
    for cell in Storeys.cells_in(region,a.y):
        if payload.erase:
            changed=tiles.erase(cell) or changed
        elif not tiles.has(cell):
            if check_heights:
                var pc := Footprint.at(Vector3(float(cell.x) + 0.5, 0.0, float(cell.z) + 0.5))
                var ph_max := Footprint.parcel_height(layout, pc, 1)
                if a.y >= ph_max:
                    return {"ok":false,"error":"该区域建筑层高仅 %d 层，请先用「调分区层高」把这片地块加高后再铺 %d 层楼板。" % [ph_max, a.y + 1]}
            tiles[cell]=true;changed=true
    var candidate := layout.duplicate()
    candidate.schema_version=3
    candidate.floor_tiles=[]
    for cell in tiles:candidate.floor_tiles.append([cell.x,cell.y,cell.z])
    for field in ["floor_finishes","ceilings"]:
        candidate[field]=candidate.get(field,[]).filter(func(row):return row[1]==0 or tiles.has(Storeys.key(row)))
    rules.placement_error=""
    if not rules._valid_storeys(candidate):return {"ok":false,"error":rules.placement_error}
    return {"ok":true,"layout":candidate,"changed":changed}

func remember() -> void:
    history.remember(document.snapshot())

func undo() -> bool:
    var state: Variant=history.undo(document.snapshot())
    return state!=null and document.replace(state,rules)

func redo() -> bool:
    var state: Variant=history.redo(document.snapshot())
    return state!=null and document.replace(state,rules)
