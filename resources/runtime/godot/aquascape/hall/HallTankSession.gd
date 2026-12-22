extends RefCounted
## Handles close-up tank inspection camera (gallery / fish / underwater) for custom shell tanks.
const LightingRig = preload("../tank_design/ShellLightingRig.gd")

class ObserveLightProxy extends RefCounted:
    var _owner_ref: WeakRef
    var mode := "interior"
    var draft: Dictionary:
        get:
            var s = _owner_ref.get_ref() if _owner_ref != null else null
            if s == null:
                return {}
            var row: Dictionary = s.current_tank_row()
            return row.data if not row.is_empty() else {}
    var contents: Node3D:
        get:
            var s = _owner_ref.get_ref() if _owner_ref != null else null
            if s == null:
                return null
            var row: Dictionary = s.current_tank_row()
            return row.node.get_node_or_null("Shell/Contents") if not row.is_empty() and is_instance_valid(row.node) else null
    func _init(s: RefCounted) -> void:
        _owner_ref = weakref(s)
    func update_bed(patch: Dictionary, remember: bool = true) -> void:
        var s = _owner_ref.get_ref() if _owner_ref != null else null
        if s != null:
            s.update_current_tank_bed(patch, remember)

var host: Control
var light_proxy: ObserveLightProxy
var inspecting := false
var inspection_mode := "gallery" # "gallery" (theater window), "fish" (follow fish), "underwater" (Snell's window look-up)
var inspection_camera: Camera3D
var inspection_tank_id := ""
var inspection_fish := 0
var inspection_distance := 2.4
var inspection_yaw := 0.0
var inspection_pitch := .08
var active_editor

func _init(hall: Control) -> void:
    host = hall
    light_proxy = ObserveLightProxy.new(self)

func create_camera(world: Node3D) -> void:
    inspection_camera = Camera3D.new()
    inspection_camera.near = .025
    inspection_camera.far = 100
    inspection_camera.fov = 62
    world.add_child(inspection_camera)

func can_inspect_selected() -> bool:
    if host.selected<0 or host.selected>=host.objects.size():return false
    return host.objects[host.selected].data.kind=="shell"

func shell_rows() -> Array[Dictionary]:
    var out: Array[Dictionary] = []
    for i in host.objects.size():
        var row: Dictionary = host.objects[i]
        if row.data.kind == "shell":
            out.append({"index": i, "row": row})
    return out

func current_tank_row() -> Dictionary:
    if not inspecting or inspection_tank_id.is_empty():
        return {}
    for row in host.objects:
        if row.data.kind == "shell" and str(row.data.id) == inspection_tank_id:
            return row
    return {}

func current_base_light() -> bool:
    var row := current_tank_row()
    if row.is_empty():
        return false
    return LightingRig.base_light_enabled(row.data.get("interior", {}))

func toggle_current_base_light() -> bool:
    var next_on := not current_base_light()
    update_current_tank_bed({"base_light": next_on}, true)
    host.notice = "【%s】环境底光已%s（%s）。" % [current_tank_label(), "开启" if next_on else "关闭", "含大厅漫反射保底" if next_on else "纯独立灯具物理照明"]
    return next_on

func update_current_tank_bed(patch: Dictionary, _remember: bool = true) -> void:
    var row := current_tank_row()
    if row.is_empty():
        return
    var interior: Dictionary = row.data.get("interior", {})
    for k in patch:
        interior[k] = patch[k]
    row.data["interior"] = interior
    if patch.has("substrate") or patch.has("depth_cm"):
        var shell_mi := row.node.get_node_or_null("Shell") as MeshInstance3D if is_instance_valid(row.node) else null
        if shell_mi != null:
            shell_mi.mesh = preload("../tank_design/FinishedShell.gd").build(row.data)
    var contents: Node3D = row.node.get_node_or_null("Shell/Contents") if is_instance_valid(row.node) else null
    if contents != null and contents.has_method("sync"):
        contents.sync(row.data, interior)
    host._sync_panel()

func current_tank_label() -> String:
    var shells := shell_rows()
    for si in shells.size():
        if str(shells[si].row.data.id) == inspection_tank_id:
            var nm := str(shells[si].row.data.get("name", "展缸"))
            return "%d/%d · %s" % [si + 1, shells.size(), nm]
    return ""

func inspect_tank_by_id(tank_id: String) -> void:
    for i in host.objects.size():
        var row: Dictionary = host.objects[i]
        if row.data.kind == "shell" and str(row.data.id) == tank_id:
            var lvl := int(row.data.get("level", 0))
            if "active_level" in host and lvl != host.active_level:
                host.active_level = clampi(lvl, 0, host.highest_level)
                if host.editor != null and host.editor.has_method("_refresh_floor_view"):
                    host.editor._refresh_floor_view(false, true)
            host.selected = i
            _start_inspection(true)
            return

func step_tank(delta_step: int) -> void:
    var shells := shell_rows()
    if shells.is_empty():
        return
    var cur := -1
    for si in shells.size():
        if str(shells[si].row.data.id) == inspection_tank_id:
            cur = si
            break
    var next_si := 0 if cur < 0 else posmod(cur + delta_step, shells.size())
    inspect_tank_by_id(str(shells[next_si].row.data.id))

func _start_inspection(reset: bool=true) -> void:
    if not can_inspect_selected():
        host.notice="先选择一个展缸，再进入观察。"
        return
    var row: Dictionary=host.objects[host.selected]
    inspection_tank_id=row.data.id;inspecting=true;host.looking=false;host.editor.dragging=false
    if reset:
        inspection_fish = 0
        var b: AABB = host._bounds(row.data)
        var sz: Vector3 = b.size * float(row.data.scale)
        inspection_mode = "gallery"
        inspection_distance = clampf(maxf(sz.x * 0.44, sz.y * 0.96) + sz.z * 0.5, 2.8, 14.5)
        inspection_yaw = 0.0
        inspection_pitch = 0.02
    inspection_camera.fov = 54.0
    host.panel.side.hide();host.panel.floor_panel.hide()
    if host.get("scenery_panel") != null and is_instance_valid(host.scenery_panel):
        host.scenery_panel.hide()
    host.editor_camera.current=false;host.eye.current=false;inspection_camera.current=true
    if is_instance_valid(host.hall_lighting):host.hall_lighting.set_state(host.hall_lighting.enabled,false)
    Input.mouse_mode=Input.MOUSE_MODE_VISIBLE
    host._sync_panel()
    host.notice="近景观察【%s】：滚轮缩放，右键环绕，[ / ] 切换上一缸/下一缸，Esc 返回。" % current_tank_label()
    _update_inspection()

func set_inspection_mode(mode: String) -> void:
    if not inspecting:
        return
    inspection_mode = mode
    for row in host.objects:
        if row.data.id != inspection_tank_id:
            continue
        var b: AABB = host._bounds(row.data)
        var sz: Vector3 = b.size * float(row.data.scale)
        if mode == "gallery":
            inspection_distance = clampf(maxf(sz.x * 0.52, sz.y * 1.02) + sz.z * 0.5, 3.4, 11.4)
            inspection_yaw = 0.0
            inspection_pitch = -0.06
        elif mode == "underwater":
            inspection_distance = clampf(minf(sz.z * 0.34, 2.5), 0.7, 2.8)
            inspection_yaw = 0.0
            inspection_pitch = -0.62
        else:
            inspection_distance = clampf(sz.length() * 0.45, 1.2, 6.5)
            inspection_yaw = 0.0
            inspection_pitch = 0.06
        break
    _update_inspection()

func _update_inspection() -> void:
    for row in host.objects:
        if row.data.id!=inspection_tank_id:continue
        var b: AABB = host._bounds(row.data)
        var target: Vector3
        if inspection_mode == "gallery":
            var c := b.get_center()
            target = row.node.global_transform * Vector3(c.x, b.position.y + b.size.y * 0.46, c.z)
        elif inspection_mode == "underwater":
            var c := b.get_center()
            target = row.node.global_transform * Vector3(c.x, b.position.y + b.size.y * 0.68, c.z)
        elif row.data.kind=="shell":
            target=row.node.global_transform*b.get_center()
            var contents: Node3D=row.node.get_node_or_null("Shell/Contents")
            if contents!=null and not contents.swimmers.is_empty():
                target=contents.swimmers[posmod(inspection_fish,contents.swimmers.size())].root.global_position
        else:
            continue
        var axis := Vector3(sin(inspection_yaw)*cos(inspection_pitch),sin(inspection_pitch),cos(inspection_yaw)*cos(inspection_pitch))
        axis=row.node.global_basis.orthonormalized()*axis
        inspection_camera.global_position=target+axis*inspection_distance
        inspection_camera.look_at(target);return
    _stop_inspection()

func _stop_inspection() -> void:
    if not inspecting:return
    inspecting=false;host.looking=false;Input.mouse_mode=Input.MOUSE_MODE_VISIBLE
    inspection_camera.current=false;host.editor_camera.current=host.editing;host.eye.current=not host.editing;host.panel.side.visible=host.editing;host.panel.floor_panel.visible=host.editing
    if host.get("scenery_panel") != null and is_instance_valid(host.scenery_panel):
        host.scenery_panel.visible = host.editing
    if host.editor != null and host.editor.has_method("_refresh_floor_view"):
        host.editor._refresh_floor_view(host.editing, host.editing)
    if is_instance_valid(host.hall_lighting):host.hall_lighting.set_state(host.hall_lighting.enabled,host.editing)
    host._sync_panel()
    host.notice="已返回大厅视角。"

func next_fish() -> void:
    inspection_fish += 1
    inspection_mode = "fish"
    _start_inspection(false)

func handle_inspection_input(event: InputEvent) -> bool:
    if not inspecting or not host.looking or not event is InputEventMouseMotion:
        return false
    inspection_yaw -= event.relative.x * .004
    inspection_pitch = clampf(inspection_pitch + event.relative.y * .003, -.65, .85)
    _update_inspection()
    return true

func inspection_canvas_input(event: InputEvent) -> void:
    if not event is InputEventMouseButton:
        return
    if event.button_index == MOUSE_BUTTON_RIGHT:
        host.looking = event.pressed
        Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if event.pressed else Input.MOUSE_MODE_VISIBLE
    elif event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
        var factor := .88 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 1.14
        inspection_distance = clampf(inspection_distance * factor, .22, 18.0)
        _update_inspection()
