extends SceneTree

const START := 2.3
const END := 4.2
const LENGTH := END - START
const FIRST_FRAME := 55
const LAST_FRAME := 100
const SOURCE_FPS := 24.0

var camera := Camera3D.new()
var center := Vector3(0.116895, 4.297634, -0.896777)
var right_axis := Vector3(0.285658, 0.0, 0.958332)
var up_axis := Vector3.UP
var view_height := 360.0 / 54.5
var yaw := 0.0
var pitch := 0.0
var player: AnimationPlayer
var rig: Skeleton3D
var controls := CanvasLayer.new()
var slider := HSlider.new()
var status_label := Label.new()
var toggle := Button.new()
var phase := 0.0
var playing := false

func _initialize() -> void:
    call_deferred("setup")

func argument(name: String, fallback: String = "") -> String:
    var args := OS.get_cmdline_user_args()
    var index := args.find(name)
    return args[index + 1] if index >= 0 and index + 1 < args.size() else fallback

func vector3_from_array(values: Array) -> Vector3:
    return Vector3(values[0], values[1], values[2])

func setup() -> void:
    root.title = "章鱼游动 · Seedance 2.30–4.20 秒"
    var folder: String = get_script().resource_path.get_base_dir()
    var asset := argument("--asset", folder.path_join("swim.glb"))
    var config := argument("--camera", folder.path_join("camera.json"))
    if FileAccess.file_exists(config):
        var data = JSON.parse_string(FileAccess.get_file_as_string(config))
        if not data is Dictionary or not data.has_all(["center", "right", "up", "height"]):
            push_error("无法读取固定机位文件 " + config)
            quit(2)
            return
        center = vector3_from_array(data.center)
        right_axis = vector3_from_array(data.right).normalized()
        up_axis = vector3_from_array(data.up).normalized()
        view_height = data.height
    if absf(right_axis.normalized().dot(up_axis.normalized())) > 0.001 or view_height <= 0.0:
        push_error("相机轴须正交，视野高度须为正数")
        quit(2)
        return
    var doc := GLTFDocument.new()
    var state := GLTFState.new()
    state.bake_fps = 120.0
    if doc.append_from_file(asset, state) != OK:
        push_error("无法读取章鱼 GLB " + asset)
        quit(3)
        return
    var animal := doc.generate_scene(state)
    root.add_child(animal)
    var players := animal.find_children("*", "AnimationPlayer", true, false)
    var rigs := animal.find_children("*", "Skeleton3D", true, false)
    if players.size() != 1 or rigs.size() != 1:
        push_error("试片应包含一个 AnimationPlayer 和一个 Skeleton3D")
        quit(3)
        return
    player = players[0]
    rig = rigs[0]
    var clips := player.get_animation_list()
    if clips.has("RESET"):
        clips.remove_at(clips.find("RESET"))
    if clips.size() != 1:
        push_error("试片应包含一个完整动作，当前 " + str(clips))
        quit(3)
        return
    player.play(clips[0])
    player.advance(0.0)
    player.pause()
    var env := Environment.new()
    env.background_mode = Environment.BG_COLOR
    env.background_color = Color(0.12, 0.17, 0.19)
    env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
    env.tonemap_exposure = 0.82
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color.WHITE
    env.ambient_light_energy = 0.20
    var world := WorldEnvironment.new()
    world.environment = env
    root.add_child(world)
    var outward := right_axis.cross(up_axis).normalized()
    add_light(outward * 0.30 + up_axis - right_axis * 0.41, 1.00, Color(1.0, 0.98, 0.97))
    add_light(outward - up_axis * 0.05 - right_axis * 0.18, 0.25, Color(0.91, 0.95, 1.0))
    add_light(-outward + up_axis * 0.65, 0.26, Color(0.85, 0.90, 1.0))
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    camera.keep_aspect = Camera3D.KEEP_HEIGHT
    camera.size = view_height
    root.add_child(camera)
    camera.current = true
    set_view(0.0, 0.0)
    root.close_requested.connect(func(): quit())
    make_controls()
    var args := OS.get_cmdline_user_args()
    if "--check" in args:
        validate_take()
        return
    if "--plates" in args:
        controls.visible = false
        var tips := "--tips" in args
        if tips and not tip_material(animal, env):
            quit(6)
            return
        await capture(argument("--plates"), "tip" if tips else "side")
        return
    root.window_input.connect(handle_input)
    replay()

func add_light(toward_light: Vector3, energy: float, color: Color) -> void:
    var light := DirectionalLight3D.new()
    light.light_energy = energy
    light.light_color = color
    light.light_specular = 0.10
    root.add_child(light)
    light.look_at(-toward_light.normalized(), up_axis)

func set_view(new_yaw: float, new_pitch: float) -> void:
    yaw = new_yaw
    pitch = clampf(new_pitch, -1.51, 1.51)
    var outward := right_axis.cross(up_axis).normalized()
    var lateral := (outward * cos(yaw) + right_axis * sin(yaw)).normalized()
    var ray := lateral * cos(pitch) + up_axis * sin(pitch)
    camera.position = center + 12.0 * ray
    camera.look_at(center, up_axis)

func make_controls() -> void:
    root.add_child(controls)
    var row := HBoxContainer.new()
    row.position = Vector2(10, 10)
    controls.add_child(row)
    var restart := Button.new()
    restart.text = "重播"
    row.add_child(restart)
    restart.pressed.connect(replay)
    row.add_child(toggle)
    toggle.pressed.connect(toggle_playback)
    var original := Button.new()
    original.text = "原片机位"
    row.add_child(original)
    original.pressed.connect(set_view.bind(0.0, 0.0))
    slider.min_value = 0.0
    slider.max_value = LENGTH
    slider.step = 0.001
    slider.custom_minimum_size.x = 150
    row.add_child(slider)
    slider.value_changed.connect(scrub)
    row.add_child(status_label)

func handle_input(e: InputEvent) -> void:
    if e is InputEventKey and e.pressed and not e.echo:
        if e.keycode == KEY_SPACE:
            toggle_playback()
        elif e.keycode == KEY_RIGHT:
            scrub(next_sample(phase, 1))
        elif e.keycode == KEY_LEFT:
            scrub(next_sample(phase, -1))
    if e is InputEventMouseMotion and e.button_mask & MOUSE_BUTTON_MASK_LEFT and e.position.y > 55:
        set_view(yaw - e.relative.x * 0.006, pitch + e.relative.y * 0.006)

func next_sample(t: float, direction: int) -> float:
    var source := (t + START) * SOURCE_FPS
    var frame := floori(source + 0.0001) + 1 if direction > 0 else ceili(source - 0.0001) - 1
    return clampf(frame / SOURCE_FPS - START, 0.0, LENGTH)

func seek_to(t: float) -> void:
    phase = clampf(t, 0.0, LENGTH)
    player.seek(phase, true)
    if controls.is_inside_tree():
        slider.set_value_no_signal(phase)
        status_label.text = "原片 %.3f 秒　← → 逐帧" % (phase + START)

func scrub(t: float) -> void:
    playing = false
    toggle.text = "播放"
    seek_to(t)

func replay() -> void:
    playing = true
    toggle.text = "暂停"
    seek_to(0.0)

func toggle_playback() -> void:
    if playing:
        scrub(phase)
    elif phase >= LENGTH - 0.00001:
        replay()
    else:
        playing = true
        toggle.text = "暂停"

func _process(delta: float) -> bool:
    if playing:
        seek_to(phase + delta)
        if phase >= LENGTH:
            playing = false
            toggle.text = "重播"
    return false

func source_phase(frame: int) -> float:
    return clampf(frame / SOURCE_FPS - START, 0.0, LENGTH)

func validate_take() -> void:
    var good := absf(player.current_animation_length - LENGTH) < 0.001
    print("clip=", player.assigned_animation, " duration=", player.current_animation_length, " bones=", rig.get_bone_count())
    for frame in range(FIRST_FRAME, LAST_FRAME + 2):
        seek_to(source_phase(frame))
        for bone in rig.get_bone_count():
            good = good and rig.get_bone_global_pose(bone).is_finite()
    replay()
    _process(2.0)
    good = good and not playing and absf(phase - LENGTH) < 0.00001
    scrub(next_sample(0.0, 1))
    good = good and absf(phase - 1.0 / 30.0) < 0.00001
    quit(0 if good else 4)

func tip_material(animal: Node, env: Environment) -> bool:
    var tags := ["L_IV", "L_III", "L_II", "L_I", "R_I", "R_II", "R_III", "R_IV"]
    var pieces := animal.find_children("*", "MeshInstance3D", true, false)
    var skin_mesh: MeshInstance3D
    for piece in pieces:
        piece.visible = String(piece.name).begins_with("Octopus_gray_skin")
        if piece.visible:
            skin_mesh = piece
        elif String(piece.name) == "Eye_slit_-1":
            var eye_label := StandardMaterial3D.new()
            eye_label.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
            eye_label.albedo_color = Color(0.0, 0.5, 1.0)
            piece.material_override = eye_label
            piece.visible = true
    if skin_mesh == null or skin_mesh.skin == null:
        push_error("缺少可单独核查的八腕皮肤和骨权")
        return false
    env.background_color = Color.BLACK
    env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
    env.tonemap_exposure = 1.0
    var shader := Shader.new()
    shader.code = """
shader_type spatial;
render_mode unshaded, cull_disabled;
uniform sampler2D labels : filter_nearest, repeat_disable;
varying float region;
varying float label;
void vertex() {
    vec2 data = texelFetch(labels, ivec2(VERTEX_ID % 256, VERTEX_ID / 256), 0).rg;
    label = data.r;
    region = data.g;
}
void fragment() {
    if (region < 0.5) { discard; }
    int i = int(round(label));
    ALBEDO = vec3(float(i & 1), float((i >> 1) & 1), float((i >> 2) & 1));
    if (i == 8) { ALBEDO = vec3(1.0, 0.22, 0.22); }
}
"""
    var names: Array[String] = []
    for bind in skin_mesh.skin.get_bind_count():
        var name_in_skin := String(skin_mesh.skin.get_bind_name(bind))
        if name_in_skin.is_empty():
            name_in_skin = String(rig.get_bone_name(skin_mesh.skin.get_bind_bone(bind)))
        names.append(name_in_skin)
    for surface in skin_mesh.mesh.get_surface_count():
        var arrays := skin_mesh.mesh.surface_get_arrays(surface)
        var joints: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
        var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
        var count: int = arrays[Mesh.ARRAY_VERTEX].size()
        @warning_ignore("integer_division")
        var stride := joints.size() / count
        var labels := Image.create(256, ceili(count / 256.0), false, Image.FORMAT_RGF)
        for v in count:
            var index := v * stride
            var strongest := index
            for k in range(index + 1, index + stride):
                if weights[k] > weights[strongest]:
                    strongest = k
            var fields := names[joints[strongest]].rsplit("_", true, 1)
            if fields.size() != 2:
                continue
            var arm_id := tags.find(fields[0]) + 1
            if arm_id:
                var far_tip := 1.0 if int(fields[1]) >= 62 else 0.0
                @warning_ignore("integer_division")
                labels.set_pixel(v % 256, v / 256, Color(arm_id, far_tip, 0, 1))
        var material := ShaderMaterial.new()
        material.shader = shader
        material.set_shader_parameter("labels", ImageTexture.create_from_image(labels))
        skin_mesh.set_surface_override_material(surface, material)
    return true

func capture(dest: String, pass_name: String) -> void:
    root.size = Vector2i(720, 720)
    root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
    await process_frame
    for frame in range(FIRST_FRAME, LAST_FRAME + 2):
        seek_to(source_phase(frame))
        await process_frame
        await RenderingServer.frame_post_draw
        var image := root.get_texture().get_image()
        if image.get_size() != Vector2i(720, 720):
            push_error("截帧大小错误 " + str(image.get_size()))
            quit(5)
            return
        var filename := "%s-%03d.png" % [pass_name, frame] if frame <= LAST_FRAME else "%s-endpoint.png" % pass_name
        if image.save_png(dest.path_join(filename)) != OK:
            quit(5)
            return
    print("Finished ", pass_name, " pass")
    quit()
