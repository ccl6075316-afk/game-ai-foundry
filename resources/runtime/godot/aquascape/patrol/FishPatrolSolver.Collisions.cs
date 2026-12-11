using Godot;
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

/// <summary>
/// Oriented 3D body-capsule anti-clipping solver, final SDF boundary guard, and reviewer debug snapshots.
/// </summary>
public partial class FishPatrolSolver
{
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static void ClosestSegmentSegment(
        Vector3 p1, Vector3 q1, Vector3 p2, Vector3 q2,
        out Vector3 c1, out Vector3 c2)
    {
        Vector3 d1 = q1 - p1;
        Vector3 d2 = q2 - p2;
        Vector3 r = p1 - p2;
        float a = d1.Dot(d1);
        float e = d2.Dot(d2);
        float f = d2.Dot(r);
        float s, t;
        if (a <= 1e-6f && e <= 1e-6f)
        {
            c1 = p1; c2 = p2; return;
        }
        if (a <= 1e-6f)
        {
            s = 0f;
            t = Math.Clamp(f / e, 0f, 1f);
        }
        else
        {
            float c = d1.Dot(r);
            if (e <= 1e-6f)
            {
                t = 0f;
                s = Math.Clamp(-c / a, 0f, 1f);
            }
            else
            {
                float b = d1.Dot(d2);
                float denom = a * e - b * b;
                s = denom != 0f ? Math.Clamp((b * f - c * e) / denom, 0f, 1f) : 0f;
                t = (b * s + f) / e;
                if (t < 0f)
                {
                    t = 0f;
                    s = Math.Clamp(-c / a, 0f, 1f);
                }
                else if (t > 1f)
                {
                    t = 1f;
                    s = Math.Clamp((b - c) / a, 0f, 1f);
                }
            }
        }
        c1 = p1 + d1 * s;
        c2 = p2 + d2 * t;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float PhysicalBodyHalfWidth(int idx) => Math.Clamp(0.025f + _lengthM[idx] * 0.11f, 0.035f, 0.36f);

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private bool ResolveFishPairCapsule(int i, int j, int pass, float softMaxPush)
    {
        Vector3 pi = _pos[i];
        Vector3 pj = _pos[j];
        float li = _lengthM[i];
        float lj = _lengthM[j];
        float broad = 0.45f * (li + lj) + (_avoidRadius[i] + _avoidRadius[j]) * 0.65f + 0.18f;
        Vector3 centerDiff = pi - pj;
        if (centerDiff.LengthSquared() >= broad * broad) return false;

        // Exact 3D body-segment-to-body-segment capsule distance (zero nose-through-flank or large-fish clipping!)
        Vector3 fi = _forward[i];
        Vector3 fj = _forward[j];
        ClosestSegmentSegment(
            pi - fi * (li * 0.40f), pi + fi * (li * 0.42f),
            pj - fj * (lj * 0.40f), pj + fj * (lj * 0.42f),
            out Vector3 ci, out Vector3 cj);

        Vector3 d = ci - cj;
        float d2 = d.LengthSquared();
        float rSum = PhysicalBodyHalfWidth(i) + PhysicalBodyHalfWidth(j);
        float safeSkin = rSum + 0.035f;
        float safeOuter = safeSkin + (_avoidRadius[i] + _avoidRadius[j]) * 0.42f;
        if (d2 >= safeOuter * safeOuter) return false;

        float dist = MathF.Sqrt(d2);
        Vector3 n = dist > 1e-5f ? d / dist : (centerDiff.LengthSquared() > 1e-6f ? centerDiff.Normalized() : Vector3.Right);

        bool innerHit = dist < safeSkin;
        float push;
        if (innerHit)
        {
            // Firm, non-clipping separation of physical 3D body-capsule overlap!
            push = (safeSkin - dist) * 0.62f;
        }
        else if (pass == 0)
        {
            push = MathF.Min(softMaxPush, (safeOuter - dist) * 0.26f);
        }
        else
        {
            return false;
        }

        // Settled benthic fish stay planted on the sand while swimming fish glide smoothly around/over them!
        bool restI = _state[i] == StateBenthicRest && _restSubPhase[i] == RestSettled;
        bool restJ = _state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled;
        if (restI && restJ)
        {
            // Only separate two settled fish if they somehow physically overlapped
            if (!innerHit) return false;
            Vector3 h = new Vector3(n.X, 0f, n.Z);
            Vector3 hd = h.LengthSquared() > 1e-4f ? h.Normalized() : Vector3.Right;
            _pos[i] += hd * (push * 0.5f);
            _pos[j] -= hd * (push * 0.5f);
            return true;
        }
        float wi = restI ? 0f : 1f / (li * li);
        float wj = restJ ? 0f : 1f / (lj * lj);
        float invSum = 1f / MathF.Max(1e-6f, wi + wj);

        // Allow vertical clearance when a swimming fish passes over a settled benthic fish,
        // while keeping descending RestApproach fish strictly horizontal so they don't helicopter!
        bool eitherApproach = (_state[i] == StateBenthicRest && !restI) || (_state[j] == StateBenthicRest && !restJ);
        float yScale = eitherApproach ? 0.0f : ((restI || restJ) ? 0.65f : 0.35f);
        Vector3 nScaled = new Vector3(n.X, n.Y * yScale, n.Z);
        Vector3 pushDir = nScaled.LengthSquared() > 1e-4f ? nScaled.Normalized() : Vector3.Right;
        // If j is settled on sand below i, never push i DOWN into the sand!
        if (restJ && pushDir.Y < 0f) { pushDir.Y = MathF.Abs(pushDir.Y); pushDir = pushDir.Normalized(); }
        if (restI && pushDir.Y > 0f) { pushDir.Y = -MathF.Abs(pushDir.Y); pushDir = pushDir.Normalized(); }

        // For a fish gliding down to land, slip laterally instead of braking straight backward into a stall!
        Vector3 dirI = pushDir;
        if (_state[i] == StateBenthicRest && !restI && dirI.Dot(fi) < -0.25f)
        {
            Vector3 side = fi.Cross(Vector3.Up);
            if (side.LengthSquared() > 1e-4f)
            {
                side = side.Normalized();
                dirI = side * (dirI.Dot(side) >= 0f ? 1f : -1f);
            }
        }
        Vector3 dirJ = -pushDir;
        if (_state[j] == StateBenthicRest && !restJ && dirJ.Dot(fj) < -0.25f)
        {
            Vector3 side = fj.Cross(Vector3.Up);
            if (side.LengthSquared() > 1e-4f)
            {
                side = side.Normalized();
                dirJ = side * (dirJ.Dot(side) >= 0f ? 1f : -1f);
            }
        }
        _pos[i] += dirI * (push * 2f * wi * invSum);
        _pos[j] += dirJ * (push * 2f * wj * invSum);

        // If physical skins touched, gently steer each fish's intent away so they part cleanly
        if (innerHit && pass == 0)
        {
            if (!restI)
            {
                Vector3 si = _smoothSteerDir[i] + dirI * 0.42f;
                if (si.LengthSquared() > 1e-4f) _smoothSteerDir[i] = si.Normalized();
            }
            if (!restJ)
            {
                Vector3 sj = _smoothSteerDir[j] + dirJ * 0.42f;
                if (sj.LengthSquared() > 1e-4f) _smoothSteerDir[j] = sj.Normalized();
            }
        }
        return innerHit;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private void ResolveFishCapsuleCollisions(float dt, float jitter, float invCell)
    {
        // Exact 3D segment-to-segment dual-layer capsule spacing:
        //   1. Small/medium fish use fast ±1 spatial hash
        //   2. Large fish (>= 0.70m) check ALL other large fish directly + ±1/±2 hash cells for small fish
        //   3. Pass 1 ONLY re-resolves the exact few pairs that had an inner-skin overlap in Pass 0!
        float softMaxPush = dt * 0.34f;
        int hitCount = 0;

        // Pass 0A: Spatial-hash pass for small/medium fish pairs (skipping large-vs-large handled in 0B)
        for (int i = 0; i < _count; i++)
        {
            bool largeI = _lengthM[i] >= 0.70f;
            Vector3 pi = _pos[i];
            int hx = (int)MathF.Floor((pi.X + jitter) * invCell);
            int hy = (int)MathF.Floor((pi.Y + jitter) * invCell);
            int hz = (int)MathF.Floor((pi.Z + jitter) * invCell);
            int span = (largeI && _lengthM[i] >= 1.4f && _count <= 48) ? 2 : 1;

            for (int dz = -span; dz <= span; dz++)
            {
                for (int dy = -1; dy <= 1; dy++)
                {
                    for (int dx = -span; dx <= span; dx++)
                    {
                        int entry = _hashHeads[HashKey(hx + dx, hy + dy, hz + dz)];
                        while (entry != 0)
                        {
                            int j = entry - 1;
                            entry = _hashNext[j];
                            if (j == i) continue;
                            bool largeJ = _lengthM[j] >= 0.70f;
                            if (largeI && largeJ) continue;
                            if (!largeI && largeJ) continue;
                            if (!largeI && j <= i) continue;
                            if (ResolveFishPairCapsule(i, j, 0, softMaxPush) && hitCount < _pass1HitI.Length)
                            {
                                _pass1HitI[hitCount] = i;
                                _pass1HitJ[hitCount] = j;
                                hitCount++;
                            }
                        }
                    }
                }
            }
        }

        // Pass 0B: Direct all-pairs 3D capsule pass for large fish (>= 0.70m) — zero blind spots!
        for (int a = 0; a < _largeFishCount; a++)
        {
            int i = _largeFishIndices[a];
            for (int b = a + 1; b < _largeFishCount; b++)
            {
                int j = _largeFishIndices[b];
                if (ResolveFishPairCapsule(i, j, 0, softMaxPush) && hitCount < _pass1HitI.Length)
                {
                    _pass1HitI[hitCount] = i;
                    _pass1HitJ[hitCount] = j;
                    hitCount++;
                }
            }
        }

        // Pass 1: Fast targeted second-pass cleanup ONLY on pairs that actually overlapped physically!
        for (int h = 0; h < hitCount; h++)
            ResolveFishPairCapsule(_pass1HitI[h], _pass1HitJ[h], 1, softMaxPush);
    }


    private void EnforceBoundaryGuard(int i, float dt)
    {
        float clear = HardClearance(i);
        float floorClear = (_state[i] == StateBenthicRest || _profile[i].FloorHug || _profile[i].BenthicRestWeight > 0f)
            ? (_ventralM[i] + (_state[i] == StateBenthicRest ? 0.002f : 0.03f))
            : -1f;
        float sdf = SampleWaterSdfInternal(_pos[i], clear, false, out Vector3 grad, false, false, floorClear);
        if (sdf < 0.015f)
            sdf = SampleWaterSdfInternal(_pos[i], clear, false, out grad, false, true, floorClear);
        if (sdf < 0f)
        {
            // Wake settled benthic fish immediately if a dropped/dragged rock hits them
            if (_state[i] == StateBenthicRest && _restSubPhase[i] == RestSettled && MathF.Abs(grad.Y) < 0.7f)
            {
                _restSubPhase[i] = RestLiftOff;
                _stateTimer[i] = 1.2f;
                _boostTimer[i] = 1.1f;
            }
            _pos[i] += grad * (-sdf + 0.004f);
            // Prevent vertical glass-sliding when pressing against a vertical wall/rock while descending
            if (MathF.Abs(grad.Y) < 0.5f && _vel[i].Y < 0f)
            {
                _pos[i].Y -= _vel[i].Y * dt;
                _pitch[i] = MathF.Min(0f, _pitch[i] + dt * 2.4f);
                _pitchRate[i] = 0f;
                float cpW = MathF.Cos(_pitch[i]);
                _forward[i] = new Vector3(MathF.Cos(_yaw[i]) * cpW, MathF.Sin(_pitch[i]), -MathF.Sin(_yaw[i]) * cpW).Normalized();
                _vel[i] = _forward[i] * _speed[i];
            }
            float vn = _smoothSteerDir[i].Dot(grad);
            if (vn < 0.15f)
            {
                Vector3 nudged = _smoothSteerDir[i] + grad * (0.35f - vn);
                if (nudged.LengthSquared() > 1e-5f)
                    _smoothSteerDir[i] = nudged.Normalized();
            }
            float sdf2 = SampleWaterSdfInternal(_pos[i], clear, false, out _, false, true, floorClear);
            if (sdf2 < -0.002f)
                _pos[i] = ProjectIntoSafeWater(_pos[i], clear, i);
        }
        // NaN / non-finite recovery guard
        if (!_pos[i].IsFinite() || !_vel[i].IsFinite() || !_forward[i].IsFinite())
        {
            _pos[i] = ProjectIntoSafeWater(new Vector3(_box.GetCenter().X, _waterline * 0.5f, _box.GetCenter().Y), clear, i);
            _yaw[i] = 0f;
            _pitch[i] = 0f;
            _forward[i] = Vector3.Right;
            _smoothSteerDir[i] = Vector3.Right;
            _speed[i] = _speedCruise[i];
            _vel[i] = _forward[i] * _speed[i];
            _yawRate[i] = 0f;
            _pitchRate[i] = 0f;
            _bankRoll[i] = 0f;
        }
    }

    public string GetDetailedStateLabel(int fishIndex)
    {
        if (fishIndex < 0 || fishIndex >= _count) return "Unknown";
        int st = _state[fishIndex];
        if (st == StateBenthicRest)
        {
            return _restSubPhase[fishIndex] switch
            {
                RestApproach => "底栖降落中",
                RestSettled => "贴沙静息",
                RestLiftOff => "离底起飞",
                _ => "歇底"
            };
        }
        if (st == StateSurfaceBreathe)
            return _breathePauseTimer[fishIndex] > 0f ? "水面换气停顿" : "上浮换气";
        ref readonly var prof = ref _profile[fishIndex];
        if (st == StateHover)
            return !string.IsNullOrEmpty(prof.HoverLabel) ? prof.HoverLabel : "守位悬停";
        if (st == StateSchool && _groupIndex[fishIndex] >= 0 && _groupIndex[fishIndex] < _groups.Count && _groups[_groupIndex[fishIndex]].ScaredTimer > 0f)
            return "惊群收紧绕避";
        if (st == StateCruise)
            return !string.IsNullOrEmpty(prof.CruiseLabel) ? prof.CruiseLabel : "巡航";
        if (st == StateSchool)
            return prof.PropMode == PropModeSchoolMigrate ? prof.CruiseLabel : "编群巡游";
        return st == StateExternalTakeover ? "外部接管" : "未知";
    }

    public Godot.Collections.Array GetDebugThreatSpheres()
    {
        var arr = new Godot.Collections.Array();
        for (int k = 0; k < _threatCount; k++)
        {
            int j = _threatIndices[k];
            float effFlee = EffectiveFleeRadius(j);
            float yld = _yieldRadius[j];
            if (effFlee <= 0f && yld <= 0f) continue;
            arr.Add(new Godot.Collections.Dictionary
            {
                ["index"] = j,
                ["pos"] = _pos[j],
                ["forward"] = _forward[j],
                ["speed"] = _speed[j],
                ["flee_radius"] = effFlee,
                ["yield_radius"] = yld,
            });
        }
        return arr;
    }

    // Debug / visualization queries for Phase 4 interactive reviewer
    public Vector3[] GetDebugGroupAnchors()
    {
        var anchors = new List<Vector3>(_groups.Count);
        for (int g = 0; g < _groups.Count; g++)
            if (_groups[g].MemberCount >= 2)
                anchors.Add(_groups[g].AnchorPos);
        return anchors.ToArray();
    }

    public Godot.Collections.Array GetDebugPropBoxes()
    {
        var arr = new Godot.Collections.Array();
        for (int k = 0; k < _props.Length; k++)
        {
            ref readonly var obs = ref _props[k];
            var d = new Godot.Collections.Dictionary
            {
                ["center"] = obs.Center,
                ["basis"] = new Basis(obs.AxisX, obs.AxisY, obs.AxisZ),
                ["half_extents"] = obs.HalfExtents,
                ["soft"] = obs.Soft
            };
            arr.Add(d);
        }
        return arr;
    }

    public Godot.Collections.Dictionary GetDebugContextSlots(int fishIndex)
    {
        var result = new Godot.Collections.Dictionary();
        if (fishIndex < 0 || fishIndex >= _count) return result;

        Vector3 pos = _pos[fishIndex];
        Vector3 fwd = _forward[fishIndex];
        Vector3 toWander = _wanderTarget[fishIndex] - pos;
        Vector3 goal = toWander.LengthSquared() > 1e-4f ? toWander.Normalized() : fwd;
        EvaluateContextMaps(fishIndex, pos, fwd, goal, _speed[fishIndex], HardClearance(fishIndex), true);

        int gIdx = _groupIndex[fishIndex];
        bool schoolScared = gIdx >= 0 && gIdx < _groups.Count && _groups[gIdx].ScaredTimer > 0f;
        var tagArr = new Godot.Collections.Array();
        if (_tagNames[fishIndex] != null)
        {
            foreach (string tn in _tagNames[fishIndex])
                tagArr.Add(tn);
        }

        result["pos"] = pos;
        result["forward"] = fwd;
        result["wander_target"] = _wanderTarget[fishIndex];
        result["state"] = _state[fishIndex];
        result["state_name"] = GetDetailedStateLabel(fishIndex);
        result["rest_factor"] = _restFactor[fishIndex];
        result["length_m"] = _lengthM[fishIndex];
        result["speed"] = _speed[fishIndex];
        result["bank_deg"] = _bankRoll[fishIndex] * (180f / MathF.PI);
        result["unit_type"] = _isSchoolUnit[fishIndex] ? "SchoolUnit" : "SoloUnit";
        result["trophic"] = _trophic[fishIndex];
        result["tags"] = tagArr;
        result["vision_radius"] = _visionRadius[fishIndex];
        result["fov_deg"] = _fovDeg[fishIndex];
        result["avoid_radius"] = _avoidRadius[fishIndex];
        result["collision_radius"] = _collisionRadius[fishIndex];
        result["raycast_dist"] = _raycastDist[fishIndex];
        result["flee_sphere_radius"] = _fleeSphereRadius[fishIndex];
        result["effective_flee_radius"] = EffectiveFleeRadius(fishIndex);
        result["yield_radius"] = _yieldRadius[fishIndex];
        result["school_scared"] = schoolScared;
        result["directions"] = (Vector3[])SlotDirs.Clone();
        result["interest"] = (float[])_interest.Clone();
        result["danger"] = (float[])_bledDanger.Clone();
        return result;
    }
}
