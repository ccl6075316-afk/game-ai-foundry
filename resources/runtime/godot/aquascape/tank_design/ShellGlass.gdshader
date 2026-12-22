shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never;

uniform bool water = false;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
uniform sampler2D fft_normal_tex : repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 shallow_tint : source_color = vec3(0.10, 0.56, 0.86);
uniform vec3 deep_tint : source_color = vec3(0.02, 0.11, 0.28);
uniform vec3 highlight_tint : source_color = vec3(0.84, 0.96, 1.0);
uniform float surface_speed = 1.0;
uniform float surface_ripple = 0.28;
uniform float surface_wave = 0.22;
uniform float surface_reflection = 0.16;
uniform float surface_brightness = 1.0;
uniform bool water_enabled = true;
uniform float waterline_y = -1.0;
uniform float tank_height = -1.0;
uniform float bed_y = 0.08;
uniform float wave_amp_m = 0.04;
uniform float wave_clock = -1.0;
uniform float meniscus_strength = 0.55;
uniform float glass_style = 1.0;
uniform float glass_refraction = 0.38;
uniform float glass_edge_tint = 0.45;
uniform int passage_count = 0;
uniform vec4 passage_points[12];

// Second-leg interactive water dynamics hook (whale breaching / tail-slap concentric waves + foam).
// Each vec4 = (world_x, world_z, current_radius_m, signed_amplitude). Zero cost when ripple_count == 0.
uniform int ripple_count = 0;
uniform vec4 ripple_events[16];

// Real 0..6 tank custom lights (in tank-local meters, synced from ShellContentsView) for top-down water-surface lamp reflections.
uniform int custom_light_count = 0;
uniform vec4 custom_light_pos[6];
uniform vec4 custom_light_dir[6];
uniform vec4 custom_light_col[6];
uniform vec4 custom_light_cone[6];
// Tank-local XZ bounds (min_x, min_z, max_x, max_z) so underside TIR mirror never reflects hall walls outside the tank!
uniform vec4 tank_bounds = vec4(-100.0, -100.0, 100.0, 100.0);

varying vec3 local_position;
varying vec3 world_position;

float waterline_wave_dy(vec2 xz_m, float t, float amp_m, float ripple_amt) {
    if (amp_m <= 0.0005) {
        return 0.0;
    }
    float w1 = sin(dot(xz_m, vec2(1.42, 0.58)) + t * 1.85) * 0.46;
    float w2 = sin(dot(xz_m, vec2(-0.85, 1.82)) + t * 2.35 + 1.4) * 0.30;
    float w3 = sin(dot(xz_m, vec2(2.35, -1.55)) - t * 2.80 + 2.9) * 0.16;
    float w4 = cos(dot(xz_m, vec2(-3.10, -2.40)) + t * 3.40 + 0.7) * 0.08;
    float dy = (w1 + w2 + w3 + w4) * amp_m;
    dy += sin(xz_m.x * 6.5 + t * 2.1) * cos(xz_m.y * 5.8 - t * 1.7) * amp_m * clamp(ripple_amt, 0.0, 1.0) * 0.22;
    return dy;
}

vec2 waterline_wave_slope(vec2 xz_m, float t, float amp_m) {
    if (amp_m <= 0.0005) {
        return vec2(0.0);
    }
    vec2 g = cos(dot(xz_m, vec2(1.42, 0.58)) + t * 1.85) * vec2(1.42, 0.58) * 0.46;
    g += cos(dot(xz_m, vec2(-0.85, 1.82)) + t * 2.35 + 1.4) * vec2(-0.85, 1.82) * 0.30;
    g += cos(dot(xz_m, vec2(2.35, -1.55)) - t * 2.80 + 2.9) * vec2(2.35, -1.55) * 0.16;
    g -= sin(dot(xz_m, vec2(-3.10, -2.40)) + t * 3.40 + 0.7) * vec2(-3.10, -2.40) * 0.08;
    return g * amp_m;
}

void vertex() {
    vec3 v = VERTEX;
    if (water) {
        float base_y = waterline_y > 0.0 ? waterline_y : v.y;
        float t = wave_clock >= 0.0 ? wave_clock : TIME * surface_speed;
        float eff_amp = water_enabled ? max(wave_amp_m, 0.0) : 0.0;
        vec2 local_xz = v.xz;
        float dy = waterline_wave_dy(local_xz, t, eff_amp, surface_ripple);
        float max_top = tank_height > 0.0 ? (tank_height - 0.018) : (base_y + eff_amp * 1.3);
        v.y = clamp(base_y + dy, bed_y + 0.04, max(bed_y + 0.05, max_top));
        VERTEX = v;
    }
    local_position = v;
    world_position = (MODEL_MATRIX * vec4(v, 1.0)).xyz;
}

// Sample dual counter-scrolling non-integer-scaled 2D FFT normal map + PZ2 distance anti-tiling + dynamic ripple rings.
// `mip_bias` smooths high-frequency capillary grain at grazing angles for liquid-mercury underside sheets.
// Returns vec4(slope_x, slope_z, wave_crest_01, dynamic_foam_01).
vec4 sample_fft_water(vec2 world_xz, float cam_dist, float t, float normal_strength, float mip_bias) {
    // Two non-integer-ratio tiles rotated by ~37 deg so large tanks never show scrolling repetition
    vec2 uv_a = world_xz * 0.22 + vec2(-t * 0.036, t * 0.027);
    mat2 rot37 = mat2(vec2(0.7986, -0.6018), vec2(0.6018, 0.7986));
    vec2 uv_b = (rot37 * world_xz) * 0.315 + vec2(t * 0.042, t * 0.031);

    // Use hardware anisotropic mip bias (`texture(..., bias)`) instead of locked `textureLod`
    // so grazing side views never alias 2D wave facets into horizontal stripes!
    vec4 ta = texture(fft_normal_tex, uv_a, mip_bias);
    vec4 tb = texture(fft_normal_tex, uv_b, mip_bias + 0.35);

    vec2 sa = (ta.rg * 2.0 - 1.0);
    vec2 sb = (tb.rg * 2.0 - 1.0);
    // Rotate sb back to world XZ
    vec2 sb_w = vec2(sb.x * 0.7986 + sb.y * 0.6018, -sb.x * 0.6018 + sb.y * 0.7986);
    vec2 slope = (sa * 0.64 + sb_w * 0.52);
    float crest = ta.a * 0.58 + tb.a * 0.42;

    // PZ2 pWaterDetailDistanceScale anti-tiling for giant whale pools (dist > 14m blends in broader ocean swell)
    float far_t = smoothstep(14.0, 46.0, cam_dist);
    if (far_t > 0.005) {
        vec4 tf = texture(fft_normal_tex, world_xz * 0.088 + vec2(t * 0.015, -t * 0.012), mip_bias * 0.6);
        vec2 sf = (tf.rg * 2.0 - 1.0);
        slope = mix(slope, sf * 0.78 + slope * 0.35, far_t * 0.65);
        crest = mix(crest, tf.a, far_t * 0.45);
    }
    slope *= normal_strength;

    // Second-leg interactive ripple rings (whale breach / tail slap / surface splash)
    float foam = 0.0;
    for (int i = 0; i < 16; i++) {
        if (i >= ripple_count) break;
        vec4 ev = ripple_events[i];
        float amp = ev.w;
        if (abs(amp) < 0.002) continue;
        vec2 d = world_xz - ev.xy;
        float r = length(d);
        float ring_dist = r - ev.z;
        float env = exp(-ring_dist * ring_dist * 1.45) * exp(-r * 0.14);
        if (env > 0.005) {
            vec2 dir = d / max(r, 0.001);
            float phase = ring_dist * 7.5;
            slope += dir * (-sin(phase) * env * amp * 1.15);
            foam += clamp(cos(phase) * 0.5 + 0.5, 0.0, 1.0) * env * abs(amp) * 0.36;
        }
    }
    return vec4(slope.x, slope.y, crest, clamp(foam, 0.0, 1.0));
}

void fragment() {
    if (!water && passage_count > 1) {
        for (int i = 0; i < 11; i++) {
            if (i >= passage_count - 1) break;
            vec2 a = passage_points[i].xy;
            vec2 b = passage_points[i + 1].xy;
            vec2 delta = b - a;
            float t = clamp(dot(local_position.xz - a, delta) / max(dot(delta, delta), 0.00001), 0.0, 1.0);
            float start_radius = passage_points[i].z;
            float end_radius = passage_points[i].w;
            float transition = min(length(delta), max(1.2, abs(end_radius - start_radius) * 3.0));
            float blend = smoothstep(0.0, max(transition, 0.00001), t * length(delta));
            float radius = mix(start_radius, end_radius, blend);
            float distance_to_route = length(local_position.xz - (a + t * delta));
            float top = 1.4 + sqrt(max(0.0, radius * radius - distance_to_route * distance_to_route));
            if (distance_to_route < radius && local_position.y < top) discard;
        }
    }

    if (water) {
        // Exact world-space view direction works identically for BOTH Perspective AND Orthogonal cameras!
        vec3 view_dir = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
        float cam_dist = length(CAMERA_POSITION_WORLD - world_position);
        bool looking_from_below = view_dir.y < -0.005;
        float t = wave_clock >= 0.0 ? wave_clock : TIME * surface_speed;
        vec2 geo_slope = waterline_wave_slope(local_position.xz, t, water_enabled ? max(wave_amp_m, 0.0) : 0.0);

        if (!looking_from_below) {
            // === TOP SURFACE: Crisp living liquid ripples + Real per-lamp broken-mirror specular reflections ===
            // Rendered at priority 124 (ON TOP of 123 TankWaterVolumeBox) so top-down ripples & overhead lamp
            // reflections shine cleanly over the underwater optics while keeping fish & sand below crystal clear!
            float top_view_w = smoothstep(0.12, 0.54, view_dir.y);
            float ripple_drive = clamp(surface_ripple * 0.58 + surface_wave * 0.46, 0.0, 1.0);
            float base_amp = mix(0.32, 1.18, ripple_drive);
            float norm_amp = base_amp * mix(0.48, 1.0, top_view_w);
            // Keep top-down ripples crisp even from gantry heights (10..36m) so reflections shatter into liquid shards, not blurry clouds!
            float top_mip = mix(1.05, 0.12, top_view_w);
            vec4 wf_main = sample_fft_water(world_position.xz * 1.08, min(cam_dist, 13.0), t, norm_amp * 0.85, top_mip);
            // Secondary crisp fine capillary wavelet octave (fades smoothly beyond 42m to prevent far aliasing)
            float fine_w = smoothstep(46.0, 10.0, cam_dist) * top_view_w;
            vec2 fine_s = vec2(0.0);
            if (fine_w > 0.02) {
                vec2 f_uv1 = world_position.xz * 0.62 + vec2(t * 0.095, -t * 0.072);
                vec2 f_uv2 = world_position.xz * 0.96 + vec2(-t * 0.082, t * 0.108);
                vec2 fs1 = texture(fft_normal_tex, f_uv1, 0.25).rg * 2.0 - 1.0;
                vec2 fs2 = texture(fft_normal_tex, f_uv2, 0.45).rg * 2.0 - 1.0;
                fine_s = (fs1 * 0.58 + fs2 * 0.42) * norm_amp * 0.52 * fine_w;
            }
            // Transform tank-local geometric wave slope cleanly into world XZ so rotated tanks stay aligned
            vec3 geo_slope_w = (MODEL_MATRIX * vec4(geo_slope.x, 0.0, geo_slope.y, 0.0)).xyz;
            float geo_w = mix(0.45, 1.35, top_view_w);
            vec3 n = normalize(vec3(wf_main.x + fine_s.x - geo_slope_w.x * geo_w, 1.0, wf_main.y + fine_s.y - geo_slope_w.z * geo_w));

            float ndotv = clamp(dot(n, view_dir), 0.0, 1.0);
            float fresnel = 0.03 + 0.97 * pow(1.0 - ndotv, 4.2);

            // Living liquid wave-slope contrast across the entire top surface (crisp sky-tinted wave facets vs crystal-clear troughs)
            vec3 refl = reflect(-view_dir, n);
            float ceiling_h = 16.0;
            vec2 ceil_hit = world_position.xz + (refl.xz / max(refl.y, 0.25)) * ceiling_h;
            float canopy_soft = exp(-dot(ceil_hit * 0.040, ceil_hit * 0.040)) * 0.55 + 0.45;
            float sky_dome = smoothstep(0.20, 0.92, refl.y) * canopy_soft;

            float slope_mag = length(n.xz);
            // Crisp liquid wave-ridge contrast (makes top-down water immediately read as living undulating surface even away from lamps!)
            float wave_facet = smoothstep(0.08, 0.38, slope_mag) * smoothstep(0.32, 0.80, wf_main.z);
            float ridge_glint = smoothstep(0.24, 0.62, slope_mag) * smoothstep(0.54, 0.88, wf_main.z);
            float refl_gain = clamp(0.48 + surface_reflection * 2.45, 0.25, 1.65);

            // Real 0..6 overhead lamp broken-mirror specular reflections (sharp dielectric water facets -> dancing white shards, NO milky cloud!)
            vec3 lamp_spec = vec3(0.0);
            if (custom_light_count > 0) {
                for (int i = 0; i < 6; i++) {
                    if (i >= custom_light_count) break;
                    vec4 lc = custom_light_col[i];
                    float l_e = lc.w;
                    if (l_e <= 0.001) continue;
                    vec4 lp = custom_light_pos[i];
                    vec4 ld = custom_light_dir[i];
                    float ltype = lp.w;
                    vec3 l_pos_w = (MODEL_MATRIX * vec4(lp.xyz, 1.0)).xyz;
                    vec3 l_dir_w = normalize((MODEL_MATRIX * vec4(ld.xyz, 0.0)).xyz);
                    vec3 to_light;
                    float atten = 1.0;
                    if (ltype > 2.5) {
                        if (l_dir_w.y > -0.04) continue;
                        to_light = normalize(-l_dir_w);
                    } else {
                        vec3 delta = l_pos_w - world_position;
                        float d = length(delta);
                        to_light = delta / max(d, 0.001);
                        float range_m = max(ld.w, 2.0);
                        float lamp_h = max(l_pos_w.y - world_position.y, 0.45);
                        float rel_d = d / max(lamp_h * 2.8, 2.2);
                        atten = (1.0 / (1.0 + rel_d * rel_d * 0.28)) * smoothstep(range_m * 1.55, range_m * 0.25, d);
                        float above_w = smoothstep(-0.35, 0.12, l_pos_w.y - world_position.y);
                        atten *= mix(0.24, 1.0, above_w);
                        if (ltype < 0.5 || (ltype > 1.5 && ltype < 2.5)) {
                            float cos_a = dot(-to_light, l_dir_w);
                            float cos_outer = custom_light_cone[i].x * 0.65;
                            float cos_inner = custom_light_cone[i].y;
                            float cone = smoothstep(cos_outer - 0.14, max(cos_inner, cos_outer + 0.06), cos_a);
                            atten *= mix(0.22, 1.0, cone);
                        }
                    }
                    if (atten <= 0.002) continue;
                    vec3 H = normalize(view_dir + to_light);
                    float ndoth = max(dot(n, H), 0.0);
                    float core = 0.0;
                    float halo = 0.0;
                    if (ltype > 2.5) {
                        // Directional skylight/sun: razor-crisp dancing glitter facets across wave slopes
                        float p_core = pow(ndoth, mix(140.0, 62.0, ripple_drive));
                        core = smoothstep(0.24, 0.58, p_core) * 1.35 + p_core * 0.45;
                        halo = pow(ndoth, 28.0) * 0.07;
                    } else if (ltype > 1.5) {
                        // Area canopy panel: crisp fragmented bright mirror patches (zero milky fog!)
                        float p_core = pow(ndoth, mix(52.0, 26.0, ripple_drive));
                        core = smoothstep(0.28, 0.62, p_core) * 1.15 + pow(ndoth, 95.0) * 0.55;
                        halo = pow(ndoth, 18.0) * 0.06;
                    } else {
                        // Hanging pendant spotlight / point bulb: dazzling razor-crisp broken-white mirror shards!
                        float p_core = pow(ndoth, mix(96.0, 44.0, ripple_drive));
                        core = smoothstep(0.22, 0.54, p_core) * 1.65 + pow(ndoth, 140.0) * 0.75;
                        halo = pow(ndoth, 26.0) * 0.07;
                    }
                    float refl_f = mix(0.55, 1.45, fresnel);
                    vec3 spec_col = mix(lc.rgb, vec3(1.0), clamp(core * 0.55, 0.0, 0.72));
                    lamp_spec += spec_col * (l_e * atten * (core * 1.55 + halo) * refl_f);
                }
            }

            // Fallback virtual gallery highlight only when no custom lights are bound
            float fallback_spec = 0.0;
            if (custom_light_count <= 0) {
                vec3 key_l = normalize(vec3(0.20, 1.0, 0.16));
                vec3 half_v = normalize(view_dir + key_l);
                float p_fb = pow(max(dot(n, half_v), 0.0), mix(64.0, 32.0, ripple_drive));
                fallback_spec = smoothstep(0.22, 0.62, p_fb) * 0.65 + pow(max(dot(n, normalize(view_dir + vec3(-0.16, 1.0, -0.14))), 0.0), 28.0) * 0.14;
            }

            float canopy_glint = sky_dome * (0.12 + 0.44 * wave_facet + 0.36 * ridge_glint) * top_view_w;
            float side_sheen = (1.0 - top_view_w) * (0.10 + 0.28 * wave_facet);
            float glint_mask = clamp(canopy_glint + side_sheen + fallback_spec, 0.0, 0.90);

            // Crystal-clear water tint + crisp sky-sheen wave facets + dancing broken-mirror lamp highlights
            vec3 water_tint = mix(deep_tint * 0.82, shallow_tint * 1.05, 0.30 + 0.48 * wf_main.z);
            vec3 glint_col = mix(highlight_tint, vec3(0.97, 0.995, 1.0), 0.80);
            vec3 base_surf = mix(water_tint, glint_col, clamp(glint_mask * 0.74 * refl_gain + fresnel * mix(0.28, 0.48, top_view_w), 0.0, 0.92));
            base_surf = mix(base_surf, vec3(0.95, 0.985, 1.0), wf_main.w * 0.50);

            #if CURRENT_RENDERER != RENDERER_COMPATIBILITY
                float surf_hdr_scale = 0.68;
            #else
                float surf_hdr_scale = 1.0;
            #endif
            vec3 base_lit = base_surf * clamp(surface_brightness, 0.0, 2.2) * surf_hdr_scale;
            vec3 spec_out = (lamp_spec / (vec3(1.0) + lamp_spec * 0.22)) * refl_gain * mix(1.00, 1.32, top_view_w);
            float spec_lum = clamp(dot(spec_out, vec3(0.30, 0.58, 0.12)), 0.0, 1.0);

            float base_a = clamp(0.03 + fresnel * mix(0.22, 0.36, top_view_w) + wave_facet * 0.15 * refl_gain + ridge_glint * 0.18 * refl_gain + glint_mask * 0.18 * refl_gain + wf_main.w * 0.44, 0.02, 0.72);
            float final_a = clamp(max(base_a, spec_lum * 0.94), 0.02, 0.95);
            ALBEDO = (base_lit * base_a + spec_out) / max(final_a, 0.04);
            ALPHA = final_a;
        } else {
            // === WATER UNDERSIDE: Screen-Space Underwater Total Internal Reflection (SSUR / Plan A) ===
            // Real aquarium underside physics:
            //   - Normal standing/oblique views (0..~58 deg): Total Internal Reflection liquid mirror
            //     reflecting the tank's fish, rocks, plants, sand & backlining upside-down along ripples.
            //   - Very steep overhead views (>~60 deg): smooth transition into clear transparent water.
            // Zero extra cameras; runs ONLY on underside pixels (0 cost when looking from above).
            float elev = clamp(-view_dir.y, 0.0, 1.0); // 0 = horizontal, 1 = straight overhead
            float horizon_fade = smoothstep(0.012, 0.09, elev);
            // Through vertical front glass (air->water n=1.333), TIR persists up to ~62 deg elevation (sin 62 ~= 0.88).
            float tir_w = 1.0 - smoothstep(0.64, 0.90, elev);
            float grazing = pow(max(1.0 - elev, 1e-5), 2.0);

            // Organic multi-directional aquarium surface ripples (amplitude driven by user ripple/wave sliders)
            vec2 p_s = world_position.xz;
            float wave_drive = clamp(surface_ripple * 0.48 + surface_wave * 0.52, 0.0, 1.0);
            float amp_s = mix(0.14, 0.42, wave_drive) * mix(0.48, 1.0, smoothstep(0.04, 0.38, elev));

            vec2 k1 = vec2(1.35, 0.52); float ph1 = dot(p_s, k1) + t * 1.45;
            vec2 k2 = vec2(-0.88, 1.55); float ph2 = dot(p_s, k2) - t * 1.28 + 1.1;
            vec2 k3 = vec2(2.10, -1.40); float ph3 = dot(p_s, k3) + t * 1.92 + 2.3;
            vec2 k4 = vec2(-2.45, -1.75); float ph4 = dot(p_s, k4) - t * 2.15 + 0.6;
            vec2 k5 = vec2(0.68, -3.10); float ph5 = dot(p_s, k5) + t * 2.48 + 3.4;
            vec2 k6 = vec2(3.45, 2.15); float ph6 = dot(p_s, k6) - t * 2.85 + 1.9;

            vec2 liquid_slope = (
                  k1 * cos(ph1) * 0.085
                + k2 * cos(ph2) * 0.072
                + k3 * cos(ph3) * 0.048
                + k4 * cos(ph4) * 0.036
                + k5 * cos(ph5) * 0.024
                + k6 * cos(ph6) * 0.016
            ) * amp_s;

            // Preserve subtle bubble/splash concentric rings
            vec4 wf_cap = sample_fft_water(p_s * 0.55, cam_dist, t * 0.90, amp_s * 0.04, 2.4);
            float foam = wf_cap.w;

            vec2 slope = liquid_slope + wf_cap.xy + geo_slope * mix(0.32, 0.68, smoothstep(0.04, 0.40, elev));
            vec3 n_down = normalize(vec3(-slope.x, -1.0, -slope.y));
            float slope_mag = length(slope);
            float ripple_facet = smoothstep(0.02, 0.18, slope_mag);

            // --- Fast View-Space Screen-Space Underwater Reflection (SSUR / Plan A) ---
            // Precomputed clip-space linear ray + scalar depth linearization (zero per-step matrix multiplies!).
            float hit_conf = 0.0;
            float in_screen_occl = 0.0;
            vec3 ssr_col = vec3(0.0);
            vec3 occl_fill_col = mix(deep_tint * 0.72, shallow_tint * 1.16, 0.74);

            bool is_perspective = abs(PROJECTION_MATRIX[2].w) > 0.5;
            if (is_perspective && tir_w > 0.02 && horizon_fade > 0.01) {
                // Reflect incoming view ray (-view_dir) off the perturbed underside normal back DOWN into the tank
                vec3 refl_dir_w = reflect(-view_dir, n_down);
                refl_dir_w.y = min(refl_dir_w.y, -0.025);
                refl_dir_w = normalize(refl_dir_w);

                vec3 ro_v = (VIEW_MATRIX * vec4(world_position, 1.0)).xyz;
                vec3 rd_v = normalize((VIEW_MATRIX * vec4(refl_dir_w, 0.0)).xyz);
                float start_depth = -ro_v.z;

                // Linear clip-space ray: clip(s) = clip0 + dclip * s (saves 24+ mat4 multiplies per pixel!)
                vec4 clip0 = PROJECTION_MATRIX * vec4(ro_v, 1.0);
                vec4 dclip = PROJECTION_MATRIX * vec4(rd_v, 0.0);
                float pz22 = PROJECTION_MATRIX[2].z;
                float pz32 = PROJECTION_MATRIX[3].z;

                float max_dist = clamp(cam_dist * 2.4, 5.5, 18.0);
                float ign = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));

                bool found = false;
                bool has_open_uv = false;
                bool passed_occluder = false;
                bool exited_screen = false;
                float s_prev = 0.015;
                float dz_prev = -1.0;
                float s_hit = 0.0;
                vec2 hit_uv = vec2(0.5);
                vec2 last_open_uv = vec2(0.5);
                float last_open_s = 0.5;

                const int SSR_STEPS = 28;
                for (int i = 0; i < SSR_STEPS; i++) {
                    float fi = (float(i) + 0.65 * ign) / float(SSR_STEPS);
                    float s = 0.02 + max_dist * (0.20 * fi + 0.80 * fi * fi);
                    float ray_depth = -(ro_v.z + rd_v.z * s);
                    if (ray_depth < 0.06) {
                        exited_screen = true;
                        break;
                    }
                    vec4 clip = clip0 + dclip * s;
                    if (clip.w <= 0.001) {
                        exited_screen = true;
                        break;
                    }
                    vec2 uv = (clip.xy / clip.w) * 0.5 + 0.5;
                    if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) {
                        exited_screen = true;
                        break;
                    }

                    float raw_d = textureLod(depth_tex, uv, 0.0).r;
                    #if CURRENT_RENDERER == RENDERER_COMPATIBILITY
                        bool is_sky = raw_d >= 0.99995;
                        float ndc_z = raw_d * 2.0 - 1.0;
                    #else
                        bool is_sky = raw_d <= 0.00005;
                        float ndc_z = raw_d;
                    #endif
                    if (is_sky) {
                        dz_prev = -1.0;
                    } else {
                        // Sign-safe depth linearization works for BOTH Forward+ Reversed-Z (denom > 0) AND OpenGL Compatibility (denom < 0)
                        float denom = ndc_z + pz22;
                        float scene_depth = pz32 / (denom >= 0.0 ? max(denom, 1e-5) : min(denom, -1e-5));
                        float dz = ray_depth - scene_depth;
                        float step_len = max(s - s_prev, 0.06);
                        // Allow generous crossing envelope because binary search verifies exact surface contact below!
                        float coarse_thick = max(step_len * 3.0, 0.42);

                        if (dz <= 0.0 && scene_depth > start_depth + 0.05) {
                            // Remember last un-occluded underwater pixel (pure backwall/water before passing behind any fish)
                            last_open_uv = uv;
                            last_open_s = s;
                            has_open_uv = true;
                        } else if (dz > 0.0 && dz < coarse_thick && dz_prev <= 0.06 && scene_depth > start_depth - 0.12) {
                            // 4-step binary search pinpoints exact intersection and rejects thin foreground occluders
                            float s_lo = s_prev;
                            float s_hi = s;
                            vec2 best_uv = uv;
                            float best_s = s;
                            float best_dz = dz;
                            for (int b = 0; b < 4; b++) {
                                float s_mid = 0.5 * (s_lo + s_hi);
                                vec4 mclip = clip0 + dclip * s_mid;
                                vec2 muv = (mclip.xy / max(mclip.w, 0.001)) * 0.5 + 0.5;
                                if (muv.x >= 0.0 && muv.x <= 1.0 && muv.y >= 0.0 && muv.y <= 1.0) {
                                    float md = textureLod(depth_tex, muv, 0.0).r;
                                    #if CURRENT_RENDERER == RENDERER_COMPATIBILITY
                                        bool msky = md >= 0.99995;
                                        float mndc = md * 2.0 - 1.0;
                                    #else
                                        bool msky = md <= 0.00005;
                                        float mndc = md;
                                    #endif
                                    if (!msky) {
                                        float m_ray_d = -(ro_v.z + rd_v.z * s_mid);
                                        float m_denom = mndc + pz22;
                                        float m_scn_d = pz32 / (m_denom >= 0.0 ? max(m_denom, 1e-5) : min(m_denom, -1e-5));
                                        float mdz = m_ray_d - m_scn_d;
                                        if (mdz > 0.0 && mdz < coarse_thick) {
                                            s_hi = s_mid;
                                            best_uv = muv;
                                            best_s = s_mid;
                                            best_dz = mdz;
                                        } else {
                                            s_lo = s_mid;
                                        }
                                    } else {
                                        s_lo = s_mid;
                                    }
                                } else {
                                    s_hi = s_mid;
                                }
                            }
                            // Verify refined hit is an actual continuous surface (not a depth cliff behind a foreground fish!)
                            float refine_tol = max(step_len * 0.55, 0.20);
                            if (best_dz < refine_tol) {
                                float est_world_y = world_position.y + refl_dir_w.y * best_s;
                                if (est_world_y <= world_position.y + 0.03) {
                                    hit_uv = best_uv;
                                    s_hit = best_s;
                                    found = true;
                                    break;
                                }
                            } else {
                                passed_occluder = true;
                            }
                        } else if (dz >= coarse_thick && scene_depth > start_depth - 0.15) {
                            // Ray is passing behind a foreground fish/rock that occludes the backwall behind it
                            passed_occluder = true;
                        }
                        dz_prev = dz;
                    }
                    s_prev = s;
                }

                if (found) {
                    // Unproject the ACTUAL sampled screen pixel to tank-local space so hall walls OUTSIDE the tank are NEVER reflected!
                    float h_raw_d = textureLod(depth_tex, hit_uv, 0.0).r;
                    #if CURRENT_RENDERER == RENDERER_COMPATIBILITY
                        vec3 h_ndc = vec3(hit_uv, h_raw_d) * 2.0 - 1.0;
                    #else
                        vec3 h_ndc = vec3(hit_uv * 2.0 - 1.0, h_raw_d);
                    #endif
                    vec4 h_vp = INV_PROJECTION_MATRIX * vec4(h_ndc, 1.0);
                    vec3 h_w = (INV_VIEW_MATRIX * vec4(h_vp.xyz / (abs(h_vp.w) > 1e-5 ? h_vp.w : 1.0), 1.0)).xyz;
                    vec3 h_loc = (inverse(MODEL_MATRIX) * vec4(h_w, 1.0)).xyz;
                    bool inside_tank = (h_loc.x > tank_bounds.x + 0.06 && h_loc.x < tank_bounds.z - 0.06
                                     && h_loc.z > tank_bounds.y + 0.06 && h_loc.z < tank_bounds.w - 0.06
                                     && h_loc.y <= local_position.y + 0.06);
                    if (inside_tank) {
                        // Wide smooth border fade (especially bottom edge) so reflections melt organically when tilting up
                        float edge_x = smoothstep(0.0, 0.06, min(hit_uv.x, 1.0 - hit_uv.x));
                        #if CURRENT_RENDERER == RENDERER_COMPATIBILITY
                            float edge_top = smoothstep(0.0, 0.06, 1.0 - hit_uv.y);
                            float edge_bot = smoothstep(0.0, 0.16, hit_uv.y);
                        #else
                            float edge_top = smoothstep(0.0, 0.06, hit_uv.y);
                            float edge_bot = smoothstep(0.0, 0.16, 1.0 - hit_uv.y);
                        #endif
                        float edge_fade = edge_x * edge_top * edge_bot;
                        float dist_fade = 1.0 - smoothstep(max_dist * 0.72, max_dist, s_hit);
                        // Keep LOD crisp (<= 0.75) so thin fish silhouettes never bleed background hall walls from coarse mipmaps!
                        float refl_lod = clamp(0.15 + s_hit * 0.06 + slope_mag * 0.45, 0.0, 0.75);
                        vec3 raw_refl = textureLod(screen_tex, hit_uv, refl_lod).rgb;
                        // Apply chromatic Beer-Lambert underwater absorption & scatter (red absorbs fastest in blue seawater,
                        // blue fastest in amber blackwater) because screen_tex is the pre-water opaque buffer!
                        float path_m = s_hit + cam_dist * 0.55;
                        vec3 ext_rgb = (vec3(1.0) - clamp(shallow_tint, vec3(0.04), vec3(0.92))) * 0.26 + vec3(0.03);
                        vec3 water_t = exp(-path_m * ext_rgb);
                        vec3 water_eq = mix(deep_tint * 0.88, shallow_tint * 1.05, 0.58) * clamp(surface_brightness, 0.0, 2.2) * 0.68;
                        float depth_weight = mix(0.95, 0.76, smoothstep(0.6, 8.5, s_hit));
                        ssr_col = raw_refl * water_t + water_eq * (vec3(1.0) - water_t);
                        hit_conf = edge_fade * dist_fade * depth_weight;
                    } else {
                        in_screen_occl = 0.94;
                    }
                } else if (has_open_uv && (!exited_screen || passed_occluder)) {
                    float o_raw_d = textureLod(depth_tex, last_open_uv, 0.0).r;
                    #if CURRENT_RENDERER == RENDERER_COMPATIBILITY
                        vec3 o_ndc = vec3(last_open_uv, o_raw_d) * 2.0 - 1.0;
                    #else
                        vec3 o_ndc = vec3(last_open_uv * 2.0 - 1.0, o_raw_d);
                    #endif
                    vec4 o_vp = INV_PROJECTION_MATRIX * vec4(o_ndc, 1.0);
                    vec3 o_w = (INV_VIEW_MATRIX * vec4(o_vp.xyz / (abs(o_vp.w) > 1e-5 ? o_vp.w : 1.0), 1.0)).xyz;
                    vec3 o_loc = (inverse(MODEL_MATRIX) * vec4(o_w, 1.0)).xyz;
                    bool open_inside = (o_loc.x > tank_bounds.x + 0.06 && o_loc.x < tank_bounds.z - 0.06
                                     && o_loc.z > tank_bounds.y + 0.06 && o_loc.z < tank_bounds.w - 0.06
                                     && o_loc.y <= local_position.y + 0.06);
                    if (open_inside) {
                        float edge_x = smoothstep(0.0, 0.07, min(last_open_uv.x, 1.0 - last_open_uv.x));
                        #if CURRENT_RENDERER == RENDERER_COMPATIBILITY
                            float edge_top = smoothstep(0.0, 0.07, 1.0 - last_open_uv.y);
                            float edge_bot = smoothstep(0.0, 0.16, last_open_uv.y);
                        #else
                            float edge_top = smoothstep(0.0, 0.07, last_open_uv.y);
                            float edge_bot = smoothstep(0.0, 0.16, 1.0 - last_open_uv.y);
                        #endif
                        float path_m = last_open_s + cam_dist * 0.55;
                        vec3 ext_rgb = (vec3(1.0) - clamp(shallow_tint, vec3(0.04), vec3(0.92))) * 0.28 + vec3(0.03);
                        vec3 water_t = exp(-path_m * ext_rgb);
                        vec3 water_eq = mix(deep_tint * 0.88, shallow_tint * 1.05, 0.58) * clamp(surface_brightness, 0.0, 2.2) * 0.68;
                        vec3 open_col = textureLod(screen_tex, last_open_uv, 0.85).rgb * water_t + water_eq * (vec3(1.0) - water_t);
                        ssr_col = open_col;
                        hit_conf = edge_x * edge_top * edge_bot * 0.85;
                    } else {
                        in_screen_occl = 0.94;
                    }
                } else {
                    // Inside the Total Internal Reflection zone (tir_w > 0), rays that exit screen still reflect luminous tank water, not the dry hall wall above the tank!
                    in_screen_occl = 0.92;
                }
            }

            // Delicate overhead light specular shimmer along gentle ripples
            vec3 l_up = normalize(vec3(0.18, -1.0, 0.14));
            vec3 h_u = normalize(view_dir + l_up);
            float ndoth = max(dot(n_down, h_u), 0.0);
            float soft_sheen = pow(ndoth, 22.0) * 0.12;
            float crisp_glint = pow(ndoth, 76.0) * 0.36 * ripple_facet;

            vec3 fallback_tint = mix(shallow_tint * 0.90, highlight_tint * 1.00, 0.32 + 0.30 * ripple_facet);
            vec3 silver = mix(highlight_tint, vec3(0.96, 0.99, 1.0), 0.78);

            #if CURRENT_RENDERER != RENDERER_COMPATIBILITY
                float under_hdr_scale = 0.68;
            #else
                float under_hdr_scale = 1.0;
            #endif
            float bright = clamp(surface_brightness, 0.0, 2.2) * under_hdr_scale;
            float spec_total = soft_sheen + crisp_glint;

            // Blend true underwater mirror reflection (where SSR hits in TIR zone) with clean airy water sheen fallback.
            // Beyond 11..23m of intervening ocean water (mega-tanks like Tank 19), physically dissolve the foreground
            // water-surface pass into TankWaterVolumeBox's seamless TIR ocean canopy (zero dark lid, zero rounded corner seam!).
            float sb = clamp(surface_brightness, 0.0, 2.2);
            float far_dissolve = 1.0 - smoothstep(11.0, 23.0, cam_dist);
            float mirror_mix = clamp(hit_conf * tir_w, 0.0, 1.0);
            float occl_mix = clamp(in_screen_occl * tir_w * (1.0 - mirror_mix), 0.0, 1.0);
            vec3 sheen_col = (fallback_tint + silver * spec_total) * bright;
            vec3 mirror_col = ssr_col * mix(0.86, 0.98, tir_w) + silver * spec_total * bright * 0.45;
            vec3 canopy_col = mix(shallow_tint * 1.18, mix(shallow_tint, highlight_tint, 0.22) * 1.38, 0.45) * sb * (under_hdr_scale * 1.95);
            vec3 occl_col = mix(occl_fill_col * bright * 1.30, canopy_col, 0.65) + silver * spec_total * bright * 0.28;
            vec3 col = mix(sheen_col, occl_col, occl_mix);
            col = mix(col, mirror_col, mirror_mix);
            col = mix(col, vec3(0.94, 0.98, 1.0) * bright, foam * 0.40);

            ALBEDO = col;
            float fallback_a = mix(0.06, 0.22, grazing) + ripple_facet * mix(0.05, 0.09, grazing);
            float mirror_a = mix(fallback_a, 0.94, max(mirror_mix, occl_mix * 0.94));
            ALPHA = clamp((mirror_a + spec_total * 0.24 + foam * 0.34) * mix(0.45, 1.0, horizon_fade) * far_dissolve, 0.0, 0.96);
        }
    } else {
        // === OPTICAL AQUARIUM GLASS WALL: Waterline Step + 360-deg Capillary Meniscus + Grazing TIR + Thick Edge ===
        // Rendered at priority 127 (OUTSIDE water volume 123/124 & bubbles 125/126) so dry upper glass & outer specular stay crisp.
        vec3 view_dir = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
        vec3 n_world = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
        float ndotv = clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0);

        // Match live water wave height along all 4 walls, rounded corners, ellipses, and custom L-shapes
        float t = wave_clock >= 0.0 ? wave_clock : TIME * surface_speed;
        float eff_amp = water_enabled ? max(wave_amp_m, 0.0) : 0.0;
        float wave_dy = waterline_wave_dy(local_position.xz, t, eff_amp, surface_ripple);
        float eff_wl_y = waterline_y > 0.0 ? waterline_y : 2.4;
        float max_top = tank_height > 0.0 ? (tank_height - 0.018) : (eff_wl_y + eff_amp * 1.3);
        float wl_dyn = clamp(eff_wl_y + wave_dy, bed_y + 0.04, max(bed_y + 0.05, max_top));
        float dy = local_position.y - wl_dyn;
        float wet_mask = water_enabled ? (1.0 - smoothstep(-0.005, 0.009, dy)) : 0.0;
        float dry_mask = 1.0 - wet_mask;

        // Glass material profile: 0=ultra-clear, 1=standard aquarium, 2=thick acrylic, 3=frameless minimal
        vec3 edge_tint_col = vec3(0.10, 0.50, 0.56);
        float style_vis = 1.0;
        if (glass_style < 0.5) {
            edge_tint_col = vec3(0.56, 0.78, 0.84);
            style_vis = 0.85;
        } else if (glass_style > 2.5) {
            edge_tint_col = vec3(0.45, 0.70, 0.78);
            style_vis = 0.32;
        } else if (glass_style > 1.5) {
            edge_tint_col = vec3(0.12, 0.60, 0.80);
            style_vis = 1.28;
        }

        // 1) Above-waterline DRY glass (crystal-clear optical acrylic — clean rim Fresnel, zero milky curtain over water!)
        float grazing_dry = pow(1.0 - ndotv, 3.2);
        vec3 dry_col = mix(vec3(0.48, 0.56, 0.62), vec3(0.78, 0.86, 0.92), grazing_dry);
        float dry_alpha = (0.016 + 0.14 * grazing_dry) * style_vis;
        #if CURRENT_RENDERER != RENDERER_COMPATIBILITY
            edge_tint_col = pow(max(edge_tint_col, vec3(1e-5)), vec3(2.2));
            dry_col = pow(max(dry_col, vec3(1e-5)), vec3(2.2));
            dry_alpha *= 0.42;
        #endif

        // 2) Below-waterline WET glass (water n=1.333 kills inner air-glass haze -> crystal clear head-on,
        //    glossy TIR internal mirror + thick water-harmonized edge at oblique grazing angles!)
        float grazing_wet = pow(1.0 - ndotv, 2.4);
        float edge_amt = clamp(glass_edge_tint, 0.0, 1.0) * style_vis;
        float refr_amt = clamp(glass_refraction, 0.0, 1.0);

        // Simulated Total Internal Reflection (critical angle ~48.6 deg -> ndotv < 0.66) on oblique side walls
        // Strictly derived from deep_tint & shallow_tint (zero hardcoded pale gray-white bottom wash!)
        float tir_mask = smoothstep(0.66, 0.14, ndotv) * wet_mask * refr_amt;
        float h_frac = clamp((local_position.y - bed_y) / max(eff_wl_y - bed_y, 0.25), 0.0, 1.0);
        vec3 tir_sand = mix(deep_tint * 0.92, shallow_tint * 0.86, 0.48);
        vec3 tir_mid = mix(deep_tint * 1.08, shallow_tint * 1.12, h_frac);
        vec3 tir_top = mix(shallow_tint * 1.12, highlight_tint * 0.96, 0.42);
        vec3 tir_col = mix(tir_sand, tir_mid, smoothstep(0.0, 0.34, h_frac));
        tir_col = mix(tir_col, tir_top, smoothstep(0.68, 1.0, h_frac));
        // Gentle low-frequency broad luminance swell (avoids front/back wall double-grating moire)
        float tir_wave = 0.95 + 0.05 * sin((world_position.x + world_position.z) * 0.85 - t * 1.15);
        tir_col *= tir_wave * clamp(surface_brightness, 0.18, 1.65);

        // Soften far/back-facing glass grazing slightly so overlapping front+back walls never beat into moire
        float face_vis = FRONT_FACING ? 1.0 : 0.72;

        // Harmonize submerged glass edge & grazing tint with current water color (prevents pale/cyan rim on amber/tea tanks!)
        vec3 wet_edge_col = mix(edge_tint_col, shallow_tint, 0.78);
        vec3 wet_col = mix(wet_edge_col * 0.72, wet_edge_col * 1.06, grazing_wet);
        wet_col = mix(wet_col, tir_col, clamp(tir_mask * 0.78, 0.0, 0.85));
        float wet_alpha = (0.012 + grazing_wet * (0.18 * edge_amt + 0.15 * refr_amt) + tir_mask * 0.24) * face_vis;

        // Combine above/below waterline states
        vec3 base_col = mix(wet_col, dry_col, dry_mask);
        float base_alpha = mix(wet_alpha, dry_alpha, dry_mask);

        // Subtle museum anti-reflective outer glass highlight (tight & clean, never washes dry glass into a milky strip!)
        vec3 spec_l = normalize(vec3(0.32, 0.78, 0.54));
        float outer_spec = pow(max(abs(dot(n_world, normalize(view_dir + spec_l))), 0.0), 128.0) * (0.09 + 0.14 * dry_mask) * clamp(surface_reflection * 2.2 + 0.18, 0.12, 0.85) * style_vis;
        base_col += vec3(0.92, 0.97, 1.0) * outer_spec;
        base_alpha += outer_spec * 0.18;

        // Ultra-subtle thick-acrylic vertical bonding seams on giant public aquarium windows (width > 14m, glass_style == 2 "厚亚克力"):
        // gives authentic Okinawa Churaumi / Zhuhai Chimelong 60cm-thick acrylic scale without obstructing view!
        if (water_enabled && FRONT_FACING && glass_style > 1.5 && glass_style < 2.5) {
            float tank_w = tank_bounds.z - tank_bounds.x;
            if (tank_w > 14.0 && abs(n_world.z) > 0.72) {
                float seam_pitch = 3.8;
                float u_seam = fract((local_position.x + seam_pitch * 0.5) / seam_pitch) * seam_pitch - seam_pitch * 0.5;
                float dist_s = abs(u_seam);
                float end_guard = smoothstep(0.8, 2.2, min(abs(local_position.x - tank_bounds.x), abs(local_position.x - tank_bounds.z)));
                float seam_core = exp(-pow(dist_s / 0.011, 2.0));
                float seam_glint = exp(-pow((u_seam - 0.014) / 0.010, 2.0));
                float seam_cam_fade = smoothstep(42.0, 14.0, length(CAMERA_POSITION_WORLD - world_position));
                float seam_w = wet_mask * end_guard * seam_cam_fade * smoothstep(0.0, 0.08, surface_brightness);
                if (seam_w > 0.01) {
                    float seam_sb = clamp(surface_brightness, 0.0, 1.5);
                    vec3 seam_dark = mix(deep_tint * 0.65, edge_tint_col * 0.85, 0.55) * seam_sb;
                    vec3 seam_bright = mix(shallow_tint * 1.15, highlight_tint, 0.58) * seam_sb;
                    float s_a = (seam_core * 0.16 + seam_glint * 0.12) * seam_w;
                    vec3 s_col = mix(seam_dark, seam_bright, clamp(seam_glint / max(seam_core + seam_glint, 0.001), 0.0, 1.0));
                    base_col = mix(base_col, s_col, clamp(s_a * 2.2, 0.0, 0.72));
                    base_alpha = max(base_alpha, s_a);
                }
            }
        }

        // Ultra-subtle lower-edge glass condensation micro-mist & hairline specular (keeps center glass 100% crystal clear, fades smoothly at distance)
        if (water_enabled && style_vis > 0.4) {
            float glass_cam_dist = length(CAMERA_POSITION_WORLD - world_position);
            float mist_dist_fade = smoothstep(16.0, 5.0, glass_cam_dist);
            if (mist_dist_fade > 0.01) {
                float low_mist_band = smoothstep(0.55, 0.0, local_position.y - bed_y) * wet_mask * face_vis * mist_dist_fade;
                float m_n = fract(sin(dot(floor(world_position.xy * 18.0 + world_position.z * 7.0), vec2(127.1, 311.7))) * 43758.5453);
                float m_smooth = 0.5 + 0.5 * sin(world_position.x * 3.7 + world_position.y * 5.1) * cos(world_position.z * 4.3 - world_position.y * 2.9);
                float micro_mist = low_mist_band * m_smooth * (0.012 + 0.006 * m_n) * clamp(edge_amt, 0.2, 1.0);
                base_col = mix(base_col, mix(shallow_tint, vec3(0.75, 0.86, 0.90), 0.65) * clamp(surface_brightness, 0.0, 1.4), micro_mist * 2.0);
                base_alpha += micro_mist;
            }
        }

        // 3) 360-deg Two-Tone Physical Capillary Meniscus (bright silver-aqua crest over dark refractive trough)
        if (water_enabled && meniscus_strength > 0.005) {
            float men_s = clamp(meniscus_strength, 0.0, 1.0);
            float crest_band = exp(-pow((dy - 0.008) / 0.012, 2.0));
            float trough_band = exp(-pow((dy + 0.015) / 0.018, 2.0));
            float perim = world_position.x * 2.9 + world_position.z * 3.1;
            float shimmer = 0.78 + (0.16 + 0.18 * clamp(surface_ripple, 0.0, 1.0)) * sin(perim + t * 2.6 + sin(perim * 0.55 - t * 1.4));
            float view_boost = 0.82 + 0.48 * pow(1.0 - ndotv, 1.5);

            // Dark refractive trough immediately below waterline
            float t_a = trough_band * men_s * 0.34;
            base_col = mix(base_col, deep_tint * 0.38, clamp(t_a * 1.6, 0.0, 0.85));
            base_alpha = max(base_alpha, t_a);

            // Bright silver-aqua capillary lip climbing the glass
            vec3 crest_col = mix(shallow_tint * 1.25, mix(highlight_tint, vec3(0.96, 0.995, 1.0), 0.72), 0.68) * shimmer * clamp(surface_brightness, 0.25, 1.65);
            float c_a = clamp(crest_band * men_s * 0.78 * view_boost, 0.0, 0.88);
            base_col = mix(base_col, crest_col, clamp(c_a * 1.35, 0.0, 0.96));
            base_alpha = max(base_alpha, c_a);
        }

        ALBEDO = base_col;
        ALPHA = clamp(base_alpha, 0.0, 0.92);
    }
}
