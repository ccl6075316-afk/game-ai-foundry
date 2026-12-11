extends RefCounted

const Interior = preload("tank_design/ShellInterior.gd")
const Finished = preload("tank_design/FinishedShell.gd")
var stock := {}
var layout := {}
var tanks := {}
var locations := {}
var members := {}
var capacity := 0
var save: Callable

func configure(rows: Array, document: Dictionary, limit: int, commit: Callable) -> void:
    stock.clear()
    for row in rows:
        stock[row.uid] = row
    capacity = limit
    save = commit
    layout = document
    index_layout()

func index_layout() -> void:
    tanks.clear()
    locations.clear()
    members.clear()
    for tank in layout.get("objects", []):
        if tank.kind != "shell": continue
        tanks[tank.id] = tank
        for item in tank.get("interior", {}).get("fish", []):
            var uid: String = item.get("stock", "")
            if stock.has(uid):
                locations[uid] = tank.id
                if not str(item.get("school", "")).is_empty():
                    members[uid] = item.school

func location(uid: String) -> String:
    return stock[uid].get("legacy", locations.get(uid, ""))

func location_name(place: String) -> String:
    if place.is_empty(): return "暂养区"
    return tanks.get(place, {}).get("name", place)

func holding_count() -> int:
    var n := 0
    for uid in stock:
        if location(uid) == "": n += 1
    return n

func change(ids: Array, action: String, value := "") -> String:
    if ids.is_empty(): return "请先选择鱼只。"
    var selected := {}
    for uid in ids:
        if not stock.has(uid) or stock[uid].has("legacy"): return "旧展缸记录仅供查看。"
        selected[uid] = true
    var src: String = location(ids[0])
    var species: String = stock[ids[0]].species
    for uid in selected:
        if location(uid) != src: return "请选择同一位置的鱼只。"
        if action == "school" and stock[uid].species != species: return "只有同种鱼可以编群。"
    var candidate := layout.duplicate(true)
    var dest: Dictionary = {}
    var groups := {}
    for uid in selected:
        if members.has(uid): groups[members[uid]] = true
    if action == "move":
        if src == value: return "鱼只已经在这里。"
        if value == "" and holding_count() + selected.size() > capacity: return "暂养位不足，整批鱼仍在原缸。"
        if value != "" and not tanks.has(value): return "目标展缸不存在。"
    elif action == "school":
        if src.is_empty(): return "请先把鱼放入同一个展缸。"
        if value != "" and selected.size() < 2:
            var exists := false
            for uid in members:
                if uid != ids[0] and members[uid] == value and location(uid) == src and stock[uid].species == species: exists = true
            if not exists: return "创建鱼群至少需要两条鱼。"
    else: return "未知操作。"
    for tank in candidate.get("objects", []):
        if tank.id == value and action == "move": dest = tank
        if tank.id != src: continue
        var bed: Dictionary = tank.get("interior", {})
        var keep := []
        for item in bed.get("fish", []):
            if selected.has(item.get("stock", "")):
                if action == "move": continue
                if value == "": item.erase("school")
                else: item.school = value
            keep.append(item)
        bed.fish = keep
        # A remaining singleton becomes an individually managed fish.
        var counts := {}
        for item in keep:
            if item.has("school"): counts[item.school] = counts.get(item.school, 0) + 1
        for item in keep:
            if groups.has(item.get("school", "")) and counts.get(item.school, 0) == 1: item.erase("school")
    if not dest.is_empty():
        var bed: Dictionary = dest.get("interior", Finished.DEFAULT_BED.duplicate(true))
        dest.interior = bed
        if not bed.has("fish"): bed.fish = []
        var moved_counts := {}
        for uid in selected:
            var group: String = members.get(uid, "")
            moved_counts[group] = moved_counts.get(group, 0) + 1
        var taken := {}
        for resident in bed.fish:
            if resident.has("school"): taken[resident.school] = true
        var renamed := {}
        for group in moved_counts:
            if group == "" or moved_counts[group] < 2: continue
            var name: String = group
            var n := 1
            while taken.has(name) or (name != group and moved_counts.has(name)):
                name = "鱼群 %02d" % n
                n += 1
            renamed[group] = name
            taken[name] = true
        for uid in selected:
            var id: String = stock[uid].species
            if id not in Interior.Fish.SPECIES: return "该物种尚无可放入展缸的模型。"
            var uv: Variant = Interior.swim_position(dest.design, bed, id)
            if uv == null: return "目标缸的水深或转身空间不足，整批未移动。"
            var item := {"id":id, "stock":uid, "u":uv.x, "v":uv.y}
            var group: String = members.get(uid, "")
            if renamed.has(group): item.school = renamed[group]
            bed.fish.append(item)
    if not save.call(JSON.stringify(candidate, "", true, true)): return "保存失败，鱼只仍保持原状态。"
    layout = candidate
    index_layout()
    return ""

func next_school(place: String) -> String:
    var taken := {}
    for uid in members:
        if location(uid) == place: taken[members[uid]] = true
    var n := 1
    while taken.has("鱼群 %02d" % n): n += 1
    return "鱼群 %02d" % n
