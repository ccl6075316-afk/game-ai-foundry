extends RefCounted
## Interior positions are fractions of the footprint bounds, independent of the hall transform.
const Design = preload("ShellDesign.gd")
const Fish = preload("../FishDisplayCatalog.gd")
const PropTransform = preload("../editor/PropTransform.gd")
const Algae = preload("StoneAlgae.gd")
const WaterProfile = preload("../TankWaterProfile.gd")
const LightingRig = preload("ShellLightingRig.gd")
const BubbleRig = preload("ShellBubbleRig.gd")
const GRID := 24
const MIN_PROP_SCALE := .01
static var decor: Dictionary = {}
static var lengths: Dictionary = {}

static func assets() -> Dictionary:
    if decor.is_empty():
        var catalogs := [
            "res://assets/aquascape-v5/catalog.json",
            "res://assets/aquascape-decor-v1/catalog.json",
        ]
        for optional in ["aquascape-reef-foundation-v1", "aquascape-expansion-v1", "aquascape-expansion-v2", "aquascape-pbr-v3"]:
            var path := "res://assets/%s/catalog.json" % optional
            if FileAccess.file_exists(path):
                catalogs.append(path)
        for path in catalogs:
            for item in JSON.parse_string(FileAccess.get_file_as_string(path)).assets:
                decor[item.id] = item
    return decor

static func supports_algae(id: String) -> bool:
    return Algae.supports(id) or assets().get(id, {}).get("algae_option", false) == true

static func length_m(id: String) -> float:
    if lengths.is_empty():
        var profiles: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://assets/models/fish/motion/motion.json")).profiles
        for key in profiles:
            lengths[key] = profiles[key].real_length_cm * .01
    return lengths.get(id, 0.0)

static func valid(bed: Dictionary) -> bool:
    if not preload("ShellPassage.gd").valid(bed.get("passage",{})):return false
    var heights = bed.get("heights", [])
    if not heights is Array or (heights.size() != 0 and heights.size() != (GRID+1)*(GRID+1)):return false
    for h in heights:
        if not Design.number(h) or absf(h)>1:return false
    var intensity = bed.get("brightness",1.0)
    if not Design.number(intensity) or intensity<0 or intensity>3 or bed.get("tint","neutral") not in ["neutral","warm","cool"]:return false
    if bed.has("water") and not WaterProfile.valid(bed.water):return false
    if bed.has("lights") and not LightingRig.valid_list(bed.lights):return false
    if bed.has("base_light") and not (bed.base_light is bool):return false
    if bed.has("bubbles") and not BubbleRig.valid_list(bed.bubbles):return false
    if bed.has("bubble_fx") and not BubbleRig.valid_fx(bed.bubble_fx):return false
    if bed.has("mega_schools"):
        var ms = bed.mega_schools
        if not ms is Array or ms.size() > 8:return false
        for m in ms:
            if not m is Dictionary or str(m.get("id", "")) not in Fish.SPECIES:return false
            var cnt = m.get("count", 0)
            if not Design.number(cnt) or int(cnt) < 1 or int(cnt) > 1200:return false
            if str(m.get("style", "baitball")) not in ["baitball", "river"]:return false
    for key in ["props","fish"]:
        var list = bed.get(key,[])
        if not list is Array:return false
        for item in list:
            if not item is Dictionary or not item.get("id") is String:return false
            if key=="props":
                if not assets().has(item.id) or not PropTransform.valid(item,MIN_PROP_SCALE,INF):return false
                if item.has("algae") and (not item.algae is bool or not supports_algae(item.id)):return false
                if not Design.number(item.get("lift_m",0.0)):return false
                if not Vector3(0,item.get("lift_m",0.0),0).is_finite():return false
                for field in ["rotation","stretch"]:
                    if item.has(field) and not PropTransform.vector(item[field]).is_finite():return false
            if key=="fish" and (item.id not in Fish.SPECIES or not item.get("stock","") is String):return false
            for axis in ["u","v"]:
                if not Design.number(item.get(axis)) or item[axis]<0 or item[axis]>1:return false
    return true

static func bounds(design: Dictionary) -> Rect2:
    var b := Design.bounds(design)
    return Rect2(b.position.x,b.position.z,b.size.x,b.size.z)

static func clearance(p: Vector2,path: PackedVector2Array) -> float:
    if not Geometry2D.is_point_in_polygon(p,path):return 0
    var result := INF
    for i in path.size():
        result=minf(result,p.distance_to(Geometry2D.get_closest_point_to_segment(p,path[i],path[(i+1)%path.size()])))
    return result

static func waterline(height: float) -> float:
    return height-minf(.09,height*.05)

static func effective_waterline(height: float, bed: Dictionary) -> float:
    var full_wl := waterline(height)
    var wcfg := WaterProfile.from_shell_interior(bed)
    var level := clampf(float(wcfg.get("water_level", 1.0)), 0.25, 1.0)
    var base_y := 0.04 if str(bed.get("substrate", "fine_sand")) == "bare" else float(bed.get("depth_cm", 5.0)) * 0.01
    var min_wl := minf(full_wl, maxf(base_y + 0.14, 0.22))
    return clampf(full_wl * level, min_wl, full_wl)

static func floor_y(uv: Vector2, bed: Dictionary, height: float) -> float:
    if bed.substrate=="bare":return .04
    var base := float(bed.depth_cm)*.01
    var heights: Array=bed.get("heights",[])
    if heights.is_empty():return base
    var grid := uv.clamp(Vector2.ZERO,Vector2.ONE)*GRID
    var x := mini(floori(grid.x),GRID-1)
    var z := mini(floori(grid.y),GRID-1)
    var i := z*(GRID+1)+x
    var lower := lerpf(heights[i],heights[i+1],grid.x-x)
    var upper := lerpf(heights[i+GRID+1],heights[i+GRID+2],grid.x-x)
    return clampf(base+lerpf(lower,upper,grid.y-z)*waterline(height),.005,waterline(height)*.76)

static func prop_anchor_y(id: String, uv: Vector2, bed: Dictionary, height: float, basis: Basis, local_bounds: AABB) -> float:
    if assets()[id].get("placement_anchor") in ["water_surface", "top_hang"]:
        return effective_waterline(height, bed) - .004 - (Transform3D(basis, Vector3.ZERO) * local_bounds).end.y
    return floor_y(uv,bed,height)

static func prop_pose(item: Dictionary,box: Rect2,path: PackedVector2Array,bed: Dictionary,height: float,local_bounds: AABB) -> Transform3D:
    var uv:=Vector2(item.u,item.v)
    var p:=box.position+box.size*uv
    var floor_height:=floor_y(uv,bed,height)
    var scales: Vector3
    if item.has("stretch"):
        scales=PropTransform.vector(item.stretch)
    else:
        var default_size: float = assets()[item.id].get("placement_size_m", 0.55)
        var size_m:=minf(default_size,minf(clearance(p,path)*1.35,(waterline(height)-floor_height)*.9))
        scales=Vector3.ONE*size_m
    var rotation:=PropTransform.vector(item.get("rotation",[0,0,0]))
    var basis := Basis.from_euler(rotation).scaled_local(scales)
    var y := prop_anchor_y(item.id, uv, bed, height, basis, local_bounds) + float(item.get("lift_m", 0))
    return Transform3D(basis, Vector3(p.x, y, p.y))

static func prop_fits(pose: Transform3D,local_bounds: AABB,path: PackedVector2Array,height: float) -> bool:
    if not pose.is_finite():return false
    var extent:=pose*local_bounds
    if not extent.is_finite() or extent.position.y<-.001 or extent.end.y>height+.001:return false
    var points:=PackedVector2Array()
    for i in 8:
        var point:=pose*local_bounds.get_endpoint(i)
        points.append(Vector2(point.x,point.z))
    var hull:=Geometry2D.convex_hull(points)
    if hull.size()>1:hull.remove_at(hull.size()-1)
    for point in hull:
        if not Geometry2D.is_point_in_polygon(point,path):return false
    # The corners can lie inside a concave tank while an edge crosses a recess.
    for outside in Geometry2D.clip_polygons(hull,path):
        if Geometry2D.triangulate_polygon(outside).size()>0:return false
    return true

static func sculpt(bed: Dictionary, uv: Vector2, extent: Vector2, raise: bool, radius: float, height: float) -> void:
    var heights: Array = bed.get("heights",[]).duplicate()
    if heights.is_empty():
        heights.resize((GRID+1)*(GRID+1))
        heights.fill(0.0)
    for z in GRID+1:
        for x in GRID+1:
            var distance := ((Vector2(x,z)/GRID-uv)*extent).length()
            if distance>=radius:continue
            var i:=z*(GRID+1)+x
            var strength := .05*(1-smoothstep(0,radius,distance))/waterline(height)
            var base := float(bed.depth_cm)*.01
            heights[i]=clampf(heights[i]+(strength if raise else -strength),(.005-base)/waterline(height),.76-base/waterline(height))
    bed.heights=heights

static func swim_clearance(species: String) -> float:
    return maxf(.01,length_m(species)*.78)

static func swim_position(design: Dictionary,bed: Dictionary,species: String) -> Variant:
    if not fish_depth_ok(design,bed,{"id":species}):return null
    var path:=Design.contour(design)
    var box:=bounds(design)
    var required:=swim_clearance(species)
    var positions:=PackedVector2Array()
    for fish in bed.get("fish",[]):
        positions.append(box.position+box.size*Vector2(fish.u,fish.v))
    var candidates:=PackedVector2Array([box.get_center()])
    for y in range(1,12):
        for x in range(1,12):
            candidates.append(box.position+box.size*Vector2(x,y)/12)
    # Narrow pockets in a concave outline can fall between the grid points.
    for pocket in Geometry2D.offset_polygon(path,-required):
        var triangles:=Geometry2D.triangulate_polygon(pocket)
        for i in range(0,triangles.size(),3):
            candidates.append((pocket[triangles[i]]+pocket[triangles[i+1]]+pocket[triangles[i+2]])/3)
    var highest:=-INF
    var best:Variant=null
    for point in candidates:
        var gap:=clearance(point,path)
        if gap<required:continue
        var score:=gap
        for other in positions:score=minf(score,point.distance_to(other))
        if score>highest:
            highest=score
            best=(point-box.position)/box.size
    return best

static func fits(design: Dictionary, bed: Dictionary) -> bool:
    if preload("ShellPassage.gd").problem(design,bed)!="":return false
    var path:=Design.contour(design)
    var box:=bounds(design)
    for key in ["fish","props"]:
        for item in bed.get(key,[]):
            var gap:=clearance(box.position+box.size*Vector2(item.u,item.v),path)
            if gap<.01:return false
            if key=="fish" and (gap<swim_clearance(item.id) or not fish_depth_ok(design,bed,item)):return false
    return true

static func fish_depth_ok(design: Dictionary,bed: Dictionary,item: Dictionary) -> bool:
    var max_floor:=float(bed.depth_cm)*.01
    for h in bed.get("heights",[]):max_floor=maxf(max_floor,float(bed.depth_cm)*.01+h*waterline(design.height))
    return waterline(design.height)-max_floor>=length_m(item.id)*.58
