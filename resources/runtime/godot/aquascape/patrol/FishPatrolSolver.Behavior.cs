using Godot;
using System;

/// <summary>
/// SchoolUnit group anchor migration/pacing and per-fish ecological state machine (FSM)
/// driven strictly by priority-layered TagBehaviorProfile parameters.
/// </summary>
public partial class FishPatrolSolver
{
    private void UpdateGroups(float dt)
    {
        for (int g = 0; g < _groups.Count; g++)
        {
            var grp = _groups[g];
            if (grp.MemberCount < 2) continue;

            grp.AnchorTimer -= dt;
            float arriveDist = MathF.Max(0.28f, MathF.Min(0.65f, grp.AvgLength * 1.6f));
            bool anchorArrived = grp.AnchorPos.DistanceSquaredTo(grp.AnchorTarget) < arriveDist * arriveDist;
            if (grp.AnchorTimer <= 0f || anchorArrived)
                RetargetGroupAnchor(ref grp);

            grp.PacePhase = (grp.PacePhase + dt * (MathF.Tau / MathF.Max(3f, grp.PacePeriod))) % MathF.Tau;
            float wave = 0.5f + 0.5f * MathF.Sin(grp.PacePhase);
            grp.PaceMult = 0.62f + 0.76f * (wave * wave);

            bool scared = grp.ScaredTimer > 0f;
            if (scared)
            {
                grp.ScaredTimer = MathF.Max(0f, grp.ScaredTimer - dt);
                grp.PaceMult = MathF.Max(grp.PaceMult, grp.Weights.Scared.SpeedMult);
            }

            Vector3 desiredVel = ComputeGroupAnchorVelocity(in grp, scared);
            float clear = MathF.Max(0.08f, grp.AvgLength * 0.55f);
            float pushBand = MathF.Max(0.10f, grp.AvgLength * 0.75f);
            float sdf = SampleWaterSdfInternal(grp.AnchorPos, clear, false, out Vector3 grad);
            if (sdf < pushBand)
                desiredVel += grad * ((pushBand - sdf) * 1.35f);

            grp.AnchorVel = grp.AnchorVel.Lerp(desiredVel, Math.Clamp(dt * 1.4f, 0f, 1f));
            grp.AnchorPos += grp.AnchorVel * dt;
            if (!scared)
            {
                float afy = FloorY(grp.AnchorPos.X, grp.AnchorPos.Z);
                float acol = MathF.Max(0.15f, _waterline - afy);
                float dMin = grp.PropMode == PropModeSchoolMigrate ? MathF.Min(grp.DepthMinFrac, 0.24f) : grp.DepthMinFrac;
                float dMax = grp.PropMode == PropModeSchoolMigrate ? MathF.Max(grp.DepthMaxFrac, 0.84f) : grp.DepthMaxFrac;
                float bandMinY = afy + acol * dMin;
                float bandMaxY = afy + acol * dMax;
                if (grp.AnchorPos.Y < bandMinY)
                    grp.AnchorPos.Y = MathF.Min(bandMinY, grp.AnchorPos.Y + dt * 0.45f);
                else if (grp.AnchorPos.Y > bandMaxY)
                    grp.AnchorPos.Y = MathF.Max(bandMaxY, grp.AnchorPos.Y - dt * 0.45f);
            }
            float postSdf = SampleWaterSdfInternal(grp.AnchorPos, clear, false, out Vector3 pGrad);
            if (postSdf < 0f)
                grp.AnchorPos += pGrad * (-postSdf + 0.03f);

            _groups[g] = grp;
        }
    }

    private void RetargetGroupAnchor(ref GroupState grp)
    {
        if (grp.PropMode == PropModeSchoolMigrate && _props.Length > 0)
        {
            // PZ2 SchoolUnit reef migration: mix sweeping across reef rocks with outer open-water loops
            bool openSweep = NextRand(ref grp.Rng) < 0.38f;
            if (!openSweep && NextRand(ref grp.Rng) < grp.SwitchPropChance && _props.Length > 1)
            {
                int bestNext = grp.ReefAnchorPropIdx;
                float bestScore = -1e6f;
                for (int k = 0; k < _props.Length; k++)
                {
                    if (_props[k].Soft || k == grp.ReefAnchorPropIdx) continue;
                    float d = grp.AnchorPos.DistanceTo(_props[k].Center);
                    float prevPen = (k == grp.PrevAnchorPropIdx) ? -2.8f : 0f;
                    float s = MathF.Min(d, _tankSpan * 0.90f) * 0.95f + prevPen + RandRange(ref grp.Rng, 0f, 1.4f);
                    if (s > bestScore) { bestScore = s; bestNext = k; }
                }
                if (bestNext >= 0 && bestNext != grp.ReefAnchorPropIdx)
                {
                    grp.PrevAnchorPropIdx = grp.ReefAnchorPropIdx;
                    grp.ReefAnchorPropIdx = bestNext;
                }
            }
            grp.AnchorTarget = (!openSweep && grp.ReefAnchorPropIdx >= 0 && grp.ReefAnchorPropIdx < _props.Length && !_props[grp.ReefAnchorPropIdx].Soft)
                ? ComputeReefCrestTarget(grp.ReefAnchorPropIdx, ref grp.Rng, grp.AnchorPos.Y)
                : PickSafeGroupPoint(ref grp);
            float legDist = grp.AnchorPos.DistanceTo(grp.AnchorTarget);
            float legSpeed = MathF.Max(0.14f, grp.CruiseSpeed * 0.85f);
            grp.AnchorTimer = (legDist / legSpeed) * 1.35f + RandRange(ref grp.Rng, grp.AnchorMinS, grp.AnchorMaxS);
            return;
        }

        // Pelagic schools (tuna, hammerhead packs, mackerel: SchoolDensity == 3 or large >= 0.65m) ride the smooth Kuroshio racetrack circuit in formation!
        if (grp.PropMode == PropModeNone && (grp.SchoolDensity == 3 || grp.AvgLength >= 0.65f) && _hasCircuit && _circuitPerimeter >= grp.AvgLength * 3.0f)
        {
            Vector2 a2 = new Vector2(grp.AnchorPos.X, grp.AnchorPos.Z);
            int bestK = 0;
            float bestD2 = float.MaxValue;
            for (int k = 0; k < CircuitCount; k++)
            {
                float d2 = a2.DistanceSquaredTo(_circuitPts[k]);
                if (d2 < bestD2) { bestD2 = d2; bestK = k; }
            }
            int nextK = (bestK + CircuitCount / 5) % CircuitCount;
            Vector2 np = _circuitPts[nextK];
            float fy = FloorY(np.X, np.Y);
            float col = MathF.Max(0.20f, _waterline - fy);
            float ty = fy + col * RandRange(ref grp.Rng, MathF.Max(0.14f, grp.DepthMinFrac), MathF.Min(0.84f, grp.DepthMaxFrac));
            grp.AnchorTarget = new Vector3(np.X, ty, np.Y);
            float legDist = grp.AnchorPos.DistanceTo(grp.AnchorTarget);
            float legSpd = MathF.Max(0.15f, grp.CruiseSpeed * 0.82f);
            grp.AnchorTimer = MathF.Max(3.5f, (legDist / legSpd) * 1.35f + 1.5f);
            return;
        }

        grp.AnchorTarget = PickSafeGroupPoint(ref grp);
        float openDist = grp.AnchorPos.DistanceTo(grp.AnchorTarget);
        float openSpeed = MathF.Max(0.15f, grp.CruiseSpeed * 0.80f);
        grp.AnchorTimer = MathF.Max(RandRange(ref grp.Rng, 4.5f, 10f), (openDist / openSpeed) * 1.25f + 2.5f);
    }

    private static Vector3 ComputeGroupAnchorVelocity(in GroupState grp, bool scared)
    {
        if (scared && grp.ScaredEscapeDir.LengthSquared() > 1e-4f)
            return grp.ScaredEscapeDir.Normalized() * (grp.CruiseSpeed * grp.Weights.Scared.SpeedMult * 0.92f);

        Vector3 toTgt = grp.AnchorTarget - grp.AnchorPos;
        float dist = toTgt.Length();
        bool pelagicCircuitSchool = grp.PropMode == PropModeNone && (grp.SchoolDensity == 3 || grp.AvgLength >= 0.65f);
        float anchorSpd = grp.PropMode == PropModeSchoolMigrate ? 0.96f : (pelagicCircuitSchool ? 1.02f : 0.78f);
        return dist > 0.05f ? (toTgt / dist) * (grp.CruiseSpeed * anchorSpd * grp.PaceMult) : Vector3.Zero;
    }

    private void UpdateFsm(int i, float dt)
    {
        if (UpdateExternalOverrides(i, dt))
            return;

        if (_isAirBreather[i] && UpdateAirBreathing(i, dt))
            return;

        ref readonly var prof = ref _profile[i];
        _stateTimer[i] -= dt;
        _wanderTimer[i] -= dt;

        bool inGroup = IsInActiveGroup(i);
        bool usePropNav = (prof.PropMode == PropModeHomeTether || prof.PropMode == PropModeCrossProps
                           || (prof.PropMode == PropModeSchoolMigrate && !inGroup)) && _props.Length > 0;
        float reachDist = prof.PropMode == PropModeHomeTether
            ? 0.30f
            : (prof.PropMode == PropModeCrossProps
                ? MathF.Max(0.45f, MathF.Min(_lengthM[i] * 1.15f, _tankSpan * 0.24f))
                : MathF.Min(MathF.Max(0.75f, _lengthM[i] * 0.50f), MathF.Max(0.95f, _tankSpan * 0.18f)));
        float distToTargetSq = _pos[i].DistanceSquaredTo(_wanderTarget[i]);
        bool reachedTarget = distToTargetSq < reachDist * reachDist;

        if (_wanderTimer[i] <= 0f || reachedTarget)
            AssignNextWanderTarget(i, in prof, usePropNav, reachedTarget);

        if (_state[i] == StateBenthicRest)
        {
            UpdateBenthicRestLifecycle(i, dt, in prof, inGroup);
            return;
        }

        if (_stateTimer[i] <= 0f)
            TransitionOnStateTimer(i, in prof, inGroup, usePropNav, reachDist, distToTargetSq);
    }

    private bool IsInActiveGroup(int i) => _groupIndex[i] >= 0 && _groups[_groupIndex[i]].MemberCount >= 2;

    private void EnterCruiseOrSchool(int i, in TagBehaviorProfile prof, bool inGroup)
    {
        _state[i] = inGroup ? StateSchool : StateCruise;
        _stateTimer[i] = RandRange(ref _rng[i], prof.CruiseMinS, prof.CruiseMaxS);
    }

    private bool UpdateExternalOverrides(int i, float dt)
    {
        if (_scareTimer[i] > 0f)
        {
            _scareTimer[i] -= dt;
            _scareVec[i] *= MathF.Exp(-dt * 1.8f);
            _state[i] = StateExternalTakeover;
            if (_scareTimer[i] <= 0f && _externalTimer[i] <= 0f)
                ReleaseToFlock(i);
            return true;
        }
        if (_externalTimer[i] > 0f)
        {
            _externalTimer[i] -= dt;
            _state[i] = StateExternalTakeover;
            if (_externalTimer[i] <= 0f)
                ReleaseToFlock(i);
            return true;
        }
        return false;
    }

    private bool UpdateAirBreathing(int i, float dt)
    {
        ref readonly var prof = ref _profile[i];
        _breatheTimer[i] -= dt;

        if (_state[i] == StateSurfaceBreathe)
        {
            _stateTimer[i] -= dt;
            float topGap = _waterline - _pos[i].Y;
            float surfaceBand = MathF.Max(0.20f, MathF.Max(_ventralM[i] * 1.45f, HardClearance(i) * 0.72f + 0.35f));
            if (topGap <= surfaceBand && _breathePauseTimer[i] <= 0f)
                _breathePauseTimer[i] = RandRange(ref _rng[i], prof.BreathePauseMinS, prof.BreathePauseMaxS);

            bool finishBreathe = false;
            if (_breathePauseTimer[i] > 0f)
            {
                _breathePauseTimer[i] -= dt;
                finishBreathe = _breathePauseTimer[i] <= 0f;
            }
            else
            {
                finishBreathe = _stateTimer[i] <= 0f;
            }

            if (finishBreathe)
            {
                _breatheTimer[i] = RandRange(ref _rng[i], prof.BreatheIntervalMinS, prof.BreatheIntervalMaxS);
                EnterCruiseOrSchool(i, in prof, IsInActiveGroup(i));
                _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
            }
            return true;
        }

        if (_breatheTimer[i] <= 0f && (_waterline - _baseFloorY) > _lengthM[i] * 0.45f)
        {
            if (_state[i] == StateBenthicRest)
            {
                if (_restSubPhase[i] == RestSettled && _restFactor[i] >= 0.92f)
                {
                    _restSubPhase[i] = RestLiftOff;
                    _stateTimer[i] = 1.15f;
                    _boostTimer[i] = 1.0f;
                }
                return false;
            }
            _state[i] = StateSurfaceBreathe;
            _breathePauseTimer[i] = 0f;
            _stateTimer[i] = Math.Clamp((_waterline - _baseFloorY) / MathF.Max(0.25f, _speedCruise[i] * 0.35f) + 4.5f, 10.5f, 22.0f);
            _restFactor[i] = 0f;
            return true;
        }
        return false;
    }

    private void AssignNextWanderTarget(int i, in TagBehaviorProfile prof, bool usePropNav, bool reachedTarget)
    {
        if (usePropNav)
        {
            // Cross-prop fish that just reached a rock naturally roll hover beside that rock
            if (reachedTarget && _state[i] == StateCruise && prof.HoverWeight > 0f && _stateTimer[i] < prof.CruiseMinS * 0.55f)
                _stateTimer[i] = 0f;

            int prefProp = prof.PropMode == PropModeHomeTether ? _homePropIdx[i] : -1;
            _wanderTarget[i] = PickPropTarget(i, prefProp);
            float legDist = _pos[i].DistanceTo(_wanderTarget[i]);
            float effCruise = MathF.Max(0.12f, _speedCruise[i] * prof.CruiseSpeedMult);
            _wanderTimer[i] = prof.PropMode == PropModeHomeTether
                ? RandRange(ref _rng[i], prof.CruiseMinS, prof.CruiseMaxS)
                : MathF.Max(RandRange(ref _rng[i], prof.CruiseMinS, prof.CruiseMaxS), (legDist / effCruise) * 1.45f + 3.5f);
            return;
        }

        _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
        float openLegDist = _pos[i].DistanceTo(_wanderTarget[i]);
        float openCruise = MathF.Max(0.15f, _speedCruise[i] * prof.CruiseSpeedMult);
        _wanderTimer[i] = (_isObligateRam[i] || _lengthM[i] >= 0.70f)
            ? MathF.Max(RandRange(ref _rng[i], 14.0f, 24.0f), (openLegDist / openCruise) * 1.55f + 4.5f)
            : RandRange(ref _rng[i], 10.0f, 19.0f);
    }

    private void UpdateBenthicRestLifecycle(int i, float dt, in TagBehaviorProfile prof, bool inGroup)
    {
        int sub = _restSubPhase[i];
        if (sub == RestApproach)
        {
            float fx = _pos[i].X, fz = _pos[i].Z;
            float fy = FloorY(fx, fz);
            float targetY = fy + _ventralM[i] + 0.005f;
            float heightAboveSand = _pos[i].Y - targetY;
            if (heightAboveSand <= 0.11f)
            {
                float spanCheck = MathF.Max(0.25f, _lengthM[i] * 0.40f);
                float maxSlope = MathF.Max(
                    MathF.Max(MathF.Abs(FloorY(fx + spanCheck, fz) - fy), MathF.Abs(FloorY(fx - spanCheck, fz) - fy)),
                    MathF.Max(MathF.Abs(FloorY(fx, fz + spanCheck) - fy), MathF.Abs(FloorY(fx, fz - spanCheck) - fy))
                ) / spanCheck;
                float settleClear = MathF.Min(MathF.Max(HardClearance(i) + 0.08f, _tailM[i] * 0.72f), MathF.Max(HardClearance(i) + 0.08f, _navEffectiveSpan * 0.30f));
                float clearHere = SampleWaterSdfDistOnly(new Vector3(fx, fy + MathF.Max(0.32f, _ventralM[i] + 0.16f), fz), settleClear, false, -1f, true);
                bool spotFreeOfFish = IsSeabedSpotFreeOfSettledFish(i);

                if (maxSlope <= 0.24f && clearHere >= 0.04f && spotFreeOfFish)
                {
                    _restSubPhase[i] = RestSettled;
                    _homePos[i] = new Vector3(fx, targetY, fz);
                    _stateTimer[i] = RandRange(ref _rng[i], prof.RestMinS, prof.RestMaxS);
                    return;
                }
                if (!spotFreeOfFish || clearHere < 0.04f)
                    _homePos[i] = PickFlatSandSpot(i);
            }

            float hDist = new Vector2(_homePos[i].X - fx, _homePos[i].Z - fz).Length();
            if (hDist < MathF.Max(1.0f, _lengthM[i] * 0.85f) && heightAboveSand > 0.18f)
                _homePos[i] = PickFlatSandSpot(i);
            if (_stateTimer[i] <= 0f)
            {
                _state[i] = StateCruise;
                _stateTimer[i] = RandRange(ref _rng[i], 5.0f, 9.0f);
            }
        }
        else if (sub == RestSettled)
        {
            if (_stateTimer[i] <= 0f)
            {
                _restSubPhase[i] = RestLiftOff;
                _stateTimer[i] = 1.35f;
                _boostTimer[i] = 1.15f;
                _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
            }
        }
        else if (sub == RestLiftOff && _stateTimer[i] <= 0f)
        {
            EnterCruiseOrSchool(i, in prof, inGroup);
        }
    }

    private bool IsSeabedSpotFreeOfSettledFish(int i)
    {
        Vector3 bcI = GetBodyCenter(i);
        for (int j = 0; j < _count; j++)
        {
            if (j == i) continue;
            if (_state[j] == StateBenthicRest && _restSubPhase[j] == RestSettled)
            {
                float minSep = (_lengthM[i] + _lengthM[j]) * 0.52f + 0.18f;
                if (bcI.DistanceSquaredTo(GetBodyCenter(j)) < minSep * minSep)
                    return false;
            }
        }
        return true;
    }

    private void TransitionOnStateTimer(int i, in TagBehaviorProfile prof, bool inGroup, bool usePropNav, float reachDist, float distToTargetSq)
    {
        if (_state[i] == StateHover)
        {
            EnterCruiseOrSchool(i, in prof, inGroup);
            _hoverPitchTarget[i] = 0f;
            if (usePropNav)
            {
                int prefProp = prof.PropMode == PropModeHomeTether ? _homePropIdx[i] : -1;
                _wanderTarget[i] = PickPropTarget(i, prefProp);
                if (prof.PropMode == PropModeCrossProps)
                {
                    float legDist = _pos[i].DistanceTo(_wanderTarget[i]);
                    float effCruise = MathF.Max(0.12f, _speedCruise[i] * prof.CruiseSpeedMult);
                    _wanderTimer[i] = MathF.Max(_stateTimer[i], (legDist / effCruise) * 1.45f + 3.5f);
                }
            }
            else
            {
                _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
            }
            if (prof.BoostOnDepart)
                _boostTimer[i] = RandRange(ref _rng[i], 0.65f, 1.25f);
            return;
        }

        if (!_canStationHold[i])
        {
            EnterCruiseOrSchool(i, in prof, inGroup);
            return;
        }

        // School-migrating reef clouds stay coordinated with their SchoolUnit
        if (inGroup && prof.PropMode == PropModeSchoolMigrate)
        {
            EnterCruiseOrSchool(i, in prof, true);
            return;
        }

        // Cross-prop cruisers finish reaching their far rock before rolling hover
        if (prof.PropMode == PropModeCrossProps && prof.PreferFarProp && _props.Length > 0
            && distToTargetSq > (reachDist * 2.4f) * (reachDist * 2.4f) && _wanderTimer[i] > 1.5f)
        {
            _stateTimer[i] = 1.6f;
            return;
        }

        float roll = NextRand(ref _rng[i]);
        if (prof.BenthicRestWeight > 0f && roll < prof.BenthicRestWeight)
        {
            _state[i] = StateBenthicRest;
            _restSubPhase[i] = RestApproach;
            _homePos[i] = PickFlatSandSpot(i);
            _stateTimer[i] = 22.0f;
        }
        else if (prof.HoverWeight > 0f && roll < prof.BenthicRestWeight + prof.HoverWeight)
        {
            _state[i] = StateHover;
            _homePos[i] = prof.HoverNearFloor
                ? new Vector3(_pos[i].X, FloorY(_pos[i].X, _pos[i].Z) + _ventralM[i] + 0.14f, _pos[i].Z)
                : _pos[i];
            if (prof.PropMode == PropModeHomeTether && _homePropIdx[i] >= 0 && _homePropIdx[i] < _props.Length)
                _homePropOffset[i] = _homePos[i] - _props[_homePropIdx[i]].Center;
            _stateTimer[i] = RandRange(ref _rng[i], prof.HoverMinS, prof.HoverMaxS);
            _hoverPitchTarget[i] = (prof.HoverPitchMinRad != 0f || prof.HoverPitchMaxRad != 0f)
                ? RandRange(ref _rng[i], prof.HoverPitchMinRad, prof.HoverPitchMaxRad)
                : 0f;
        }
        else
        {
            EnterCruiseOrSchool(i, in prof, inGroup);
        }
    }
}
