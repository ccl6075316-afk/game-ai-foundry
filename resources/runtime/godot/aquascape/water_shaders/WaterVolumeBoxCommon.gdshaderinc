// Self-contained geometry, wave, and dry-passage tunnel exclusion helpers for Per-Tank 3D Volume Box shaders
// (TankWaterVolumeBoxMul.gdshader + TankWaterVolumeBox.gdshader). Supports unlimited tanks with zero global arrays!

vec3 unproject(vec2 uv, float depth, mat4 inverse_projection, mat4 inverse_view) {
	vec3 ndc;
	#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
		ndc = vec3(uv, depth) * 2.0 - 1.0;
	#else
		ndc = vec3(uv * 2.0 - 1.0, depth);
	#endif
	vec4 p = inverse_projection * vec4(ndc, 1.0);
	return (inverse_view * vec4(p.xyz / p.w, 1.0)).xyz;
}

float front_wave_height(vec2 xz_m, float t, float wave_amp) {
	if (wave_amp <= 0.0005) {
		return 0.0;
	}
	float w1 = sin(dot(xz_m, vec2(1.42, 0.58)) + t * 1.85) * 0.46;
	float w2 = sin(dot(xz_m, vec2(-0.85, 1.82)) + t * 2.35 + 1.4) * 0.30;
	float w3 = sin(dot(xz_m, vec2(2.35, -1.55)) - t * 2.80 + 2.9) * 0.16;
	float w4 = cos(dot(xz_m, vec2(-3.10, -2.40)) + t * 3.40 + 0.7) * 0.08;
	return (w1 + w2 + w3 + w4) * wave_amp;
}

vec2 ray_box(vec3 p, vec3 d, float distance_to_hit, float top_local) {
	vec3 safe_d = mix(vec3(-1e-6), vec3(1e-6), greaterThanEqual(d, vec3(0.0)));
	safe_d = mix(d, safe_d, lessThan(abs(d), vec3(1e-6)));
	vec3 a = (vec3(-3.0, 0.0, -1.5) - p) / safe_d;
	vec3 b = (vec3(3.0, top_local, 1.5) - p) / safe_d;
	vec3 mn = min(a, b);
	vec3 mx = max(a, b);
	return vec2(max(0.0, max(mn.x, max(mn.y, mn.z))), min(distance_to_hit, min(mx.x, min(mx.y, mx.z))));
}

vec2 clip_ellipse(vec3 p, vec3 d, vec2 seg) {
	vec2 pe = vec2(p.x / 3.0, p.z / 1.5);
	vec2 de = vec2(d.x / 3.0, d.z / 1.5);
	float a = dot(de, de);
	float b = dot(pe, de);
	float c = dot(pe, pe) - 1.0;
	if (a < 1e-7) {
		return c <= 0.0 ? seg : vec2(1.0, -1.0);
	}
	float disc = b * b - a * c;
	if (disc < 0.0) {
		return vec2(1.0, -1.0);
	}
	float r = sqrt(disc);
	return vec2(max(seg.x, (-b - r) / a), min(seg.y, (-b + r) / a));
}

vec2 clip_rounded_rect(vec3 p, vec3 d, vec2 seg, vec2 half_xz_m, vec4 radii_m) {
	if (seg.y <= seg.x) {
		return seg;
	}
	float max_r = max(max(radii_m.x, radii_m.y), max(radii_m.z, radii_m.w));
	if (max_r <= 0.002) {
		return seg;
	}
	vec2 to_m = vec2(half_xz_m.x / 3.0, half_xz_m.y / 1.5);
	vec2 o = vec2(p.x, p.z) * to_m;
	vec2 v = vec2(d.x, d.z) * to_m;
	float vv = dot(v, v);
	float min_h = min(half_xz_m.x, half_xz_m.y);
	vec2 sgn[4] = vec2[4](vec2(-1.0, -1.0), vec2(1.0, -1.0), vec2(1.0, 1.0), vec2(-1.0, 1.0));
	float rads[4] = float[4](radii_m.x, radii_m.y, radii_m.z, radii_m.w);

	float t0 = seg.x;
	float t1 = seg.y;
	for (int c = 0; c < 4; c++) {
		float r = clamp(rads[c], 0.0, min_h);
		if (r <= 0.002) {
			continue;
		}
		vec2 s = sgn[c];
		vec2 ctr = s * (half_xz_m - vec2(r));
		vec2 q0 = s * (o + v * t0 - ctr);
		vec2 q1 = s * (o + v * t1 - ctr);
		bool in0 = (q0.x > 0.0 && q0.y > 0.0);
		bool in1 = (q1.x > 0.0 && q1.y > 0.0);
		if (!in0 && !in1) {
			continue;
		}
		if (vv < 1e-8) {
			if (dot(q0, q0) > r * r) {
				return vec2(1.0, -1.0);
			}
			continue;
		}
		vec2 oc = o - ctr;
		float b = dot(oc, v);
		float cc = dot(oc, oc) - r * r;
		float disc = b * b - vv * cc;
		bool valid_circle = false;
		float ta = 0.0;
		float tb = 0.0;
		if (disc >= 0.0) {
			float sq = sqrt(disc);
			ta = (-b - sq) / vv;
			tb = (-b + sq) / vv;
			valid_circle = (tb >= t0 && ta <= t1);
		}
		if (!valid_circle) {
			if (in0 && in1) {
				return vec2(1.0, -1.0);
			}
			float svx = s.x * v.x;
			float svy = s.y * v.y;
			float tx = abs(svx) > 1e-7 ? -(s.x * oc.x) / svx : (in0 ? 1e9 : -1e9);
			float ty = abs(svy) > 1e-7 ? -(s.y * oc.y) / svy : (in0 ? 1e9 : -1e9);
			if (in0) {
				float leave_q = min(svx < -1e-7 ? tx : 1e9, svy < -1e-7 ? ty : 1e9);
				t0 = max(t0, leave_q);
			}
			if (in1) {
				float enter_q = max(svx > 1e-7 ? tx : -1e9, svy > 1e-7 ? ty : -1e9);
				t1 = min(t1, enter_q);
			}
		} else {
			if (in0 && dot(q0, q0) > r * r) {
				t0 = max(t0, ta);
			}
			if (in1 && dot(q1, q1) > r * r) {
				t1 = min(t1, tb);
			}
		}
		if (t1 <= t0) {
			return vec2(1.0, -1.0);
		}
	}
	return vec2(t0, t1);
}

vec2 clip_convex_poly_single(vec3 p, vec3 d, vec2 seg) {
	if (seg.y <= seg.x || poly_plane_count < 3) {
		return seg;
	}
	float t0 = seg.x;
	float t1 = seg.y;
	for (int k = 0; k < 24; k++) {
		if (k >= poly_plane_count) {
			break;
		}
		vec4 pl = poly_planes[k];
		float dist = dot(pl.xy, vec2(p.x, p.z)) - pl.z;
		float nd = dot(pl.xy, vec2(d.x, d.z));
		if (abs(nd) < 1e-7) {
			if (dist > 0.0) {
				return vec2(1.0, -1.0);
			}
		} else {
			float t_hit = -dist / nd;
			if (nd > 0.0) {
				t1 = min(t1, t_hit);
			} else {
				t0 = max(t0, t_hit);
			}
			if (t1 <= t0) {
				return vec2(1.0, -1.0);
			}
		}
	}
	return vec2(t0, t1);
}

bool inside_convex_poly_single(vec3 p, float margin) {
	if (poly_plane_count < 3) {
		return true;
	}
	float tight_margin = min(margin, 0.008);
	for (int k = 0; k < 24; k++) {
		if (k >= poly_plane_count) {
			break;
		}
		vec4 pl = poly_planes[k];
		if (dot(pl.xy, vec2(p.x, p.z)) - pl.z > tight_margin) {
			return false;
		}
	}
	return true;
}

bool inside_water_shape_single(vec3 p, float top_local, float shape_kind, vec2 half_xz_m, vec4 radii_m, float margin) {
	if (p.x < -3.0 - margin || p.x > 3.0 + margin || p.y < -margin || p.y > top_local + margin || p.z < -1.5 - margin || p.z > 1.5 + margin) {
		return false;
	}
	if (shape_kind > 1.5) {
		return inside_convex_poly_single(p, margin);
	}
	if (shape_kind > 0.5) {
		vec2 pe = vec2(p.x / 3.0, p.z / 1.5);
		return dot(pe, pe) <= 1.0 + margin * 0.35;
	}
	float max_r = max(max(radii_m.x, radii_m.y), max(radii_m.z, radii_m.w));
	if (max_r > 0.002) {
		vec2 pm = vec2(p.x * (half_xz_m.x / 3.0), p.z * (half_xz_m.y / 1.5));
		float min_h = min(half_xz_m.x, half_xz_m.y);
		float r = (pm.x < 0.0)
			? ((pm.y < 0.0) ? radii_m.x : radii_m.w)
			: ((pm.y < 0.0) ? radii_m.y : radii_m.z);
		r = clamp(r, 0.0, min_h);
		if (r > 0.002) {
			vec2 q = abs(pm) - (half_xz_m - vec2(r));
			if (q.x > 0.0 && q.y > 0.0) {
				return length(q) <= r + margin * 0.35;
			}
		}
	}
	return true;
}

// Shared underwater dry-passage tunnel exclusion helpers (read uniforms directly — zero by-value array copy/stack spill on Metal!).
bool passage_contains_dry(vec3 p) {
	if (dry_count <= 0) {
		return false;
	}
	float hw = dry_profile.x * 0.5;
	float h = dry_profile.y;
	float arch = dry_profile.z;
	float shoulder = max(0.0, h - hw);
	for (int i = 0; i < 48; i++) {
		if (i >= dry_count) {
			break;
		}
		vec3 a = dry_a[i].xyz;
		vec3 b = dry_b[i].xyz;
		vec2 ab = b.xz - a.xz;
		float t = clamp(dot(p.xz - a.xz, ab) / max(dot(ab, ab), 0.0001), 0.0, 1.0);
		vec3 c = mix(a, b, t);
		float s = length(p.xz - c.xz);
		float y = p.y - c.y;
		if (y >= 0.0 && s <= hw) {
			float roof = arch > 0.5 ? shoulder + sqrt(max(0.0, hw * hw - s * s)) : h;
			if (y <= roof) {
				return true;
			}
		}
	}
	return false;
}

float passage_wet_length_dry(vec3 origin, vec3 direction, vec2 segment) {
	if (segment.y <= segment.x) {
		return 0.0;
	}
	if (dry_count <= 0) {
		return segment.y - segment.x;
	}
	float step_len = (segment.y - segment.x) / 14.0;
	float wet = 0.0;
	for (int i = 0; i < 14; i++) {
		if (!passage_contains_dry(origin + direction * (segment.x + (float(i) + 0.5) * step_len))) {
			wet += step_len;
		}
	}
	return wet;
}
