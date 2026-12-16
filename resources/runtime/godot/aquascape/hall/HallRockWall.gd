extends RefCounted
## S-Class sculpted stratified rock envelope. Render, static collision and navigation share these vertices.
const Architecture=preload("HallArchitecture.gd")
const MAX_TRIANGLES=16000
static var cache: Dictionary={}

static func build(data: Dictionary,ends: Vector2=Vector2.ZERO) -> Dictionary:
    var key := str([data.get("length",4),Architecture.height(data),data.get("thickness",.18),
        Architecture.opening(data),Architecture.aperture(data),data.get("rock_depth",.65),
        data.get("rock_relief",.75),data.get("rock_size",1.1),data.get("rock_seed",7),ends])
    if cache.has(key):return cache[key]
    var h := Architecture.height(data)
    var core := Architecture.wall_core_depth(data)
    var left := -float(data.length)*.5-ends.x*core*.5
    var right := float(data.length)*.5+ends.y*core*.5
    var hole := Architecture.aperture(data)
    var opened := Architecture.opening(data)!="none"
    var size := float(data.get("rock_size",1.1))
    # Finer smooth stratified grid (no jagged cell pyramids!) staying strictly within QA triangle budgets.
    var xs := _axis(left,right,size*.56,42,[hole.position.x,hole.end.x] if opened else [])
    var ys := _axis(0,h,size*.46,36,[hole.position.y,hole.end.y] if opened else [])
    var cells: Dictionary={}
    var fronts: Dictionary={};var backs: Dictionary={}
    var seed := int(data.get("rock_seed",7))
    var relief := float(data.get("rock_relief",.75))
    var depth := float(data.get("rock_depth",.65))
    var phase := float(seed % 97) * 0.37
    var span_x := maxf(right - left, 0.5)
    for j in ys.size():
        for i in xs.size():
            var x: float=xs[i];var y: float=ys[j]
            var on_x_edge := i==0 or i==xs.size()-1 or (opened and (absf(x-hole.position.x)<.001 or absf(x-hole.end.x)<.001))
            var on_y_edge := j==0 or j==ys.size()-1 or (opened and (absf(y-hole.position.y)<.001 or absf(y-hole.end.y)<.001))
            if not on_x_edge:
                x += sin(y * 1.65 + phase + float(i) * 0.7) * minf(xs[i]-xs[i-1],xs[i+1]-xs[i]) * 0.24 * relief
            if not on_y_edge:
                y += cos(x * 1.15 - phase + float(j) * 0.5) * minf(ys[j]-ys[j-1],ys[j+1]-ys[j]) * 0.22 * relief
            if j==ys.size()-1:
                # Natural gently rolling cliff ridge crest
                y -= 0.08 * relief * (0.5 + 0.5 * sin(x * 1.3 + phase))
            var id := Vector2i(i,j)
            for sign in [-1,1]:
                var sp := phase + float(sign) * 2.13
                # Smooth horizontal sedimentary cliff strata + broad rounded rock lobes
                var wx := x / maxf(size, 0.45)
                var wy := y / maxf(size * 0.75, 0.35)
                var strata := 0.48 * sin(wy * 2.60 + 0.42 * sin(wx * 1.10 + sp) + sp) \
                    + 0.30 * sin(wy * 5.10 + 0.50 * cos(wx * 1.65 - sp) + 1.1) \
                    + 0.22 * sin(wy * 3.40 + 0.65 * sin(wy * 3.40 + sp))
                var lobe := 0.55 * sin(wx * 1.45 + 0.55 * sin(wy * 1.55) + sp) * cos(wy * 0.95 + 0.4) \
                    + 0.30 * cos(wx * 2.65 - 0.42 * cos(wy * 2.2) + sp * 0.7) \
                    + 0.15 * sin(wx * 3.6 + wy * 2.1 + sp)
                var wave := clampf(0.50 + 0.40 * strata + 0.30 * lobe, 0.04, 0.98)
                # Gently tuck cliff edges smoothly toward wall ends & apertures for clean architecture joints
                var edge_fade := 1.0
                if opened:
                    var dx := maxf(hole.position.x - x, maxf(0.0, x - hole.end.x))
                    var dy := maxf(hole.position.y - y, maxf(0.0, y - hole.end.y))
                    edge_fade = minf(edge_fade, clampf(Vector2(dx, dy).length() / 0.35, 0.35, 1.0))
                var end_dist := minf(x - left, right - x)
                if span_x > 1.2:
                    edge_fade = minf(edge_fade, clampf(end_dist / 0.25, 0.55, 1.0))
                var foot := 0.18 * pow(maxf(0.0, 1.0 - y / 0.72), 2.0)
                var profile := lerpf(0.46, (0.24 + 0.64 * wave) * edge_fade + foot, relief)
                var z: float = sign * (core * 0.5 + depth * profile)
                if sign > 0: fronts[id] = Vector3(x, y, z)
                else: backs[id] = Vector3(x, y, z)
    for j in ys.size()-1:
        for i in xs.size()-1:
            if opened and hole.has_point(Vector2((xs[i]+xs[i+1])*.5,(ys[j]+ys[j+1])*.5)):continue
            cells[Vector2i(i,j)]=true
    var triangles := PackedVector3Array()
    var volumes: Array[AABB]=[]
    for id: Vector2i in cells:
        var corners: Array[Vector2i]=[id,id+Vector2i.RIGHT,id+Vector2i.ONE,id+Vector2i.DOWN]
        var volume := AABB(fronts[id],Vector3.ZERO)
        for sign in [-1,1]:
            var pts: Array[Vector3]=[]
            for corner in corners:
                var p: Vector3 = fronts[corner] if sign > 0 else backs[corner]
                pts.append(p)
                volume = volume.expand(p)
            _quad(triangles, pts, Vector3(0, 0, sign))
        volumes.append(volume)
        # Watertight end, top, floor and aperture reveals
        for k in 4:
            var neighbor: Vector2i=id+[Vector2i.UP,Vector2i.RIGHT,Vector2i.DOWN,Vector2i.LEFT][k]
            if cells.has(neighbor):continue
            var a := corners[k];var b := corners[(k+1)%4]
            _quad(triangles,[fronts[a],backs[a],backs[b],fronts[b]],
                [Vector3.DOWN,Vector3.RIGHT,Vector3.UP,Vector3.LEFT][k])
    assert(triangles.size()/3<=MAX_TRIANGLES,"Complete rock wall exceeds its architectural mesh budget")
    var builder := SurfaceTool.new();builder.begin(Mesh.PRIMITIVE_TRIANGLES)
    for i in range(0,triangles.size(),3):
        for j in 3:
            var v: Vector3 = triangles[i+j]
            builder.set_smooth_group(1)
            builder.set_uv(Vector2(v.x * 0.35, v.y * 0.35))
            builder.add_vertex(v)
    builder.index()
    builder.generate_normals()
    var mesh := builder.commit()
    var shape := ConcavePolygonShape3D.new();shape.set_faces(mesh.get_faces())
    var result := {"mesh":mesh,"shape":shape,"volumes":volumes,"triangles":triangles.size()/3}
    if cache.size()>=32:cache.erase(cache.keys()[0])
    cache[key]=result
    return result

static func _axis(start: float,finish: float,step: float,limit: int,cuts: Array) -> Array[float]:
    var result: Array[float]=[start,finish]
    var count := clampi(ceili((finish-start)/step),2,limit)
    for i in range(1,count):
        var value := lerpf(start,finish,float(i)/float(count))
        var near_cut := false
        for cut in cuts:
            if absf(value-cut)<step*.30:near_cut=true
        if not near_cut:result.append(value)
    for cut in cuts:
        if cut>start+.001 and cut<finish-.001:result.append(cut)
    result.sort();return result

static func _quad(out: PackedVector3Array,p: Array,normal: Vector3) -> void:
    for tri in [[0,1,2],[0,2,3]]:
        var a: Vector3=p[tri[0]];var b: Vector3=p[tri[1]];var c: Vector3=p[tri[2]]
        if (b-a).cross(c-a).dot(normal)>0:
            out.append(a);out.append(c);out.append(b)
        else:out.append(a);out.append(b);out.append(c)
