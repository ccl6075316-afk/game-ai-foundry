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

        // Moving fluid anchor & ribbon spine
        public Vector3 AnchorPos;
        public Vector3 AnchorDir;
        public float PulsePhase;

        // Per-fish state arrays (SoA for cache locality & zero-GC updates)
        public Vector3[] Pos = Array.Empty<Vector3>();
        public Vector3[] Vel = Array.Empty<Vector3>();
        public Vector3[] Fwd = Array.Empty<Vector3>();
        public float[] BankRoll = Array.Empty<float>();
        public float[] TurnBend = Array.Empty<float>();
        public float[] SwimPhase = Array.Empty<float>();
        public float[] BurstTimer = Array.Empty<float>();
        public float[] Shimmer = Array.Empty<float>();
        public float[] SizeScale = Array.Empty<float>();
        public float[] RibbonSlot = Array.Empty<float>(); // [0..1] along river ribbon or vortex shell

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
    private readonly List<ExternalForce> _extForces = new();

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
        for (int s = 0; s < _schools.Count; s++)
        {
            var b = _schools[s];
            float margin = MathF.Min(MathF.Max(b.LengthM * 2.0f + 0.6f, 0.8f), MathF.Min(_box.Size.X, _box.Size.Y) * 0.36f);
            b.OrbitRx = MathF.Min(b.OrbitRx, MathF.Max(0.5f, _box.Size.X * 0.36f - margin * 0.5f));
            b.OrbitRz = MathF.Min(b.OrbitRz, MathF.Max(0.5f, _box.Size.Y * 0.34f - margin * 0.5f));
            b.OrbitCenter = ClampInsideTank(b.OrbitCenter, margin);
            float yLo = SafeClamp(_sandY + MathF.Max(0.45f, b.LengthM * 1.4f), _sandY + 0.15f, _waterline - 0.15f);
            float yHi = SafeClamp(_waterline - MathF.Max(0.55f, b.LengthM * 1.6f), yLo, _waterline - 0.15f);
            b.OrbitYMin = SafeClamp(b.OrbitYMin, yLo, yHi);
            b.OrbitYMax = SafeClamp(MathF.Max(b.OrbitYMin, b.OrbitYMax), b.OrbitYMin, yHi);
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
        if (positions == null || forwards == null || lengths == null || halfWidths == null)
        {
            _heroCount = 0;
            return;
        }
        int n = Math.Min(positions.Length, Math.Min(forwards.Length, Math.Min(lengths.Length, halfWidths.Length)));
        if (_heroes.Length < n)
            _heroes = new HeroObstacle[Math.Max(16, n)];
        int outCount = 0;
        for (int i = 0; i < n; i++)
        {
            float len = lengths[i];
            if (len < 1.2f) continue; // Only large gliders / sharks / mantas / whales cleave baitballs
            Vector3 f = forwards[i].LengthSquared() > 1e-5f ? forwards[i].Normalized() : Vector3.Right;
            Vector3 p = positions[i];
            float hw = MathF.Max(halfWidths[i], len * 0.14f);
            _heroes[outCount++] = new HeroObstacle
            {
                Nose = p + f * (len * 0.25f),
                Tail = p - f * (len * 0.72f),
                Radius = hw * 1.15f + 0.45f,
                YieldRadius = MathF.Max(hw * 2.15f + 1.8f, len * 0.48f + 1.5f),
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

        float baitRadius = style == StyleBaitball
            ? Math.Clamp(lengthM * 6.5f + MathF.Pow(count, 0.34f) * lengthM * 2.4f, 1.6f, 6.2f)
            : Math.Clamp(lengthM * 4.2f + MathF.Pow(count, 0.33f) * lengthM * 1.6f, 1.4f, 5.2f);

        var batch = new SchoolBatch
        {
            Style = style,
            Count = count,
            LengthM = lengthM,
            HeadSign = headSign,
            CruiseSpeed = cruise,
            MaxSpeed = cruise * 2.15f,
            MinSpeed = cruise * 0.48f,
            PersonalDist = MathF.Max(lengthM * 1.45f, 0.24f),
            PerceptionDist = MathF.Max(lengthM * 5.2f, 1.35f),
            CellSize = MathF.Max(lengthM * 4.5f, 1.15f),
            SwimFreqBase = Math.Clamp(11.5f / MathF.Sqrt(MathF.Max(0.08f, lengthM)), 8.5f, 24.0f),
            OrbitCenter = center,
            OrbitRx = orbitRx,
            OrbitRz = orbitRz,
            OrbitYMin = orbitYMin,
            OrbitYMax = orbitYMax,
            OrbitPhase = orbitPhase,
            OrbitSpeed = style == StyleRiver
                ? (cruise * 0.72f) / MathF.Max(6.0f, (orbitRx + orbitRz) * 0.55f)
                : (cruise * 0.24f) / MathF.Max(6.0f, (orbitRx + orbitRz) * 0.65f),
            SwirlSign = swirlSign,
            BaitballRadius = baitRadius,
            AnchorPos = center,
            AnchorDir = new Vector3(swirlSign, 0f, 0f),
            PulsePhase = orbitPhase * 1.3f,
            Pos = new Vector3[count],
            Vel = new Vector3[count],
            Fwd = new Vector3[count],
            BankRoll = new float[count],
            TurnBend = new float[count],
            SwimPhase = new float[count],
            BurstTimer = new float[count],
            Shimmer = new float[count],
            SizeScale = new float[count],
            RibbonSlot = new float[count],
            NextInCell = new int[count],
            TargetMultiMesh = mm,
            GpuBuffer = new float[count * 16],
        };

        // Evaluate initial anchor along smooth figure-8 panoramic ribbon
        EvaluateOrbitPoint(batch, batch.OrbitPhase, out batch.AnchorPos, out batch.AnchorDir);

        for (int i = 0; i < count; i++)
        {
            uint s = seed ^ (uint)(i * 2654435761u + 17u);
            if (s == 0u) s = 0x9E3779B9u;
            float u = (i + 0.5f) / count;
            batch.RibbonSlot[i] = u;
            batch.SizeScale[i] = lengthM * meshScale * RandRange(ref s, 0.84f, 1.18f);
            batch.SwimPhase[i] = RandRange(ref s, 0f, MathF.Tau);

            Vector3 p;
            Vector3 f;
            if (style == StyleRiver)
            {
                // Spawn already flowing as an undulating living silver ribbon!
                float lag = u * 0.42f;
                EvaluateOrbitPoint(batch, batch.OrbitPhase - lag, out Vector3 spinePos, out Vector3 spineDir);
                Vector3 right = spineDir.Cross(Vector3.Up);
                if (right.LengthSquared() < 1e-4f) right = Vector3.Forward;
                else right = right.Normalized();
                float angle = i * 2.39996323f;
                float r = MathF.Sqrt(RandRange(ref s, 0.04f, 1.0f)) * baitRadius * 0.72f;
                p = spinePos + right * (MathF.Cos(angle) * r) + Vector3.Up * (MathF.Sin(angle) * r * 0.52f);
                f = (spineDir + new Vector3(RandRange(ref s, -0.08f, 0.08f), RandRange(ref s, -0.04f, 0.04f), RandRange(ref s, -0.08f, 0.08f))).Normalized();
            }
            else
            {
                // Spawn as a dense swirling 3D spherical baitball vortex!
                float theta = i * 2.39996323f;
                float z = RandRange(ref s, -0.82f, 0.82f);
                float rHoriz = MathF.Sqrt(MathF.Max(0.01f, 1f - z * z));
                float shell = MathF.Pow(RandRange(ref s, 0.12f, 1.0f), 0.45f) * baitRadius;
                Vector3 off = new Vector3(MathF.Cos(theta) * rHoriz * shell, z * shell * 0.68f, MathF.Sin(theta) * rHoriz * shell);
                p = batch.AnchorPos + off;
                Vector3 tang = new Vector3(-off.Z * swirlSign, 0f, off.X * swirlSign);
                f = tang.LengthSquared() > 1e-4f ? tang.Normalized() : batch.AnchorDir;
            }

            p = ClampInsideTank(p, lengthM * 2.0f + 0.6f);
            batch.Pos[i] = p;
            batch.Fwd[i] = f;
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

    private void StepBatch(SchoolBatch b, float dt)
    {
        int n = b.Count;
        b.OrbitPhase = (b.OrbitPhase + dt * b.OrbitSpeed) % MathF.Tau;
        b.PulsePhase = (b.PulsePhase + dt * 0.72f) % MathF.Tau;
        EvaluateOrbitPoint(b, b.OrbitPhase, out b.AnchorPos, out b.AnchorDir);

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

        float sepR = b.PersonalDist;
        float sepR2 = sepR * sepR;
        float percR = b.PerceptionDist;
        float percR2 = percR * percR;
        float wallMargin = MathF.Min(MathF.Max(b.LengthM * 2.2f + 0.75f, 1.35f), MathF.Min(_box.Size.X, _box.Size.Y) * 0.38f);
        float minX = _box.Position.X + wallMargin;
        float maxX = _box.End.X - wallMargin;
        if (minX > maxX) { float m = 0.5f * (minX + maxX); minX = maxX = m; }
        float minZ = _box.Position.Y + wallMargin;
        float maxZ = _box.End.Y - wallMargin;
        if (minZ > maxZ) { float m = 0.5f * (minZ + maxZ); minZ = maxZ = m; }
        float yPadLo = MathF.Min(MathF.Max(0.75f, b.LengthM * 1.8f), MathF.Max(0.15f, (_waterline - _sandY) * 0.30f));
        float yPadHi = MathF.Min(MathF.Max(0.85f, b.LengthM * 2.0f), MathF.Max(0.15f, (_waterline - _sandY) * 0.30f));
        float minY = _sandY + yPadLo;
        float maxY = _waterline - yPadHi;
        if (minY > maxY) { float m = 0.5f * (minY + maxY); minY = maxY = m; }

        float pulseMult = 0.86f + 0.28f * (0.5f + 0.5f * MathF.Sin(b.PulsePhase));

        // 2. Steer & integrate each fish
        for (int i = 0; i < n; i++)
        {
            Vector3 p = b.Pos[i];
            Vector3 v = b.Vel[i];
            Vector3 fwd = b.Fwd[i];
            float spd = v.Length();
            if (spd < 0.05f) spd = b.CruiseSpeed;

            // Spatial-hash local boids (sample up to 10 neighbors for silky O(N) murmuration!)
            int cx = (int)MathF.Floor(p.X * invCell);
            int cy = (int)MathF.Floor(p.Y * invCell);
            int cz = (int)MathF.Floor(p.Z * invCell);

            Vector3 sep = Vector3.Zero;
            Vector3 align = Vector3.Zero;
            Vector3 coh = Vector3.Zero;
            int nb = 0;

            for (int dz = -1; dz <= 1 && nb < 10; dz++)
            {
                for (int dy = -1; dy <= 1 && nb < 10; dy++)
                {
                    for (int dx = -1; dx <= 1 && nb < 10; dx++)
                    {
                        int h = HashCell(cx + dx, cy + dy, cz + dz);
                        for (int j = b.CellHead[h]; j != -1 && nb < 10; j = b.NextInCell[j])
                        {
                            if (j == i) continue;
                            Vector3 d = p - b.Pos[j];
                            float d2 = d.LengthSquared();
                            if (d2 > percR2 || d2 < 1e-6f) continue;

                            if (d2 < sepR2)
                            {
                                float invD = 1f / MathF.Sqrt(d2);
                                float push = (sepR * invD - 1f);
                                sep += d * (invD * MathF.Min(push, 3.2f));
                            }
                            align += b.Fwd[j];
                            coh += b.Pos[j];
                            nb++;
                        }
                    }
                }
            }

            Vector3 steer = Vector3.Zero;
            if (nb > 0)
            {
                float invNb = 1f / nb;
                Vector3 avgFwd = align * invNb;
                if (avgFwd.LengthSquared() > 1e-4f)
                    steer += avgFwd.Normalized() * 1.45f;
                Vector3 toCenter = (coh * invNb) - p;
                float cLen = toCenter.Length();
                if (cLen > sepR * 1.15f)
                    steer += (toCenter / cLen) * MathF.Min(1.25f, cLen / percR);
                steer += sep * 2.15f;
            }

            // School macro-formation force (Baitball Vortex vs Pelagic Silver River)
            if (b.Style == StyleBaitball)
            {
                Vector3 rel = p - b.AnchorPos;
                float dist = rel.Length();
                // Tangential swirl around the moving baitball core
                Vector3 swirl = new Vector3(-rel.Z * b.SwirlSign, MathF.Sin(b.PulsePhase + b.RibbonSlot[i] * MathF.Tau) * 0.25f, rel.X * b.SwirlSign);
                if (swirl.LengthSquared() > 1e-4f)
                    steer += swirl.Normalized() * 1.35f;
                // Elastic tether keeping baitball dense and dramatic
                float targetR = b.BaitballRadius * (0.42f + 0.58f * MathF.Sqrt(b.RibbonSlot[i]));
                if (dist > 0.1f)
                {
                    float pull = Math.Clamp((dist - targetR * 0.65f) / MathF.Max(0.8f, b.BaitballRadius), -0.35f, 2.8f);
                    steer -= (rel / dist) * (pull * 1.75f);
                }
                // Vertical flattening so baitball looks like a real ocean tornado/ellipsoid
                float dyCore = b.AnchorPos.Y - p.Y;
                if (MathF.Abs(dyCore) > b.BaitballRadius * 0.68f)
                    steer.Y += MathF.Sign(dyCore) * 1.1f;
            }
            else
            {
                // Pelagic River: each fish tracks its phase slot along the sweeping 3D panoramic ribbon
                float lag = b.RibbonSlot[i] * 0.44f;
                EvaluateOrbitPoint(b, b.OrbitPhase - lag, out Vector3 slotPos, out Vector3 slotDir);
                Vector3 toSlot = slotPos - p;
                float sDist = toSlot.Length();
                steer += slotDir * 1.35f;
                if (sDist > b.BaitballRadius * 0.45f)
                {
                    float pull = Math.Clamp(sDist / MathF.Max(1.2f, b.BaitballRadius), 0.2f, 2.6f);
                    steer += (toSlot / sDist) * (pull * 1.40f);
                }
            }

            // REAL-TIME HERO GIANT PARTING (Blue Whale, Fin Whale, Humpback, Whale Shark, Manta!)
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
                    float t = Math.Clamp((yr - d) / MathF.Max(0.5f, yr - hero.Radius * 0.6f), 0f, 1.6f);
                    // Smooth radial parting + tangential slip around giant whale hull & flippers
                    steer += nrm * (t * t * 6.8f);
                    if (d < hero.Radius)
                    {
                        // Hard push out so NO baitfish ever clips inside a whale's body!
                        p = closest + nrm * (hero.Radius + 0.08f);
                    }
                    heroPartUrgency = MathF.Max(heroPartUrgency, t);
                    burst = MathF.Max(burst, 0.55f + t * 0.65f);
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
                    }
                    else
                    {
                        steer -= (diff / d) * (w * ef.Strength * 4.5f);
                        burst = MathF.Max(burst, 1.1f);
                    }
                }
            }

            // Soft tank boundary repulsion (O(1) prebaked SDF grid for Rect2, ellipse & concave contours!)
            float softEdge = 2.6f;
            if (_hasContourGrid)
            {
                float cSdf = SampleContourSdfFast(p.X, p.Z, out Vector2 inGrad) - wallMargin;
                if (cSdf < softEdge)
                {
                    float w = (softEdge - cSdf) / softEdge;
                    steer.X += inGrad.X * (w * 3.8f);
                    steer.Z += inGrad.Y * (w * 3.8f);
                }
            }
            else
            {
                if (p.X < minX + softEdge) steer.X += ((minX + softEdge - p.X) / softEdge) * 3.5f;
                else if (p.X > maxX - softEdge) steer.X -= ((p.X - (maxX - softEdge)) / softEdge) * 3.5f;
                if (p.Z < minZ + softEdge) steer.Z += ((minZ + softEdge - p.Z) / softEdge) * 3.5f;
                else if (p.Z > maxZ - softEdge) steer.Z -= ((p.Z - (maxZ - softEdge)) / softEdge) * 3.5f;
            }
            if (p.Y < minY + 1.5f) steer.Y += ((minY + 1.5f - p.Y) / 1.5f) * 2.8f;
            else if (p.Y > maxY - 1.5f) steer.Y -= ((p.Y - (maxY - 1.5f)) / 1.5f) * 2.8f;

            // Clamp vertical pitch slope so schooling fish swim horizontally & gracefully
            Vector3 desiredDir = steer.LengthSquared() > 1e-5f ? steer.Normalized() : fwd;
            desiredDir.Y = Math.Clamp(desiredDir.Y, -0.44f, 0.44f);
            desiredDir = desiredDir.Normalized();

            float turnRate = heroPartUrgency > 0.2f ? 7.5f : 3.8f;
            Vector3 newFwd = fwd.Lerp(desiredDir, Math.Clamp(dt * turnRate, 0f, 1f));
            if (newFwd.LengthSquared() < 1e-5f) newFwd = fwd;
            else newFwd = newFwd.Normalized();

            // Compute real signed yaw turn rate for banking + inward GPU body bend (respecting HeadSign)!
            float crossY = fwd.X * newFwd.Z - fwd.Z * newFwd.X;
            float yawRate = crossY / MathF.Max(0.005f, dt);
            float targetBank = Math.Clamp(yawRate * 0.24f, -0.58f, 0.58f);
            b.BankRoll[i] = Mathf.Lerp(b.BankRoll[i], targetBank, Math.Clamp(dt * 6.5f, 0f, 1f));
            float targetBend = Math.Clamp(yawRate * 0.055f * b.HeadSign, -0.16f, 0.16f);
            b.TurnBend[i] = Mathf.Lerp(b.TurnBend[i], targetBend, Math.Clamp(dt * 8.0f, 0f, 1f));

            float targetSpd = b.CruiseSpeed * pulseMult * (burst > 0f ? (1f + MathF.Min(1.1f, burst * 0.95f)) : 1f);
            targetSpd = SafeClamp(targetSpd, b.MinSpeed, b.MaxSpeed);
            spd = Mathf.Lerp(spd, targetSpd, Math.Clamp(dt * (burst > 0f ? 6.0f : 2.6f), 0f, 1f));

            p += newFwd * (spd * dt);
            p.X = SafeClamp(p.X, minX, maxX);
            p.Y = SafeClamp(p.Y, minY, maxY);
            p.Z = SafeClamp(p.Z, minZ, maxZ);
            if (_hasContourGrid)
            {
                float postSdf = SampleContourSdfFast(p.X, p.Z, out Vector2 pGrad) - wallMargin;
                if (postSdf < 0f)
                {
                    p.X += pGrad.X * (-postSdf + 0.05f);
                    p.Z += pGrad.Y * (-postSdf + 0.05f);
                }
            }

            b.Pos[i] = p;
            b.Fwd[i] = newFwd;
            b.Vel[i] = newFwd * spd;
            b.BurstTimer[i] = burst;

            float speedRatio = spd / MathF.Max(0.1f, b.CruiseSpeed);
            b.SwimPhase[i] = (b.SwimPhase[i] + dt * b.SwimFreqBase * (0.65f + 0.55f * speedRatio)) % (MathF.Tau * 64f);
            b.Shimmer[i] = Math.Clamp(MathF.Abs(b.BankRoll[i]) * 1.6f + (burst > 0f ? 0.85f : 0f), 0f, 1.5f);
        }

        WriteMultiMeshBuffer(b);
    }

    private static void EvaluateOrbitPoint(SchoolBatch b, float phase, out Vector3 pos, out Vector3 dir)
    {
        // Sweeping panoramic figure-8 / lemniscate path in front-mid sunlit corridor!
        float s = MathF.Sin(phase);
        float c = MathF.Cos(phase);
        float s2 = MathF.Sin(phase * 2f);
        float c2 = MathF.Cos(phase * 2f);

        float x = b.OrbitCenter.X + c * b.OrbitRx * b.SwirlSign;
        float z = b.OrbitCenter.Z + s2 * (b.OrbitRz * 0.52f) + s * (b.OrbitRz * 0.48f);
        float yMid = (b.OrbitYMin + b.OrbitYMax) * 0.5f;
        float yAmp = (b.OrbitYMax - b.OrbitYMin) * 0.42f;
        float y = yMid + MathF.Sin(phase * 1.5f + 0.6f) * yAmp;
        pos = new Vector3(x, y, z);

        float dx = -s * b.OrbitRx * b.SwirlSign;
        float dz = 2f * c2 * (b.OrbitRz * 0.52f) + c * (b.OrbitRz * 0.48f);
        float dy = 1.5f * MathF.Cos(phase * 1.5f + 0.6f) * yAmp;
        Vector3 d = new Vector3(dx, dy * 0.35f, dz);
        dir = d.LengthSquared() > 1e-5f ? d.Normalized() : Vector3.Right;
    }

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

            // INSTANCE_CUSTOM (swim_phase, tail_amp, turn_bend, shimmer_boost)
            float spd = b.Vel[i].Length();
            float amp = Math.Clamp(0.055f + (spd / MathF.Max(0.1f, b.CruiseSpeed)) * 0.048f, 0.045f, 0.14f);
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
        float m = MathF.Min(margin, MathF.Min(_box.Size.X, _box.Size.Y) * 0.38f);
        float yPad = MathF.Min(0.8f, MathF.Max(0.15f, (_waterline - _sandY) * 0.28f));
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
