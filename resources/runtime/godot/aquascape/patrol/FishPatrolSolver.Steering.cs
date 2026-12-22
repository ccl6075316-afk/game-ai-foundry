using Godot;
using System;
using System.Runtime.CompilerServices;

/// <summary>
/// Spatial-hash neighbor perception (Boids + TTC lateral passing + right-of-way hierarchy),
/// behavioral goal synthesis (pelagic racetrack circuit, schooling, benthic glide, gait cadence),
/// and unified predator threat / gentle-giant yield sphere evaluation.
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
            float u = Math.Clamp((personalBand - d) / MathF.Max(0.1f, personalBand), 0f, 1f);
            // Smooth C1 ramp from 0 at personalBand edge (eliminates discontinuous 0->0.45 step-jump head-twitching!)
            return Math.Clamp(u * u * (1.25f - 0.25f * u) + u * (tightFloor * 0.55f), 0f, 1.0f);
        }

        float relSpeedSq = relVel.LengthSquared();
        float closing = -sepVec.Dot(relVel);
        if (closing > 1e-3f && relSpeedSq > 1e-4f)
        {
            float d = MathF.Sqrt(sepDistSq);
            float closingRate = closing / MathF.Max(0.1f, d);
            if (closingRate > 0.01f)
            {
                float ttc = closing / relSpeedSq;
                // True minimum gap-closure time prevents nearly-parallel peers (tiny closingRate) from reporting ttc -> 0!
                float gapTtc = MathF.Max(0f, d - personalBand) / closingRate;
                float effTtc = MathF.Max(ttc, gapTtc);
                if (effTtc > 0f && effTtc < maxTtc)
                {
                    Vector3 missVec = sepVec + relVel * ttc;
                    float clearBand = personalBand * clearMult;
                    float missSq = missVec.LengthSquared();
                    if (missSq < clearBand * clearBand)
                    {
                        float tf = 1f - (effTtc / maxTtc);
                        float mf = 1f - MathF.Sqrt(missSq) / clearBand;
                        // Body-scale-invariant C1 smoothstep on closing speed: crisp for slow benthic fish, smooth for parallel giants!
                        float rampW = Math.Clamp(personalBand * 0.06f, 0.08f, 0.26f);
                        float closeW = SmoothStep01((closingRate - 0.01f) / rampW);
                        float u = tf * mf * closeW;
                        return Math.Clamp(u * u * 1.15f + u * (0.42f + ttcFloor * 0.45f), 0f, 0.95f);
                    }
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

        Vector3 rawLat = away - fwd * away.Dot(fwd);
        float rawLatSq = rawLat.LengthSquared();
        // Smooth fallback toward committed passing side (or starboard if dead-center head-on) — zero discontinuous sign-flip cliffs!
        Vector3 fallbackSide = headOnish ? right : (right * _passSide[i]);
        Vector3 lateral;
        if (rawLatSq < 0.16f)
        {
            float blend = Math.Clamp(MathF.Sqrt(rawLatSq) / 0.40f, 0f, 1f);
            Vector3 unitRaw = rawLatSq > 1e-5f ? (rawLat / MathF.Sqrt(rawLatSq)) : fallbackSide;
            lateral = fallbackSide * (1f - blend) + unitRaw * blend;
        }
        else
        {
            lateral = rawLat;
        }
        if (headOnish && rightDot > -0.24f)
        {
            // Smooth starboard preference ramp (zero 180-deg flip at rightDot == -0.14!)
            float stbW = Math.Clamp((rightDot + 0.24f) / 0.38f, 0f, 1f);
            Vector3 stbDir = new Vector3(right.X + away.X * 0.22f, 0f, right.Z + away.Z * 0.22f);
            if (stbDir.LengthSquared() > 1e-4f)
                lateral = lateral.Normalized() * (1f - stbW) + stbDir.Normalized() * stbW;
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
                float vMag = headOnish ? 0.52f : 0.24f;
                lateral.Y = Math.Clamp(lateral.Y * 0.40f + vSign * vMag, -0.58f, 0.58f);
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
        float followBrake = 0f;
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
                            float urgency = ComputeTtcUrgency(sepDiff, sepD2, vi - _vel[j], pairPersonal, 2.15f, 1.38f, 0.30f, 0.18f, out bool tight);
                            if (urgency > 0f)
                            {
                                Vector3 away = sepD2 > 1e-6f ? sepDiff / MathF.Sqrt(sepD2) : (diff / MathF.Sqrt(d2));
                                float aheadDot = (-away).Dot(fwd);
                                if (aheadDot > -0.25f || tight)
                                {
                                    float fDotOther = fwd.Dot(_forward[j]);
                                    bool headOn = aheadDot > 0.22f && fDotOther < 0.20f;
                                    bool parallelSchoolPeer = sameGroup && fDotOther > 0.45f && !headOn;
                                    if (parallelSchoolPeer && aheadDot > 0.26f)
                                        followBrake = MathF.Max(followBrake, MathF.Min(0.32f, urgency * 0.48f));
                                    else if (!sameGroup && aheadDot > 0.30f && yieldW >= 0.35f)
                                        followBrake = MathF.Max(followBrake, MathF.Min(0.42f, urgency * 0.58f));
                                    Vector3 lateral = ComputeLateralPassDir(i, j, fwd, away, verticalSplit: true);
                                    bool peerSettled = (_state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled);
                                    float sepGain = parallelSchoolPeer ? (tight ? 0.65f : 0.28f) : (peerSettled ? 1.85f : (tight ? 1.75f : (headOn ? 1.45f : 0.95f)));
                                    sepSum += lateral * (urgency * yieldW * sepGain);
                                    bool crossBlock = !sameGroup && yieldW >= 0.35f && ((tight && aheadDot > 0.20f) || (headOn && urgency > 0.14f));
                                    bool sameHeadOn = sameGroup && aheadDot > 0.25f && fDotOther < -0.35f && (tight || urgency > 0.18f);
                                    if (crossBlock || sameHeadOn)
                                    {
                                        float blkGain = tight ? 1.28f : 0.92f;
                                        blockSum += (-away) * (urgency * yieldW * blkGain);
                                        peakUrg = MathF.Max(peakUrg, urgency * yieldW * (tight ? 1.10f : 0.85f));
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
            AccumulateLargeFishPassing(i, bc, noseI, tailI, vi, fwd, perception, fovCos, myGroup, ref sepSum, ref blockSum, ref peakUrg, ref followBrake, ref alignSum, ref cohSum, ref groupNeighbors);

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
        _cachedFollowBrake[i] = followBrake;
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
        if (_state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled)
            return 1.0f;
        float ratio = _lengthM[j] / MathF.Max(0.05f, _lengthM[i]);
        float noYieldRatio = _isColossal[i] ? 0.62f : 0.42f;
        if (ratio <= noYieldRatio) return 0.0f;
        if (ratio < 0.78f) return (ratio - noYieldRatio) / MathF.Max(0.10f, 0.78f - noYieldRatio);
        if (ratio >= 1.35f) return 1.35f;
        return 1.0f;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private void AccumulateLargeFishPassing(
        int i, Vector3 bc, Vector3 noseI, Vector3 tailI, Vector3 vi, Vector3 fwd, float perception, float fovCos, int myGroup,
        ref Vector3 sepSum, ref Vector3 blockSum, ref float peakUrg, ref float followBrake,
        ref Vector3 alignSum, ref Vector3 cohSum, ref int groupNeighbors)
    {
        int maxChecks = _count > 48 ? 8 : 32;
        int largeChecks = 0;
        float perceptionSq = perception * perception;
        for (int lk = 0; lk < _largeFishCount && largeChecks < maxChecks; lk++)
        {
            int j = _largeFishIndices[lk];
            if (j == i) continue;

            bool sameGroup = (myGroup >= 0 && _groupIndex[j] == myGroup);
            Vector3 diff = bc - GetBodyCenter(j);
            float d2 = diff.LengthSquared();
            if (d2 < 1e-8f) continue;

            // Keep large pelagic schools (tuna_pack, hh_pack) cohesive even beyond the spatial hash cell reach!
            if (sameGroup && d2 > 4.0f && d2 <= perceptionSq)
            {
                Vector3 headDiff = _pos[i] - _pos[j];
                float hd2 = headDiff.LengthSquared();
                if (hd2 > 1e-8f && (-headDiff / MathF.Sqrt(hd2)).Dot(fwd) >= fovCos)
                {
                    alignSum += _forward[j];
                    cohSum += _pos[j];
                    groupNeighbors++;
                }
            }

            float yieldW = sameGroup ? 0.65f : RightOfWayYieldWeight(i, j);
            if (yieldW <= 0.01f) continue;

            float lenSum = _lengthM[i] + _lengthM[j];
            float quickR = _count > 48
                ? MathF.Min(perception, 0.55f * lenSum + (_avoidRadius[i] + _avoidRadius[j]) * 1.15f + 1.85f)
                : MathF.Max(perception, lenSum * 1.45f + 4.0f);
            if (d2 > quickR * quickR) continue;
            largeChecks++;

            GetBodySegment(j, out Vector3 noseJ, out Vector3 tailJ);
            ClosestSegmentSegment(noseI, tailI, noseJ, tailJ, out Vector3 cI, out Vector3 cJ);
            Vector3 segDiff = cI - cJ;
            float segD2 = segDiff.LengthSquared();
            float physSpan = PhysicalBodyHalfWidth(i) + PhysicalBodyHalfWidth(j);
            // Take the envelope of physical span & avoidance radii (never sum collision + avoidance into a 2.5x force-field!)
            float rawBand = MathF.Max((_collisionRadius[i] + _collisionRadius[j]) * 1.35f, (_avoidRadius[i] + _avoidRadius[j]) * 1.08f);
            float bodyBand = sameGroup
                ? MathF.Max(physSpan * 1.30f + 0.35f, rawBand * 0.82f)
                : MathF.Max(physSpan * 1.48f + 0.45f, rawBand * (yieldW > 1.05f ? 1.18f : 1.0f));
            float maxTtc = Math.Clamp(3.4f + lenSum * 0.45f, 3.4f, 15.0f);

            float urgency = ComputeTtcUrgency(segDiff, segD2, vi - _vel[j], bodyBand, maxTtc, 1.65f, 0.45f, 0.25f, out bool tight);
            if (urgency > 0.02f)
            {
                Vector3 away = segD2 > 1e-6f ? segDiff / MathF.Sqrt(segD2) : (diff / MathF.Sqrt(d2));
                float aheadDot = (-away).Dot(fwd);
                float fDotOther = fwd.Dot(_forward[j]);
                bool headOn = aheadDot > 0.16f && fDotOther < 0.20f;

                // C1-smooth parallel-peer & trailing-behind weights (eliminates binary step-jump limit cycles when
                // two same-gyre giants curve around a basin at fDotOther ~ 0.45-0.60 or pass beside each other's tail!)
                bool sameCircuitFlow = !sameGroup && _usesCircuit[i] && _usesCircuit[j] && (_circuitDir[i] * _circuitDir[j] > 0f);
                float parLo = sameGroup ? 0.25f : (sameCircuitFlow ? 0.15f : 2.0f);
                float parHi = sameGroup ? 0.65f : (sameCircuitFlow ? 0.55f : 2.1f);
                float parallelW = headOn ? 0f : SmoothStep01((fDotOther - parLo) / (parHi - parLo));

                Vector3 headToOther = _pos[j] - _pos[i];
                float headDistSq = headToOther.LengthSquared();
                float headAhead = headDistSq > 1e-6f ? (headToOther / MathF.Sqrt(headDistSq)).Dot(fwd) : aheadDot;
                float behindW = SmoothStep01((fDotOther - 0.15f) / 0.35f) * SmoothStep01((0.05f - headAhead) / 0.40f);

                if (sameGroup && fDotOther > 0.35f && !headOn && aheadDot > 0.22f)
                    followBrake = MathF.Max(followBrake, MathF.Min(0.32f, urgency * 0.48f * parallelW));
                else if (!sameGroup && aheadDot > 0.22f && yieldW >= 0.35f)
                    followBrake = MathF.Max(followBrake, MathF.Min(0.48f, urgency * 0.65f * (1f - behindW)));

                Vector3 lateral = ComputeLateralPassDir(i, j, fwd, away, verticalSplit: true);
                bool peerSettled = (_state[i] != StateBenthicRest && _state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled);
                bool physClose = segD2 < (physSpan * 1.15f) * (physSpan * 1.15f);
                float baseSepGain = peerSettled ? 2.45f : (tight ? 2.35f : 1.60f);
                float parSepGain = tight ? 0.90f : 0.42f;
                float sepGain = baseSepGain + (parSepGain - baseSepGain) * parallelW;
                float behindSepGain = physClose ? 0.55f : 0.12f;
                sepGain += (behindSepGain - sepGain) * behindW;
                sepSum += lateral * (urgency * yieldW * sepGain);

                bool skipBlock = (_state[i] == StateBenthicRest && (_state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled));
                bool sameHeadOn = sameGroup && aheadDot > 0.16f && fDotOther < -0.20f && (tight || urgency > 0.14f);
                if (!skipBlock)
                {
                    float blockW = sameHeadOn ? 1f : ((!sameGroup && yieldW >= 0.35f) ? (1f - parallelW) * (1f - behindW) : 0f);
                    if (blockW > 0.01f)
                    {
                        float ahLo = tight ? -0.35f : -0.15f;
                        float effBlockW = blockW * (sameHeadOn ? 1f : SmoothStep01((aheadDot - ahLo) / 0.35f));
                        if (effBlockW > 0.01f)
                        {
                            blockSum += (-away) * (urgency * yieldW * (tight ? 2.05f : 1.45f) * effBlockW);
                            peakUrg = MathF.Max(peakUrg, urgency * yieldW * (tight ? 1.45f : 1.15f) * effBlockW);
                        }
                    }
                }
            }
        }
    }

    private void ComputeBehaviorGoal(int i, float dt, Vector3 pos, Vector3 fwd, int st, out Vector3 goalDir, out float targetSpeed)
    {
        float len = _lengthM[i];
        targetSpeed = _speedCruise[i];

        if (st == StateExternalTakeover)
        {
            _gaitDrive[i] = 1.15f;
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

    /// <summary>
    /// Churaumi Kuroshio Sea / Planet Zoo 2 Pelagic Racetrack Pure-Pursuit goal:
    /// Projects fish onto the smooth 40-point obstacle-free circuit, advances a velocity-scaled lookahead arc,
    /// applies a safe lateral lane offset and ecological depth stratum wave for long straight glides + sweeping turns.
    /// </summary>
    private Vector3 EvaluatePelagicCircuitGoal(int i, Vector3 pos, Vector3 fwd, float clear)
    {
        Vector2 p2 = new Vector2(pos.X, pos.Z);
        int bestSeg = 0;
        float bestT = 0f;
        float bestDistSq = float.MaxValue;
        for (int k = 0; k < CircuitCount; k++)
        {
            Vector2 a = _circuitPts[k];
            Vector2 b = _circuitPts[(k + 1) % CircuitCount];
            Vector2 ab = b - a;
            float abLenSq = ab.LengthSquared();
            float t = abLenSq > 1e-6f ? Math.Clamp((p2 - a).Dot(ab) / abLenSq, 0f, 1f) : 0f;
            Vector2 c = a + ab * t;
            float d2 = (p2 - c).LengthSquared();
            if (d2 < bestDistSq)
            {
                bestDistSq = d2;
                bestSeg = k;
                bestT = t;
            }
        }

        // Advance along the closed circuit in _circuitDir[i] (+1 CCW or -1 CW) by velocity & span-scaled lookahead
        float maxLook = MathF.Max(0.5f, _circuitPerimeter * 0.24f);
        float lookahead = SafeClamp(_bodySpanM[i] * 0.85f + _speedCruise[i] * 2.6f, MathF.Min(1.8f, maxLook), maxLook);
        int dir = _circuitDir[i] >= 0f ? 1 : -1;
        int seg = bestSeg;
        Vector2 curPt = _circuitPts[seg].Lerp(_circuitPts[(seg + 1) % CircuitCount], bestT);
        float rem = lookahead;
        for (int step = 0; step < CircuitCount && rem > 0f; step++)
        {
            int nextIdx = dir > 0 ? (seg + 1) % CircuitCount : seg;
            Vector2 targetCorner = _circuitPts[nextIdx];
            float d = curPt.DistanceTo(targetCorner);
            if (d >= rem)
            {
                curPt = d > 1e-4f ? curPt + (targetCorner - curPt) * (rem / d) : targetCorner;
                rem = 0f;
                break;
            }
            rem -= d;
            curPt = targetCorner;
            seg = dir > 0 ? nextIdx : (seg + CircuitCount - 1) % CircuitCount;
        }

        // Add subtle safe lateral lane offset inside the navigable corridor so co-inhabiting sharks/mantas stratify,
        // and reserve exact geometric tail-outswing clearance on curved turn arcs so long-tailed giants never sweep tails out of glass!
        Vector2 segA = _circuitPts[seg];
        Vector2 segB = _circuitPts[(seg + 1) % CircuitCount];
        Vector2 segVec = segB - segA;
        float segLenSq = segVec.LengthSquared();
        float segT = segLenSq > 1e-6f ? Math.Clamp((curPt - segA).Dot(segVec) / segLenSq, 0f, 1f) : 0f;
        Vector2 tang = segVec;
        if (dir < 0) tang = -tang;
        float tLen = tang.Length();
        if (tLen > 1e-4f)
        {
            tang /= tLen;
            Vector2 perp = new Vector2(-tang.Y, tang.X);
            int nextSeg = (seg + 1) % CircuitCount;
            float interpClear = _circuitClear[seg] + (_circuitClear[nextSeg] - _circuitClear[seg]) * segT;
            float localClear = MathF.Min(interpClear, SampleContourSdfFastDist2D(curPt));
            float navSpan = MathF.Max(0.6f, _navEffectiveSpan);
            ComputeEffectiveTurnRadii(i, out float rMinCap, out float rCruiseCap);
            float turnRoomBudget = MathF.Max(clear * 1.05f, (navSpan - rMinCap * 2.0f) * 0.46f);

            // Smoothly interpolated circuit curvature (eliminates discrete segment-step wobble along straight legs!)
            float cw0 = SampleCircuitCurvatureWeight(seg);
            float cw1 = SampleCircuitCurvatureWeight(nextSeg);
            float curveWeight = cw0 + (cw1 - cw0) * segT;

            // Geometric tail outswing on a circular turn of radius R: sqrt(R^2 + T^2 - 2*R*T*sin(alpha)) - R
            float tailEff = _tailM[i] * 0.96f;
            float rTurnEst = MathF.Max(0.5f, 0.5f * (rMinCap + rCruiseCap));
            float tailSweepExtra = 0f;
            if (tailEff > 1.2f && curveWeight > 0.05f)
            {
                float sinAlpha = _isColossal[i] ? 0.22f : 0.30f;
                float sweptR = MathF.Sqrt(MathF.Max(0.1f, rTurnEst * rTurnEst + tailEff * tailEff - 2f * rTurnEst * tailEff * sinAlpha));
                tailSweepExtra = MathF.Max(0f, sweptR - rTurnEst) * curveWeight;
            }

            // Reserve generous turn-entry & wingtip margin in spacious basins so colossal giants never overshoot into outer glass
            float turnEntryMargin = _isColossal[i] ? (rMinCap * 0.72f + _halfWidthM[i] * 1.35f) : 0f;
            float straightClear = MathF.Max(clear * 1.15f, MathF.Max(_halfWidthM[i] * 1.32f + 0.45f, MathF.Max(_noseM[i] + 0.45f, turnEntryMargin)));
            float curvedClear = straightClear + tailSweepExtra;
            float maxSafeTrackClear = _navMaxClearance * (tailSweepExtra > 0.5f ? 0.88f : 0.72f);
            float wantTrackClear = MathF.Min(curvedClear, MathF.Min(maxSafeTrackClear, MathF.Max(straightClear, MathF.Max(turnRoomBudget, curvedClear * 0.92f))));
            if (localClear < wantTrackClear)
            {
                Vector2 toSafe = _navSafeCenter - curPt;
                float tsLen = toSafe.Length();
                if (tsLen > 0.2f)
                    curPt += (toSafe / tsLen) * MathF.Min((wantTrackClear - localClear) * 1.10f, tsLen * 0.82f);
            }
            else
            {
                float laneBudget = MathF.Max(0f, (localClear - wantTrackClear) * 0.45f);
                float laneOff = Math.Clamp(_circuitLaneFrac[i] * laneBudget, -laneBudget, laneBudget);
                Vector2 lanePt = curPt + perp * laneOff;
                if (SampleContourSdfFastDist2D(lanePt) > wantTrackClear)
                    curPt = lanePt;
            }
        }

        // Smooth ecological depth stratum wave (blacktips high, hammerheads mid-low, mantas gentle vertical glide)
        float fy = FloorY(curPt.X, curPt.Y);
        float ceilY = _waterline - SafeCeilingClearance(i) - 0.12f;
        float floorY = fy + _ventralM[i] + 0.22f;
        float col = MathF.Max(0.20f, ceilY - floorY);
        float midFrac = 0.5f * (_depthMinFrac[i] + _depthMaxFrac[i]);
        float ampFrac = 0.42f * MathF.Max(0f, _depthMaxFrac[i] - _depthMinFrac[i]);
        float waveRate = _isColossal[i] ? 0.10f : 0.16f;
        float wantFrac = Math.Clamp(midFrac + MathF.Sin(_elapsed * waveRate + _pacePhase[i]) * ampFrac, 0.08f, 0.92f);
        float targetY = SafeClamp(floorY + col * wantFrac, floorY, ceilY);

        Vector3 toAim = new Vector3(curPt.X - pos.X, (targetY - pos.Y) * 0.55f, curPt.Y - pos.Z);
        return toAim.LengthSquared() > 1e-4f ? toAim.Normalized() : fwd;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float SampleCircuitCurvatureWeight(int idx)
    {
        int prevIdx = (idx + CircuitCount - 2) % CircuitCount;
        int nextIdx = (idx + 2) % CircuitCount;
        Vector2 tPrev = _circuitPts[idx] - _circuitPts[prevIdx];
        Vector2 tNext = _circuitPts[nextIdx] - _circuitPts[idx];
        if (tPrev.LengthSquared() <= 1e-4f || tNext.LengthSquared() <= 1e-4f)
            return 0f;
        float dotT = Math.Clamp(tPrev.Normalized().Dot(tNext.Normalized()), -1f, 1f);
        return Math.Clamp((1f - dotT) * 3.2f, 0f, 1f);
    }

    private void ComputeCruiseOrSchoolGoal(int i, float dt, Vector3 pos, Vector3 fwd, int st, out Vector3 goalDir, out float targetSpeed)
    {
        ref readonly var prof = ref _profile[i];
        float len = _lengthM[i];
        Vector3 desired = Vector3.Zero;
        bool rideCircuit = _usesCircuit[i] && _hasCircuit && _count <= 48 && _circuitPerimeter >= len * 2.2f;
        if (rideCircuit)
        {
            Vector3 cDir = EvaluatePelagicCircuitGoal(i, pos, fwd, HardClearance(i));
            desired += cDir * (st == StateSchool ? 1.15f : 1.0f);
        }
        else
        {
            Vector3 toWander = _wanderTarget[i] - pos;
            if (toWander.LengthSquared() > 1e-4f)
                desired += toWander.Normalized() * (st == StateSchool ? 0.35f : 1.0f);
        }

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

        // Ecological vertical depth band or terrain-hugging contour following (circuit cruisers already target exact safe stratum)
        if (!rideCircuit)
        {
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

        float avoidFade = (len >= 0.65f || _cachedAvoidUrgency[i] > 0.45f)
            ? (1f - 0.85f * Math.Clamp((_cachedAvoidUrgency[i] - 0.15f) / 0.85f, 0f, 1f))
            : 1.0f;
        float effSpan = MathF.Max(len, _halfWidthM[i] * 2.4f);
        float baseRadiusMult = grp.SchoolDensity == 2 ? 1.55f : (grp.SchoolDensity == 1 ? 1.85f : (grp.SchoolDensity == 3 ? 2.15f : 2.35f));
        float radiusMult = grpScared ? baseRadiusMult * 0.72f : baseRadiusMult;
        Vector3 toAnchor = grp.AnchorPos - pos;
        float aDist = toAnchor.Length();
        float anchorRadius = MathF.Max(0.42f, MathF.Max(grp.AvgLength, effSpan) * radiusMult);
        if (grp.AnchorVel.LengthSquared() > 1e-4f)
            desired += grp.AnchorVel.Normalized() * (0.48f * avoidFade);
        if (aDist > anchorRadius * 0.85f)
        {
            Vector3 anchorDir = toAnchor / aDist;
            bool circuitLag = _usesCircuit[i] && _hasCircuit && anchorDir.Dot(_forward[i]) < -0.20f;
            if (!circuitLag)
            {
                float aPull = Math.Clamp((aDist - anchorRadius * 0.85f) / MathF.Max(0.35f, anchorRadius), 0f, 1.45f);
                desired += anchorDir * (aPull * sw.AnchorPull * avoidFade);
            }
            else
                targetSpeed *= 0.88f;
        }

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
            float looseBand = MathF.Max(0.26f, MathF.Max(grp.AvgLength, effSpan) * radiusMult);
            if (lDist > looseBand)
            {
                float pull = Math.Clamp((lDist - looseBand) / looseBand, 0f, 1.0f);
                desired += (toLeader / lDist) * (1.05f * pull * avoidFade);
                desired += _forward[leader] * (0.35f * avoidFade);
                targetSpeed = MathF.Min(_speedBurst[i] * 0.82f, MathF.Max(targetSpeed, _speedCruise[i] * (1.0f + 0.42f * pull)));
            }
            else
            {
                desired += _forward[leader] * (0.45f + 0.65f * sw.AlignW);
                targetSpeed = targetSpeed * 0.65f + _speed[leader] * 0.35f;
            }
        }

        if (_cachedNeighborCount[i] > 0)
        {
            desired += _cachedAlign[i] * (0.85f + sw.AlignW * 1.25f);
            float cLen = _cachedCohesion[i].Length();
            // Couzin Zone of Orientation (ZoO): cohesion deadzone strictly exceeds personal separation band
            float baseDead = effSpan * (grpScared ? 0.75f : (grp.SchoolDensity == 2 ? 1.05f : 1.35f));
            float cohDeadzone = MathF.Max(baseDead, _avoidRadius[i] * (grpScared ? 1.85f : 2.55f));
            if (cLen > cohDeadzone)
                desired += (_cachedCohesion[i] / cLen) * (0.20f + sw.CohW * 0.85f) * avoidFade;
        }
    }

    private void UpdateGaitCadence(int i, float dt, int st, float schoolPace, ref float targetSpeed)
    {
        if (_boostTimer[i] > 0f)
            _boostTimer[i] -= dt;

        _pacePhase[i] = (_pacePhase[i] + dt * (MathF.Tau / MathF.Max(4f, _pacePeriod[i]))) % MathF.Tau;

        if (_supportsBurstCoast[i])
        {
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
            _gaitPhase[i] = (_gaitPhase[i] + dt) % _gaitCycleS[i];
            float u = _gaitPhase[i] / _gaitCycleS[i];
            float stroke = 0.5f + 0.5f * MathF.Sin(MathF.Tau * u);
            _gaitDrive[i] = 0.42f + 0.58f * stroke;
            targetSpeed *= (0.65f + 0.62f * stroke);
        }
        else if (!_isObligateRam[i])
        {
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
            float swell = 0.5f + 0.5f * MathF.Sin(_pacePhase[i]);
            bool colossal = _isColossal[i];
            float paceMult = (st == StateSchool) ? schoolPace : (colossal ? (0.86f + 0.26f * swell) : (0.64f + 0.72f * swell));
            _gaitDrive[i] = colossal ? (0.62f + 0.28f * swell) : (0.45f + 0.72f * ((paceMult - 0.60f) / 0.80f));
            targetSpeed *= paceMult;
        }

        // Gravity-coupled propulsion for vertical climbs & negative-buoyancy glides (Wilga & Lauder biomechanics)
        if (st == StateCruise || st == StateSchool || st == StateSurfaceBreathe)
        {
            float p = _pitch[i];
            if (p > 0.05f)
            {
                float climbFrac = Math.Clamp((p - 0.05f) / 0.22f, 0f, 1f);
                _gaitDrive[i] = MathF.Min(1.30f, _gaitDrive[i] + 0.26f * climbFrac);
                targetSpeed *= (1.0f - 0.05f * climbFrac);
            }
            else if (p < -0.05f)
            {
                float diveFrac = Math.Clamp((-p - 0.05f) / 0.22f, 0f, 1f);
                _gaitDrive[i] *= (1.0f - 0.44f * diveFrac);
                targetSpeed *= (1.0f + 0.08f * diveFrac);
            }
        }

        // Slow slightly while carving turns so non-holonomic turn radii stay tight & wall-safe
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

    /// <summary>
    /// Shared predator-flee / gentle-giant-yield capsule evaluation (single source of truth for both
    /// continuous fast-path steering and 24-slot Context Steering — eliminates copy-paste drift!).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private bool TryEvaluateThreatOrYield(
        int i, int j, int myGroup, int myTrophic, Vector3 pos, Vector3 fwd, float len,
        out Vector3 awayDir, out float urgency, out bool isPredThreat)
    {
        awayDir = Vector3.Zero;
        urgency = 0f;
        isPredThreat = false;
        if (j == i || (myGroup >= 0 && _groupIndex[j] == myGroup))
            return false;

        float gLen = _lengthM[j];
        float effFlee = EffectiveFleeRadius(j);
        isPredThreat = effFlee > 0f && myTrophic >= 0 && myTrophic <= 1
                       && ((myTrophic == 0 && _trophic[j] >= 2) || (gLen >= len * 1.65f && _trophic[j] >= 2));
        bool isGentleYield = !isPredThreat && _yieldRadius[j] > 0f && gLen >= len * 1.45f && _state[i] != StateBenthicRest;
        if (!isPredThreat && !isGentleYield)
            return false;

        float baseR = isPredThreat ? effFlee : _yieldRadius[j];
        float repulseRadius = MathF.Min(MathF.Max(baseR + _collisionRadius[i] + _halfWidthM[j] * 0.65f, len * 1.2f), MathF.Max(_visionRadius[i], baseR + _halfWidthM[j]) + 0.6f);
        Vector3 gPos = _pos[j];
        float speedStretch = isPredThreat ? _speed[j] * 0.95f : _speed[j] * 0.55f;
        float broadR = repulseRadius + gLen * 0.65f + speedStretch;
        if (pos.DistanceSquaredTo(gPos) >= broadR * broadR)
            return false;

        Vector3 toThreat = gPos - pos;
        float rawDistSq = toThreat.LengthSquared();
        if (rawDistSq > (repulseRadius * 0.85f) * (repulseRadius * 0.85f) && rawDistSq > 1e-6f)
        {
            if ((toThreat / MathF.Sqrt(rawDistSq)).Dot(fwd) < _fovCos[i])
                return false;
        }

        Vector3 gFwd = _forward[j];
        Vector3 segA = gPos - gFwd * _tailM[j];
        Vector3 segB = gPos + gFwd * (_noseM[j] + speedStretch);
        Vector3 ab = segB - segA;
        float t = Math.Clamp((pos - segA).Dot(ab) / MathF.Max(1e-5f, ab.LengthSquared()), 0f, 1f);
        Vector3 away = pos - (segA + ab * t);
        float distSq = away.LengthSquared();
        if (distSq >= repulseRadius * repulseRadius || distSq < 1e-10f)
            return false;

        float dist = MathF.Sqrt(distSq);
        awayDir = away / dist;
        urgency = 1f - (dist / repulseRadius);

        // If caught directly ahead of an oncoming giant/predator, sidestep perpendicular + over/under out of its corridor
        if (awayDir.Dot(gFwd) > 0.45f)
        {
            Vector3 gRight = gFwd.Cross(Vector3.Up);
            if (gRight.LengthSquared() > 1e-4f)
            {
                gRight = gRight.Normalized();
                float latSide = (pos - gPos).Dot(gRight);
                float sgn = MathF.Abs(latSide) > 0.12f ? MathF.Sign(latSide) : _passSide[i];
                float vSide = (_waterline - _baseFloorY) > gLen * 0.45f ? (pos.Y >= gPos.Y ? 0.32f : -0.32f) : 0f;
                awayDir = (gRight * sgn + new Vector3(0f, vSide, 0f) + awayDir * 0.30f).Normalized();
            }
        }
        return true;
    }

    private Vector3 EvaluateThreatAndYieldContinuous(int i, Vector3 pos, Vector3 fwd, float len)
    {
        Vector3 repulse = Vector3.Zero;
        int myGroup = _groupIndex[i];
        int myTrophic = _trophic[i];
        for (int tIdx = 0; tIdx < _threatCount; tIdx++)
        {
            int j = _threatIndices[tIdx];
            if (!TryEvaluateThreatOrYield(i, j, myGroup, myTrophic, pos, fwd, len, out Vector3 awayDir, out float urgency, out bool isPredThreat))
                continue;

            if (isPredThreat)
                TriggerPredatorFearResponse(i, myGroup, awayDir, urgency);
            if (urgency > 0.22f)
                _cachedAvoidUrgency[i] = MathF.Max(_cachedAvoidUrgency[i], urgency * (isPredThreat ? 1.0f : 0.88f));

            repulse += awayDir * (urgency * (isPredThreat ? 2.2f : 1.35f));
        }
        return repulse;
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
}
