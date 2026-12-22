using Godot;
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.CompilerServices;

/// <summary>
/// Unified 84-species 3D fish patrol, schooling (Boids + soft group anchor + lightweight leader),
/// ecological FSM, 3D Context Steering, real-time analytic SDF avoidance (arbitrary polygon tank walls,
/// bilinear sand heightfield, arched viewing passages, dynamic prop OBBs), predator repulsion,
/// and axial-capsule anti-clipping solver.
/// </summary>
public partial class FishPatrolSolver : RefCounted
{
    public const int SurfaceTierSubmerged = 0;   // Strictly underwater (dorsal + tail + bank below wave trough)
    public const int SurfaceTierFinSkim = 1;     // Pelagic surface cruiser (dorsal fin tip may lightly skim meniscus; trunk strictly submerged)
    public const int SurfaceTierAirBreather = 2; // Air-breather (snout/blowhole kisses meniscus during StateSurfaceBreathe only)

    public const int StateCruise = 0;
    public const int StateHover = 1;
    public const int StateBenthicRest = 2;
    public const int StateSurfaceBreathe = 3;
    public const int StateSchool = 4;
    public const int StateExternalTakeover = 5;


    private const int RestApproach = 0;
    private const int RestSettled = 1;
    private const int RestLiftOff = 2;

    private const int SlotCount = 24;
    private const int HashMaskX = 63;
    private const int HashMaskY = 31;
    private const int HashMaskZ = 63;
    private const int HashSize = (HashMaskX + 1) * (HashMaskY + 1) * (HashMaskZ + 1);
    private const int MaxNeighborCandidates = 28;
    private const int MaxNeighborsUsed = 12;

    private static readonly Vector3[] SlotDirs = BuildSlotDirections();
    private static readonly int[][] SlotNeighbors = BuildSlotNeighborIndices();
    private static readonly float[][] SlotNeighborWeights = BuildSlotNeighborWeights();

    private struct PropObstacle
    {
        public Vector3 Center;
        public Vector3 AxisX;
        public Vector3 AxisY;
        public Vector3 AxisZ;
        public Vector3 HalfExtents;
        public float BoundingRadius;
        public bool Soft;
    }

    private struct PassageSegment
    {
        public Vector2 A;
        public Vector2 B;
        public float RadiusA;
        public float RadiusB;
        public float WallHeight;
        public float InvLenSq;
        public Vector2 Delta;
    }

    private struct PassageRoom
    {
        public Vector2 Center;
        public float Radius;
        public float WallHeight;
    }

    private struct GroupState
    {
        public string Id;
        public Vector3 AnchorPos;
        public Vector3 AnchorVel;
        public Vector3 AnchorTarget;
        public float AnchorTimer;
        public int LeaderIndex;
        public int MemberCount;
        public float AvgLength;
        public float DepthMinFrac;
        public float DepthMaxFrac;
        public float CruiseSpeed;
        public float PacePhase;
        public float PacePeriod;
        public float PaceMult;
        public int ReefAnchorPropIdx;
        public int PrevAnchorPropIdx;
        public int PropMode;
        public float SwitchPropChance;
        public float AnchorMinS;
        public float AnchorMaxS;
        public int SchoolDensity; // 0=loose, 1=reef_cloud_crest, 2=tight_baitball, 3=pelagic_pack
        public SchoolProfileConfig Weights;
        public float ScaredTimer;
        public Vector3 ScaredEscapeDir;
        public uint Rng;
    }

    // Tank geometry
    private const int ContourGridRes = 64;
    private const float ContourGridPad = 2.5f;
    private Vector2[] _contour = Array.Empty<Vector2>();
    private Rect2 _box = new Rect2(-3f, -2f, 6f, 4f);
    private Vector2 _gridOrigin = new Vector2(-5.5f, -4.5f);
    private float _invGridW = 1f / 11f;
    private float _invGridH = 1f / 9f;
    private float[] _contourSdfGrid = Array.Empty<float>();
    private Vector2[] _contourGradGrid = Array.Empty<Vector2>();
    private float _waterline = 2.4f;
    private float _baseFloorY = 0.12f;
    private bool _bareSubstrate = false;
    private float[] _heights = Array.Empty<float>();
    private int _heightGrid = 24;
    private float _tankSpan = 6f;

    // Navigable open-water basin & pelagic racetrack circuit (Churaumi / PZ2 perimeter circuit)
    private const int CircuitCount = 40;
    private readonly Vector2[] _circuitPts = new Vector2[CircuitCount];
    private readonly float[] _circuitClear = new float[CircuitCount];
    private float _circuitPerimeter = 0f;
    private bool _hasCircuit = false;
    private Vector2 _navSafeCenter = Vector2.Zero;
    private float _navMaxClearance = 1f;
    private float _navEffectiveSpan = 6f;

    // Obstacles
    private PropObstacle[] _props = Array.Empty<PropObstacle>();
    private int[] _nearProps = new int[32];
    private int _nearPropCount = 0;
    private PassageSegment[] _passageSegments = Array.Empty<PassageSegment>();
    private PassageRoom[] _passageRooms = Array.Empty<PassageRoom>();

    // Per-fish SOA data
    private int _count = 0;
    private int _capacity = 0;
    private ulong[] _tags = Array.Empty<ulong>();
    private string[][] _tagNames = Array.Empty<string[]>();
    private bool[] _isSchoolUnit = Array.Empty<bool>();
    private int[] _trophic = Array.Empty<int>();
    private int[] _groupIndex = Array.Empty<int>();
    private float[] _lengthM = Array.Empty<float>();
    private float[] _ventralM = Array.Empty<float>();
    private float[] _dorsalM = Array.Empty<float>();
    private float[] _noseM = Array.Empty<float>();
    private float[] _tailM = Array.Empty<float>();
    private float[] _halfWidthM = Array.Empty<float>();
    private float[] _bodySpanM = Array.Empty<float>();
    private bool[] _isColossal = Array.Empty<bool>();
    private int[] _surfaceTier = Array.Empty<int>();
    private bool[] _usesCircuit = Array.Empty<bool>();
    private float[] _circuitDir = Array.Empty<float>();
    private float[] _circuitLaneFrac = Array.Empty<float>();
    // Unified PZ2-aligned Perception & Logic Radii (computed ONCE per fish from length_m + tags!)
    private float[] _visionRadius = Array.Empty<float>();     // NeighbourhoodRadius (scales 1.15m..11.5m!)
    private float[] _fovCos = Array.Empty<float>();           // cos(FOV/2)
    private float[] _fovDeg = Array.Empty<float>();           // FOV degrees (235°..300°)
    private float[] _avoidRadius = Array.Empty<float>();      // AvoidanceRadius (soft personal space & TTC)
    private float[] _collisionRadius = Array.Empty<float>();  // CollisionRadius (hard body envelope)
    private float[] _raycastDist = Array.Empty<float>();      // RaycastDistance (context probe reach)
    private float[] _fleeSphereRadius = Array.Empty<float>(); // Active predator FleeSphere (>0 only for tagged predators)
    private float[] _yieldRadius = Array.Empty<float>();      // Calm yield corridor (>0 for giant_gentle)
    private float[] _speedMin = Array.Empty<float>();
    private float[] _speedCruise = Array.Empty<float>();
    private float[] _speedBurst = Array.Empty<float>();
    private float[] _turnRadiusMin = Array.Empty<float>();
    private float[] _turnRadiusCruise = Array.Empty<float>();
    private float[] _bodyDelayS = Array.Empty<float>();
    private bool[] _canPectoralPivot = Array.Empty<bool>();
    private float[] _maxBankRad = Array.Empty<float>();
    private float[] _depthMinFrac = Array.Empty<float>();
    private float[] _depthMaxFrac = Array.Empty<float>();
    private bool[] _canStationHold = Array.Empty<bool>();
    private TagBehaviorProfile[] _profile = Array.Empty<TagBehaviorProfile>();
    private int[] _homePropIdx = Array.Empty<int>();
    private int[] _lastPropIdx = Array.Empty<int>();
    private Vector3[] _homePropOffset = Array.Empty<Vector3>();
    private int _propsChangedFrame = -99;
    private float[] _hoverPitchTarget = Array.Empty<float>();
    private bool[] _isAirBreather = Array.Empty<bool>();
    private bool[] _isObligateRam = Array.Empty<bool>();
    private bool[] _supportsBurstCoast = Array.Empty<bool>();
    private bool[] _isMobuliform = Array.Empty<bool>();
    private float[] _gaitCycleS = Array.Empty<float>();
    private float[] _gaitDuty = Array.Empty<float>();
    private float[] _pacePhase = Array.Empty<float>();
    private float[] _pacePeriod = Array.Empty<float>();
    private float[] _boostTimer = Array.Empty<float>();
    private float[] _handedness = Array.Empty<float>();

    // Dynamic state & output buffers
    private Vector3[] _pos = Array.Empty<Vector3>();
    private Vector3[] _bodyCenter = Array.Empty<Vector3>();
    private Vector3[] _vel = Array.Empty<Vector3>();
    private Vector3[] _forward = Array.Empty<Vector3>();
    private float[] _speed = Array.Empty<float>();
    private float[] _yaw = Array.Empty<float>();
    private float[] _pitch = Array.Empty<float>();
    private float[] _yawRate = Array.Empty<float>();
    private float[] _pitchRate = Array.Empty<float>();
    private float[] _maxPitchRad = Array.Empty<float>();
    private float[] _bankRoll = Array.Empty<float>();
    private float[] _gaitDrive = Array.Empty<float>();
    private float[] _gaitPhase = Array.Empty<float>();
    private int[] _state = Array.Empty<int>();
    private int[] _restSubPhase = Array.Empty<int>();
    private float[] _restFactor = Array.Empty<float>();
    private float[] _breathePauseTimer = Array.Empty<float>();
    private float[] _stateTimer = Array.Empty<float>();
    private float[] _breatheTimer = Array.Empty<float>();
    private Vector3[] _wanderTarget = Array.Empty<Vector3>();
    private float[] _wanderTimer = Array.Empty<float>();
    private Vector3[] _homePos = Array.Empty<Vector3>();
    private Vector3[] _externalTarget = Array.Empty<Vector3>();
    private float[] _externalTimer = Array.Empty<float>();
    private Vector3[] _scareVec = Array.Empty<Vector3>();
    private float[] _scareTimer = Array.Empty<float>();
    private Vector3[] _smoothSteerDir = Array.Empty<Vector3>();
    private float[] _passSide = Array.Empty<float>();
    private float[] _passCommitTimer = Array.Empty<float>();
    private Vector3[] _prevStepPos = Array.Empty<Vector3>();
    private float[] _stallTimer = Array.Empty<float>();
    private float[] _unwedgeTimer = Array.Empty<float>();
    private Vector3[] _unwedgeDir = Array.Empty<Vector3>();
    private float[] _unwedgeTurnSign = Array.Empty<float>();
    private Vector3[] _avoidHintDir = Array.Empty<Vector3>();
    private float[] _avoidHintWeight = Array.Empty<float>();
    private uint[] _rng = Array.Empty<uint>();

    // Cached staggered neighbor & context steering for large counts
    private Vector3[] _cachedAlign = Array.Empty<Vector3>();
    private Vector3[] _cachedCohesion = Array.Empty<Vector3>();
    private Vector3[] _cachedSeparation = Array.Empty<Vector3>();
    private Vector3[] _smoothSeparation = Array.Empty<Vector3>();
    private float[] _cachedFollowBrake = Array.Empty<float>();
    private Vector3[] _cachedBlockDir = Array.Empty<Vector3>();
    private float[] _cachedAvoidUrgency = Array.Empty<float>();
    private Vector3[] _cachedSteerDir = Array.Empty<Vector3>();
    private int[] _cachedNeighborCount = Array.Empty<int>();

    // Spatial hash scratch (zero alloc per frame)
    private readonly int[] _hashHeads = new int[HashSize];
    private int[] _hashNext = Array.Empty<int>();
    private int[] _hashUsed = Array.Empty<int>();
    // Unified registry of all FleeSphere emitters (predators) & Yield emitters (gentle giants)
    private int[] _threatIndices = Array.Empty<int>();
    private int _threatCount = 0;
    // Large-body registry (length >= LargeFishThresholdM = 0.75m) so large benthic/pelagic fish NEVER fall through the hash grid!
    private int[] _largeFishIndices = Array.Empty<int>();
    private int _largeFishCount = 0;
    private readonly int[] _pass1HitI = new int[256];
    private readonly int[] _pass1HitJ = new int[256];

    // Context steering scratch
    private readonly float[] _interest = new float[SlotCount];
    private readonly float[] _danger = new float[SlotCount];
    private readonly float[] _vertDanger = new float[SlotCount];
    private readonly float[] _bledDanger = new float[SlotCount];

    // Groups
    private readonly List<GroupState> _groups = new();
    private readonly Dictionary<string, int> _groupMap = new();

    private int _frame = 0;
    private float _elapsed = 0f;
    private double _lastStepUs = 0.0;
    private bool _tankConfigured = false;

    public int FishCount => _count;
    public double GetLastStepMicroseconds() => _lastStepUs;
    public float GetNavEffectiveSpan() => _navEffectiveSpan;
    public float GetNavMaxClearance() => _navMaxClearance;
    public Vector2[] GetPelagicCircuit() => _hasCircuit ? (Vector2[])_circuitPts.Clone() : Array.Empty<Vector2>();
    public int GetSurfaceTier(int fishIndex) => (fishIndex >= 0 && fishIndex < _count) ? _surfaceTier[fishIndex] : SurfaceTierSubmerged;

    public static string GetFishStateName(int state) => state switch
    {
        StateCruise => "Cruise",
        StateHover => "Hover",
        StateBenthicRest => "BenthicRest",
        StateSurfaceBreathe => "SurfaceBreathe",
        StateSchool => "School",
        StateExternalTakeover => "ExternalTakeover",
        _ => "Unknown"
    };

    private static Vector3[] BuildSlotDirections()
    {
        var dirs = new Vector3[SlotCount];
        int k = 0;
        // 12 horizontal equatorial slots (every 30 deg)
        for (int i = 0; i < 12; i++)
        {
            float a = MathF.Tau * i / 12f;
            dirs[k++] = new Vector3(MathF.Cos(a), 0f, MathF.Sin(a));
        }
        // 6 upper-mid slots (+22 deg natural 3D climb elevation)
        float elev = 22f * MathF.PI / 180f;
        float cy = MathF.Sin(elev);
        float cr = MathF.Cos(elev);
        for (int i = 0; i < 6; i++)
        {
            float a = MathF.Tau * (i + 0.25f) / 6f;
            dirs[k++] = new Vector3(MathF.Cos(a) * cr, cy, MathF.Sin(a) * cr).Normalized();
        }
        // 6 lower-mid slots (-22 deg natural 3D dive elevation)
        for (int i = 0; i < 6; i++)
        {
            float a = MathF.Tau * (i + 0.75f) / 6f;
            dirs[k++] = new Vector3(MathF.Cos(a) * cr, -cy, MathF.Sin(a) * cr).Normalized();
        }
        return dirs;
    }

    private static int[][] BuildSlotNeighborIndices()
    {
        var list = new int[SlotCount][];
        for (int i = 0; i < SlotCount; i++)
        {
            var tmp = new List<int>();
            for (int j = 0; j < SlotCount; j++)
            {
                if (i != j && SlotDirs[i].Dot(SlotDirs[j]) > 0.72f)
                    tmp.Add(j);
            }
            list[i] = tmp.ToArray();
        }
        return list;
    }

    private static float[][] BuildSlotNeighborWeights()
    {
        var list = new float[SlotCount][];
        for (int i = 0; i < SlotCount; i++)
        {
            int[] nbrs = SlotNeighbors[i];
            list[i] = new float[nbrs.Length];
            for (int k = 0; k < nbrs.Length; k++)
                list[i][k] = SlotDirs[i].Dot(SlotDirs[nbrs[k]]) * 0.65f;
        }
        return list;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float NextRand(ref uint state)
    {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        return (state & 0x00FFFFFFu) * (1f / 16777216f);
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float RandRange(ref uint state, float min, float max) => min + (max - min) * NextRand(ref state);

    public void ConfigureTank(
        Vector2[] contour,
        float waterline,
        float baseFloorY,
        bool bareSubstrate,
        float[] heights,
        int heightGrid,
        Rect2 box)
    {
        _contour = contour != null && contour.Length >= 3 ? (Vector2[])contour.Clone() : new[]
        {
            new Vector2(-3f, -2f), new Vector2(3f, -2f), new Vector2(3f, 2f), new Vector2(-3f, 2f)
        };
        _waterline = MathF.Max(0.3f, waterline);
        _baseFloorY = MathF.Max(0.01f, baseFloorY);
        _bareSubstrate = bareSubstrate;
        _heightGrid = Math.Max(1, heightGrid);
        int expected = (_heightGrid + 1) * (_heightGrid + 1);
        _heights = heights != null && heights.Length == expected ? (float[])heights.Clone() : Array.Empty<float>();
        _box = box.Size.X > 0.05f && box.Size.Y > 0.05f ? box : ComputeContourRect(_contour);
        _gridOrigin = _box.Position - new Vector2(ContourGridPad, ContourGridPad);
        _invGridW = 1f / MathF.Max(1e-4f, _box.Size.X + ContourGridPad * 2f);
        _invGridH = 1f / MathF.Max(1e-4f, _box.Size.Y + ContourGridPad * 2f);
        _tankSpan = MathF.Max(0.6f, MathF.Min(_box.Size.X, _box.Size.Y));
        BakeContourSdfGrid();
        _tankConfigured = true;
        RebuildNavigableCircuit();

        // Re-clamp existing fish and group anchors safely inside updated tank geometry
        for (int i = 0; i < _count; i++)
        {
            float clear = HardClearance(i);
            _pos[i] = ProjectIntoSafeWater(_pos[i], clear, i);
            _homePos[i] = ProjectIntoSafeWater(_homePos[i], clear, i);
            _wanderTarget[i] = PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]);
        }
        for (int g = 0; g < _groups.Count; g++)
        {
            var grp = _groups[g];
            float clear = MathF.Max(0.18f, grp.AvgLength * 0.55f);
            grp.AnchorPos = ProjectIntoSafeWater(grp.AnchorPos, clear, -1);
            grp.AnchorTarget = PickSafeGroupPoint(ref grp);
            _groups[g] = grp;
        }
    }

    private static Rect2 ComputeContourRect(Vector2[] contour)
    {
        float minX = float.MaxValue, minZ = float.MaxValue, maxX = float.MinValue, maxZ = float.MinValue;
        for (int i = 0; i < contour.Length; i++)
        {
            minX = MathF.Min(minX, contour[i].X);
            minZ = MathF.Min(minZ, contour[i].Y);
            maxX = MathF.Max(maxX, contour[i].X);
            maxZ = MathF.Max(maxZ, contour[i].Y);
        }
        return new Rect2(minX, minZ, MathF.Max(0.5f, maxX - minX), MathF.Max(0.5f, maxZ - minZ));
    }

    public void SetPassage(Godot.Collections.Array segments, Godot.Collections.Array rooms)
    {
        if (segments != null && segments.Count > 0)
        {
            var list = new List<PassageSegment>(segments.Count);
            foreach (Variant v in segments)
            {
                if (v.VariantType != Variant.Type.Dictionary) continue;
                var d = v.AsGodotDictionary();
                Vector2 a = d.ContainsKey("a") ? d["a"].AsVector2() : Vector2.Zero;
                Vector2 b = d.ContainsKey("b") ? d["b"].AsVector2() : Vector2.Zero;
                Vector2 delta = b - a;
                float lenSq = delta.LengthSquared();
                if (lenSq < 1e-6f) continue;
                list.Add(new PassageSegment
                {
                    A = a,
                    B = b,
                    Delta = delta,
                    InvLenSq = 1f / lenSq,
                    RadiusA = d.ContainsKey("r_a") ? (float)d["r_a"].AsDouble() : 1.1f,
                    RadiusB = d.ContainsKey("r_b") ? (float)d["r_b"].AsDouble() : 1.1f,
                    WallHeight = d.ContainsKey("wall_height") ? (float)d["wall_height"].AsDouble() : 1.4f
                });
            }
            _passageSegments = list.ToArray();
        }
        else
        {
            _passageSegments = Array.Empty<PassageSegment>();
        }

        if (rooms != null && rooms.Count > 0)
        {
            var list = new List<PassageRoom>(rooms.Count);
            foreach (Variant v in rooms)
            {
                if (v.VariantType != Variant.Type.Dictionary) continue;
                var d = v.AsGodotDictionary();
                list.Add(new PassageRoom
                {
                    Center = d.ContainsKey("center") ? d["center"].AsVector2() : Vector2.Zero,
                    Radius = d.ContainsKey("radius") ? (float)d["radius"].AsDouble() : 1.8f,
                    WallHeight = d.ContainsKey("wall_height") ? (float)d["wall_height"].AsDouble() : 1.4f
                });
            }
            _passageRooms = list.ToArray();
        }
        else
        {
            _passageRooms = Array.Empty<PassageRoom>();
        }
        if (_tankConfigured)
            RebuildNavigableCircuit();
    }

    public void SetProps(Godot.Collections.Array propList)
    {
        if (propList == null || propList.Count == 0)
        {
            _props = Array.Empty<PropObstacle>();
        }
        else
        {
            var list = new List<PropObstacle>(propList.Count);
            foreach (Variant v in propList)
            {
                if (v.VariantType != Variant.Type.Dictionary) continue;
                var d = v.AsGodotDictionary();
                Transform3D xform = d.ContainsKey("transform") ? d["transform"].AsTransform3D() : Transform3D.Identity;
                Aabb localBounds = d.ContainsKey("bounds") ? d["bounds"].AsAabb() : new Aabb(-Vector3.One * 0.5f, Vector3.One);
                bool soft = d.ContainsKey("soft") && d["soft"].AsBool();
                if (!xform.IsFinite() || !localBounds.IsFinite()) continue;

                Vector3 localCenter = localBounds.Position + localBounds.Size * 0.5f;
                Vector3 worldCenter = xform * localCenter;
                Vector3 colX = xform.Basis.X;
                Vector3 colY = xform.Basis.Y;
                Vector3 colZ = xform.Basis.Z;
                float sx = colX.Length();
                float sy = colY.Length();
                float sz = colZ.Length();
                if (sx < 1e-4f || sy < 1e-4f || sz < 1e-4f) continue;

                // Compact OBB shrink factor (0.86) avoids boxy air pockets around organic rocks/corals
                float shrink = soft ? 0.72f : 0.86f;
                Vector3 halfExt = new Vector3(
                    MathF.Max(0.03f, localBounds.Size.X * 0.5f * sx * shrink),
                    MathF.Max(0.03f, localBounds.Size.Y * 0.5f * sy * shrink),
                    MathF.Max(0.03f, localBounds.Size.Z * 0.5f * sz * shrink)
                );
                list.Add(new PropObstacle
                {
                    Center = worldCenter,
                    AxisX = colX / sx,
                    AxisY = colY / sy,
                    AxisZ = colZ / sz,
                    HalfExtents = halfExt,
                    BoundingRadius = halfExt.Length(),
                    Soft = soft
                });
            }
            _props = list.ToArray();
        }
        _propsChangedFrame = _frame;
        if (_tankConfigured)
            RebuildNavigableCircuit();

        // Live prop-follow sync: when a player drags or clears coral/reef props, loyal reef dwellers & reef-crest clouds
        // immediately update or clear their perch anchors so no stale indices remain!
        for (int g = 0; g < _groups.Count; g++)
        {
            var grp = _groups[g];
            if (grp.PropMode == PropModeSchoolMigrate)
            {
                if (_props.Length == 0)
                {
                    grp.ReefAnchorPropIdx = -1;
                }
                else
                {
                    if (grp.ReefAnchorPropIdx < 0 || grp.ReefAnchorPropIdx >= _props.Length || _props[grp.ReefAnchorPropIdx].Soft)
                        grp.ReefAnchorPropIdx = FindBestHardPropIndex(grp.AnchorPos);
                    if (grp.ReefAnchorPropIdx >= 0)
                        grp.AnchorTarget = ComputeReefCrestTarget(grp.ReefAnchorPropIdx, ref grp.Rng);
                }
                _groups[g] = grp;
            }
        }
        for (int i = 0; i < _count; i++)
        {
            int pMode = _profile[i].PropMode;
            if (pMode == PropModeNone || pMode == PropModeSchoolMigrate) continue;
            if (_props.Length == 0)
            {
                _homePropIdx[i] = -1;
                _lastPropIdx[i] = -1;
                continue;
            }
            if (pMode == PropModeHomeTether)
            {
                if (_homePropIdx[i] < 0 || _homePropIdx[i] >= _props.Length || _props[_homePropIdx[i]].Soft)
                    AssignHomeProp(i);
                else if (_homePropIdx[i] >= 0)
                {
                    Vector3 movedAnchor = _props[_homePropIdx[i]].Center + _homePropOffset[i];
                    _homePos[i] = ProjectIntoSafeWater(movedAnchor, HardClearance(i), i);
                    _wanderTarget[i] = PickPropTarget(i, _homePropIdx[i]);
                }
            }
            else if (_lastPropIdx[i] >= _props.Length)
            {
                _lastPropIdx[i] = -1;
            }
        }
    }

    public void ClearFish()
    {
        _count = 0;
        _threatCount = 0;
        _largeFishCount = 0;
        _groups.Clear();
        _groupMap.Clear();
    }

    private void EnsureCapacity(int needed)
    {
        if (needed <= _capacity) return;
        int next = Math.Max(32, Math.Max(_capacity * 2, needed));
        Array.Resize(ref _tags, next);
        Array.Resize(ref _tagNames, next);
        Array.Resize(ref _isSchoolUnit, next);
        Array.Resize(ref _trophic, next);
        Array.Resize(ref _groupIndex, next);
        Array.Resize(ref _lengthM, next);
        Array.Resize(ref _ventralM, next);
        Array.Resize(ref _dorsalM, next);
        Array.Resize(ref _noseM, next);
        Array.Resize(ref _tailM, next);
        Array.Resize(ref _halfWidthM, next);
        Array.Resize(ref _bodySpanM, next);
        Array.Resize(ref _isColossal, next);
        Array.Resize(ref _surfaceTier, next);
        Array.Resize(ref _usesCircuit, next);
        Array.Resize(ref _circuitDir, next);
        Array.Resize(ref _circuitLaneFrac, next);
        Array.Resize(ref _visionRadius, next);
        Array.Resize(ref _fovCos, next);
        Array.Resize(ref _fovDeg, next);
        Array.Resize(ref _avoidRadius, next);
        Array.Resize(ref _collisionRadius, next);
        Array.Resize(ref _raycastDist, next);
        Array.Resize(ref _fleeSphereRadius, next);
        Array.Resize(ref _yieldRadius, next);
        Array.Resize(ref _speedMin, next);
        Array.Resize(ref _speedCruise, next);
        Array.Resize(ref _speedBurst, next);
        Array.Resize(ref _turnRadiusMin, next);
        Array.Resize(ref _turnRadiusCruise, next);
        Array.Resize(ref _bodyDelayS, next);
        Array.Resize(ref _canPectoralPivot, next);
        Array.Resize(ref _maxBankRad, next);
        Array.Resize(ref _depthMinFrac, next);
        Array.Resize(ref _depthMaxFrac, next);
        Array.Resize(ref _canStationHold, next);
        Array.Resize(ref _profile, next);
        Array.Resize(ref _homePropIdx, next);
        Array.Resize(ref _lastPropIdx, next);
        Array.Resize(ref _homePropOffset, next);
        Array.Resize(ref _hoverPitchTarget, next);
        Array.Resize(ref _isAirBreather, next);
        Array.Resize(ref _isObligateRam, next);
        Array.Resize(ref _supportsBurstCoast, next);
        Array.Resize(ref _isMobuliform, next);
        Array.Resize(ref _gaitCycleS, next);
        Array.Resize(ref _gaitDuty, next);
        Array.Resize(ref _pacePhase, next);
        Array.Resize(ref _pacePeriod, next);
        Array.Resize(ref _boostTimer, next);
        Array.Resize(ref _handedness, next);

        Array.Resize(ref _pos, next);
        Array.Resize(ref _bodyCenter, next);
        Array.Resize(ref _vel, next);
        Array.Resize(ref _forward, next);
        Array.Resize(ref _speed, next);
        Array.Resize(ref _yaw, next);
        Array.Resize(ref _pitch, next);
        Array.Resize(ref _yawRate, next);
        Array.Resize(ref _pitchRate, next);
        Array.Resize(ref _maxPitchRad, next);
        Array.Resize(ref _bankRoll, next);
        Array.Resize(ref _gaitDrive, next);
        Array.Resize(ref _gaitPhase, next);
        Array.Resize(ref _state, next);
        Array.Resize(ref _restSubPhase, next);
        Array.Resize(ref _restFactor, next);
        Array.Resize(ref _breathePauseTimer, next);
        Array.Resize(ref _stateTimer, next);
        Array.Resize(ref _breatheTimer, next);
        Array.Resize(ref _wanderTarget, next);
        Array.Resize(ref _wanderTimer, next);
        Array.Resize(ref _homePos, next);
        Array.Resize(ref _externalTarget, next);
        Array.Resize(ref _externalTimer, next);
        Array.Resize(ref _scareVec, next);
        Array.Resize(ref _scareTimer, next);
        Array.Resize(ref _smoothSteerDir, next);
        Array.Resize(ref _passSide, next);
        Array.Resize(ref _passCommitTimer, next);
        Array.Resize(ref _prevStepPos, next);
        Array.Resize(ref _stallTimer, next);
        Array.Resize(ref _unwedgeTimer, next);
        Array.Resize(ref _unwedgeDir, next);
        Array.Resize(ref _unwedgeTurnSign, next);
        Array.Resize(ref _avoidHintDir, next);
        Array.Resize(ref _avoidHintWeight, next);
        Array.Resize(ref _rng, next);

        Array.Resize(ref _cachedAlign, next);
        Array.Resize(ref _cachedCohesion, next);
        Array.Resize(ref _cachedSeparation, next);
        Array.Resize(ref _smoothSeparation, next);
        Array.Resize(ref _cachedFollowBrake, next);
        Array.Resize(ref _cachedBlockDir, next);
        Array.Resize(ref _cachedAvoidUrgency, next);
        Array.Resize(ref _cachedSteerDir, next);
        Array.Resize(ref _cachedNeighborCount, next);

        Array.Resize(ref _hashNext, next);
        Array.Resize(ref _hashUsed, next);
        Array.Resize(ref _threatIndices, next);
        Array.Resize(ref _largeFishIndices, next);
        _capacity = next;
    }

    private struct ParsedFishMeta
    {
        public string Mode;
        public string HoldType;
        public string VentMode;
        public bool CanHoldMeta;
        public float MaxBankDeg;
        public float BasePeriodS;
        public float BlMin;
        public float BlCruise;
        public float BlBurst;
        public float TrMinBl;
        public float TrCruiseBl;
    }

    public int AddFish(Godot.Collections.Dictionary spec)
    {
        EnsureTagDbLoaded();

        int i = _count;
        EnsureCapacity(i + 1);
        _count++;

        string species = spec.ContainsKey("species") ? spec["species"].AsString() : "unknown";
        float lengthM = spec.ContainsKey("length_m") ? MathF.Max(0.04f, (float)spec["length_m"].AsDouble()) : 0.45f;
        uint seed = spec.ContainsKey("seed") ? (uint)Math.Max(1, spec["seed"].AsInt32()) : (uint)(0x9E3779B9u ^ (uint)((i + 1) * 2654435761u));
        if (seed == 0) seed = 1u;

        ParsedFishMeta meta = ParseLocomotionMeta(spec);
        ResolveFishTagsAndProfile(
            species, spec, in meta,
            out ulong tags, out string[] tagNames, out bool isSchoolUnit, out int trophic, out bool hasFleeSphere, out TagBehaviorProfile prof);

        AssignPerceptionAndKinematics(i, species, lengthM, spec, in meta, tags, tagNames, isSchoolUnit, trophic, hasFleeSphere, in prof, ref seed);
        Vector3 initFwd = InitializeSpatialPose(i, spec, lengthM, tags, ref seed);
        RegisterGroupMembership(i, species, spec, lengthM, tags, isSchoolUnit, in prof, initFwd, seed);
        InitializeSpawnBehaviorState(i, in prof, initFwd);
        return i;
    }

    private static ParsedFishMeta ParseLocomotionMeta(Godot.Collections.Dictionary spec)
    {
        var meta = spec.ContainsKey("locomotion_meta") && spec["locomotion_meta"].VariantType == Variant.Type.Dictionary
            ? spec["locomotion_meta"].AsGodotDictionary()
            : new Godot.Collections.Dictionary();

        var parsed = new ParsedFishMeta
        {
            Mode = meta.ContainsKey("locomotion_mode") ? meta["locomotion_mode"].AsString().ToLowerInvariant() : "subcarangiform",
            HoldType = meta.ContainsKey("station_hold_type") ? meta["station_hold_type"].AsString().ToLowerInvariant() : "midwater_hover",
            VentMode = meta.ContainsKey("ventilation_mode") ? meta["ventilation_mode"].AsString().ToLowerInvariant() : "buccal_pump",
            CanHoldMeta = !meta.ContainsKey("can_station_hold") || meta["can_station_hold"].AsBool(),
            MaxBankDeg = meta.ContainsKey("max_bank_deg") ? (float)meta["max_bank_deg"].AsDouble() : 12f,
            BasePeriodS = meta.ContainsKey("base_period_s") ? MathF.Max(0.8f, (float)meta["base_period_s"].AsDouble()) : 2.0f,
            BlMin = 0f,
            BlCruise = 0.85f,
            BlBurst = 3.5f,
            TrMinBl = 0.32f,
            TrCruiseBl = 1.05f,
        };

        if (meta.ContainsKey("speed_bl_s") && meta["speed_bl_s"].VariantType == Variant.Type.Dictionary)
        {
            var sp = meta["speed_bl_s"].AsGodotDictionary();
            if (sp.ContainsKey("min")) parsed.BlMin = (float)sp["min"].AsDouble();
            if (sp.ContainsKey("cruise")) parsed.BlCruise = (float)sp["cruise"].AsDouble();
            if (sp.ContainsKey("burst")) parsed.BlBurst = (float)sp["burst"].AsDouble();
        }
        if (meta.ContainsKey("turn_radius_bl") && meta["turn_radius_bl"].VariantType == Variant.Type.Dictionary)
        {
            var tr = meta["turn_radius_bl"].AsGodotDictionary();
            if (tr.ContainsKey("min_tight")) parsed.TrMinBl = (float)tr["min_tight"].AsDouble();
            if (tr.ContainsKey("cruise")) parsed.TrCruiseBl = (float)tr["cruise"].AsDouble();
        }
        return parsed;
    }

    private static void ResolveFishTagsAndProfile(
        string species,
        Godot.Collections.Dictionary spec,
        in ParsedFishMeta meta,
        out ulong tags,
        out string[] tagNames,
        out bool isSchoolUnit,
        out int trophic,
        out bool hasFleeSphere,
        out TagBehaviorProfile prof)
    {
        tags = 0UL;
        isSchoolUnit = false;
        trophic = 1;
        hasFleeSphere = false;

        if (_tagDb.TryGetValue(species, out var dbRec))
        {
            tags = dbRec.Tags;
            tagNames = dbRec.TagNames;
            isSchoolUnit = dbRec.IsSchoolUnit;
            trophic = dbRec.Trophic;
            hasFleeSphere = dbRec.FleeSphere;
        }
        else
        {
            // Fallback for synthetic test species not listed in fish_behavior_tags.json
            var fallbackNames = new List<string>();
            if (!meta.CanHoldMeta || meta.VentMode.Contains("obligate_ram")) { tags |= TagObligateRam; fallbackNames.Add("obligate_ram"); }
            if (meta.VentMode.Contains("air_breather") || meta.Mode.Contains("cetacean")) { tags |= TagAirBreather; fallbackNames.Add("air_breather"); }
            if (meta.Mode.Contains("mobuliform")) { tags |= TagMobuliformWing; fallbackNames.Add("mobuliform_wing"); }
            if (meta.HoldType.Contains("seabed_flat") || meta.Mode.Contains("pleuronectiform")) { tags |= TagBenthicRest | TagFlatCamouflage; fallbackNames.Add("benthic_rest"); fallbackNames.Add("flat_camouflage"); }
            else if (meta.HoldType.Contains("benthic_rest") || meta.HoldType.Contains("riverbed_substrate_rest")) { tags |= TagBenthicRest; fallbackNames.Add("benthic_rest"); }
            else if (meta.HoldType.Contains("benthic")) { tags |= TagBenthicCruise; fallbackNames.Add("benthic_cruise"); }
            else if (meta.HoldType.Contains("anemone")) { tags |= TagReefHome; fallbackNames.Add("reef_home"); }
            else if (meta.HoldType.Contains("crevice")) { tags |= TagReefCrevice; fallbackNames.Add("reef_crevice"); }
            else if (meta.HoldType.Contains("school") || meta.Mode.Contains("school")) { isSchoolUnit = true; tags |= TagSchoolLoose; fallbackNames.Add("school_loose"); }
            if ((tags & TagObligateRam) == 0 && (tags & TagMobuliformWing) == 0 && (tags & TagBenthicCruise) == 0) { tags |= TagBurstCoast; fallbackNames.Add("burst_coast"); }
            if ((tags & TagObligateRam) != 0 && meta.Mode.Contains("shark")) { trophic = 3; hasFleeSphere = true; tags |= TagPredatorPelagic | TagWallFollow; fallbackNames.Add("predator_pelagic"); fallbackNames.Add("wall_follow"); }
            tagNames = fallbackNames.ToArray();
        }

        // Optional caller overrides for unit tests & runtime customization
        if (spec.ContainsKey("unit"))
            isSchoolUnit = spec["unit"].AsString().Equals("school", StringComparison.OrdinalIgnoreCase);
        if (spec.ContainsKey("trophic"))
            trophic = spec["trophic"].AsInt32();
        if (spec.ContainsKey("flee_sphere"))
            hasFleeSphere = spec["flee_sphere"].AsBool();
        if (spec.ContainsKey("tags") && spec["tags"].VariantType == Variant.Type.Array)
        {
            ulong overrideMask = 0UL;
            var overrideList = new List<string>();
            foreach (var tv in spec["tags"].AsGodotArray())
            {
                string ts = tv.AsString();
                if (TagNameToBit.TryGetValue(ts, out ulong bit))
                {
                    overrideMask |= bit;
                    overrideList.Add(ts);
                }
            }
            if (overrideMask != 0UL)
            {
                tags = overrideMask;
                tagNames = overrideList.ToArray();
            }
        }

        prof = ResolveTagProfile(tagNames, isSchoolUnit);
    }

    private void AssignPerceptionAndKinematics(
        int i,
        string species,
        float lengthM,
        Godot.Collections.Dictionary spec,
        in ParsedFishMeta meta,
        ulong tags,
        string[] tagNames,
        bool isSchoolUnit,
        int trophic,
        bool hasFleeSphere,
        in TagBehaviorProfile prof,
        ref uint seed)
    {
        bool isObligateRam = (tags & TagObligateRam) != 0 || !meta.CanHoldMeta;
        bool canHold = !isObligateRam;
        bool isAirBreather = (tags & TagAirBreather) != 0;
        bool isMobuliform = (tags & TagMobuliformWing) != 0;
        bool supportsBurstCoast = (tags & TagBurstCoast) != 0 && !isObligateRam && !isMobuliform;
        bool isGiantGentle = (tags & TagGiantGentle) != 0 || trophic < 0;

        float tankScaleSpeedCap = MathF.Max(0.45f, _tankSpan * 0.28f);
        float minCruiseFloor = Math.Clamp(0.06f + lengthM * 1.45f, 0.10f, 0.22f);
        // Colossal gentle giants (9~25m whales & whale sharks) glide with serene, weighty aquarium cruise speed (~1.05~1.35 m/s)
        float giantCruiseScale = (isGiantGentle && lengthM >= 6.0f) ? 0.56f : 1.0f;
        float cruiseMs = Math.Clamp(meta.BlCruise * lengthM * giantCruiseScale, minCruiseFloor, MathF.Min(isGiantGentle && lengthM >= 6.0f ? 1.40f : 2.4f, tankScaleSpeedCap));
        float minMs = canHold ? SafeClamp(meta.BlMin * lengthM * giantCruiseScale, 0f, cruiseMs * 0.45f)
                              : SafeClamp(MathF.Max(meta.BlMin * lengthM * giantCruiseScale, cruiseMs * 0.55f), MathF.Min(0.10f, cruiseMs * 0.85f), cruiseMs * 0.85f);
        float burstMs = Math.Clamp(MathF.Max(meta.BlBurst * lengthM * giantCruiseScale, cruiseMs * 1.75f), cruiseMs * 1.35f, MathF.Min(isGiantGentle && lengthM >= 6.0f ? 2.4f : 4.2f, tankScaleSpeedCap * 2.0f));

        float ventralM = spec.ContainsKey("ventral_m") && (float)spec["ventral_m"].AsDouble() > 0.005f
            ? (float)spec["ventral_m"].AsDouble()
            : MathF.Max(0.025f, lengthM * prof.VentralRatio);
        float dorsalM = spec.ContainsKey("dorsal_m") && (float)spec["dorsal_m"].AsDouble() > 0.005f
            ? (float)spec["dorsal_m"].AsDouble()
            : MathF.Max(0.035f, lengthM * 0.16f);
        float noseM = spec.ContainsKey("nose_m") && (float)spec["nose_m"].AsDouble() > 0.01f
            ? Math.Clamp((float)spec["nose_m"].AsDouble(), lengthM * 0.04f, lengthM * 0.45f)
            : lengthM * 0.10f;
        float tailM = spec.ContainsKey("tail_m") && (float)spec["tail_m"].AsDouble() > 0.02f
            ? Math.Clamp((float)spec["tail_m"].AsDouble(), lengthM * 0.45f, lengthM * 0.98f)
            : lengthM * 0.88f;
        float defaultHalfW = Math.Clamp(0.025f + lengthM * 0.125f, 0.032f, 3.40f);
        float halfWidthM = spec.ContainsKey("half_width_m") && (float)spec["half_width_m"].AsDouble() > 0.01f
            ? Math.Clamp((float)spec["half_width_m"].AsDouble(), lengthM * 0.04f, lengthM * 0.65f)
            : defaultHalfW;
        _noseM[i] = noseM;
        _tailM[i] = tailM;
        _halfWidthM[i] = halfWidthM;
        float bodySpanM = MathF.Max(lengthM, halfWidthM * 2.2f);
        bool isColossal = bodySpanM >= 5.5f;
        _bodySpanM[i] = bodySpanM;
        _isColossal[i] = isColossal;
        bool isBenthicKind = (tags & (TagBenthicRest | TagBenthicCruise | TagFlatCamouflage)) != 0;
        bool canFinSkim = !isBenthicKind && (tags & (TagGiantGentle | TagPredatorPelagic | TagSurfaceHover)) != 0;
        _surfaceTier[i] = isAirBreather ? SurfaceTierAirBreather : (canFinSkim ? SurfaceTierFinSkim : SurfaceTierSubmerged);
        // Pelagic racetrack circuit (Churaumi / PZ2 perimeter circuit): active for open-pelagic / giant / wall-following cruisers
        // that do not tether/patrol reef props or rest on the seabed.
        bool usesCircuit = prof.PropMode == PropModeNone
            && !isBenthicKind
            && ((tags & (TagOpenPelagic | TagPredatorPelagic | TagGiantGentle | TagWallFollow)) != 0 || bodySpanM >= 1.5f);
        _usesCircuit[i] = usesCircuit;
        // Unified Kuroshio gyre direction (+1) for colossal giants, large apex pelagic sharks/rays (bodySpan >= 2.0m),
        // and pelagic schooling species so wide-bodied predators and schools never swim head-on against each other or their own anchor!
        bool unifiedGyre = isColossal || isSchoolUnit || (usesCircuit && bodySpanM >= 2.0f);
        _circuitDir[i] = unifiedGyre ? 1f : (NextRand(ref seed) < 0.78f ? 1f : -1f);
        _circuitLaneFrac[i] = RandRange(ref seed, -0.48f, 0.48f);

        // Unified PZ2-aligned Perception & Logic Radii (scales cleanly from 3.5cm tetras to 25m blue whales & wide-winged rays/humpbacks!)
        float rColl = MathF.Max(Math.Clamp(0.025f + lengthM * 0.14f, 0.04f, 3.20f), halfWidthM * 0.96f);
        float avoidScale = (tags & TagSchoolTight) != 0 ? 0.78f
                         : ((tags & TagSchoolReefCloud) != 0 ? 0.86f
                         : (isSchoolUnit ? 0.94f : 1.12f));
        float rAvoid = MathF.Max(Math.Clamp((0.11f + lengthM * 0.28f) * avoidScale, 0.12f, 5.50f), halfWidthM * 1.15f);
        float visionScale = ((tags & (TagPredatorPelagic | TagSchoolTight | TagSchoolPelagic)) != 0) ? 1.18f : 1.0f;
        float rVision = Math.Clamp((0.95f + lengthM * 2.45f) * visionScale, 1.15f, 42.0f);
        float fovDeg = ((tags & TagPreySmall) != 0 || lengthM < 0.35f) ? 300f
                     : ((lengthM >= 1.20f || (tags & TagPredatorPelagic) != 0) ? 235f : 270f);

        // PZ2 TightestMultipleOfLength alignment: long non-pivoting bodies carve wider sweeping arcs
        float minBlFloor = (!canHold || lengthM >= 1.0f) ? 0.70f : 0.16f;
        float cruiseBlFloor = (!canHold || lengthM >= 1.0f) ? 1.55f : 0.65f;
        float rMinTurn = MathF.Max(0.10f, MathF.Max(meta.TrMinBl, minBlFloor) * lengthM);
        float rCruiseTurn = MathF.Max(rMinTurn * 1.35f, MathF.Max(meta.TrCruiseBl, cruiseBlFloor) * lengthM);
        float rLookInit = MathF.Min(rCruiseTurn, _tankSpan * 0.36f);
        float rRaycast = Math.Clamp(MathF.Max(rColl * 3.0f, MathF.Max(cruiseMs * 1.35f + lengthM * 0.85f, rLookInit * 1.25f)), 0.32f, 28.0f);
        float rFleeSphere = hasFleeSphere ? Math.Clamp(0.22f + lengthM * 1.12f, 0.38f, 4.2f) : 0f;
        float rYield = (!hasFleeSphere && isGiantGentle) ? Math.Clamp(0.60f + lengthM * 0.70f, 0.95f, 14.0f) : 0f;

        _tags[i] = tags;
        _tagNames[i] = tagNames;
        _isSchoolUnit[i] = isSchoolUnit;
        _trophic[i] = trophic;
        _lengthM[i] = lengthM;
        _ventralM[i] = ventralM;
        _dorsalM[i] = dorsalM;
        _collisionRadius[i] = rColl;
        _avoidRadius[i] = rAvoid;
        _visionRadius[i] = rVision;
        _fovDeg[i] = fovDeg;
        _fovCos[i] = MathF.Cos((fovDeg * 0.5f) * (MathF.PI / 180f));
        _raycastDist[i] = rRaycast;
        _fleeSphereRadius[i] = rFleeSphere;
        _yieldRadius[i] = rYield;
        _speedMin[i] = minMs;
        _speedCruise[i] = cruiseMs;
        _speedBurst[i] = burstMs;
        _turnRadiusMin[i] = rMinTurn;
        _turnRadiusCruise[i] = rCruiseTurn;
        _bodyDelayS[i] = Math.Clamp(meta.BasePeriodS * 0.36f, 0.38f, 1.45f);
        _canPectoralPivot[i] = canHold && lengthM < 0.45f && (tags & TagPectoralPivot) != 0;
        float bankCapDeg = isColossal ? 18f : 48f;
        _maxBankRad[i] = Math.Clamp(meta.MaxBankDeg, 4f, bankCapDeg) * (MathF.PI / 180f);
        _depthMinFrac[i] = prof.DepthMin;
        _depthMaxFrac[i] = prof.DepthMax;
        _canStationHold[i] = canHold;
        _profile[i] = prof;
        _homePropIdx[i] = -1;
        _lastPropIdx[i] = -1;
        _homePropOffset[i] = Vector3.Zero;
        _hoverPitchTarget[i] = 0f;
        _isAirBreather[i] = isAirBreather;
        _isObligateRam[i] = isObligateRam;
        _supportsBurstCoast[i] = supportsBurstCoast;
        _isMobuliform[i] = isMobuliform;
        _gaitCycleS[i] = isMobuliform ? MathF.Max(1.6f, meta.BasePeriodS) : RandRange(ref seed, 2.8f, 4.8f);
        _gaitDuty[i] = isMobuliform ? 0.46f : RandRange(ref seed, 0.30f, 0.44f);
        _pacePhase[i] = RandRange(ref seed, 0f, MathF.Tau);
        _pacePeriod[i] = RandRange(ref seed, 6.0f, 11.5f);
        _boostTimer[i] = 0f;
        _handedness[i] = (NextRand(ref seed) > 0.5f) ? 1f : -1f;

        if (rFleeSphere > 0f || rYield > 0f)
            _threatIndices[_threatCount++] = i;
        if (lengthM >= LargeFishThresholdM)
            _largeFishIndices[_largeFishCount++] = i;
    }

    private Vector3 InitializeSpatialPose(int i, Godot.Collections.Dictionary spec, float lengthM, ulong tags, ref uint seed)
    {
        Vector3 initPos = spec.ContainsKey("pos") ? spec["pos"].AsVector3() : new Vector3(_box.GetCenter().X, _waterline * 0.5f, _box.GetCenter().Y);
        float clear = HardClearance(i);
        _pos[i] = _tankConfigured ? ProjectIntoSafeWater(initPos, clear, i) : initPos;

        float initYaw = spec.ContainsKey("yaw") ? (float)spec["yaw"].AsDouble() : RandRange(ref seed, 0f, MathF.Tau);
        Vector3 initFwd = new Vector3(MathF.Cos(initYaw), 0f, -MathF.Sin(initYaw));
        _forward[i] = initFwd;
        _bodyCenter[i] = _pos[i] + initFwd * ((_noseM[i] - _tailM[i]) * 0.5f);
        _cachedSteerDir[i] = initFwd;
        _smoothSteerDir[i] = initFwd;
        _smoothSeparation[i] = Vector3.Zero;
        _cachedFollowBrake[i] = 0f;
        _speed[i] = _speedCruise[i];
        _vel[i] = initFwd * _speedCruise[i];
        _yaw[i] = initYaw;
        _pitch[i] = 0f;
        _yawRate[i] = 0f;
        _pitchRate[i] = 0f;

        bool flatOrRay = _isMobuliform[i] || (tags & TagFlatCamouflage) != 0;
        bool colossalGiant = lengthM >= 6.0f;
        bool largeGlider = (tags & (TagPredatorPelagic | TagGiantGentle)) != 0 || lengthM >= 1.25f;
        _maxPitchRad[i] = (flatOrRay ? 12.5f : (colossalGiant ? 13.5f : (largeGlider ? 18.5f : 24.0f))) * (MathF.PI / 180f);
        _bankRoll[i] = 0f;
        _gaitDrive[i] = 1f;
        _gaitPhase[i] = RandRange(ref seed, 0f, _gaitCycleS[i]);
        _passSide[i] = _handedness[i];
        _passCommitTimer[i] = 0f;
        _prevStepPos[i] = _pos[i];
        _stallTimer[i] = 0f;
        _unwedgeTimer[i] = 0f;
        _unwedgeDir[i] = initFwd;
        _unwedgeTurnSign[i] = _handedness[i];
        _avoidHintDir[i] = Vector3.Zero;
        _avoidHintWeight[i] = 0f;
        _homePos[i] = _pos[i];
        _externalTarget[i] = Vector3.Zero;
        _externalTimer[i] = 0f;
        _scareVec[i] = Vector3.Zero;
        _scareTimer[i] = 0f;
        _cachedBlockDir[i] = Vector3.Zero;
        _cachedAvoidUrgency[i] = 0f;
        _rng[i] = seed;
        return initFwd;
    }

    private void RegisterGroupMembership(
        int i,
        string species,
        Godot.Collections.Dictionary spec,
        float lengthM,
        ulong tags,
        bool isSchoolUnit,
        in TagBehaviorProfile prof,
        Vector3 initFwd,
        uint seed)
    {
        string groupKey = "";
        if (spec.ContainsKey("group_id") && !string.IsNullOrEmpty(spec["group_id"].AsString()))
            groupKey = spec["group_id"].AsString();
        else if (spec.ContainsKey("school") && !string.IsNullOrEmpty(spec["school"].AsString()))
            groupKey = spec["school"].AsString();
        else if (isSchoolUnit)
            groupKey = "unit_school:" + species;

        if (string.IsNullOrEmpty(groupKey))
        {
            _groupIndex[i] = -1;
            return;
        }

        string schoolProfileName = (tags & TagSchoolReefCloud) != 0 ? "school_reef_cloud"
                                 : ((tags & TagSchoolTight) != 0 ? "school_tight"
                                 : ((tags & TagSchoolPelagic) != 0 ? "school_pelagic" : "school_loose"));
        int schoolDensity = schoolProfileName switch
        {
            "school_reef_cloud" => 1,
            "school_tight" => 2,
            "school_pelagic" => 3,
            _ => 0,
        };
        var schoolWeights = _schoolProfiles.TryGetValue(schoolProfileName, out var sw) ? sw : _schoolProfiles["school_loose"];

        if (!_groupMap.TryGetValue(groupKey, out int gIdx))
        {
            gIdx = _groups.Count;
            _groupMap[groupKey] = gIdx;
            uint gSeed = seed ^ 0x517CC1B7u;
            int reefAnchorProp = (prof.PropMode == PropModeSchoolMigrate && _props.Length > 0) ? FindBestHardPropIndex(_pos[i]) : -1;
            var grp = new GroupState
            {
                Id = groupKey,
                AnchorPos = _pos[i],
                AnchorVel = initFwd * _speedCruise[i] * 0.7f,
                AnchorTarget = _pos[i],
                AnchorTimer = RandRange(ref gSeed, prof.SchoolAnchorMinS, prof.SchoolAnchorMaxS),
                LeaderIndex = i,
                MemberCount = 1,
                AvgLength = lengthM,
                DepthMinFrac = prof.DepthMin,
                DepthMaxFrac = prof.DepthMax,
                CruiseSpeed = _speedCruise[i],
                PacePhase = RandRange(ref gSeed, 0f, MathF.Tau),
                PacePeriod = RandRange(ref gSeed, 5.5f, 9.5f),
                PaceMult = 1.0f,
                ReefAnchorPropIdx = reefAnchorProp,
                PrevAnchorPropIdx = -1,
                PropMode = prof.PropMode,
                SwitchPropChance = prof.SchoolSwitchPropChance,
                AnchorMinS = prof.SchoolAnchorMinS,
                AnchorMaxS = prof.SchoolAnchorMaxS,
                SchoolDensity = schoolDensity,
                Weights = schoolWeights,
                ScaredTimer = 0f,
                ScaredEscapeDir = Vector3.Zero,
                Rng = gSeed
            };
            if (_tankConfigured)
            {
                grp.AnchorTarget = (prof.PropMode == PropModeSchoolMigrate && reefAnchorProp >= 0)
                    ? ComputeReefCrestTarget(reefAnchorProp, ref grp.Rng)
                    : PickSafeGroupPoint(ref grp);
                if (prof.PropMode == PropModeSchoolMigrate && reefAnchorProp >= 0)
                    grp.AnchorPos = grp.AnchorTarget;
            }
            _groups.Add(grp);
        }
        else
        {
            var grp = _groups[gIdx];
            int prevCount = grp.MemberCount;
            grp.MemberCount++;
            grp.AvgLength = (grp.AvgLength * prevCount + lengthM) / grp.MemberCount;
            grp.CruiseSpeed = (grp.CruiseSpeed * prevCount + _speedCruise[i]) / grp.MemberCount;
            _groups[gIdx] = grp;
            // Promote the school's founding leader from solo cruise to active schooling as soon as the 2nd member joins!
            if (prevCount == 1 && grp.LeaderIndex >= 0 && grp.LeaderIndex < _count && _state[grp.LeaderIndex] == StateCruise)
                _state[grp.LeaderIndex] = StateSchool;
        }
        _groupIndex[i] = gIdx;
    }

    private void InitializeSpawnBehaviorState(int i, in TagBehaviorProfile prof, Vector3 initFwd)
    {
        float clear = HardClearance(i);
        if (prof.PropMode == PropModeHomeTether && _props.Length > 0)
        {
            AssignHomeProp(i);
            if (prof.SpawnAtProp)
            {
                Vector3 perch = PickPropTarget(i, _homePropIdx[i]);
                _pos[i] = ProjectIntoSafeWater(perch, clear, i);
                _homePos[i] = _pos[i];
                if (_homePropIdx[i] >= 0)
                    _homePropOffset[i] = _homePos[i] - _props[_homePropIdx[i]].Center;
            }
        }

        _state[i] = IsInActiveGroup(i) ? StateSchool : StateCruise;
        _restSubPhase[i] = RestApproach;
        _restFactor[i] = 0f;
        _breathePauseTimer[i] = 0f;
        if (prof.StartBenthicRest && prof.BenthicRestWeight > 0f)
        {
            _state[i] = StateBenthicRest;
            _restSubPhase[i] = RestApproach;
            _stateTimer[i] = RandRange(ref _rng[i], 12f, 20f);
            if (_tankConfigured) _homePos[i] = PickFlatSandSpot(i);
        }
        else if (prof.InitCruiseMaxS > 0f)
        {
            _stateTimer[i] = RandRange(ref _rng[i], prof.InitCruiseMinS, prof.InitCruiseMaxS);
        }
        else
        {
            _stateTimer[i] = RandRange(ref _rng[i], prof.CruiseMinS * 0.55f, prof.CruiseMaxS * 0.85f);
        }

        _breatheTimer[i] = _isAirBreather[i] ? RandRange(ref _rng[i], prof.BreatheIntervalMinS, prof.BreatheIntervalMaxS) : 9999f;
        bool useProps = (prof.PropMode == PropModeHomeTether || prof.PropMode == PropModeCrossProps) && _props.Length > 0;
        _wanderTarget[i] = _tankConfigured
            ? (useProps ? PickPropTarget(i, prof.PropMode == PropModeHomeTether ? _homePropIdx[i] : -1) : PickSafePoint(i, _depthMinFrac[i], _depthMaxFrac[i]))
            : _pos[i] + initFwd * 2f;
        _wanderTimer[i] = prof.PropMode == PropModeHomeTether
            ? RandRange(ref _rng[i], prof.CruiseMinS, prof.CruiseMaxS)
            : RandRange(ref _rng[i], MathF.Max(6.5f, prof.CruiseMinS), MathF.Max(14f, prof.CruiseMaxS));
    }

    public void SetExternalTarget(int fishIndex, Vector3 target, float durationSeconds)
    {
        if (fishIndex < 0 || fishIndex >= _count) return;
        _externalTarget[fishIndex] = target;
        _externalTimer[fishIndex] = MathF.Max(0.1f, durationSeconds);
        _state[fishIndex] = StateExternalTakeover;
    }

    public void ReleaseToFlock(int fishIndex)
    {
        if (fishIndex < 0 || fishIndex >= _count) return;
        _externalTimer[fishIndex] = 0f;
        _scareTimer[fishIndex] = 0f;
        int g = _groupIndex[fishIndex];
        _state[fishIndex] = (g >= 0 && _groups[g].MemberCount >= 2) ? StateSchool : StateCruise;
        _stateTimer[fishIndex] = RandRange(ref _rng[fishIndex], 4f, 10f);
    }

    public void AddScareImpulse(Vector3 origin, float radius, float strength, float durationSeconds)
    {
        float r2 = radius * radius;
        for (int i = 0; i < _count; i++)
        {
            Vector3 d = _pos[i] - origin;
            float dist2 = d.LengthSquared();
            if (dist2 > r2) continue;
            float dist = MathF.Sqrt(dist2);
            Vector3 dir = dist > 1e-4f ? d / dist : _forward[i];
            float falloff = 1f - (dist / MathF.Max(0.1f, radius));
            _scareVec[i] = dir * (strength * (0.4f + 0.6f * falloff));
            _scareTimer[i] = MathF.Max(_scareTimer[i], durationSeconds * (0.65f + 0.35f * falloff));
            _state[i] = StateExternalTakeover;
        }
    }

    public void AddFoodAttract(Vector3 target, float radius, float durationSeconds)
    {
        Vector3 safeTarget = ProjectIntoSafeWater(target, 0.14f, -1);
        float r2 = radius * radius;
        for (int i = 0; i < _count; i++)
        {
            if (_pos[i].DistanceSquaredTo(safeTarget) > r2) continue;
            _externalTarget[i] = safeTarget + new Vector3(
                RandRange(ref _rng[i], -0.22f, 0.22f),
                RandRange(ref _rng[i], -0.12f, 0.12f),
                RandRange(ref _rng[i], -0.22f, 0.22f));
            _externalTimer[i] = durationSeconds;
            _state[i] = StateExternalTakeover;
        }
    }


    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static int HashKey(int x, int y, int z) =>
        (x & HashMaskX) | ((y & HashMaskY) << 6) | ((z & HashMaskZ) << 11);

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    public void Step(float dt)
    {
        if (_count == 0 || !float.IsFinite(dt) || dt <= 0f) return;
        long t0 = Stopwatch.GetTimestamp();

        dt = Math.Clamp(dt, 1e-4f, 0.05f);
        _elapsed += dt;
        _frame++;

        // 1. Update soft moving SchoolUnit anchors & pacing
        UpdateGroups(dt);

        // 2. Build rotated spatial hash grid (avoids cell-edge resonance; wider 1.45m cell in normal tanks gives 2x earlier head-on warning)
        float cellSize = _count > 48 ? 1.15f : 1.45f;
        float invCell = 1f / cellSize;
        float jitter = (_frame % 3) * (cellSize * 0.33f);
        int occupied = 0;
        for (int i = 0; i < _count; i++)
        {
            Vector3 p = _pos[i] + _forward[i] * ((_noseM[i] - _tailM[i]) * 0.5f);
            _bodyCenter[i] = p;
            int hx = (int)MathF.Floor((p.X + jitter) * invCell);
            int hy = (int)MathF.Floor((p.Y + jitter) * invCell);
            int hz = (int)MathF.Floor((p.Z + jitter) * invCell);
            int key = HashKey(hx, hy, hz);
            if (_hashHeads[key] == 0) _hashUsed[occupied++] = key;
            _hashNext[i] = _hashHeads[key];
            _hashHeads[key] = i + 1;
        }

        // 3. Per-fish ecological FSM, staggered neighbor perception, Context Steering & kinematics
        bool stagger = _count > 48;
        int tierMod = _count > 120 ? 6 : 3;
        for (int i = 0; i < _count; i++)
        {
            UpdateFsm(i, dt);

            bool refreshNeighbors = !stagger || ((i + _frame) % tierMod == 0) || _cachedNeighborCount[i] == 0;
            if (refreshNeighbors)
                QueryNeighbors(i, jitter, invCell);

            SteerAndIntegrate(i, dt);
            _bodyCenter[i] = _pos[i] + _forward[i] * ((_noseM[i] - _tailM[i]) * 0.5f);
        }

        // 4. Oriented 3D body-capsule fish-fish anti-clipping solver
        ResolveFishCapsuleCollisions(jitter, invCell);

        // 5. Final hard SDF boundary/prop guard, stall-unwedge detector & NaN safety recovery
        for (int i = 0; i < _count; i++)
        {
            EnforceBoundaryGuard(i, dt);
            UpdateStallUnwedge(i, dt);
        }

        // Clear spatial hash buckets
        for (int u = 0; u < occupied; u++)
            _hashHeads[_hashUsed[u]] = 0;

        long t1 = Stopwatch.GetTimestamp();
        _lastStepUs = (t1 - t0) * 1_000_000.0 / Stopwatch.Frequency;
    }

    private T[] CopySlice<T>(T[] source)
    {
        var res = new T[_count];
        Array.Copy(source, res, _count);
        return res;
    }

    // Bulk getters for zero-overhead GDScript consumption
    public Vector3[] GetPositions()    => CopySlice(_pos);
    public Vector3[] GetVelocities()   => CopySlice(_vel);
    public Vector3[] GetForwards()     => CopySlice(_forward);
    public float[]   GetYawRates()     => CopySlice(_yawRate);
    public float[]   GetBankRolls()    => CopySlice(_bankRoll);
    public float[]   GetGaitDrives()   => CopySlice(_gaitDrive);
    public float[]   GetCruiseSpeeds() => CopySlice(_speedCruise);
    public int[]     GetStates()       => CopySlice(_state);
    public float[]   GetRestFactors()  => CopySlice(_restFactor);
}
