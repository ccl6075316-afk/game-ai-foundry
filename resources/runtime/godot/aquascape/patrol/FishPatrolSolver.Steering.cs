using Godot;
using System;
using System.Runtime.CompilerServices;

/// <summary>
/// Spatial-hash neighbor perception (Boids + threat/yield spheres), 24-slot 3D Context Steering,
/// behavioral goal synthesis, hydrodynamic gait cadence, and non-holonomic kinematic integration.
/// </summary>
public partial class FishPatrolSolver
{
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float ComputeTtcUrgency(
        Vector3 sepVec, float sepDistSq, Vector3 relVel,
        float personalBand, float maxTtc, float clearMult,
        float tightFloor, float ttcFloor, out bool isTight)
    {
        isTight = sepDistSq < personalBand * personalBand;
        if (isTight)
        {
            float d = MathF.Sqrt(sepDistSq);
            return Math.Clamp((personalBand - d) / MathF.Max(0.1f, personalBand), tightFloor, 1.0f);
        }

        float relSpeedSq = relVel.LengthSquared();
        float closing = -sepVec.Dot(relVel);
        if (closing > 0.02f && relSpeedSq > 1e-4f)
        {
            float ttc = closing / relSpeedSq;
            if (ttc > 0f && ttc < maxTtc)
            {
                Vector3 missVec = sepVec + relVel * ttc;
                float clearBand = personalBand * clearMult;
                float missSq = missVec.LengthSquared();
                if (missSq < clearBand * clearBand)
                {
                    float tf = 1f - (ttc / maxTtc);
                    float mf = 1f - MathF.Sqrt(missSq) / clearBand;
                    return Math.Clamp(tf * (0.45f + 0.55f * mf), ttcFloor, 0.95f);
                }
            }
        }
        return 0f;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private Vector3 ComputeLateralPassDir(int i, int j, Vector3 fwd, Vector3 away, bool verticalSplit)
    {
        float rx = -fwd.Z, rz = fwd.X;
        float rLenSq = rx * rx + rz * rz;
        Vector3 right = rLenSq > 1e-4f ? new Vector3(rx, 0f, rz) * (1f / MathF.Sqrt(rLenSq)) : Vector3.Right;

        // Deterministic Maritime Starboard Rule for oncoming / narrow-angle encounters:
        // Two head-on fish BOTH prefer their own starboard (+right), guaranteeing opposite lanes with ZERO mirroring deadlock!
        float aheadDot = (-away).Dot(fwd);
        bool headOnish = aheadDot > 0.25f && fwd.Dot(_forward[j]) < 0.35f;
        float rightDot = away.Dot(right);

        Vector3 lateral;
        if (headOnish && rightDot > -0.45f)
        {
            lateral = new Vector3(right.X + away.X * 0.22f, 0f, right.Z + away.Z * 0.22f);
            if (lateral.LengthSquared() < 1e-4f) lateral = right;
        }
        else
        {
            lateral = away - fwd * away.Dot(fwd);
            if (lateral.LengthSquared() < 0.08f) lateral = right;
        }

        if (_state[i] == StateBenthicRest)
        {
            // Keep benthic approach glides horizontal so neighbors never abort landing upward
            lateral.Y = 0f;
            return lateral.LengthSquared() > 1e-4f ? lateral.Normalized() : right;
        }
        lateral = lateral.Normalized();
        if (_state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled)
        {
            lateral.Y = MathF.Max(lateral.Y, 0.28f);
            return lateral.Normalized();
        }
        if (verticalSplit)
        {
            // Natural 3D ocean over/under pass: higher fish glides slightly over, lower fish slightly under (respecting water column limits)
            float colH = _waterline - _baseFloorY;
            if (colH > MathF.Max(_lengthM[i], _lengthM[j]) * 0.45f)
            {
                float dy = _pos[i].Y - _pos[j].Y;
                float vSign = MathF.Abs(dy) > 0.18f ? (dy > 0f ? 1f : -1f) : (i < j ? 1f : -1f);
                float cMargin = MathF.Max(0.08f, _collisionRadius[i] * 1.15f);
                float topRoom = _waterline - _pos[i].Y - cMargin;
                float botRoom = _pos[i].Y - _baseFloorY - (_ventralM[i] + cMargin);
                if (vSign > 0f && topRoom < 0.25f) vSign = botRoom > 0.45f ? -1f : 0f;
                else if (vSign < 0f && botRoom < 0.25f) vSign = topRoom > 0.45f ? 1f : 0f;
                float vMag = headOnish ? 0.36f : 0.22f;
                lateral.Y = Math.Clamp(lateral.Y * 0.45f + vSign * vMag, -0.44f, 0.44f);
                return lateral.Normalized();
            }
        }
        return lateral;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private void QueryNeighbors(int i, float jitter, float invCell)
    {
        Vector3 p = _pos[i];
        Vector3 bc = GetBodyCenter(i);
        Vector3 vi = _vel[i];
        Vector3 fwd = _forward[i];
        GetBodySegment(i, out Vector3 noseI, out Vector3 tailI);
        int hx = (int)MathF.Floor((bc.X + jitter) * invCell);
        int hy = (int)MathF.Floor((bc.Y + jitter) * invCell);
        int hz = (int)MathF.Floor((bc.Z + jitter) * invCell);

        float perception = _visionRadius[i];
        float perceptionSq = perception * perception;
        float fovCos = _fovCos[i];
        int myGroup = _groupIndex[i];

        Vector3 alignSum = Vector3.Zero;
        Vector3 cohSum = Vector3.Zero;
        Vector3 sepSum = Vector3.Zero;
        Vector3 blockSum = Vector3.Zero;
        float peakUrg = 0f;
        int groupNeighbors = 0;
        int candidates = 0;
        int used = 0;

        for (int dz = -1; dz <= 1 && candidates < MaxNeighborCandidates; dz++)
        {
            for (int dy = -1; dy <= 1 && candidates < MaxNeighborCandidates; dy++)
            {
                for (int dx = -1; dx <= 1 && candidates < MaxNeighborCandidates; dx++)
                {
                    int entry = _hashHeads[HashKey(hx + dx, hy + dy, hz + dz)];
                    while (entry != 0 && candidates < MaxNeighborCandidates && used < MaxNeighborsUsed)
                    {
                        int j = entry - 1;
                        entry = _hashNext[j];
                        if (j == i) continue;
                        candidates++;

                        Vector3 diff = bc - GetBodyCenter(j);
                        float d2 = diff.LengthSquared();
                        if (d2 > perceptionSq || d2 < 1e-8f) continue;

                        bool sameGroup = (myGroup >= 0 && _groupIndex[j] == myGroup);
                        float pairPersonal = (_avoidRadius[i] + _avoidRadius[j]) * (sameGroup ? 0.92f : 1.12f);
                        if (sameGroup && myGroup >= 0 && _groups[myGroup].ScaredTimer > 0f)
                            pairPersonal *= 0.76f;

                        // Use true head-to-tail 3D segment separation when close enough for bodies/tails to interact
                        Vector3 sepDiff = diff;
                        float sepD2 = d2;
                        float lenSum = _lengthM[i] + _lengthM[j];
                        if (lenSum >= 0.65f)
                        {
                            float segGate = 0.48f * lenSum + pairPersonal;
                            if (d2 < segGate * segGate)
                            {
                                GetBodySegment(j, out Vector3 noseJ, out Vector3 tailJ);
                                ClosestSegmentSegment(noseI, tailI, noseJ, tailJ, out Vector3 cI, out Vector3 cJ);
                                sepDiff = cI - cJ;
                                sepD2 = sepDiff.LengthSquared();
                            }
                        }

                        float yieldW = sameGroup ? 1.0f : RightOfWayYieldWeight(i, j);
                        if (sameGroup && myGroup >= 0)
                        {
                            var grp = _groups[myGroup];
                            SchoolModeWeights sw = grp.ScaredTimer > 0f ? grp.Weights.Scared : grp.Weights.Default;
                            yieldW = Math.Clamp(sw.SepW, 0.55f, 1.85f);
                        }
                        if (yieldW > 0.01f)
                        {
                            float urgency = ComputeTtcUrgency(sepDiff, sepD2, vi - _vel[j], pairPersonal, 1.45f, 1.20f, 0.28f, 0.16f, out bool tight);
                            if (urgency > 0f)
                            {
                                Vector3 away = sepD2 > 1e-6f ? sepDiff / MathF.Sqrt(sepD2) : (diff / MathF.Sqrt(d2));
                                float aheadDot = (-away).Dot(fwd);
                                if (aheadDot > -0.25f || tight)
                                {
                                    Vector3 lateral = ComputeLateralPassDir(i, j, fwd, away, verticalSplit: true);
                                    sepSum += lateral * (urgency * yieldW * (tight ? 1.25f : 0.70f));
                                    if (!sameGroup && yieldW >= 0.45f && tight && aheadDot > 0.25f)
                                    {
                                        blockSum += (-away) * (urgency * yieldW * 1.15f);
                                        peakUrg = MathF.Max(peakUrg, urgency * yieldW);
                                    }
                                    used++;
                                }
                            }
                        }

                        if (sameGroup)
                        {
                            Vector3 headDiff = p - _pos[j];
                            float hd2 = headDiff.LengthSquared();
                            if (hd2 > 1e-8f && (-headDiff / MathF.Sqrt(hd2)).Dot(fwd) >= fovCos)
                            {
                                alignSum += _forward[j];
                                cohSum += _pos[j];
                                groupNeighbors++;
                                used++;
                            }
                        }
                    }
                }
            }
        }

        if (_largeFishCount > 0 && (_lengthM[i] >= LargeFishThresholdM || _largeFishCount <= 24))
            AccumulateLargeFishPassing(i, bc, noseI, tailI, vi, fwd, perception, ref sepSum, ref blockSum, ref peakUrg);

        if (groupNeighbors > 0)
        {
            _cachedAlign[i] = (alignSum / groupNeighbors).Normalized();
            _cachedCohesion[i] = (cohSum / groupNeighbors) - p;
        }
        else
        {
            _cachedAlign[i] = Vector3.Zero;
            _cachedCohesion[i] = Vector3.Zero;
        }
        _cachedSeparation[i] = sepSum;
        _cachedBlockDir[i] = blockSum;
        _cachedAvoidUrgency[i] = peakUrg;
        _cachedNeighborCount[i] = groupNeighbors;
    }

    /// <summary>
    /// Universal mass/size right-of-way hierarchy (zero per-species hardcoding):
    /// Giants hold their majestic course and NEVER swerve for much smaller fish (ratio <= 0.42 => 0 yield);
    /// smaller agile fish proactively yield with boosted clearance (ratio >= 1.35 => 1.35x);
    /// comparable-size peers share maritime starboard right-of-way (1.0x).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float RightOfWayYieldWeight(int i, int j)
    {
        // Resting benthic fish always hold ground; swimming fish always yield around them
        if (_state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled)
            return 1.0f;
        float ratio = _lengthM[j] / MathF.Max(0.05f, _lengthM[i]);
        if (ratio <= 0.42f) return 0.0f;
        if (ratio < 0.78f) return (ratio - 0.42f) / 0.36f;
        if (ratio >= 1.35f) return 1.35f;
        return 1.0f;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void AccumulateLargeFishPassing(
        int i, Vector3 bc, Vector3 noseI, Vector3 tailI, Vector3 vi, Vector3 fwd, float perception,
        ref Vector3 sepSum, ref Vector3 blockSum, ref float peakUrg)
    {
        int maxChecks = _count > 48 ? 8 : 16;
        int largeChecks = 0;
        for (int lk = 0; lk < _largeFishCount && largeChecks < maxChecks; lk++)
        {
            int j = _largeFishIndices[lk];
            if (j == i) continue;
            float yieldW = RightOfWayYieldWeight(i, j);
            if (yieldW <= 0.01f) continue;

            Vector3 diff = bc - GetBodyCenter(j);
            float d2 = diff.LengthSquared();
            float lenSum = _lengthM[i] + _lengthM[j];
            float quickR = _count > 48
                ? MathF.Min(perception, 0.55f * lenSum + (_avoidRadius[i] + _avoidRadius[j]) * 1.15f + 1.85f)
                : MathF.Max(perception, lenSum * 1.45f + 4.0f);
            if (d2 > quickR * quickR || d2 < 1e-8f) continue;
            largeChecks++;

            GetBodySegment(j, out Vector3 noseJ, out Vector3 tailJ);
            ClosestSegmentSegment(noseI, tailI, noseJ, tailJ, out Vector3 cI, out Vector3 cJ);
            Vector3 segDiff = cI - cJ;
            float segD2 = segDiff.LengthSquared();
            float bodyBand = (_collisionRadius[i] + _collisionRadius[j]) * 1.25f + (_avoidRadius[i] + _avoidRadius[j]) * 1.10f;
            if (yieldW > 1.05f) bodyBand *= 1.18f;
            float maxTtc = Math.Clamp(2.6f + lenSum * 0.38f, 2.6f, 14.0f);

            float urgency = ComputeTtcUrgency(segDiff, segD2, vi - _vel[j], bodyBand, maxTtc, 1.60f, 0.42f, 0.25f, out bool tight);
            if (urgency > 0.05f)
            {
                Vector3 away = segD2 > 1e-6f ? segDiff / MathF.Sqrt(segD2) : (diff / MathF.Sqrt(d2));
                Vector3 lateral = ComputeLateralPassDir(i, j, fwd, away, verticalSplit: true);
                sepSum += lateral * (urgency * yieldW * (tight ? 2.05f : 1.35f));
                bool skipBlock = (_state[i] == StateBenthicRest && (_state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled));
                if (!skipBlock && yieldW >= 0.45f && ((-away).Dot(fwd) > -0.05f || tight))
                {
                    blockSum += (-away) * (urgency * yieldW * (tight ? 1.80f : 1.25f));
                    peakUrg = MathF.Max(peakUrg, urgency * yieldW * (tight ? 1.40f : 1.05f));
                }
            }
        }
    }


    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private void SteerAndIntegrate(int i, float dt)
    {
        Vector3 pos = _pos[i];
        Vector3 fwd = _forward[i];
        float curSpeed = _speed[i];
        int st = _state[i];
        float clear = HardClearance(i);

        // Settled benthic rest glides smoothly to a full stop on the local sand tangent plane
        if (st == StateBenthicRest && _restSubPhase[i] == RestSettled)
        {
            StepSettledBenthicRest(i, dt, pos);
            return;
        }

        // 1. Ecological behavioral goal direction & speed (FSM + SchoolUnit + gait cadence)
        ComputeBehaviorGoal(i, dt, pos, fwd, st, out Vector3 goalDir, out float targetSpeed);

        // 2. Calm Context Steering + passing-side commitment + unobstructed 3D vertical intent
        if (_passCommitTimer[i] > 0f)
            _passCommitTimer[i] -= dt;

        bool landingSand = (st == StateBenthicRest && _restSubPhase[i] == RestApproach);
        float curSdf = SampleWaterSdfDistOnly(pos, clear, false, -1f, landingSand);
        float earlyWarnDist = MathF.Max(clear * 1.4f, MathF.Min(_turnRadiusCruise[i] * 0.85f, _tankSpan * 0.28f));
        // Mathematical identity: curSdf = min(horizWall, ceil, floor, props) <= horizWallSdf.
        // Only query the 2D horizontal wall normal when within earlyWarnDist of ANY boundary!
        float horizWallSdf = curSdf;
        Vector2 horizWallGrad = Vector2.Zero;
        bool nearHorizWall = false;
        if (curSdf < earlyWarnDist)
        {
            horizWallSdf = SampleContourSdfFast2D(new Vector2(pos.X, pos.Z), out horizWallGrad) - clear;
            nearHorizWall = horizWallSdf < earlyWarnDist;
        }
        bool urgentWall = curSdf < earlyWarnDist;
        if (!nearHorizWall && _noseM[i] > clear * 0.85f && curSdf < earlyWarnDist + _noseM[i])
        {
            Vector3 nosePt = pos + fwd * _noseM[i];
            float noseSkin = Math.Clamp(PhysicalBodyHalfWidth(i) * 0.50f, 0.04f, 0.75f);
            float noseHorizSdf = SampleContourSdfFast2D(new Vector2(nosePt.X, nosePt.Z), out Vector2 noseWallGrad) - noseSkin;
            float noseWarn = MathF.Max(clear * 1.35f, MathF.Min(_turnRadiusMin[i] * 0.70f, _tankSpan * 0.24f));
            if (noseHorizSdf < noseWarn)
            {
                nearHorizWall = true;
                urgentWall = true;
                curSdf = MathF.Min(curSdf, noseHorizSdf);
                horizWallSdf = noseHorizSdf;
                horizWallGrad = noseWallGrad;
            }
        }
        bool urgentPass = _count <= 48 && _cachedAvoidUrgency[i] > 0.30f;
        bool urgent = urgentWall || urgentPass;

        Vector3 rawSteerDir = SelectContextSteerDirection(i, pos, fwd, goalDir, curSpeed, clear, st, landingSand, urgent, horizWallSdf, horizWallGrad);

        // 3. Second-order non-holonomic underwater kinematics (yaw/pitch inertia, PZ2 turn radii, asymmetric drag, bank)
        IntegrateNonHolonomicKinematics(i, dt, pos, fwd, goalDir, rawSteerDir, curSpeed, targetSpeed, curSdf, clear, st, landingSand, urgent, nearHorizWall, new Vector3(horizWallGrad.X, 0f, horizWallGrad.Y));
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

    private void ComputeBehaviorGoal(int i, float dt, Vector3 pos, Vector3 fwd, int st, out Vector3 goalDir, out float targetSpeed)
    {
        float len = _lengthM[i];
        targetSpeed = _speedCruise[i];

        if (st == StateExternalTakeover)
        {
            if (_scareTimer[i] > 0f && _scareVec[i].LengthSquared() > 1e-5f)
            {
                goalDir = _scareVec[i].Normalized();
                targetSpeed = _speedBurst[i];
            }
            else
            {
                Vector3 toExt = _externalTarget[i] - pos;
                float d = toExt.Length();
                goalDir = d > 0.05f ? toExt / d : fwd;
                targetSpeed = d > len * 1.2f ? MathF.Min(_speedBurst[i], _speedCruise[i] * 1.55f) : _speedCruise[i] * 0.55f;
            }
            return;
        }

        if (st == StateSurfaceBreathe)
        {
            float targetY = _waterline - MathF.Max(0.10f, MathF.Max(_ventralM[i] * 1.15f, HardClearance(i) * 0.65f));
            Vector3 toW = _wanderTarget[i] - pos;
            Vector3 horiz = new Vector3(toW.X, 0f, toW.Z);
            if (horiz.LengthSquared() < MathF.Max(4.0f, _lengthM[i] * _lengthM[i] * 0.64f))
            {
                _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
                toW = _wanderTarget[i] - pos;
                horiz = new Vector3(toW.X, 0f, toW.Z);
            }
            if (horiz.LengthSquared() < 1e-4f)
                horiz = new Vector3(fwd.X, 0f, fwd.Z);
            horiz = horiz.LengthSquared() < 1e-4f ? Vector3.Right : horiz.Normalized();
            if (_breathePauseTimer[i] > 0f)
            {
                float dy = Math.Clamp((targetY - pos.Y) * 2.0f, -0.25f, 0.25f);
                goalDir = (horiz + Vector3.Up * dy).Normalized();
                targetSpeed = MathF.Max(_speedMin[i], _speedCruise[i] * 0.55f);
            }
            else
            {
                goalDir = (horiz * 1.6f + Vector3.Up * Math.Clamp((targetY - pos.Y) * 1.1f, -0.22f, 0.85f)).Normalized();
                targetSpeed = _speedCruise[i] * 0.90f;
            }
            return;
        }

        if (st == StateBenthicRest)
        {
            ComputeBenthicApproachGoal(i, dt, pos, fwd, out goalDir, out targetSpeed);
            return;
        }

        if (st == StateHover)
        {
            ComputeHoverGoal(i, dt, pos, fwd, out goalDir, out targetSpeed);
            return;
        }

        ComputeCruiseOrSchoolGoal(i, dt, pos, fwd, st, out goalDir, out targetSpeed);
    }

    private void ComputeBenthicApproachGoal(int i, float dt, Vector3 pos, Vector3 fwd, out Vector3 goalDir, out float targetSpeed)
    {
        if (_restSubPhase[i] == RestLiftOff)
        {
            Vector3 horiz = new Vector3(fwd.X, 0f, fwd.Z);
            horiz = horiz.LengthSquared() < 1e-4f ? Vector3.Right : horiz.Normalized();
            goalDir = (horiz * 1.4f + Vector3.Up * 0.34f).Normalized();
            targetSpeed = _speedCruise[i] * 1.15f;
            _gaitDrive[i] = MathF.Min(1.0f, _gaitDrive[i] + dt * 2.5f);
            _restFactor[i] = MathF.Max(0.0f, _restFactor[i] - dt * 3.2f);
            return;
        }

        // RestApproach: airplane-style shallow runway glide (zero vertical helicopter drops)
        float bellyY = FloorY(pos.X, pos.Z) + _ventralM[i] + 0.005f;
        Vector3 target = new Vector3(_homePos[i].X, FloorY(_homePos[i].X, _homePos[i].Z) + _ventralM[i] + 0.005f, _homePos[i].Z);
        Vector3 toSpot = target - pos;
        float hDist = new Vector2(toSpot.X, toSpot.Z).Length();
        float heightAboveSand = MathF.Max(0f, pos.Y - bellyY);

        Vector2 hDir = hDist > 0.15f
            ? new Vector2(toSpot.X, toSpot.Z) / hDist
            : new Vector2(fwd.X, fwd.Z).Normalized();
        if (!hDir.IsFinite() || hDir.LengthSquared() < 1e-4f) hDir = Vector2.Right;

        float maxGlideSin = heightAboveSand > 0.75f ? 0.30f : 0.24f;
        float desiredGlideSin = -Math.Clamp(heightAboveSand / MathF.Max(1.4f, _lengthM[i] * 1.15f), 0.12f, maxGlideSin);
        if (heightAboveSand < 0.10f)
            desiredGlideSin *= (heightAboveSand / 0.10f);

        goalDir = new Vector3(hDir.X, desiredGlideSin, hDir.Y).Normalized();
        float flareSlow = heightAboveSand < 0.25f ? (0.52f + 0.40f * (heightAboveSand / 0.25f)) : 0.92f;
        targetSpeed = MathF.Max(_speedCruise[i] * flareSlow, 0.26f);
        _gaitDrive[i] += (0.28f - _gaitDrive[i]) * Math.Clamp(dt * 3.0f, 0f, 1f);
        _restFactor[i] += ((heightAboveSand < 0.16f ? 0.35f : 0.0f) - _restFactor[i]) * Math.Clamp(dt * 2.5f, 0f, 1f);
    }

    private void ComputeHoverGoal(int i, float dt, Vector3 pos, Vector3 fwd, out Vector3 goalDir, out float targetSpeed)
    {
        ref readonly var prof = ref _profile[i];
        Vector3 horizFwd = new Vector3(fwd.X, 0f, fwd.Z);
        horizFwd = horizFwd.LengthSquared() < 1e-4f ? Vector3.Right : horizFwd.Normalized();
        Vector3 right = horizFwd.Cross(Vector3.Up).Normalized();

        float bobY = MathF.Sin(_elapsed * 1.45f + i * 2.1f) * prof.HoverBobAmp;
        float sway = MathF.Sin(_elapsed * 0.95f + i * 1.7f) * prof.HoverSwayAmp;
        Vector3 toHome = (_homePos[i] + new Vector3(0f, bobY, 0f)) - pos;
        float drift = toHome.Length();
        float pullW = prof.PropMode == PropModeHomeTether ? 1.05f : (drift > 0.25f ? 0.60f : 0.28f);
        Vector3 baseDir = (horizFwd * 0.80f + right * sway + toHome * pullW).Normalized();
        if (MathF.Abs(_hoverPitchTarget[i]) > 1e-3f)
            baseDir.Y = MathF.Sin(_hoverPitchTarget[i]);

        goalDir = baseDir.Normalized();
        targetSpeed = MathF.Max(_speedMin[i], _speedCruise[i] * prof.HoverSpeedFrac);
        _gaitDrive[i] += (prof.HoverGait - _gaitDrive[i]) * Math.Clamp(dt * 3.5f, 0f, 1f);
    }

    private void ComputeCruiseOrSchoolGoal(int i, float dt, Vector3 pos, Vector3 fwd, int st, out Vector3 goalDir, out float targetSpeed)
    {
        ref readonly var prof = ref _profile[i];
        float len = _lengthM[i];
        Vector3 desired = Vector3.Zero;
        Vector3 toWander = _wanderTarget[i] - pos;
        if (toWander.LengthSquared() > 1e-4f)
            desired += toWander.Normalized() * (st == StateSchool ? 0.35f : 1.0f);

        // Home-prop tether ONLY when declared by tag (e.g. reef_home clownfish)
        if (prof.PropMode == PropModeHomeTether && prof.HomeTetherM > 0f && _homePropIdx[i] >= 0 && _homePropIdx[i] < _props.Length)
        {
            Vector3 propCenter = _props[_homePropIdx[i]].Center;
            float homeRadius = _props[_homePropIdx[i]].BoundingRadius + prof.HomeTetherM;
            Vector3 toProp = propCenter - pos;
            float pDist = toProp.Length();
            if (pDist > homeRadius)
                desired += (toProp / pDist) * Math.Clamp((pDist - homeRadius) * 1.4f, 0.3f, 2.2f);
        }

        targetSpeed = _speedCruise[i] * prof.CruiseSpeedMult;

        if (st == StateSchool && _groupIndex[i] >= 0)
            AccumulateSchoolSteering(i, pos, len, ref desired, ref targetSpeed);

        // Ecological vertical depth band or terrain-hugging contour following
        float fy = FloorY(pos.X, pos.Z);
        float col = MathF.Max(0.15f, _waterline - fy);
        if (prof.FloorHug)
        {
            float cruiseClear = _ventralM[i] + MathF.Min(0.45f, MathF.Max(prof.FloorCruiseGapM, len * 0.14f));
            float aheadFy = FloorY(pos.X + fwd.X * MathF.Max(0.5f, len * 0.6f), pos.Z + fwd.Z * MathF.Max(0.5f, len * 0.6f));
            float targetCruiseY = MathF.Max(fy, aheadFy) + cruiseClear;
            desired.Y += Math.Clamp((targetCruiseY - pos.Y) * 1.15f, -0.45f, 0.55f);
        }
        else
        {
            float depthFrac = (pos.Y - fy) / col;
            if (depthFrac < _depthMinFrac[i])
                desired.Y += (_depthMinFrac[i] - depthFrac) * 0.85f;
            else if (depthFrac > _depthMaxFrac[i])
                desired.Y -= (depthFrac - _depthMaxFrac[i]) * 0.85f;
        }

        desired.Y *= 0.88f;
        _restFactor[i] = MathF.Max(0.0f, _restFactor[i] - dt * 2.5f);

        float schoolPace = (st == StateSchool && _groupIndex[i] >= 0) ? _groups[_groupIndex[i]].PaceMult : 1.0f;
        UpdateGaitCadence(i, dt, st, schoolPace, ref targetSpeed);

        goalDir = desired.LengthSquared() > 1e-5f ? desired.Normalized() : fwd;
    }

    private void AccumulateSchoolSteering(int i, Vector3 pos, float len, ref Vector3 desired, ref float targetSpeed)
    {
        var grp = _groups[_groupIndex[i]];
        bool grpScared = grp.ScaredTimer > 0f;
        SchoolModeWeights sw = grpScared ? grp.Weights.Scared : grp.Weights.Default;

        float baseRadiusMult = grp.SchoolDensity == 2 ? 1.55f : (grp.SchoolDensity == 1 ? 1.85f : (grp.SchoolDensity == 3 ? 2.15f : 2.35f));
        float radiusMult = grpScared ? baseRadiusMult * 0.72f : baseRadiusMult;
        Vector3 toAnchor = grp.AnchorPos - pos;
        float aDist = toAnchor.Length();
        float anchorRadius = MathF.Max(0.30f, grp.AvgLength * radiusMult);
        if (aDist > anchorRadius * 0.38f)
            desired += (toAnchor / aDist) * Math.Clamp((aDist - anchorRadius * 0.28f) / anchorRadius, 0.25f, 1.65f) * sw.AnchorPull;

        if (grpScared && grp.ScaredEscapeDir.LengthSquared() > 1e-4f)
        {
            desired += grp.ScaredEscapeDir.Normalized() * 1.35f;
            targetSpeed = MathF.Min(_speedBurst[i] * 0.88f, _speedCruise[i] * sw.SpeedMult);
        }

        int leader = grp.LeaderIndex;
        if (leader != i && leader >= 0 && leader < _count)
        {
            Vector3 toLeader = _pos[leader] - pos;
            float lDist = toLeader.Length();
            float looseBand = MathF.Max(0.26f, grp.AvgLength * radiusMult);
            if (lDist > looseBand)
            {
                float pull = Math.Clamp((lDist - looseBand) / looseBand, 0f, 1.0f);
                desired += (toLeader / lDist) * (1.05f * pull);
                targetSpeed = MathF.Min(_speedBurst[i] * 0.82f, MathF.Max(targetSpeed, _speedCruise[i] * (1.0f + 0.42f * pull)));
            }
            else
            {
                desired += _forward[leader] * (0.25f + 0.55f * sw.AlignW);
            }
        }

        if (_cachedNeighborCount[i] > 0)
        {
            desired += _cachedAlign[i] * (0.55f + sw.AlignW * 0.95f);
            float cLen = _cachedCohesion[i].Length();
            float cohDeadzone = len * (grpScared ? 0.50f : (grp.SchoolDensity == 2 ? 0.65f : 0.85f));
            if (cLen > cohDeadzone)
                desired += (_cachedCohesion[i] / cLen) * (0.20f + sw.CohW * 0.90f);
        }
    }

    private void UpdateGaitCadence(int i, float dt, int st, float schoolPace, ref float targetSpeed)
    {
        if (_boostTimer[i] > 0f)
            _boostTimer[i] -= dt;

        _pacePhase[i] = (_pacePhase[i] + dt * (MathF.Tau / MathF.Max(4f, _pacePeriod[i]))) % MathF.Tau;

        if (_supportsBurstCoast[i])
        {
            // Kick-and-Glide gait: crisp tail-flick acceleration -> relaxed momentum glide
            _gaitPhase[i] = (_gaitPhase[i] + dt) % _gaitCycleS[i];
            float u = _gaitPhase[i] / _gaitCycleS[i];
            float duty = _gaitDuty[i];
            float env = (u < duty) ? MathF.Sin(MathF.PI * (u / duty)) : 0.04f;
            float driveRate = env > _gaitDrive[i] ? 9.0f : 2.8f;
            _gaitDrive[i] += (env - _gaitDrive[i]) * Math.Clamp(dt * driveRate, 0f, 1f);
            targetSpeed *= (0.46f + 1.24f * _gaitDrive[i]) * (0.80f + 0.20f * schoolPace);
        }
        else if (_isMobuliform[i])
        {
            // Rays surge smoothly forward on each wing downstroke and glide between beats
            _gaitPhase[i] = (_gaitPhase[i] + dt) % _gaitCycleS[i];
            float u = _gaitPhase[i] / _gaitCycleS[i];
            float stroke = 0.5f + 0.5f * MathF.Sin(MathF.Tau * u);
            _gaitDrive[i] = 0.42f + 0.58f * stroke;
            targetSpeed *= (0.65f + 0.62f * stroke);
        }
        else if (!_isObligateRam[i])
        {
            // Large subcarangiform cruisers: Stroke-and-Coast cadence
            float cycle = MathF.Max(4.6f, _gaitCycleS[i] * 1.45f);
            _gaitPhase[i] = (_gaitPhase[i] + dt) % cycle;
            float u = _gaitPhase[i] / cycle;
            float env = (u < 0.50f) ? MathF.Sin(MathF.PI * (u / 0.50f)) : 0.12f;
            float driveRate = env > _gaitDrive[i] ? 4.8f : 1.9f;
            _gaitDrive[i] += (env - _gaitDrive[i]) * Math.Clamp(dt * driveRate, 0f, 1f);
            targetSpeed *= (0.56f + 0.92f * _gaitDrive[i]);
        }
        else
        {
            // Obligate ram cruisers: continuous rhythmic surge-and-glide (colossal giants glide with calm, steady inertia)
            float swell = 0.5f + 0.5f * MathF.Sin(_pacePhase[i]);
            bool colossal = _lengthM[i] >= 6.0f;
            float paceMult = (st == StateSchool) ? schoolPace : (colossal ? (0.86f + 0.26f * swell) : (0.64f + 0.72f * swell));
            _gaitDrive[i] = colossal ? (0.62f + 0.28f * swell) : (0.45f + 0.72f * ((paceMult - 0.60f) / 0.80f));
            targetSpeed *= paceMult;
        }

        // Slow slightly while carving turns and relax symmetric wagging
        float turnFrac = Math.Clamp(MathF.Abs(_yawRate[i]) / 0.65f, 0f, 1f);
        if (turnFrac > 0.18f)
        {
            targetSpeed *= (1.0f - 0.16f * turnFrac);
            if (!_isObligateRam[i])
                _gaitDrive[i] = MathF.Min(_gaitDrive[i], 0.45f);
        }

        if (_boostTimer[i] > 0f)
        {
            float b = Math.Clamp(_boostTimer[i], 0f, 1f);
            targetSpeed = MathF.Min(_speedBurst[i] * 0.82f, targetSpeed * (1.0f + 0.52f * b));
            _gaitDrive[i] = MathF.Max(_gaitDrive[i], 0.95f);
        }
    }

    private Vector3 SelectContextSteerDirection(
        int i, Vector3 pos, Vector3 fwd, Vector3 goalDir,
        float curSpeed, float clear, int st, bool landingSand, bool urgentWall,
        float horizWallSdf, Vector2 horizWallGrad)
    {
        int steerMod = urgentWall ? 3 : (_count > 40 ? 7 : 5);
        bool refreshContext = ((i + _frame) % steerMod == 0) || (st == StateExternalTakeover);
        if (!refreshContext)
            return _cachedSteerDir[i];

        EvaluateContextMaps(i, pos, fwd, goalDir, curSpeed, clear, false, horizWallSdf, horizWallGrad);

        Vector3 fwdRight = fwd.Cross(Vector3.Up);
        if (fwdRight.LengthSquared() > 1e-4f)
        {
            fwdRight = fwdRight.Normalized();
            // Do not let stale handedness/pass-commit fight an active starboard fish-passing maneuver!
            float sideBias = _cachedAvoidUrgency[i] > 0.20f ? 0f : (_passCommitTimer[i] > 0f ? 0.24f : 0.06f);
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
        float fwdDanger = 0f;
        for (int s = 0; s < SlotCount; s++)
        {
            float d = _bledDanger[s];
            if (SlotDirs[s].Dot(fwd) > 0.78f)
                fwdDanger = MathF.Max(fwdDanger, d);
            float net = _interest[s] - d * 1.35f;
            if (net > bestNet)
            {
                bestNet = net;
                bestSlot = s;
            }
        }
        // Only break horizontal left-right symmetry cancellation when forward path is heavily blocked (wall/giant dead ahead);
        // keep 3D vertical slots untouched so reef fish preserve full vertical exploration!
        Vector2 bestH = new Vector2(SlotDirs[bestSlot].X, SlotDirs[bestSlot].Z);
        bool commitHorizSide = fwdDanger > 0.48f && bestH.LengthSquared() > 0.08f;
        if (commitHorizSide) bestH = bestH.Normalized();
        for (int s = 0; s < SlotCount; s++)
        {
            float d = _bledDanger[s];
            if (d < 0.72f)
            {
                if (commitHorizSide)
                {
                    Vector2 sH = new Vector2(SlotDirs[s].X, SlotDirs[s].Z);
                    if (sH.LengthSquared() > 0.08f && sH.Normalized().Dot(bestH) < -0.10f)
                        continue;
                }
                float w = MathF.Max(0f, _interest[s] * (1f - d));
                rawSteerDir += SlotDirs[s] * w;
            }
        }

        rawSteerDir = rawSteerDir.LengthSquared() < 1e-4f ? SlotDirs[bestSlot] : rawSteerDir.Normalized();

        // Preserve unobstructed 3D vertical goal intent against equatorial slot cancellation (unless actively executing a 3D fish pass!)
        if (!landingSand && _cachedAvoidUrgency[i] < 0.25f && MathF.Abs(goalDir.Y) > 0.03f)
        {
            bool surfacing = (st == StateSurfaceBreathe);
            float vMargin = surfacing ? MathF.Max(0.18f, clear * 0.68f) : MathF.Max(0.24f, clear * 1.15f);
            bool canRise = goalDir.Y > 0f && (_waterline - pos.Y) > vMargin;
            bool canDive = goalDir.Y < 0f && (pos.Y - FloorY(pos.X, pos.Z)) > vMargin + _ventralM[i];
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

        if (fwdRight.LengthSquared() > 1e-4f && _passCommitTimer[i] <= 0f)
        {
            float chosenSide = rawSteerDir.Dot(fwdRight);
            if (MathF.Abs(chosenSide) > 0.22f)
            {
                _passSide[i] = chosenSide >= 0f ? 1f : -1f;
                _passCommitTimer[i] = RandRange(ref _rng[i], 1.3f, 2.2f);
            }
        }

        _cachedSteerDir[i] = rawSteerDir;
        return rawSteerDir;
    }

    private void IntegrateNonHolonomicKinematics(
        int i, float dt, Vector3 pos, Vector3 fwd, Vector3 goalDir, Vector3 rawSteerDir,
        float curSpeed, float targetSpeed, float curSdf, float clear, int st, bool landingSand, bool urgentWall, bool nearWall, Vector3 wallGrad)
    {
        float filterRate = urgentWall ? 6.5f : (st == StateExternalTakeover ? 5.5f : 2.3f);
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
            ? (_lengthM[i] >= 5.0f ? 0.24f : MathF.Max(_maxPitchRad[i] * 1.45f, 0.36f))
            : (st == StateHover && MathF.Abs(_hoverPitchTarget[i]) > _maxPitchRad[i]
                ? MathF.Abs(_hoverPitchTarget[i]) + 0.05f
                : (landingSand ? MathF.Max(_maxPitchRad[i], 0.32f) : _maxPitchRad[i]));
        float targetPitch = Math.Clamp(rawTargetPitch, -maxPitch, maxPitch);

        float yawErr = targetYaw - _yaw[i];
        while (yawErr > MathF.PI) yawErr -= MathF.Tau;
        while (yawErr < -MathF.PI) yawErr += MathF.Tau;

        // Anti-wall-turn-through law: when near a vertical tank wall and making a wide turn (> 40 deg),
        // NEVER pick the shortest angular arc that sweeps the fish's nose INTO the glass wall!
        // Uses pure 2D horizontal wall normal so surfacing whales / bottom rays are never blinded by ceiling/floor!
        if (nearWall && !landingSand && MathF.Abs(yawErr) > 0.68f)
        {
            float wLen = MathF.Sqrt(wallGrad.X * wallGrad.X + wallGrad.Z * wallGrad.Z);
            if (wLen > 0.25f)
            {
                float nx = wallGrad.X / wLen;
                float nz = wallGrad.Z / wLen;
                // d(fwdH)/d(yaw) = (-sin(yaw), -cos(yaw)): positive dot means +yaw rotates nose AWAY from the wall
                float ccwAway = (-MathF.Sin(_yaw[i])) * nx + (-MathF.Cos(_yaw[i])) * nz;
                float fwdIntoWall = MathF.Cos(_yaw[i]) * nx + (-MathF.Sin(_yaw[i])) * nz;
                if (fwdIntoWall < 0.35f && MathF.Abs(ccwAway) > 0.14f && yawErr * ccwAway < 0f)
                    yawErr += ccwAway > 0f ? MathF.Tau : -MathF.Tau;
            }
        }
        if (MathF.Abs(yawErr) > 2.95f && MathF.Abs(yawErr) <= MathF.PI + 0.01f)
            yawErr = MathF.PI * _passSide[i];

        // Non-holonomic real-fish turning law bounded by both physical turn radius and spine flexibility
        float tankRMinCap = MathF.Max(0.12f, _tankSpan * 0.16f);
        float tankRCruiseCap = MathF.Max(0.18f, _tankSpan * 0.25f);
        float rMin = MathF.Min(_turnRadiusMin[i], tankRMinCap);
        float rCruise = MathF.Max(rMin, MathF.Min(_turnRadiusCruise[i], tankRCruiseCap));

        float wallProximity = 1f - Math.Clamp((curSdf - clear * 0.25f) / MathF.Max(0.4f, rCruise * 1.25f), 0f, 1f);
        float avoidProximity = MathF.Max(wallProximity, MathF.Max(urgentWall ? 0.82f : 0f, Math.Clamp(_cachedAvoidUrgency[i] * 0.85f, 0f, 1f)));
        float effTurnRadius = st == StateExternalTakeover ? rMin : (rCruise + (rMin - rCruise) * (avoidProximity * avoidProximity));

        // Strictly non-holonomic hydrodynamic turning (no in-place turret pivots on non-pivoting fish!)
        float turnSpeed = _canPectoralPivot[i] ? MathF.Max(curSpeed, 0.14f) : curSpeed;
        float kinematicMaxYaw = turnSpeed / MathF.Max(0.10f, effTurnRadius);
        float spineMaxYaw = (st == StateExternalTakeover ? 0.90f : (urgentWall ? 0.82f : 0.64f)) / MathF.Max(0.35f, _bodyDelayS[i]);
        float maxYawRate = MathF.Min(kinematicMaxYaw, spineMaxYaw);
        if (_canPectoralPivot[i])
            maxYawRate = MathF.Min(maxYawRate, 1.8f);

        bool colossal = _lengthM[i] >= 6.0f;
        float yawGain = urgentWall ? (colossal ? 1.85f : 2.40f) : (colossal ? 0.95f : 1.30f);
        float desiredYawRate = Math.Clamp(yawErr * yawGain, -maxYawRate, maxYawRate);
        float yawAccel = urgentWall ? (colossal ? 2.6f : 4.8f) : (colossal ? 1.25f : 2.3f);
        _yawRate[i] += (desiredYawRate - _yawRate[i]) * Math.Clamp(dt * yawAccel, 0f, 1f);
        _yawRate[i] = Math.Clamp(_yawRate[i], -maxYawRate * 1.05f, maxYawRate * 1.05f);
        _yaw[i] += _yawRate[i] * dt;
        while (_yaw[i] > MathF.PI) _yaw[i] -= MathF.Tau;
        while (_yaw[i] < -MathF.PI) _yaw[i] += MathF.Tau;

        float pitchErr = targetPitch - _pitch[i];
        float maxPitchRate = colossal ? 0.16f : ((st == StateSurfaceBreathe || urgentWall) ? 0.72f : 0.42f);
        float desiredPitchRate = Math.Clamp(pitchErr * (colossal ? 0.85f : 1.35f), -maxPitchRate, maxPitchRate);
        _pitchRate[i] += (desiredPitchRate - _pitchRate[i]) * Math.Clamp(dt * (colossal ? 1.4f : 2.8f), 0f, 1f);
        _pitch[i] = Math.Clamp(_pitch[i] + _pitchRate[i] * dt, -maxPitch, maxPitch);

        float cosP = MathF.Cos(_pitch[i]);
        Vector3 newFwd = new Vector3(MathF.Cos(_yaw[i]) * cosP, MathF.Sin(_pitch[i]), -MathF.Sin(_yaw[i]) * cosP).Normalized();

        // Non-pivoting cruisers maintain forward hydrodynamic flow through turns instead of braking into a turn-stall
        float turnSlow = _canPectoralPivot[i]
            ? Math.Clamp(1.08f - (MathF.Abs(yawErr) / MathF.PI) * 0.62f, 0.54f, 1.08f)
            : Math.Clamp(1.06f - (MathF.Abs(yawErr) / MathF.PI) * 0.26f, 0.80f, 1.06f);
        targetSpeed *= turnSlow;
        if (_isObligateRam[i])
            targetSpeed = MathF.Max(targetSpeed, _speedMin[i]);

        bool accelerating = targetSpeed > curSpeed;
        float accelRate = st == StateExternalTakeover
            ? (accelerating ? 6.2f : 2.6f)
            : ((st == StateHover || st == StateBenthicRest) ? 2.4f : (accelerating ? 4.4f : 1.35f));

        float newSpeed = curSpeed + (targetSpeed - curSpeed) * Math.Clamp(dt * accelRate, 0f, 1f);
        if (st == StateBenthicRest && targetSpeed <= 0.001f && newSpeed < 0.02f)
            newSpeed = 0f;

        if (st == StateHover)
            _gaitDrive[i] += (_profile[i].HoverGait - _gaitDrive[i]) * Math.Clamp(dt * 3.5f, 0f, 1f);
        else if (st == StateBenthicRest)
            _gaitDrive[i] += (0.04f - _gaitDrive[i]) * Math.Clamp(dt * 4.0f, 0f, 1f);
        else if (st == StateExternalTakeover)
            _gaitDrive[i] = 1.15f;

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

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float EffectiveFleeRadius(int j)
    {
        float r = _fleeSphereRadius[j];
        if (r <= 0f) return 0f;
        // PZ2 ambush nuance: motionless stalkers (lionfish, grouper, pike) shrink their FleeSphere to a tight strike zone!
        if ((_tags[j] & TagPredatorAmbush) != 0 && _state[j] == StateHover)
            return r * 0.48f;
        return r;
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
        float probeFar = MathF.Min(rawProbeFar, MathF.Max(clear * 3.0f, _tankSpan * 0.36f));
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
        float floorClear = (_state[i] == StateBenthicRest || _profile[i].FloorHug || _profile[i].BenthicRestWeight > 0f)
            ? (_ventralM[i] + (_state[i] == StateBenthicRest ? 0.002f : 0.04f))
            : -1f;
        float hereSdf = SampleWaterSdfInternal(pos, clear, false, out Vector3 hereGrad, true, false, floorClear, landingOnSand);
        float softHereSdf = hereSdf;
        Vector3 softGradSafe = hereGrad;
        if (_nearPropCount > 0)
            softHereSdf = SampleWaterSdfInternal(pos, clear * 0.5f, true, out softGradSafe, true, false, floorClear, landingOnSand);
        bool openWater = hereSdf > probeFar + clear * 0.6f;

        Vector3 sepVec = _cachedSeparation[i];
        float sepLen = sepVec.Length();
        Vector3 sepDir = sepLen > 1e-4f ? sepVec * (1f / sepLen) : Vector3.Zero;
        float sepInterScale = sepLen > 1e-4f ? MathF.Min(1.15f, sepLen * 1.00f) : 0f;
        Vector3 blkVec = _cachedBlockDir[i];
        float blkLen = blkVec.Length();
        Vector3 blkDir = blkLen > 0.08f ? blkVec * (1f / blkLen) : Vector3.Zero;
        float blkScale = (!landingOnSand && blkLen > 0.08f) ? MathF.Min(1.52f, _cachedAvoidUrgency[i] * 1.75f) * (1f / 0.88f) : 0f;
        float turnMargin = MathF.Min(_turnRadiusMin[i], _tankSpan * 0.20f) + MathF.Max(0f, _noseM[i] - clear * 0.40f);
        float wallInterBand = MathF.Max(clear * 1.8f, MathF.Min(turnMargin * 1.15f, _tankSpan * 0.28f));
        float wallDangBand = MathF.Max(clear * 1.2f, MathF.Min(turnMargin * 0.95f, _tankSpan * 0.24f));
        Vector3 wallAwayDir = (hWallG.LengthSquared() > 1e-4f && horizWallSdf < hereSdf + 0.5f && horizWallSdf < wallInterBand)
            ? new Vector3(hWallG.X, 0f, hWallG.Y)
            : hereGrad;
        float wallBandSdf = MathF.Min(hereSdf, horizWallSdf);
        float hereWallInter = wallBandSdf < wallInterBand ? (1.35f * (1f - Math.Clamp(wallBandSdf / MathF.Max(0.05f, wallInterBand), 0f, 1f))) : 0f;
        float hereWallDang = wallBandSdf < wallDangBand ? (1.20f - Math.Clamp(wallBandSdf / MathF.Max(0.05f, wallDangBand), 0f, 1f)) : 0f;
        float nearThresh = MathF.Max(clear * 1.30f, MathF.Max(rLook * 0.48f, MathF.Min(turnMargin * 0.85f, _tankSpan * 0.24f)));
        float invNearThresh = 1f / MathF.Max(0.05f, nearThresh);
        float farThresh = MathF.Max(clear * 0.95f, MathF.Max(rLook * 0.36f, MathF.Min(turnMargin * 0.65f, _tankSpan * 0.18f)));
        float invFarThresh = 1f / MathF.Max(0.05f, farThresh);
        bool hasSoftPush = softHereSdf < 0.15f && softHereSdf < hereSdf - 0.02f;

        for (int s = 0; s < SlotCount; s++)
        {
            Vector3 d = SlotDirs[s];
            float gDot = d.Dot(goalDir);
            float fDot = d.Dot(fwd);
            float inter = MathF.Max(0f, gDot * (landingOnSand ? 0.85f : 0.58f) + 0.24f) + MathF.Max(0f, fDot) * (landingOnSand ? 0.28f : 0.52f);
            if (hereWallInter > 0f)
                inter += MathF.Max(0f, d.Dot(wallAwayDir)) * hereWallInter;
            if (sepInterScale > 0f)
                inter += MathF.Max(0f, d.Dot(sepDir)) * sepInterScale;
            _interest[s] = inter;

            float dang = 0f;
            if (!openWater)
            {
                if (fDot > -0.30f || hereWallInter > 0f)
                {
                    float sdf1 = SampleWaterSdfDistOnly(pos + d * probeNear, clear, true, floorClear, landingOnSand);
                    if (sdf1 < nearThresh)
                        dang = MathF.Max(dang, Math.Clamp(1f - sdf1 * invNearThresh, 0f, 1.3f));

                    if (dang < 0.95f && fDot > 0.05f)
                    {
                        float sdf2 = SampleWaterSdfDistOnly(pos + d * probeFar, clear, true, floorClear, landingOnSand);
                        if (sdf2 < farThresh)
                            dang = MathF.Max(dang, 1.05f * Math.Clamp(1f - sdf2 * invFarThresh, 0f, 1.1f));
                    }
                }
                if (hereWallDang > 0f)
                    dang = MathF.Max(dang, MathF.Max(0f, -d.Dot(wallAwayDir)) * hereWallDang);
            }

            if (hasSoftPush)
                dang = MathF.Max(dang, MathF.Max(0f, -d.Dot(softGradSafe)) * 0.35f);

            // Direct forward blocked-cone danger toward oncoming fish (leaves opposite open-water lane completely unblocked!)
            if (blkScale > 0f)
            {
                float bDot = d.Dot(blkDir);
                if (bDot > 0.12f)
                    dang = MathF.Max(dang, (bDot - 0.12f) * blkScale);
            }

            _danger[s] = dang;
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
            if (j == i || (myGroup >= 0 && _groupIndex[j] == myGroup)) continue;

            float gLen = _lengthM[j];
            float effFlee = EffectiveFleeRadius(j);
            bool isPredThreat = effFlee > 0f && myTrophic >= 0 && myTrophic <= 1
                                && ((myTrophic == 0 && _trophic[j] >= 2) || (gLen >= len * 1.65f && _trophic[j] >= 2));
            bool isGentleYield = !isPredThreat && _yieldRadius[j] > 0f && gLen >= len * 1.45f && _state[i] != StateBenthicRest;
            if (!isPredThreat && !isGentleYield) continue;

            float baseR = isPredThreat ? effFlee : _yieldRadius[j];
            float repulseRadius = MathF.Min(MathF.Max(baseR + _collisionRadius[i], len * 1.2f), MathF.Max(_visionRadius[i], baseR) + 0.4f);
            Vector3 gPos = _pos[j];
            float speedStretch = isPredThreat ? _speed[j] * 0.95f : _speed[j] * 0.55f;
            float broadR = repulseRadius + gLen * 0.65f + speedStretch;
            if (pos.DistanceSquaredTo(gPos) >= broadR * broadR) continue;

            Vector3 toThreat = gPos - pos;
            float rawDistSq = toThreat.LengthSquared();
            if (rawDistSq > (repulseRadius * 0.85f) * (repulseRadius * 0.85f) && rawDistSq > 1e-6f)
            {
                if ((toThreat / MathF.Sqrt(rawDistSq)).Dot(fwd) < _fovCos[i])
                    continue;
            }

            Vector3 gFwd = _forward[j];
            float gHalf = gLen * 0.50f;
            Vector3 segA = gPos - gFwd * gHalf;
            Vector3 segB = gPos + gFwd * (gHalf + speedStretch);
            Vector3 ab = segB - segA;
            float t = Math.Clamp((pos - segA).Dot(ab) / MathF.Max(1e-5f, ab.LengthSquared()), 0f, 1f);
            Vector3 away = pos - (segA + ab * t);
            float distSq = away.LengthSquared();
            if (distSq >= repulseRadius * repulseRadius || distSq < 1e-10f) continue;

            float dist = MathF.Sqrt(distSq);
            Vector3 awayDir = away / dist;
            float urgency = 1f - (dist / repulseRadius);

            if (isPredThreat && !readOnly)
                TriggerPredatorFearResponse(i, myGroup, awayDir, urgency);

            ApplyDirectionalSlotRepulsion(awayDir, urgency, isPredThreat ? 1.30f : 0.72f, isPredThreat ? 0.95f : 0.48f);
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void TriggerPredatorFearResponse(int i, int myGroup, Vector3 awayDir, float urgency)
    {
        if (myGroup >= 0 && myGroup < _groups.Count && urgency > 0.12f)
        {
            var grp = _groups[myGroup];
            grp.ScaredTimer = MathF.Max(grp.ScaredTimer, 2.4f + 1.2f * urgency);
            Vector3 esc = new Vector3(awayDir.X, awayDir.Y * 0.35f, awayDir.Z);
            if (esc.LengthSquared() > 1e-4f)
            {
                grp.ScaredEscapeDir = grp.ScaredEscapeDir.LengthSquared() > 1e-4f
                    ? grp.ScaredEscapeDir.Lerp(esc.Normalized(), 0.35f).Normalized()
                    : esc.Normalized();
            }
            _groups[myGroup] = grp;
        }
        else if (urgency > 0.25f)
        {
            _boostTimer[i] = MathF.Max(_boostTimer[i], 0.95f * urgency);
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
            _bledDanger[s] = peak;
        }
    }
}
