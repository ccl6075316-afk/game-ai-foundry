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

    private const float LargeFishThresholdM = 0.75f;

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private Vector3 GetBodyCenter(int idx) => _bodyCenter[idx];

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void GetBodySegment(int idx, out Vector3 nose, out Vector3 tail)
    {
        Vector3 p = _pos[idx];
        Vector3 f = _forward[idx];
        // Aligned 1:1 with true measured 3D mesh extents relative to head-anchored carrier_position(pos)
        nose = p + f * _noseM[idx];
        tail = p - f * _tailM[idx];
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float PhysicalBodyHalfWidth(int idx)
    {
        float baseW = Math.Clamp(0.025f + _lengthM[idx] * 0.125f, 0.032f, 3.40f);
        return MathF.Max(baseW, _halfWidthM[idx] * 0.88f);
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private bool ResolveFishPairCapsule(int i, int j, int pass, float softMaxPush)
    {
        float li = _lengthM[i];
        float lj = _lengthM[j];
        Vector3 bcI = GetBodyCenter(i);
        Vector3 bcJ = GetBodyCenter(j);
        float broad = 0.54f * (li + lj) + (_avoidRadius[i] + _avoidRadius[j]) * 0.65f + 0.24f;
        Vector3 centerDiff = bcI - bcJ;
        if (centerDiff.LengthSquared() >= broad * broad) return false;

        // Exact head-anchored 3D body-segment-to-body-segment capsule distance (protects BOTH head AND full tail!)
        Vector3 fi = _forward[i];
        Vector3 fj = _forward[j];
        GetBodySegment(i, out Vector3 noseI, out Vector3 tailI);
        GetBodySegment(j, out Vector3 noseJ, out Vector3 tailJ);
        ClosestSegmentSegment(noseI, tailI, noseJ, tailJ, out Vector3 ci, out Vector3 cj);

        Vector3 d = ci - cj;
        float d2 = d.LengthSquared();
        float rSum = PhysicalBodyHalfWidth(i) + PhysicalBodyHalfWidth(j);
        float safeSkin = rSum + Math.Clamp(0.015f + (li + lj) * 0.025f, 0.020f, 0.55f);
        float safeOuter = safeSkin + (_avoidRadius[i] + _avoidRadius[j]) * 0.42f;
        if (d2 >= safeOuter * safeOuter) return false;

        float dist = MathF.Sqrt(d2);
        Vector3 n = dist > 1e-5f ? d / dist : (centerDiff.LengthSquared() > 1e-6f ? centerDiff.Normalized() : Vector3.Right);

        bool innerHit = dist < safeSkin;
        float push;
        if (innerHit)
        {
            // Firm non-clipping separation of physical 3D body-capsule overlap
            push = (safeSkin - dist) * 0.85f;
        }
        else if (pass == 0)
        {
            float tOuter = (safeOuter - dist) / MathF.Max(0.05f, safeOuter - safeSkin);
            push = MathF.Min(softMaxPush * 0.55f, (safeOuter - dist) * 0.14f * tOuter);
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

        // Slip laterally instead of shoving a swimming fish straight backward into a crab-slide stall!
        Vector3 dirI = pushDir;
        if (!restI && dirI.Dot(fi) < -0.35f)
        {
            Vector3 side = fi.Cross(Vector3.Up);
            if (side.LengthSquared() > 1e-4f)
            {
                side = side.Normalized();
                float sgn = dirI.Dot(side);
                dirI = (side * (MathF.Abs(sgn) > 0.05f ? MathF.Sign(sgn) : _passSide[i]) + dirI * 0.25f).Normalized();
            }
        }
        Vector3 dirJ = -pushDir;
        if (!restJ && dirJ.Dot(fj) < -0.35f)
        {
            Vector3 side = fj.Cross(Vector3.Up);
            if (side.LengthSquared() > 1e-4f)
            {
                side = side.Normalized();
                float sgn = dirJ.Dot(side);
                dirJ = (side * (MathF.Abs(sgn) > 0.05f ? MathF.Sign(sgn) : _passSide[j]) + dirJ * 0.25f).Normalized();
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

        // Pass 0A: Spatial-hash pass indexed on true body center (skipping large-vs-large handled in 0B)
        for (int i = 0; i < _count; i++)
        {
            bool largeI = _lengthM[i] >= LargeFishThresholdM;
            Vector3 bc = GetBodyCenter(i);
            int hx = (int)MathF.Floor((bc.X + jitter) * invCell);
            int hy = (int)MathF.Floor((bc.Y + jitter) * invCell);
            int hz = (int)MathF.Floor((bc.Z + jitter) * invCell);
            int span = (largeI && _lengthM[i] >= 0.85f && _count <= 64) ? 2 : 1;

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
                            bool largeJ = _lengthM[j] >= LargeFishThresholdM;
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

        // Pass 0B: Direct all-pairs 3D capsule pass for medium/large fish (>= 0.50m) — zero blind spots!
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

        // Pass 1 & conditional Pass 2: Targeted cleanup ONLY on pairs that still touch physically
        for (int h = 0; h < hitCount; h++)
        {
            if (ResolveFishPairCapsule(_pass1HitI[h], _pass1HitJ[h], 1, softMaxPush))
                ResolveFishPairCapsule(_pass1HitI[h], _pass1HitJ[h], 2, softMaxPush);
        }
    }


    private void ApplyWallGlance(int i, Vector3 wallNormal, float dt)
    {
        if (_state[i] == StateBenthicRest) return;
        Vector3 nH = new Vector3(wallNormal.X, 0f, wallNormal.Z);
        float nLen = nH.Length();
        if (nLen < 1e-4f) return;
        nH /= nLen;

        // Compute natural wall-tangent glancing direction so the fish curves along the glass instead of sliding backward!
        Vector3 fwdH = new Vector3(_forward[i].X, 0f, _forward[i].Z);
        float fLen = fwdH.Length();
        fwdH = fLen > 1e-4f ? fwdH / fLen : nH;
        float intoWall = fwdH.Dot(nH);
        if (intoWall < 0.25f)
        {
            Vector3 tang = fwdH - nH * intoWall;
            if (tang.LengthSquared() < 0.04f)
            {
                // Approaching nearly head-on: commit cleanly to handedness/passSide tangent
                Vector3 perp = new Vector3(-nH.Z, 0f, nH.X) * _passSide[i];
                tang = perp;
            }
            else
            {
                tang = tang.Normalized();
            }
            Vector3 glanceDir = (tang * 0.84f + nH * 0.42f).Normalized();
            // Feed glancing tangent directly into smooth steering intent without double-integrating yaw (zero turret pivots!)
            _smoothSteerDir[i] = _smoothSteerDir[i].Lerp(glanceDir, Math.Clamp(dt * 8.0f, 0.25f, 0.75f)).Normalized();
        }
        // Immediately abandon unreachable patrol target behind this wall so the fish never keeps ramming it!
        if ((_state[i] == StateCruise || _state[i] == StateSurfaceBreathe) && (_wanderTarget[i] - _pos[i]).Dot(nH) < 0f)
            _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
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
            if (MathF.Abs(grad.Y) < 0.72f)
                ApplyWallGlance(i, grad, dt);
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

        // True nose-tip & tail horizontal wall/rock guard (protects hammerhead cephalofoils, billfish swords & long tails!)
        // Triangle inequality skip: if head anchor SDF exceeds tip reach, the tip cannot possibly touch any wall or rock.
        if (_state[i] != StateBenthicRest)
        {
            float noseSkin = Math.Clamp(PhysicalBodyHalfWidth(i) * 0.50f, 0.04f, 0.75f);
            if (_noseM[i] + noseSkin > clear * 0.92f && sdf < _noseM[i] + noseSkin + 0.06f)
            {
                Vector3 noseTip = _pos[i] + _forward[i] * _noseM[i];
                if (SampleWaterSdfDistOnly(noseTip, noseSkin, false, -1f) < 0f)
                {
                    float nSdf = SampleWaterSdfInternal(noseTip, noseSkin, false, out Vector3 nGrad, false, true, -1f);
                    if (nSdf < 0f && MathF.Abs(nGrad.Y) < 0.78f)
                    {
                        Vector3 pushH = new Vector3(nGrad.X, 0f, nGrad.Z);
                        float pLen = pushH.Length();
                        if (pLen > 1e-4f)
                        {
                            pushH /= pLen;
                            float step = -nSdf + 0.010f;
                            Vector3 cand = _pos[i] + pushH * step;
                            if (SampleWaterSdfDistOnly(cand, clear, false, floorClear) >= 0.001f)
                                _pos[i] = cand;
                            else
                            {
                                Vector3 halfCand = _pos[i] + pushH * (step * 0.45f);
                                if (SampleWaterSdfDistOnly(halfCand, clear, false, floorClear) >= 0.001f)
                                    _pos[i] = halfCand;
                            }
                            ApplyWallGlance(i, pushH, dt);
                            float vnN = _smoothSteerDir[i].Dot(pushH);
                            if (vnN < 0.14f)
                            {
                                Vector3 nudgedN = _smoothSteerDir[i] + pushH * (0.30f - vnN);
                                if (nudgedN.LengthSquared() > 1e-5f)
                                    _smoothSteerDir[i] = nudgedN.Normalized();
                            }
                        }
                    }
                }
            }

            if (_tailM[i] > clear + 0.12f)
            {
                float tailReach = _tailM[i];
                float tailSkin = Math.Clamp(PhysicalBodyHalfWidth(i) * 0.45f, 0.06f, 0.90f);
                if (sdf < tailReach + tailSkin + 0.12f)
                {
                    Vector3 tailPt = _pos[i] - _forward[i] * tailReach;
                    if (SampleWaterSdfDistOnly(tailPt, tailSkin, false, -1f) < 0f)
                    {
                        float tSdf = SampleWaterSdfInternal(tailPt, tailSkin, false, out Vector3 tGrad, false, true, -1f);
                        if (tSdf < 0f && MathF.Abs(tGrad.Y) < 0.78f)
                        {
                            Vector3 pushH = new Vector3(tGrad.X, 0f, tGrad.Z);
                            float pLen = pushH.Length();
                            if (pLen > 1e-4f)
                            {
                                pushH /= pLen;
                                float step = -tSdf + 0.015f;
                                Vector3 cand = _pos[i] + pushH * step;
                                if (SampleWaterSdfDistOnly(cand, clear, false, floorClear) >= 0.001f)
                                    _pos[i] = cand;
                                else
                                {
                                    Vector3 halfCand = _pos[i] + pushH * (step * 0.45f);
                                    if (SampleWaterSdfDistOnly(halfCand, clear, false, floorClear) >= 0.001f)
                                        _pos[i] = halfCand;
                                }
                                ApplyWallGlance(i, pushH, dt);
                                float vnT = _smoothSteerDir[i].Dot(pushH);
                                if (vnT < 0.08f)
                                {
                                    Vector3 nudgedT = _smoothSteerDir[i] + pushH * (0.20f - vnT);
                                    if (nudgedT.LengthSquared() > 1e-5f)
                                        _smoothSteerDir[i] = nudgedT.Normalized();
                                }
                            }
                        }
                        else if (tSdf < 0f && _tailM[i] >= 4.0f)
                        {
                            // Keep colossal whale tails inside floor/surface bounds when pitching
                            float dy = MathF.Sign(tGrad.Y) * (-tSdf + 0.02f);
                            Vector3 candY = new Vector3(_pos[i].X, _pos[i].Y + dy, _pos[i].Z);
                            if (SampleWaterSdfDistOnly(candY, clear, false, floorClear) >= 0.001f)
                                _pos[i] = candY;
                        }
                    }
                }
            }

            // Left & right wingtip/pectoral-flipper guard for wide-winged / large-finned species (humpbacks, whale sharks, rays, turtles)
            if (_halfWidthM[i] > MathF.Max(0.25f, _lengthM[i] * 0.15f) && sdf < _halfWidthM[i] + _tailM[i] * 0.38f + 0.35f)
            {
                Vector3 fwd = _forward[i];
                float rx = -fwd.Z, rz = fwd.X;
                float rLenSq = rx * rx + rz * rz;
                Vector3 right = rLenSq > 1e-4f ? new Vector3(rx, 0f, rz) * (1f / MathF.Sqrt(rLenSq)) : Vector3.Right;
                Vector3 up = right.Cross(fwd);
                up = up.LengthSquared() > 1e-4f ? up.Normalized() : Vector3.Up;
                float cb = MathF.Cos(_bankRoll[i]), sb = MathF.Sin(_bankRoll[i]);
                Vector3 rBank = (right * cb + up * sb).Normalized();
                Vector3 wCenter = _pos[i] - fwd * (_tailM[i] * 0.35f);
                float wSpan = _halfWidthM[i] * 1.02f;
                for (int side = -1; side <= 1; side += 2)
                {
                    Vector3 wTip = wCenter + rBank * (side * wSpan);
                    if (SampleWaterSdfDistOnly(wTip, 0.08f, false, -1f) < 0f)
                    {
                        float wSdf = SampleWaterSdfInternal(wTip, 0.08f, false, out Vector3 wGrad, false, true, -1f);
                        if (wSdf < 0f)
                        {
                            Vector3 candW = _pos[i] + wGrad * (-wSdf + 0.02f);
                            if (SampleWaterSdfDistOnly(candW, clear, false, floorClear) >= 0.001f)
                                _pos[i] = candW;
                            else
                            {
                                Vector3 halfW = _pos[i] + wGrad * ((-wSdf + 0.02f) * 0.5f);
                                if (SampleWaterSdfDistOnly(halfW, clear, false, floorClear) >= 0.001f)
                                    _pos[i] = halfW;
                            }
                            if (MathF.Abs(wGrad.Y) < 0.75f)
                                ApplyWallGlance(i, wGrad, dt);
                            float vnW = _smoothSteerDir[i].Dot(wGrad);
                            if (vnW < 0.12f)
                            {
                                Vector3 nudgedW = _smoothSteerDir[i] + wGrad * (0.28f - vnW);
                                if (nudgedW.LengthSquared() > 1e-5f)
                                    _smoothSteerDir[i] = nudgedW.Normalized();
                            }
                        }
                    }
                }
            }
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
