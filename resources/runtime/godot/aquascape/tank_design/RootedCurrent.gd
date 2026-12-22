extends RefCounted

const PAINT = preload("RootedCurrent.gdshader")
const PAINT_PBR = preload("RootedCurrentPbr.gdshader")
static var materials: Dictionary = {}

static func apply(mesh: MeshInstance3D, options: Dictionary) -> void:
    var low := Vector3(options.anchor_min[0], options.anchor_min[1], options.anchor_min[2])
    var size := Vector3(options.anchor_size[0], options.anchor_size[1], options.anchor_size[2])
    var amplitude: float = clampf(maxf(float(options.amplitude) * 2.2, 0.15), 0.12, 0.28)
    # A rotating tip can extend past its rest AABB.
    mesh.extra_cull_margin += mesh.get_aabb().size.length() * amplitude
    for i in mesh.mesh.get_surface_count():
        var source := mesh.get_active_material(i) as StandardMaterial3D
        if source == null or source.albedo_texture == null:
            continue
        var cutoff := source.alpha_scissor_threshold if source.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR else 0.0
        var is_pbr := source.normal_enabled and source.normal_texture != null
        var key := [source.albedo_texture, source.normal_texture if is_pbr else null, low, size, amplitude, cutoff]
        if not materials.has(key):
            var paint := ShaderMaterial.new()
            paint.shader = PAINT_PBR if is_pbr else PAINT
            paint.set_shader_parameter("artwork", source.albedo_texture)
            if is_pbr:
                paint.set_shader_parameter("normal_map", source.normal_texture)
                paint.set_shader_parameter("normal_scale", source.normal_scale)
                var orm := source.roughness_texture if source.roughness_texture != null else source.ao_texture
                if orm != null:
                    paint.set_shader_parameter("orm_map", orm)
            paint.set_shader_parameter("anchor_min", low)
            paint.set_shader_parameter("anchor_size", size)
            paint.set_shader_parameter("amplitude", amplitude)
            paint.set_shader_parameter("alpha_cutoff", cutoff)
            materials[key] = paint
        mesh.set_surface_override_material(i, materials[key])
