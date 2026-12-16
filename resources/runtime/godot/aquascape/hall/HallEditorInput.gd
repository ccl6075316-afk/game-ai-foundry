extends RefCounted
## Build-mode input adapter. Issues host commands; owns no scene or persistence.

func canvas_input(host: Control,event: InputEvent) -> void:
    if event is InputEventMouseMotion:
        host.pointer=event.position*Vector2(host.viewport.size)/host.canvas.size
        if host.editor.panning:
            var right: Vector3=host.editor_camera.global_basis.x
            var forward := Vector3(right.z,0,-right.x)
            host.camera_target+=(-right*event.relative.x+forward*event.relative.y)*host.view_size/1080;host._camera()
        if host.editor.orbiting:host.yaw-=event.relative.x*.005;host.pitch=clampf(host.pitch+event.relative.y*.004,.02,PI/2);host._camera()
        if host.editor.brush_painting and host.editor.pending_kind in ["finish_brush", "finish_brush_erase"]:
            if not (event.button_mask & MOUSE_BUTTON_MASK_LEFT):
                host.editor.brush_painting = false
                host.editor.brush_remembered = false
                host.editor.brush_last_cell = Vector3i(999999, 0, 0)
            else:
                var bat: Variant = host.editor._floor_hit(host.pointer)
                if bat != null:
                    host.editor._brush_stamp_at(bat)
        if host.editor.dragging and host.selected>=0 and host.objects[host.selected].data.id==host.editor.move_selection_id:
            if not (event.button_mask & MOUSE_BUTTON_MASK_LEFT):
                host.editor.dragging=false
            elif host.editor.drag_moved or event.position.distance_to(host.editor.drag_press)>=host.editor.DRAG_SLOP:
                var at: Variant=host.editor._floor_hit(host.pointer)
                if at!=null and host.editor._move_selected(at+host.editor.drag_offset,not host.editor.drag_moved):
                    host.editor.drag_moved=true
        host.editor._preview(host.editor._floor_hit(host.pointer))
    if not event is InputEventMouseButton:return
    host.pointer=event.position*Vector2(host.viewport.size)/host.canvas.size
    if event.button_index==MOUSE_BUTTON_RIGHT:
        if event.pressed and event.shift_pressed:
            host.editor.panning=true;host.editor.orbiting=false
        else:
            host.editor.orbiting=event.pressed
            if not event.pressed:host.editor.panning=false
    if event.button_index==MOUSE_BUTTON_MIDDLE:host.editor.panning=event.pressed
    if event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
        host.view_size=maxf(host.view_size*(.9 if event.button_index==MOUSE_BUTTON_WHEEL_UP else 1.1),1.0 if host.build_editor.shells.session.mode in ["interior","cladding"] else 4.5);host._camera();host.editor._preview(host.editor._floor_hit(host.pointer))
    if event.button_index==MOUSE_BUTTON_LEFT:
        if event.pressed and Input.is_key_pressed(KEY_SPACE):
            host.editor.panning=true;return
        if not event.pressed and host.editor.panning and not Input.is_mouse_button_pressed(MOUSE_BUTTON_MIDDLE):
            host.editor.panning=false;return
        var at: Variant=host.editor._floor_hit(host.pointer)
        if host.editor.pending_kind in ["finish_brush", "finish_brush_erase"]:
            if event.pressed:
                host.editor.brush_painting = true
                host.editor.brush_remembered = false
                host.editor.brush_last_cell = Vector3i(999999, 0, 0)
                if at != null:
                    host.editor._brush_stamp_at(at)
                    host.editor._preview(at)
            else:
                host.editor.brush_painting = false
                host.editor.brush_remembered = false
                host.editor.brush_last_cell = Vector3i(999999, 0, 0)
            return
        if host.editor.pending_kind in ["floor","floor_erase"]+host.editor.Architecture.REGION_TOOLS:
            if event.pressed:host.editor.floor_anchor=at;host.editor._preview(at)
            elif host.editor.floor_anchor!=null:
                if at!=null:host.editor._commit_floor(at)
                else:host.editor.floor_anchor=null;host.editor._preview(null)
            return
        if not event.pressed:host.editor.dragging=false;return
        if host.editor.pending_kind=="eyedropper":
            host.editor._eyedrop_at(host.pointer)
        elif host.editor.pending_kind=="parcel":
            if at!=null:host.editor._expand_at(at);host.editor._preview(host.editor._floor_hit(host.pointer))
        elif host.editor.pending_kind=="parcel_erase":
            if at!=null:host.editor._shrink_at(at);host.editor._preview(host.editor._floor_hit(host.pointer))
        elif host.editor.pending_kind=="parcel_height":
            if at!=null:host.editor._adjust_parcel_height_at(at);host.editor._preview(host.editor._floor_hit(host.pointer))
        elif host.editor.pending_kind=="wall":
            if at!=null:
                if host.editor.wall_anchor==null:
                    var marker := AABB(Vector3(at.x-.01,0,at.z-.01),Vector3(.02,.1,.02))
                    if host.Footprint.contains(host.parcels,marker):host.editor.wall_anchor=at;host.notice="已选起点，点击终点建墙；Esc 取消。"
                    else:host.notice="起点需要在已扩建地基内。"
                else:host.editor._commit_wall(host.editor.wall_anchor,at)
                host.editor._preview(at)
        elif host.editor.pending_kind!="":
            if at!=null:host.editor._add_at(host.editor.pending_kind,at)
        else:
            var previous: int=host.selected
            host.selected=host._pick(host.pointer)
            host._sync_panel()
            var id: String=host.objects[host.selected].data.id if host.selected>=0 else ""
            host.editor.dragging=at!=null and id!="" and host.selected==previous and id==host.editor.move_selection_id
            host.editor.move_selection_id=id
            if host.editor.dragging:
                host.editor.drag_press=event.position
                host.editor.drag_offset=host.objects[host.selected].node.position-at
                host.editor.drag_moved=false

func key_input(host: Control,event: InputEvent) -> void:
    if host.tank_session.active_editor!=null or not host.editing or not event is InputEventKey or not event.pressed or event.echo:return
    var focus := host.get_viewport().gui_get_focus_owner()
    var typing := focus is LineEdit or focus is TextEdit
    var accel: bool = event.ctrl_pressed or event.meta_pressed
    if accel:
        if typing:return
        if event.keycode==KEY_Z:
            if event.shift_pressed:host._redo()
            else:host._undo()
        if event.keycode==KEY_Y:host._redo()
        if event.keycode==KEY_S:host._save_layout()
        if event.keycode==KEY_D:host.editor._duplicate_selected()
        return
    if typing:return
    if event.keycode==KEY_I:
        host.editor._set_tool("" if host.editor.pending_kind=="eyedropper" else "eyedropper")
        return
    if host.editor.pending_kind!="":
        if event.keycode in [KEY_Q,KEY_E] and host.editor.pending_kind in ["tank","bench","plinth"]:
            host.editor.pending_yaw+=deg_to_rad(15)*(-1 if event.keycode==KEY_Q else 1);host.editor._preview(host.editor._floor_hit(host.pointer))
        return
    if event.keycode==KEY_Q:host.editor._rotate_selected(-1)
    if event.keycode==KEY_E:host.editor._rotate_selected(1)
    if event.keycode in [KEY_DELETE, KEY_BACKSPACE]:host.editor._delete_selected()
