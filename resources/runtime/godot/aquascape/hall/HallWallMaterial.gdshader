shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
uniform sampler2D artwork : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec2 repeat_metres = vec2(2.0);
uniform vec4 artwork_tint : source_color = vec4(1.0);
uniform bool blend_axes = false;
uniform bool rock_shading = false;
uniform float wall_roughness = 0.64;
uniform float wall_specular = 0.40;
uniform float cut_height = 1000000.0;
varying vec3 world_position;
varying vec3 world_normal;

float luma(vec3 c) {
    return dot(c, vec3(0.299, 0.587, 0.114));
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float hash31(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
    return mix(
        mix(mix(n000, n100, f.x), mix(n010, n110, f.x), f.y),
        mix(mix(n001, n101, f.x), mix(n011, n111, f.x), f.y),
        f.z
    );
}

// Stochastic Voronoi anti-tile sampling: breaks ALL grid repetition across 42m x 36m cliffs
// while keeping razor-sharp beveled rock detail via height-aware cell blending (zero blurry ghosting!).
vec3 sample_stochastic_2d(vec2 uv) {
    vec2 cell_uv = uv * 0.72;
    vec2 ip = floor(cell_uv);
    vec2 fp = fract(cell_uv);

    vec2 ddx = dFdx(uv);
    vec2 ddy = dFdy(uv);

    vec3 col_acc = vec3(0.0);
    float w_acc = 0.0;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(float(x), float(y));
            vec2 id = ip + g;
            vec2 rnd = hash22(id);
            vec2 rnd2 = hash22(id + vec2(37.2, 19.7));
            vec2 diff = g + rnd * 0.82 - fp;
            float d2 = dot(diff, diff);
            // Smooth radial weight around Voronoi cell center
            float w = exp(-4.8 * d2);
            if (w < 0.004) continue;

            // Random 90-deg rotation + mirror + mild scale jitter per rock zone
            vec2 local_uv = uv * mix(0.86, 1.16, rnd2.x);
            int rot = int(floor(rnd.x * 4.0));
            if (rot == 1) local_uv = vec2(-local_uv.y, local_uv.x);
            else if (rot == 2) local_uv = vec2(-local_uv.x, -local_uv.y);
            else if (rot == 3) local_uv = vec2(local_uv.y, -local_uv.x);
            if (rnd2.y > 0.5) local_uv.x = -local_uv.x;
            local_uv += rnd * 3.7;

            vec3 s = textureGrad(artwork, local_uv, ddx, ddy).rgb;
            // Height-aware weighting favors rock faces over crevices at cell boundaries -> crisp joints!
            float h = sqrt(max(luma(s), 0.0001));
            float hw = w * (0.25 + 1.35 * h * h);
            col_acc += s * hw;
            w_acc += hw;
        }
    }
    return col_acc / max(w_acc, 0.0001);
}

vec3 sample_triplanar_stochastic(vec3 p, vec3 w, vec2 rep) {
    vec3 sx = sample_stochastic_2d(vec2(p.z, -p.y) / rep);
    vec3 sy = sample_stochastic_2d(p.xz / rep);
    vec3 sz = sample_stochastic_2d(vec2(p.x, -p.y) / rep);
    return sx * w.x + sy * w.y + sz * w.z;
}

vec3 sample_triplanar(vec3 p, vec3 w, vec2 rep) {
    vec3 sx = texture(artwork, vec2(p.z, -p.y) / rep).rgb;
    vec3 sy = texture(artwork, p.xz / rep).rgb;
    vec3 sz = texture(artwork, vec2(p.x, -p.y) / rep).rgb;
    return sx * w.x + sy * w.y + sz * w.z;
}

void vertex() {
    world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    world_normal = normalize(MODEL_NORMAL_MATRIX * NORMAL);
}

void fragment() {
    if (world_position.y > cut_height) discard;
    vec3 wn = normalize(world_normal);
    vec3 n = abs(wn);
    vec3 col;
    if (blend_axes || rock_shading) {
        vec3 weights = pow(n, vec3(5.0));
        weights /= max(dot(weights, vec3(1.0)), 0.0001);
        if (rock_shading) {
            col = sample_triplanar_stochastic(world_position, weights, repeat_metres);

            // Real 3D screen-space relief normal from the crisp AI-painted beveled stone height!
            float h0 = sqrt(max(luma(col), 0.0001));
            vec3 dpdx = dFdx(world_position);
            vec3 dpdy = dFdy(world_position);
            float dhdx = dFdx(h0);
            float dhdy = dFdy(h0);
            vec3 r1 = cross(dpdy, wn);
            vec3 r2 = cross(wn, dpdx);
            float det = dot(dpdx, r1);
            vec3 surf_grad = sign(det) * (dhdx * r1 + dhdy * r2) / max(abs(det), 0.0001);
            vec3 perturbed_w = normalize(wn - clamp(surf_grad, vec3(-2.4), vec3(2.4)) * 0.13);
            NORMAL = normalize((VIEW_MATRIX * vec4(perturbed_w, 0.0)).xyz);

            // Broad macro geological stone color variation (natural warm limestone vs cool wet slate zones)
            float g1 = vnoise3(world_position * 0.085);
            float g2 = vnoise3(world_position * 0.19 + vec3(11.4, 3.7, 6.2));
            vec3 warm_stone = vec3(1.08, 1.04, 0.97);
            vec3 cool_stone = vec3(0.86, 0.94, 1.02);
            col *= mix(cool_stone, warm_stone, smoothstep(0.24, 0.76, g1 * 0.65 + g2 * 0.35));

            // Soft natural crevice AO & gentle upward-ledge highlight
            float crev = smoothstep(0.26, 0.62, h0);
            col *= mix(0.76, 1.12, crev);
            float up_dust = smoothstep(0.14, 0.70, perturbed_w.y);
            col = mix(col, col * vec3(1.12, 1.10, 1.06), up_dust * 0.35);

            // Subtle natural dampness near floor base (y = 0..2.2m)
            float base_damp = 1.0 - smoothstep(0.0, 2.2, world_position.y);
            col *= mix(1.0, 0.86, base_damp * 0.55);

            ROUGHNESS = clamp(mix(0.76, 0.48, crev) - base_damp * 0.12, 0.32, 0.88);
            SPECULAR = mix(0.28, 0.52, crev);
            METALLIC = 0.03;
        } else {
            col = sample_triplanar(world_position, weights, repeat_metres);
            ROUGHNESS = wall_roughness;
            SPECULAR = wall_specular;
        }
    } else {
        vec2 uv = vec2(world_position.x, -world_position.y);
        if (n.x > n.z && n.x > n.y) uv = vec2(world_position.z, -world_position.y);
        if (n.y > n.x && n.y > n.z) uv = world_position.xz;
        col = texture(artwork, uv / repeat_metres).rgb;
        ROUGHNESS = wall_roughness;
        SPECULAR = wall_specular;
    }
    ALBEDO = col * artwork_tint.rgb;
}
