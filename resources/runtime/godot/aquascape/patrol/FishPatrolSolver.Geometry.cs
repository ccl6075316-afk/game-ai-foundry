using Godot;
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

/// <summary>
/// Tank 2D/3D analytic water SDF, bilinear substrate heightfield, arched passages, prop OBBs, and safe-point pickers.
/// </summary>
public partial class FishPatrolSolver
{
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float HardClearance(int i)
    {
        if (i < 0) return 0.16f;
        // Scale clearance proportionally to BOTH fish length AND true lateral wingspan (protects humpback flippers, manta wings, etc.)
        float natural = MathF.Max(0.06f, MathF.Max(_lengthM[i] * 0.24f, _halfWidthM[i] * 1.04f));
        float maxCap = MathF.Min(_tankSpan * 0.26f, (_waterline - _baseFloorY) * 0.34f);
        return MathF.Min(natural, MathF.Max(0.05f, maxCap));
    }

    /// <summary>
    /// Unified 3-tier biological waterline clearance (Single Source of Truth inside solver):
    /// Tier 0 (Submerged): full dorsal fin + pitch tail/nose swing + bank wingtip strictly below wave trough.
    /// Tier 1 (FinSkim): trunk strictly submerged; dorsal fin tip may lightly skim meniscus (<= min(15% dorsal, 0.12m)).
    /// Tier 2 (AirBreather): snout/blowhole may kiss meniscus during StateSurfaceBreathe; otherwise obeys Tier 0/1.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float SafeCeilingClearance(int i)
    {
        float waterCol = MathF.Max(0.25f, _waterline - _baseFloorY);
        if (i < 0) return MathF.Min(0.16f, waterCol * 0.20f);
        float dorsal = _dorsalM[i];
        int tier = _surfaceTier[i];
        if (tier == SurfaceTierAirBreather && _state[i] == StateSurfaceBreathe)
            return MathF.Min(MathF.Max(0.05f, dorsal * 0.45f), waterCol * 0.28f);

        float pitchTailLift = MathF.Max(0f, -_forward[i].Y) * _tailM[i] * 0.84f;
        float pitchNoseLift = MathF.Max(0f, _forward[i].Y) * _noseM[i] * 0.80f;
        float bankWingLift = MathF.Abs(MathF.Sin(_bankRoll[i])) * _halfWidthM[i] * 0.74f;
        float poseLift = MathF.Max(pitchTailLift, pitchNoseLift) + bankWingLift;

        float needed;
        if (tier == SurfaceTierFinSkim)
        {
            // Keep trunk strictly underwater (>= 0.06m below wave trough); only the dorsal fin tip may gently skim
            float finTipAllow = MathF.Min(dorsal * 0.15f, 0.12f);
            float trunkClear = dorsal * 0.68f + 0.06f;
            needed = MathF.Max(trunkClear, dorsal - finTipAllow) + poseLift;
        }
        else
        {
            needed = dorsal + poseLift + 0.06f;
        }
        return MathF.Min(needed, MathF.Max(0.06f, waterCol * 0.46f));
    }

    /// <summary>
    /// Precomputes the true mid-water navigable open-water basin (using Largest Inscribed Free Rectangle so
    /// giant back cliffs & dry tunnels are cleanly excluded!) and a smooth 40-point closed stadium racetrack
    /// circuit (Churaumi Kuroshio Sea / Planet Zoo 2 perimeter circuit). Runs once per ConfigureTank/SetProps (~0.15ms).
    /// </summary>
    private void RebuildNavigableCircuit()
    {
        _hasCircuit = false;
        _circuitPerimeter = 0f;
        _navSafeCenter = _box.GetCenter();
        _navMaxClearance = _tankSpan * 0.45f;
        _navEffectiveSpan = _tankSpan;

        float waterH = MathF.Max(0.30f, _waterline - _baseFloorY);
        float midY = _baseFloorY + waterH * 0.56f;
        const int GridN = 28;
        int stride = GridN + 1;
        float stepX = _box.Size.X / GridN;
        float stepZ = _box.Size.Y / GridN;

        float maxClear = -1e6f;
        Vector2 bestCenter = _box.GetCenter();
        Span<float> gridSdf = stackalloc float[stride * stride];
        for (int gz = 0; gz <= GridN; gz++)
        {
            float wz = _box.Position.Y + gz * stepZ;
            int row = gz * stride;
            for (int gx = 0; gx <= GridN; gx++)
            {
                float wx = _box.Position.X + gx * stepX;
                float s = SampleWaterSdfSplit(new Vector3(wx, midY, wz), 0f, false, -1f, true, out _, out _);
                gridSdf[row + gx] = s;
                if (s > maxClear)
                {
                    maxClear = s;
                    bestCenter = new Vector2(wx, wz);
                }
            }
        }

        _navSafeCenter = bestCenter;
        _navMaxClearance = MathF.Max(0.15f, maxClear);
        if (maxClear < 0.75f)
            return;

        // Find the Largest Inscribed Open-Water Rectangle where EVERY cell has sdf >= openThresh.
        // This guarantees back cliffs (e.g. tank-07, tank-11) & central tunnels are NEVER crossed by the stadium!
        float openThresh = MathF.Max(0.45f, MathF.Min(maxClear * 0.24f, 1.55f));
        Span<int> heights = stackalloc int[stride];
        heights.Clear();

        float bestScore = -1f;
        float minX = 0f, maxX = 0f, minZ = 0f, maxZ = 0f;
        for (int gz = 0; gz <= GridN; gz++)
        {
            int row = gz * stride;
            for (int gx = 0; gx <= GridN; gx++)
                heights[gx] = gridSdf[row + gx] >= openThresh ? heights[gx] + 1 : 0;

            for (int x0 = 0; x0 <= GridN; x0++)
            {
                int minH = heights[x0];
                if (minH < 2) continue;
                for (int x1 = x0 + 1; x1 <= GridN; x1++)
                {
                    if (heights[x1] < minH) minH = heights[x1];
                    if (minH < 2) break;
                    float w = (x1 - x0) * stepX;
                    float d = (minH - 1) * stepZ;
                    // Score favors large unobstructed basins with healthy turning width (never a thin 1m corridor!)
                    float minDim = MathF.Min(w, d);
                    float score = w * d * (0.35f + MathF.Min(minDim, 12f) * 0.25f);
                    if (score > bestScore)
                    {
                        bestScore = score;
                        minX = _box.Position.X + x0 * stepX;
                        maxX = _box.Position.X + x1 * stepX;
                        maxZ = _box.Position.Y + gz * stepZ;
                        minZ = _box.Position.Y + (gz - minH + 1) * stepZ;
                    }
                }
            }
        }
        if (bestScore <= 0f)
            return;

        float openW = maxX - minX;
        float openD = maxZ - minZ;
        // True navigable span = open rectangle minor axis + 2 * openThresh margin (exact match for bare tanks!)
        _navEffectiveSpan = MathF.Max(0.6f, MathF.Min(_tankSpan, MathF.Min(openW, openD) + openThresh * 2.0f));

        // Only construct a pelagic racetrack circuit when the inscribed open basin has meaningful cruising extent
        if (MathF.Max(openW, openD) < 4.5f || MathF.Min(openW, openD) < 1.8f || maxClear < 1.05f)
            return;

        float cx = 0.5f * (minX + maxX);
        float cz = 0.5f * (minZ + maxZ);
        // Keep the stadium track comfortably inside the inscribed open rectangle (leaving margin for large tails/wings)
        float margin = MathF.Min(MathF.Min(openW, openD) * 0.14f, MathF.Max(0.35f, maxClear * 0.18f));
        float hx = MathF.Max(0.6f, openW * 0.5f - margin);
        float hz = MathF.Max(0.5f, openD * 0.5f - margin);

        // True rounded-stadium racetrack: crisp straight viewing legs + wide semicircular end turns!
        bool alongX = hx >= hz;
        float major = alongX ? hx : hz;
        float minor = alongX ? hz : hx;
        float rArc = MathF.Max(0.5f, minor);
        float straightHalf = MathF.Max(0.25f, major - rArc);
        float straightLen = straightHalf * 2f;
        float arcLen = MathF.PI * rArc;
        float totalLen = 2f * straightLen + 2f * arcLen;

        for (int k = 0; k < CircuitCount; k++)
        {
            float dist = (k / (float)CircuitCount) * totalLen;
            float lx, lz;
            if (dist < straightLen)
            {
                // Front panoramic viewing leg (+minor side, going -major -> +major)
                lx = -straightHalf + dist;
                lz = rArc;
            }
            else if (dist < straightLen + arcLen)
            {
                // Right semicircular turn (+major end)
                float a = MathF.PI * 0.5f - ((dist - straightLen) / arcLen) * MathF.PI;
                lx = straightHalf + MathF.Cos(a) * rArc;
                lz = MathF.Sin(a) * rArc;
            }
            else if (dist < 2f * straightLen + arcLen)
            {
                // Back safe return leg (-minor side, going +major -> -major, strictly clear of back cliffs!)
                lx = straightHalf - (dist - straightLen - arcLen);
                lz = -rArc;
            }
            else
            {
                // Left semicircular turn (-major end)
                float a = -MathF.PI * 0.5f - ((dist - 2f * straightLen - arcLen) / arcLen) * MathF.PI;
                lx = -straightHalf + MathF.Cos(a) * rArc;
                lz = MathF.Sin(a) * rArc;
            }
            _circuitPts[k] = alongX ? new Vector2(cx + lx, cz + lz) : new Vector2(cx + lz, cz + lx);
        }

        // Light obstacle push ONLY on points that dip below openThresh (preserves crisp straight viewing legs!)
        float wantClear = MathF.Max(0.45f, openThresh);
        Span<Vector2> tmp = stackalloc Vector2[CircuitCount];
        bool anyPushed = false;
        for (int iter = 0; iter < 4; iter++)
        {
            anyPushed = false;
            for (int k = 0; k < CircuitCount; k++)
            {
                Vector2 pt = _circuitPts[k];
                float sdf = SampleWaterSdfInternal(new Vector3(pt.X, midY, pt.Y), 0f, false, out Vector3 grad, false, false, -1f, true);
                if (sdf < wantClear)
                {
                    Vector2 g2 = new Vector2(grad.X, grad.Z);
                    float gl = g2.Length();
                    if (gl > 1e-4f)
                    {
                        pt += (g2 / gl) * MathF.Min(wantClear - sdf, 0.85f) * 0.70f;
                        anyPushed = true;
                    }
                }
                tmp[k] = pt;
            }
            if (!anyPushed) break;
            for (int k = 0; k < CircuitCount; k++)
            {
                Vector2 prev = tmp[(k + CircuitCount - 1) % CircuitCount];
                Vector2 next = tmp[(k + 1) % CircuitCount];
                _circuitPts[k] = prev * 0.18f + tmp[k] * 0.64f + next * 0.18f;
            }
        }

        float perim = 0f;
        float minPtClear = float.MaxValue;
        for (int k = 0; k < CircuitCount; k++)
        {
            Vector2 pt = _circuitPts[k];
            float c = SampleWaterSdfSplit(new Vector3(pt.X, midY, pt.Y), 0f, false, -1f, true, out _, out _);
            _circuitClear[k] = c;
            if (c < minPtClear) minPtClear = c;
            perim += pt.DistanceTo(_circuitPts[(k + 1) % CircuitCount]);
        }

        if (minPtClear >= 0.30f && perim >= 6.0f)
        {
            _circuitPerimeter = perim;
            _hasCircuit = true;
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public float FloorY(float x, float z)
    {
        if (_bareSubstrate) return 0.04f;
        if (_heights.Length == 0) return _baseFloorY;
        float u = Math.Clamp((x - _box.Position.X) / MathF.Max(1e-4f, _box.Size.X), 0f, 1f) * _heightGrid;
        float v = Math.Clamp((z - _box.Position.Y) / MathF.Max(1e-4f, _box.Size.Y), 0f, 1f) * _heightGrid;
        int ix = Math.Min((int)MathF.Floor(u), _heightGrid - 1);
        int iz = Math.Min((int)MathF.Floor(v), _heightGrid - 1);
        float fx = u - ix;
        float fz = v - iz;
        int stride = _heightGrid + 1;
        int idx = iz * stride + ix;
        float lo = _heights[idx] + (_heights[idx + 1] - _heights[idx]) * fx;
        float hi = _heights[idx + stride] + (_heights[idx + stride + 1] - _heights[idx + stride]) * fx;
        float h = lo + (hi - lo) * fz;
        return Math.Clamp(_baseFloorY + h * _waterline, 0.005f, _waterline * 0.76f);
    }

    /// <summary>
    /// Analytic signed distance from a 3D point to the nearest solid boundary (tank polygon walls,
    /// waterline, sculpted sand floor, viewing passage dry tunnel, and dynamic prop OBBs).
    /// Positive = inside safe water with margin >= clearance; Negative = violating boundary.
    /// grad points inward toward safer water.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector3 FloorNormal(float x, float z)
    {
        if (_bareSubstrate || _heights.Length == 0) return Vector3.Up;
        float eps = 0.22f;
        float hx0 = FloorY(x - eps, z);
        float hx1 = FloorY(x + eps, z);
        float hz0 = FloorY(x, z - eps);
        float hz1 = FloorY(x, z + eps);
        float dYdX = (hx1 - hx0) / (2f * eps);
        float dYdZ = (hz1 - hz0) / (2f * eps);
        return new Vector3(-dYdX, 1f, -dYdZ).Normalized();
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float SafeClamp(float v, float lo, float hi)
    {
        if (lo > hi) return 0.5f * (lo + hi);
        return Math.Clamp(v, lo, hi);
    }

    private Vector3 PickFlatSandSpot(int i)
    {
        float clear = HardClearance(i);
        // Reserve full horizontal body-envelope clearance so resting fish (nurse shark, halibut, catfish)
        // never settle with their tails poking through glass or approach nose-first into walls!
        float spotClear = MathF.Min(MathF.Max(clear + 0.18f, _tailM[i] * 0.85f + 0.16f), MathF.Max(clear + 0.18f, _navEffectiveSpan * 0.34f));
        float belly = _ventralM[i];
        float spanCheck = MathF.Max(0.25f, _lengthM[i] * 0.42f);
        Vector3 best = new Vector3(_pos[i].X, FloorY(_pos[i].X, _pos[i].Z) + belly + 0.005f, _pos[i].Z);
        float bestScore = -1e6f;

        // Also pick runway landing spots further ahead (3.5-8m) for smooth shallow glide-slope landings!
        for (int t = 0; t < 24; t++)
        {
            float x, z;
            if (t < 10)
            {
                Vector2 fwdXZ = new Vector2(_forward[i].X, _forward[i].Z);
                if (fwdXZ.LengthSquared() < 1e-4f) fwdXZ = Vector2.Right;
                else fwdXZ = fwdXZ.Normalized();
                float a = RandRange(ref _rng[i], -0.65f, 0.65f);
                float ca = MathF.Cos(a), sa = MathF.Sin(a);
                Vector2 dir = new Vector2(fwdXZ.X * ca - fwdXZ.Y * sa, fwdXZ.X * sa + fwdXZ.Y * ca);
                float d = RandRange(ref _rng[i], MathF.Max(3.2f, _lengthM[i] * 2.2f), MathF.Max(5.5f, _tankSpan * 0.85f));
                x = SafeClamp(_pos[i].X + dir.X * d, _box.Position.X + spotClear, _box.End.X - spotClear);
                z = SafeClamp(_pos[i].Z + dir.Y * d, _box.Position.Y + spotClear, _box.End.Y - spotClear);
            }
            else
            {
                x = _box.Position.X + _box.Size.X * RandRange(ref _rng[i], 0.18f, 0.82f);
                z = _box.Position.Y + _box.Size.Y * RandRange(ref _rng[i], 0.18f, 0.82f);
            }

            float fy = FloorY(x, z);
            // Check full horizontal body-envelope clearance (no walls, tunnels, or hard rocks overlapping head OR tail!)
            Vector3 probe = new Vector3(x, fy + MathF.Max(0.32f, belly + 0.18f), z);
            float sdf = SampleWaterSdfDistOnly(probe, spotClear, false, -1f, true);
            if (sdf < 0.06f) continue;

            // Measure flatness over the fish's body footprint
            float f1 = FloorY(x + spanCheck, z);
            float f2 = FloorY(x - spanCheck, z);
            float f3 = FloorY(x, z + spanCheck);
            float f4 = FloorY(x, z - spanCheck);
            float maxSlope = MathF.Max(MathF.Max(MathF.Abs(f1 - fy), MathF.Abs(f2 - fy)),
                                       MathF.Max(MathF.Abs(f3 - fy), MathF.Abs(f4 - fy))) / spanCheck;
            if (maxSlope > 0.24f) continue;

            // Avoid landing right on top of another settled resting fish
            float crowdPenalty = 0f;
            for (int j = 0; j < _count; j++)
            {
                if (j == i) continue;
                if (_state[j] == StateBenthicRest)
                {
                    float minGap = (_lengthM[i] + _lengthM[j]) * 0.72f + 0.25f;
                    Vector3 refPos = _restSubPhase[j] == RestSettled ? GetBodyCenter(j) : _homePos[j];
                    float dj = new Vector2(x - refPos.X, z - refPos.Z).Length();
                    if (dj < minGap) crowdPenalty += (minGap - dj) * 5.0f;
                }
            }

            float dist = new Vector2(x - _pos[i].X, z - _pos[i].Z).Length();
            float score = (0.25f - maxSlope) * 14.0f + MathF.Min(sdf, 1.2f) * 2.0f - MathF.Abs(dist - 3.2f) * 0.22f - crowdPenalty;
            if (score > bestScore)
            {
                bestScore = score;
                best = new Vector3(x, fy + belly + 0.005f, z);
            }
        }
        return best;
    }

    private int FindBestHardPropIndex(Vector3 nearPos)
    {
        int best = -1;
        float bestD = float.MaxValue;
        for (int k = 0; k < _props.Length; k++)
        {
            if (_props[k].Soft) continue;
            float d = nearPos.DistanceSquaredTo(_props[k].Center);
            if (d < bestD) { bestD = d; best = k; }
        }
        return best;
    }

    private Vector3 ComputeReefCrestTarget(int propIdx, ref uint rng, float curY = -1f)
    {
        if (propIdx < 0 || propIdx >= _props.Length)
            return new Vector3(_box.GetCenter().X, _waterline * 0.55f, _box.GetCenter().Y);
        ref readonly var obs = ref _props[propIdx];
        Vector2 tankCenter = _box.GetCenter();
        Vector3 best = obs.Center + Vector3.Up * (obs.HalfExtents.Y + 0.35f);
        float bestScore = -1e6f;
        for (int t = 0; t < 12; t++)
        {
            float a = RandRange(ref rng, 0f, MathF.Tau);
            float r = MathF.Max(obs.HalfExtents.X, obs.HalfExtents.Z) * RandRange(ref rng, 0.35f, 1.35f) + 0.25f;
            float cx = obs.Center.X + MathF.Cos(a) * r;
            float cz = obs.Center.Z + MathF.Sin(a) * r;
            float fy = FloorY(cx, cz);
            float col = MathF.Max(0.25f, _waterline - fy);
            float yMin = MathF.Max(fy + 0.24f, obs.Center.Y - obs.HalfExtents.Y * 0.55f);
            float yMax = MathF.Min(_waterline - 0.22f, MathF.Max(obs.Center.Y + obs.HalfExtents.Y + 0.55f, fy + col * 0.86f));
            float yTop = RandRange(ref rng, yMin, MathF.Max(yMin + 0.12f, yMax));
            Vector3 cand = new Vector3(cx, yTop, cz);
            if (SampleWaterSdfDistOnly(cand, 0.14f, false) < 0.04f) continue;
            // Mildly favor outer/flank reef sides & 3D vertical variety over staying on one flat layer
            float outerR = new Vector2(cx - tankCenter.X, cz - tankCenter.Y).Length();
            float vertVar = curY >= 0f ? MathF.Min(MathF.Abs(yTop - curY), col * 0.55f) * 2.35f : 0f;
            float s = MathF.Min(outerR, _tankSpan * 0.48f) * 0.45f + vertVar + RandRange(ref rng, 0f, 1.2f);
            if (s > bestScore) { bestScore = s; best = cand; }
        }
        return ProjectIntoSafeWater(best, 0.14f, -1);
    }

    private void AssignHomeProp(int i)
    {
        if (_props.Length == 0)
        {
            _homePropIdx[i] = -1;
            return;
        }
        int bestIdx = -1;
        float bestScore = -1e6f;
        ref readonly var prof = ref _profile[i];
        for (int k = 0; k < _props.Length; k++)
        {
            if (_props[k].Soft) continue;
            float vol = _props[k].HalfExtents.X * _props[k].HalfExtents.Y * _props[k].HalfExtents.Z;
            float dist = _pos[i].DistanceTo(_props[k].Center);
            float sizePref = prof.PreferLargeProp
                ? MathF.Min(vol, 4.0f) * 1.4f
                : MathF.Min(_props[k].HalfExtents.Y, 1.8f) * 0.6f;
            float jitterBias = RandRange(ref _rng[i], 0f, 1.8f);
            float score = sizePref - dist * 0.18f + jitterBias;
            if (score > bestScore)
            {
                bestScore = score;
                bestIdx = k;
            }
        }
        if (bestIdx < 0) bestIdx = 0;
        _homePropIdx[i] = bestIdx;
    }

    /// <summary>
    /// Samples an obstacle-free destination around a reef prop driven purely by TagBehaviorProfile:
    /// - PropModeHomeTether: stays around its own home coral/rock.
    /// - PropModeCrossProps: actively avoids the rock right next to the fish & prefers a different cross-tank rock!
    /// Falls back cleanly to open-water PickSafePoint in bare tanks.
    /// </summary>
    private Vector3 PickPropTarget(int i, int preferredPropIdx)
    {
        if (_props.Length == 0)
            return PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);

        ref readonly var prof = ref _profile[i];
        float clear = HardClearance(i);
        float len = _lengthM[i];

        // Non-tethered reef/cover species naturally mix reef-visiting legs with outer open-water & front-glass sweeps
        // (eliminates artificial central-courtyard clustering between perimeter rocks!)
        if (preferredPropIdx < 0 && prof.PropMode == PropModeCrossProps)
        {
            float openSweepChance = prof.PreferLargeProp ? 0.30f : (prof.HoverWeight < 0.25f ? 0.52f : 0.40f);
            if (NextRand(ref _rng[i]) < openSweepChance)
                return PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
        }

        int propIdx = preferredPropIdx;
        if (propIdx < 0 || propIdx >= _props.Length || _props[propIdx].Soft)
        {
            int hardCount = 0;
            int nearestHard = -1;
            float nearestDist = float.MaxValue;
            for (int k = 0; k < _props.Length; k++)
            {
                if (_props[k].Soft) continue;
                hardCount++;
                float d = _pos[i].DistanceTo(_props[k].Center);
                if (d < nearestDist) { nearestDist = d; nearestHard = k; }
            }
            if (hardCount == 0)
                return PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);

            // Actively choose a DIFFERENT rock across the tank (never repeatedly bounce on the same rock!)
            int bestProp = -1;
            float bestPScore = -1e6f;
            for (int k = 0; k < _props.Length; k++)
            {
                if (_props[k].Soft) continue;
                float d = _pos[i].DistanceTo(_props[k].Center);
                float samePenalty = 0f;
                if (hardCount >= 2 && (k == nearestHard || k == _lastPropIdx[i]))
                    samePenalty = -5.5f;
                float distBonus = prof.PreferFarProp
                    ? MathF.Min(d, _tankSpan * 0.90f) * 1.15f
                    : MathF.Min(d, _tankSpan * 0.55f) * 0.30f;
                float vol = _props[k].HalfExtents.X * _props[k].HalfExtents.Y * _props[k].HalfExtents.Z;
                float sizeBonus = prof.PreferLargeProp ? MathF.Min(vol, 4.0f) * 0.55f : 0f;
                float s = distBonus + sizeBonus + samePenalty + RandRange(ref _rng[i], 0f, 1.45f);
                if (s > bestPScore) { bestPScore = s; bestProp = k; }
            }
            propIdx = bestProp >= 0 ? bestProp : 0;
            _lastPropIdx[i] = propIdx;
        }

        ref readonly var obs = ref _props[propIdx];
        Vector3 best = _pos[i];
        float bestScore = -1e6f;

        float standoffMin = clear + prof.PropStandoffMin;
        float standoffMax = clear + MathF.Max(prof.PropStandoffMax, len * (prof.PreferLargeProp ? 0.55f : 0.40f));

        for (int t = 0; t < 20; t++)
        {
            float ang = RandRange(ref _rng[i], 0f, MathF.Tau);
            float ca = MathF.Cos(ang), sa = MathF.Sin(ang);
            float standoff = RandRange(ref _rng[i], standoffMin, standoffMax);

            Vector3 localPos;
            if (prof.PropYBias == PropYBiasCrest)
            {
                float topLift = obs.HalfExtents.Y + RandRange(ref _rng[i], standoffMin * 0.5f, standoffMax * 1.15f);
                float rx = ca * (obs.HalfExtents.X + standoff * 0.75f);
                float rz = sa * (obs.HalfExtents.Z + standoff * 0.75f);
                localPos = new Vector3(rx, MathF.Min(topLift, obs.HalfExtents.Y + 0.95f), rz);
            }
            else
            {
                float rx = ca * (obs.HalfExtents.X + standoff);
                float rz = sa * (obs.HalfExtents.Z + standoff);
                float yBand = prof.PropYBias == PropYBiasLow
                    ? RandRange(ref _rng[i], -obs.HalfExtents.Y * 0.55f, obs.HalfExtents.Y * 0.92f)
                    : RandRange(ref _rng[i], -obs.HalfExtents.Y * 0.35f, obs.HalfExtents.Y * 0.95f);
                localPos = new Vector3(rx, yBand, rz);
            }

            Vector3 cand = obs.Center + obs.AxisX * localPos.X + obs.AxisY * localPos.Y + obs.AxisZ * localPos.Z;
            float fy = FloorY(cand.X, cand.Z);
            float col = MathF.Max(0.25f, _waterline - fy);
            // Cross-prop reef cruisers & crevice explorers also glide within their full ecological depth band over coral tops!
            if (prof.PropMode == PropModeCrossProps && t < (prof.PropYBias == PropYBiasLow ? 8 : 10))
                cand.Y = fy + col * RandRange(ref _rng[i], _depthMinFrac[i], _depthMaxFrac[i]);
            cand.Y = SafeClamp(cand.Y, fy + _ventralM[i] + 0.14f, _waterline - MathF.Max(0.22f, clear * 0.85f));

            float sdf = SampleWaterSdfDistOnly(cand, clear, false);
            if (sdf < 0.05f) continue;

            float dist = cand.DistanceTo(_pos[i]);
            float minMove = prof.PropMode == PropModeHomeTether ? 0.28f : MathF.Max(0.85f, len * 1.1f);
            if (dist < minMove) continue;

            // Remove center-courtyard SDF/sightline bias: once cand is obstacle-free (sdf >= 0.05),
            // allow outer/flank/front-glass sides of every rock instead of always picking the center-facing edge!
            Vector2 tankCenter = _box.GetCenter();
            float outerR = new Vector2(cand.X - tankCenter.X, cand.Z - tankCenter.Y).Length();
            float outerBonus = prof.PropMode == PropModeCrossProps ? MathF.Min(outerR, _tankSpan * 0.48f) * 0.48f : 0f;
            float comfortSdf = MathF.Min(sdf, 0.22f) * 1.2f;
            float vertBonus = prof.PropMode == PropModeCrossProps ? MathF.Min(MathF.Abs(cand.Y - _pos[i].Y), col * 0.50f) * 1.75f : 0f;
            float score = comfortSdf + outerBonus + vertBonus + RandRange(ref _rng[i], 0f, 1.35f);
            if (score > bestScore)
            {
                bestScore = score;
                best = cand;
            }
        }

        if (bestScore < -1e5f)
            return PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
        return best;
    }

    public float GetNearestHardPropDistance(Vector3 p)
    {
        float best = float.MaxValue;
        for (int k = 0; k < _props.Length; k++)
        {
            ref readonly var obs = ref _props[k];
            if (obs.Soft) continue;
            Vector3 rel = p - obs.Center;
            float qx = MathF.Max(MathF.Abs(rel.Dot(obs.AxisX)) - obs.HalfExtents.X, 0f);
            float qy = MathF.Max(MathF.Abs(rel.Dot(obs.AxisY)) - obs.HalfExtents.Y, 0f);
            float qz = MathF.Max(MathF.Abs(rel.Dot(obs.AxisZ)) - obs.HalfExtents.Z, 0f);
            float d = MathF.Sqrt(qx * qx + qy * qy + qz * qz);
            if (d < best) best = d;
        }
        return best;
    }

    public float SampleWaterSdf(Vector3 p, float clearance, bool includeSoft)
    {
        return SampleWaterSdfInternal(p, clearance, includeSoft, out _, false, true);
    }

    private void BakeContourSdfGrid()
    {
        int stride = ContourGridRes + 1;
        int total = stride * stride;
        if (_contourSdfGrid.Length != total)
        {
            _contourSdfGrid = new float[total];
            _contourGradGrid = new Vector2[total];
        }
        float fullW = _box.Size.X + ContourGridPad * 2f;
        float fullH = _box.Size.Y + ContourGridPad * 2f;
        for (int gz = 0; gz <= ContourGridRes; gz++)
        {
            float wz = _gridOrigin.Y + fullH * ((float)gz / ContourGridRes);
            int row = gz * stride;
            for (int gx = 0; gx <= ContourGridRes; gx++)
            {
                float wx = _gridOrigin.X + fullW * ((float)gx / ContourGridRes);
                _contourSdfGrid[row + gx] = PolygonSignedDistanceExact2D(new Vector2(wx, wz), out Vector2 g);
                _contourGradGrid[row + gx] = g;
            }
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float SampleContourSdfFast2D(Vector2 p, out Vector2 inwardGrad)
    {
        if (_contourSdfGrid.Length == 0)
            return PolygonSignedDistanceExact2D(p, out inwardGrad);

        float u = (p.X - _gridOrigin.X) * _invGridW;
        float v = (p.Y - _gridOrigin.Y) * _invGridH;
        if (u <= 0f || u >= 1f || v <= 0f || v >= 1f)
            return PolygonSignedDistanceExact2D(p, out inwardGrad);

        float gx = u * ContourGridRes;
        float gz = v * ContourGridRes;
        int ix = Math.Min((int)gx, ContourGridRes - 1);
        int iz = Math.Min((int)gz, ContourGridRes - 1);
        float fx = gx - ix;
        float fz = gz - iz;
        int stride = ContourGridRes + 1;
        int idx = iz * stride + ix;

        float d00 = _contourSdfGrid[idx];
        float d10 = _contourSdfGrid[idx + 1];
        float d01 = _contourSdfGrid[idx + stride];
        float d11 = _contourSdfGrid[idx + stride + 1];
        float sdf = (d00 + (d10 - d00) * fx) * (1f - fz) + (d01 + (d11 - d01) * fx) * fz;

        Vector2 g00 = _contourGradGrid[idx];
        Vector2 g10 = _contourGradGrid[idx + 1];
        Vector2 g01 = _contourGradGrid[idx + stride];
        Vector2 g11 = _contourGradGrid[idx + stride + 1];
        Vector2 g = (g00 + (g10 - g00) * fx) * (1f - fz) + (g01 + (g11 - g01) * fx) * fz;
        float gLenSq = g.LengthSquared();
        inwardGrad = gLenSq > 1e-6f ? g / MathF.Sqrt(gLenSq) : g00;
        return sdf;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float SampleContourSdfFastDist2D(Vector2 p)
    {
        if (_contourSdfGrid.Length == 0)
            return PolygonSignedDistanceExact2D(p, out _);

        float u = (p.X - _gridOrigin.X) * _invGridW;
        float v = (p.Y - _gridOrigin.Y) * _invGridH;
        if (u <= 0f || u >= 1f || v <= 0f || v >= 1f)
            return PolygonSignedDistanceExact2D(p, out _);

        float gx = u * ContourGridRes;
        float gz = v * ContourGridRes;
        int ix = Math.Min((int)gx, ContourGridRes - 1);
        int iz = Math.Min((int)gz, ContourGridRes - 1);
        float fx = gx - ix;
        float fz = gz - iz;
        int stride = ContourGridRes + 1;
        int idx = iz * stride + ix;

        float d00 = _contourSdfGrid[idx];
        float d10 = _contourSdfGrid[idx + 1];
        float d01 = _contourSdfGrid[idx + stride];
        float d11 = _contourSdfGrid[idx + stride + 1];
        return (d00 + (d10 - d00) * fx) * (1f - fz) + (d01 + (d11 - d01) * fx) * fz;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private float SampleWaterSdfSplit(Vector3 p, float clearance, bool useNearProps, float customFloorClear, bool ignoreFloor, out float topSdf, out float botSdf)
    {
        float obsSdf = float.MaxValue;
        if (_contour.Length >= 3)
            obsSdf = SampleContourSdfFastDist2D(new Vector2(p.X, p.Z)) - clearance;

        float vClear = MathF.Min(clearance * 0.65f, MathF.Max(0.04f, (_waterline - _baseFloorY) * 0.20f));
        topSdf = (_waterline - p.Y) - vClear;
        if (!ignoreFloor)
        {
            float botClear = customFloorClear >= 0f ? customFloorClear : vClear;
            botSdf = (p.Y - FloorY(p.X, p.Z)) - botClear;
        }
        else
        {
            botSdf = float.MaxValue;
        }

        Vector2 p2 = new Vector2(p.X, p.Z);
        for (int s = 0; s < _passageSegments.Length; s++)
        {
            ref readonly var seg = ref _passageSegments[s];
            float t = Math.Clamp((p2 - seg.A).Dot(seg.Delta) * seg.InvLenSq, 0f, 1f);
            Vector2 closest = seg.A + seg.Delta * t;
            float r = seg.RadiusA + (seg.RadiusB - seg.RadiusA) * t;
            float dx = p.X - closest.X;
            float dz = p.Z - closest.Y;
            float d2 = dx * dx + dz * dz;
            float segSdf;
            if (p.Y <= seg.WallHeight)
                segSdf = MathF.Sqrt(d2) - r - clearance;
            else
            {
                float dy = p.Y - seg.WallHeight;
                segSdf = MathF.Sqrt(d2 + dy * dy) - r - clearance;
            }
            if (segSdf < obsSdf) obsSdf = segSdf;
        }
        for (int rm = 0; rm < _passageRooms.Length; rm++)
        {
            ref readonly var room = ref _passageRooms[rm];
            float dx = p.X - room.Center.X;
            float dz = p.Z - room.Center.Y;
            float d2 = dx * dx + dz * dz;
            float rmSdf;
            if (p.Y <= room.WallHeight)
                rmSdf = MathF.Sqrt(d2) - room.Radius - clearance;
            else
            {
                float dy = p.Y - room.WallHeight;
                rmSdf = MathF.Sqrt(d2 + dy * dy) - room.Radius - clearance;
            }
            if (rmSdf < obsSdf) obsSdf = rmSdf;
        }

        int propIterCount = useNearProps ? _nearPropCount : _props.Length;
        for (int idx = 0; idx < propIterCount; idx++)
        {
            int k = useNearProps ? _nearProps[idx] : idx;
            ref readonly var obs = ref _props[k];
            if (obs.Soft) continue;

            Vector3 rel = p - obs.Center;
            float quick = obs.BoundingRadius + clearance + 1.0f;
            if (rel.LengthSquared() > quick * quick && obsSdf < 0.8f) continue;

            float qx = MathF.Abs(rel.Dot(obs.AxisX)) - obs.HalfExtents.X;
            float qy = MathF.Abs(rel.Dot(obs.AxisY)) - obs.HalfExtents.Y;
            float qz = MathF.Abs(rel.Dot(obs.AxisZ)) - obs.HalfExtents.Z;
            float ox = MathF.Max(qx, 0f);
            float oy = MathF.Max(qy, 0f);
            float oz = MathF.Max(qz, 0f);
            float dist = MathF.Sqrt(ox * ox + oy * oy + oz * oz) + MathF.Min(MathF.Max(qx, MathF.Max(qy, qz)), 0f) - clearance;
            if (dist < obsSdf) obsSdf = dist;
        }
        return obsSdf;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private float SampleWaterSdfDistOnly(Vector3 p, float clearance, bool useNearProps, float customFloorClear = -1f, bool ignoreFloor = false)
    {
        float obsSdf = SampleWaterSdfSplit(p, clearance, useNearProps, customFloorClear, ignoreFloor, out float topSdf, out float botSdf);
        return MathF.Min(obsSdf, MathF.Min(topSdf, botSdf));
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private float SampleWaterSdfInternal(Vector3 p, float clearance, bool includeSoft, out Vector3 grad, bool useNearProps = false, bool exactContour = false, float customFloorClear = -1f, bool ignoreFloor = false)
    {
        float minSdf = float.MaxValue;
        grad = Vector3.Up;

        // 1. Horizontal tank polygon contour (O(1) bilinear SDF grid in interior, exact polygon near walls)
        if (_contour.Length >= 3)
        {
            float polySdf = (exactContour
                ? PolygonSignedDistanceExact2D(new Vector2(p.X, p.Z), out Vector2 polyGrad)
                : SampleContourSdfFast2D(new Vector2(p.X, p.Z), out polyGrad)) - clearance;
            if (polySdf < minSdf)
            {
                minSdf = polySdf;
                grad = new Vector3(polyGrad.X, 0f, polyGrad.Y);
            }
        }

        // 2. Water surface & sand floor (uses exact belly height customFloorClear when resting/skimming sand!)
        float vClear = MathF.Min(clearance * 0.65f, MathF.Max(0.04f, (_waterline - _baseFloorY) * 0.20f));
        float topSdf = (_waterline - p.Y) - vClear;
        if (topSdf < minSdf)
        {
            minSdf = topSdf;
            grad = Vector3.Down;
        }

        if (!ignoreFloor)
        {
            float fy = FloorY(p.X, p.Z);
            float botClear = customFloorClear >= 0f ? customFloorClear : vClear;
            float botSdf = (p.Y - fy) - botClear;
            if (botSdf < minSdf)
            {
                minSdf = botSdf;
                grad = Vector3.Up;
            }
        }

        // 3. Viewing passage dry tunnel segments & dome rooms
        Vector2 p2 = new Vector2(p.X, p.Z);
        for (int s = 0; s < _passageSegments.Length; s++)
        {
            ref readonly var seg = ref _passageSegments[s];
            float t = Math.Clamp((p2 - seg.A).Dot(seg.Delta) * seg.InvLenSq, 0f, 1f);
            Vector2 closest = seg.A + seg.Delta * t;
            float r = seg.RadiusA + (seg.RadiusB - seg.RadiusA) * t;
            float segSdf = ArchTunnelSdf(p, closest, r, seg.WallHeight, clearance, out Vector3 segGrad);
            if (segSdf < minSdf)
            {
                minSdf = segSdf;
                grad = segGrad;
            }
        }
        for (int rm = 0; rm < _passageRooms.Length; rm++)
        {
            ref readonly var room = ref _passageRooms[rm];
            float rmSdf = ArchTunnelSdf(p, room.Center, room.Radius, room.WallHeight, clearance, out Vector3 rmGrad);
            if (rmSdf < minSdf)
            {
                minSdf = rmSdf;
                grad = rmGrad;
            }
        }

        // 4. Dynamic prop OBBs (uses per-fish pre-culled list during Context Steering!)
        int propIterCount = useNearProps ? _nearPropCount : _props.Length;
        for (int idx = 0; idx < propIterCount; idx++)
        {
            int k = useNearProps ? _nearProps[idx] : idx;
            ref readonly var obs = ref _props[k];
            if (obs.Soft && !includeSoft) continue;

            Vector3 rel = p - obs.Center;
            float quick = obs.BoundingRadius + clearance + 1.2f;
            if (rel.LengthSquared() > quick * quick && minSdf < 0.8f) continue;

            // Transform to OBB local coordinates
            float lx = rel.Dot(obs.AxisX);
            float ly = rel.Dot(obs.AxisY);
            float lz = rel.Dot(obs.AxisZ);
            float qx = MathF.Abs(lx) - obs.HalfExtents.X;
            float qy = MathF.Abs(ly) - obs.HalfExtents.Y;
            float qz = MathF.Abs(lz) - obs.HalfExtents.Z;

            float ox = MathF.Max(qx, 0f);
            float oy = MathF.Max(qy, 0f);
            float oz = MathF.Max(qz, 0f);
            float outsideLen = MathF.Sqrt(ox * ox + oy * oy + oz * oz);
            float insideMax = MathF.Min(MathF.Max(qx, MathF.Max(qy, qz)), 0f);
            float dist = outsideLen + insideMax - clearance;

            if (dist < minSdf)
            {
                minSdf = dist;
                Vector3 localGrad;
                if (outsideLen > 1e-5f)
                {
                    localGrad = new Vector3(
                        (lx >= 0f ? 1f : -1f) * (ox / outsideLen),
                        (ly >= 0f ? 1f : -1f) * (oy / outsideLen),
                        (lz >= 0f ? 1f : -1f) * (oz / outsideLen));
                }
                else
                {
                    if (qx >= qy && qx >= qz)
                        localGrad = new Vector3(lx >= 0f ? 1f : -1f, 0f, 0f);
                    else if (qy >= qz)
                        localGrad = new Vector3(0f, ly >= 0f ? 1f : -1f, 0f);
                    else
                        localGrad = new Vector3(0f, 0f, lz >= 0f ? 1f : -1f);
                }
                grad = (obs.AxisX * localGrad.X + obs.AxisY * localGrad.Y + obs.AxisZ * localGrad.Z).Normalized();
            }
        }

        return minSdf;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float ArchTunnelSdf(Vector3 p, Vector2 centerXZ, float radius, float wallHeight, float clearance, out Vector3 grad)
    {
        float dx = p.X - centerXZ.X;
        float dz = p.Z - centerXZ.Y;
        float horizDist = MathF.Sqrt(dx * dx + dz * dz);
        if (p.Y <= wallHeight)
        {
            float sdf = horizDist - radius - clearance;
            if (horizDist > 1e-5f)
                grad = new Vector3(dx / horizDist, 0f, dz / horizDist);
            else
                grad = Vector3.Up;
            return sdf;
        }
        else
        {
            float dy = p.Y - wallHeight;
            float dist3 = MathF.Sqrt(horizDist * horizDist + dy * dy);
            float sdf = dist3 - radius - clearance;
            if (dist3 > 1e-5f)
                grad = new Vector3(dx / dist3, dy / dist3, dz / dist3);
            else
                grad = Vector3.Up;
            return sdf;
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private float PolygonSignedDistanceExact2D(Vector2 p, out Vector2 inwardGrad)
    {
        int n = _contour.Length;
        bool inside = false;
        float bestDistSq = float.MaxValue;
        Vector2 bestClosest = p;

        for (int i = 0, j = n - 1; i < n; j = i++)
        {
            Vector2 a = _contour[j];
            Vector2 b = _contour[i];

            // Even-odd raycast inside test
            if (((a.Y > p.Y) != (b.Y > p.Y)) &&
                (p.X < (b.X - a.X) * (p.Y - a.Y) / (b.Y - a.Y) + a.X))
            {
                inside = !inside;
            }

            Vector2 ab = b - a;
            float abLenSq = ab.LengthSquared();
            float t = abLenSq > 1e-8f ? Math.Clamp((p - a).Dot(ab) / abLenSq, 0f, 1f) : 0f;
            Vector2 c = a + ab * t;
            float d2 = (p - c).LengthSquared();
            if (d2 < bestDistSq)
            {
                bestDistSq = d2;
                bestClosest = c;
            }
        }

        float dist = MathF.Sqrt(bestDistSq);
        if (dist > 1e-5f)
        {
            // Points from boundary toward p when inside, or from p toward boundary when outside
            Vector2 dir = (p - bestClosest) / dist;
            inwardGrad = inside ? dir : -dir;
        }
        else
        {
            Vector2 toCenter = _box.GetCenter() - p;
            inwardGrad = toCenter.LengthSquared() > 1e-6f ? toCenter.Normalized() : Vector2.Right;
        }
        return inside ? dist : -dist;
    }

    private Vector3 ProjectIntoSafeWater(Vector3 p, float clearance, int fishIndex)
    {
        Vector3 cur = p;
        Vector3 bestLocal = p;
        float bestLocalSdf = -1e6f;
        for (int iter = 0; iter < 12; iter++)
        {
            float sdf = SampleWaterSdfInternal(cur, clearance, false, out Vector3 grad, false, iter >= 4);
            if (sdf > bestLocalSdf)
            {
                bestLocalSdf = sdf;
                bestLocal = cur;
            }
            if (sdf >= 0f) return cur;
            float damping = iter >= 6 ? 0.75f : 1.0f;
            cur += grad * ((-sdf + 0.012f) * damping);
        }

        // Expanding concentric local search BEFORE ever falling back to basin center (eliminates 1.7m+ corner pops!)
        float maxLocalR = MathF.Max(1.0f, MathF.Min(3.2f, clearance * 2.4f));
        ReadOnlySpan<float> rings = stackalloc float[] { 0.14f, 0.38f, 0.90f, maxLocalR };
        for (int r = 0; r < rings.Length; r++)
        {
            float rad = MathF.Min(rings[r], maxLocalR);
            for (int k = 0; k < 12; k++)
            {
                float ang = (k + r * 0.5f) * (MathF.Tau / 12f);
                float rx = p.X + MathF.Cos(ang) * rad;
                float rz = p.Z + MathF.Sin(ang) * rad;
                float rfy = FloorY(rx, rz);
                float ry = SafeClamp(p.Y, rfy + MathF.Max(0.06f, clearance * 0.55f), _waterline - MathF.Max(0.06f, clearance * 0.55f));
                Vector3 cand = new Vector3(rx, ry, rz);
                float s = SampleWaterSdfInternal(cand, clearance, false, out _, false, false);
                if (s > bestLocalSdf)
                {
                    bestLocalSdf = s;
                    bestLocal = cand;
                    if (s >= 0.01f) return bestLocal;
                }
            }
        }
        if (bestLocalSdf >= -0.002f)
            return bestLocal;

        // Fallback: sample around true navigable open-water basin center if deeply buried inside a newly dropped boulder
        Vector2 c = _navSafeCenter;
        float fy = FloorY(c.X, c.Y);
        float midY = SafeClamp(fy + (_waterline - fy) * 0.52f, fy + 0.08f, _waterline - 0.08f);
        Vector3 best = new Vector3(c.X, midY, c.Y);
        float bestSdf = SampleWaterSdfInternal(best, clearance, false, out _, false, true);
        if (bestSdf >= 0f) return best;

        uint seed = fishIndex >= 0 ? _rng[fishIndex] : 0x1234567u;
        for (int tries = 0; tries < 24; tries++)
        {
            float rx = _box.Position.X + _box.Size.X * RandRange(ref seed, 0.1f, 0.9f);
            float rz = _box.Position.Y + _box.Size.Y * RandRange(ref seed, 0.1f, 0.9f);
            float rfy = FloorY(rx, rz);
            float ry = rfy + (_waterline - rfy) * RandRange(ref seed, 0.25f, 0.80f);
            Vector3 cand = new Vector3(rx, ry, rz);
            float s = SampleWaterSdfInternal(cand, clearance, false, out _, false, false);
            if (s > bestSdf)
            {
                bestSdf = s;
                best = cand;
                if (s >= 0.05f) break;
            }
        }
        if (fishIndex >= 0) _rng[fishIndex] = seed;
        return bestSdf > bestLocalSdf ? best : bestLocal;
    }

    /// <summary>
    /// Unified safe-patrol point sampler shared by BOTH solo fish (PickSafePoint) and SchoolUnits (PickSafeGroupPoint).
    /// Eliminates drift between solo & group spatial distribution: combines sequential perimeter-circuit arcs
    /// (preventing straight-chord center piling) with open-water interior sweeps, capped comfort SDF (zero center magnet),
    /// passability gating, and optional 3D vertical exploration variety.
    /// </summary>
    private Vector3 SampleSafePatrolPoint(
        Vector3 pos,
        Vector2 fwd2,
        float clear,
        float depthMinFrac,
        float depthMaxFrac,
        float minDist,
        float perimeterChance,
        float handedness,
        bool preferLongArc,
        bool rewardVerticalVariety,
        ref uint rng)
    {
        if (fwd2.LengthSquared() > 1e-4f) fwd2 = fwd2.Normalized();
        else fwd2 = Vector2.Right;

        Vector2 center = _box.GetCenter();
        float halfW = MathF.Max(1.0f, _box.Size.X * 0.5f);
        float halfD = MathF.Max(1.0f, _box.Size.Y * 0.5f);
        float longSpan = MathF.Max(_box.Size.X, _box.Size.Y);

        float curTheta = MathF.Atan2((pos.Z - center.Y) / halfD, (pos.X - center.X) / halfW);
        float crossLap = (pos.X - center.X) * fwd2.Y - (pos.Z - center.Y) * fwd2.X;
        float lapSign = MathF.Abs(crossLap) > 0.12f ? (crossLap > 0f ? 1f : -1f) : handedness;

        bool perimeterStep = NextRand(ref rng) < perimeterChance;
        int samples = 20;
        int perimeterSamples = perimeterStep ? 12 : 6;
        float bandSpan = MathF.Max(0.05f, depthMaxFrac - depthMinFrac);

        Vector3 best = pos;
        float bestScore = -1e6f;

        for (int t = 0; t < samples; t++)
        {
            float x, z;
            if (t < perimeterSamples)
            {
                // Sequential angular step along the tank's outer viewing lane (front -> right -> back -> left)
                float dTheta = lapSign * RandRange(ref rng, preferLongArc ? 0.72f : 0.55f, preferLongArc ? 1.75f : 1.35f);
                float nextTheta = curTheta + dTheta;
                float maxRingX = Math.Clamp(1.0f - (clear + 0.15f) / halfW, 0.35f, preferLongArc ? 0.85f : 0.90f);
                float maxRingZ = Math.Clamp(1.0f - (clear + 0.15f) / halfD, 0.35f, preferLongArc ? 0.85f : 0.90f);
                float ringFrac = RandRange(ref rng, preferLongArc ? 0.68f : 0.70f, 1.0f);
                x = center.X + MathF.Cos(nextTheta) * halfW * (maxRingX * ringFrac);
                z = center.Y + MathF.Sin(nextTheta) * halfD * (maxRingZ * ringFrac);
            }
            else if (t < perimeterSamples + 4)
            {
                // Forward-projected open glide ray
                float yawOff = RandRange(ref rng, -0.75f, 0.75f);
                float ca = MathF.Cos(yawOff), sa = MathF.Sin(yawOff);
                Vector2 dir2 = new Vector2(fwd2.X * ca - fwd2.Y * sa, fwd2.X * sa + fwd2.Y * ca);
                float runDist = RandRange(ref rng, longSpan * 0.35f, longSpan * 0.82f);
                x = SafeClamp(pos.X + dir2.X * runDist, _box.Position.X + clear, _box.End.X - clear);
                z = SafeClamp(pos.Z + dir2.Y * runDist, _box.Position.Y + clear, _box.End.Y - clear);
            }
            else
            {
                // Full-tank interior / corner candidate
                x = _box.Position.X + _box.Size.X * RandRange(ref rng, 0.06f, 0.94f);
                z = _box.Position.Y + _box.Size.Y * RandRange(ref rng, 0.06f, 0.94f);
            }

            float fy = FloorY(x, z);
            float col = MathF.Max(0.12f, _waterline - fy);
            float y = fy + col * RandRange(ref rng, depthMinFrac, depthMaxFrac);
            float maxSafeY = _waterline - MathF.Min(MathF.Max(0.14f, clear * 0.70f), col * 0.38f);
            float minSafeY = fy + MathF.Min(MathF.Max(0.10f, clear * 0.45f), col * 0.25f);
            y = SafeClamp(y, minSafeY, maxSafeY);
            Vector3 cand = new Vector3(x, y, z);

            float sdf = SampleWaterSdfDistOnly(cand, clear, false);
            if (sdf < 0.05f) continue;

            Vector3 delta = cand - pos;
            float dist = delta.Length();
            if (dist < minDist) continue;

            Vector2 d2 = new Vector2(delta.X, delta.Z);
            float align = d2.LengthSquared() > 1e-4f ? d2.Normalized().Dot(fwd2) : 0f;

            // Line-of-sight passability gate: check 3 points (25%, 50%, 75%) for large cruisers so giant sea cliffs
            // NEVER sit unseen between a whale shark / manta and its waypoint (prevents endless S-curve dodging)!
            float midSdf = SampleWaterSdfDistOnly((pos + cand) * 0.5f, clear, false);
            float losMin = midSdf;
            if (preferLongArc && losMin > 0.02f)
            {
                float q1Sdf = SampleWaterSdfDistOnly(pos * 0.75f + cand * 0.25f, clear, false);
                float q3Sdf = SampleWaterSdfDistOnly(pos * 0.25f + cand * 0.75f, clear, false);
                losMin = MathF.Min(losMin, MathF.Min(q1Sdf, q3Sdf));
            }
            float midBonus = losMin > 0.08f ? 0.90f : (losMin > 0.02f ? 0.35f : (preferLongArc ? -4.5f : -2.2f));

            // Comfort SDF saturates at 0.20m (zero center-of-tank magnet!)
            float comfortSdf = MathF.Min(sdf, 0.20f) * 2.0f;
            float nx = (x - center.X) / halfW;
            float nz = (z - center.Y) / halfD;
            float ringR = MathF.Min(1.1f, MathF.Sqrt(nx * nx + nz * nz));
            float outerBonus = perimeterStep ? ringR * 2.1f : ringR * 0.45f;
            float vertVariety = (rewardVerticalVariety && bandSpan >= 0.25f)
                ? MathF.Min(MathF.Abs(cand.Y - pos.Y), col * 0.50f) * 1.85f
                : 0f;

            float distCap = perimeterStep && !preferLongArc ? longSpan * 0.65f : longSpan * 0.88f;
            float distWeight = preferLongArc ? 0.90f : (perimeterStep ? 0.38f : 0.68f);
            float alignWeight = preferLongArc ? 3.0f : 1.35f;

            float score = comfortSdf
                          + MathF.Min(dist, distCap) * distWeight
                          + align * alignWeight
                          + midBonus
                          + outerBonus
                          + vertVariety
                          + RandRange(ref rng, 0f, preferLongArc ? 1.0f : 1.5f);
            if (score > bestScore)
            {
                bestScore = score;
                best = cand;
            }
        }
        return best;
    }

    private Vector3 PickSafePoint(int i, float depthMinFrac, float depthMaxFrac)
    {
        bool longCruiser = _profile[i].PropMode == PropModeNone
            && ((_tags[i] & TagWallFollow) != 0 || _isObligateRam[i] || _isMobuliform[i] || _lengthM[i] >= 0.75f);
        // Keep patrol waypoints inside a comfortable swept-body & turn-clearance buffer from glass walls
        // so long fish never turn right against acrylic and swing their tail through the wall!
        float baseClear = HardClearance(i);
        float rMinLocal = MathF.Min(_turnRadiusMin[i], _tankSpan * 0.16f);
        float sweptTailBuf = _tailM[i] * 0.48f;
        float turnBuf = MathF.Max(baseClear + 0.18f, MathF.Max(_noseM[i] + rMinLocal * 0.55f, sweptTailBuf));
        float clear = MathF.Min(MathF.Max(baseClear, _navEffectiveSpan * 0.28f), turnBuf);
        if (_lengthM[i] < 0.35f)
            clear = MathF.Min(clear, baseClear + 0.22f);
        float minDist = MathF.Min(MathF.Max(0.6f, _lengthM[i] * 1.15f), MathF.Max(1.2f, _tankSpan * 0.42f));
        // Ensure surface-cruising giants/sharks pick waypoints deep enough that dorsal fin + tail stay cleanly underwater
        float waterCol = MathF.Max(0.25f, _waterline - _baseFloorY);
        float maxYFracCap = Math.Clamp(1.0f - ((_dorsalM[i] + _tailM[i] * 0.08f + 0.14f) / waterCol), 0.35f, 0.94f);
        float effDepthMax = MathF.Min(depthMaxFrac, maxYFracCap);
        float effDepthMin = MathF.Min(depthMinFrac, effDepthMax);
        Vector3 pt = SampleSafePatrolPoint(
            pos: _pos[i],
            fwd2: new Vector2(_forward[i].X, _forward[i].Z),
            clear: clear,
            depthMinFrac: effDepthMin,
            depthMaxFrac: effDepthMax,
            minDist: minDist,
            perimeterChance: longCruiser ? 0.82f : 0.62f,
            handedness: _handedness[i],
            preferLongArc: longCruiser,
            rewardVerticalVariety: true,
            rng: ref _rng[i]);
        // Fallback if all 20 samples failed in a densely scaped corridor: relax margin & minDist so target never stalls at pos!
        if (pt.DistanceSquaredTo(_pos[i]) < 0.04f)
        {
            pt = SampleSafePatrolPoint(
                pos: _pos[i],
                fwd2: new Vector2(_forward[i].X, _forward[i].Z),
                clear: baseClear,
                depthMinFrac: effDepthMin,
                depthMaxFrac: effDepthMax,
                minDist: MathF.Min(minDist * 0.45f, 3.5f),
                perimeterChance: 0.40f,
                handedness: _handedness[i],
                preferLongArc: false,
                rewardVerticalVariety: true,
                rng: ref _rng[i]);
        }
        return pt;
    }

    private Vector3 PickSafeGroupPoint(ref GroupState grp)
    {
        float longSpan = MathF.Max(_box.Size.X, _box.Size.Y);
        float handed = NextRand(ref grp.Rng) > 0.5f ? 1f : -1f;
        float grpClear = MathF.Min(MathF.Max(0.12f, grp.AvgLength * 0.60f), MathF.Max(0.16f, _tankSpan * 0.34f));
        return SampleSafePatrolPoint(
            pos: grp.AnchorPos,
            fwd2: new Vector2(grp.AnchorVel.X, grp.AnchorVel.Z),
            clear: grpClear,
            depthMinFrac: grp.DepthMinFrac,
            depthMaxFrac: grp.DepthMaxFrac,
            minDist: MathF.Max(0.75f, longSpan * 0.16f),
            perimeterChance: 0.72f,
            handedness: handed,
            preferLongArc: grp.AvgLength >= 0.75f,
            rewardVerticalVariety: true,
            rng: ref grp.Rng);
    }

}
