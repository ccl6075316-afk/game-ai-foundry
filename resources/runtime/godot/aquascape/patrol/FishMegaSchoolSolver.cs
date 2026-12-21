using Godot;
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.CompilerServices;

/// <summary>
/// High-performance C# spatial-hash mega-school simulator (500 ~ 2,000+ schooling fish at < 1 ms/frame).
/// Drives GPU-instanced MultiMeshInstance3D baitballs and pelagic rivers that organically swirl,
/// align, bank, bend into turns, cast living shadows, and part fluidly around giant whales/sharks/mantas.
/// </summary>
public partial class FishMegaSchoolSolver : RefCounted
{
    private const int StyleBaitball = 0;
    private const int StyleRiver = 1;

    private struct HeroObstacle
    {
        public Vector3 Nose;
        public Vector3 Tail;
        public float Radius;
        public float YieldRadius;
    }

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

    private struct ExternalForce
    {
        public Vector3 Pos;
        public float Radius;
        public float Strength;
        public float Timer;
        public bool IsAttract;
    }

    private sealed class SchoolBatch
    {
        public int Style;
        public int Count;
        public float LengthM;
        public float HeadSign;
        public float CruiseSpeed;
        public float MaxSpeed;
        public float MinSpeed;
        public float PersonalDist;
        public float PerceptionDist;
        public float CellSize;
        public float SwimFreqBase;

        // Panoramic ribbon / vortex flow trajectory parameters
        public Vector3 OrbitCenter;
        public float OrbitRx;
        public float OrbitRz;
        public float OrbitYMin;
        public float OrbitYMax;
        public float OrbitPhase;
        public float OrbitSpeed;
        public float SwirlSign;
        public float BaitballRadius;
        public bool RingOrbit;
        public const int OrbitSamples = 64;
        public Vector3[] OrbitPts = new Vector3[OrbitSamples];
        public Vector3[] OrbitDirs = new Vector3[OrbitSamples];
        public bool HasBakedOrbit;

        // Moving fluid anchor & ribbon spine
        public Vector3 AnchorPos;
        public Vector3 AnchorDir;
        public float PulsePhase;

        // Per-fish state arrays (SoA for cache locality & zero-GC updates)
        public Vector3[] Pos = Array.Empty<Vector3>();
        public Vector3[] Vel = Array.Empty<Vector3>();
        public Vector3[] Fwd = Array.Empty<Vector3>();
        public Vector3[] SmoothSteer = Array.Empty<Vector3>();
        public float[] BankRoll = Array.Empty<float>();
        public float[] TurnBend = Array.Empty<float>();
        public float[] SwimPhase = Array.Empty<float>();
        public float[] BurstTimer = Array.Empty<float>();
        public float[] Shimmer = Array.Empty<float>();
        public float[] Agitation = Array.Empty<float>();
        public float[] NextAgitation = Array.Empty<float>();
        public float[] GaitPhase = Array.Empty<float>();
        public float[] SizeScale = Array.Empty<float>();
        public float[] RibbonSlot = Array.Empty<float>(); // [0..1] along river ribbon or vortex shell
        public float BatchAgitation;

        // Spatial hash buckets (fixed-size power-of-2 table, zero allocations per frame!)
        public const int HashBits = 11;
        public const int HashSize = 1 << HashBits;
        public const int HashMask = HashSize - 1;
        public int[] CellHead = new int[HashSize];
        public int[] NextInCell = Array.Empty<int>();

        // GPU MultiMesh target + flat float buffer (16 floats/instance: 12 Transform3D + 4 CustomData)
        public MultiMesh TargetMultiMesh = null!;
        public float[] GpuBuffer = Array.Empty<float>();
    }

    private readonly List<SchoolBatch> _schools = new();
    private HeroObstacle[] _heroes = Array.Empty<HeroObstacle>();
    private int _heroCount;
    private PropObstacle[] _props = Array.Empty<PropObstacle>();
    private readonly List<ExternalForce> _extForces = new();
    private readonly Vector3[] _ribbonPos = new Vector3[32];
    private readonly Vector3[] _ribbonDir = new Vector3[32];
    private static readonly int[] FaceDx = { 1, -1, 0, 0, 0, 0 };
    private static readonly int[] FaceDy = { 0, 0, 1, -1, 0, 0 };
    private static readonly int[] FaceDz = { 0, 0, 0, 0, 1, -1 };

    private Rect2 _box = new(-57.5f, -31f, 115f, 62f);
    private Vector2[] _contour = Array.Empty<Vector2>();
    private const int SdfGridRes = 32;
    private const float SdfGridPad = 2.0f;
    private float[] _sdfGrid = Array.Empty<float>();
    private Vector2[] _sdfGradGrid = Array.Empty<Vector2>();
    private float _sdfOriginX, _sdfOriginZ, _sdfInvStepX, _sdfInvStepZ;
    private bool _hasContourGrid;
    private float _waterline = 21.8f;
    private float _sandY = 0.14f;
    private long _lastStepUs;
    private int _totalFish;

    public void ConfigureTank(Rect2 box, float waterline, float sandY, Vector2[]? contour = null)
    {
        _box = box;
        _waterline = waterline;
        _sandY = sandY;
        _contour = (contour != null && contour.Length >= 3) ? contour : Array.Empty<Vector2>();
        if (_contour.Length >= 3)
            BakeContourSdfGrid();
        else
            _hasContourGrid = false;
        // Re-fit existing schools cleanly if tank was resized or reshaped at runtime
        float tankSpan = MathF.Max(0.5f, MathF.Min(_box.Size.X, _box.Size.Y));
        float waterH = MathF.Max(0.30f, _waterline - _sandY);
        for (int s = 0; s < _schools.Count; s++)
        {
            var b = _schools[s];
            float margin = MathF.Min(MathF.Max(b.LengthM * 1.6f + 0.14f, 0.24f), tankSpan * 0.14f);
            b.OrbitRx = MathF.Min(b.OrbitRx, MathF.Max(0.4f, _box.Size.X * 0.40f - margin));
            b.OrbitRz = MathF.Min(b.OrbitRz, MathF.Max(0.4f, _box.Size.Y * 0.38f - margin));
            b.OrbitCenter = ClampInsideTank(b.OrbitCenter, margin);
            float yPadLo = MathF.Min(MathF.Max(b.LengthM * 1.4f + 0.10f, 0.18f), waterH * 0.16f);
            float yPadHi = MathF.Min(MathF.Max(b.LengthM * 1.5f + 0.12f, 0.20f), waterH * 0.16f);
            float yLo = SafeClamp(_sandY + yPadLo, _sandY + 0.10f, _waterline - 0.10f);
            float yHi = SafeClamp(_waterline - yPadHi, yLo, _waterline - 0.10f);
            b.OrbitYMin = SafeClamp(b.OrbitYMin, yLo, yHi);
            b.OrbitYMax = SafeClamp(MathF.Max(b.OrbitYMin, b.OrbitYMax), b.OrbitYMin, yHi);
            b.RingOrbit = ShouldUseRingOrbit(b.OrbitCenter, b.OrbitRx, b.OrbitRz, b.OrbitYMin, b.OrbitYMax);
            BakeBatchOrbit(b);
        }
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
                if (!xform.IsFinite() || !localBounds.IsFinite() || soft) continue;

                Vector3 localCenter = localBounds.Position + localBounds.Size * 0.5f;
                Vector3 worldCenter = xform * localCenter;
                Vector3 colX = xform.Basis.X;
                Vector3 colY = xform.Basis.Y;
                Vector3 colZ = xform.Basis.Z;
                float sx = colX.Length();
                float sy = colY.Length();
                float sz = colZ.Length();
                if (sx < 1e-4f || sy < 1e-4f || sz < 1e-4f) continue;

                Vector3 halfExt = new Vector3(
                    MathF.Max(0.03f, localBounds.Size.X * 0.5f * sx * 0.88f),
                    MathF.Max(0.03f, localBounds.Size.Y * 0.5f * sy * 0.88f),
                    MathF.Max(0.03f, localBounds.Size.Z * 0.5f * sz * 0.88f)
                );
                list.Add(new PropObstacle
                {
                    Center = worldCenter,
                    AxisX = colX / sx,
                    AxisY = colY / sy,
                    AxisZ = colZ / sz,
                    HalfExtents = halfExt,
                    BoundingRadius = halfExt.Length(),
                    Soft = false,
                });
            }
            _props = list.ToArray();
        }

        for (int s = 0; s < _schools.Count; s++)
        {
            var b = _schools[s];
            b.RingOrbit = ShouldUseRingOrbit(b.OrbitCenter, b.OrbitRx, b.OrbitRz, b.OrbitYMin, b.OrbitYMax);
            BakeBatchOrbit(b);
            float propMargin = MathF.Max(b.LengthM * 0.90f, 0.16f);
            for (int i = 0; i < b.Count; i++)
                b.Pos[i] = PushOutsideProps(b.Pos[i], propMargin);
        }
    }

    public void ClearSchools()
    {
        _schools.Clear();
        _extForces.Clear();
        _totalFish = 0;
    }

    public int GetTotalFishCount() => _totalFish;
    public long GetLastStepMicroseconds() => _lastStepUs;

    public void AddFoodAttract(Vector3 pos, float radius, float duration)
    {
        _extForces.Add(new ExternalForce
        {
            Pos = pos,
            Radius = MathF.Max(2.0f, radius),
            Strength = 1.0f,
            Timer = MathF.Max(0.5f, duration),
            IsAttract = true,
        });
    }

    public void AddScareImpulse(Vector3 pos, float radius, float strength, float duration)
    {
        _extForces.Add(new ExternalForce
        {
            Pos = pos,
            Radius = MathF.Max(2.0f, radius),
            Strength = MathF.Max(0.5f, strength),
            Timer = MathF.Max(0.4f, duration),
            IsAttract = false,
        });
    }

    public void SetHeroObstacles(
        Vector3[]? positions,
        Vector3[]? forwards,
        float[]? lengths,
        float[]? halfWidths)
    {
        SetHeroObstaclesDetailed(positions, forwards, lengths, halfWidths, null, null);
    }

    public void SetHeroObstaclesDetailed(
        Vector3[]? positions,
        Vector3[]? forwards,
        float[]? lengths,
        float[]? halfWidths,
        float[]? noseM,
        float[]? tailM)
    {
        if (positions == null || forwards == null || lengths == null || halfWidths == null)
        {
            _heroCount = 0;
            return;
        }
        int n = Math.Min(positions.Length, Math.Min(forwards.Length, Math.Min(lengths.Length, halfWidths.Length)));
        if (_heroes.Length < n)
            _heroes = new HeroObstacle[Math.Max(16, n)];
        bool hasNose = noseM != null && noseM.Length >= n;
        bool hasTail = tailM != null && tailM.Length >= n;
        int outCount = 0;
        for (int i = 0; i < n; i++)
        {
            float len = lengths[i];
            if (len < 0.65f) continue; // Medium-large predators, sharks, mantas, and whales naturally cleave baitballs
            Vector3 f = forwards[i].LengthSquared() > 1e-5f ? forwards[i].Normalized() : Vector3.Right;
            Vector3 p = positions[i];
            float hw = MathF.Max(halfWidths[i], len * 0.14f);
            float nExt = hasNose ? noseM![i] : len * 0.14f;
            float tExt = hasTail ? tailM![i] : len * 0.84f;
            _heroes[outCount++] = new HeroObstacle
            {
                Nose = p + f * nExt,
                Tail = p - f * tExt,
                Radius = MathF.Min(hw * 0.92f + 0.18f, 2.6f),
                YieldRadius = MathF.Min(MathF.Max(hw * 1.65f + 0.72f, len * 0.34f + 0.68f), 4.6f),
            };
        }
        _heroCount = outCount;
    }

    public int AddSchool(Godot.Collections.Dictionary spec)
    {
        int count = Math.Clamp(spec.ContainsKey("count") ? spec["count"].AsInt32() : 200, 10, 2500);
        float lengthM = Math.Clamp(spec.ContainsKey("length_m") ? (float)spec["length_m"].AsDouble() : 0.22f, 0.05f, 1.5f);
        float meshScale = Math.Clamp(spec.ContainsKey("mesh_scale") ? (float)spec["mesh_scale"].AsDouble() : 1.0f, 0.05f, 20.0f);
        float headSign = spec.ContainsKey("head_sign") ? ((float)spec["head_sign"].AsDouble() >= 0f ? 1f : -1f) : 1f;
        float cruise = Math.Clamp(spec.ContainsKey("cruise_speed") ? (float)spec["cruise_speed"].AsDouble() : Math.Clamp(lengthM * 3.8f, 0.65f, 2.2f), 0.35f, 3.2f);
        string styleStr = spec.ContainsKey("style") ? spec["style"].AsString() : "baitball";
        int style = styleStr.Equals("river", StringComparison.OrdinalIgnoreCase) ? StyleRiver : StyleBaitball;
        Vector3 center = spec.ContainsKey("center") ? spec["center"].AsVector3() : new Vector3(0f, (_sandY + _waterline) * 0.48f, _box.End.Y - 12f);
        float orbitRx = spec.ContainsKey("orbit_rx") ? (float)spec["orbit_rx"].AsDouble() : MathF.Max(6f, _box.Size.X * 0.24f);
        float orbitRz = spec.ContainsKey("orbit_rz") ? (float)spec["orbit_rz"].AsDouble() : MathF.Max(4f, _box.Size.Y * 0.16f);
        float orbitYMin = spec.ContainsKey("orbit_y_min") ? (float)spec["orbit_y_min"].AsDouble() : _sandY + 2.5f;
        float orbitYMax = spec.ContainsKey("orbit_y_max") ? (float)spec["orbit_y_max"].AsDouble() : MathF.Max(_sandY + 4f, _waterline - 3.0f);
        float orbitPhase = spec.ContainsKey("orbit_phase") ? (float)spec["orbit_phase"].AsDouble() : _schools.Count * 2.1f;
        float swirlSign = spec.ContainsKey("swirl_sign") ? ((float)spec["swirl_sign"].AsDouble() >= 0f ? 1f : -1f) : ((_schools.Count % 2 == 0) ? 1f : -1f);
        uint seed = (uint)(spec.ContainsKey("seed") ? spec["seed"].AsInt32() : 41001 + _schools.Count * 7919);

        if (!spec.ContainsKey("multi_mesh")) return -1;
        var mm = spec["multi_mesh"].As<MultiMesh>();
        if (mm == null) return -1;
        mm.TransformFormat = MultiMesh.TransformFormatEnum.Transform3D;
        mm.UseColors = false;
        mm.UseCustomData = true;
        mm.InstanceCount = count;

        float tankSpan = MathF.Max(0.6f, MathF.Min(_box.Size.X, _box.Size.Y));
        float waterH = MathF.Max(0.35f, _waterline - _sandY);
        float maxSafeR = MathF.Min(tankSpan * 0.28f, waterH * 0.38f);
        float idealR = style == StyleBaitball
            ? Math.Clamp(lengthM * (4.4f + MathF.Pow(count, 0.35f) * 1.70f), 0.65f, 5.2f)
            : Math.Clamp(lengthM * (3.1f + MathF.Pow(count, 0.34f) * 1.25f), 0.50f, 4.0f);
        float baitRadius = MathF.Min(idealR, MathF.Max(0.35f, maxSafeR));
        bool ringOrbit = ShouldUseRingOrbit(center, orbitRx, orbitRz, orbitYMin, orbitYMax);

        var batch = new SchoolBatch
        {
            Style = style,
            Count = count,
            LengthM = lengthM,
            HeadSign = headSign,
            CruiseSpeed = cruise,
            MaxSpeed = cruise * 1.65f,
            MinSpeed = cruise * 0.55f,
            // Couzin 3-zone radii: ZoR = PersonalDist (1.68L), ZoO (pure alignment comfort zone) = 1.68L..3.8L, ZoA > 3.8L
            PersonalDist = MathF.Max(lengthM * 1.68f, 0.115f),
            PerceptionDist = MathF.Max(lengthM * 4.4f, 0.48f),
            CellSize = MathF.Max(lengthM * 3.8f, 0.42f),
            SwimFreqBase = Math.Clamp(7.5f / MathF.Sqrt(MathF.Max(0.08f, lengthM)), 5.2f, 13.5f),
            OrbitCenter = center,
            OrbitRx = orbitRx,
            OrbitRz = orbitRz,
            OrbitYMin = orbitYMin,
            OrbitYMax = orbitYMax,
            OrbitPhase = orbitPhase,
            OrbitSpeed = style == StyleRiver
                ? (cruise * 0.68f) / MathF.Max(2.2f, (orbitRx + orbitRz) * 0.55f)
                : (cruise * 0.28f) / MathF.Max(2.2f, (orbitRx + orbitRz) * 0.65f),
            SwirlSign = swirlSign,
            BaitballRadius = baitRadius,
            RingOrbit = ringOrbit,
            AnchorPos = center,
            AnchorDir = new Vector3(swirlSign, 0f, 0f),
            PulsePhase = orbitPhase * 1.3f,
            Pos = new Vector3[count],
            Vel = new Vector3[count],
            Fwd = new Vector3[count],
            SmoothSteer = new Vector3[count],
            BankRoll = new float[count],
            TurnBend = new float[count],
            SwimPhase = new float[count],
            BurstTimer = new float[count],
            Shimmer = new float[count],
            Agitation = new float[count],
            NextAgitation = new float[count],
            GaitPhase = new float[count],
            SizeScale = new float[count],
            RibbonSlot = new float[count],
            NextInCell = new int[count],
            TargetMultiMesh = mm,
            GpuBuffer = new float[count * 16],
        };

        // Pre-bake obstacle-relaxed 64-point closed 3D orbit so the school glides AROUND cliffs/pillars cleanly!
        BakeBatchOrbit(batch);
        EvaluateOrbitPoint(batch, batch.OrbitPhase, out batch.AnchorPos, out batch.AnchorDir);

        float spawnWallMargin = MathF.Min(MathF.Max(lengthM * 1.6f + 0.14f, 0.24f), tankSpan * 0.14f);
        float spawnPropMargin = MathF.Max(lengthM * 0.90f, 0.16f);

        for (int i = 0; i < count; i++)
        {
            uint s = seed ^ (uint)(i * 2654435761u + 17u);
            if (s == 0u) s = 0x9E3779B9u;
            float u = (i + 0.5f) / count;
            batch.RibbonSlot[i] = u;
            batch.SizeScale[i] = lengthM * meshScale * RandRange(ref s, 0.84f, 1.18f);
            batch.SwimPhase[i] = RandRange(ref s, 0f, MathF.Tau);
            batch.GaitPhase[i] = RandRange(ref s, 0f, MathF.Tau);

            Vector3 p;
            Vector3 f;
            if (style == StyleRiver)
            {
                // Spawn already flowing as an undulating living silver ribbon!
                float lag = u * 1.15f;
                EvaluateOrbitPoint(batch, batch.OrbitPhase - lag, out Vector3 spinePos, out Vector3 spineDir);
                spinePos = PushOutsideProps(spinePos, spawnPropMargin + baitRadius * 0.35f);
                Vector3 right = spineDir.Cross(Vector3.Up);
                if (right.LengthSquared() < 1e-4f) right = Vector3.Forward;
                else right = right.Normalized();
                float angle = i * 2.39996323f;
                float r = MathF.Sqrt(RandRange(ref s, 0.06f, 1.0f)) * baitRadius * 0.78f;
                p = spinePos + right * (MathF.Cos(angle) * r) + Vector3.Up * (MathF.Sin(angle) * r * 0.55f);
                f = (spineDir + new Vector3(RandRange(ref s, -0.08f, 0.08f), RandRange(ref s, -0.04f, 0.04f), RandRange(ref s, -0.08f, 0.08f))).Normalized();
            }
            else
            {
                // Spawn as a dense swirling 3D spherical baitball vortex!
                float theta = i * 2.39996323f;
                float z = RandRange(ref s, -0.82f, 0.82f);
                float rHoriz = MathF.Sqrt(MathF.Max(0.01f, 1f - z * z));
                float shell = MathF.Pow(RandRange(ref s, 0.14f, 1.0f), 0.45f) * baitRadius;
                Vector3 off = new Vector3(MathF.Cos(theta) * rHoriz * shell, z * shell * 0.65f, MathF.Sin(theta) * rHoriz * shell);
                p = batch.AnchorPos + off;
                Vector3 tang = new Vector3(-off.Z * swirlSign, 0f, off.X * swirlSign);
                f = tang.LengthSquared() > 1e-4f ? tang.Normalized() : batch.AnchorDir;
            }

            p = PushOutsideProps(ClampInsideTank(p, spawnWallMargin), spawnPropMargin);
            p = ClampInsideTank(p, spawnWallMargin);
            batch.Pos[i] = p;
            batch.Fwd[i] = f;
            batch.SmoothSteer[i] = f;
            batch.Vel[i] = f * (cruise * RandRange(ref s, 0.88f, 1.12f));
        }

        WriteMultiMeshBuffer(batch);
        _schools.Add(batch);
        _totalFish += count;
        return _schools.Count - 1;
    }

    public void Step(float dt)
    {
        if (_schools.Count == 0 || dt <= 0f) return;
        float stepDt = Math.Min(dt, 0.045f);
        long t0 = Stopwatch.GetTimestamp();

        // Decay external attract/scare forces
        for (int e = _extForces.Count - 1; e >= 0; e--)
        {
            var ef = _extForces[e];
            ef.Timer -= stepDt;
            if (ef.Timer <= 0f) _extForces.RemoveAt(e);
            else _extForces[e] = ef;
        }

        for (int s = 0; s < _schools.Count; s++)
            StepBatch(_schools[s], stepDt);

        long elapsedTicks = Stopwatch.GetTimestamp() - t0;
        _lastStepUs = elapsedTicks * 1_000_000L / Stopwatch.Frequency;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private void StepBatch(SchoolBatch b, float dt)
    {
        int n = b.Count;
        b.OrbitPhase = (b.OrbitPhase + dt * b.OrbitSpeed) % MathF.Tau;
        b.PulsePhase = (b.PulsePhase + dt * 0.72f) % MathF.Tau;
        EvaluateOrbitPoint(b, b.OrbitPhase, out b.AnchorPos, out b.AnchorDir);
        if (!b.HasBakedOrbit && _props.Length > 0)
            b.AnchorPos = PushOutsideProps(b.AnchorPos, MathF.Max(b.LengthM * 1.5f, 0.35f));

        // 1. Rebuild spatial hash grid in O(N)
        Array.Fill(b.CellHead, -1);
        float invCell = 1f / b.CellSize;
        for (int i = 0; i < n; i++)
        {
            Vector3 p = b.Pos[i];
            int h = HashCell((int)MathF.Floor(p.X * invCell), (int)MathF.Floor(p.Y * invCell), (int)MathF.Floor(p.Z * invCell));
            b.NextInCell[i] = b.CellHead[h];
            b.CellHead[h] = i;
        }

        float tankSpan = MathF.Max(0.5f, MathF.Min(_box.Size.X, _box.Size.Y));
        float waterH = MathF.Max(0.30f, _waterline - _sandY);

        float sepR = b.PersonalDist;
        float invSepR = 1f / MathF.Max(1e-4f, sepR);
        float sepR2 = sepR * sepR;
        float minBodyDist = MathF.Max(b.LengthM * 0.72f, 0.055f);
        float minBodyDist2 = minBodyDist * minBodyDist;
        float percR = b.PerceptionDist;
        float percR2 = percR * percR;

        // Tank-adaptive horizontal & vertical margins (prevents 2D pancake collapse in 2m~3m shallow tanks!)
        float wallMargin = MathF.Min(MathF.Max(b.LengthM * 1.6f + 0.14f, 0.24f), tankSpan * 0.14f);
        float minX = _box.Position.X + wallMargin;
        float maxX = _box.End.X - wallMargin;
        if (minX > maxX) { float m = 0.5f * (minX + maxX); minX = maxX = m; }
        float minZ = _box.Position.Y + wallMargin;
        float maxZ = _box.End.Y - wallMargin;
        if (minZ > maxZ) { float m = 0.5f * (minZ + maxZ); minZ = maxZ = m; }

        float yPadLo = MathF.Min(MathF.Max(b.LengthM * 1.4f + 0.10f, 0.18f), waterH * 0.16f);
        float yPadHi = MathF.Min(MathF.Max(b.LengthM * 1.5f + 0.12f, 0.20f), waterH * 0.16f);
        float minY = _sandY + yPadLo;
        float maxY = _waterline - yPadHi;
        if (minY > maxY) { float m = 0.5f * (minY + maxY); minY = maxY = m; }
        float usableH = MathF.Max(0.10f, maxY - minY);
        float softEdge = MathF.Min(MathF.Max(b.LengthM * 3.2f + 0.35f, 0.55f), tankSpan * 0.16f);
        float softY = MathF.Min(MathF.Max(b.LengthM * 2.5f + 0.20f, 0.35f), usableH * 0.30f);

        float propMargin = MathF.Max(b.LengthM * 0.90f, 0.16f);
        float propSoft = MathF.Max(b.LengthM * 2.6f, 0.58f);
        bool hasProps = _props.Length > 0;
        // PZ2 dynamic shoaling parameters: tighten radius & speed up during predator agitation, breathe wider when serene!
        float batchTight = Math.Clamp(b.BatchAgitation, 0f, 1f);
        float breatheR = (0.94f + 0.16f * MathF.Sin(b.PulsePhase * 0.65f)) * (1.0f - 0.24f * batchTight);
        float pulseMult = (0.86f + 0.24f * (0.5f + 0.5f * MathF.Sin(b.PulsePhase))) * (1.0f + 0.22f * batchTight);
        float agDecay = MathF.Exp(-dt * 2.1f);
        float agSum = 0f;

        // Precompute 32-sample river spine table once per frame (O(1) lookup from obstacle-baked orbit!)
        if (b.Style == StyleRiver)
        {
            float spinePropMargin = propMargin + b.BaitballRadius * 0.30f;
            bool needPropPush = hasProps && !b.HasBakedOrbit;
            for (int r = 0; r < 32; r++)
            {
                float lag = (r * (1f / 31f)) * 1.15f;
                EvaluateOrbitPoint(b, b.OrbitPhase - lag, out Vector3 sp, out Vector3 sd);
                if (needPropPush) sp = PushOutsideProps(sp, spinePropMargin);
                _ribbonPos[r] = sp;
                _ribbonDir[r] = sd;
            }
        }

        // 2. Steer & integrate each fish
        for (int i = 0; i < n; i++)
        {
            Vector3 p = b.Pos[i];
            Vector3 v = b.Vel[i];
            Vector3 fwd = b.Fwd[i];
            float spd = v.Length();
            if (spd < 0.05f) spd = b.CruiseSpeed;

            // Spatial-hash local boids + Trafalgar agitation-wave contagion in a single O(N) pass!
            int cx = (int)MathF.Floor(p.X * invCell);
            int cy = (int)MathF.Floor(p.Y * invCell);
            int cz = (int)MathF.Floor(p.Z * invCell);

            Vector3 sep = Vector3.Zero;
            Vector3 align = Vector3.Zero;
            Vector3 coh = Vector3.Zero;
            float maxNbrAg = 0f;
            float speedBrake = 0f;
            int nb = 0;
            int sepCount = 0;

            int h0 = HashCell(cx, cy, cz);
            int scanned = 0;
            for (int j = b.CellHead[h0]; j != -1 && scanned < 10 && nb < 8; j = b.NextInCell[j])
            {
                if (j == i) continue;
                scanned++;
                Vector3 d = p - b.Pos[j];
                float d2 = d.LengthSquared();
                if (d2 > percR2) continue;
                if (d2 < 1e-6f)
                {
                    float ang = ((i * 73 + j * 19) & 255) * (MathF.Tau / 256f);
                    Vector3 nud = new Vector3(MathF.Cos(ang), ((i & 1) == 0 ? 0.25f : -0.25f), MathF.Sin(ang));
                    sep += nud * 1.15f;
                    sepCount++;
                    continue;
                }

                if (d2 < sepR2 && sepCount < 5)
                {
                    float distN = MathF.Sqrt(d2);
                    float invD = 1f / distN;
                    Vector3 dirN = d * invD;
                    // C1-smooth quadratic falloff (zero force & zero slope at sepR — pure steering separation, ZERO positional teleport pops!)
                    float uSep = 1f - distN * invSepR;
                    float smoothPush = uSep * uSep;
                    // Real-school speed-matching: if a same-heading peer is right ahead, ease speed & slip gently sideways
                    float dirDotFwd = dirN.Dot(fwd);
                    if (dirDotFwd < -0.32f && fwd.Dot(b.Fwd[j]) > 0.45f)
                    {
                        speedBrake = MathF.Max(speedBrake, MathF.Min(0.32f, smoothPush * 0.45f));
                        Vector3 lat = dirN - fwd * dirDotFwd;
                        float latSq = lat.LengthSquared();
                        if (latSq > 1e-4f)
                            sep += lat * (smoothPush * 0.85f / MathF.Sqrt(latSq));
                    }
                    else
                    {
                        sep += dirN * (smoothPush * (d2 < minBodyDist2 ? 1.55f : 1.15f));
                    }
                    sepCount++;
                }
                align += b.Fwd[j];
                coh += b.Pos[j];
                float nAg = b.Agitation[j];
                if (nAg > maxNbrAg) maxNbrAg = nAg;
                nb++;
            }

            if (nb < 3)
            {
                for (int fi = 0; fi < 6 && nb < 5; fi++)
                {
                    int h = HashCell(cx + FaceDx[fi], cy + FaceDy[fi], cz + FaceDz[fi]);
                    int scannedF = 0;
                    for (int j = b.CellHead[h]; j != -1 && scannedF < 4 && nb < 5; j = b.NextInCell[j])
                    {
                        if (j == i) continue;
                        scannedF++;
                        Vector3 d = p - b.Pos[j];
                        float d2 = d.LengthSquared();
                        if (d2 > percR2 || d2 < 1e-6f) continue;

                        if (d2 < sepR2 && sepCount < 5)
                        {
                            float distN = MathF.Sqrt(d2);
                            float invD = 1f / distN;
                            Vector3 dirN = d * invD;
                            float uSep = 1f - distN * invSepR;
                            float smoothPush = uSep * uSep;
                            float dirDotFwd = dirN.Dot(fwd);
                            if (dirDotFwd < -0.32f && fwd.Dot(b.Fwd[j]) > 0.45f)
                            {
                                speedBrake = MathF.Max(speedBrake, MathF.Min(0.32f, smoothPush * 0.45f));
                                Vector3 lat = dirN - fwd * dirDotFwd;
                                float latSq = lat.LengthSquared();
                                if (latSq > 1e-4f)
                                    sep += lat * (smoothPush * 0.85f / MathF.Sqrt(latSq));
                            }
                            else
                            {
                                sep += dirN * (smoothPush * (d2 < minBodyDist2 ? 1.55f : 1.15f));
                            }
                            sepCount++;
                        }
                        align += b.Fwd[j];
                        coh += b.Pos[j];
                        float nAg = b.Agitation[j];
                        if (nAg > maxNbrAg) maxNbrAg = nAg;
                        nb++;
                    }
                }
            }

            float curAg = MathF.Max(b.Agitation[i] * agDecay, maxNbrAg * 0.80f);

            Vector3 steer = Vector3.Zero;
            if (nb > 0)
            {
                float invNb = 1f / nb;
                Vector3 avgFwd = align * invNb;
                if (avgFwd.LengthSquared() > 1e-4f)
                    steer += avgFwd.Normalized() * (2.65f + curAg * 0.95f);
                Vector3 toCenter = (coh * invNb) - p;
                float cLen = toCenter.Length();
                // True Couzin Zone of Orientation (ZoO): ZERO attraction between sepR and 2.25*sepR!
                // Eliminates repulsion-vs-cohesion knife-edge crowding!
                float cohBand = sepR * (2.25f - 0.45f * curAg);
                if (cLen > cohBand)
                {
                    float cohT = MathF.Min(1.0f, (cLen - cohBand) / MathF.Max(0.25f, percR));
                    steer += (toCenter / cLen) * (cohT * (0.95f + 0.45f * curAg));
                }
            }
            if (sepCount > 0)
            {
                // Bounded smooth separation (never overwhelms school alignment into 90-deg head jerks!)
                float sepLen = sep.Length();
                if (sepLen > 1e-5f)
                {
                    float sepCap = MathF.Min(sepLen, 1.45f);
                    steer += (sep / sepLen) * (sepCap * (1.55f - 0.20f * curAg));
                }
            }

            // Emergent macro-formation guidance (softened tether so Boids alignment & neighbor waves dominate!)
            if (b.Style == StyleBaitball)
            {
                Vector3 rel = p - b.AnchorPos;
                float dist = rel.Length();
                float effBaitR = b.BaitballRadius * breatheR;
                // Gentle swirling vortex hint (not a rigid spinning ceiling fan!)
                Vector3 swirl = new Vector3(-rel.Z * b.SwirlSign, MathF.Sin(b.PulsePhase + b.RibbonSlot[i] * MathF.Tau) * 0.32f, rel.X * b.SwirlSign);
                if (swirl.LengthSquared() > 1e-4f)
                    steer += swirl.Normalized() * 0.72f;
                // Soft elastic envelope keeps school cohesive without pinning individuals to fixed shell radii
                if (dist > effBaitR * 0.65f)
                {
                    float pull = Math.Clamp((dist - effBaitR * 0.60f) / MathF.Max(0.45f, effBaitR), 0f, 1.85f);
                    steer -= (rel / dist) * (pull * (1.15f + 0.55f * curAg));
                }
                float maxVertR = MathF.Min(effBaitR * 0.65f, usableH * 0.42f);
                float dyCore = b.AnchorPos.Y - p.Y;
                if (MathF.Abs(dyCore) > maxVertR)
                    steer.Y += MathF.Sign(dyCore) * 0.90f;
            }
            else
            {
                // Emergent Pelagic Silver River: follow the nearest flow-ribbon segment (not a rigid rollercoaster seat!)
                // Allows the river to organically stretch, split around cliffs/sharks, and re-merge!
                int bestR = Math.Clamp((int)(b.RibbonSlot[i] * 31f), 0, 31);
                float bestD2 = p.DistanceSquaredTo(_ribbonPos[bestR]);
                int loR = Math.Max(0, bestR - 2);
                int hiR = Math.Min(31, bestR + 2);
                for (int r = loR; r <= hiR; r++)
                {
                    float d2r = p.DistanceSquaredTo(_ribbonPos[r]);
                    if (d2r < bestD2) { bestD2 = d2r; bestR = r; }
                }
                int aimR = Math.Max(0, bestR - 1);
                Vector3 slotPos = _ribbonPos[aimR];
                Vector3 slotDir = _ribbonDir[aimR];
                Vector3 toSlot = slotPos - p;
                float sDist = toSlot.Length();
                steer += slotDir * 1.35f;
                float riverBand = b.BaitballRadius * breatheR;
                if (sDist > riverBand * 0.60f)
                {
                    float pull = Math.Clamp((sDist - riverBand * 0.48f) / MathF.Max(0.6f, riverBand), 0.12f, 1.75f);
                    steer += (toSlot / sDist) * (pull * 0.95f);
                }
            }

            // REAL-TIME HERO GIANT PARTING (fluid tangential split + seeds Trafalgar agitation wave!)
            float burst = b.BurstTimer[i];
            if (burst > 0f) burst = MathF.Max(0f, burst - dt);
            float heroPartUrgency = 0f;

            for (int hi = 0; hi < _heroCount; hi++)
            {
                ref readonly var hero = ref _heroes[hi];
                Vector3 closest = ClosestPointOnSegment(p, hero.Nose, hero.Tail);
                Vector3 away = p - closest;
                float d2 = away.LengthSquared();
                float yr = hero.YieldRadius;
                if (d2 < yr * yr)
                {
                    float d = MathF.Sqrt(MathF.Max(1e-6f, d2));
                    Vector3 nrm = d2 > 1e-6f ? (away / d) : Vector3.Up;
                    float t = Math.Clamp((yr - d) / MathF.Max(0.45f, yr - hero.Radius * 0.65f), 0f, 1.3f);
                    // Smooth tangential flow + radial clearance (steers fish around giants WITHOUT 0.18m single-frame teleport pops!)
                    Vector3 tang = fwd - nrm * fwd.Dot(nrm);
                    tang = tang.LengthSquared() > 1e-4f ? tang.Normalized() : new Vector3(-nrm.Z, 0f, nrm.X);
                    steer += (nrm * (0.85f + 0.65f * t) + tang * 0.62f) * (t * 4.2f);
                    if (d < hero.Radius)
                    {
                        // Gentle water-entrainment slip capped below swim speed (eliminates 5m/s chain-reaction school popcorn!)
                        float pushStep = MathF.Min(hero.Radius - d, MathF.Max(0.006f, spd * dt * 0.72f));
                        p += nrm * pushStep;
                    }
                    heroPartUrgency = MathF.Max(heroPartUrgency, t);
                    burst = MathF.Max(burst, 0.30f + t * 0.45f);
                    curAg = MathF.Max(curAg, Math.Clamp(0.45f + t * 0.65f, 0f, 1.0f));
                }
            }

            // REAL-TIME HARD PROP / ROCK / CORAL OBSTACLE AVOIDANCE (zero ghost-swimming through pillars & cliffs!)
            if (_props.Length > 0)
            {
                float propSdf = SampleHardPropSdf(p, out Vector3 propGrad);
                if (propSdf < propSoft)
                {
                    float w = Math.Clamp((propSoft - propSdf) / MathF.Max(0.10f, propSoft), 0f, 1.6f);
                    Vector3 tang = fwd - propGrad * fwd.Dot(propGrad);
                    if (tang.LengthSquared() < 1e-4f)
                        tang = new Vector3(-propGrad.Z * b.SwirlSign, 0f, propGrad.X * b.SwirlSign);
                    else
                        tang = tang.Normalized();
                    steer += (propGrad * (0.70f + 0.70f * w) + tang * 0.85f) * (w * 3.8f);
                }
            }

            // External Feed / Scare hooks
            for (int e = 0; e < _extForces.Count; e++)
            {
                var ef = _extForces[e];
                Vector3 diff = ef.Pos - p;
                float d2 = diff.LengthSquared();
                if (d2 < ef.Radius * ef.Radius && d2 > 1e-4f)
                {
                    float d = MathF.Sqrt(d2);
                    float w = 1f - d / ef.Radius;
                    if (ef.IsAttract)
                    {
                        steer += (diff / d) * (w * 3.8f);
                        burst = MathF.Max(burst, 0.45f);
                        curAg = MathF.Max(curAg, w * 0.55f);
                    }
                    else
                    {
                        steer -= (diff / d) * (w * ef.Strength * 4.5f);
                        burst = MathF.Max(burst, 1.0f);
                        curAg = MathF.Max(curAg, Math.Clamp(w * 1.15f, 0f, 1.0f));
                    }
                }
            }

            // Soft tangential tank boundary steering (prevents glass-flattening pancakes!)
            bool nearContour = false;
            if (_hasContourGrid)
            {
                float cSdf = SampleContourSdfFast(p.X, p.Z, out Vector2 inGrad) - wallMargin;
                if (cSdf < softEdge)
                {
                    nearContour = true;
                    float w = Math.Clamp((softEdge - cSdf) / MathF.Max(0.10f, softEdge), 0f, 1.6f);
                    Vector3 g3 = new Vector3(inGrad.X, 0f, inGrad.Y);
                    Vector3 wTang = fwd - g3 * fwd.Dot(g3);
                    wTang = wTang.LengthSquared() > 1e-4f ? wTang.Normalized() : new Vector3(-inGrad.Y * b.SwirlSign, 0f, inGrad.X * b.SwirlSign);
                    steer += (g3 * (0.85f + 0.55f * w) + wTang * 0.65f) * (w * 3.4f);
                }
            }
            else
            {
                Vector3 wallPush = Vector3.Zero;
                if (p.X < minX + softEdge) wallPush.X += (minX + softEdge - p.X) / MathF.Max(0.10f, softEdge);
                if (p.X > maxX - softEdge) wallPush.X -= (p.X - (maxX - softEdge)) / MathF.Max(0.10f, softEdge);
                if (p.Z < minZ + softEdge) wallPush.Z += (minZ + softEdge - p.Z) / MathF.Max(0.10f, softEdge);
                if (p.Z > maxZ - softEdge) wallPush.Z -= (p.Z - (maxZ - softEdge)) / MathF.Max(0.10f, softEdge);
                float wpLen = wallPush.Length();
                if (wpLen > 1e-4f)
                {
                    Vector3 g3 = wallPush / wpLen;
                    Vector3 wTang = fwd - g3 * fwd.Dot(g3);
                    wTang = wTang.LengthSquared() > 1e-4f ? wTang.Normalized() : new Vector3(-g3.Z * b.SwirlSign, 0f, g3.X * b.SwirlSign);
                    steer += (g3 * (0.85f + 0.55f * wpLen) + wTang * 0.65f) * (wpLen * 3.4f);
                }
            }
            // Independent floor & surface repulsion (NEVER else-if, and softY <= 0.30 * usableH!)
            if (p.Y < minY + softY) steer.Y += ((minY + softY - p.Y) / MathF.Max(0.08f, softY)) * 2.4f;
            if (p.Y > maxY - softY) steer.Y -= ((p.Y - (maxY - softY)) / MathF.Max(0.08f, softY)) * 2.4f;

            // Clamp vertical pitch slope so schooling fish swim horizontally & gracefully
            Vector3 desiredDir = steer.LengthSquared() > 1e-5f ? steer.Normalized() : fwd;
            desiredDir.Y = Math.Clamp(desiredDir.Y, -0.40f, 0.40f);
            desiredDir = desiredDir.Normalized();

            // 2nd-order rotational inertia: smoothly filter steering intent BEFORE turning heading
            // (completely eliminates instantaneous 1-frame head-whips when neighbors cross perception/cell boundaries!)
            float intentRate = (heroPartUrgency > 0.2f || curAg > 0.35f) ? 8.5f : 4.2f;
            Vector3 smSteer = b.SmoothSteer[i].Lerp(desiredDir, Math.Clamp(dt * intentRate, 0f, 1f));
            smSteer = smSteer.LengthSquared() > 1e-5f ? smSteer.Normalized() : desiredDir;
            b.SmoothSteer[i] = smSteer;

            float turnRate = (heroPartUrgency > 0.2f || curAg > 0.35f) ? (4.8f + curAg * 2.4f) : 3.2f;
            Vector3 newFwd = fwd.Lerp(smSteer, Math.Clamp(dt * turnRate, 0f, 1f));
            if (newFwd.LengthSquared() < 1e-5f) newFwd = fwd;
            else newFwd = newFwd.Normalized();

            // Compute real signed yaw turn rate for banking + inward GPU body bend (respecting HeadSign)!
            float crossY = fwd.X * newFwd.Z - fwd.Z * newFwd.X;
            float yawRate = crossY / MathF.Max(0.005f, dt);
            // Sharp collective banking also propagates a subtle silver flash wave!
            if (MathF.Abs(yawRate) > 2.2f)
                curAg = MathF.Max(curAg, Math.Clamp((MathF.Abs(yawRate) - 2.2f) * 0.20f, 0f, 0.65f));
            float targetBank = Math.Clamp(yawRate * (0.24f + 0.10f * curAg), -0.58f, 0.58f);
            b.BankRoll[i] = Mathf.Lerp(b.BankRoll[i], targetBank, Math.Clamp(dt * 6.5f, 0f, 1f));
            float targetBend = Math.Clamp(yawRate * 0.048f * b.HeadSign, -0.14f, 0.14f);
            b.TurnBend[i] = Mathf.Lerp(b.TurnBend[i], targetBend, Math.Clamp(dt * 7.5f, 0f, 1f));

            // Asynchronous Burst-and-Coast micro-cadence + real speed-matching brake behind close peers
            float gaitPhase = (b.GaitPhase[i] + dt * (1.85f + 1.4f * curAg)) % MathF.Tau;
            b.GaitPhase[i] = gaitPhase;
            float burstEnv = curAg > 0.25f ? 1.0f : (0.55f + 0.45f * MathF.Sin(gaitPhase));

            float targetSpd = b.CruiseSpeed * pulseMult * (1.0f - speedBrake) * (0.86f + 0.22f * burstEnv) * (1f + MathF.Max(MathF.Min(0.45f, burst * 0.55f), curAg * 0.38f));
            targetSpd = SafeClamp(targetSpd, b.MinSpeed, b.MaxSpeed);
            spd = Mathf.Lerp(spd, targetSpd, Math.Clamp(dt * ((burst > 0f || curAg > 0.3f) ? 5.2f : 2.4f), 0f, 1f));

            p += newFwd * (spd * dt);
            if (_props.Length > 0)
                p = PushOutsideProps(p, propMargin);

            // Prevent glass-flattening: if clamped at tank wall, strip outward heading component so fish turn cleanly parallel!
            bool hitWall = false;
            if (p.X < minX) { p.X = minX; if (newFwd.X < 0f) { newFwd.X = 0.08f; hitWall = true; } }
            else if (p.X > maxX) { p.X = maxX; if (newFwd.X > 0f) { newFwd.X = -0.08f; hitWall = true; } }
            if (p.Y < minY) { p.Y = minY; if (newFwd.Y < 0f) { newFwd.Y = 0.05f; hitWall = true; } }
            else if (p.Y > maxY) { p.Y = maxY; if (newFwd.Y > 0f) { newFwd.Y = -0.05f; hitWall = true; } }
            if (p.Z < minZ) { p.Z = minZ; if (newFwd.Z < 0f) { newFwd.Z = 0.08f; hitWall = true; } }
            else if (p.Z > maxZ) { p.Z = maxZ; if (newFwd.Z > 0f) { newFwd.Z = -0.08f; hitWall = true; } }
            if (nearContour && _hasContourGrid)
            {
                float postSdf = SampleContourSdfFast(p.X, p.Z, out Vector2 pGrad) - wallMargin;
                if (postSdf < 0f)
                {
                    p.X += pGrad.X * (-postSdf + 0.002f);
                    p.Z += pGrad.Y * (-postSdf + 0.002f);
                    float dotOut = newFwd.X * pGrad.X + newFwd.Z * pGrad.Y;
                    if (dotOut < 0f)
                    {
                        newFwd.X -= pGrad.X * (dotOut - 0.08f);
                        newFwd.Z -= pGrad.Y * (dotOut - 0.08f);
                        hitWall = true;
                    }
                }
            }
            if (hitWall && newFwd.LengthSquared() > 1e-5f)
                newFwd = newFwd.Normalized();

            b.Pos[i] = p;
            b.Fwd[i] = newFwd;
            b.Vel[i] = newFwd * spd;
            b.BurstTimer[i] = burst;
            b.NextAgitation[i] = curAg;
            agSum += curAg;

            float speedRatio = spd / MathF.Max(0.1f, b.CruiseSpeed);
            b.SwimPhase[i] = (b.SwimPhase[i] + dt * b.SwimFreqBase * (0.52f + 0.56f * burstEnv) * (0.72f + 0.42f * speedRatio)) % (MathF.Tau * 64f);
            b.Shimmer[i] = Math.Clamp(MathF.Abs(b.BankRoll[i]) * 1.25f + curAg * 0.72f + (burst > 0f ? 0.25f : 0f), 0f, 1.0f);
        }

        // Swap double-buffered agitation wave array & update macro shoal agitation state
        (b.Agitation, b.NextAgitation) = (b.NextAgitation, b.Agitation);
        b.BatchAgitation = n > 0 ? Math.Clamp(agSum / n, 0f, 1f) : 0f;

        WriteMultiMeshBuffer(b);
    }

    private bool ShouldUseRingOrbit(Vector3 center, float rx, float rz, float yMin, float yMax)
    {
        if (_props.Length == 0) return false;
        float yMid = (yMin + yMax) * 0.5f;
        Vector3 mid = new Vector3(center.X, yMid, center.Z);
        float d = SampleHardPropSdf(mid, out _);
        if (d < MathF.Min(rx, rz) * 0.55f + 0.6f)
            return true;
        return false;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float SampleHardPropSdf(Vector3 p, out Vector3 grad)
    {
        float minSdf = float.MaxValue;
        grad = Vector3.Up;
        for (int k = 0; k < _props.Length; k++)
        {
            ref readonly var obs = ref _props[k];
            Vector3 rel = p - obs.Center;
            float quick = obs.BoundingRadius + 1.4f;
            if (rel.LengthSquared() > quick * quick && minSdf < 1.0f) continue;

            float lx = rel.Dot(obs.AxisX);
            float ly = rel.Dot(obs.AxisY);
            float lz = rel.Dot(obs.AxisZ);
            float qx = MathF.Abs(lx) - obs.HalfExtents.X;
            float qy = MathF.Abs(ly) - obs.HalfExtents.Y;
            float qz = MathF.Abs(lz) - obs.HalfExtents.Z;

            float ox = MathF.Max(qx, 0f);
            float oy = MathF.Max(qy, 0f);
            float oz = MathF.Max(qz, 0f);
            float outLen = MathF.Sqrt(ox * ox + oy * oy + oz * oz);
            float inMax = MathF.Min(MathF.Max(qx, MathF.Max(qy, qz)), 0f);
            float dist = outLen + inMax;
            if (dist < minSdf)
            {
                minSdf = dist;
                Vector3 localG;
                if (outLen > 1e-5f)
                {
                    localG = new Vector3(
                        (lx >= 0f ? 1f : -1f) * (ox / outLen),
                        (ly >= 0f ? 1f : -1f) * (oy / outLen),
                        (lz >= 0f ? 1f : -1f) * (oz / outLen));
                }
                else if (qx >= qy && qx >= qz)
                {
                    localG = new Vector3(lx >= 0f ? 1f : -1f, 0f, 0f);
                }
                else if (qy >= qz)
                {
                    localG = new Vector3(0f, ly >= 0f ? 1f : -1f, 0f);
                }
                else
                {
                    localG = new Vector3(0f, 0f, lz >= 0f ? 1f : -1f);
                }
                grad = (obs.AxisX * localG.X + obs.AxisY * localG.Y + obs.AxisZ * localG.Z).Normalized();
            }
        }
        return minSdf;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private Vector3 PushOutsideProps(Vector3 p, float margin)
    {
        if (_props.Length == 0) return p;
        for (int iter = 0; iter < 3; iter++)
        {
            float d = SampleHardPropSdf(p, out Vector3 grad) - margin;
            if (d >= 0f) break;
            p += grad * (-d + 0.002f);
        }
        return p;
    }

    private void BakeBatchOrbit(SchoolBatch b)
    {
        float tankSpan = MathF.Max(0.5f, MathF.Min(_box.Size.X, _box.Size.Y));
        float wallMargin = MathF.Min(MathF.Max(b.LengthM * 2.0f + b.BaitballRadius * 0.55f, 0.45f), tankSpan * 0.20f);
        float propClear = MathF.Max(b.LengthM * 1.6f + b.BaitballRadius * 0.55f, 0.45f);
        int n = SchoolBatch.OrbitSamples;
        for (int k = 0; k < n; k++)
        {
            float ph = (k / (float)n) * MathF.Tau;
            EvaluateRawParametricOrbit(b, ph, out Vector3 pt, out _);
            pt = ClampInsideTank(pt, wallMargin);
            if (_props.Length > 0)
                pt = PushOutsideProps(pt, propClear);
            pt = ClampInsideTank(pt, wallMargin);
            b.OrbitPts[k] = pt;
        }
        // 5 passes of cyclic Laplacian smoothing + obstacle projection so the baked ribbon curves smoothly around back cliffs
        Span<Vector3> tmp = stackalloc Vector3[SchoolBatch.OrbitSamples];
        for (int iter = 0; iter < 5; iter++)
        {
            for (int k = 0; k < n; k++)
            {
                Vector3 sm = b.OrbitPts[(k + n - 1) % n] * 0.22f + b.OrbitPts[k] * 0.56f + b.OrbitPts[(k + 1) % n] * 0.22f;
                if (_props.Length > 0)
                    sm = PushOutsideProps(sm, propClear);
                tmp[k] = ClampInsideTank(sm, wallMargin);
            }
            for (int k = 0; k < n; k++)
                b.OrbitPts[k] = tmp[k];
        }
        for (int k = 0; k < n; k++)
        {
            Vector3 d = b.OrbitPts[(k + 1) % n] - b.OrbitPts[(k + n - 1) % n];
            b.OrbitDirs[k] = d.LengthSquared() > 1e-5f ? d.Normalized() : Vector3.Right;
        }
        b.HasBakedOrbit = true;
    }

    private static void EvaluateOrbitPoint(SchoolBatch b, float phase, out Vector3 pos, out Vector3 dir)
    {
        if (b.HasBakedOrbit)
        {
            float u = (phase % MathF.Tau);
            if (u < 0f) u += MathF.Tau;
            float fIdx = (u / MathF.Tau) * SchoolBatch.OrbitSamples;
            int i0 = ((int)MathF.Floor(fIdx)) % SchoolBatch.OrbitSamples;
            int i1 = (i0 + 1) % SchoolBatch.OrbitSamples;
            float t = fIdx - MathF.Floor(fIdx);
            pos = b.OrbitPts[i0].Lerp(b.OrbitPts[i1], t);
            Vector3 d = b.OrbitDirs[i0].Lerp(b.OrbitDirs[i1], t);
            dir = d.LengthSquared() > 1e-5f ? d.Normalized() : Vector3.Right;
            return;
        }
        EvaluateRawParametricOrbit(b, phase, out pos, out dir);
    }

    private static void EvaluateRawParametricOrbit(SchoolBatch b, float phase, out Vector3 pos, out Vector3 dir)
    {
        float s = MathF.Sin(phase);
        float c = MathF.Cos(phase);
        float yMid = (b.OrbitYMin + b.OrbitYMax) * 0.5f;
        float yAmp = (b.OrbitYMax - b.OrbitYMin) * 0.36f;
        float y = yMid + MathF.Sin(phase * 1.5f + 0.6f) * yAmp;
        float dy = 1.5f * MathF.Cos(phase * 1.5f + 0.6f) * yAmp;

        if (b.RingOrbit)
        {
            // Clean elliptical ring orbit around central reef/kelp/coral spire!
            float x = b.OrbitCenter.X + c * b.OrbitRx * b.SwirlSign;
            float z = b.OrbitCenter.Z + s * b.OrbitRz;
            pos = new Vector3(x, y, z);
            Vector3 d = new Vector3(-s * b.OrbitRx * b.SwirlSign, dy * 0.30f, c * b.OrbitRz);
            dir = d.LengthSquared() > 1e-5f ? d.Normalized() : Vector3.Right;
            return;
        }

        // Smooth panoramic elliptical-wave path (eliminates figure-8 hairpin bunching!)
        float s2 = MathF.Sin(phase * 2f);
        float c2 = MathF.Cos(phase * 2f);
        float x2 = b.OrbitCenter.X + c * b.OrbitRx * b.SwirlSign;
        float z2 = b.OrbitCenter.Z + s * (b.OrbitRz * 0.78f) + s2 * (b.OrbitRz * 0.22f);
        pos = new Vector3(x2, y, z2);

        float dx2 = -s * b.OrbitRx * b.SwirlSign;
        float dz2 = c * (b.OrbitRz * 0.78f) + 2f * c2 * (b.OrbitRz * 0.22f);
        Vector3 d2 = new Vector3(dx2, dy * 0.32f, dz2);
        dir = d2.LengthSquared() > 1e-5f ? d2.Normalized() : Vector3.Right;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private static void WriteMultiMeshBuffer(SchoolBatch b)
    {
        float[] buf = b.GpuBuffer;
        int n = b.Count;
        float hSign = b.HeadSign;

        for (int i = 0; i < n; i++)
        {
            Vector3 fwd = b.Fwd[i];
            Vector3 p = b.Pos[i];
            float scale = b.SizeScale[i];

            // Build right-handed orthonormal basis where local (+X * head_sign) = fwd, local +Y = banked up
            Vector3 bx = fwd * hSign;
            Vector3 worldUp = Vector3.Up;
            Vector3 bz = bx.Cross(worldUp);
            if (bz.LengthSquared() < 1e-5f) bz = Vector3.Forward;
            else bz = bz.Normalized();
            Vector3 by = bz.Cross(bx).Normalized();

            float roll = b.BankRoll[i] * hSign;
            if (MathF.Abs(roll) > 0.002f)
            {
                float cr = MathF.Cos(roll);
                float sr = MathF.Sin(roll);
                Vector3 rBy = by * cr + bz * sr;
                Vector3 rBz = bz * cr - by * sr;
                by = rBy;
                bz = rBz;
            }

            bx *= scale;
            by *= scale;
            bz *= scale;

            int o = i * 16;
            // Godot 4 MultiMesh Transform3D row-major 3x4 layout
            buf[o + 0] = bx.X;  buf[o + 1] = by.X;  buf[o + 2] = bz.X;  buf[o + 3] = p.X;
            buf[o + 4] = bx.Y;  buf[o + 5] = by.Y;  buf[o + 6] = bz.Y;  buf[o + 7] = p.Y;
            buf[o + 8] = bx.Z;  buf[o + 9] = by.Z;  buf[o + 10] = bz.Z; buf[o + 11] = p.Z;

            // INSTANCE_CUSTOM (swim_phase, tail_amp with Burst-and-Coast + Powered Turning + Agitation, turn_bend, shimmer_boost)
            float spd = b.Vel[i].Length();
            float turnDrive = Math.Clamp(MathF.Abs(b.TurnBend[i]) * 6.5f, 0f, 0.55f);
            float coastEnv = b.Agitation[i] > 0.25f ? 1.0f : MathF.Max(0.58f + 0.42f * MathF.Sin(b.GaitPhase[i]), 0.58f + turnDrive);
            float amp = Math.Clamp((0.024f + (spd / MathF.Max(0.1f, b.CruiseSpeed)) * 0.044f) * coastEnv * (1.0f + 0.25f * b.Agitation[i] + 0.25f * turnDrive), 0.018f, 0.092f);
            buf[o + 12] = b.SwimPhase[i];
            buf[o + 13] = amp;
            buf[o + 14] = b.TurnBend[i];
            buf[o + 15] = b.Shimmer[i];
        }

        b.TargetMultiMesh.Buffer = buf;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float SafeClamp(float v, float lo, float hi)
    {
        if (lo > hi) return 0.5f * (lo + hi);
        return Math.Clamp(v, lo, hi);
    }

    private Vector3 ClampInsideTank(Vector3 p, float margin)
    {
        float tankSpan = MathF.Max(0.5f, MathF.Min(_box.Size.X, _box.Size.Y));
        float waterH = MathF.Max(0.30f, _waterline - _sandY);
        float m = MathF.Min(margin, tankSpan * 0.16f);
        float yPad = MathF.Min(0.24f, MathF.Max(0.10f, waterH * 0.15f));
        Vector3 q = new Vector3(
            SafeClamp(p.X, _box.Position.X + m, _box.End.X - m),
            SafeClamp(p.Y, _sandY + yPad, _waterline - yPad),
            SafeClamp(p.Z, _box.Position.Y + m, _box.End.Y - m)
        );
        if (_hasContourGrid)
        {
            float sdf = SampleContourSdfFast(q.X, q.Z, out Vector2 grad) - m;
            if (sdf < 0f)
            {
                q.X += grad.X * (-sdf + 0.05f);
                q.Z += grad.Y * (-sdf + 0.05f);
            }
        }
        return q;
    }

    private void BakeContourSdfGrid()
    {
        int stride = SdfGridRes + 1;
        int total = stride * stride;
        if (_sdfGrid.Length != total)
        {
            _sdfGrid = new float[total];
            _sdfGradGrid = new Vector2[total];
        }
        float fullW = MathF.Max(0.25f, _box.Size.X + SdfGridPad * 2f);
        float fullH = MathF.Max(0.25f, _box.Size.Y + SdfGridPad * 2f);
        _sdfOriginX = _box.Position.X - SdfGridPad;
        _sdfOriginZ = _box.Position.Y - SdfGridPad;
        float stepX = fullW / SdfGridRes;
        float stepZ = fullH / SdfGridRes;
        _sdfInvStepX = 1f / stepX;
        _sdfInvStepZ = 1f / stepZ;

        for (int gz = 0; gz <= SdfGridRes; gz++)
        {
            float wz = _sdfOriginZ + gz * stepZ;
            int row = gz * stride;
            for (int gx = 0; gx <= SdfGridRes; gx++)
            {
                float wx = _sdfOriginX + gx * stepX;
                _sdfGrid[row + gx] = PolygonSignedDistance2D(new Vector2(wx, wz), out Vector2 g);
                _sdfGradGrid[row + gx] = g;
            }
        }
        _hasContourGrid = true;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private float SampleContourSdfFast(float x, float z, out Vector2 inwardGrad)
    {
        float fx = Math.Clamp((x - _sdfOriginX) * _sdfInvStepX, 0f, SdfGridRes - 0.001f);
        float fz = Math.Clamp((z - _sdfOriginZ) * _sdfInvStepZ, 0f, SdfGridRes - 0.001f);
        int ix = (int)fx;
        int iz = (int)fz;
        float tx = fx - ix;
        float tz = fz - iz;
        int stride = SdfGridRes + 1;
        int i00 = iz * stride + ix;
        int i10 = i00 + 1;
        int i01 = i00 + stride;
        int i11 = i01 + 1;

        float d0 = _sdfGrid[i00] + (_sdfGrid[i10] - _sdfGrid[i00]) * tx;
        float d1 = _sdfGrid[i01] + (_sdfGrid[i11] - _sdfGrid[i01]) * tx;
        Vector2 g0 = _sdfGradGrid[i00] + (_sdfGradGrid[i10] - _sdfGradGrid[i00]) * tx;
        Vector2 g1 = _sdfGradGrid[i01] + (_sdfGradGrid[i11] - _sdfGradGrid[i01]) * tx;
        Vector2 g = g0 + (g1 - g0) * tz;
        float gLen2 = g.LengthSquared();
        inwardGrad = gLen2 > 1e-6f ? g / MathF.Sqrt(gLen2) : Vector2.Right;
        return d0 + (d1 - d0) * tz;
    }

    private float PolygonSignedDistance2D(Vector2 p, out Vector2 inwardGrad)
    {
        int n = _contour.Length;
        bool inside = false;
        float bestDistSq = float.MaxValue;
        Vector2 bestClosest = p;
        for (int i = 0, j = n - 1; i < n; j = i++)
        {
            Vector2 a = _contour[j];
            Vector2 b = _contour[i];
            if (((a.Y > p.Y) != (b.Y > p.Y)) && (p.X < (b.X - a.X) * (p.Y - a.Y) / (b.Y - a.Y + 1e-9f) + a.X))
                inside = !inside;
            Vector2 ab = b - a;
            float t = Math.Clamp((p - a).Dot(ab) / MathF.Max(1e-8f, ab.LengthSquared()), 0f, 1f);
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
            Vector2 dir = (p - bestClosest) / dist;
            inwardGrad = inside ? dir : -dir;
        }
        else
        {
            Vector2 toC = _box.GetCenter() - p;
            inwardGrad = toC.LengthSquared() > 1e-6f ? toC.Normalized() : Vector2.Right;
        }
        return inside ? dist : -dist;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static int HashCell(int x, int y, int z)
    {
        unchecked
        {
            int h = x * 73856093 ^ y * 19349663 ^ z * 83492791;
            return h & SchoolBatch.HashMask;
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static Vector3 ClosestPointOnSegment(Vector3 p, Vector3 a, Vector3 b)
    {
        Vector3 ab = b - a;
        float len2 = ab.LengthSquared();
        if (len2 < 1e-6f) return a;
        float t = Math.Clamp((p - a).Dot(ab) / len2, 0f, 1f);
        return a + ab * t;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static float RandRange(ref uint s, float lo, float hi)
    {
        s ^= s << 13;
        s ^= s >> 17;
        s ^= s << 5;
        return lo + (s & 0x00FFFFFFu) * (1f / 16777216f) * (hi - lo);
    }
}
