using Godot;
using System;
using System.Runtime.CompilerServices;

/// <summary>
/// Single-writer steering arbitration (continuous fast-path corridor, 24-slot 3D Context Steering,
/// tail-safe wall departure law) and second-order non-holonomic underwater kinematics integration.
/// </summary>
public partial class FishPatrolSolver
{
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float SmoothStep01(float t)
    {
        t = Math.Clamp(t, 0f, 1f);
        return t * t * (3f - 2f * t);
    }

    /// <summary>
    /// Single source of truth for effective turning radii bounded by true navigable basin width (_navEffectiveSpan)
    /// and crash-safe upper/lower bounds (never throws ArgumentException even in 100m+ mega-tanks where _tankSpan*0.135 > 6.2m).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void ComputeEffectiveTurnRadii(int i, out float rMin, out float rCruise)
    {
        float navSpan = MathF.Max(0.6f, _navEffectiveSpan);
        bool colossal = _isColossal[i];
        float tankRMinCap = colossal
            ? MathF.Max(0.12f, MathF.Min(6.2f, MathF.Max(navSpan * 0.19f, _tankSpan * 0.135f)))
            : MathF.Max(0.12f, MathF.Max(_tankSpan * 0.16f, navSpan * 0.20f));
        float tankRCruiseCap = MathF.Max(
            tankRMinCap * 1.20f,
            MathF.Max(_tankSpan * (colossal ? 0.21f : 0.25f), navSpan * (colossal ? 0.36f : 0.32f)));
        rMin = MathF.Min(_turnRadiusMin[i], tankRMinCap);
        rCruise = MathF.Max(rMin, MathF.Min(_turnRadiusCruise[i], tankRCruiseCap));
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float BenthicFloorClearance(int i) =>
        (_state[i] == StateBenthicRest || _profile[i].FloorHug || _profile[i].BenthicRestWeight > 0f)
            ? (_ventralM[i] + (_state[i] == StateBenthicRest ? 0.002f : 0.035f))
            : -1f;

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private void SteerAndIntegrate(int i, float dt)
    {
        Vector3 pos = _pos[i];
        Vector3 fwd = _forward[i];
        float curSpeed = _speed[i];
        int st = _state[i];
        float clear = HardClearance(i);

        if (st == StateBenthicRest && _restSubPhase[i] == RestSettled)
        {
            StepSettledBenthicRest(i, dt, pos);
            return;
        }

        // 1. Ecological behavioral goal direction & speed (FSM + SchoolUnit + gait cadence)
        ComputeBehaviorGoal(i, dt, pos, fwd, st, out Vector3 goalDir, out float targetSpeed);

        // 2. Continuous Corridor / Context Steering + passing-side commitment
        if (_passCommitTimer[i] > 0f)
            _passCommitTimer[i] -= dt;
        if (_avoidHintWeight[i] > 0.001f)
            _avoidHintWeight[i] *= MathF.Exp(-dt * 4.5f);
        else
            _avoidHintWeight[i] = 0f;
        float sepFilterRate = _cachedAvoidUrgency[i] > 0.45f ? 7.5f : 4.2f;
        _smoothSeparation[i] = _smoothSeparation[i].Lerp(_cachedSeparation[i], Math.Clamp(dt * sepFilterRate, 0f, 1f));

        bool landingSand = (st == StateBenthicRest && _restSubPhase[i] == RestApproach);
        float obsCurSdf = SampleWaterSdfSplit(pos, clear, false, -1f, landingSand, out float topCurSdf, out float botCurSdf);
        float waterCol = MathF.Max(0.4f, _waterline - _baseFloorY);
        float navSpan = _navEffectiveSpan;
        float bodyWallBuf = BodyWallBuffer(i, clear);
        float wallExtra = MathF.Max(0f, bodyWallBuf - clear);
        float earlyWarnDist = wallExtra > 1e-3f
            ? MathF.Max(bodyWallBuf * 1.25f, MathF.Min(_turnRadiusCruise[i] * 0.78f + wallExtra * 0.65f, navSpan * 0.32f))
            : MathF.Max(clear * 1.35f, MathF.Min(_turnRadiusCruise[i] * 0.68f, navSpan * 0.24f));
        float vertWarnDist = MathF.Min(clear * 0.85f, waterCol * 0.18f);
        ComputeEffectiveTurnRadii(i, out float rMinWallRef, out _);
        float wallTurnLawDist = wallExtra > 1e-3f
            ? MathF.Min(MathF.Max(bodyWallBuf * 1.25f, _noseM[i] + rMinWallRef * 1.05f + bodyWallBuf * 0.45f), navSpan * 0.32f)
            : MathF.Min(MathF.Max(clear * 1.15f, _noseM[i] + MathF.Min(_turnRadiusMin[i], navSpan * 0.16f) * 0.62f), navSpan * 0.16f);

        float horizWallSdf = obsCurSdf;
        Vector2 horizWallGrad = Vector2.Zero;
        bool nearHorizWall = false;
        if (obsCurSdf < earlyWarnDist)
        {
            horizWallSdf = SampleContourSdfFast2D(new Vector2(pos.X, pos.Z), out horizWallGrad) - clear;
            nearHorizWall = (horizWallSdf - wallExtra) < (wallTurnLawDist - wallExtra * 0.45f);
        }
        bool urgentWall = obsCurSdf < earlyWarnDist || (nearHorizWall && (horizWallSdf - wallExtra) < bodyWallBuf * 0.75f) || MathF.Min(topCurSdf, botCurSdf) < vertWarnDist;
        if (!nearHorizWall && _noseM[i] > clear * 0.85f && obsCurSdf < earlyWarnDist + _noseM[i])
        {
            Vector3 nosePt = pos + fwd * _noseM[i];
            float noseSkin = Math.Clamp(PhysicalBodyHalfWidth(i) * 0.50f, 0.04f, 0.75f);
            float noseHorizSdf = SampleContourSdfFast2D(new Vector2(nosePt.X, nosePt.Z), out Vector2 noseWallGrad) - noseSkin;
            float noseWarn = MathF.Max(clear * 1.15f, MathF.Min(_turnRadiusMin[i] * 0.62f, navSpan * 0.20f));
            if (noseHorizSdf < noseWarn)
            {
                nearHorizWall = true;
                urgentWall = true;
                obsCurSdf = MathF.Min(obsCurSdf, noseHorizSdf);
                horizWallSdf = noseHorizSdf;
                horizWallGrad = noseWallGrad;
            }
        }
        bool urgentPass = _count <= 48 && _cachedAvoidUrgency[i] > 0.25f;
        bool unwedging = _unwedgeTimer[i] > 0f;
        bool urgent = urgentWall || urgentPass || unwedging;

        Vector3 rawSteerDir = SelectContextSteerDirection(i, pos, fwd, goalDir, curSpeed, clear, obsCurSdf, topCurSdf, botCurSdf, st, landingSand, urgent, horizWallSdf, horizWallGrad);
        rawSteerDir = ApplyTailSafeDeparture(i, pos, fwd, rawSteerDir, clear, bodyWallBuf, navSpan, st, landingSand);

        // 3. Second-order non-holonomic underwater kinematics (single writer for yaw/pitch/vel/pos)
        float effWallSdf = nearHorizWall ? MathF.Min(obsCurSdf, horizWallSdf - wallExtra) : obsCurSdf;
        IntegrateNonHolonomicKinematics(i, dt, pos, fwd, goalDir, rawSteerDir, curSpeed, targetSpeed, effWallSdf, clear, st, landingSand, urgent, nearHorizWall && !unwedging, new Vector3(horizWallGrad.X, 0f, horizWallGrad.Y));
    }

    /// <summary>
    /// Universal Non-Holonomic Tail-Safe Departure Law (C1-smooth on rawSteerDir only — ZERO discontinuous _yawRate chop):
    /// Checks BOTH the wall nearest the head AND the wall behind the predicted tail along rawSteerDir (eliminating the
    /// corner single-wall blind spot where head is closer to a side wall while the tail sweeps out through front/back glass).
    /// Caps inward departure angle to arcsin((wallDist - margin) / tailSpan) whenever the tangent ahead is clear of a corner.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private Vector3 ApplyTailSafeDeparture(
        int i, Vector3 pos, Vector3 fwd, Vector3 rawSteerDir,
        float clear, float bodyWallBuf, float navSpan, int st, bool landingSand)
    {
        if (landingSand || st == StateBenthicRest || st == StateExternalTakeover || _isMobuliform[i] || _tailM[i] <= 0.45f)
            return rawSteerDir;

        float tailSpan = _tailM[i] * 0.96f;
        float safeMargin = MathF.Max(0.28f, _halfWidthM[i] * 0.44f);

        // Pick the wall with the largest departure-angle violation among (1) head's nearest wall and
        // (2) the wall threatening the predicted tail behind rawSteerDir (so a closer side wall we are
        // turning INTO never masks a back/front glass wall we are departing FROM!).
        Vector2 bestWN2 = Vector2.Zero;
        float bestWallDist = float.MaxValue;
        float bestExcess = 0f;

        float headWallDist = SampleContourSdfFast2D(new Vector2(pos.X, pos.Z), out Vector2 headWN2);
        if (headWallDist < tailSpan + safeMargin && headWN2.LengthSquared() > 0.25f)
        {
            Vector2 hN = headWN2.Normalized();
            float hFwdIn = fwd.X * hN.X + fwd.Z * hN.Y;
            float hSteerIn = rawSteerDir.X * hN.X + rawSteerDir.Z * hN.Y;
            if (hFwdIn >= -0.22f && hSteerIn > 0.14f)
            {
                float hMaxSin = Math.Clamp((headWallDist - safeMargin) / MathF.Max(0.30f, tailSpan), 0.14f, 1.0f);
                float hExcess = hSteerIn - hMaxSin;
                if (hExcess > bestExcess)
                {
                    bestExcess = hExcess;
                    bestWallDist = headWallDist;
                    bestWN2 = hN;
                }
            }
        }

        Vector2 steerH2 = new Vector2(rawSteerDir.X, rawSteerDir.Z);
        float steerHLenSq = steerH2.LengthSquared();
        if (steerHLenSq > 1e-4f)
        {
            Vector2 steerH = steerH2 * (1f / MathF.Sqrt(steerHLenSq));
            Vector2 candTailXZ = new Vector2(pos.X - steerH.X * tailSpan, pos.Z - steerH.Y * tailSpan);
            float candTailSdf = SampleContourSdfFast2D(candTailXZ, out Vector2 tailWN2);
            if (candTailSdf < safeMargin + 0.45f && tailWN2.LengthSquared() > 0.25f)
            {
                Vector2 tN = tailWN2.Normalized();
                float tFwdIn = fwd.X * tN.X + fwd.Z * tN.Y;
                float tSteerIn = rawSteerDir.X * tN.X + rawSteerDir.Z * tN.Y;
                if (tFwdIn >= -0.22f && tSteerIn > 0.14f)
                {
                    float headToTailWall = candTailSdf + tailSpan * (steerH.X * tN.X + steerH.Y * tN.Y);
                    float tMaxSin = Math.Clamp((headToTailWall - safeMargin) / MathF.Max(0.30f, tailSpan), 0.14f, 1.0f);
                    float tExcess = tSteerIn - tMaxSin;
                    if (tExcess > bestExcess)
                    {
                        bestExcess = tExcess;
                        bestWallDist = headToTailWall;
                        bestWN2 = tN;
                    }
                }
            }
        }

        if (bestExcess <= 1e-4f || bestWallDist >= tailSpan + safeMargin)
            return rawSteerDir;

        Vector3 nW = new Vector3(bestWN2.X, 0f, bestWN2.Y);
        float fwdIn = fwd.X * nW.X + fwd.Z * nW.Z;
        float steerIn = rawSteerDir.X * nW.X + rawSteerDir.Z * nW.Z;
        float maxDepartSin = Math.Clamp((bestWallDist - safeMargin) / MathF.Max(0.30f, tailSpan), 0.14f, 1.0f);

        Vector3 fwdTang = new Vector3(fwd.X - nW.X * fwdIn, 0f, fwd.Z - nW.Z * fwdIn);
        Vector3 steerTang = new Vector3(rawSteerDir.X - nW.X * steerIn, 0f, rawSteerDir.Z - nW.Z * steerIn);
        // If rawSteerDir is already turning away from an approaching corner wall (opposite to fwdTang),
        // never override it back into that corner wall (eliminates 0.6s corner ping-pong!).
        if (fwdTang.LengthSquared() >= 0.04f && steerTang.LengthSquared() >= 0.04f && fwdTang.Dot(steerTang) < -0.10f)
            return rawSteerDir;
        Vector3 tang = fwdTang.LengthSquared() >= 0.04f ? fwdTang : steerTang;
        if (tang.LengthSquared() <= 0.04f)
            return rawSteerDir;

        tang = tang.Normalized();
        float cornerProbe = MathF.Min(MathF.Max(bodyWallBuf * 1.45f, _turnRadiusMin[i] * 0.85f), navSpan * 0.28f);
        Vector2 aheadPt = new Vector2(pos.X + tang.X * cornerProbe, pos.Z + tang.Z * cornerProbe);
        float aheadWall = SampleContourSdfFastDist2D(aheadPt);
        float minAhead = MathF.Max(clear * 1.05f, _halfWidthM[i] + 0.45f);
        float cornerRoom = Math.Clamp((aheadWall - minAhead) / MathF.Max(1.2f, bodyWallBuf * 1.10f), 0f, 1f);
        if (cornerRoom <= 0.02f)
            return rawSteerDir;

        float blendW = Math.Clamp((fwdIn + 0.22f) / 0.28f, 0f, 1f) * cornerRoom;
        float effMaxSin = steerIn + (maxDepartSin - steerIn) * blendW;
        float tangWeight = MathF.Sqrt(MathF.Max(0.01f, 1f - effMaxSin * effMaxSin));
        return new Vector3(
            tang.X * tangWeight + nW.X * effMaxSin,
            rawSteerDir.Y * 0.72f,
            tang.Z * tangWeight + nW.Z * effMaxSin
        ).Normalized();
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float BodyWallBuffer(int i, float clear)
    {
        if (!_usesCircuit[i] && _bodySpanM[i] < 0.45f)
            return clear;
        // Reserve true horizontal wingspan & nose clearance (tail safety is enforced geometrically by ApplyTailSafeDeparture)
        float pad = Math.Clamp(_lengthM[i] * 0.08f, 0.06f, 0.40f);
        float wingBuf = _halfWidthM[i] * 1.18f + pad;
        float noseBuf = _noseM[i] + pad;
        float raw = MathF.Max(clear, MathF.Max(wingBuf, noseBuf));
        return MathF.Min(raw, MathF.Max(clear, _navEffectiveSpan * 0.28f));
    }

    /// <summary>
    /// Shared corner-safe wall-tangent selection with _passCommitTimer hysteresis (used by both predictive
    /// corridor sliding and boundary wall-glance so tangent choice never ping-pongs in tank corners).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private Vector3 ChooseCommittedWallTangent(
        int i, Vector3 pos, Vector3 refDir, Vector3 wallNormalH,
        float probeDist, float probeClear, float intoWall, float steepIntoThresh,
        float blockedNearThresh, float blockedShallowThresh)
    {
        Vector3 perp = new Vector3(-wallNormalH.Z, 0f, wallNormalH.X);
        Vector3 tang = new Vector3(refDir.X, 0f, refDir.Z) - wallNormalH * (refDir.X * wallNormalH.X + refDir.Z * wallNormalH.Z);
        float tSq = tang.LengthSquared();
        float sR = SampleWaterSdfDistOnly(pos + perp * probeDist, probeClear, false, -1f, true);
        float sL = SampleWaterSdfDistOnly(pos - perp * probeDist, probeClear, false, -1f, true);
        float openSign = (_passCommitTimer[i] > 0f)
            ? _passSide[i]
            : (MathF.Abs(sR - sL) > 0.25f ? (sR >= sL ? 1f : -1f) : _passSide[i]);

        if (tSq < 0.18f || intoWall < steepIntoThresh)
        {
            float curSign = tSq > 1e-4f ? (tang.Dot(perp) >= 0f ? 1f : -1f) : openSign;
            float curSide = curSign > 0f ? sR : sL;
            float oppSide = curSign > 0f ? sL : sR;
            bool curBlocked = curSide < blockedNearThresh && oppSide > curSide + 0.45f && _passCommitTimer[i] <= 0f;
            float chosen = (curBlocked || tSq < 0.06f) ? openSign : curSign;
            if (curBlocked)
            {
                _passSide[i] = chosen;
                _passCommitTimer[i] = 1.4f;
            }
            return perp * chosen;
        }

        float shallowSign = tang.Dot(perp) >= 0f ? 1f : -1f;
        float shallowCur = shallowSign > 0f ? sR : sL;
        float shallowOpp = shallowSign > 0f ? sL : sR;
        if (shallowCur < blockedShallowThresh && shallowOpp > shallowCur + 0.65f && _passCommitTimer[i] <= 0f)
        {
            _passSide[i] = -shallowSign;
            _passCommitTimer[i] = 1.4f;
            return perp * (-shallowSign);
        }
        return tang.Normalized();
    }

    private void StepSettledBenthicRest(int i, float dt, Vector3 pos)
    {
        Vector3 sandN = FloorNormal(pos.X, pos.Z);
        Vector3 flatFwd = new Vector3(MathF.Cos(_yaw[i]), 0f, -MathF.Sin(_yaw[i]));
        Vector3 slopeFwd = (flatFwd - sandN * flatFwd.Dot(sandN)).Normalized();
        float slopePitch = MathF.Asin(Math.Clamp(slopeFwd.Y, -0.28f, 0.28f));
        Vector3 right = flatFwd.Cross(Vector3.Up).Normalized();
        float slopeRoll = Math.Clamp(-MathF.Asin(Math.Clamp(right.Dot(sandN), -0.25f, 0.25f)), -0.25f, 0.25f);

        _pitch[i] += (slopePitch - _pitch[i]) * Math.Clamp(dt * 3.8f, 0f, 1f);
        _pitchRate[i] = 0f;
        _yawRate[i] *= MathF.Exp(-dt * 4.5f);
        _bankRoll[i] += (slopeRoll - _bankRoll[i]) * Math.Clamp(dt * 3.8f, 0f, 1f);
        float cosPR = MathF.Cos(_pitch[i]);
        _forward[i] = new Vector3(MathF.Cos(_yaw[i]) * cosPR, MathF.Sin(_pitch[i]), -MathF.Sin(_yaw[i]) * cosPR).Normalized();
        _speed[i] = _speed[i] * MathF.Exp(-dt * 2.8f);
        if (_speed[i] < 0.008f) _speed[i] = 0f;
        _vel[i] = _forward[i] * _speed[i];
        float nextX = pos.X + _vel[i].X * dt;
        float nextZ = pos.Z + _vel[i].Z * dt;
        float nextBellyY = FloorY(nextX, nextZ) + _ventralM[i] + 0.005f;
        float dyStep = Math.Clamp(nextBellyY - pos.Y, -0.08f * dt, 0.08f * dt);
        _pos[i] = new Vector3(nextX, pos.Y + dyStep, nextZ);
        _gaitDrive[i] += (0.0f - _gaitDrive[i]) * Math.Clamp(dt * 3.5f, 0f, 1f);
        _restFactor[i] += (1.0f - _restFactor[i]) * Math.Clamp(dt * 2.4f, 0f, 1f);
    }

    private Vector3 SelectContextSteerDirection(
        int i, Vector3 pos, Vector3 fwd, Vector3 goalDir,
        float curSpeed, float clear, float obsCurSdf, float topCurSdf, float botCurSdf, int st, bool landingSand, bool urgentWall,
        float horizWallSdf, Vector2 horizWallGrad)
    {
        if (_unwedgeTimer[i] > 0f && _unwedgeDir[i].LengthSquared() > 1e-4f)
        {
            _cachedSteerDir[i] = _unwedgeDir[i];
            return _unwedgeDir[i];
        }

        int steerMod = (urgentWall && _count <= 48 && _cachedAvoidUrgency[i] > 0.45f) ? 2 : (urgentWall ? (_count > 48 ? 5 : 3) : (_count > 40 ? 7 : 5));
        if (_count > 48 && ((i + _frame) % steerMod != 0) && st != StateExternalTakeover)
            return _cachedSteerDir[i];

        // Unified benthic landing wall-avoidance (C1-smooth across intoW in [-0.15, +0.28])
        if (landingSand && horizWallSdf < clear * 1.6f + _noseM[i] + 0.30f && horizWallGrad.LengthSquared() > 0.15f)
        {
            Vector3 wIn = new Vector3(horizWallGrad.X, 0f, horizWallGrad.Y).Normalized();
            Vector3 gHoriz = new Vector3(goalDir.X, 0f, goalDir.Z);
            if (gHoriz.LengthSquared() > 1e-4f)
            {
                gHoriz = gHoriz.Normalized();
                float intoW = gHoriz.Dot(wIn);
                if (intoW < 0.28f)
                {
                    Vector3 tang = gHoriz - wIn * intoW;
                    tang = tang.LengthSquared() < 0.05f
                        ? new Vector3(-wIn.Z * _passSide[i], 0f, wIn.X * _passSide[i])
                        : tang.Normalized();
                    Vector3 safeGlide = (tang * 0.80f + wIn * 0.55f + new Vector3(0f, goalDir.Y * 0.65f, 0f)).Normalized();
                    float glideW = Math.Clamp((0.28f - intoW) / 0.43f, 0f, 1f);
                    Vector3 blendedGlide = goalDir.Lerp(safeGlide, glideW).Normalized();
                    _cachedSteerDir[i] = blendedGlide;
                    return blendedGlide;
                }
            }
        }

        // Single-Writer Continuous Fast-Path (with Triangle-Inequality zero-sample skip + C1 wall-tangent slide)
        float fastSdfGate = (_usesCircuit[i] || _bodySpanM[i] >= 0.65f) ? 0.06f : clear * 0.35f;
        float fastUrgGate = obsCurSdf > MathF.Max(clear * 1.6f, 0.35f) ? 0.78f : 0.42f;
        if (_count <= 48 && !landingSand && st != StateHover && st != StateBenthicRest && obsCurSdf > fastSdfGate && _cachedAvoidUrgency[i] < fastUrgGate)
        {
            float urg = _cachedAvoidUrgency[i];
            float goalFade = urg > 0.20f ? (1f - 0.60f * Math.Clamp((urg - 0.20f) / 0.60f, 0f, 1f)) : 1.0f;
            Vector3 intent = goalDir * goalFade;
            Vector3 sep = _smoothSeparation[i];
            if (sep.LengthSquared() > 1e-5f)
            {
                if (horizWallGrad.LengthSquared() > 0.25f && horizWallSdf < BodyWallBuffer(i, clear) * 1.25f)
                {
                    Vector3 wN = new Vector3(horizWallGrad.X, 0f, horizWallGrad.Y).Normalized();
                    float sepOut = sep.X * wN.X + sep.Z * wN.Z;
                    if (sepOut < 0f)
                        sep -= wN * sepOut;
                }
                if (sep.LengthSquared() > 1e-5f)
                    intent += sep.Normalized() * (MathF.Min(1.85f, sep.Length()) * 1.05f);
            }
            if (_avoidHintWeight[i] > 0.02f && _avoidHintDir[i].LengthSquared() > 1e-4f)
                intent += _avoidHintDir[i] * (_avoidHintWeight[i] * 1.45f);
            if (_threatCount > 0)
            {
                Vector3 thr = EvaluateThreatAndYieldContinuous(i, pos, fwd, _lengthM[i]);
                if (thr.LengthSquared() > 1e-5f)
                {
                    if (horizWallGrad.LengthSquared() > 0.25f && horizWallSdf < BodyWallBuffer(i, clear) * 1.35f)
                    {
                        Vector3 wN = new Vector3(horizWallGrad.X, 0f, horizWallGrad.Y).Normalized();
                        float thrOut = thr.X * wN.X + thr.Z * wN.Z;
                        if (thrOut < 0f)
                            thr -= wN * thrOut;
                    }
                    if (thr.LengthSquared() > 1e-5f)
                        intent += thr;
                }
            }
            if (intent.LengthSquared() > 1e-5f)
            {
                intent = intent.Normalized();
                float navSpan = _navEffectiveSpan;
                float bodyWallBuf = BodyWallBuffer(i, clear);
                bool useWideWallBuf = _usesCircuit[i] || _bodySpanM[i] >= 0.45f;
                float probeClear = useWideWallBuf ? MathF.Min(bodyWallBuf, MathF.Max(clear, navSpan * 0.28f)) : clear;
                float rTurnLocal = MathF.Min(_turnRadiusMin[i], navSpan * 0.24f);
                float dNear = useWideWallBuf
                    ? MathF.Min(MathF.Max(probeClear * 1.12f, MathF.Max(_noseM[i] + curSpeed * 0.72f, _noseM[i] + rTurnLocal * 0.78f)), MathF.Max(probeClear * 1.45f, navSpan * 0.28f))
                    : MathF.Min(MathF.Max(clear * 1.15f, MathF.Max(_noseM[i] + curSpeed * 0.65f, _noseM[i] + rTurnLocal * 0.68f)), MathF.Max(clear * 1.45f, navSpan * 0.26f));
                float dFar = useWideWallBuf
                    ? MathF.Min(MathF.Max(dNear * 1.48f, MathF.Max(_noseM[i] + curSpeed * 1.25f, _noseM[i] + rTurnLocal * 1.18f)), MathF.Max(probeClear * 2.0f, navSpan * 0.38f))
                    : MathF.Min(MathF.Max(dNear * 1.50f, MathF.Max(_noseM[i] + curSpeed * 1.15f, _noseM[i] + rTurnLocal * 1.05f)), MathF.Max(clear * 2.0f, navSpan * 0.36f));
                float ceilPad = MathF.Max(0.04f, SafeCeilingClearance(i) - clear * 0.65f);
                float blendBand = MathF.Min(0.42f, MathF.Max(0.22f, probeClear * 0.18f));
                float wallExtraFast = MathF.Max(0f, probeClear - clear);

                if (obsCurSdf > dFar + wallExtraFast + blendBand + 0.05f && topCurSdf > ceilPad + MathF.Max(0f, intent.Y) * dNear && botCurSdf > 0.05f + MathF.Max(0f, -intent.Y) * dNear)
                {
                    _passCommitTimer[i] = 0f;
                    _cachedSteerDir[i] = intent;
                    return intent;
                }

                float sNear = SampleWaterSdfSplit(pos + intent * dNear, probeClear * (useWideWallBuf ? 0.94f : 0.88f), false, -1f, false, out float tNear, out float bNear);
                float sFar = (sNear > 0.04f && tNear > ceilPad && bNear > 0.03f)
                    ? SampleWaterSdfSplit(pos + intent * dFar, probeClear * (useWideWallBuf ? 0.84f : 0.74f), false, -1f, false, out _, out _)
                    : -1f;
                float nearRisk = Math.Clamp((blendBand - sNear) / blendBand, 0f, 1f);
                float farRisk = (sNear > 0.04f && tNear > ceilPad && bNear > 0.03f)
                    ? Math.Clamp((blendBand - sFar) / blendBand, 0f, 1f)
                    : 1f;
                float slideBlend = MathF.Max(nearRisk, farRisk * 0.75f);
                if (slideBlend <= 0.001f && tNear > ceilPad && bNear > 0.03f)
                {
                    _passCommitTimer[i] = 0f;
                    _cachedSteerDir[i] = intent;
                    return intent;
                }
                else if (useWideWallBuf)
                {
                    float probeD = sNear <= blendBand * 0.5f ? dNear : dFar;
                    SampleWaterSdfInternal(pos + intent * probeD, probeClear * 0.92f, false, out Vector3 hitG, false, false, -1f, true);
                    Vector3 gH = new Vector3(hitG.X, 0f, hitG.Z);
                    if (gH.LengthSquared() > 0.08f)
                    {
                        gH = gH.Normalized();
                        float into = intent.Dot(gH);
                        if (into < 0.25f)
                        {
                            Vector3 tUnit = ChooseCommittedWallTangent(i, pos, intent, gH, dNear, probeClear * 0.72f, into, -0.45f, 0.30f, 0.05f);
                            float inwardW = 0.44f + 0.20f * nearRisk;
                            Vector3 slide = new Vector3(tUnit.X * 0.82f + gH.X * inwardW, intent.Y * 0.65f, tUnit.Z * 0.82f + gH.Z * inwardW).Normalized();
                            Vector3 blended = intent.Lerp(slide, slideBlend);
                            blended = blended.LengthSquared() > 1e-4f ? blended.Normalized() : slide;
                            float sSlide = SampleWaterSdfSplit(pos + blended * dNear, probeClear * 0.78f, false, -1f, false, out float tSl, out float bSl);
                            if (sSlide > 0.02f && tSl > ceilPad && bSl > 0.02f)
                            {
                                _cachedSteerDir[i] = blended;
                                return blended;
                            }
                            Vector3 slideIn = new Vector3(tUnit.X * 0.50f + gH.X * 0.88f, intent.Y * 0.45f, tUnit.Z * 0.50f + gH.Z * 0.88f).Normalized();
                            float sSlideIn = SampleWaterSdfSplit(pos + slideIn * (dNear * 0.78f), clear * 0.82f, false, -1f, false, out float tSi, out float bSi);
                            if (sSlideIn > 0.02f && tSi > ceilPad && bSi > 0.02f)
                            {
                                _cachedSteerDir[i] = slideIn;
                                return slideIn;
                            }
                        }
                    }
                }
                else if (sNear > 0.04f && tNear > ceilPad && bNear > 0.03f && sFar > 0.02f)
                {
                    _passCommitTimer[i] = 0f;
                    _cachedSteerDir[i] = intent;
                    return intent;
                }
            }
        }

        bool refreshContext = ((i + _frame) % steerMod == 0) || (st == StateExternalTakeover) || (_count <= 48 && urgentWall && (_usesCircuit[i] || _bodySpanM[i] >= 0.45f));
        if (!refreshContext)
            return _cachedSteerDir[i];

        EvaluateContextMaps(i, pos, fwd, goalDir, curSpeed, clear, false, horizWallSdf, horizWallGrad);
        // Steering-continuity hysteresis: favor current smoothed steer direction so tied left/right slots never ping-pong
        Vector3 prevSm = _smoothSteerDir[i];
        if (prevSm.LengthSquared() > 1e-4f)
        {
            for (int s = 0; s < SlotCount; s++)
            {
                float cDot = SlotDirs[s].Dot(prevSm);
                if (cDot > 0f)
                    _interest[s] += cDot * 0.24f;
            }
        }
        if (_avoidHintWeight[i] > 0.02f && _avoidHintDir[i].LengthSquared() > 1e-4f)
        {
            for (int s = 0; s < SlotCount; s++)
            {
                float hDot = SlotDirs[s].Dot(_avoidHintDir[i]);
                if (hDot > 0f)
                    _interest[s] += hDot * (_avoidHintWeight[i] * 1.25f);
            }
        }

        float fwdDanger = 0f;
        for (int s = 0; s < SlotCount; s++)
        {
            if (MathF.Abs(SlotDirs[s].Y) < 0.12f && SlotDirs[s].Dot(fwd) > 0.72f)
                fwdDanger = MathF.Max(fwdDanger, _bledDanger[s]);
        }

        Vector3 fwdRight = fwd.Cross(Vector3.Up);
        if (fwdRight.LengthSquared() > 1e-4f)
        {
            fwdRight = fwdRight.Normalized();
            if (fwdDanger < 0.12f)
                _passCommitTimer[i] = 0f;
            float sideBias = (fwdDanger <= 0.25f || _cachedAvoidUrgency[i] > 0.20f)
                ? 0f
                : (_passCommitTimer[i] > 0f ? 0.22f : 0.08f);
            if (sideBias > 0f)
            {
                for (int s = 0; s < SlotCount; s++)
                {
                    float sideDot = SlotDirs[s].Dot(fwdRight) * _passSide[i];
                    if (sideDot > 0f)
                        _interest[s] += sideDot * sideBias;
                }
            }
        }

        Vector3 rawSteerDir = Vector3.Zero;
        float bestNet = -1e6f;
        int bestSlot = 0;
        for (int s = 0; s < SlotCount; s++)
        {
            float net = _interest[s] - _bledDanger[s] * 1.35f;
            if (net > bestNet)
            {
                bestNet = net;
                bestSlot = s;
            }
        }
        // Smoothly attenuate opposite-side horizontal slots when forward path is blocked (ZERO binary cliff-flip)
        Vector2 bestH = new Vector2(SlotDirs[bestSlot].X, SlotDirs[bestSlot].Z);
        float oppKeep = (bestH.LengthSquared() > 0.08f) ? (1f - Math.Clamp((fwdDanger - 0.34f) / 0.30f, 0f, 1f)) : 1f;
        if (oppKeep < 0.999f) bestH = bestH.Normalized();
        for (int s = 0; s < SlotCount; s++)
        {
            float d = _bledDanger[s];
            if (d < 0.72f)
            {
                float sideMul = 1f;
                if (oppKeep < 0.999f)
                {
                    Vector2 sH = new Vector2(SlotDirs[s].X, SlotDirs[s].Z);
                    if (sH.LengthSquared() > 0.08f && sH.Normalized().Dot(bestH) < -0.10f)
                        sideMul = oppKeep;
                }
                rawSteerDir += SlotDirs[s] * (MathF.Max(0f, _interest[s] * (1f - d)) * sideMul);
            }
        }

        rawSteerDir = rawSteerDir.LengthSquared() < 1e-4f ? SlotDirs[bestSlot] : rawSteerDir.Normalized();

        if (!landingSand && st != StateHover && st != StateBenthicRest
            && fwdDanger < 0.14f && _cachedAvoidUrgency[i] < 0.18f && _bledDanger[bestSlot] < 0.16f)
        {
            float openProbe = MathF.Min(MathF.Max(clear * 1.8f, 0.45f), _tankSpan * 0.16f);
            if (SampleWaterSdfDistOnly(pos + goalDir * openProbe, clear, true) > 0.06f)
            {
                Vector3 direct = rawSteerDir.Lerp(goalDir, 0.85f);
                if (direct.LengthSquared() > 1e-4f)
                    rawSteerDir = direct.Normalized();
            }
        }

        if (!landingSand && _cachedAvoidUrgency[i] < 0.25f && MathF.Abs(goalDir.Y) > 0.03f)
        {
            bool surfacing = (st == StateSurfaceBreathe);
            float vMargin = surfacing ? MathF.Max(0.18f, clear * 0.68f) : MathF.Max(0.24f, SafeCeilingClearance(i) + 0.08f);
            bool canRise = goalDir.Y > 0f && (_waterline - pos.Y) > vMargin;
            bool canDive = goalDir.Y < 0f && (pos.Y - FloorY(pos.X, pos.Z)) > MathF.Max(0.24f, clear * 1.15f) + _ventralM[i];
            if (canRise || canDive)
            {
                Vector3 vProbe = surfacing
                    ? pos + new Vector3(rawSteerDir.X, 0f, rawSteerDir.Z) * MathF.Max(0.45f, clear * 1.4f)
                    : pos + new Vector3(rawSteerDir.X * 0.65f, MathF.Sign(goalDir.Y) * 0.42f, rawSteerDir.Z * 0.65f) * MathF.Max(0.45f, clear * 1.8f);
                if (SampleWaterSdfDistOnly(vProbe, clear, true) > 0.04f)
                {
                    rawSteerDir.Y = Math.Clamp(rawSteerDir.Y * 0.35f + goalDir.Y * 0.92f, -0.52f, 0.52f);
                    rawSteerDir = rawSteerDir.Normalized();
                }
            }
        }

        if (fwdDanger > 0.25f && fwdRight.LengthSquared() > 1e-4f && _passCommitTimer[i] <= 0f)
        {
            float chosenSide = rawSteerDir.Dot(fwdRight);
            if (MathF.Abs(chosenSide) > 0.22f)
            {
                _passSide[i] = chosenSide >= 0f ? 1f : -1f;
                _passCommitTimer[i] = RandRange(ref _rng[i], 1.2f, 2.0f);
            }
        }

        _cachedSteerDir[i] = rawSteerDir;
        return rawSteerDir;
    }

    private void IntegrateNonHolonomicKinematics(
        int i, float dt, Vector3 pos, Vector3 fwd, Vector3 goalDir, Vector3 rawSteerDir,
        float curSpeed, float targetSpeed, float curSdf, float clear, int st, bool landingSand, bool urgentWall, bool nearWall, Vector3 wallGrad)
    {
        bool colossal = _isColossal[i];
        ComputeEffectiveTurnRadii(i, out float rMin, out float rCruise);
        float wallProximity = 1f - Math.Clamp((curSdf - clear * 0.35f) / MathF.Max(0.45f, rCruise * 1.15f), 0f, 1f);
        float smoothWallProx = SmoothStep01(wallProximity);
        float avoidProximity = MathF.Max(smoothWallProx, MathF.Max(urgentWall ? 0.92f : 0f, Math.Clamp(_cachedAvoidUrgency[i] * 0.92f, 0f, 1f)));

        float filterRate = st == StateExternalTakeover ? 6.0f : (3.6f + 3.8f * avoidProximity);
        Vector3 smoothTarget = _smoothSteerDir[i].Lerp(rawSteerDir, Math.Clamp(dt * filterRate, 0f, 1f));
        smoothTarget = smoothTarget.LengthSquared() < 1e-5f ? fwd : smoothTarget.Normalized();
        _smoothSteerDir[i] = smoothTarget;

        float horizLen = MathF.Sqrt(smoothTarget.X * smoothTarget.X + smoothTarget.Z * smoothTarget.Z);
        float targetYaw = horizLen > 1e-4f ? MathF.Atan2(-smoothTarget.Z, smoothTarget.X) : _yaw[i];
        float rawTargetPitch = MathF.Atan2(smoothTarget.Y, MathF.Max(1e-4f, horizLen));

        if (landingSand && curSdf >= clear * 0.95f)
            rawTargetPitch = MathF.Min(rawTargetPitch, MathF.Asin(Math.Clamp(goalDir.Y, -0.31f, 0.05f)));
        else if (landingSand)
            rawTargetPitch = MathF.Max(rawTargetPitch, -0.02f);

        if (st == StateHover && MathF.Abs(_hoverPitchTarget[i]) > 1e-3f)
            rawTargetPitch = _hoverPitchTarget[i];

        float maxPitch = (st == StateSurfaceBreathe || st == StateExternalTakeover)
            ? (colossal ? 0.24f : MathF.Max(_maxPitchRad[i] * 1.45f, 0.36f))
            : (st == StateHover && MathF.Abs(_hoverPitchTarget[i]) > _maxPitchRad[i]
                ? MathF.Abs(_hoverPitchTarget[i]) + 0.05f
                : (landingSand ? MathF.Max(_maxPitchRad[i], 0.32f) : _maxPitchRad[i]));
        float targetPitch = Math.Clamp(rawTargetPitch, -maxPitch, maxPitch);

        // 3-tier near-surface pitch-down guard: prevent steep nose-down dives near waterline from lifting the tail out
        if (st != StateSurfaceBreathe && (_waterline - pos.Y) < _dorsalM[i] + _tailM[i] * 0.28f + 0.14f)
        {
            float baseCeil = _surfaceTier[i] == SurfaceTierFinSkim ? (_dorsalM[i] * 0.72f + 0.06f) : (_dorsalM[i] + 0.06f);
            float topGap = MathF.Max(0f, _waterline - pos.Y - baseCeil);
            float maxSafeDive = MathF.Min(maxPitch, MathF.Max(0.05f, topGap / MathF.Max(0.35f, _tailM[i] * 0.85f)));
            targetPitch = Math.Clamp(targetPitch, -maxSafeDive, 0.015f);
        }

        float yawErr = targetYaw - _yaw[i];
        while (yawErr > MathF.PI) yawErr -= MathF.Tau;
        while (yawErr < -MathF.PI) yawErr += MathF.Tau;

        // Anti-wall-turn-through law: prevents a fish swimming ALONG a wall from making a U-turn through glass
        if (nearWall && MathF.Abs(yawErr) > 1.15f)
        {
            float wLen = MathF.Sqrt(wallGrad.X * wallGrad.X + wallGrad.Z * wallGrad.Z);
            if (wLen > 0.25f)
            {
                float nx = wallGrad.X / wLen;
                float nz = wallGrad.Z / wLen;
                float ccwAway = (-MathF.Sin(_yaw[i])) * nx + (-MathF.Cos(_yaw[i])) * nz;
                float fwdIntoWall = MathF.Cos(_yaw[i]) * nx + (-MathF.Sin(_yaw[i])) * nz;
                if (fwdIntoWall < -0.05f && MathF.Abs(ccwAway) > 0.34f && yawErr * ccwAway < 0f)
                    yawErr += ccwAway > 0f ? MathF.Tau : -MathF.Tau;
            }
        }
        if (_unwedgeTimer[i] > 0f && MathF.Abs(yawErr) > 1.75f && yawErr * _unwedgeTurnSign[i] < 0f)
            yawErr += _unwedgeTurnSign[i] > 0f ? MathF.Tau : -MathF.Tau;
        if (MathF.Abs(yawErr) > 2.95f && MathF.Abs(yawErr) <= MathF.PI + 0.01f)
            yawErr = MathF.PI * (_unwedgeTimer[i] > 0f ? _unwedgeTurnSign[i] : _passSide[i]);

        // Non-holonomic real-fish turning law bounded by physical turn radius (zero turret pivots).
        // If a colossal giant is ever pushed inside its own rMin wall buffer (e.g. spawn heading into wall or giant-vs-giant pass),
        // smoothly tighten emergency turn radius to fit remaining wall clearance (still >= 0.58 * rMin, never pivoting in place!).
        float turnBlend = SmoothStep01(avoidProximity);
        float effTurnRadius = st == StateExternalTakeover ? rMin : (rCruise + (rMin - rCruise) * turnBlend);
        if (colossal && nearWall && curSdf < rMin + clear * 0.5f)
        {
            float emergencyR = MathF.Max(MathF.Max(clear * 1.35f, rMin * 0.58f), curSdf * 0.72f);
            effTurnRadius = MathF.Min(effTurnRadius, emergencyR);
        }

        float turnSlow = _canPectoralPivot[i]
            ? Math.Clamp(1.08f - (MathF.Abs(yawErr) / MathF.PI) * 0.62f, 0.54f, 1.08f)
            : Math.Clamp(1.06f - (MathF.Abs(yawErr) / MathF.PI) * (colossal ? 0.36f : 0.28f), colossal ? 0.68f : 0.76f, 1.06f);
        if (_cachedAvoidUrgency[i] > 0.25f && _state[i] != StateBenthicRest)
            turnSlow *= (1.0f - 0.16f * MathF.Min(1.0f, _cachedAvoidUrgency[i]));
        if (_cachedFollowBrake[i] > 0.01f && _state[i] != StateBenthicRest)
            turnSlow *= (1.0f - _cachedFollowBrake[i]);
        if (nearWall && wallGrad.LengthSquared() > 0.15f)
        {
            float intoWall = -(fwd.X * wallGrad.X + fwd.Z * wallGrad.Z);
            if (intoWall > 0.14f)
                turnSlow *= (1.0f - Math.Clamp((intoWall - 0.14f) * 0.55f, 0f, 0.42f));
        }
        targetSpeed *= turnSlow;
        if (_isObligateRam[i])
            targetSpeed = MathF.Max(targetSpeed, _speedMin[i]);

        bool accelerating = targetSpeed > curSpeed;
        float accelRate = st == StateExternalTakeover
            ? (accelerating ? 6.2f : 2.6f)
            : ((st == StateHover || st == StateBenthicRest) ? 2.4f : (accelerating ? 4.4f : 1.55f));

        float newSpeed = curSpeed + (targetSpeed - curSpeed) * Math.Clamp(dt * accelRate, 0f, 1f);
        if (st == StateBenthicRest && targetSpeed <= 0.001f && newSpeed < 0.02f)
            newSpeed = 0f;

        float turnSpeed = _canPectoralPivot[i] ? MathF.Max(newSpeed, 0.14f) : MathF.Min(curSpeed, newSpeed);
        float kinematicMaxYaw = turnSpeed / MathF.Max(0.10f, effTurnRadius);
        float spineMaxYaw = (st == StateExternalTakeover ? 0.90f : (0.64f + 0.28f * avoidProximity)) / MathF.Max(0.35f, _bodyDelayS[i]);
        float maxYawRate = MathF.Min(kinematicMaxYaw, spineMaxYaw);
        if (_canPectoralPivot[i])
            maxYawRate = MathF.Min(maxYawRate, 1.8f);

        float yawGain = colossal ? (1.15f + 1.25f * avoidProximity) : (1.30f + 1.35f * avoidProximity);
        float desiredYawRate = Math.Clamp(yawErr * yawGain, -maxYawRate, maxYawRate);
        float yawAccel = colossal ? (1.55f + 2.45f * avoidProximity) : (2.20f + 3.00f * avoidProximity);
        float rawDeltaYr = (desiredYawRate - _yawRate[i]) * Math.Clamp(dt * yawAccel, 0f, 1f);
        float maxAngularAccel = colossal ? 1.8f : (_lengthM[i] >= 1.2f ? 2.8f : 3.8f);
        float maxDeltaYr = maxAngularAccel * dt;
        _yawRate[i] += Math.Clamp(rawDeltaYr, -maxDeltaYr, maxDeltaYr);
        _yawRate[i] = Math.Clamp(_yawRate[i], -maxYawRate * 1.05f, maxYawRate * 1.05f);
        _yaw[i] += _yawRate[i] * dt;
        while (_yaw[i] > MathF.PI) _yaw[i] -= MathF.Tau;
        while (_yaw[i] < -MathF.PI) _yaw[i] += MathF.Tau;

        float pitchErr = targetPitch - _pitch[i];
        float maxPitchRate = colossal ? 0.18f : ((st == StateSurfaceBreathe || urgentWall) ? 0.72f : 0.42f);
        float desiredPitchRate = Math.Clamp(pitchErr * (colossal ? 0.90f : 1.35f), -maxPitchRate, maxPitchRate);
        _pitchRate[i] += (desiredPitchRate - _pitchRate[i]) * Math.Clamp(dt * (colossal ? 1.5f : 2.8f), 0f, 1f);
        _pitch[i] = Math.Clamp(_pitch[i] + _pitchRate[i] * dt, -maxPitch, maxPitch);

        float cosP = MathF.Cos(_pitch[i]);
        Vector3 newFwd = new Vector3(MathF.Cos(_yaw[i]) * cosP, MathF.Sin(_pitch[i]), -MathF.Sin(_yaw[i]) * cosP).Normalized();

        _forward[i] = newFwd;
        _speed[i] = newSpeed;
        _vel[i] = newFwd * newSpeed;
        _pos[i] = pos + _vel[i] * dt;

        float speedNorm = newSpeed / MathF.Max(0.15f, _speedCruise[i]);
        float targetBank = (st == StateHover || st == StateBenthicRest)
            ? 0f
            : Math.Clamp(-_yawRate[i] * 0.28f * MathF.Min(1.35f, speedNorm), -_maxBankRad[i], _maxBankRad[i]);
        _bankRoll[i] += (targetBank - _bankRoll[i]) * Math.Clamp(dt * 4.2f, 0f, 1f);
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private void EvaluateContextMaps(int i, Vector3 pos, Vector3 fwd, Vector3 goalDir, float curSpeed, float clear, bool readOnly = false, float horizWallSdf = float.NaN, Vector2 horizWallGrad = default)
    {
        if (float.IsNaN(horizWallSdf))
            horizWallSdf = SampleContourSdfFast2D(new Vector2(pos.X, pos.Z), out horizWallGrad) - clear;
        float len = _lengthM[i];
        float rMinLocal = MathF.Min(_turnRadiusMin[i], _tankSpan * 0.18f);
        float rLook = MathF.Min(_turnRadiusCruise[i], _tankSpan * 0.26f);
        float noseExtra = MathF.Max(0f, _noseM[i] - clear * 0.40f);
        float turnAdvance = rMinLocal + noseExtra;
        float rawProbeFar = MathF.Max(_raycastDist[i], MathF.Max(clear * 2.4f, MathF.Max(curSpeed * 1.35f + len * 0.72f, MathF.Max(rLook * 1.15f, turnAdvance * 1.35f)))) + noseExtra * 0.35f;
        float giantCap = len >= 5.0f ? MathF.Min(_tankSpan * 0.27f, rMinLocal * 1.45f + clear * 1.05f) : _tankSpan * 0.36f;
        float probeFar = MathF.Min(rawProbeFar, MathF.Max(clear * 2.6f, giantCap));
        float probeNear = MathF.Max(clear * 1.25f, MathF.Min(probeFar * 0.56f, MathF.Max(curSpeed * 0.65f + len * 0.38f, turnAdvance * 0.78f)));

        CullNearProps(pos, probeFar + clear * 2.2f);
        EvaluateObstacleContextSlots(i, pos, fwd, goalDir, clear, rLook, probeNear, probeFar, horizWallSdf, horizWallGrad);

        if (_threatCount > 0)
            EvaluateThreatAndYieldSpheres(i, pos, fwd, len, readOnly);

        BleedSlotDanger();
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void CullNearProps(Vector3 pos, float propCullMargin)
    {
        _nearPropCount = 0;
        for (int k = 0; k < _props.Length; k++)
        {
            float maxR = _props[k].BoundingRadius + propCullMargin;
            if (pos.DistanceSquaredTo(_props[k].Center) <= maxR * maxR && _nearPropCount < _nearProps.Length)
                _nearProps[_nearPropCount++] = k;
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void EvaluateObstacleContextSlots(int i, Vector3 pos, Vector3 fwd, Vector3 goalDir, float clear, float rLook, float probeNear, float probeFar, float horizWallSdf, Vector2 hWallG)
    {
        bool landingOnSand = (_state[i] == StateBenthicRest && _restSubPhase[i] == RestApproach);
        float floorClear = BenthicFloorClearance(i);
        float hereSdf = SampleWaterSdfInternal(pos, clear, false, out Vector3 hereGrad, true, false, floorClear, landingOnSand);
        float vClearHere = MathF.Min(clear * 0.65f, MathF.Max(0.04f, (_waterline - _baseFloorY) * 0.20f));
        float vTopClearHere = MathF.Max(vClearHere, SafeCeilingClearance(i));
        float hereTopSdf = (_waterline - pos.Y) - vTopClearHere;
        float hereBotSdf = landingOnSand ? float.MaxValue : ((pos.Y - FloorY(pos.X, pos.Z)) - (floorClear >= 0f ? floorClear : vClearHere));
        float hereObsSdf = MathF.Abs(hereGrad.Y) > 0.85f
            ? SampleWaterSdfSplit(pos, clear, true, floorClear, true, out _, out _)
            : hereSdf;
        float softHereSdf = hereSdf;
        Vector3 softGradSafe = hereGrad;
        if (_nearPropCount > 0)
            softHereSdf = SampleWaterSdfInternal(pos, clear * 0.5f, true, out softGradSafe, true, false, floorClear, landingOnSand);
        float waterCol = MathF.Max(0.4f, _waterline - _baseFloorY);
        float vNearThresh = MathF.Min(clear * 0.90f, waterCol * 0.22f);
        float vFarThresh = MathF.Min(clear * 0.68f, waterCol * 0.16f);
        float invVNear = 1f / MathF.Max(0.05f, vNearThresh);
        float invVFar = 1f / MathF.Max(0.05f, vFarThresh);
        bool openObsWater = hereObsSdf > probeFar + clear * 0.6f;
        bool openVertWater = MathF.Min(hereTopSdf, hereBotSdf) > probeFar * 0.42f + vNearThresh;

        Vector3 sepVec = _smoothSeparation[i];
        float sepLen = sepVec.Length();
        Vector3 sepDir = sepLen > 1e-4f ? sepVec * (1f / sepLen) : Vector3.Zero;
        bool isLargeFish = _lengthM[i] >= 0.65f;
        float sepInterScale = sepLen > 1e-4f ? (isLargeFish ? MathF.Min(1.95f, sepLen * 1.45f) : MathF.Min(1.30f, sepLen * 1.10f)) : 0f;
        Vector3 blkVec = _cachedBlockDir[i];
        if (landingOnSand) blkVec.Y = 0f;
        float blkLen = blkVec.Length();
        Vector3 blkDir = blkLen > 0.08f ? blkVec * (1f / blkLen) : Vector3.Zero;
        float blkScale = blkLen > 0.08f ? MathF.Min(isLargeFish ? 1.85f : 1.55f, _cachedAvoidUrgency[i] * (isLargeFish ? 2.15f : 1.80f)) * (1f / 0.95f) : 0f;
        float avoidGoalFade = (blkScale > 0f && (isLargeFish || _cachedAvoidUrgency[i] > 0.45f)) ? (1f - 0.55f * Math.Clamp(_cachedAvoidUrgency[i], 0f, 1f)) : 1f;
        float bodyWallCtx = BodyWallBuffer(i, clear);
        float wallExtraCtx = MathF.Max(0f, bodyWallCtx - clear);
        float turnMargin = MathF.Min(_turnRadiusMin[i], _tankSpan * 0.18f) + MathF.Max(0f, _noseM[i] - clear * 0.40f) + wallExtraCtx * 0.65f;
        float wallInterBand = MathF.Max(clear * 1.6f + wallExtraCtx, MathF.Min(turnMargin * 1.10f, _tankSpan * 0.28f));
        float wallDangBand = MathF.Max(clear * 1.15f + wallExtraCtx * 0.85f, MathF.Min(turnMargin * 0.90f, _tankSpan * 0.24f));
        float adjHorizWallSdf = horizWallSdf - wallExtraCtx;
        Vector3 wallAwayDir = (hWallG.LengthSquared() > 1e-4f && adjHorizWallSdf < hereObsSdf + 0.5f && adjHorizWallSdf < wallInterBand)
            ? new Vector3(hWallG.X, 0f, hWallG.Y)
            : (MathF.Abs(hereGrad.Y) < 0.85f ? hereGrad : new Vector3(hWallG.X, 0f, hWallG.Y));
        float wallBandSdf = MathF.Min(hereObsSdf, adjHorizWallSdf);
        float intoWallGain = wallAwayDir.LengthSquared() > 1e-4f
            ? (wallBandSdf < clear * 0.35f ? 1.0f : Math.Clamp(0.45f - fwd.Dot(wallAwayDir), 0f, 1.0f))
            : 0f;
        float hereWallInter = (wallBandSdf < wallInterBand && intoWallGain > 0.01f)
            ? (1.35f * intoWallGain * (1f - Math.Clamp(wallBandSdf / MathF.Max(0.05f, wallInterBand), 0f, 1f)))
            : 0f;
        float hereWallDang = (wallBandSdf < wallDangBand && wallAwayDir.LengthSquared() > 1e-4f)
            ? (1.20f - Math.Clamp(wallBandSdf / MathF.Max(0.05f, wallDangBand), 0f, 1f))
            : 0f;
        float nearThresh = MathF.Max(clear * 1.15f, MathF.Max(rLook * 0.40f, MathF.Min(turnMargin * 0.75f, _tankSpan * 0.20f)));
        float invNearThresh = 1f / MathF.Max(0.05f, nearThresh);
        float farThresh = MathF.Max(clear * 0.75f, MathF.Max(rLook * 0.26f, MathF.Min(turnMargin * 0.50f, _tankSpan * 0.14f)));
        float invFarThresh = 1f / MathF.Max(0.05f, farThresh);
        bool hasSoftPush = softHereSdf < 0.15f && softHereSdf < hereSdf - 0.02f;

        for (int s = 0; s < SlotCount; s++)
        {
            Vector3 d = SlotDirs[s];
            float gDot = d.Dot(goalDir);
            float fDot = d.Dot(fwd);
            float inter = (MathF.Max(0f, gDot * (landingOnSand ? 0.85f : 0.58f) + 0.24f) + MathF.Max(0f, fDot) * (landingOnSand ? 0.28f : 0.52f)) * avoidGoalFade;
            if (hereWallInter > 0f)
                inter += MathF.Max(0f, d.Dot(wallAwayDir)) * hereWallInter;
            if (sepInterScale > 0f)
                inter += MathF.Max(0f, d.Dot(sepDir)) * sepInterScale;
            _interest[s] = inter;

            float dang = 0f;
            float vDang = 0f;
            if (!openObsWater || !openVertWater)
            {
                if (fDot > -0.30f || hereWallInter > 0f)
                {
                    float obs1 = SampleWaterSdfSplit(pos + d * probeNear, clear, true, floorClear, landingOnSand, out float top1, out float bot1);
                    if (wallExtraCtx > 0.04f)
                    {
                        float w1 = SampleContourSdfFastDist2D(new Vector2(pos.X + d.X * probeNear, pos.Z + d.Z * probeNear)) - bodyWallCtx;
                        if (w1 < obs1) obs1 = w1;
                    }
                    if (obs1 < nearThresh)
                        dang = MathF.Max(dang, Math.Clamp(1f - obs1 * invNearThresh, 0f, 1.3f));
                    if (d.Y > 0.08f && top1 < vNearThresh)
                        vDang = MathF.Max(vDang, Math.Clamp(1f - top1 * invVNear, 0f, 1.3f));
                    else if (d.Y < -0.08f && bot1 < vNearThresh)
                        vDang = MathF.Max(vDang, Math.Clamp(1f - bot1 * invVNear, 0f, 1.3f));

                    if (dang < 0.95f && fDot > 0.05f)
                    {
                        float obs2 = SampleWaterSdfSplit(pos + d * probeFar, clear, true, floorClear, landingOnSand, out float top2, out float bot2);
                        if (wallExtraCtx > 0.04f)
                        {
                            float w2 = SampleContourSdfFastDist2D(new Vector2(pos.X + d.X * probeFar, pos.Z + d.Z * probeFar)) - bodyWallCtx;
                            if (w2 < obs2) obs2 = w2;
                        }
                        if (obs2 < farThresh)
                            dang = MathF.Max(dang, 1.05f * Math.Clamp(1f - obs2 * invFarThresh, 0f, 1.1f));
                        if (d.Y > 0.08f && top2 < vFarThresh)
                            vDang = MathF.Max(vDang, 1.02f * Math.Clamp(1f - top2 * invVFar, 0f, 1.1f));
                        else if (d.Y < -0.08f && bot2 < vFarThresh)
                            vDang = MathF.Max(vDang, 1.02f * Math.Clamp(1f - bot2 * invVFar, 0f, 1.1f));
                    }
                }
                if (hereWallDang > 0f)
                    dang = MathF.Max(dang, MathF.Max(0f, -d.Dot(wallAwayDir)) * hereWallDang);
                if (hereTopSdf < vNearThresh && d.Y > 0.08f)
                    vDang = MathF.Max(vDang, (1.15f - Math.Clamp(hereTopSdf * invVNear, 0f, 1f)) * (d.Y * 2.2f));
                if (!landingOnSand && hereBotSdf < vNearThresh && d.Y < -0.08f)
                    vDang = MathF.Max(vDang, (1.15f - Math.Clamp(hereBotSdf * invVNear, 0f, 1f)) * (-d.Y * 2.2f));
            }

            if (hasSoftPush)
                dang = MathF.Max(dang, MathF.Max(0f, -d.Dot(softGradSafe)) * 0.35f);

            if (blkScale > 0f)
            {
                float bDot = d.Dot(blkDir);
                if (bDot > 0.05f)
                    dang = MathF.Max(dang, (bDot - 0.05f) * blkScale);
            }

            _danger[s] = dang;
            _vertDanger[s] = vDang;
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void EvaluateThreatAndYieldSpheres(int i, Vector3 pos, Vector3 fwd, float len, bool readOnly)
    {
        int myGroup = _groupIndex[i];
        int myTrophic = _trophic[i];
        for (int tIdx = 0; tIdx < _threatCount; tIdx++)
        {
            int j = _threatIndices[tIdx];
            if (!TryEvaluateThreatOrYield(i, j, myGroup, myTrophic, pos, fwd, len, out Vector3 awayDir, out float urgency, out bool isPredThreat))
                continue;

            if (isPredThreat && !readOnly)
                TriggerPredatorFearResponse(i, myGroup, awayDir, urgency);
            if (!readOnly && urgency > 0.22f)
                _cachedAvoidUrgency[i] = MathF.Max(_cachedAvoidUrgency[i], urgency * (isPredThreat ? 1.0f : 0.88f));

            ApplyDirectionalSlotRepulsion(awayDir, urgency, isPredThreat ? 1.30f : 0.92f, isPredThreat ? 0.95f : 0.68f);
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void ApplyDirectionalSlotRepulsion(Vector3 awayDir, float urgency, float dangerGain, float interestGain)
    {
        for (int s = 0; s < SlotCount; s++)
        {
            float dot = SlotDirs[s].Dot(awayDir);
            if (dot < 0f)
                _danger[s] = MathF.Max(_danger[s], (-dot) * (dangerGain * urgency));
            else
                _interest[s] += dot * (interestGain * urgency);
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void BleedSlotDanger()
    {
        for (int s = 0; s < SlotCount; s++)
        {
            float peak = _danger[s];
            int[] nbrs = SlotNeighbors[s];
            float[] wts = SlotNeighborWeights[s];
            for (int k = 0; k < nbrs.Length; k++)
                peak = MathF.Max(peak, _danger[nbrs[k]] * wts[k]);
            _bledDanger[s] = MathF.Max(peak, _vertDanger[s]);
        }
    }
}
