using Godot;
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

/// <summary>
/// PZ2-inspired ecological tag bitflags, tag database loading, and priority-layered TagBehaviorProfile resolution.
/// </summary>
public partial class FishPatrolSolver
{
    // PZ2-inspired orthogonal ecological tag bitflags (loaded from fish_behavior_tags.json — zero per-species code branches!)
    public const ulong TagBenthicRest      = 1UL << 0;
    public const ulong TagFlatCamouflage   = 1UL << 1;
    public const ulong TagBenthicCruise    = 1UL << 2;
    public const ulong TagReefHome         = 1UL << 3;
    public const ulong TagReefCrevice      = 1UL << 4;
    public const ulong TagReefCrest        = 1UL << 5;
    public const ulong TagReefPatrol       = 1UL << 6;
    public const ulong TagReefAmbush       = 1UL << 7;
    public const ulong TagCoverAmbush      = 1UL << 8;
    public const ulong TagBottomForage     = 1UL << 9;
    public const ulong TagSurfaceHover     = 1UL << 10;
    public const ulong TagOpenPelagic      = 1UL << 11;
    public const ulong TagWallFollow       = 1UL << 12;
    public const ulong TagSchoolReefCloud  = 1UL << 13;
    public const ulong TagSchoolTight      = 1UL << 14;
    public const ulong TagSchoolLoose      = 1UL << 15;
    public const ulong TagSchoolPelagic    = 1UL << 16;
    public const ulong TagPreySmall        = 1UL << 17;
    public const ulong TagPredatorAmbush   = 1UL << 18;
    public const ulong TagPredatorPelagic  = 1UL << 19;
    public const ulong TagGiantGentle      = 1UL << 20;
    public const ulong TagObligateRam      = 1UL << 21;
    public const ulong TagAirBreather      = 1UL << 22;
    public const ulong TagPectoralPivot    = 1UL << 23;
    public const ulong TagBurstCoast       = 1UL << 24;
    public const ulong TagMobuliformWing   = 1UL << 25;
    public const ulong TagVerticalHover    = 1UL << 26;
    public const ulong TagSlowStalker      = 1UL << 27;
    public const ulong TagSereneGlider     = 1UL << 28;

    private static readonly Dictionary<string, ulong> TagNameToBit = new(StringComparer.OrdinalIgnoreCase)
    {
        ["benthic_rest"]      = TagBenthicRest,
        ["flat_camouflage"]   = TagFlatCamouflage,
        ["benthic_cruise"]    = TagBenthicCruise,
        ["reef_home"]         = TagReefHome,
        ["reef_crevice"]      = TagReefCrevice,
        ["reef_crest"]        = TagReefCrest,
        ["reef_patrol"]       = TagReefPatrol,
        ["reef_ambush"]       = TagReefAmbush,
        ["cover_ambush"]      = TagCoverAmbush,
        ["bottom_forage"]     = TagBottomForage,
        ["surface_hover"]     = TagSurfaceHover,
        ["open_pelagic"]      = TagOpenPelagic,
        ["wall_follow"]       = TagWallFollow,
        ["school_reef_cloud"] = TagSchoolReefCloud,
        ["school_tight"]      = TagSchoolTight,
        ["school_loose"]      = TagSchoolLoose,
        ["school_pelagic"]    = TagSchoolPelagic,
        ["prey_small"]        = TagPreySmall,
        ["predator_ambush"]   = TagPredatorAmbush,
        ["predator_pelagic"]  = TagPredatorPelagic,
        ["giant_gentle"]      = TagGiantGentle,
        ["obligate_ram"]      = TagObligateRam,
        ["air_breather"]      = TagAirBreather,
        ["pectoral_pivot"]    = TagPectoralPivot,
        ["burst_coast"]       = TagBurstCoast,
        ["mobuliform_wing"]   = TagMobuliformWing,
        ["vertical_hover"]    = TagVerticalHover,
        ["slow_stalker"]      = TagSlowStalker,
        ["serene_glider"]     = TagSereneGlider,
    };

    // Unified prop navigation modes driven strictly by tag_definitions (NO legacy _reefRole / _benthicKind enums!)
    private const int PropModeNone = 0;
    private const int PropModeHomeTether = 1;
    private const int PropModeCrossProps = 2;
    private const int PropModeSchoolMigrate = 3;

    private const int PropYBiasMid = 0;
    private const int PropYBiasLow = 1;
    private const int PropYBiasCrest = 2;

    private struct TagBehaviorProfile
    {
        public float DepthMin;
        public float DepthMax;
        public bool FloorHug;
        public float FloorCruiseGapM;
        public float VentralRatio;
        public int PropMode;
        public float HomeTetherM;
        public bool PreferFarProp;
        public bool PreferLargeProp;
        public bool SpawnAtProp;
        public float PropStandoffMin;
        public float PropStandoffMax;
        public int PropYBias;
        public float SchoolSwitchPropChance;
        public float SchoolAnchorMinS;
        public float SchoolAnchorMaxS;
        public float CruiseMinS;
        public float CruiseMaxS;
        public float InitCruiseMinS;
        public float InitCruiseMaxS;
        public float CruiseSpeedMult;
        public bool BoostOnDepart;
        public float HoverWeight;
        public float HoverMinS;
        public float HoverMaxS;
        public float HoverSpeedFrac;
        public float HoverGait;
        public float HoverBobAmp;
        public float HoverSwayAmp;
        public float HoverPitchMinRad;
        public float HoverPitchMaxRad;
        public bool HoverNearFloor;
        public float BenthicRestWeight;
        public float RestMinS;
        public float RestMaxS;
        public bool StartBenthicRest;
        public float BreatheIntervalMinS;
        public float BreatheIntervalMaxS;
        public float BreathePauseMinS;
        public float BreathePauseMaxS;
        public string CruiseLabel;
        public string HoverLabel;
    }

    private sealed class TagDefinitionPatch
    {
        public string Name = "";
        public int Priority = 50;
        public float? DepthMin;
        public float? DepthMax;
        public float? MinDepthMax;
        public bool? FloorHug;
        public float? FloorCruiseGapM;
        public float? VentralRatio;
        public int? PropMode;
        public float? HomeTetherM;
        public bool? PreferFarProp;
        public bool? PreferLargeProp;
        public bool? SpawnAtProp;
        public float? PropStandoffMin;
        public float? PropStandoffMax;
        public int? PropYBias;
        public float? SchoolSwitchPropChance;
        public float? SchoolAnchorMinS;
        public float? SchoolAnchorMaxS;
        public float? CruiseMinS;
        public float? CruiseMaxS;
        public float? InitCruiseMinS;
        public float? InitCruiseMaxS;
        public float? CruiseSpeedMult;
        public bool? BoostOnDepart;
        public float? HoverWeight;
        public float? HoverMinS;
        public float? HoverMaxS;
        public float? HoverSpeedFrac;
        public float? HoverGait;
        public float? HoverBobAmp;
        public float? HoverSwayAmp;
        public float? HoverPitchMinRad;
        public float? HoverPitchMaxRad;
        public bool? HoverNearFloor;
        public float? BenthicRestWeight;
        public float? MaxBenthicRestWeight;
        public float? RestMinS;
        public float? RestMaxS;
        public float? MaxRestS;
        public bool? StartBenthicRest;
        public float? BreatheIntervalMinS;
        public float? BreatheIntervalMaxS;
        public float? BreathePauseMinS;
        public float? BreathePauseMaxS;
        public string? CruiseLabel;
        public string? HoverLabel;
    }

    private struct SchoolModeWeights
    {
        public float SepW;
        public float AlignW;
        public float CohW;
        public float SpeedMult;
        public float AnchorPull;
    }

    private struct SchoolProfileConfig
    {
        public SchoolModeWeights Default;
        public SchoolModeWeights Scared;
    }

    private struct SpeciesTagRecord
    {
        public bool IsSchoolUnit;
        public int Trophic;
        public bool FleeSphere;
        public ulong Tags;
        public string[] TagNames;
    }

    private static bool _tagDbLoaded = false;
    private static readonly Dictionary<string, SpeciesTagRecord> _tagDb = new(StringComparer.OrdinalIgnoreCase);
    private static readonly Dictionary<string, SchoolProfileConfig> _schoolProfiles = new(StringComparer.OrdinalIgnoreCase);
    private static readonly Dictionary<string, TagDefinitionPatch> _tagDefs = new(StringComparer.OrdinalIgnoreCase);

    private static TagBehaviorProfile CreateDefaultBehaviorProfile() => new TagBehaviorProfile
    {
        DepthMin = 0.22f,
        DepthMax = 0.72f,
        FloorHug = false,
        FloorCruiseGapM = 0.22f,
        VentralRatio = 0.115f,
        PropMode = PropModeNone,
        HomeTetherM = 0f,
        PreferFarProp = false,
        PreferLargeProp = false,
        SpawnAtProp = false,
        PropStandoffMin = 0.26f,
        PropStandoffMax = 0.76f,
        PropYBias = PropYBiasMid,
        SchoolSwitchPropChance = 0.65f,
        SchoolAnchorMinS = 4.5f,
        SchoolAnchorMaxS = 9.0f,
        CruiseMinS = 7.0f,
        CruiseMaxS = 14.0f,
        InitCruiseMinS = 0f,
        InitCruiseMaxS = 0f,
        CruiseSpeedMult = 1.0f,
        BoostOnDepart = true,
        HoverWeight = 0.42f,
        HoverMinS = 2.4f,
        HoverMaxS = 5.2f,
        HoverSpeedFrac = 0.10f,
        HoverGait = 0.30f,
        HoverBobAmp = 0.035f,
        HoverSwayAmp = 0.11f,
        HoverPitchMinRad = 0f,
        HoverPitchMaxRad = 0f,
        HoverNearFloor = false,
        BenthicRestWeight = 0f,
        RestMinS = 9.0f,
        RestMaxS = 16.0f,
        StartBenthicRest = false,
        BreatheIntervalMinS = 18.0f,
        BreatheIntervalMaxS = 32.0f,
        BreathePauseMinS = 1.6f,
        BreathePauseMaxS = 2.4f,
        CruiseLabel = "巡航",
        HoverLabel = "守位悬停",
    };

    private static TagBehaviorProfile ResolveTagProfile(string[] tagNames, bool isSchoolUnit)
    {
        var p = CreateDefaultBehaviorProfile();
        if (tagNames == null || tagNames.Length == 0)
            return p;

        var patches = new List<TagDefinitionPatch>(tagNames.Length);
        for (int k = 0; k < tagNames.Length; k++)
        {
            if (_tagDefs.TryGetValue(tagNames[k], out var patch))
                patches.Add(patch);
        }
        // PZ2 Priority layering: lower priority applies first, higher priority overrides cleanly!
        patches.Sort((a, b) => a.Priority.CompareTo(b.Priority));

        for (int k = 0; k < patches.Count; k++)
        {
            var pt = patches[k];
            if (pt.DepthMin.HasValue) p.DepthMin = pt.DepthMin.Value;
            if (pt.DepthMax.HasValue) p.DepthMax = pt.DepthMax.Value;
            if (pt.MinDepthMax.HasValue) p.DepthMax = MathF.Max(p.DepthMax, pt.MinDepthMax.Value);
            if (pt.FloorHug.HasValue) p.FloorHug = pt.FloorHug.Value;
            if (pt.FloorCruiseGapM.HasValue) p.FloorCruiseGapM = pt.FloorCruiseGapM.Value;
            if (pt.VentralRatio.HasValue) p.VentralRatio = pt.VentralRatio.Value;
            if (pt.PropMode.HasValue) p.PropMode = pt.PropMode.Value;
            if (pt.HomeTetherM.HasValue) p.HomeTetherM = pt.HomeTetherM.Value;
            if (pt.PreferFarProp.HasValue) p.PreferFarProp = pt.PreferFarProp.Value;
            if (pt.PreferLargeProp.HasValue) p.PreferLargeProp = pt.PreferLargeProp.Value;
            if (pt.SpawnAtProp.HasValue) p.SpawnAtProp = pt.SpawnAtProp.Value;
            if (pt.PropStandoffMin.HasValue) p.PropStandoffMin = pt.PropStandoffMin.Value;
            if (pt.PropStandoffMax.HasValue) p.PropStandoffMax = pt.PropStandoffMax.Value;
            if (pt.PropYBias.HasValue) p.PropYBias = pt.PropYBias.Value;
            if (pt.SchoolSwitchPropChance.HasValue) p.SchoolSwitchPropChance = pt.SchoolSwitchPropChance.Value;
            if (pt.SchoolAnchorMinS.HasValue) p.SchoolAnchorMinS = pt.SchoolAnchorMinS.Value;
            if (pt.SchoolAnchorMaxS.HasValue) p.SchoolAnchorMaxS = pt.SchoolAnchorMaxS.Value;
            if (pt.CruiseMinS.HasValue) p.CruiseMinS = pt.CruiseMinS.Value;
            if (pt.CruiseMaxS.HasValue) p.CruiseMaxS = pt.CruiseMaxS.Value;
            if (pt.InitCruiseMinS.HasValue) p.InitCruiseMinS = pt.InitCruiseMinS.Value;
            if (pt.InitCruiseMaxS.HasValue) p.InitCruiseMaxS = pt.InitCruiseMaxS.Value;
            if (pt.CruiseSpeedMult.HasValue) p.CruiseSpeedMult = pt.CruiseSpeedMult.Value;
            if (pt.BoostOnDepart.HasValue) p.BoostOnDepart = pt.BoostOnDepart.Value;
            if (pt.HoverWeight.HasValue) p.HoverWeight = pt.HoverWeight.Value;
            if (pt.HoverMinS.HasValue) p.HoverMinS = pt.HoverMinS.Value;
            if (pt.HoverMaxS.HasValue) p.HoverMaxS = pt.HoverMaxS.Value;
            if (pt.HoverSpeedFrac.HasValue) p.HoverSpeedFrac = pt.HoverSpeedFrac.Value;
            if (pt.HoverGait.HasValue) p.HoverGait = pt.HoverGait.Value;
            if (pt.HoverBobAmp.HasValue) p.HoverBobAmp = pt.HoverBobAmp.Value;
            if (pt.HoverSwayAmp.HasValue) p.HoverSwayAmp = pt.HoverSwayAmp.Value;
            if (pt.HoverPitchMinRad.HasValue) p.HoverPitchMinRad = pt.HoverPitchMinRad.Value;
            if (pt.HoverPitchMaxRad.HasValue) p.HoverPitchMaxRad = pt.HoverPitchMaxRad.Value;
            if (pt.HoverNearFloor.HasValue) p.HoverNearFloor = pt.HoverNearFloor.Value;
            if (pt.BenthicRestWeight.HasValue) p.BenthicRestWeight = pt.BenthicRestWeight.Value;
            if (pt.MaxBenthicRestWeight.HasValue) p.BenthicRestWeight = MathF.Min(p.BenthicRestWeight, pt.MaxBenthicRestWeight.Value);
            if (pt.RestMinS.HasValue) p.RestMinS = pt.RestMinS.Value;
            if (pt.RestMaxS.HasValue) p.RestMaxS = pt.RestMaxS.Value;
            if (pt.MaxRestS.HasValue) p.RestMaxS = MathF.Min(p.RestMaxS, pt.MaxRestS.Value);
            if (pt.StartBenthicRest.HasValue) p.StartBenthicRest = pt.StartBenthicRest.Value;
            if (pt.BreatheIntervalMinS.HasValue) p.BreatheIntervalMinS = pt.BreatheIntervalMinS.Value;
            if (pt.BreatheIntervalMaxS.HasValue) p.BreatheIntervalMaxS = pt.BreatheIntervalMaxS.Value;
            if (pt.BreathePauseMinS.HasValue) p.BreathePauseMinS = pt.BreathePauseMinS.Value;
            if (pt.BreathePauseMaxS.HasValue) p.BreathePauseMaxS = pt.BreathePauseMaxS.Value;
            if (!string.IsNullOrEmpty(pt.CruiseLabel)) p.CruiseLabel = pt.CruiseLabel;
            if (!string.IsNullOrEmpty(pt.HoverLabel)) p.HoverLabel = pt.HoverLabel;
        }
        if (p.RestMinS > p.RestMaxS) p.RestMinS = MathF.Max(4.0f, p.RestMaxS * 0.6f);
        if (isSchoolUnit && p.PropMode == PropModeNone)
            p.HoverWeight = MathF.Min(p.HoverWeight, 0.25f);
        return p;
    }

    private static bool TryReadRange2(Godot.Collections.Dictionary d, string key, out float a, out float b)
    {
        a = 0f; b = 0f;
        if (!d.ContainsKey(key) || d[key].VariantType != Variant.Type.Array) return false;
        var arr = d[key].AsGodotArray();
        if (arr.Count < 2) return false;
        a = (float)arr[0].AsDouble();
        b = (float)arr[1].AsDouble();
        return true;
    }

    private static TagDefinitionPatch ParseTagDefinition(string name, Godot.Collections.Dictionary d)
    {
        var p = new TagDefinitionPatch { Name = name };
        if (d.ContainsKey("priority")) p.Priority = d["priority"].AsInt32();
        if (d.ContainsKey("depth_min")) p.DepthMin = (float)d["depth_min"].AsDouble();
        if (d.ContainsKey("depth_max")) p.DepthMax = (float)d["depth_max"].AsDouble();
        if (d.ContainsKey("min_depth_max")) p.MinDepthMax = (float)d["min_depth_max"].AsDouble();
        if (d.ContainsKey("floor_hug")) p.FloorHug = d["floor_hug"].AsBool();
        if (d.ContainsKey("floor_cruise_gap_m")) p.FloorCruiseGapM = (float)d["floor_cruise_gap_m"].AsDouble();
        if (d.ContainsKey("ventral_ratio")) p.VentralRatio = (float)d["ventral_ratio"].AsDouble();
        if (d.ContainsKey("prop_mode"))
        {
            p.PropMode = d["prop_mode"].AsString().ToLowerInvariant() switch
            {
                "home_tether" => PropModeHomeTether,
                "cross_props" => PropModeCrossProps,
                "school_migrate" => PropModeSchoolMigrate,
                _ => PropModeNone,
            };
        }
        if (d.ContainsKey("home_tether_m")) p.HomeTetherM = (float)d["home_tether_m"].AsDouble();
        if (d.ContainsKey("prefer_far_prop")) p.PreferFarProp = d["prefer_far_prop"].AsBool();
        if (d.ContainsKey("prop_size_pref")) p.PreferLargeProp = d["prop_size_pref"].AsString().Equals("large", StringComparison.OrdinalIgnoreCase);
        if (d.ContainsKey("spawn_at_prop")) p.SpawnAtProp = d["spawn_at_prop"].AsBool();
        if (TryReadRange2(d, "prop_standoff", out float soMin, out float soMax)) { p.PropStandoffMin = soMin; p.PropStandoffMax = soMax; }
        if (d.ContainsKey("prop_y_bias"))
        {
            p.PropYBias = d["prop_y_bias"].AsString().ToLowerInvariant() switch
            {
                "low" => PropYBiasLow,
                "crest" => PropYBiasCrest,
                _ => PropYBiasMid,
            };
        }
        if (d.ContainsKey("school_switch_prop_chance")) p.SchoolSwitchPropChance = (float)d["school_switch_prop_chance"].AsDouble();
        if (TryReadRange2(d, "school_anchor_s", out float saMin, out float saMax)) { p.SchoolAnchorMinS = saMin; p.SchoolAnchorMaxS = saMax; }
        if (TryReadRange2(d, "cruise_s", out float cMin, out float cMax)) { p.CruiseMinS = cMin; p.CruiseMaxS = cMax; }
        if (TryReadRange2(d, "init_cruise_s", out float icMin, out float icMax)) { p.InitCruiseMinS = icMin; p.InitCruiseMaxS = icMax; }
        if (d.ContainsKey("cruise_speed_mult")) p.CruiseSpeedMult = (float)d["cruise_speed_mult"].AsDouble();
        if (d.ContainsKey("boost_on_depart")) p.BoostOnDepart = d["boost_on_depart"].AsBool();
        if (d.ContainsKey("hover_weight")) p.HoverWeight = (float)d["hover_weight"].AsDouble();
        if (TryReadRange2(d, "hover_s", out float hMin, out float hMax)) { p.HoverMinS = hMin; p.HoverMaxS = hMax; }
        if (d.ContainsKey("hover_speed_frac")) p.HoverSpeedFrac = (float)d["hover_speed_frac"].AsDouble();
        if (d.ContainsKey("hover_gait")) p.HoverGait = (float)d["hover_gait"].AsDouble();
        if (d.ContainsKey("hover_bob_amp")) p.HoverBobAmp = (float)d["hover_bob_amp"].AsDouble();
        if (d.ContainsKey("hover_sway_amp")) p.HoverSwayAmp = (float)d["hover_sway_amp"].AsDouble();
        if (TryReadRange2(d, "hover_pitch_deg", out float hpMin, out float hpMax))
        {
            p.HoverPitchMinRad = hpMin * (MathF.PI / 180f);
            p.HoverPitchMaxRad = hpMax * (MathF.PI / 180f);
        }
        if (d.ContainsKey("hover_near_floor")) p.HoverNearFloor = d["hover_near_floor"].AsBool();
        if (d.ContainsKey("benthic_rest_weight")) p.BenthicRestWeight = (float)d["benthic_rest_weight"].AsDouble();
        if (d.ContainsKey("max_benthic_rest_weight")) p.MaxBenthicRestWeight = (float)d["max_benthic_rest_weight"].AsDouble();
        if (TryReadRange2(d, "rest_s", out float rMin, out float rMax)) { p.RestMinS = rMin; p.RestMaxS = rMax; }
        if (d.ContainsKey("max_rest_s")) p.MaxRestS = (float)d["max_rest_s"].AsDouble();
        if (d.ContainsKey("start_benthic_rest")) p.StartBenthicRest = d["start_benthic_rest"].AsBool();
        if (TryReadRange2(d, "breathe_interval_s", out float biMin, out float biMax)) { p.BreatheIntervalMinS = biMin; p.BreatheIntervalMaxS = biMax; }
        if (TryReadRange2(d, "breathe_pause_s", out float bpMin, out float bpMax)) { p.BreathePauseMinS = bpMin; p.BreathePauseMaxS = bpMax; }
        if (d.ContainsKey("cruise_label")) p.CruiseLabel = d["cruise_label"].AsString();
        if (d.ContainsKey("hover_label")) p.HoverLabel = d["hover_label"].AsString();
        return p;
    }

    private static void EnsureTagDbLoaded()
    {
        if (_tagDbLoaded) return;
        _tagDbLoaded = true;

        // Default fallback school profiles (matching PZ2 Animal_RDI_ShoalVariables Default vs State_Scared)
        _schoolProfiles["school_reef_cloud"] = new SchoolProfileConfig
        {
            Default = new SchoolModeWeights { SepW = 0.14f, AlignW = 0.35f, CohW = 0.72f, SpeedMult = 1.00f, AnchorPull = 0.95f },
            Scared  = new SchoolModeWeights { SepW = 0.05f, AlignW = 0.78f, CohW = 0.96f, SpeedMult = 1.75f, AnchorPull = 0.30f },
        };
        _schoolProfiles["school_tight"] = new SchoolProfileConfig
        {
            Default = new SchoolModeWeights { SepW = 0.06f, AlignW = 0.92f, CohW = 0.80f, SpeedMult = 1.00f, AnchorPull = 0.82f },
            Scared  = new SchoolModeWeights { SepW = 0.03f, AlignW = 1.00f, CohW = 1.00f, SpeedMult = 1.72f, AnchorPull = 0.28f },
        };
        _schoolProfiles["school_loose"] = new SchoolProfileConfig
        {
            Default = new SchoolModeWeights { SepW = 0.22f, AlignW = 0.32f, CohW = 0.45f, SpeedMult = 1.00f, AnchorPull = 0.68f },
            Scared  = new SchoolModeWeights { SepW = 0.10f, AlignW = 0.68f, CohW = 0.82f, SpeedMult = 1.60f, AnchorPull = 0.25f },
        };
        _schoolProfiles["school_pelagic"] = new SchoolProfileConfig
        {
            Default = new SchoolModeWeights { SepW = 0.32f, AlignW = 0.82f, CohW = 0.56f, SpeedMult = 1.00f, AnchorPull = 0.72f },
            Scared  = new SchoolModeWeights { SepW = 0.18f, AlignW = 0.96f, CohW = 0.88f, SpeedMult = 1.45f, AnchorPull = 0.30f },
        };

        const string path = "res://scripts/aquarium/patrol/fish_behavior_tags.json";
        if (!Godot.FileAccess.FileExists(path)) return;
        using var f = Godot.FileAccess.Open(path, Godot.FileAccess.ModeFlags.Read);
        if (f == null) return;
        var parsed = Json.ParseString(f.GetAsText());
        if (parsed.VariantType != Variant.Type.Dictionary) return;
        var root = parsed.AsGodotDictionary();

        if (root.ContainsKey("tag_definitions") && root["tag_definitions"].VariantType == Variant.Type.Dictionary)
        {
            var tdDict = root["tag_definitions"].AsGodotDictionary();
            foreach (var key in tdDict.Keys)
            {
                string tName = key.AsString();
                if (tdDict[key].VariantType != Variant.Type.Dictionary) continue;
                _tagDefs[tName] = ParseTagDefinition(tName, tdDict[key].AsGodotDictionary());
            }
        }

        if (root.ContainsKey("school_profiles") && root["school_profiles"].VariantType == Variant.Type.Dictionary)
        {
            var spDict = root["school_profiles"].AsGodotDictionary();
            foreach (var key in spDict.Keys)
            {
                string kName = key.AsString();
                if (spDict[key].VariantType != Variant.Type.Dictionary) continue;
                var pObj = spDict[key].AsGodotDictionary();
                var cfg = _schoolProfiles.TryGetValue(kName, out var existing) ? existing : _schoolProfiles["school_loose"];
                if (pObj.ContainsKey("default") && pObj["default"].VariantType == Variant.Type.Dictionary)
                    cfg.Default = ParseSchoolMode(pObj["default"].AsGodotDictionary(), cfg.Default);
                if (pObj.ContainsKey("scared") && pObj["scared"].VariantType == Variant.Type.Dictionary)
                    cfg.Scared = ParseSchoolMode(pObj["scared"].AsGodotDictionary(), cfg.Scared);
                _schoolProfiles[kName] = cfg;
            }
        }

        if (root.ContainsKey("species") && root["species"].VariantType == Variant.Type.Dictionary)
        {
            var speciesDict = root["species"].AsGodotDictionary();
            foreach (var key in speciesDict.Keys)
            {
                string spName = key.AsString();
                if (speciesDict[key].VariantType != Variant.Type.Dictionary) continue;
                var rec = speciesDict[key].AsGodotDictionary();
                ulong mask = 0UL;
                var namesList = new List<string>();
                if (rec.ContainsKey("tags") && rec["tags"].VariantType == Variant.Type.Array)
                {
                    foreach (var tv in rec["tags"].AsGodotArray())
                    {
                        string tStr = tv.AsString();
                        if (TagNameToBit.TryGetValue(tStr, out ulong bit))
                        {
                            mask |= bit;
                            namesList.Add(tStr);
                        }
                    }
                }
                _tagDb[spName] = new SpeciesTagRecord
                {
                    IsSchoolUnit = rec.ContainsKey("unit") && rec["unit"].AsString().Equals("school", StringComparison.OrdinalIgnoreCase),
                    Trophic = rec.ContainsKey("trophic") ? rec["trophic"].AsInt32() : 1,
                    FleeSphere = rec.ContainsKey("flee_sphere") && rec["flee_sphere"].AsBool(),
                    Tags = mask,
                    TagNames = namesList.ToArray(),
                };
            }
        }
    }

    private static SchoolModeWeights ParseSchoolMode(Godot.Collections.Dictionary d, SchoolModeWeights fallback)
    {
        return new SchoolModeWeights
        {
            SepW = d.ContainsKey("sep_w") ? (float)d["sep_w"].AsDouble() : fallback.SepW,
            AlignW = d.ContainsKey("align_w") ? (float)d["align_w"].AsDouble() : fallback.AlignW,
            CohW = d.ContainsKey("coh_w") ? (float)d["coh_w"].AsDouble() : fallback.CohW,
            SpeedMult = d.ContainsKey("speed_mult") ? (float)d["speed_mult"].AsDouble() : fallback.SpeedMult,
            AnchorPull = d.ContainsKey("anchor_pull") ? (float)d["anchor_pull"].AsDouble() : fallback.AnchorPull,
        };
    }

}
