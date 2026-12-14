extends RefCounted
## A transient scene preview. Only Apply writes to the layout document.
signal applied(kind: String, id: String)
const Design=preload("ShellDesign.gd")
const PreviewMesh=preload("ShellMesh.gd")
const Finished=preload("FinishedShell.gd")
var hall: Control
var mode := ""
var draft: Dictionary={}
var source: Dictionary={}
var preview: MeshInstance3D
const Interior=preload("ShellInterior.gd")
const CladdingView=preload("ShellCladdingView.gd")
var contents: Node3D
var cladding_view: Node3D
var show_cladding_in_interior := true
var last_mesh_data: Array=[]
var camera_before: Dictionary={}
var last_stroke_usec:=0
var brushing:=false
var brush_remembered:=false
var previous_selection := -1
var prop_editor: RefCounted
var gizmo_controller: RefCounted
var draft_past: Array=[]
var draft_future: Array=[]
const MAX_DRAFT_HISTORY := 40

func _init(owner_hall: Control) -> void:
    hall=owner_hall
    prop_editor=preload("HallShellPropEditor.gd").new(hall)
    gizmo_controller=preload("ShellGizmoController.gd").new(self)

func begin(kind: String,data: Dictionary,existing: Dictionary={}) -> bool:
    if mode!="" or not hall.editor._valid_placement(data,hall.objects,data.id):return false
    previous_selection=hall.selected
    hall.editor._set_tool("")
    hall.editor.dragging=false
    hall.editor.move_selection_id=""
    mode=kind
    source=existing
    if not source.is_empty():source.node.hide()
    draft=data.duplicate(true)
    draft_past.clear()
    draft_future.clear()
    brush_remembered=false
    preview=MeshInstance3D.new()
    hall.world.add_child(preview)
    if mode=="shape":preview.material_override=PreviewMesh.material()
    if mode in ["interior","cladding"]:
        contents=preload("ShellContentsView.gd").new()
        contents.editing=(mode=="interior")
        preview.add_child(contents)
        cladding_view=CladdingView.new()
        cladding_view.name="Cladding"
        preview.add_child(cladding_view)
        camera_before={"size":hall.view_size,"target":hall.camera_target}
        var box:AABB=hall._transform(draft)*Design.bounds(draft.design)
        var frame_mult := 1.28 if mode=="cladding" else 1.12
        hall.view_size=maxf(2.0,box.size.length()*frame_mult)
        var side_bias := 0.14 if mode=="cladding" else 0.09
        hall.camera_target=box.get_center()+hall.editor_camera.global_basis.x*hall.view_size*side_bias
        hall._camera()
    refresh()
    if mode=="cladding":
        hall.build_editor.shell_inspector.cladding_tools.begin_session()
    if contents!=null and not source.is_empty():
        contents.resume_fish_from(source.node.get_node_or_null("Shell/Contents"))
    if mode=="shape":
        hall.notice="调整后保存缸形，Esc 取消。"
    elif mode=="cladding":
        hall.notice="在右侧配置外立面/开窗/外包岩，在 3D 中点选窗或岩即可用调整球拖移缩放；Esc 取消。"
    else:
        hall.notice="完成布置后保存内部，Esc 取消。"
    return true

func preview_row() -> Dictionary:
    return {"node":preview,"data":draft} if mode!="" else {}

func refresh() -> void:
    preview.transform=hall._transform(draft)
    if mode=="shape":preview.mesh=PreviewMesh.build(Design.contour(draft.design),draft.design.height)
    else:
        var bed:Dictionary=draft.get("interior",Finished.DEFAULT_BED)
        var mesh_data:=[draft.design,bed.substrate,bed.depth_cm,bed.get("heights",[]),bed.get("passage",{}),bed.get("water",{}),bed.get("tint","neutral")]
        if mesh_data!=last_mesh_data:
            preview.mesh=Finished.build(draft)
            last_mesh_data=mesh_data
        contents.sync(draft,bed)
        if cladding_view!=null and is_instance_valid(cladding_view):
            cladding_view.sync(draft,preview.global_transform)
            cladding_view.visible=(mode=="cladding") or show_cladding_in_interior
            cladding_view.set_interior_edit_cutaway(mode=="interior")

func remember_draft() -> void:
    if mode=="" or draft.is_empty():return
    if not draft_past.is_empty() and draft_past.back()==draft:return
    draft_past.append(draft.duplicate(true))
    if draft_past.size()>MAX_DRAFT_HISTORY:draft_past.pop_front()
    draft_future.clear()

func can_undo() -> bool:
    return not draft_past.is_empty()

func can_redo() -> bool:
    return not draft_future.is_empty()

func undo_draft() -> bool:
    if mode=="" or draft_past.is_empty():return false
    prop_editor.clear_selection()
    draft_future.append(draft.duplicate(true))
    draft=draft_past.pop_back()
    refresh()
    hall.build_editor.shell_inspector.bound_data={}
    hall.build_editor.shell_inspector.bind_row(preview_row())
    hall.notice="已撤销上一步编辑。"
    return true

func redo_draft() -> bool:
    if mode=="" or draft_future.is_empty():return false
    prop_editor.clear_selection()
    draft_past.append(draft.duplicate(true))
    draft=draft_future.pop_back()
    refresh()
    hall.build_editor.shell_inspector.bound_data={}
    hall.build_editor.shell_inspector.bind_row(preview_row())
    hall.notice="已重做编辑。"
    return true

func change(patch: Dictionary, remember := true) -> bool:
    if mode=="":return false
    var proposal:=draft.duplicate(true)
    proposal.merge(patch,true)
    if not Design.valid(proposal.design) or not Finished.valid_interior(proposal.get("interior",Finished.DEFAULT_BED)):return false
    if not Interior.fits(proposal.design,proposal.get("interior",Finished.DEFAULT_BED)):return false
    if mode=="shape" and not hall.editor._valid_placement(proposal,hall.objects,proposal.id):return false
    if remember and proposal!=draft:remember_draft()
    draft=proposal
    refresh()
    return true

func save() -> bool:
    if mode=="":return false
    prop_editor.cancel_drag()
    var id: String=draft.id
    var ok:=true
    if source.is_empty():
        ok=hall._execute_build("add",{"object":draft})
    else:
        var patch: Dictionary={}
        var keys:=["design","at"] if mode=="shape" else (["cladding"] if mode=="cladding" else ["interior"])
        for key in keys:
            if draft.has(key) and draft[key]!=source.data.get(key):patch[key]=draft[key]
        if not patch.is_empty():ok=hall._execute_build("patch",{"id":id,"patch":patch})
    if not ok:return false
    if contents!=null:
        for row in hall.objects:
            if row.data.id==id:
                row.node.get_node("Shell/Contents").resume_fish_from(contents)
                break
    var saved_mode:=mode
    var message:="缸形已保存。" if mode=="shape" else ("缸体外观已保存。" if mode=="cladding" else "缸内布置已保存。")
    close()
    for i in hall.objects.size():
        if hall.objects[i].data.id==id:hall.selected=i;break
    hall._sync_panel()
    hall.notice=message
    applied.emit(saved_mode,id)
    return true

func cancel() -> void:
    if mode=="":return
    close()
    hall.selected=previous_selection
    hall._sync_panel()
    hall.notice="已取消本次编辑。"

func close() -> void:
    hall.build_editor.shell_inspector.interior_tools.passage_tools.clear_hover()
    hall.build_editor.shell_inspector.cladding_tools.end_session()
    prop_editor.clear_selection()
    hall.build_editor.shells.handles.reset()
    if not source.is_empty() and is_instance_valid(source.node):source.node.show()
    if not camera_before.is_empty():
        hall.view_size=camera_before.size
        hall.camera_target=camera_before.target
        camera_before={}
        hall._camera()
    last_mesh_data=[]
    last_stroke_usec=0
    brushing=false
    brush_remembered=false
    gizmo_controller.reset()
    draft_past.clear()
    draft_future.clear()
    contents=null
    cladding_view=null
    preview.hide();preview.queue_free()
    preview=null;mode="";draft={};source={}

func frame_height() -> void:
    var box:AABB=preview.transform*Design.bounds(draft.design)
    if box.size.y<=hall.view_size*.45:return
    hall.view_size=maxf(hall.view_size,box.size.length()*2)
    hall.camera_target=box.get_center()-hall.editor_camera.global_basis.y*(hall.view_size*.1)
    hall._camera()

func update_bed(fields: Dictionary, remember := true) -> void:
    if mode!="interior":return
    var bed:Dictionary=draft.get("interior",Finished.DEFAULT_BED).duplicate(true)
    bed.merge(fields,true)
    if not change({"interior":bed}, remember):
        hall.build_editor.shell_inspector.bound_data={}
        var reason:=preload("ShellPassage.gd").problem(draft.design,bed)
        hall.build_editor.shell_inspector.interior_tools.status.text=reason if reason!="" else "现有鱼只需要更多水深。"

func update_cladding(next_cladding: Dictionary, remember := true) -> void:
    if mode!="cladding":return
    if not CladdingView.valid_cladding(next_cladding):return
    change({"cladding":next_cladding.duplicate(true)}, remember)

func cladding_input(event: InputEvent) -> bool:
    if mode!="cladding":return false
    return hall.build_editor.shell_inspector.cladding_tools.handle_input(event)

func available_fish() -> Dictionary:
    var options:Dictionary={}
    if not hall.warehouse_linked:
        for species in Interior.Fish.SPECIES:options[species]=[]
        return options
    var used:Dictionary={}
    for row in hall.objects:
        var data:Dictionary=draft if row.data.id==draft.id else row.data
        for item in data.get("interior",{}).get("fish",[]):used[item.get("stock","")]=true
    for id in hall.warehouse:
        if used.has(id):continue
        var species:String=hall.warehouse[id]
        if not options.has(species):options[species]=[]
        options[species].append(id)
    return options

func interior_input(event: InputEvent) -> bool:
    var panel:Control=hall.build_editor.shell_inspector.interior_tools
    if panel.tool=="eyedrop_prop":
        if event is InputEventMouseButton and event.button_index==MOUSE_BUTTON_LEFT and event.pressed:
            var screen:Vector2=event.position*Vector2(hall.viewport.size)/hall.canvas.size
            prop_editor.eyedrop_at(screen)
            return true
        return false
    if panel.tool=="move_prop":return prop_editor.handle(event)
    if panel.tool=="light_edit":return gizmo_controller.handle_light_input(event, panel)
    if panel.tool=="bubble_edit":return gizmo_controller.handle_bubble_input(event, panel)
    if panel.tool=="passage" and event is InputEventMouseMotion and event.button_mask==0:
        preview_passage(event.position)
        return true
    if event is InputEventMouseButton:
        if event.button_index!=MOUSE_BUTTON_LEFT:return false
        brushing=event.pressed and panel.tool in ["raise","lower"]
        if event.pressed and brushing:brush_remembered=false
        if not event.pressed:
            brush_remembered=false
            return true
    elif event is InputEventMouseMotion:
        if not event.button_mask&MOUSE_BUTTON_MASK_LEFT or panel.tool not in ["raise","lower"]:return false
        if Time.get_ticks_usec()-last_stroke_usec<45000:return true
    else:return false
    apply_pointer(event.position)
    return true

func preview_passage(point: Vector2) -> void:
    var tools=hall.build_editor.shell_inspector.interior_tools.passage_tools
    var screen:Vector2=point*Vector2(hall.viewport.size)/hall.canvas.size
    var hit:Variant=bed_hit(screen)
    if hit==null:tools.clear_hover()
    else:tools.preview_at(hit)

func tick_brush() -> void:
    var panel=hall.build_editor.shell_inspector.interior_tools
    if panel.tool=="passage":
        var tools=panel.passage_tools
        if hall.get_viewport().gui_get_hovered_control()!=hall.canvas:
            tools.clear_hover()
        elif tools.hover_point!=null:
            # Finish the last throttled motion even after the pointer stops.
            tools.preview_at(tools.hover_point)
    if not brushing or Time.get_ticks_usec()-last_stroke_usec<80000:return
    if not Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT):
        brushing=false
        return
    if hall.get_viewport().gui_get_hovered_control()==hall.canvas:apply_pointer(hall.canvas.get_local_mouse_position())

func apply_pointer(point: Vector2) -> void:
    var panel:Control=hall.build_editor.shell_inspector.interior_tools
    if panel.tool in ["fish_idle","light_edit","bubble_edit",""]:return
    var screen:Vector2=point*Vector2(hall.viewport.size)/hall.canvas.size
    if panel.tool in ["remove_prop","remove_fish"]:
        var fish:bool=panel.tool=="remove_fish"
        var entries:Array=contents.swimmers if fish else contents.props
        var nearest:int=pick_fish(screen,entries) if fish else prop_editor.pick_prop(screen)
        if nearest>=0:
            var key:="fish" if fish else "props"
            var rows:Array=draft.interior[key].duplicate()
            rows.remove_at(nearest)
            update_bed({key:rows})
            panel.set_tool(panel.tool)
        else:panel.status.text="请点要收回的鱼。" if fish else "请点要移除的布景。"
        return
    var hit: Variant=bed_hit(screen)
    if hit!=null:panel.use_at(hit)
    last_stroke_usec=Time.get_ticks_usec()

func pick_fish(screen: Vector2,entries: Array) -> int:
    var camera:Camera3D=hall.editor_camera
    var best:=INF
    var nearest:=-1
    for i in entries.size():
        var e:Dictionary=entries[i]
        var center:Vector3=e.root.global_position
        var extent:float=e.length*.65
        var pixel:=camera.unproject_position(center)
        var side:=camera.unproject_position(center+camera.global_basis.x*extent)
        var distance:=screen.distance_to(pixel)
        if distance<=maxf(18,pixel.distance_to(side)) and distance<best:
            nearest=i
            best=distance
    return nearest

func bed_hit(screen: Vector2) -> Variant:
    var camera:Camera3D=hall.editor_camera
    var local_inverse:=preview.global_transform.affine_inverse()
    var eye:=local_inverse*camera.project_ray_origin(screen)
    var direction:=local_inverse.basis*camera.project_ray_normal(screen)
    if direction.y>=-.00001:return null
    var bed:Dictionary=draft.get("interior",Finished.DEFAULT_BED)
    var box:=Interior.bounds(draft.design)
    var plane_y:=float(bed.depth_cm)*.01
    var hit:=Vector3.ZERO
    for i in 4:
        hit=eye+direction*((plane_y-eye.y)/direction.y)
        plane_y=Interior.floor_y((Vector2(hit.x,hit.z)-box.position)/box.size,bed,draft.design.height)
    return Vector2(hit.x,hit.z)
