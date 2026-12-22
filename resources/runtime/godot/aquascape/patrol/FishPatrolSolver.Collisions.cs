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
    private void AddAvoidHint(int i, Vector3 dir, float weight)
    {
        if (weight <= 1e-4f || dir.LengthSquared() < 1e-5f) return;
        Vector3 n = dir.Normalized();
        if (_avoidHintWeight[i] < 0.02f || _avoidHintDir[i].LengthSquared() < 1e-5f)
        {
            _avoidHintDir[i] = n;
            _avoidHintWeight[i] = MathF.Min(1.5f, weight);
        }
        else
        {
            Vector3 blended = _avoidHintDir[i] * _avoidHintWeight[i] + n * weight;
            if (blended.LengthSquared() > 1e-5f)
                _avoidHintDir[i] = blended.Normalized();
            _avoidHintWeight[i] = MathF.Min(1.5f, MathF.Max(_avoidHintWeight[i], weight));
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float PhysicalBodyHalfWidth(int idx)
    {
        float baseW = Math.Clamp(0.025f + _lengthM[idx] * 0.125f, 0.032f, 3.40f);
        return MathF.Max(baseW, _halfWidthM[idx] * 0.88f);
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private Vector3 ComputeLateralSlipDir(int idx, bool settled, Vector3 fwd, Vector3 pushDir, bool headOnContact, out float slipSign)
    {
        slipSign = 0f;
        if (settled || pushDir.Dot(fwd) >= -0.35f)
            return pushDir;
        Vector3 side = fwd.Cross(Vector3.Up);
        if (side.LengthSquared() <= 1e-4f)
            return pushDir;
        side = side.Normalized();
        float sideDot = pushDir.Dot(side);
        slipSign = MathF.Abs(sideDot) > 0.10f ? MathF.Sign(sideDot) : (headOnContact ? 1f : _passSide[idx]);
        return (side * slipSign + pushDir * 0.22f).Normalized();
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void ApplyPairBodySeparationAndHint(
        int idx, bool settled, bool otherSettled, float invMassW, float yieldW,
        Vector3 escapeDir, float slipSign, float coreStep, float dist, float rSum,
        float vSplitSign, bool headOnContact, int pass)
    {
        if (settled) return;

        // 1. Solid-core non-intersection only on yielding fish (right-of-way giants with invMassW == 0 stay undisturbed)
        if (invMassW > 0f && coreStep > 0f)
        {
            Vector3 cand = _pos[idx] + escapeDir * MathF.Min(coreStep, 0.08f);
            if (SampleContourSdfFastDist2D(new Vector2(cand.X, cand.Z)) >= MathF.Min(0.08f, _halfWidthM[idx] * 0.5f))
                _pos[idx] = cand;
        }

        // 2. Single-writer heading law: feed smooth Pass-0 avoidance hints (NEVER wrench _yaw/_pitch directly in collision loop)
        if (pass != 0) return;
        if (invMassW > 0f)
        {
            Vector3 hintDir = escapeDir;
            if (_state[idx] != StateBenthicRest && (otherSettled || vSplitSign != 0f))
                hintDir = (new Vector3(escapeDir.X, 0f, escapeDir.Z) + Vector3.Up * (otherSettled ? 0.35f : vSplitSign * 0.28f)).Normalized();
            AddAvoidHint(idx, hintDir, Math.Clamp(0.45f + (1f - dist / MathF.Max(0.05f, rSum)) * 0.75f, 0.35f, 1.15f));
        }
        if (yieldW > 0.05f)
        {
            float hintW = headOnContact ? 1.40f : 1.05f;
            AddAvoidHint(idx, new Vector3(escapeDir.X, escapeDir.Y + vSplitSign * 0.38f, escapeDir.Z), hintW);
            _cachedAvoidUrgency[idx] = MathF.Max(_cachedAvoidUrgency[idx], headOnContact ? 0.92f : 0.65f);
            if (headOnContact && slipSign != 0f)
            {
                _passSide[idx] = slipSign;
                _passCommitTimer[idx] = MathF.Max(_passCommitTimer[idx], 1.5f);
            }
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private bool ResolveFishPairCapsule(int i, int j, int pass)
    {
        float li = _lengthM[i];
        float lj = _lengthM[j];
        Vector3 bcI = GetBodyCenter(i);
        Vector3 bcJ = GetBodyCenter(j);
        float broad = 0.54f * (li + lj) + (_avoidRadius[i] + _avoidRadius[j]) * 0.65f + 0.24f;
        Vector3 centerDiff = bcI - bcJ;
        if (centerDiff.LengthSquared() >= broad * broad) return false;

        Vector3 fi = _forward[i];
        Vector3 fj = _forward[j];
        GetBodySegment(i, out Vector3 noseI, out Vector3 tailI);
        GetBodySegment(j, out Vector3 noseJ, out Vector3 tailJ);
        ClosestSegmentSegment(noseI, tailI, noseJ, tailJ, out Vector3 ci, out Vector3 cj);

        Vector3 d = ci - cj;
        float d2 = d.LengthSquared();
        float rSum = PhysicalBodyHalfWidth(i) + PhysicalBodyHalfWidth(j);
        float safeSkin = rSum + Math.Clamp(0.015f + (li + lj) * 0.025f, 0.020f, 0.55f);
        if (d2 >= safeSkin * safeSkin) return false;

        float dist = MathF.Sqrt(d2);
        Vector3 n = dist > 1e-5f ? d / dist : (centerDiff.LengthSquared() > 1e-6f ? centerDiff.Normalized() : Vector3.Right);

        bool restI = _state[i] == StateBenthicRest && _restSubPhase[i] == RestSettled;
        bool restJ = _state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled;
        if (restI && restJ)
        {
            float push = (safeSkin - dist) * 0.85f;
            Vector3 h = new Vector3(n.X, 0f, n.Z);
            Vector3 hd = h.LengthSquared() > 1e-4f ? h.Normalized() : Vector3.Right;
            _pos[i] += hd * (push * 0.5f);
            _pos[j] -= hd * (push * 0.5f);
            return true;
        }

        // Respect right-of-way mass hierarchy: smaller fish NEVER shove a right-of-way giant sideways
        float ywI = restI ? 0f : RightOfWayYieldWeight(i, j);
        float ywJ = restJ ? 0f : RightOfWayYieldWeight(j, i);
        float wi = (restI || ywI <= 0.01f) ? 0f : 1f / (li * li);
        float wj = (restJ || ywJ <= 0.01f) ? 0f : 1f / (lj * lj);
        float invSum = (wi + wj) > 1e-6f ? (1f / (wi + wj)) : 0f;

        bool headOnContact = !restI && !restJ && fi.Dot(fj) < -0.30f;
        bool eitherApproach = (_state[i] == StateBenthicRest && !restI) || (_state[j] == StateBenthicRest && !restJ);
        bool canVertPass = !eitherApproach && !restI && !restJ && (_waterline - _baseFloorY) > MathF.Max(li, lj) * 0.48f;
        float yScale = (restI || restJ) ? 0.55f : ((!eitherApproach && MathF.Abs(n.Y) > 0.60f) ? 0.22f : 0.0f);
        Vector3 nScaled = new Vector3(n.X, n.Y * yScale, n.Z);
        Vector3 pushDir = nScaled.LengthSquared() > 1e-4f ? nScaled.Normalized() : Vector3.Right;
        if (restJ && pushDir.Y < 0f) { pushDir.Y = MathF.Abs(pushDir.Y); pushDir = pushDir.Normalized(); }
        if (restI && pushDir.Y > 0f) { pushDir.Y = -MathF.Abs(pushDir.Y); pushDir = pushDir.Normalized(); }

        float vSplitSign = 0f;
        if (headOnContact && canVertPass)
        {
            float dy = _pos[i].Y - _pos[j].Y;
            vSplitSign = MathF.Abs(dy) > 0.08f ? (dy >= 0f ? 1f : -1f) : (i < j ? 1f : -1f);
        }

        Vector3 dirI = ComputeLateralSlipDir(i, restI, fi, pushDir, headOnContact, out float sgnI);
        Vector3 dirJ = ComputeLateralSlipDir(j, restJ, fj, -pushDir, headOnContact, out float sgnJ);

        // Solid-core overlap resolution (dist < rSum * 0.98f) + non-holonomic Pass-0 heading hints
        float coreThresh = rSum * 0.98f;
        float corePush = dist < coreThresh ? (coreThresh - dist) * 0.98f : 0f;
        ApplyPairBodySeparationAndHint(i, restI, restJ, wi, ywI, dirI, sgnI, corePush * 2f * wi * invSum, dist, rSum, vSplitSign, headOnContact, pass);
        ApplyPairBodySeparationAndHint(j, restJ, restI, wj, ywJ, dirJ, sgnJ, corePush * 2f * wj * invSum, dist, rSum, -vSplitSign, headOnContact, pass);
        return true;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private void ResolveFishCapsuleCollisions(float jitter, float invCell)
    {
        int hitCount = 0;

        // Pass 0A: Spatial-hash pass indexed on true body center (large-vs-large handled in 0B)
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
                            if (ResolveFishPairCapsule(i, j, 0) && hitCount < _pass1HitI.Length)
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

        // Pass 0B: Direct all-pairs 3D capsule pass for medium/large fish (>= 0.75m)
        for (int a = 0; a < _largeFishCount; a++)
        {
            int i = _largeFishIndices[a];
            for (int b = a + 1; b < _largeFishCount; b++)
            {
                int j = _largeFishIndices[b];
                if (ResolveFishPairCapsule(i, j, 0) && hitCount < _pass1HitI.Length)
                {
                    _pass1HitI[hitCount] = i;
                    _pass1HitJ[hitCount] = j;
                    hitCount++;
                }
            }
        }

        // Pass 1 & conditional Pass 2 for solid-core non-intersection only
        for (int h = 0; h < hitCount; h++)
        {
            if (ResolveFishPairCapsule(_pass1HitI[h], _pass1HitJ[h], 1))
                ResolveFishPairCapsule(_pass1HitI[h], _pass1HitJ[h], 2);
        }
    }

    private void ApplyWallGlance(int i, Vector3 wallNormal)
    {
        if (_state[i] == StateBenthicRest || _unwedgeTimer[i] > 0f) return;
        Vector3 nH = new Vector3(wallNormal.X, 0f, wallNormal.Z);
        float nLen = nH.Length();
        if (nLen < 1e-4f) return;
        nH /= nLen;

        Vector3 fwdH = new Vector3(_forward[i].X, 0f, _forward[i].Z);
        float fLen = fwdH.Length();
        fwdH = fLen > 1e-4f ? fwdH / fLen : nH;
        float intoWall = fwdH.Dot(nH);
        // Only apply wall-glance when approaching or scraping a wall (never fight ApplyTailSafeDeparture when departing)
        if (intoWall < 0.16f)
        {
            float clear = HardClearance(i);
            float pDist = MathF.Max(clear * 1.55f, MathF.Max(_halfWidthM[i] * 1.35f, 1.2f));
            Vector3 tang = ChooseCommittedWallTangent(i, _pos[i], fwdH, nH, pDist, clear * 0.7f, intoWall, -0.35f, 0.25f, 0.04f);
            float glanceScale = Math.Clamp((0.16f - intoWall) / 0.35f, 0.20f, 1.0f);
            float inW = Math.Clamp(0.28f + MathF.Max(0f, -intoWall) * 0.34f, 0.24f, 0.56f);
            Vector3 glanceDir = (tang * 0.84f + nH * inW).Normalized();
            AddAvoidHint(i, glanceDir, 1.05f * glanceScale);
        }

        // Abandon unreachable patrol target behind this wall with cooldown (never re-roll _wanderTarget at 60Hz)
        if (!_usesCircuit[i] && _passCommitTimer[i] <= 0f && (_state[i] == StateCruise || _state[i] == StateSurfaceBreathe))
        {
            Vector3 toW = _wanderTarget[i] - _pos[i];
            float dW = toW.Length();
            if (dW > 0.2f && toW.Dot(nH) < -0.25f * dW)
            {
                _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
                _passCommitTimer[i] = 1.2f;
            }
        }
    }

    private void UpdateStallUnwedge(int i, float dt)
    {
        int st = _state[i];
        if (st == StateBenthicRest || st == StateHover)
        {
            _stallTimer[i] = 0f;
            _unwedgeTimer[i] = 0f;
            _prevStepPos[i] = _pos[i];
            return;
        }

        if (_unwedgeTimer[i] > 0f)
        {
            _unwedgeTimer[i] = MathF.Max(0f, _unwedgeTimer[i] - dt);
            _stallTimer[i] += dt;
            if (_stallTimer[i] >= 0.40f)
            {
                float netU = _pos[i].DistanceTo(_prevStepPos[i]);
                float expU = MathF.Max(0.12f, _speed[i]) * _stallTimer[i];
                _prevStepPos[i] = _pos[i];
                _stallTimer[i] = 0f;
                if (_forward[i].Dot(_unwedgeDir[i]) > 0.72f && netU > expU * 0.60f)
                    _unwedgeTimer[i] = MathF.Min(_unwedgeTimer[i], 0.20f);
            }
            return;
        }

        _stallTimer[i] += dt;
        if (_stallTimer[i] < 0.45f)
            return;

        float netMove = _pos[i].DistanceTo(_prevStepPos[i]);
        float expected = MathF.Max(0.12f, _speed[i]) * _stallTimer[i];
        _prevStepPos[i] = _pos[i];
        _stallTimer[i] = 0f;
        if (_speed[i] <= 0.12f || netMove >= expected * 0.28f)
            return;

        float clear = HardClearance(i);
        float p0 = MathF.Max(clear * 0.55f, 0.30f);
        float p1 = MathF.Max(clear * 1.35f, 1.0f);
        float p2 = MathF.Max(clear * 2.50f, 2.2f);
        Vector3 toCenter = new Vector3(_box.GetCenter().X - _pos[i].X, 0f, _box.GetCenter().Y - _pos[i].Z);
        if (toCenter.LengthSquared() > 1e-4f) toCenter = toCenter.Normalized();

        Vector3 bestDir = toCenter.LengthSquared() > 1e-4f ? toCenter : -_forward[i];
        float bestScore = -1e6f;
        for (int s = 0; s < SlotCount; s++)
        {
            Vector3 d = SlotDirs[s];
            if (d.Dot(_forward[i]) > 0.50f) continue;
            float s0 = SampleWaterSdfDistOnly(_pos[i] + d * p0, clear * 0.65f, false, -1f, false);
            float s1 = SampleWaterSdfDistOnly(_pos[i] + d * p1, clear * 0.75f, false, -1f, false);
            float s2 = SampleWaterSdfDistOnly(_pos[i] + d * p2, clear * 0.75f, false, -1f, false);
            float minS = MathF.Min(s0, MathF.Min(s1, s2));
            float score = minS * 1.6f + s1 * 0.45f + s2 * 0.35f + d.Dot(toCenter) * 0.50f - MathF.Abs(d.Y) * 0.45f;
            if (score > bestScore)
            {
                bestScore = score;
                bestDir = d;
            }
        }
        _unwedgeDir[i] = bestDir.Normalized();
        float estMaxYaw = MathF.Max(0.18f, _speedCruise[i] / MathF.Max(0.25f, MathF.Min(_turnRadiusMin[i], _tankSpan * 0.16f)));
        _unwedgeTimer[i] = Math.Clamp(MathF.PI / estMaxYaw + 0.8f, 2.6f, 11.5f);
        _smoothSteerDir[i] = _unwedgeDir[i];
        _cachedSteerDir[i] = _unwedgeDir[i];

        Vector3 fwdLeft = Vector3.Up.Cross(_forward[i]);
        if (fwdLeft.LengthSquared() > 1e-4f)
        {
            fwdLeft = fwdLeft.Normalized();
            float sLeft = SampleWaterSdfDistOnly(_pos[i] + fwdLeft * p1, clear * 0.7f, false, -1f, true);
            float sRight = SampleWaterSdfDistOnly(_pos[i] - fwdLeft * p1, clear * 0.7f, false, -1f, true);
            float dotLeft = _unwedgeDir[i].Dot(fwdLeft);
            float turnSgn = MathF.Abs(dotLeft) > 0.18f
                ? (dotLeft > 0f ? 1f : -1f)
                : (sLeft >= sRight ? 1f : -1f);
            _unwedgeTurnSign[i] = turnSgn;
            _passSide[i] = -turnSgn;
        }
        _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void ApplyPitchNudge(int i, float targetPitch, bool clampUpOnly, float dt)
    {
        float pitchDelta = clampUpOnly ? MathF.Max(0f, targetPitch - _pitch[i]) : MathF.Min(0f, targetPitch - _pitch[i]);
        _pitch[i] = Math.Clamp(_pitch[i] + Math.Clamp(pitchDelta * Math.Clamp(dt * 3.0f, 0f, 1f), -dt * 0.75f, dt * 0.75f), -_maxPitchRad[i], _maxPitchRad[i]);
        float cp = MathF.Cos(_pitch[i]);
        _forward[i] = new Vector3(MathF.Cos(_yaw[i]) * cp, MathF.Sin(_pitch[i]), -MathF.Sin(_yaw[i]) * cp).Normalized();
        _vel[i] = _forward[i] * _speed[i];
    }

    private void EnforceBoundaryGuard(int i, float dt)
    {
        float clear = HardClearance(i);
        float hardSkin = MathF.Min(clear, Math.Clamp(PhysicalBodyHalfWidth(i) * 0.55f, 0.04f, 0.55f));
        float floorClear = BenthicFloorClearance(i);
        float sdf = SampleWaterSdfInternal(_pos[i], clear, false, out Vector3 grad, false, false, floorClear);
        if (sdf < 0.015f)
            sdf = SampleWaterSdfInternal(_pos[i], clear, false, out grad, false, true, floorClear);

        if (sdf < 0f)
            ResolveHardSkinOverlap(i, dt, clear, hardSkin, floorClear, ref sdf, ref grad);

        bool isSettledRest = _state[i] == StateBenthicRest && _restSubPhase[i] == RestSettled;
        ApplyBodyExtremitySteeringGuards(i, dt, clear, floorClear, sdf, isSettledRest);
        EnforceOuterGlassContainment(i, dt, clear, hardSkin, floorClear, isSettledRest);
        EnforceWaterlineCeiling(i);
        RecoverNonFinitePose(i, clear);
    }

    private void ResolveHardSkinOverlap(int i, float dt, float clear, float hardSkin, float floorClear, ref float sdf, ref Vector3 grad)
    {
        if (MathF.Abs(grad.Y) < 0.72f)
            ApplyWallGlance(i, grad);
        if (_unwedgeTimer[i] <= 0f)
        {
            Vector3 hintG = _state[i] == StateBenthicRest ? new Vector3(grad.X, 0f, grad.Z) : grad;
            if (hintG.LengthSquared() > 1e-4f)
                AddAvoidHint(i, hintG, _state[i] == StateBenthicRest ? 0.65f : 1.05f);
        }

        float ceilClearHere = MathF.Min(clear * 0.65f, MathF.Max(0.04f, (_waterline - _baseFloorY) * 0.20f));
        bool isWaterCeiling = grad.Y < -0.95f && MathF.Abs(((_waterline - _pos[i].Y) - ceilClearHere) - sdf) < 0.02f;
        if (isWaterCeiling && _state[i] != StateBenthicRest)
        {
            float maxSafeY = _waterline - MathF.Max(ceilClearHere, SafeCeilingClearance(i)) - 0.004f;
            float minSafeY = FloorY(_pos[i].X, _pos[i].Z) + _ventralM[i] + 0.02f;
            if (minSafeY <= maxSafeY && _pos[i].Y > maxSafeY)
            {
                _pos[i].Y = MathF.Max(maxSafeY, _pos[i].Y - 0.14f);
                if (_vel[i].Y > 0f) _vel[i].Y = 0f;
                ApplyPitchNudge(i, MathF.Max(-_maxPitchRad[i], -0.18f), clampUpOnly: false, dt);
            }
            sdf = SampleWaterSdfInternal(_pos[i], clear, false, out grad, false, true, floorClear);
        }

        float floorDist = _pos[i].Y - FloorY(_pos[i].X, _pos[i].Z);
        bool isSandFloor = grad.Y > 0.40f && floorDist < clear + 0.25f;
        float hardSdf = (grad.Y < -0.95f && MathF.Abs(((_waterline - _pos[i].Y) - ceilClearHere) - sdf) < 0.02f)
            ? 0.01f
            : (isSandFloor ? sdf : (sdf + (clear - hardSkin)));
        if (floorDist < MathF.Max(0.01f, _ventralM[i] * 0.5f))
            hardSdf = MathF.Min(hardSdf, floorDist - MathF.Max(0.01f, _ventralM[i] * 0.5f));
        if (hardSdf >= 0f) return;

        Vector3 posBeforePush = _pos[i];
        Vector3 hGrad = grad;
        if (_state[i] == StateBenthicRest && _restSubPhase[i] == RestSettled && MathF.Abs(hGrad.Y) < 0.7f)
        {
            _restSubPhase[i] = RestLiftOff;
            _stateTimer[i] = 1.2f;
            _boostTimer[i] = 1.1f;
        }
        if (MathF.Abs(hGrad.Y) < 0.45f)
        {
            Vector3 gH = new Vector3(hGrad.X, 0f, hGrad.Z);
            float gHLen = gH.Length();
            _pos[i] += gHLen > 0.5f ? (gH / gHLen) * ((-hardSdf + 0.004f) / gHLen) : hGrad * (-hardSdf + 0.004f);
        }
        else
        {
            _pos[i] += hGrad * (-hardSdf + 0.004f);
            if (_state[i] != StateBenthicRest)
            {
                float pitchTarget = hGrad.Y > 0f ? MathF.Min(_maxPitchRad[i], 0.18f) : MathF.Max(-_maxPitchRad[i], -0.18f);
                ApplyPitchNudge(i, pitchTarget, clampUpOnly: hGrad.Y > 0f, dt);
            }
        }
        if (MathF.Abs(hGrad.Y) < 0.5f && _vel[i].Y < 0f)
        {
            _pos[i].Y -= _vel[i].Y * dt;
            _pitch[i] = MathF.Min(0f, _pitch[i] + dt * 0.90f);
            _pitchRate[i] = 0f;
            float cpW = MathF.Cos(_pitch[i]);
            _forward[i] = new Vector3(MathF.Cos(_yaw[i]) * cpW, MathF.Sin(_pitch[i]), -MathF.Sin(_yaw[i]) * cpW).Normalized();
            _vel[i] = _forward[i] * _speed[i];
        }

        float sdf2 = SampleWaterSdfInternal(_pos[i], hardSkin, false, out Vector3 g2, false, true, floorClear);
        float ceilClearHard = MathF.Min(hardSkin * 0.65f, MathF.Max(0.04f, (_waterline - _baseFloorY) * 0.20f));
        bool g2IsCeil = g2.Y < -0.95f && MathF.Abs(((_waterline - _pos[i].Y) - ceilClearHard) - sdf2) < 0.02f;
        if (sdf2 < -0.004f && !g2IsCeil)
        {
            for (int rIter = 0; rIter < 6 && sdf2 < -0.004f && !g2IsCeil; rIter++)
            {
                _pos[i] += g2 * MathF.Min(-sdf2 + 0.006f, 0.14f);
                sdf2 = SampleWaterSdfInternal(_pos[i], hardSkin, false, out g2, false, true, floorClear);
                g2IsCeil = g2.Y < -0.95f && MathF.Abs(((_waterline - _pos[i].Y) - ceilClearHard) - sdf2) < 0.02f;
            }
            if (sdf2 < -0.25f && !g2IsCeil)
            {
                Vector3 safePt = ProjectIntoSafeWater(_pos[i], hardSkin, i);
                Vector3 delta = safePt - _pos[i];
                float dLen = delta.Length();
                _pos[i] = dLen > 0.35f ? _pos[i] + delta * (0.35f / dLen) : safePt;
            }
        }
        // Cap single-frame recovery push during normal swimming so steep prop seams never cause a >0.55m teleport pop
        // (left uncapped on the frame immediately following SetProps so live-dropped rocks expel buried fish cleanly!)
        if (_frame > _propsChangedFrame + 1)
        {
            Vector3 totalPush = _pos[i] - posBeforePush;
            float maxFramePush = MathF.Max(0.45f, _lengthM[i] * 0.16f);
            float pushLenSq = totalPush.LengthSquared();
            if (pushLenSq > maxFramePush * maxFramePush)
                _pos[i] = posBeforePush + totalPush * (maxFramePush / MathF.Sqrt(pushLenSq));
        }
    }

    private void ApplyBodyExtremitySteeringGuards(int i, float dt, float clear, float floorClear, float sdf, bool isSettledRest)
    {
        // 1. Nose-tip steering guard
        float noseSkin = Math.Clamp(PhysicalBodyHalfWidth(i) * 0.50f, 0.04f, 0.75f);
        if (!isSettledRest && _noseM[i] + noseSkin > clear * 0.92f && sdf < _noseM[i] + noseSkin + 0.06f)
        {
            Vector3 noseTip = _pos[i] + _forward[i] * _noseM[i];
            if (SampleWaterSdfDistOnly(noseTip, noseSkin, false, -1f) < 0f)
            {
                float nSdf = SampleWaterSdfInternal(noseTip, noseSkin, false, out Vector3 nGrad, false, true, -1f);
                if (nSdf < 0f && MathF.Abs(nGrad.Y) < 0.78f)
                {
                    Vector3 pushH = new Vector3(nGrad.X, 0f, nGrad.Z);
                    if (pushH.LengthSquared() > 1e-8f)
                    {
                        pushH = pushH.Normalized();
                        ApplyWallGlance(i, pushH);
                        if (_unwedgeTimer[i] <= 0f && _state[i] != StateBenthicRest)
                        {
                            float noseInto = _forward[i].X * pushH.X + _forward[i].Z * pushH.Z;
                            if (noseInto < 0.16f)
                                AddAvoidHint(i, pushH, 0.85f * Math.Clamp((0.16f - noseInto) / 0.40f, 0.20f, 1.0f));
                        }
                    }
                }
            }
        }

        // 2. Curved-tail rear-overhang guard (matched to real FishSchoolMotionAdapter spine curvature — never under-predicts tail reach!)
        if (_tailM[i] > clear + 0.10f)
        {
            Vector3 tailPt = ComputePredictedTailTip(i, isSettledRest, out float tailReach);
            float tailSkin = Math.Clamp(PhysicalBodyHalfWidth(i) * 0.36f, 0.05f, 0.65f);
            if (sdf < tailReach + tailSkin + 0.20f)
            {
                if (SampleWaterSdfDistOnly(tailPt, tailSkin, false, -1f) < 0f)
                {
                    float tSdf = SampleWaterSdfInternal(tailPt, tailSkin, false, out Vector3 tGrad, false, true, -1f);
                    if (tSdf < 0f && MathF.Abs(tGrad.Y) < 0.78f)
                    {
                        Vector3 pushH = new Vector3(tGrad.X, 0f, tGrad.Z);
                        if (pushH.LengthSquared() > 1e-8f)
                        {
                            pushH = pushH.Normalized();
                            if (isSettledRest)
                            {
                                float step = MathF.Min(-tSdf + 0.015f, 0.12f);
                                Vector3 cand = _pos[i] + pushH * step;
                                if (SampleWaterSdfDistOnly(cand, clear, false, floorClear) >= 0.001f)
                                    _pos[i] = cand;
                                _homePos[i] = _pos[i];
                            }
                            else if ((_forward[i].X * pushH.X + _forward[i].Z * pushH.Z) < 0.08f)
                            {
                                // Rear-overhang law: never yank head perpendicular when already departing (avoids 1.25Hz limit cycle)
                                ApplyWallGlance(i, pushH);
                            }
                        }
                    }
                    else if (!isSettledRest && tSdf < 0f && _tailM[i] >= 4.0f)
                    {
                        AddAvoidHint(i, new Vector3(0f, MathF.Sign(tGrad.Y), 0f), 0.75f);
                    }
                }
            }
        }

        // 3. Left & right wingtip/pectoral-flipper steering guard
        if (!isSettledRest && _halfWidthM[i] > MathF.Max(0.25f, _lengthM[i] * 0.15f) && sdf < _halfWidthM[i] + _tailM[i] * 0.38f + 0.35f)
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
                        if (MathF.Abs(wGrad.Y) < 0.65f)
                        {
                            Vector3 wH = new Vector3(wGrad.X, 0f, wGrad.Z);
                            if (wH.LengthSquared() > 1e-4f)
                            {
                                wH = wH.Normalized();
                                ApplyWallGlance(i, wH);
                                if (_unwedgeTimer[i] <= 0f && _state[i] != StateBenthicRest)
                                {
                                    float wingInto = _forward[i].X * wH.X + _forward[i].Z * wH.Z;
                                    if (wingInto < 0.16f)
                                        AddAvoidHint(i, wH, 0.65f * Math.Clamp((0.16f - wingInto) / 0.40f, 0.20f, 1.0f));
                                }
                            }
                        }
                        else
                        {
                            _bankRoll[i] *= 0.78f;
                            if (_unwedgeTimer[i] <= 0f)
                                AddAvoidHint(i, wGrad, 0.75f);
                        }
                    }
                }
            }
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private Vector3 ComputePredictedTailTip(int i, bool isSettledRest, out float tailReach)
    {
        float effSpeed = MathF.Max(0.35f, _speed[i]);
        // Match FishSchoolMotionAdapter's real spine lag_scale (floor 0.54) & rigid-cranium curvature cap!
        float lagScale = Math.Clamp((effSpeed * 3.6f) / MathF.Max(0.25f, _tailM[i] * 0.78f), 0.54f, 1.0f);
        float maxStaticArc = _isColossal[i] ? 0.50f : 0.75f;
        float turnArc = isSettledRest ? 0f : Math.Clamp(_yawRate[i] * (_tailM[i] * lagScale / effSpeed) * 0.45f, -maxStaticArc, maxStaticArc);
        float halfArc = turnArc * 0.5f;
        float chordScale = MathF.Abs(halfArc) > 0.05f ? (MathF.Sin(halfArc) / halfArc) : 1.0f;
        tailReach = _tailM[i] * (isSettledRest ? 0.98f : MathF.Max(0.86f, chordScale * 0.99f));
        Vector3 f = _forward[i];
        float ca = MathF.Cos(halfArc), sa = MathF.Sin(halfArc);
        Vector3 tailDir = new Vector3(-f.X * ca + f.Z * sa, -f.Y, -f.Z * ca - f.X * sa);
        return _pos[i] + tailDir * tailReach;
    }

    private void EnforceOuterGlassContainment(int i, float dt, float clear, float hardSkin, float floorClear, bool isSettledRest)
    {
        if (isSettledRest) return;

        // 1. Nose & lateral wingspan outer-glass containment (includes curved pectoral swing pad)
        float rawGlass = SampleContourSdfFast2D(new Vector2(_pos[i].X, _pos[i].Z), out Vector2 gN2);
        if (gN2.LengthSquared() > 0.25f)
        {
            Vector2 gN = gN2.Normalized();
            float cWall = _forward[i].X * gN.X + _forward[i].Z * gN.Y;
            float sWall = MathF.Sqrt(MathF.Max(0f, 1f - cWall * cWall));
            float wingReach = _halfWidthM[i] * (_isColossal[i] ? 1.16f : 1.00f) + (_isColossal[i] ? 0.25f : 0.02f);
            float exactReach = MathF.Max(0f, -cWall) * (_noseM[i] + 0.04f) + sWall * wingReach;
            float glassSkin = MathF.Max(hardSkin, MathF.Min(exactReach, _navEffectiveSpan * 0.30f));
            if (rawGlass < glassSkin)
            {
                float step = MathF.Min(glassSkin - rawGlass, MathF.Min(0.11f, MathF.Max(0.035f, _speed[i] * dt * 1.8f)));
                Vector3 cand = new Vector3(_pos[i].X + gN.X * step, _pos[i].Y, _pos[i].Z + gN.Y * step);
                if (SampleWaterSdfDistOnly(cand, 0.005f, false, floorClear) >= 0f)
                    _pos[i] = cand;
                ApplyWallGlance(i, new Vector3(gN.X, 0f, gN.Y));
            }
        }

        // 2. Outer-glass tail containment (purely forward-aligned speed boost / gentle glass barrier — ZERO sideways crab-slide!)
        if (_tailM[i] > 0.65f && rawGlass < _tailM[i] + 0.40f)
        {
            Vector3 tailPt = ComputePredictedTailTip(i, false, out _);
            float tailGlass = SampleContourSdfFast2D(new Vector2(tailPt.X, tailPt.Z), out Vector2 tN2);
            if (tailGlass < 0.05f && tN2.LengthSquared() > 0.25f)
            {
                Vector2 tN = tN2.Normalized();
                float fwdDotN = _forward[i].X * tN.X + _forward[i].Z * tN.Y;
                if (fwdDotN > 0.25f)
                {
                    // Moving away from this wall: advance cleanly along _forward[i] (0 deg slip!) while keeping full SDF clearance
                    float forwardPull = MathF.Min((0.08f - tailGlass) / fwdDotN, MathF.Max(0.015f, _speed[i] * dt * 0.65f));
                    Vector3 cand = _pos[i] + new Vector3(_forward[i].X, 0f, _forward[i].Z) * forwardPull;
                    if (SampleWaterSdfDistOnly(cand, clear, false, floorClear) >= 0f)
                        _pos[i] = cand;
                }
                else
                {
                    // Sweeping parallel/oblique along glass: apply wall-glance steering without sliding sideways
                    ApplyWallGlance(i, new Vector3(tN.X, 0f, tN.Y));
                }
            }
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void EnforceWaterlineCeiling(int i)
    {
        if (_state[i] == StateBenthicRest) return;
        float maxSafeY = _waterline - SafeCeilingClearance(i);
        float minSafeY = FloorY(_pos[i].X, _pos[i].Z) + _ventralM[i] + 0.02f;
        if (minSafeY <= maxSafeY && _pos[i].Y > maxSafeY)
        {
            _pos[i].Y = maxSafeY;
            if (_vel[i].Y > 0f) _vel[i].Y = 0f;
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void RecoverNonFinitePose(int i, float clear)
    {
        if (_pos[i].IsFinite() && _vel[i].IsFinite() && _forward[i].IsFinite()) return;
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
            arr.Add(new Godot.Collections.Dictionary
            {
                ["center"] = obs.Center,
                ["basis"] = new Basis(obs.AxisX, obs.AxisY, obs.AxisZ),
                ["half_extents"] = obs.HalfExtents,
                ["soft"] = obs.Soft
            });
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
