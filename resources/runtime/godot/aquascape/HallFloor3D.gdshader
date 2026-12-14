shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
uniform vec4 tile_color : source_color = vec4(0.48,0.57,0.56,1.0);
uniform vec4 seam_color : source_color = vec4(0.21,0.31,0.33,1.0);
uniform sampler2D floor_art : source_color, filter_nearest_mipmap, repeat_enable;
uniform bool use_artwork = true;
uniform float artwork_repeat_metres = 2.0;
uniform vec2 uv_repeat = vec2(0.0, 0.0);
uniform bool pure_art_color = false;
uniform bool anti_tile = false;
uniform bool rotate_90 = false;
uniform float floor_roughness = 1.0;
uniform float floor_specular = 0.0;
uniform float bevel_normal_strength = 0.0;
uniform vec4 hall_bounds = vec4(-999.0, -999.0, 999.0, 999.0);
uniform float edge_ao = 0.0;
uniform int tank_count = 0;
uniform vec4 tank_rects[12];
uniform vec4 tank_colors[12];
uniform float caustic_spill_strength = 0.0;
varying vec3 location;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float tank_footprint_dist(vec2 p, vec4 rect, float shape_flag) {
    vec2 rel = p - rect.xy;
    vec2 hs = max(rect.zw, vec2(0.05));
    if (shape_flag > 0.75) {
        // Exact smooth ellipse distance so curved tanks cast curved light pools!
        vec2 q = rel / hs;
        float k0 = length(q);
        float k1 = length(q / hs);
        return (k0 > 0.0001) ? (k0 * (k0 - 1.0) / max(k1, 0.0001)) : -min(hs.x, hs.y);
    }
    float rad = (shape_flag > 0.25) ? min(hs.x, hs.y) * 0.42 : 0.04;
    vec2 d = abs(rel) - max(hs - vec2(rad), vec2(0.01));
    return length(max(d, vec2(0.0))) + min(max(d.x, d.y), 0.0) - rad;
}

float fine_water_shimmer(vec2 p, float t) {
    // Organic fine-scale water-refraction web (replaces blocky polka-dot sine grid!)
    vec2 p1 = vec2(p.x * 0.85 + p.y * 0.52, -p.x * 0.52 + p.y * 0.85) * 2.6;
    vec2 p2 = vec2(p.x * 0.62 - p.y * 0.78,  p.x * 0.78 + p.y * 0.62) * 3.8;
    float a = abs(sin(p1.x + sin(p1.y * 1.1 + t * 0.65) * 0.9 + t * 0.42));
    float b = abs(sin(p2.y + sin(p2.x * 1.2 - t * 0.58) * 0.85 - t * 0.36));
    float ridge1 = pow(clamp(1.0 - a, 0.0, 1.0), 3.0);
    float ridge2 = pow(clamp(1.0 - b, 0.0, 1.0), 3.0);
    return clamp((ridge1 + ridge2) * 0.55, 0.0, 1.0);
}

void vertex() {
    location = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    vec2 q = abs(fract(location.xz) - 0.5);
    float seam = smoothstep(0.485, 0.495, max(q.x, q.y));
    vec3 col = mix(tile_color.rgb, seam_color.rgb, seam);
    float grout_mask = 0.0;
    float slab_rough_delta = 0.0;
    vec2 bevel_tilt = vec2(0.0);

    if (use_artwork) {
        vec2 p = rotate_90 ? vec2(location.z, location.x) : location.xz;
        float slab_m = max(0.25, artwork_repeat_metres * 0.5);
        vec2 cell = floor(p / slab_m);
        vec2 local = fract(p / slab_m);
        float h = hash21(cell);
        float h2 = hash21(cell + vec2(17.3, 31.7));
        slab_rough_delta = (h2 - 0.5) * 0.11;

        // Crisp architectural stone-slab edge bevel normal (catches real specular & IBL glints!)
        vec2 d_edge = local - 0.5;
        vec2 ad = abs(d_edge);
        float bx = smoothstep(0.435, 0.488, ad.x) * (1.0 - smoothstep(0.488, 0.50, ad.x));
        float bz = smoothstep(0.435, 0.488, ad.y) * (1.0 - smoothstep(0.488, 0.50, ad.y));
        bevel_tilt = vec2(sign(d_edge.x) * bx, sign(d_edge.y) * bz);
        grout_mask = smoothstep(0.470, 0.496, max(ad.x, ad.y));

        if (anti_tile) {
            int rot = int(floor(h * 4.0));
            vec2 ruv = local;
            if (rot == 1) ruv = vec2(local.y, 1.0 - local.x);
            else if (rot == 2) ruv = vec2(1.0 - local.x, 1.0 - local.y);
            else if (rot == 3) ruv = vec2(1.0 - local.y, local.x);
            vec2 qidx = vec2(floor(fract(h * 7.13) * 2.0), floor(fract(h2 * 5.71) * 2.0));
            vec2 uv = (qidx + clamp(ruv, vec2(0.008), vec2(0.992))) * 0.5;
            vec3 tex = texture(floor_art, uv).rgb;
            float v_lum = 1.0 + (h2 - 0.5) * 0.048;
            col = tex * v_lum;
            if (!pure_art_color) {
                col *= tile_color.rgb / vec3(0.4667, 0.5529, 0.5451);
            } else {
                col *= tile_color.rgb;
            }
        } else {
            vec2 rep = (uv_repeat.x > 0.001 && uv_repeat.y > 0.001) ? uv_repeat : vec2(artwork_repeat_metres);
            vec3 tex = texture(floor_art, p / rep).rgb;
            if (pure_art_color) {
                col = tex * tile_color.rgb;
            } else {
                col = tex * tile_color.rgb / vec3(0.4667, 0.5529, 0.5451);
            }
        }
    }

    // Apply subtle world-space bevel normal tilt so overhead lights & SSR glint off tile chamfers!
    if (bevel_normal_strength > 0.001) {
        vec2 bt = rotate_90 ? vec2(bevel_tilt.y, bevel_tilt.x) : bevel_tilt;
        // Subtle organic surface waviness inside each slab (makes SSR reflections feel like real honed stone, never flat plastic!)
        vec2 micro_w = vec2(
            sin(location.x * 1.9 + location.z * 0.7),
            cos(location.z * 2.1 - location.x * 0.6)
        ) * 0.018;
        vec3 w_nrm = normalize(vec3((bt * bevel_normal_strength + micro_w).x, 1.0, (bt * bevel_normal_strength + micro_w).y));
        NORMAL = normalize((VIEW_MATRIX * vec4(w_nrm, 0.0)).xyz);
    }

    // 1. Grounded architectural perimeter Contact AO
    if (edge_ao > 0.001) {
        float dx_w = abs(location.x - hall_bounds.x);
        float dx_e = abs(hall_bounds.z - location.x);
        float dz_n = abs(location.z - hall_bounds.y);
        float dz_s = abs(hall_bounds.w - location.z);
        float ao_w = smoothstep(0.0, 1.05, dx_w);
        float ao_e = smoothstep(0.0, 1.05, dx_e);
        float ao_n = smoothstep(0.0, 1.15, dz_n);
        float ao_s = smoothstep(0.0, 0.55, dz_s);
        float wall_ao = mix(1.0 - edge_ao, 1.0, min(min(ao_w, ao_e), ao_n));
        float corner_d = length(vec2(min(dx_w, dx_e), dz_n));
        float corner_ao = mix(1.0 - edge_ao * 0.45, 1.0, smoothstep(0.0, 1.4, corner_d));
        float front_ao = mix(1.0 - edge_ao * 0.30, 1.0, ao_s);
        col *= wall_ao * corner_ao * front_ao;
    }

    // 2. Shape-accurate aquarium tank Contact AO + smooth atmospheric light wash & fine near-glass shimmer!
    vec3 spill_add = vec3(0.0);
    if (tank_count > 0 && caustic_spill_strength > 0.001) {
        float shimmer = fine_water_shimmer(location.xz, TIME);
        float tank_ao_mul = 1.0;
        for (int i = 0; i < 12; i++) {
            if (i >= tank_count) break;
            vec4 r = tank_rects[i];
            float dist = tank_footprint_dist(location.xz, r, tank_colors[i].a);
            float base_ao = mix(0.62, 1.0, smoothstep(-0.04, 0.46, dist));
            tank_ao_mul = min(tank_ao_mul, base_ao);
            // Smooth continuous atmospheric light falloff (strongest along glass, silky fade outward)
            float soft_wash = exp(-max(0.0, dist) * 0.62) * smoothstep(-0.06, 0.16, dist);
            // Delicate fine-scale water-ripple veins ONLY within ~1.8m of the glass (diffuse light further out!)
            float near_ripple = exp(-max(0.0, dist) * 1.35) * smoothstep(0.02, 0.24, dist) * shimmer;
            float fwd_bias = 1.0 + 0.18 * smoothstep(-0.4, 1.6, location.z - r.y);
            vec3 tc = tank_colors[i].rgb;
            spill_add += tc * fwd_bias * (soft_wash * 0.78 + near_ripple * 0.42);
        }
        col *= tank_ao_mul;
    }

    ALBEDO = col;
    // Physically modulate tank light by floor reflectance & grout depth (real illumination, never painted fog!)
    vec3 floor_refl = mix(vec3(0.28), clamp(col * 1.45, vec3(0.15), vec3(1.1)), 0.72) * (1.0 - grout_mask * 0.42);
    EMISSION = spill_add * floor_refl * caustic_spill_strength * 0.56;
    float base_r = clamp(floor_roughness + slab_rough_delta, 0.14, 1.0);
    // Grout stays fully matte while honed stone slabs catch crisp SSR + IBL + spotlight sheen!
    ROUGHNESS = mix(base_r, 0.96, grout_mask);
    SPECULAR = mix(floor_specular, 0.04, grout_mask);
}
