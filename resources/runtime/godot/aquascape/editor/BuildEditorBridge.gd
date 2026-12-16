extends RefCounted
## Adapts shared editor controls to hall document commands or tank edit session.
var host: Control
var tank := false
var palette: Control
var gizmo: Control
var drag_asset := ""
var before: Dictionary={}
var selected_node: Node3D
var selection_key := ""
var inspector: Control
var thumbnails: Node
var shells: RefCounted
var shell_inspector: Control

func setup(owner_value: Control,in_tank: bool) -> void:
    host=owner_value;tank=in_tank
    palette=preload("res://scripts/aquarium/editor/BuildPalette.gd").new();host.add_child(palette)
    if tank:
        palette.position=Vector2(0,710)
        palette.size=Vector2(1440,190)
    else:
        palette.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
        palette.offset_left=18;palette.offset_right=-18
        palette.offset_top=-330;palette.offset_bottom=-96
        palette.grow_vertical=Control.GROW_DIRECTION_BEGIN
    var items: Array=[]
    if tank:
        for row in host.decor_entries:
            var category: String={"rock":"石头","wood":"沉木","decor":"人工摆件"}.get(row.get("category","decor"),"人工摆件")
            var name_value: String=row.name_zh
            items.append({"id":row.id,"label":name_value,"category":category,"preview":load(row.material_dir+"/"+row.id+"-front.png")})
        for i in 5:
            var path: String="res://assets/aquascape-sand-v1/fine-sand.png" if i==0 else "res://assets/aquascape-substrates-v2/"+host.SUBSTRATE_BED.MATERIAL_IDS[i]+".png"
            items.append({"id":"substrate_"+str(i),"label":host.SUBSTRATE_NAMES[i],"category":"底床材料","preview":load(path)})
        for pair in [["pour","倒沙 / 堆高"],["remove","吸沙"],["smooth","整平"],["paint","局部换底材"],["select","选择物件"]]:items.append({"id":pair[0],"label":pair[1],"category":"底床工具","preview":preload("res://scripts/aquarium/editor/BuildThumbnailService.gd").tool_icon(pair[0])})
    else:
        shells=preload("../tank_design/HallShellCatalog.gd").new(host)
        items=shells.entries()
        for pair in [["tank_0","小型成品展缸","模块展缸"],["tank_1","中型成品展缸","模块展缸"],["tank_2","标准成品展缸","模块展缸"],["wall","实心隔墙","墙和柱"],["door","门洞隔墙","墙和柱"],["window","窗洞墙","墙和柱"],["half_wall","半高墙","墙和柱"],["wall_wainscot","墙裙压顶墙","墙和柱"],["wall_pilaster","壁柱分段墙","墙和柱"],["wall_recessed","凹面框格墙","墙和柱"],["wall_rock","立体岩壁","墙和柱"],["parcel","扩建地块","地面"],["parcel_erase","拆除空地块","地面"],["parcel_height","调节分区层高","楼梯楼板"],["stair","楼梯","楼梯楼板"],["floor","铺楼板","楼梯楼板"],["floor_erase","拆楼板","楼梯楼板"],["column","方柱","墙和柱"],["column_round","圆柱","墙和柱"],["finish_brush","自由涂刷地板","地面"],["finish","分区铺地材","地面"],["finish_erase","还原地材","地面"],["ceiling","覆盖天花","天花"],["ceiling_erase","取消天花","天花"],["bench","观赏长凳","家具"],["plinth","展示台","家具"]]:items.append({"id":pair[0],"label":pair[1],"category":pair[2]})
        palette.theme=host.panel.theme
    palette.setup("造景目录" if tank else "建造目录",items,"tank" if tank else "hall")
    palette.chosen.connect(choose);palette.drag_started.connect(func(id):drag_asset=id;choose(id))
    palette.drag_finished.connect(func(placed):
        drag_asset=""
        if not placed:_reset_tool())
    inspector=preload("res://scripts/aquarium/editor/BuildInspector.gd").new();host.add_child(inspector)
    if tank:
        inspector.position=Vector2(1126,96)
        inspector.size=Vector2(302,500)
    else:
        inspector.anchor_left=1.0;inspector.anchor_right=1.0
        inspector.anchor_top=0.0;inspector.anchor_bottom=0.0
        inspector.offset_left=-414;inspector.offset_right=-18
        inspector.offset_top=82;inspector.offset_bottom=340
        inspector.custom_minimum_size.x=396
        inspector.grow_horizontal=Control.GROW_DIRECTION_BEGIN
        inspector.clip_contents=true
    inspector.setup();inspector.mode_changed.connect(set_mode)
    host.canvas.build_scope="tank" if tank else "hall";host.canvas.asset_dropped.connect(drop_asset)
    gizmo=preload("res://scripts/aquarium/editor/EditorGizmo.gd").new();host.add_child(gizmo)
    gizmo.planar=not tank;gizmo.started.connect(start);gizmo.changed.connect(change);gizmo.finished.connect(finish)
    if not tank:
        inspector.theme=host.panel.theme
        inspector.add_theme_stylebox_override("panel",host.panel.theme.get_stylebox("panel","PanelContainer"))
        host.panel.side.reparent(inspector.get_child(0),false)
        host.panel.side.add_theme_stylebox_override("panel",StyleBoxEmpty.new())
        shell_inspector=preload("../tank_design/HallShellInspector.gd").new()
        host.add_child(shell_inspector)
        shell_inspector.anchor_left=1.0;shell_inspector.anchor_right=1.0
        shell_inspector.anchor_top=0.0;shell_inspector.anchor_bottom=0.0
        shell_inspector.offset_left=-442;shell_inspector.offset_right=-52
        shell_inspector.offset_top=82;shell_inspector.offset_bottom=82
        shell_inspector.custom_minimum_size.x=390
        shell_inspector.grow_horizontal=Control.GROW_DIRECTION_BEGIN
        shell_inspector.clip_contents=true
        shell_inspector.z_index=6
        shell_inspector.theme=host.panel.theme
        shell_inspector.add_theme_stylebox_override("panel",inspector.get_theme_stylebox("panel"))
        shell_inspector.setup(host)
        palette.tabs.current_tab=0
        var custom := Button.new()
        custom.text="＋ 新建异形缸"
        custom.focus_mode=Control.FOCUS_NONE
        preload("../hall/HallInterfaceStyle.gd").cta_gold(custom)
        palette.header.add_child(custom)
        palette.tabs.tab_changed.connect(func(index):custom.visible=index==0 or palette.tabs.get_tab_title(index)=="展缸")
        custom.pressed.connect(shells.open_workshop)
        var close_pal := Button.new()
        close_pal.text="收起"
        close_pal.focus_mode=Control.FOCUS_NONE
        close_pal.add_theme_font_size_override("font_size", 12)
        preload("../hall/HallInterfaceStyle.gd").style_capsule_chip(close_pal, preload("../hall/HallInterfaceStyle.gd").MUTED, 10, 4)
        close_pal.pressed.connect(func(): host.panel.catalog_open = false)
        palette.header.add_child(close_pal)
        thumbnails=preload("res://scripts/aquarium/editor/BuildThumbnailService.gd").new();host.add_child(thumbnails)
        thumbnails.preview_ready.connect(palette.set_preview);thumbnails.call_deferred("generate",host,items.filter(func(item):return not str(item.id).begins_with("shell_")))

func choose(id: String) -> void:
    gizmo.cancel()
    if tank:
        if id.begins_with("substrate_"):host._choose_substrate(int(id.trim_prefix("substrate_")))
        else:host._set_tool(id)
    else:
        host.panel.water_panel.hide()
        host.editor.wall_custom_preset.clear()
        host.editor.column_custom_preset.clear()
        if shells.templates.has(id):shells.choose(id)
        elif id.begins_with("tank_"):host.panel.choose_tank_size(host, int(id.trim_prefix("tank_")));host.editor._set_tool("tank")
        elif id in ["column","column_round"]:host.editor.column_round=id=="column_round";host.editor._set_tool("column")
        elif id in ["wall","door","window","half_wall","wall_wainscot","wall_pilaster","wall_recessed","wall_rock"]:
            host.editor.wall_with_door=id=="door";host.editor.wall_with_window=id=="window"
            host.editor.wall_half_height=id=="half_wall"
            host.editor.wall_profile_choice={"wall_wainscot":"wainscot","half_wall":"wainscot","wall_pilaster":"pilaster","wall_recessed":"recessed","wall_rock":"rock"}.get(id,"plain")
            host.editor._set_tool("wall")
        else:host.editor._set_tool(id)

func set_mode(value: String) -> void:
    gizmo.cancel();gizmo.mode=value;inspector.set_mode(value);_reset_tool()

func drop_asset(id: String,at: Vector2) -> void:
    choose(id)
    if tank:
        host.pointer=at;host._update_cursor()
        if host._is_decor(id) and host.hit!=null and host.rocks.size()<80:
            host._remember();host._add_rock(id,host.hit,host.ghost_scale,host.ghost_yaw);host._set_tool("select")
        elif id.begins_with("substrate_"):host.notice="已选底床材料，按住左键铺设。"
    else:
        var hit: Variant=host.editor._floor_hit(at*Vector2(host.viewport.size)/host.canvas.size)
        if hit!=null:
            if id in ["floor","floor_erase"] and host.editor.pending_kind!=id:return
            if host.editor.pending_kind in ["tank","shell","bench","plinth","stair","column"]:host.editor._add_at(host.editor.pending_kind,hit)
            elif host.editor.pending_kind in ["floor","floor_erase"]+host.editor.Architecture.REGION_TOOLS:
                host.editor.floor_anchor=hit;host.editor._commit_floor(hit)
            elif host.editor.pending_kind=="parcel":host.editor._expand_at(hit)
            elif host.editor.pending_kind=="parcel_erase":host.editor._shrink_at(hit)
            elif host.editor.pending_kind=="parcel_height":host.editor._adjust_parcel_height_at(hit)
            elif host.editor.pending_kind=="wall":host.editor.wall_anchor=hit;host.notice="已放下墙起点，点击终点建墙。"

func tick() -> void:
    if not is_instance_valid(host):return
    var building: bool=tank or (host.editing and host.tank_session.active_editor==null and not host.tank_session.inspecting)
    var drafting: bool=not tank and shells.session.mode!=""
    if drafting and shells.session.mode=="interior":
        shells.session.tick_brush()
        if shells.session.prop_editor.selected_prop>=0:shells.session.prop_editor.sync_gizmo()
    palette.visible=building and not drafting and (tank or host.panel.catalog_open)
    host.canvas.accepts_assets=palette.visible
    if tank:
        inspector.visible=palette.visible
    else:
        var selected_shell: Dictionary={}
        if building and host.editor.pending_kind=="" and host.selected>=0 and host.selected<host.objects.size():
            if host.objects[host.selected].data.kind=="shell":
                selected_shell=host.objects[host.selected]
                host.panel.water_panel.hide()
        if drafting:selected_shell=shells.session.preview_row()
        shells.handles.sync(selected_shell if shells.session.mode=="shape" else {})
        shell_inspector.bind_row(selected_shell)
        host.panel.visible=not drafting and host.tank_session.active_editor==null
        inspector.visible=building and host.selected>=0 and host.editor.pending_kind=="" and selected_shell.is_empty() and not host.panel.water_panel.visible
        host.panel.side.visible=inspector.visible
        host.panel.inspection_tools.visible=host.tank_session.inspecting
        host.panel.camera_pod.visible=building and not drafting
        host.panel.bottom_dock.visible=building and not drafting
        var right_panel_open: bool = shell_inspector.visible or inspector.visible or host.panel.water_panel.visible
        var vp_w: float = maxf(960.0, host.size.x)
        var max_right_margin: float = 468.0 if right_panel_open else 18.0
        var avail_w: float = maxf(460.0, vp_w - 18.0 - max_right_margin)
        var card_n: int = palette.cards.get_child_count()
        var want_w: float = clampf(float(card_n) * 164.0 + 52.0, 580.0, avail_w)
        if not right_panel_open and card_n > 0 and card_n <= 6 and want_w < avail_w - 40.0:
            var side_pad: float = floorf((vp_w - want_w) * 0.5)
            palette.offset_left = side_pad
            palette.offset_right = -side_pad
        else:
            palette.offset_left = 18.0
            palette.offset_right = -max_right_margin
        host.panel.feedback_pill.visible=building and host.editor.pending_kind!="" and not host.panel.feedback.text.is_empty()
        host.panel._sync_dock_highlight(host)

    var current: Node3D=null;var key := "";var center := Vector3.ZERO
    if tank:
        if host.selected>=0 and host.selected<host.rocks.size() and host.tool=="select":
            var row: Dictionary=host.rocks[host.selected];current=row.node;center=current.global_transform*row.bounds.get_center();key=str(current.get_instance_id())
    elif building and not drafting and host.editor.pending_kind=="" and host.selected>=0 and host.selected<host.objects.size():
        var row: Dictionary=host.objects[host.selected]
        if row.data.kind not in ["wall","stair","shell"]:current=row.node;center=current.global_transform*host._bounds(row.data).get_center();key=row.data.id
    if gizmo.dragging and key!=selection_key:gizmo.cancel()
    selected_node=current;selection_key=key
    var show_gizmo := current!=null
    if not tank and gizmo.mode=="move":
        show_gizmo=show_gizmo and key==host.editor.move_selection_id
    gizmo.sync(host.camera if tank else host.editor_camera,current.global_transform if current!=null else Transform3D.IDENTITY,center,show_gizmo,host.canvas.size/Vector2(host.viewport.size))
    if not drag_asset.is_empty():
        if tank:host.pointer=host.canvas.get_local_mouse_position();host._update_cursor()
        else:host.pointer=host.canvas.get_local_mouse_position()*Vector2(host.viewport.size)/host.canvas.size;host.editor._preview(host.editor._floor_hit(host.pointer))
    var inspected: Node3D=current;var label := "";var type_value := "";var box := AABB()
    if tank and current!=null:
        var row: Dictionary=host.rocks[host.selected];label=host.rock_specs[row.id].name_zh;box=row.bounds
        type_value={"rock":"石头","wood":"沉木"}.get(host.rock_specs[row.id].get("category","decor"),"人工摆件")
    elif not tank and not drafting and host.editor.pending_kind=="" and host.selected>=0 and host.selected<host.objects.size():
        var row: Dictionary=host.objects[host.selected];inspected=row.node;label=row.data.name;box=host._bounds(row.data)
        type_value={"tank":"展缸","wall":"隔墙","bench":"家具","plinth":"展示台","stair":"楼梯"}.get(row.data.kind,"")
    inspector.bind_object(label,type_value,inspected,box,not tank,host.metric_scale if tank else 1.0)
    if not tank and inspected!=null and host.objects[host.selected].data.kind=="wall":
        for button in inspector.modes.values():button.disabled=true
        inspector.hint.text="可调整方向与墙长。"
    if not tank and inspected!=null and host.objects[host.selected].data.kind=="stair":
        for button in inspector.modes.values():button.disabled=true
        inspector.hint.text="先单击楼梯，再按住拖动。Q/E 转向，Delete 删除。"

func input_event(event: InputEvent) -> bool:
    if not tank and shells.session.mode!="":
        if shells.session.mode=="interior" and shells.session.interior_input(event):return true
        if shells.session.mode=="shape" and shells.handles.handle(event):return true
        if shells.session.mode=="cladding" and shells.session.cladding_input(event):return true
        if event is InputEventMouseButton and event.button_index==MOUSE_BUTTON_LEFT:return true
    return gizmo.handle(event) if is_instance_valid(gizmo) else false

func key(event: InputEvent) -> bool:
    if not event is InputEventKey or not event.pressed or event.echo:return false
    if gizmo.dragging and event.keycode==KEY_ESCAPE:gizmo.cancel();return true
    var accel: bool = event.ctrl_pressed or event.meta_pressed
    if gizmo.dragging and accel:
        if event.keycode in [KEY_Z,KEY_Y]:gizmo.cancel();return true
        if event.keycode==KEY_S:gizmo.dragging=false;finish(false)
    if accel:return false
    if host.get_viewport().gui_get_focus_owner() is LineEdit:return false
    if event.keycode in [KEY_W,KEY_E,KEY_R]:
        if not tank and (host.selected<0 or host.editor.pending_kind!=""):return false
        set_mode({KEY_W:"move",KEY_E:"rotate",KEY_R:"scale"}[event.keycode]);return true
    return false

func start() -> void:before=host._state().duplicate(true)

func change(value: Transform3D) -> void:
    if not is_instance_valid(selected_node):return
    if tank:
        var row: Dictionary=host.rocks[host.selected];var scales := value.basis.get_scale()
        if scales.min_axis_index()<0 or scales.x<.04 or scales.y<.04 or scales.z<.04 or scales.x>3 or scales.y>3 or scales.z>3:return
        var box: AABB=value*row.bounds
        if box.position.x<-.612 or box.end.x>.612 or box.position.z<-.312 or box.end.z>.312 or box.position.y<-.04 or box.end.y>.555:
            host.notice="变换超出缸壁、水面或缸底，保留上一个有效位置。";return
        selected_node.transform=value;row.factor=scales.x;selected_node.set_meta("free_transform",true)
    else:
        var data: Dictionary=host.objects[host.selected].data
        var patch: Dictionary={}
        if gizmo.mode=="move":patch.at=[snappedf(value.origin.x,.05),snappedf(value.origin.z,.05)]
        elif gizmo.mode=="rotate":patch.yaw=value.basis.get_euler().y
        else:patch.scale=clampf(value.basis.get_scale().x,.4,1.3)
        host._execute_build("patch",{"id":data.id,"patch":patch},false)

func finish(cancelled: bool) -> void:
    if before.is_empty():return
    if cancelled:
        var index: int=host.selected
        host._restore(before)
        host.selected=index;_reset_tool()
        if not tank:host._sync_panel()
    elif host._state()!=before:
        if tank:
            host.history.append(before);host.future.clear()
            if host.history.size()>30:host.history.pop_front()
        else:host.edit_history.remember(before)
    before={}


func _reset_tool() -> void:
    if tank:
        host._set_tool("select")
    else:
        host.editor._set_tool("")
