shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never;

uniform bool water = false;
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
            // === TOP SURFACE: Smooth high-altitude skylight canopy reflection + silky liquid ripples ===
            // High virtual skylight altitude (16m above water) eliminates repeating ceiling dot-matrix grids,
            // while grazing-angle slope softening & smooth mip filtering prevent side-view horizontal ribbing.
            float top_view_w = smoothstep(0.18, 0.58, view_dir.y);
            float base_amp = mix(0.24, 1.05, clamp(surface_ripple * 0.60 + surface_wave * 0.45, 0.0, 1.0));
            float norm_amp = base_amp * mix(0.42, 1.0, top_view_w);
            float top_mip = mix(1.55, 0.82, top_view_w);
            vec4 wf = sample_fft_water(world_position.xz * 0.78, cam_dist, t, norm_amp, top_mip);
            vec3 n = normalize(vec3(wf.x - geo_slope.x * mix(0.38, 1.10, top_view_w), 1.0, wf.y - geo_slope.y * mix(0.38, 1.10, top_view_w)));

            float ndotv = clamp(dot(n, view_dir), 0.0, 1.0);
            float fresnel = 0.03 + 0.97 * pow(1.0 - ndotv, 4.2);

            // High-altitude continuous gallery skylight dome (NO periodic fract() lamp-box dot-matrix!)
            vec3 refl = reflect(-view_dir, n);
            float ceiling_h = 16.0;
            vec2 ceil_hit = world_position.xz + (refl.xz / max(refl.y, 0.28)) * ceiling_h;
            float canopy_soft = exp(-dot(ceil_hit * 0.045, ceil_hit * 0.045)) * 0.55 + 0.45;
            float sky_dome = smoothstep(0.25, 0.92, refl.y) * canopy_soft;

            // Soft organic wave-crest sheen & broad gallery highlight (no noisy pinpoint pixel sparkle!)
            float slope_mag = length(wf.xy);
            float crest_sheen = smoothstep(0.48, 0.86, wf.z) * smoothstep(0.05, 0.34, slope_mag);
            vec3 key_l = normalize(vec3(0.20, 1.0, 0.16));
            vec3 half_v = normalize(view_dir + key_l);
            float spec_broad = pow(max(dot(n, half_v), 0.0), mix(34.0, 18.0, clamp(surface_ripple, 0.0, 1.0)));
            float spec_soft = pow(max(dot(n, normalize(view_dir + vec3(-0.16, 1.0, -0.14))), 0.0), 16.0);
            float canopy_glint = sky_dome * (0.20 + 0.42 * crest_sheen) * top_view_w;
            float side_sheen = (1.0 - top_view_w) * (0.12 + 0.24 * crest_sheen);
            float glint_mask = clamp(canopy_glint + side_sheen + spec_broad * 0.42 + spec_soft * 0.22, 0.0, 0.88);
            float refl_gain = clamp(0.55 + surface_reflection * 2.2, 0.40, 1.35);

            // Crystal-clear water tint + silky high-skylight sheen
            vec3 water_tint = mix(deep_tint * 0.88, shallow_tint * 0.96, 0.36 + 0.38 * wf.z);
            vec3 glint_col = mix(highlight_tint, vec3(0.96, 0.99, 1.0), 0.78);
            vec3 col = mix(water_tint, glint_col, clamp(glint_mask * 0.72 * refl_gain + fresnel * mix(0.28, 0.42, top_view_w), 0.0, 0.88));
            col = mix(col, vec3(0.95, 0.985, 1.0), wf.w * 0.48);

            #if CURRENT_RENDERER != RENDERER_COMPATIBILITY
                float surf_hdr_scale = 0.68;
            #else
                float surf_hdr_scale = 1.0;
            #endif
            ALBEDO = col * clamp(surface_brightness, 0.03, 2.2) * surf_hdr_scale;
            ALPHA = clamp(0.05 + fresnel * mix(0.28, 0.38, top_view_w) + glint_mask * 0.42 * refl_gain + wf.w * 0.44, 0.04, 0.80);
        } else {
            // === WATER UNDERSIDE: Silky Liquid-Glass TIR Mirror + Soft High-Altitude Snell's Window ===
            // Grazing elevation damping + Forward+ HDR calibration prevent harsh white horizontal zebra stripes!
            float elev = clamp(-view_dir.y, 0.0, 1.0); // 0 = horizontal horizon, 1 = straight overhead
            float horizon_fade = smoothstep(0.015, 0.18, elev);
            float elev_smooth = smoothstep(0.08, 0.52, elev);

            // Broad gentle liquid swells (higher mip bias at grazing angles keeps side/front underside smooth)
            float swell_mip = mix(3.6, 2.15, smoothstep(0.10, 0.82, elev));
            float wave_drive = clamp(surface_ripple * 0.35 + surface_wave * 0.65, 0.0, 1.0);
            float norm_amp = mix(0.22, 0.58, wave_drive);
            float effective_amp = norm_amp * mix(0.22, 0.92, elev_smooth);
            vec4 wf_broad = sample_fft_water(world_position.xz * 0.24, cam_dist, t * 0.76, effective_amp, swell_mip);
            vec4 wf_mid = sample_fft_water(world_position.xz * 0.46, cam_dist, t * 0.98, effective_amp * 0.28 * elev_smooth, max(1.65, swell_mip - 0.45));

            // Gentle broad multi-directional swell (damped at grazing horizon so it never flattens into horizontal bars)
            vec2 p_s = world_position.xz;
            vec2 swell_g = vec2(
                cos(p_s.x * 0.85 + p_s.y * 0.45 + t * 1.05) * 0.09 - sin(p_s.x * 0.58 - p_s.y * 0.82 - t * 0.78) * 0.07,
                sin(p_s.x * 0.42 + p_s.y * 0.95 + t * 0.96) * 0.09 + cos(p_s.x * 0.72 - p_s.y * 0.52 - t * 0.85) * 0.06
            ) * mix(0.35, 1.05, wave_drive) * elev_smooth;

            vec2 slope = wf_broad.xy + wf_mid.xy + swell_g + geo_slope * mix(0.55, 1.05, elev_smooth);
            float foam = clamp(wf_broad.w + wf_mid.w, 0.0, 1.0);

            vec3 n_down = normalize(vec3(-slope.x, -1.0, -slope.y));
            float cos_up = clamp(dot(n_down, view_dir), 0.0, 1.0);

            // Soft Snell's Window (overhead sky portal smoothed out for distant high-ceiling gallery light)
            float critical_cos = 0.66;
            float snell_window = smoothstep(critical_cos - 0.14, critical_cos + 0.16, cos_up);
            float snell_ring = exp(-pow((cos_up - critical_cos) / 0.10, 2.0)) * elev_smooth;

            // Physical Total Internal Reflection (TIR): smooth luminous water-column reflection
            vec3 refl_down = reflect(-view_dir, n_down);
            float down_t = clamp(-refl_down.y, 0.0, 1.0);
            vec3 tir_horizon = mix(deep_tint * 0.86, shallow_tint * 0.92, 0.46);
            vec3 tir_sand_refl = mix(shallow_tint * 1.06, highlight_tint * 0.98, 0.42);
            vec3 tir_col = mix(tir_horizon, tir_sand_refl, smoothstep(0.08, 0.68, down_t));

            // Soft liquid-glass sheen (eliminates high-contrast white horizontal streak highlights!)
            vec3 l_up = normalize(vec3(0.20, -1.0, 0.16));
            vec3 h_u = normalize(view_dir + l_up);
            float ndoth = max(dot(n_down, h_u), 0.0);
            float silk_sheen = pow(ndoth, 18.0) * 0.18 * mix(0.35, 1.0, elev_smooth);
            float crest_glint = pow(ndoth, 46.0) * 0.28 * elev_smooth;
            float ridge_spec = smoothstep(0.18, 0.46, length(wf_mid.xy + swell_g * 0.6)) * 0.14 * elev_smooth;

            // Radiant overhead skylight window (calibrated so it stays luminous without blowing out to solid white)
            vec3 sky_bright = mix(shallow_tint * 1.04, vec3(0.92, 0.98, 1.0), 0.68);
            vec3 sky_edge = mix(shallow_tint * 1.06, highlight_tint * 1.08, 0.48);
            vec3 window_col = mix(sky_edge, sky_bright, smoothstep(critical_cos, 0.90, cos_up));
            vec3 silver = mix(highlight_tint, vec3(0.95, 0.985, 1.0), 0.78);

            #if CURRENT_RENDERER != RENDERER_COMPATIBILITY
                float under_hdr_scale = 0.66;
            #else
                float under_hdr_scale = 1.0;
            #endif
            float bright = clamp(surface_brightness, 0.03, 2.2) * under_hdr_scale;
            vec3 col = mix(tir_col, window_col, snell_window) * bright;
            col += silver * (snell_ring * 0.18 + silk_sheen + crest_glint + ridge_spec) * bright;
            col = mix(col, vec3(0.94, 0.98, 1.0) * bright, foam * 0.42);

            ALBEDO = col;
            // High opacity prevents dark theater void above tank from bleeding through the luminous water ceiling
            ALPHA = clamp(mix(0.84, 0.95, snell_window) * mix(0.45, 1.0, horizon_fade), 0.35, 0.96);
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
