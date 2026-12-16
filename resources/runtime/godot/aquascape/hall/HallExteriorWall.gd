extends RefCounted
## Derived perimeter, never persisted as user-placeable objects.
const Footprint=preload("../HallFootprint.gd")
const Architecture=preload("HallArchitecture.gd")
const Joints=preload("HallWallJoints.gd")
const DEFAULT={"profile":"plain","depth":.45,"relief":.75,"size":1.1,"finish":5}
const THEMES := ["sumida_slate", "sumida_warm", "abyss_blue", "artis_concrete", "churaumi_abyss", "teal_oak", "ivory_limestone", "deep_submarine", "coastal_day", "acnh_serene", "smooth_coastal", "smooth_gallery", "smooth_sumida", "smooth_abyss", "mh_coral", "mh_bamboo", "mh_concrete", "mh_nautilus"]
const THEME_NAMES := ["墨田深海蓝灰 · 暖柚木", "墨田暖木 · 浅砂石", "深海绀青蓝调", "阿姆斯特丹清水灰 · 暖木", "深海剧场炭黑板岩", "博物海青 · 暖橡木", "古典象牙 · 暖石灰", "深海潜艇 · 蓝灰钢", "双点海滨明朗馆", "动森清雅博物", "丝滑双点海滨馆", "现代海滨美术馆", "墨田暖木水光馆 S", "深海琉璃剧场 S", "珊瑚洞石宫", "雨林柚木馆", "安藤清水混凝土", "凡尔纳黄铜潜艇"]

static func settings(layout: Dictionary) -> Dictionary:
    var result := DEFAULT.duplicate()
    var raw: Variant = layout.get("exterior_wall", {})
    if raw is Dictionary:
        result.merge(raw, true)
    return result

static func theme(layout: Dictionary) -> String:
    var raw: Variant = layout.get("exterior_wall", {})
    if raw is Dictionary:
        var t := str(raw.get("theme", "sumida_slate"))
        if t in THEMES:
            return t
    return "sumida_slate"

static func valid(value: Variant) -> bool:
    if not value is Dictionary:return false
    for key in value:
        if key not in DEFAULT and key != "theme":return false
    var data := DEFAULT.duplicate();data.merge(value,true)
    if value.has("theme") and not (value.theme is String and value.theme in THEMES):return false
    return data.profile in ["plain","rock","museum","modern","coastal","acnh","smooth_coastal","smooth_gallery","smooth_sumida","smooth_abyss"] and Architecture.number(data.depth,.1,1.2) and Architecture.number(data.relief,0,1) and Architecture.number(data.size,.6,2) and Architecture.wall_id(data.finish,false)

static func walls(parcels: Array,options: Dictionary) -> Array:
    if options.get("profile","plain")!="rock":return []
    var out: Array=[]
    for cell in parcels:
        var rect := Footprint.rect(cell)
        for edge in [Vector2i.LEFT,Vector2i.RIGHT,Vector2i.UP,Vector2i.DOWN]:
            if Footprint.has(parcels,[cell[0]+edge.x,cell[1]+edge.y]):continue
            var at := rect.get_center()+Vector2(edge)*rect.size*.5
            out.append({"id":"exterior-%s-%s-%s-%s" % [cell[0],cell[1],edge.x,edge.y],
                "kind":"wall","name":"自动外墙","at":[at.x,at.y],"yaw":PI/2 if edge.x!=0 else 0.0,"scale":1.0,
                "length":rect.size.y if edge.x!=0 else rect.size.x,"height":4.6,"thickness":.2,"door":false,
                "wall_profile":"rock","wall_finish":options.get("finish",5),
                "rock_depth":options.get("depth",.45),"rock_relief":options.get("relief",.75),"rock_size":options.get("size",1.1),
                "rock_seed":posmod(int(at.x*13+at.y*37+edge.x*17),9999),"_cutaway":edge==Vector2i.DOWN})
    var ends := Joints.offsets(out.map(func(data):return Joints.wall(data)))
    for i in out.size():out[i]._wall_ends=ends[i]
    return out
