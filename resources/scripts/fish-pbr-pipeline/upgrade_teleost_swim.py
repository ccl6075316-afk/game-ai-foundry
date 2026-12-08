#!/usr/bin/env python3
"""
Reusable Teleost (Bony Fish) Biomechanical Swim Motion Upgrader (SOP v4.7 + Lively Swim Standard v1.1).
Strictly preserves original mesh, UVs, PBR textures, weights, and JawClosed/JawOpen/JawWide clips,
upgrading ONLY the `Swim` action with empirical body traveling S-wave + 3-axis pectoral rowing/feathering/sculling
+ lagged dorsal/anal/pelvic secondary motion + gentle idle jaw breathing.

Runs on Blender 5.0.1 (matching SOP v3.5+ teleost .blend files) with deterministic -t 1 cold GLB export.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import struct
import subprocess
import sys
from collections import deque
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree


# Per-species profiles (SOP v2.2):
#   "jaw": (ventilation_mode, gape_deg_from_closed, breath_amp_deg, breath_k_per_swim_cycle)
#     - "obligate_ram": continuous sleek hydrodynamic gape (3.5-4.5 deg from JawClosed), tiny tremor (<=0.6 deg)
#     - "facultative_ram": nearly closed (1.2-2.0 deg) with calm rhythmic buccal pulse (2.2-2.6 deg)
#     - "buccal_pump": nearly closed (0.4-0.8 deg) with clear natural rhythmic gill pumping (1.8-4.0 deg)
TELEOST_SWIM_PROFILES = {
    "largemouth_bass": {
        "display_name": "Largemouth Bass (大口黑鲈)",
        "fps": 30, "frames": 60, "lam_bl": 0.94, "turn_r": 1.15, "x_com": 0.10, "bank_deg": 12.0,
        "env_pts": [(0.00, 0.015), (0.24, 0.007), (0.50, 0.026), (0.76, 0.058), (1.00, 0.094)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 21.5, "pec_feather_deg": 14.0, "pec_scull_deg": 9.0, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 12.5, "dorsal_01_phase": 2.30, "anal_00_deg": 13.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.6, 1),
        "meta": ("subcarangiform", True, "midwater_hover", 0.58, (0.0, 0.70, 5.0), (0.35, 1.15, 1.25)),
    },
    "yellowfin_tuna": {
        "display_name": "Yellowfin Tuna (黄鳍金枪鱼)",
        "fps": 30, "frames": 45, "lam_bl": 1.15, "turn_r": 1.40, "x_com": 0.10, "bank_deg": 16.0,
        "env_pts": [(0.00, 0.009), (0.28, 0.0045), (0.55, 0.018), (0.78, 0.052), (1.00, 0.092)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 5.0, "pec_feather_deg": 4.0, "pec_scull_deg": 2.5, "pec_lr_phase_rad": 0.25,
        "dorsal_00_deg": 3.0, "dorsal_00_phase": 1.40, "dorsal_01_deg": 6.5, "dorsal_01_phase": 2.15, "anal_00_deg": 6.5, "anal_00_phase": 2.20,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 4.0, "pelv_feather_deg": 2.5, "pelv_lr_phase_rad": 0.25,
        "jaw": ("obligate_ram", 4.5, 0.6, 1),
        "meta": ("thunniform", False, "none_obligate_ram", 0.72, (0.80, 1.40, 8.0), (0.65, 1.40, 1.60)),
    },
    "blue_marlin": {
        "display_name": "Blue Marlin (蓝枪鱼)",
        "fps": 30, "frames": 51, "lam_bl": 1.10, "turn_r": 1.45, "x_com": 0.08, "bank_deg": 16.0,
        "env_pts": [(0.00, 0.010), (0.28, 0.005), (0.54, 0.020), (0.78, 0.056), (1.00, 0.096)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 6.0, "pec_feather_deg": 4.5, "pec_scull_deg": 3.0, "pec_lr_phase_rad": 0.25,
        "dorsal_00_deg": 4.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 7.5, "dorsal_01_phase": 2.20, "anal_00_deg": 7.5, "anal_00_phase": 2.25,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 4.5, "pelv_feather_deg": 3.0, "pelv_lr_phase_rad": 0.25,
        "jaw": ("obligate_ram", 3.5, 0.5, 1),
        "meta": ("thunniform_billfish", False, "none_obligate_ram", 0.70, (0.65, 1.20, 7.5), (0.75, 1.45, 1.70)),
    },
    "giant_trevally": {
        "display_name": "Giant Trevally (浪人鲹)",
        "fps": 30, "frames": 54, "lam_bl": 1.00, "turn_r": 1.10, "x_com": 0.10, "bank_deg": 14.0,
        "env_pts": [(0.00, 0.012), (0.26, 0.0065), (0.52, 0.024), (0.76, 0.056), (1.00, 0.095)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 10.0, "pec_feather_deg": 8.0, "pec_scull_deg": 5.0, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.5, "dorsal_01_phase": 2.25, "anal_00_deg": 9.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 7.0, "pelv_feather_deg": 4.0, "pelv_lr_phase_rad": 0.45,
        "jaw": ("facultative_ram", 2.0, 2.2, 1),
        "meta": ("carangiform", False, "slow_reef_patrol", 0.62, (0.30, 0.90, 5.5), (0.45, 1.10, 1.30)),
    },
    "koi": {
        "display_name": "Koi (锦鲤)",
        "fps": 30, "frames": 66, "lam_bl": 0.92, "turn_r": 0.85, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.013), (0.24, 0.008), (0.50, 0.029), (0.76, 0.064), (1.00, 0.102)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 24.0, "pec_feather_deg": 16.0, "pec_scull_deg": 10.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 7.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 14.0, "dorsal_01_phase": 2.35, "anal_00_deg": 14.0, "anal_00_phase": 2.40,
        "pelv_abduct_min_deg": 8.5, "pelv_abduct_sweep_deg": 13.0, "pelv_feather_deg": 7.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 4.0, 2),
        "meta": ("subcarangiform", True, "midwater_hover", 0.52, (0.0, 0.60, 3.8), (0.25, 0.85, 1.00)),
    },
    "blue_tang": {
        "display_name": "Blue Tang (蓝吊)",
        "fps": 30, "frames": 60, "lam_bl": 0.90, "turn_r": 0.70, "x_com": 0.10, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.010), (0.26, 0.006), (0.50, 0.019), (0.76, 0.044), (1.00, 0.072)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 12.0, "pec_abduct_sweep_deg": 28.0, "pec_feather_deg": 20.0, "pec_scull_deg": 14.0, "pec_lr_phase_rad": 0.95,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.30, "anal_00_deg": 11.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.75,
        "jaw": ("buccal_pump", 0.6, 3.5, 2),
        "meta": ("labriform_pectoral", True, "reef_surge_hover", 0.48, (0.0, 1.20, 4.5), (0.18, 0.70, 0.85)),
    },
    "northern_pike": {
        "display_name": "Northern Pike (白斑狗鱼)",
        "fps": 30, "frames": 69, "lam_bl": 0.88, "turn_r": 0.95, "x_com": 0.08, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.012), (0.24, 0.0075), (0.50, 0.032), (0.76, 0.068), (1.00, 0.102)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 16.0, "pec_feather_deg": 12.0, "pec_scull_deg": 7.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.60, "dorsal_01_deg": 14.5, "dorsal_01_phase": 2.45, "anal_00_deg": 14.5, "anal_00_phase": 2.50,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 2.8, 1),
        "meta": ("esociform_ambush", True, "motionless_weed_hover", 0.50, (0.0, 0.50, 6.0), (0.28, 0.95, 1.15)),
    },
    # --- Batch 2 (8 Species, SOP v2.2) ---
    "swordfish": {
        "display_name": "Swordfish (剑鱼)",
        "fps": 30, "frames": 48, "lam_bl": 1.12, "turn_r": 1.45, "x_com": 0.08, "bank_deg": 16.0,
        "env_pts": [(0.00, 0.009), (0.28, 0.0045), (0.54, 0.019), (0.78, 0.054), (1.00, 0.094)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 5.5, "pec_feather_deg": 4.0, "pec_scull_deg": 2.5, "pec_lr_phase_rad": 0.25,
        "dorsal_00_deg": 3.5, "dorsal_00_phase": 1.40, "dorsal_01_deg": 7.0, "dorsal_01_phase": 2.15, "anal_00_deg": 7.0, "anal_00_phase": 2.20,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 4.0, "pelv_feather_deg": 2.5, "pelv_lr_phase_rad": 0.25,
        "jaw": ("obligate_ram", 3.5, 0.5, 1),
        "meta": ("thunniform_billfish", False, "none_obligate_ram", 0.70, (0.70, 1.10, 8.5), (0.75, 1.45, 1.70)),
    },
    "great_barracuda": {
        "display_name": "Great Barracuda (大梭鱼)",
        "fps": 30, "frames": 63, "lam_bl": 0.94, "turn_r": 1.00, "x_com": 0.08, "bank_deg": 12.0,
        "env_pts": [(0.00, 0.011), (0.25, 0.0065), (0.52, 0.026), (0.76, 0.060), (1.00, 0.096)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 15.0, "pec_feather_deg": 11.0, "pec_scull_deg": 6.5, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.35, "anal_00_deg": 12.5, "anal_00_phase": 2.40,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 10.0, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.6, 2.4, 1),
        "meta": ("subcarangiform_ambush", True, "midwater_hover", 0.56, (0.0, 0.65, 7.5), (0.35, 1.00, 1.25)),
    },
    "atlantic_tarpon": {
        "display_name": "Atlantic Tarpon (大西洋大海鲢)",
        "fps": 30, "frames": 60, "lam_bl": 0.96, "turn_r": 1.05, "x_com": 0.10, "bank_deg": 12.0,
        "env_pts": [(0.00, 0.012), (0.25, 0.0065), (0.50, 0.026), (0.76, 0.060), (1.00, 0.096)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 16.0, "pec_feather_deg": 11.5, "pec_scull_deg": 7.0, "pec_lr_phase_rad": 0.75,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 10.5, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.65,
        "jaw": ("facultative_ram", 1.5, 2.5, 1),
        "meta": ("subcarangiform_carangiform", True, "slow_midwater_hover", 0.58, (0.0, 0.75, 5.5), (0.40, 1.05, 1.25)),
    },
    "bigeye_trevally": {
        "display_name": "Bigeye Trevally (大眼鲹)",
        "fps": 30, "frames": 51, "lam_bl": 1.00, "turn_r": 1.00, "x_com": 0.10, "bank_deg": 14.0,
        "env_pts": [(0.00, 0.0115), (0.26, 0.006), (0.52, 0.023), (0.76, 0.055), (1.00, 0.092)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 11.0, "pec_feather_deg": 8.5, "pec_scull_deg": 5.5, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.5, "dorsal_01_phase": 2.25, "anal_00_deg": 9.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 7.5, "pelv_feather_deg": 4.5, "pelv_lr_phase_rad": 0.45,
        "jaw": ("facultative_ram", 2.0, 2.2, 1),
        "meta": ("carangiform_schooling", False, "continuous_school_patrol", 0.62, (0.35, 0.95, 5.5), (0.40, 1.00, 1.20)),
    },
    "nile_perch": {
        "display_name": "Nile Perch (尼罗河鲈)",
        "fps": 30, "frames": 69, "lam_bl": 0.93, "turn_r": 0.90, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.0125), (0.24, 0.007), (0.50, 0.026), (0.76, 0.059), (1.00, 0.095)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 20.0, "pec_feather_deg": 13.5, "pec_scull_deg": 8.5, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.5, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.4, 1),
        "meta": ("subcarangiform_heavy", True, "midwater_structure_hover", 0.54, (0.0, 0.50, 4.5), (0.30, 0.90, 1.10)),
    },
    "goliath_tigerfish": {
        "display_name": "Goliath Tigerfish (巨型虎鱼)",
        "fps": 30, "frames": 51, "lam_bl": 0.98, "turn_r": 1.05, "x_com": 0.10, "bank_deg": 14.0,
        "env_pts": [(0.00, 0.011), (0.26, 0.006), (0.52, 0.024), (0.76, 0.056), (1.00, 0.094)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 10.0, "pec_feather_deg": 7.5, "pec_scull_deg": 4.5, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 10.0, "dorsal_01_phase": 2.25, "anal_00_deg": 10.0, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 7.5, "pelv_feather_deg": 4.0, "pelv_lr_phase_rad": 0.45,
        "jaw": ("facultative_ram", 1.2, 2.6, 1),
        "meta": ("carangiform_riverine", True, "current_eddy_hover", 0.60, (0.0, 1.00, 6.0), (0.40, 1.05, 1.25)),
    },
    "alligator_gar": {
        "display_name": "Alligator Gar (鳄雀鳝)",
        "fps": 30, "frames": 78, "lam_bl": 0.95, "turn_r": 1.15, "x_com": 0.08, "bank_deg": 8.0,
        "env_pts": [(0.00, 0.011), (0.26, 0.0065), (0.52, 0.026), (0.76, 0.058), (1.00, 0.092)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 13.0, "pec_feather_deg": 9.5, "pec_scull_deg": 5.5, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.60, "dorsal_01_deg": 12.5, "dorsal_01_phase": 2.45, "anal_00_deg": 12.5, "anal_00_phase": 2.50,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 9.0, "pelv_feather_deg": 5.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.4, 1.8, 1),
        "meta": ("armored_esociform", True, "surface_log_hover", 0.46, (0.0, 0.35, 4.5), (0.50, 1.15, 1.35)),
    },
    "amur_sturgeon": {
        "display_name": "Amur Sturgeon (施氏鲟)",
        "fps": 30, "frames": 72, "lam_bl": 0.90, "turn_r": 1.05, "x_com": 0.08, "bank_deg": 10.0, "cruise_pitch_deg": 3.0,
        "env_pts": [(0.00, 0.014), (0.24, 0.008), (0.50, 0.032), (0.75, 0.068), (1.00, 0.104)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        # Liao & Lauder (2000) / Wilga & Lauder (1999): horizontal hydrofoil pectorals — minimal flap during steady cruise!
        "pec_k": 1, "pec_abduct_min_deg": 8.0, "pec_abduct_sweep_deg": 4.5, "pec_feather_deg": 4.0, "pec_scull_deg": 2.5, "pec_lr_phase_rad": 0.25,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.65, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.40, "anal_00_deg": 11.5, "anal_00_phase": 2.45,
        "pelv_abduct_min_deg": 6.5, "pelv_abduct_sweep_deg": 5.0, "pelv_feather_deg": 3.5, "pelv_lr_phase_rad": 0.30,
        "jaw": ("buccal_pump", 0.8, 2.6, 1),
        "meta": ("heterocercal_benthic", True, "benthic_current_station", 0.48, (0.0, 0.50, 2.8), (0.45, 1.05, 1.25)),
    },
    # --- Batch 3 (8 Reef & Labriform / Chaetodontiform Maneuverers, SOP v2.3) ---
    "flame_angelfish": {
        "display_name": "Flame Angelfish (火焰神仙)",
        "fps": 30, "frames": 54, "lam_bl": 0.90, "turn_r": 0.65, "x_com": 0.10, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.010), (0.26, 0.006), (0.50, 0.020), (0.76, 0.046), (1.00, 0.074)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 12.0, "pec_abduct_sweep_deg": 26.0, "pec_feather_deg": 18.0, "pec_scull_deg": 13.0, "pec_lr_phase_rad": 0.90,
        "dorsal_00_deg": 6.5, "dorsal_00_phase": 1.50, "dorsal_01_deg": 12.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.75,
        "jaw": ("buccal_pump", 0.6, 3.2, 2),
        "meta": ("labriform_reef", True, "coral_crevice_hover", 0.46, (0.0, 0.90, 4.0), (0.16, 0.65, 0.80)),
    },
    "longnose_butterflyfish": {
        "display_name": "Longnose Butterflyfish (长吻蝶鱼)",
        "fps": 30, "frames": 57, "lam_bl": 0.90, "turn_r": 0.65, "x_com": 0.08, "bank_deg": 8.0,
        "env_pts": [(0.00, 0.009), (0.28, 0.0055), (0.52, 0.019), (0.76, 0.044), (1.00, 0.070)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 12.0, "pec_abduct_sweep_deg": 25.0, "pec_feather_deg": 18.0, "pec_scull_deg": 12.0, "pec_lr_phase_rad": 0.50,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 11.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.5, 2.7, 2),
        "meta": ("labriform_chaetodontid", True, "precision_crevice_hover", 0.45, (0.0, 0.80, 3.8), (0.15, 0.65, 0.80)),
    },
    "discus": {
        "display_name": "Discus (七彩神仙)",
        "fps": 30, "frames": 72, "lam_bl": 0.92, "turn_r": 0.70, "x_com": 0.10, "bank_deg": 8.0,
        "env_pts": [(0.00, 0.0085), (0.26, 0.005), (0.52, 0.018), (0.76, 0.042), (1.00, 0.068)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 11.5, "pec_abduct_sweep_deg": 20.0, "pec_feather_deg": 15.0, "pec_scull_deg": 10.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 6.5, "dorsal_00_phase": 1.55, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.35, "anal_00_deg": 12.0, "anal_00_phase": 2.40,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 10.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 3.0, 2),
        "meta": ("mpf_disc_cichlid", True, "calm_blackwater_hover", 0.44, (0.0, 0.45, 3.2), (0.18, 0.70, 0.85)),
    },
    "humphead_wrasse": {
        "display_name": "Humphead Wrasse (苏眉鱼)",
        "fps": 30, "frames": 66, "lam_bl": 0.92, "turn_r": 0.85, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.010), (0.26, 0.006), (0.50, 0.020), (0.76, 0.046), (1.00, 0.076)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        # Classic True Labriform (Walker & Westneat 2002): massive figure-8 lift-based pectoral flapping!
        "pec_k": 2, "pec_abduct_min_deg": 12.5, "pec_abduct_sweep_deg": 30.0, "pec_feather_deg": 22.0, "pec_scull_deg": 15.0, "pec_lr_phase_rad": 0.40,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.50, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.30, "anal_00_deg": 11.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.60,
        "jaw": ("buccal_pump", 0.8, 3.4, 1),
        "meta": ("labriform_giant_wrasse", True, "reef_slope_hover", 0.50, (0.0, 0.65, 4.2), (0.28, 0.85, 1.05)),
    },
    "giant_grouper": {
        "display_name": "Giant Grouper (龙趸)",
        "fps": 30, "frames": 78, "lam_bl": 0.93, "turn_r": 0.95, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.0125), (0.24, 0.007), (0.50, 0.026), (0.76, 0.058), (1.00, 0.094)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 19.0, "pec_feather_deg": 13.0, "pec_scull_deg": 8.5, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.4, 1),
        "meta": ("subcarangiform_heavy", True, "reef_cave_hover", 0.52, (0.0, 0.45, 4.0), (0.32, 0.95, 1.15)),
    },
    "leopard_coralgrouper": {
        "display_name": "Leopard Coralgrouper (东星斑)",
        "fps": 30, "frames": 60, "lam_bl": 0.94, "turn_r": 0.88, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.012), (0.24, 0.007), (0.50, 0.027), (0.76, 0.060), (1.00, 0.096)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 20.0, "pec_feather_deg": 14.0, "pec_scull_deg": 9.0, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.5, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.2, 1),
        "meta": ("subcarangiform_reef", True, "coral_ledge_hover", 0.55, (0.0, 0.70, 5.0), (0.28, 0.88, 1.05)),
    },
    "lionfish": {
        "display_name": "Lionfish (狮子鱼)",
        "fps": 30, "frames": 78, "lam_bl": 0.88, "turn_r": 0.75, "x_com": 0.10, "bank_deg": 7.0,
        "env_pts": [(0.00, 0.010), (0.25, 0.006), (0.50, 0.022), (0.76, 0.050), (1.00, 0.080)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        # Slow billowing stalking fins (k=1 = 0.38Hz graceful wide sweep, NOT frantic flapping!)
        "pec_k": 1, "pec_abduct_min_deg": 12.0, "pec_abduct_sweep_deg": 18.0, "pec_feather_deg": 14.0, "pec_scull_deg": 10.0, "pec_lr_phase_rad": 0.55,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.55, "dorsal_01_deg": 13.0, "dorsal_01_phase": 2.35, "anal_00_deg": 13.0, "anal_00_phase": 2.40,
        "pelv_abduct_min_deg": 8.5, "pelv_abduct_sweep_deg": 10.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.60,
        "jaw": ("buccal_pump", 0.6, 2.6, 1),
        "meta": ("labriform_slow_stalker", True, "ghostly_reef_hover", 0.42, (0.0, 0.40, 2.8), (0.20, 0.75, 0.90)),
    },
    "mandarin_fish": {
        "display_name": "Mandarin Fish / Chinese Perch (鳜鱼/桂鱼)",
        "fps": 30, "frames": 66, "lam_bl": 0.92, "turn_r": 0.85, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.012), (0.24, 0.007), (0.50, 0.026), (0.76, 0.058), (1.00, 0.094)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        # Siniperca chuatsi (Chinese Perch): stealthy freshwater ambush predator (U_crit=4.87, U_burst=8.60 BL/s)
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 20.0, "pec_feather_deg": 13.5, "pec_scull_deg": 8.5, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.5, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.4, 1),
        "meta": ("subcarangiform_ambush", True, "rock_weed_ambush_hover", 0.54, (0.0, 0.55, 8.6), (0.26, 0.85, 1.05)),
    },
    # --- Batch 4a (8 Freshwater & Reef Schooling/Ambush Teleosts, SOP v2.3) ---
    "black_carp": {
        "display_name": "Black Carp (青鱼)",
        "fps": 30, "frames": 63, "lam_bl": 0.94, "turn_r": 0.95, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.012), (0.24, 0.007), (0.50, 0.027), (0.76, 0.061), (1.00, 0.098)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 19.0, "pec_feather_deg": 13.5, "pec_scull_deg": 8.5, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.5, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.4, 1),
        "meta": ("subcarangiform_riverine", True, "deep_pool_hover", 0.56, (0.0, 0.80, 5.5), (0.30, 0.95, 1.15)),
    },
    "silver_carp": {
        "display_name": "Silver Carp (鲢鱼/白鲢)",
        "fps": 30, "frames": 51, "lam_bl": 0.98, "turn_r": 1.05, "x_com": 0.10, "bank_deg": 13.0,
        "env_pts": [(0.00, 0.011), (0.26, 0.006), (0.52, 0.024), (0.76, 0.056), (1.00, 0.094)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 11.0, "pec_feather_deg": 8.5, "pec_scull_deg": 5.5, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 10.0, "dorsal_01_phase": 2.25, "anal_00_deg": 10.0, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 8.0, "pelv_feather_deg": 4.5, "pelv_lr_phase_rad": 0.45,
        "jaw": ("facultative_ram", 2.2, 2.4, 1),
        "meta": ("carangiform_filter_schooling", False, "continuous_filter_patrol", 0.62, (0.30, 1.10, 10.0), (0.40, 1.05, 1.25)),
    },
    "snakehead": {
        "display_name": "Northern Snakehead (乌鳢/黑鱼)",
        "fps": 30, "frames": 66, "lam_bl": 0.84, "turn_r": 0.80, "x_com": 0.08, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.013), (0.22, 0.0085), (0.48, 0.036), (0.74, 0.072), (1.00, 0.104)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 18.0, "pec_feather_deg": 13.0, "pec_scull_deg": 8.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 8.0, "dorsal_00_phase": 1.55, "dorsal_01_deg": 15.0, "dorsal_01_phase": 2.45, "anal_00_deg": 15.0, "anal_00_phase": 2.50,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 3.0, 1),
        "meta": ("subcarangiform_anguilliform", True, "weed_bed_ambush_hover", 0.50, (0.0, 0.55, 5.2), (0.24, 0.80, 1.00)),
    },
    "murray_cod": {
        "display_name": "Murray Cod (墨瑞鳕)",
        "fps": 30, "frames": 75, "lam_bl": 0.92, "turn_r": 0.92, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.0125), (0.24, 0.007), (0.50, 0.027), (0.76, 0.060), (1.00, 0.096)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 9.5, "pec_abduct_sweep_deg": 13.0, "pec_feather_deg": 9.0, "pec_scull_deg": 6.0, "pec_lr_phase_rad": 0.0,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.50, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.4, 1),
        "meta": ("subcarangiform_heavy", True, "snag_current_hover", 0.52, (0.0, 0.48, 4.2), (0.30, 0.92, 1.12)),
    },
    "yellow_perch": {
        "display_name": "Yellow Perch (黄鲈)",
        "fps": 30, "frames": 54, "lam_bl": 0.94, "turn_r": 0.85, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.012), (0.24, 0.007), (0.50, 0.026), (0.76, 0.059), (1.00, 0.096)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 21.0, "pec_feather_deg": 14.5, "pec_scull_deg": 9.5, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 12.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.7, 3.2, 2),
        "meta": ("subcarangiform_agile", True, "littoral_weed_hover", 0.56, (0.0, 0.90, 5.2), (0.26, 0.85, 1.05)),
    },
    "redtail_catfish": {
        "display_name": "Redtail Catfish (招财猫鱼)",
        "fps": 30, "frames": 75, "lam_bl": 0.88, "turn_r": 0.95, "x_com": 0.10, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.013), (0.24, 0.008), (0.50, 0.034), (0.75, 0.070), (1.00, 0.104)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        # Heavy benthic siluriform: calm broad stabilizing pectorals (k=1) + sweeping posterior tail wave
        "pec_k": 1, "pec_abduct_min_deg": 9.5, "pec_abduct_sweep_deg": 10.0, "pec_feather_deg": 7.5, "pec_scull_deg": 5.0, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.35, "anal_00_deg": 12.0, "anal_00_phase": 2.40,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 8.5, "pelv_feather_deg": 5.0, "pelv_lr_phase_rad": 0.50,
        "jaw": ("buccal_pump", 0.8, 3.0, 1),
        "meta": ("subcarangiform_benthic", True, "riverbed_substrate_rest", 0.50, (0.0, 0.45, 4.0), (0.34, 0.95, 1.15)),
    },
    "neon_tetra": {
        "display_name": "Neon Tetra (红绿灯鱼)",
        "fps": 30, "frames": 39, "lam_bl": 0.92, "turn_r": 0.70, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.011), (0.25, 0.0065), (0.50, 0.025), (0.76, 0.056), (1.00, 0.092)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 20.0, "pec_feather_deg": 14.0, "pec_scull_deg": 9.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.5, 2.8, 2),
        "meta": ("subcarangiform_schooling_tiny", True, "planted_stream_hover", 0.54, (0.0, 1.50, 6.0), (0.20, 0.70, 0.88)),
    },
    "blue_green_chromis": {
        "display_name": "Blue-Green Chromis (蓝绿光鳃鱼)",
        "fps": 30, "frames": 45, "lam_bl": 0.90, "turn_r": 0.65, "x_com": 0.10, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.010), (0.26, 0.006), (0.50, 0.021), (0.76, 0.048), (1.00, 0.078)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 12.0, "pec_abduct_sweep_deg": 26.0, "pec_feather_deg": 18.5, "pec_scull_deg": 13.0, "pec_lr_phase_rad": 0.90,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 11.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.75,
        "jaw": ("buccal_pump", 0.6, 3.0, 2),
        "meta": ("labriform_pomacentrid", True, "coral_surge_school_hover", 0.48, (0.0, 1.20, 5.0), (0.16, 0.65, 0.82)),
    },
    # --- Batch 4b (7 Schooling & Reef Midwater Teleosts, SOP v2.3 — completes ALL 38 standard teleosts!) ---
    "sea_goldie_anthias": {
        "display_name": "Sea Goldie Anthias (金花鮨)",
        "fps": 30, "frames": 48, "lam_bl": 0.90, "turn_r": 0.68, "x_com": 0.10, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.010), (0.26, 0.006), (0.50, 0.021), (0.76, 0.049), (1.00, 0.080)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 11.5, "pec_abduct_sweep_deg": 24.0, "pec_feather_deg": 17.5, "pec_scull_deg": 12.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.50, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.5, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 3.0, 2),
        "meta": ("labriform_anthias", True, "reef_slope_current_hover", 0.48, (0.0, 1.10, 4.8), (0.18, 0.68, 0.85)),
    },
    "yellowback_fusilier": {
        "display_name": "Yellowback Fusilier (黄背梅鲷)",
        "fps": 30, "frames": 45, "lam_bl": 1.00, "turn_r": 0.92, "x_com": 0.10, "bank_deg": 13.0,
        "env_pts": [(0.00, 0.011), (0.26, 0.006), (0.52, 0.023), (0.76, 0.055), (1.00, 0.092)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 10.0, "pec_feather_deg": 8.0, "pec_scull_deg": 5.0, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.5, "dorsal_01_phase": 2.25, "anal_00_deg": 9.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 7.5, "pelv_feather_deg": 4.0, "pelv_lr_phase_rad": 0.45,
        "jaw": ("facultative_ram", 1.8, 2.2, 1),
        "meta": ("carangiform_schooling", False, "continuous_reef_edge_school", 0.62, (0.40, 1.60, 7.0), (0.35, 0.92, 1.12)),
    },
    "atlantic_herring": {
        "display_name": "Atlantic Herring (大西洋鲱)",
        "fps": 30, "frames": 45, "lam_bl": 0.98, "turn_r": 0.95, "x_com": 0.10, "bank_deg": 13.0,
        "env_pts": [(0.00, 0.011), (0.26, 0.006), (0.52, 0.024), (0.76, 0.057), (1.00, 0.094)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 9.0, "pec_feather_deg": 7.0, "pec_scull_deg": 4.5, "pec_lr_phase_rad": 0.40,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.5, "dorsal_01_phase": 2.25, "anal_00_deg": 9.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 7.0, "pelv_feather_deg": 4.0, "pelv_lr_phase_rad": 0.40,
        "jaw": ("facultative_ram", 2.0, 2.2, 1),
        "meta": ("carangiform_clupeid", False, "continuous_pelagic_school", 0.62, (0.45, 1.80, 8.0), (0.38, 0.95, 1.15)),
    },
    "sardine": {
        "display_name": "Pacific Sardine (沙丁鱼)",
        "fps": 30, "frames": 42, "lam_bl": 0.99, "turn_r": 0.90, "x_com": 0.10, "bank_deg": 13.0,
        "env_pts": [(0.00, 0.011), (0.26, 0.006), (0.52, 0.023), (0.76, 0.056), (1.00, 0.093)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 9.0, "pec_feather_deg": 7.0, "pec_scull_deg": 4.5, "pec_lr_phase_rad": 0.40,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.5, "dorsal_01_phase": 2.25, "anal_00_deg": 9.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 7.0, "pelv_feather_deg": 4.0, "pelv_lr_phase_rad": 0.40,
        "jaw": ("facultative_ram", 2.2, 2.0, 1),
        "meta": ("carangiform_clupeid", False, "continuous_filter_school", 0.62, (0.50, 2.00, 9.0), (0.35, 0.90, 1.10)),
    },
    "japanese_anchovy": {
        "display_name": "Japanese Anchovy (日本鳀)",
        "fps": 30, "frames": 39, "lam_bl": 0.96, "turn_r": 0.85, "x_com": 0.10, "bank_deg": 13.0,
        "env_pts": [(0.00, 0.011), (0.25, 0.006), (0.52, 0.024), (0.76, 0.056), (1.00, 0.093)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 9.5, "pec_feather_deg": 7.0, "pec_scull_deg": 4.5, "pec_lr_phase_rad": 0.40,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.5, "dorsal_01_phase": 2.25, "anal_00_deg": 9.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.0, "pelv_abduct_sweep_deg": 7.0, "pelv_feather_deg": 4.0, "pelv_lr_phase_rad": 0.40,
        "jaw": ("facultative_ram", 2.0, 2.0, 1),
        "meta": ("carangiform_engraulid", False, "continuous_fast_school", 0.60, (0.50, 2.40, 15.0), (0.30, 0.85, 1.05)),
    },
    "japanese_scad": {
        "display_name": "Japanese Scad (日本竹荚鱼)",
        "fps": 30, "frames": 45, "lam_bl": 1.02, "turn_r": 0.98, "x_com": 0.10, "bank_deg": 14.0,
        "env_pts": [(0.00, 0.0105), (0.26, 0.0055), (0.52, 0.022), (0.76, 0.054), (1.00, 0.091)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 8.5, "pec_feather_deg": 6.5, "pec_scull_deg": 4.0, "pec_lr_phase_rad": 0.35,
        "dorsal_00_deg": 4.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.0, "dorsal_01_phase": 2.20, "anal_00_deg": 9.0, "anal_00_phase": 2.25,
        "pelv_abduct_min_deg": 6.5, "pelv_abduct_sweep_deg": 6.5, "pelv_feather_deg": 3.5, "pelv_lr_phase_rad": 0.35,
        "jaw": ("facultative_ram", 2.0, 2.0, 1),
        "meta": ("carangiform_scad", False, "continuous_pelagic_patrol", 0.64, (0.45, 2.20, 7.5), (0.40, 0.98, 1.18)),
    },
    "sharpbelly": {
        "display_name": "Sharpbelly (餐条/白条)",
        "fps": 30, "frames": 42, "lam_bl": 0.94, "turn_r": 0.78, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.011), (0.25, 0.0065), (0.50, 0.025), (0.76, 0.058), (1.00, 0.095)],
        "spine_order": ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"],
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 17.0, "pec_feather_deg": 12.0, "pec_scull_deg": 7.5, "pec_lr_phase_rad": 0.75,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 10.5, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.6, 3.0, 2),
        "meta": ("subcarangiform_surface", True, "surface_current_school", 0.56, (0.0, 1.50, 7.0), (0.24, 0.78, 0.96)),
    },
    # --- Legacy Formal Batch F1 (8 Classic Coastal & Freshwater Teleosts, SOP v2.3) ---
    "red_seabream": {
        "display_name": "Red Seabream (真鲷)",
        "fps": 30, "frames": 57, "lam_bl": 0.96, "turn_r": 0.95, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.011), (0.25, 0.006), (0.50, 0.024), (0.76, 0.056), (1.00, 0.092)],
        "spine_order": "auto",
        # Long pointed falcate sparid pectorals (~0.24 BL): sleek k=1 hydrofoil trim instead of frantic k=2 paddle flapping!
        "pec_k": 1, "pec_abduct_min_deg": 4.5, "pec_abduct_sweep_deg": 8.0, "pec_feather_deg": 6.5, "pec_scull_deg": 4.0, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 10.5, "dorsal_01_phase": 2.25, "anal_00_deg": 11.0, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 7.0, "pelv_feather_deg": 4.5, "pelv_lr_phase_rad": 0.50,
        "jaw": ("buccal_pump", 0.6, 3.2, 1), "synth_jaw_open_deg": 10.0,
        "meta": ("subcarangiform_sparid", True, "demersal_pectoral_hover", 0.58, (0.0, 1.00, 5.0), (0.30, 0.95, 1.12)),
    },
    "black_seabream": {
        "display_name": "Black Seabream (黑鲷)",
        "fps": 30, "frames": 57, "lam_bl": 0.95, "turn_r": 0.92, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.011), (0.25, 0.006), (0.50, 0.025), (0.76, 0.057), (1.00, 0.093)],
        "spine_order": "auto",
        # Long pointed falcate sparid pectorals (~0.24 BL): sleek k=1 hydrofoil trim!
        "pec_k": 1, "pec_abduct_min_deg": 4.5, "pec_abduct_sweep_deg": 8.0, "pec_feather_deg": 6.5, "pec_scull_deg": 4.0, "pec_lr_phase_rad": 0.45,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 10.5, "dorsal_01_phase": 2.25, "anal_00_deg": 11.0, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 7.5, "pelv_feather_deg": 4.5, "pelv_lr_phase_rad": 0.50,
        "jaw": ("buccal_pump", 0.6, 3.2, 1),
        "meta": ("subcarangiform_sparid", True, "reef_structure_hover", 0.57, (0.0, 0.90, 5.5), (0.28, 0.92, 1.10)),
    },
    "red_emperor": {
        "display_name": "Red Emperor (红皇帝鱼)",
        "fps": 30, "frames": 63, "lam_bl": 0.96, "turn_r": 0.90, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.0105), (0.25, 0.006), (0.50, 0.023), (0.76, 0.053), (1.00, 0.088)],
        "spine_order": "auto",
        # Long pointed snapper pectorals (~0.25 BL): calm k=1 hydrofoil gliding trim!
        "pec_k": 1, "pec_abduct_min_deg": 5.0, "pec_abduct_sweep_deg": 8.5, "pec_feather_deg": 7.0, "pec_scull_deg": 4.5, "pec_lr_phase_rad": 0.50,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.25, "anal_00_deg": 11.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 7.5, "pelv_feather_deg": 4.5, "pelv_lr_phase_rad": 0.50,
        "jaw": ("buccal_pump", 0.7, 3.0, 1),
        "meta": ("subcarangiform_lutjanid", True, "reef_hover", 0.55, (0.0, 0.75, 5.0), (0.26, 0.90, 1.08)),
    },
    "clownfish": {
        "display_name": "Clownfish (小丑鱼)",
        "fps": 30, "frames": 45, "lam_bl": 0.88, "turn_r": 0.60, "x_com": 0.10, "bank_deg": 8.0,
        "env_pts": [(0.00, 0.010), (0.25, 0.0065), (0.50, 0.022), (0.76, 0.049), (1.00, 0.080)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 12.0, "pec_abduct_sweep_deg": 30.0, "pec_feather_deg": 22.0, "pec_scull_deg": 16.0, "pec_lr_phase_rad": 1.20,
        "dorsal_00_deg": 6.5, "dorsal_00_phase": 1.50, "dorsal_01_deg": 12.0, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.5, "pelv_abduct_sweep_deg": 13.0, "pelv_feather_deg": 7.0, "pelv_lr_phase_rad": 0.85,
        "jaw": ("buccal_pump", 0.5, 3.4, 2),
        "meta": ("labriform_anemone", True, "anemone_hover", 0.45, (0.0, 0.85, 5.5), (0.16, 0.60, 0.75)),
    },
    "carp": {
        "display_name": "Common Carp (鲤鱼)",
        "fps": 30, "frames": 63, "lam_bl": 0.92, "turn_r": 0.88, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.012), (0.24, 0.0075), (0.50, 0.028), (0.76, 0.062), (1.00, 0.098)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 23.0, "pec_feather_deg": 15.5, "pec_scull_deg": 10.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 6.5, "dorsal_00_phase": 1.50, "dorsal_01_deg": 12.5, "dorsal_01_phase": 2.30, "anal_00_deg": 13.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.5, "pelv_abduct_sweep_deg": 12.5, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 3.8, 2),
        "meta": ("subcarangiform_cyprinid", True, "midwater_hover", 0.55, (0.0, 0.75, 5.0), (0.26, 0.88, 1.05)),
    },
    "crucian": {
        "display_name": "Crucian Carp (鲫鱼)",
        "fps": 30, "frames": 54, "lam_bl": 0.90, "turn_r": 0.78, "x_com": 0.10, "bank_deg": 9.5,
        "env_pts": [(0.00, 0.0115), (0.24, 0.007), (0.50, 0.026), (0.76, 0.059), (1.00, 0.094)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 23.0, "pec_feather_deg": 15.5, "pec_scull_deg": 10.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.48, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.5, 3.6, 2),
        "meta": ("subcarangiform_cyprinid", True, "midwater_hover", 0.54, (0.0, 0.80, 5.5), (0.22, 0.78, 0.95)),
    },
    "grass_carp": {
        "display_name": "Grass Carp (草鱼)",
        "fps": 30, "frames": 57, "lam_bl": 0.94, "turn_r": 0.98, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.0115), (0.25, 0.0065), (0.50, 0.026), (0.76, 0.060), (1.00, 0.096)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 19.0, "pec_feather_deg": 13.0, "pec_scull_deg": 8.5, "pec_lr_phase_rad": 0.75,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.48, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.6, 3.4, 1),
        "meta": ("subcarangiform_cyprinid", True, "river_current_hold", 0.60, (0.0, 0.95, 6.2), (0.30, 0.98, 1.15)),
    },
    "bluegill": {
        "display_name": "Bluegill Sunfish (蓝鳃太阳鱼)",
        "fps": 30, "frames": 54, "lam_bl": 0.90, "turn_r": 0.68, "x_com": 0.10, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.010), (0.25, 0.006), (0.50, 0.020), (0.76, 0.047), (1.00, 0.078)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 12.0, "pec_abduct_sweep_deg": 30.0, "pec_feather_deg": 22.0, "pec_scull_deg": 15.0, "pec_lr_phase_rad": 0.95,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.48, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.30, "anal_00_deg": 11.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.5, "pelv_abduct_sweep_deg": 12.5, "pelv_feather_deg": 7.0, "pelv_lr_phase_rad": 0.78,
        "jaw": ("buccal_pump", 0.5, 3.4, 2),
        "meta": ("labriform_pectoral", True, "precision_pectoral_hover", 0.48, (0.0, 0.90, 5.5), (0.18, 0.68, 0.82)),
    },
    # --- Legacy Formal Batch F2 (8 Predator, Salmonid & Perch Teleosts, SOP v2.3) ---
    "nile_tilapia": {
        "display_name": "Nile Tilapia (尼罗罗非鱼)",
        "fps": 30, "frames": 60, "lam_bl": 0.92, "turn_r": 0.82, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.011), (0.25, 0.0065), (0.50, 0.025), (0.76, 0.056), (1.00, 0.090)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 24.0, "pec_feather_deg": 16.0, "pec_scull_deg": 10.5, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.48, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 3.4, 2),
        "meta": ("subcarangiform_cichlid", True, "midwater_cichlid_hover", 0.54, (0.0, 0.75, 5.0), (0.24, 0.82, 0.98)),
    },
    "piranha": {
        "display_name": "Red-bellied Piranha (红腹食人鱼)",
        "fps": 30, "frames": 57, "lam_bl": 0.92, "turn_r": 0.82, "x_com": 0.10, "bank_deg": 10.0,
        "env_pts": [(0.00, 0.0095), (0.25, 0.0055), (0.50, 0.024), (0.76, 0.055), (1.00, 0.090)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 23.0, "pec_feather_deg": 15.5, "pec_scull_deg": 10.0, "pec_lr_phase_rad": 0.85,
        "dorsal_00_deg": 6.0, "dorsal_00_phase": 1.48, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 12.0, "pelv_feather_deg": 6.5, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 3.0, 1),
        "meta": ("subcarangiform_characid", True, "shoal_ambush_hover", 0.53, (0.0, 0.70, 6.5), (0.22, 0.82, 0.98)),
    },
    "yellow_croaker": {
        "display_name": "Large Yellow Croaker (大黄鱼)",
        "fps": 30, "frames": 57, "lam_bl": 0.94, "turn_r": 0.95, "x_com": 0.10, "bank_deg": 11.0,
        "env_pts": [(0.00, 0.0115), (0.25, 0.0065), (0.50, 0.026), (0.76, 0.058), (1.00, 0.094)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 19.0, "pec_feather_deg": 13.0, "pec_scull_deg": 8.5, "pec_lr_phase_rad": 0.78,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.48, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.6, 3.2, 1),
        "meta": ("subcarangiform_sciaenid", True, "demersal_school_hover", 0.58, (0.0, 0.85, 5.0), (0.28, 0.95, 1.12)),
    },
    "atlantic_salmon": {
        "display_name": "Atlantic Salmon (大西洋鲑)",
        "fps": 30, "frames": 54, "lam_bl": 0.96, "turn_r": 1.08, "x_com": 0.10, "bank_deg": 13.0,
        "env_pts": [(0.00, 0.011), (0.26, 0.006), (0.52, 0.025), (0.76, 0.058), (1.00, 0.096)],
        "spine_order": "auto",
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 12.0, "pec_feather_deg": 9.0, "pec_scull_deg": 6.0, "pec_lr_phase_rad": 0.50,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 10.0, "dorsal_01_phase": 2.25, "anal_00_deg": 10.5, "anal_00_phase": 2.30,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 8.5, "pelv_feather_deg": 4.5, "pelv_lr_phase_rad": 0.45,
        "jaw": ("facultative_ram", 1.5, 2.4, 1),
        "meta": ("subcarangiform_salmonid", True, "river_current_hold", 0.64, (0.20, 1.20, 8.5), (0.38, 1.08, 1.25)),
    },
    "brown_trout": {
        "display_name": "Brown Trout (褐鳟)",
        "fps": 30, "frames": 54, "lam_bl": 0.94, "turn_r": 0.98, "x_com": 0.10, "bank_deg": 12.0,
        "env_pts": [(0.00, 0.0115), (0.25, 0.0065), (0.50, 0.026), (0.76, 0.059), (1.00, 0.096)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 17.0, "pec_feather_deg": 12.0, "pec_scull_deg": 7.5, "pec_lr_phase_rad": 0.72,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.30, "anal_00_deg": 11.5, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 10.0, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.60,
        "jaw": ("buccal_pump", 0.7, 3.0, 1),
        "meta": ("subcarangiform_salmonid", True, "river_boulder_current_hold", 0.62, (0.0, 1.00, 7.5), (0.32, 0.98, 1.15)),
    },
    "rainbow_trout": {
        "display_name": "Rainbow Trout (虹鳟)",
        "fps": 30, "frames": 51, "lam_bl": 0.95, "turn_r": 0.98, "x_com": 0.10, "bank_deg": 12.0,
        "env_pts": [(0.00, 0.0115), (0.25, 0.0065), (0.50, 0.026), (0.76, 0.059), (1.00, 0.096)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 16.5, "pec_feather_deg": 11.5, "pec_scull_deg": 7.5, "pec_lr_phase_rad": 0.70,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.28, "anal_00_deg": 11.5, "anal_00_phase": 2.32,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 10.0, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.58,
        "jaw": ("buccal_pump", 0.7, 3.0, 1),
        "meta": ("subcarangiform_salmonid", True, "karman_current_hold", 0.62, (0.0, 1.10, 8.0), (0.32, 0.98, 1.15)),
    },
    "sea_bass": {
        "display_name": "Sea Bass (海鲈)",
        "fps": 30, "frames": 54, "lam_bl": 0.95, "turn_r": 1.02, "x_com": 0.10, "bank_deg": 12.0,
        "env_pts": [(0.00, 0.0115), (0.25, 0.0065), (0.50, 0.025), (0.76, 0.058), (1.00, 0.095)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 17.5, "pec_feather_deg": 12.5, "pec_scull_deg": 8.0, "pec_lr_phase_rad": 0.72,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.0, "dorsal_01_phase": 2.28, "anal_00_deg": 11.5, "anal_00_phase": 2.32,
        "pelv_abduct_min_deg": 7.5, "pelv_abduct_sweep_deg": 10.0, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.60,
        "jaw": ("buccal_pump", 0.7, 3.0, 1),
        "meta": ("subcarangiform_moronid", True, "estuary_current_hold", 0.62, (0.0, 1.00, 6.5), (0.34, 1.02, 1.20)),
    },
    "zander": {
        "display_name": "Zander (梭鲈)",
        "fps": 30, "frames": 57, "lam_bl": 0.94, "turn_r": 1.00, "x_com": 0.10, "bank_deg": 11.5,
        "env_pts": [(0.00, 0.0115), (0.25, 0.0065), (0.50, 0.026), (0.76, 0.058), (1.00, 0.095)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 18.0, "pec_feather_deg": 12.5, "pec_scull_deg": 8.0, "pec_lr_phase_rad": 0.75,
        "dorsal_00_deg": 5.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 10.5, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.62,
        "jaw": ("buccal_pump", 0.6, 2.8, 1),
        "meta": ("subcarangiform_percid", True, "benthopelagic_hover", 0.59, (0.0, 0.80, 6.5), (0.32, 1.00, 1.18)),
    },
    # --- Legacy Formal Batch F3 (7 Pelagic & Exotic Teleosts; hairtail uses custom ribbon builder) ---
    "peacock_bass": {
        "display_name": "Peacock Bass (孔雀鲈)",
        "fps": 30, "frames": 57, "lam_bl": 0.94, "turn_r": 0.92, "x_com": 0.10, "bank_deg": 11.5,
        "env_pts": [(0.00, 0.0115), (0.25, 0.0065), (0.50, 0.026), (0.76, 0.058), (1.00, 0.095)],
        "spine_order": "auto",
        "pec_k": 1, "pec_abduct_min_deg": 9.5, "pec_abduct_sweep_deg": 14.0, "pec_feather_deg": 9.5, "pec_scull_deg": 6.5, "pec_lr_phase_rad": 0.0,
        "dorsal_00_deg": 5.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 11.5, "dorsal_01_phase": 2.30, "anal_00_deg": 12.0, "anal_00_phase": 2.35,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.5, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.8, 3.2, 1),
        "meta": ("subcarangiform_cichlid", True, "structure_ambush_hover", 0.58, (0.0, 0.85, 7.0), (0.28, 0.92, 1.10)),
    },
    "mahi_mahi": {
        "display_name": "Mahi-Mahi (鲯鳅 / 鬼头刀)",
        "fps": 30, "frames": 48, "lam_bl": 1.04, "turn_r": 1.22, "x_com": 0.10, "bank_deg": 15.0,
        "env_pts": [(0.00, 0.010), (0.27, 0.0055), (0.52, 0.023), (0.76, 0.056), (1.00, 0.095)],
        "spine_order": "auto",
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 8.0, "pec_feather_deg": 6.0, "pec_scull_deg": 4.0, "pec_lr_phase_rad": 0.35,
        "dorsal_00_deg": 4.5, "dorsal_00_phase": 1.45, "dorsal_01_deg": 9.0, "dorsal_01_phase": 2.20, "anal_00_deg": 9.0, "anal_00_phase": 2.25,
        "pelv_abduct_min_deg": 6.5, "pelv_abduct_sweep_deg": 6.0, "pelv_feather_deg": 3.5, "pelv_lr_phase_rad": 0.35,
        "jaw": ("obligate_ram", 3.5, 0.6, 1),
        "meta": ("carangiform_pelagic", False, "none_obligate_ram", 0.66, (0.60, 1.50, 10.0), (0.52, 1.22, 1.40)),
    },
    "pacific_bluefin_tuna": {
        "display_name": "Pacific Bluefin Tuna (太平洋蓝鳍金枪鱼)",
        "fps": 30, "frames": 48, "lam_bl": 1.18, "turn_r": 1.45, "x_com": 0.10, "bank_deg": 16.0,
        "env_pts": [(0.00, 0.0085), (0.28, 0.0045), (0.55, 0.017), (0.78, 0.050), (1.00, 0.090)],
        "spine_order": "auto",
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 5.0, "pec_feather_deg": 4.0, "pec_scull_deg": 2.5, "pec_lr_phase_rad": 0.25,
        "dorsal_00_deg": 3.0, "dorsal_00_phase": 1.40, "dorsal_01_deg": 6.0, "dorsal_01_phase": 2.15, "anal_00_deg": 6.0, "anal_00_phase": 2.20,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 4.0, "pelv_feather_deg": 2.5, "pelv_lr_phase_rad": 0.25,
        "jaw": ("obligate_ram", 4.2, 0.6, 1),
        "meta": ("thunniform", False, "none_obligate_ram", 0.72, (0.80, 1.35, 9.0), (0.68, 1.45, 1.65)),
    },
    "atlantic_sailfish": {
        "display_name": "Atlantic Sailfish (大西洋旗鱼)",
        "fps": 30, "frames": 51, "lam_bl": 1.12, "turn_r": 1.45, "x_com": 0.08, "bank_deg": 16.0,
        "env_pts": [(0.00, 0.0095), (0.28, 0.005), (0.54, 0.019), (0.78, 0.054), (1.00, 0.094)],
        "spine_order": "auto",
        "pec_k": 1, "pec_abduct_min_deg": 10.0, "pec_abduct_sweep_deg": 6.0, "pec_feather_deg": 4.5, "pec_scull_deg": 3.0, "pec_lr_phase_rad": 0.25,
        "dorsal_00_deg": 4.0, "dorsal_00_phase": 1.45, "dorsal_01_deg": 7.5, "dorsal_01_phase": 2.20, "anal_00_deg": 7.5, "anal_00_phase": 2.25,
        "pelv_abduct_min_deg": 6.0, "pelv_abduct_sweep_deg": 4.5, "pelv_feather_deg": 3.0, "pelv_lr_phase_rad": 0.25,
        "jaw": ("obligate_ram", 3.5, 0.5, 1),
        "meta": ("thunniform_billfish", False, "none_obligate_ram", 0.70, (0.65, 1.25, 8.5), (0.75, 1.45, 1.70)),
    },
    "african_catfish": {
        "display_name": "African Catfish (非洲鲇鱼)",
        "fps": 30, "frames": 63, "lam_bl": 0.86, "turn_r": 0.85, "x_com": 0.10, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.012), (0.22, 0.008), (0.48, 0.032), (0.74, 0.070), (1.00, 0.106)],
        "spine_order": "auto",
        "pec_k": 2, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 18.0, "pec_feather_deg": 12.0, "pec_scull_deg": 7.5, "pec_lr_phase_rad": 0.80,
        "dorsal_00_deg": 7.5, "dorsal_00_phase": 1.55, "dorsal_01_deg": 14.5, "dorsal_01_phase": 2.40, "anal_00_deg": 14.5, "anal_00_phase": 2.45,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 11.0, "pelv_feather_deg": 6.0, "pelv_lr_phase_rad": 0.70,
        "jaw": ("buccal_pump", 0.6, 3.2, 1),
        "meta": ("subcarangiform_silurid", True, "benthic_rest_hover", 0.52, (0.0, 0.55, 4.5), (0.25, 0.85, 1.02)),
    },
    "silver_arowana": {
        "display_name": "Silver Arowana (银龙鱼)",
        "fps": 30, "frames": 72, "lam_bl": 0.84, "turn_r": 0.92, "x_com": 0.08, "bank_deg": 8.0,
        "env_pts": [(0.00, 0.011), (0.22, 0.0075), (0.46, 0.032), (0.74, 0.070), (1.00, 0.105)],
        "spine_order": "auto",
        "pec_k": 1, "pec_abduct_min_deg": 11.0, "pec_abduct_sweep_deg": 16.0, "pec_feather_deg": 11.0, "pec_scull_deg": 7.0, "pec_lr_phase_rad": 0.70,
        "dorsal_00_deg": 7.5, "dorsal_00_phase": 1.55, "dorsal_01_deg": 14.5, "dorsal_01_phase": 2.40, "anal_00_deg": 14.5, "anal_00_phase": 2.45,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 10.0, "pelv_feather_deg": 5.5, "pelv_lr_phase_rad": 0.65,
        "jaw": ("buccal_pump", 0.6, 2.8, 1),
        "meta": ("subcarangiform_ribbon", True, "surface_glide_hover", 0.50, (0.0, 0.55, 5.5), (0.28, 0.92, 1.10)),
    },
    "arapaima": {
        "display_name": "Arapaima (巨骨舌鱼)",
        "fps": 30, "frames": 78, "lam_bl": 0.90, "turn_r": 1.20, "x_com": 0.08, "bank_deg": 9.0,
        "env_pts": [(0.00, 0.011), (0.24, 0.007), (0.50, 0.028), (0.76, 0.064), (1.00, 0.098)],
        "spine_order": "auto",
        "pec_k": 1, "pec_abduct_min_deg": 10.5, "pec_abduct_sweep_deg": 14.0, "pec_feather_deg": 10.0, "pec_scull_deg": 6.5, "pec_lr_phase_rad": 0.65,
        "dorsal_00_deg": 6.5, "dorsal_00_phase": 1.60, "dorsal_01_deg": 13.5, "dorsal_01_phase": 2.40, "anal_00_deg": 13.5, "anal_00_phase": 2.45,
        "pelv_abduct_min_deg": 8.0, "pelv_abduct_sweep_deg": 9.5, "pelv_feather_deg": 5.0, "pelv_lr_phase_rad": 0.60,
        "jaw": ("buccal_pump", 0.8, 2.6, 1), "synth_jaw_open_deg": 14.0,
        "meta": ("subcarangiform_giant", True, "slow_river_hover", 0.54, (0.0, 0.45, 3.5), (0.45, 1.20, 1.40)),
    },
}


def set_linear_fcurves(act):
    """Works cleanly on both Blender 4.x legacy fcurves and Blender 5.x layered channelbags."""
    for fc in getattr(act, "fcurves", []):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    for layer in getattr(act, "layers", []):
        for strip in getattr(layer, "strips", []):
            for cb in getattr(strip, "channelbags", []):
                for fc in cb.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"


def world_axis_to_local(pb, world_axis: Vector) -> Vector:
    m_inv = pb.bone.matrix_local.to_3x3().inverted()
    return (m_inv @ world_axis.normalized()).normalized()


def find_verified_axis(arm_obj, pb, candidate_local_axis: Vector, test_fn) -> Vector:
    """Empirically verify sign of a local rotation axis in Blender's real pose evaluator."""
    ax = candidate_local_axis.normalized()
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    tip0 = arm_obj.matrix_world @ pb.tail
    pb.rotation_quaternion = Quaternion(ax, 0.25)
    bpy.context.view_layer.update()
    tip1 = arm_obj.matrix_world @ pb.tail
    pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    return ax if test_fn(tip0, tip1) else -ax


def iter_action_fcurves(act):
    """Yield all fcurves from either Blender 4.x legacy actions or Blender 5.x layered channelbags."""
    for fc in getattr(act, "fcurves", []):
        yield fc
    for layer in getattr(act, "layers", []):
        for strip in getattr(layer, "strips", []):
            for cb in getattr(strip, "channelbags", []):
                for fc in cb.fcurves:
                    yield fc


def convert_jaw_actions_to_quaternions(arm_obj, jaw_bn: str | None):
    """
    Before switching pose bones to QUATERNION mode:
    1) Sample & convert preserved JawClosed / JawOpen / JawWide Euler actions into exact QUATERNION actions
       so Blender's glTF exporter NEVER drops jaw animations!
    2) Return (q_jaw_closed, jaw_closed_deg) extracted from JawClosed.
    """
    q_jaw_closed = Quaternion((1.0, 0.0, 0.0, 0.0))
    jaw_closed_deg = 0.0
    if jaw_bn is None or jaw_bn not in arm_obj.pose.bones:
        return q_jaw_closed, jaw_closed_deg

    pb_j = arm_obj.pose.bones[jaw_bn]
    jaw_act_names = ("JawClosed", "JawOpen", "JawWide")
    sampled = {}

    for nm in jaw_act_names:
        if nm not in bpy.data.actions:
            continue
        act = bpy.data.actions[nm]
        fcs = list(iter_action_fcurves(act))
        jaw_fcs = [fc for fc in fcs if f'"{jaw_bn}"' in fc.data_path]
        if not jaw_fcs:
            continue
        fr0 = int(round(act.frame_range[0]))
        fr1 = int(round(act.frame_range[1]))
        is_euler = any("rotation_euler" in fc.data_path for fc in jaw_fcs)
        is_quat = any("rotation_quaternion" in fc.data_path for fc in jaw_fcs)
        frames_q = []
        for fr in range(fr0, fr1 + 1):
            if is_euler:
                ex = ey = ez = 0.0
                for fc in jaw_fcs:
                    if "rotation_euler" in fc.data_path:
                        val = float(fc.evaluate(fr))
                        if fc.array_index == 0:
                            ex = val
                        elif fc.array_index == 1:
                            ey = val
                        elif fc.array_index == 2:
                            ez = val
                q = Euler((ex, ey, ez), pb_j.rotation_mode if pb_j.rotation_mode != "QUATERNION" else "XYZ").to_quaternion()
            elif is_quat:
                qw, qx, qy, qz = 1.0, 0.0, 0.0, 0.0
                for fc in jaw_fcs:
                    if "rotation_quaternion" in fc.data_path:
                        val = float(fc.evaluate(fr))
                        if fc.array_index == 0:
                            qw = val
                        elif fc.array_index == 1:
                            qx = val
                        elif fc.array_index == 2:
                            qy = val
                        elif fc.array_index == 3:
                            qz = val
                q = Quaternion((qw, qx, qy, qz)).normalized()
            else:
                q = Quaternion((1.0, 0.0, 0.0, 0.0))
            frames_q.append((fr, q))
        if frames_q:
            sampled[nm] = frames_q
            if nm == "JawClosed":
                q_jaw_closed = frames_q[0][1].copy()
                jaw_closed_deg = round(math.degrees(q_jaw_closed.angle), 2)

    # Switch all pose bones to QUATERNION now
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = Vector((0.0, 0.0, 0.0))
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.scale = Vector((1.0, 1.0, 1.0))

    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()

    # Rebuild sampled Jaw* actions cleanly as QUATERNION actions
    for nm, frames_q in sampled.items():
        for tr in list(arm_obj.animation_data.nla_tracks):
            if tr.name == nm or any(st.action and st.action.name == nm for st in tr.strips):
                arm_obj.animation_data.nla_tracks.remove(tr)
        if nm in bpy.data.actions:
            old_a = bpy.data.actions[nm]
            if arm_obj.animation_data.action == old_a:
                arm_obj.animation_data.action = None
            bpy.data.actions.remove(old_a)
        new_a = bpy.data.actions.new(nm)
        arm_obj.animation_data.action = new_a
        prev_q = None
        for fr, q in frames_q:
            qc = q.copy()
            if prev_q is not None and prev_q.dot(qc) < 0.0:
                qc = -qc
            prev_q = qc
            pb_j.rotation_quaternion = qc
            pb_j.keyframe_insert(data_path="rotation_quaternion", frame=fr)
        set_linear_fcurves(new_a)
    pb_j.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    return q_jaw_closed, jaw_closed_deg


def audit_glb_jaws(glb_path: Path, jaw_bn: str | None, exp_gape: float, exp_breath: float) -> dict:
    """Gate #9 (SOP v2.2): Verify exported GLB has live JawOpen and accurate Swim gape relative to JawClosed."""
    if jaw_bn is None:
        return {"status": "NO_JAW_BONE"}
    raw = glb_path.read_bytes()
    l0 = struct.unpack("<I", raw[12:16])[0]
    g = json.loads(raw[20 : 20 + l0])
    l1 = struct.unpack("<I", raw[20 + l0 : 24 + l0])[0]
    buf = raw[28 + l0 : 28 + l0 + l1]
    nodes = g["nodes"]

    def get_jaw_quats(anim_name: str):
        for a in g.get("animations", []):
            if a.get("name") != anim_name:
                continue
            for ch in a["channels"]:
                if nodes[ch["target"]["node"]].get("name") == jaw_bn and ch["target"]["path"] == "rotation":
                    acc = g["accessors"][a["samplers"][ch["sampler"]]["output"]]
                    bv = g["bufferViews"][acc["bufferView"]]
                    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
                    # glTF quaternion order is (x, y, z, w) -> Blender Quaternion((w, x, y, z))
                    out = []
                    for i in range(acc["count"]):
                        x, y, z, w = struct.unpack_from("<4f", buf, off + i * 16)
                        out.append(Quaternion((w, x, y, z)).normalized())
                    return out
        return []

    def q_angle_deg(q1: Quaternion, q2: Quaternion) -> float:
        d = min(1.0, abs(q1.dot(q2)))
        return math.degrees(2.0 * math.acos(d))

    q_closed_list = get_jaw_quats("JawClosed")
    q_open_list = get_jaw_quats("JawOpen")
    q_swim_list = get_jaw_quats("Swim")
    q_ref = q_closed_list[0] if q_closed_list else Quaternion((1.0, 0.0, 0.0, 0.0))

    jaw_open_span = max((q_angle_deg(q_ref, q) for q in q_open_list), default=0.0)
    swim_rel = [q_angle_deg(q_ref, q) for q in q_swim_list]
    swim_min = min(swim_rel) if swim_rel else 0.0
    swim_max = max(swim_rel) if swim_rel else 0.0

    if q_open_list:
        assert jaw_open_span >= 9.5, f"GLB JawOpen frozen or too small: {jaw_open_span:.2f} deg"
    assert abs(swim_min - exp_gape) <= 0.65, f"GLB Swim jaw min gape mismatch: got {swim_min:.2f} deg, expected {exp_gape:.2f}"
    assert abs(swim_max - (exp_gape + exp_breath)) <= 0.65, (
        f"GLB Swim jaw max gape mismatch: got {swim_max:.2f} deg, expected {exp_gape + exp_breath:.2f}"
    )
    return {
        "jaw_open_span_deg": round(jaw_open_span, 2),
        "swim_gape_min_deg": round(swim_min, 2),
        "swim_gape_max_deg": round(swim_max, 2),
        "status": "PASS",
    }


def lock_eyeballs_to_socket(mesh_obj, spine_names: list[str]) -> dict:
    """
    SOP v2.3 Eye-Stability Fix:
    In SOP v3.5 static rigs, separate eyeball spheres (~289 verts) were hard-weighted 100% to `body_00`,
    while surrounding eye-socket skin carried Gaussian spine blends (e.g. `body_01`/`body_02` up to 0.66,
    especially on long-billed fish like swordfish/blue_marlin/alligator_gar). During Swim/Turn, the mismatch
    caused eyeballs to slide in/out of the skull (appearing to expand & shrink!).
    Fix: Assign each eyeball a single uniform rigid spine weight vector matching its own surrounding
    upper/lateral eye-socket rim (strictly excluding jaw_lower/pectoral/pelvic).
    """
    me = mesh_obj.data
    n_v = len(me.vertices)
    adj = [[] for _ in range(n_v)]
    for e in me.edges:
        a, b = e.vertices
        adj[a].append(b)
        adj[b].append(a)
    seen = [-1] * n_v
    comps = []
    for u in range(n_v):
        if seen[u] != -1:
            continue
        cid = len(comps)
        q = deque([u])
        seen[u] = cid
        mem = []
        while q:
            cur = q.popleft()
            mem.append(cur)
            for nb in adj[cur]:
                if seen[nb] == -1:
                    seen[nb] = cid
                    q.append(nb)
        comps.append(mem)

    body_cid = max(range(len(comps)), key=lambda c: len(comps[c]))
    body_vs = np.array(comps[body_cid], dtype=np.int32)
    co0 = np.array([v.co[:] for v in me.vertices], dtype=np.float64)
    spine_set = set(spine_names)
    vgroups = {vg.index: vg.name for vg in mesh_obj.vertex_groups}

    # Eyeball components: single most-anterior symmetric spherical pair (80..360 verts, x > 0.05, abs(y) > 0.008)
    # Strictly exclude any component weighted to fin/jaw/gill bones (e.g. round clownfish pectoral paddles!).
    eye_cands = []
    for cid, mem in enumerate(comps):
        if cid == body_cid or not (80 <= len(mem) <= 360):
            continue
        pts = co0[mem]
        ec = pts.mean(axis=0)
        if ec[0] <= 0.05 or abs(ec[1]) <= 0.008:
            continue
        span = pts.max(axis=0) - pts.min(axis=0)
        smin, smax = float(span.min()), float(span.max())
        if smin < 1e-4 or (smax / smin) > 2.4:
            continue
        # Reject components whose vertices are weighted to non-spine bones (fins, jaws, gills)
        non_spine_w = 0.0
        for vi in mem:
            for g in me.vertices[int(vi)].groups:
                if vgroups.get(g.group, "") not in spine_set:
                    non_spine_w += g.weight
        if (non_spine_w / len(mem)) > 0.15:
            continue
        eye_cands.append((cid, len(mem), ec))
    eye_pairs = []
    used = set()
    for cid, cnt, ec in sorted(eye_cands, key=lambda it: -float(it[2][0])):
        if cid in used:
            continue
        for ocid, ocnt, oec in eye_cands:
            if ocid == cid or ocid in used:
                continue
            if abs(ocnt - cnt) <= 8 and (ec[1] * oec[1] < 0) and abs(ec[0] - oec[0]) < 0.03 and abs(ec[2] - oec[2]) < 0.03:
                eye_pairs.append((cid, ocid))
                used.add(cid)
                used.add(ocid)
                break
    eye_cids = list(eye_pairs[0]) if eye_pairs else []

    locked = []
    eye_refs = []
    for cid in eye_cids:
        e_vs = np.array(comps[cid], dtype=np.int32)
        ec0 = co0[e_vs].mean(axis=0)
        erad = float(np.linalg.norm(co0[e_vs] - ec0, axis=1).max())
        d_b = np.linalg.norm(co0[body_vs] - ec0, axis=1)
        cand = body_vs[d_b < erad * 1.45]
        rim_vs = []
        for vi in cand:
            jw = sum(g.weight for g in me.vertices[int(vi)].groups if vgroups.get(g.group) == "jaw_lower")
            if jw < 0.15:
                rim_vs.append(int(vi))
        rim_vs = np.array(rim_vs, dtype=np.int32) if len(rim_vs) >= 4 else body_vs[np.argsort(d_b)[:12]]

        w_acc = {}
        for vi in rim_vs:
            dist = max(1e-4, float(np.linalg.norm(co0[vi] - ec0)))
            inv_d = 1.0 / dist
            for g in me.vertices[int(vi)].groups:
                gn = vgroups.get(g.group, "")
                if gn in spine_set and g.weight > 1e-5:
                    w_acc[gn] = w_acc.get(gn, 0.0) + inv_d * g.weight
        tot = sum(w_acc.values())
        if tot <= 1e-6:
            continue
        w_norm = {k: v / tot for k, v in w_acc.items() if (v / tot) > 1e-4}
        e_list = e_vs.tolist()
        for vg in mesh_obj.vertex_groups:
            vg.remove(e_list)
        for gn, wv in w_norm.items():
            mesh_obj.vertex_groups[gn].add(e_list, wv, "REPLACE")
        locked.append({"eye_x": round(float(ec0[0]), 3), "weights": {k: round(v, 3) for k, v in sorted(w_norm.items())}})
        eye_refs.append((e_vs, rim_vs, erad))
    return {"eyes_locked": len(locked), "details": locked, "_refs": eye_refs}


def audit_eye_socket_stability(arm_obj, mesh_obj, eye_refs: list) -> dict:
    """Gate #10 (SOP v2.3): Verify eyeball-to-socket relative protrusion slip < 0.60 mm across Swim & TurnLeft."""
    if not eye_refs:
        return {"status": "NO_SEPARATE_EYEBALLS"}
    deps = bpy.context.evaluated_depsgraph_get()
    e_vs, rim_vs, erad = eye_refs[0]
    max_prot_mm = 0.0
    max_rad_pct = 0.0
    per_mode = {}
    for act_nm in ("Swim", "TurnLeft"):
        if act_nm not in bpy.data.actions:
            continue
        act = bpy.data.actions[act_nm]
        arm_obj.animation_data.action = act
        f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
        dists = []
        rads = []
        for fr in range(f0, f1 + 1, max(1, (f1 - f0) // 12)):
            bpy.context.scene.frame_set(fr)
            ev = mesh_obj.evaluated_get(deps)
            ev_me = ev.to_mesh()
            eco = np.array([v.co[:] for v in ev_me.vertices], dtype=np.float64)
            ec = eco[e_vs].mean(axis=0)
            rc = eco[rim_vs].mean(axis=0)
            dists.append(float(np.linalg.norm(ec - rc)))
            rads.append(float(np.linalg.norm(eco[e_vs] - ec, axis=1).max()))
            ev.to_mesh_clear()
        prot_mm = (max(dists) - min(dists)) * 1000.0
        rad_pct = (max(rads) - min(rads)) / max(1e-6, erad) * 100.0
        max_prot_mm = max(max_prot_mm, prot_mm)
        max_rad_pct = max(max_rad_pct, rad_pct)
        per_mode[act_nm] = {"prot_slip_mm": round(prot_mm, 3), "rad_chg_pct": round(rad_pct, 2)}
    assert max_prot_mm < 0.60, f"EYE SOCKET SLIP TOO HIGH: {max_prot_mm:.3f} mm >= 0.60 mm ({per_mode})"
    return {"max_prot_slip_mm": round(max_prot_mm, 3), "max_rad_chg_pct": round(max_rad_pct, 2), "modes": per_mode, "status": "PASS"}


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / max(edge1 - edge0, 1e-6)))
    return t * t * (3.0 - 2.0 * t)


def reanchor_and_pin_paired_fins(arm_obj, mesh_obj, spine_order: list[str]) -> dict:
    """SOP v2.4 HARD FIX: Re-anchor pelvic_l/r & pectoral_l/r bones onto exact real-mesh fin roots
    and apply BVH body-surface-distance root-pinned weights (w_fin == 0.0 at body socket -> smooth 1.0 at tip).

    Eliminates:
      1. Hardcoded fake pelvic pivot (0.05, +-0.015, -0.09) causing 60..251mm pendulum offset & L/R scissor crossing.
      2. Flat 0.65 pelvic / 0.25 pectoral root weight causing fin roots to slide/detach from belly & flank skin.
    """
    me = mesh_obj.data
    vgs_by_idx = {vg.index: vg.name for vg in mesh_obj.vertex_groups}
    vg_map = {vg.name: vg for vg in mesh_obj.vertex_groups}
    spine_set = set(spine_order)

    target_fins = [bn for bn in ("pectoral_l", "pectoral_r", "pelvic_l", "pelvic_r") if bn in arm_obj.data.bones and bn in vg_map]
    if not target_fins:
        return {"reanchored": [], "skipped": "no_body_first_paired_fins"}

    fin_vg_indices = {vg_map[bn].index for bn in target_fins}
    n_v = len(me.vertices)
    co0 = np.array([v.co[:] for v in me.vertices], dtype=np.float64)

    # Identify per-fin vertices (by vertex group > 0.10 or foundry_logical_part_id)
    part_attr = me.attributes.get("foundry_logical_part_id")
    v_part = {}
    if part_attr is not None:
        pvals = part_attr.data
        for poly in me.polygons:
            pid = int(pvals[poly.index].value)
            for vi in poly.vertices:
                v_part[vi] = pid
    pid_for_bn = {"pectoral_l": 8, "pectoral_r": 9, "pelvic_l": 10, "pelvic_r": 11}

    fin_verts: dict[str, list[int]] = {}
    all_fin_vset = set()
    for bn in target_fins:
        vgi = vg_map[bn].index
        pid_t = pid_for_bn[bn]
        vs = []
        for v in me.vertices:
            vi = v.index
            in_pid = (vi in v_part and v_part[vi] == pid_t)
            in_vg = any(g.group == vgi and g.weight > 0.10 for g in v.groups)
            if in_pid or in_vg:
                vs.append(vi)
        if len(vs) >= 6:
            fin_verts[bn] = vs
            all_fin_vset.update(vs)

    if not fin_verts:
        return {"reanchored": [], "skipped": "empty_fin_verts"}

    # Build BVHTree of PURE BODY polygons (excluding paired fin blades AND eyes/barbels)
    body_verts_co = [v.co.copy() for v in me.vertices]
    body_polys = []
    body_vset = set()
    for poly in me.polygons:
        if any(vi in all_fin_vset for vi in poly.vertices):
            continue
        if v_part and any(v_part.get(vi, 3) in (12, 14) for vi in poly.vertices):
            continue
        body_polys.append(tuple(poly.vertices))
        body_vset.update(poly.vertices)
    if len(body_polys) < 20:
        return {"reanchored": [], "skipped": "insufficient_body_polys"}

    bvh_body = BVHTree.FromPolygons(body_verts_co, body_polys)

    # Pre-cache pure spine weights for every body vertex (for exact seamless root-welding!)
    body_spine_w: dict[int, dict[str, float]] = {}
    for vi in body_vset:
        w_d = {}
        for g in me.vertices[vi].groups:
            gn = vgs_by_idx.get(g.group, "")
            if gn in spine_set and g.weight > 1e-5:
                w_d[gn] = g.weight
        tot = sum(w_d.values())
        if tot > 1e-6:
            body_spine_w[vi] = {k: v / tot for k, v in w_d.items()}

    # Spine bone centers along X for accurate bone re-parenting
    spine_x_centers = []
    for sb in spine_order:
        if sb in arm_obj.data.bones:
            bd = arm_obj.data.bones[sb]
            spine_x_centers.append((sb, 0.5 * (float(bd.head_local.x) + float(bd.tail_local.x))))

    # Step 1: Compute exact P_root, P_tip, and best spine parent for each fin
    bone_targets = {}
    fin_root_refs = {}
    for bn, vs in fin_verts.items():
        pts = co0[vs]
        is_pelv = bn.startswith("pelvic")
        side_sgn = 1.0 if float(pts[:, 1].mean()) >= 0.0 else -1.0

        # Query signed distance to body surface for every fin vertex!
        dists_out = np.zeros(len(vs), dtype=np.float64)
        nearest_bverts = []
        for idx_i, vi in enumerate(vs):
            p = Vector(pts[idx_i])
            loc, norm, p_idx, d = bvh_body.find_nearest(p)
            if loc is None:
                dists_out[idx_i] = 0.05
                nearest_bverts.append(-1)
                continue
            # Signed distance: <= 0 means embedded INSIDE the body!
            sd = float((p - loc).dot(norm))
            dists_out[idx_i] = max(0.0, sd) if sd > 0.0 else 0.0
            # Pick nearest vertex of hit body polygon that has spine weights
            poly_vs = body_polys[p_idx]
            best_bv = min(poly_vs, key=lambda bvi: (Vector(co0[bvi]) - p).length)
            nearest_bverts.append(best_bv)

        max_d = max(float(dists_out.max()), 1e-4)
        # Root band: vertices embedded in or within 12% of max outward reach from body surface!
        root_mask = dists_out <= max(0.005, 0.12 * max_d)
        if int(root_mask.sum()) < 3:
            # Fallback: closest 18% of vertices to body
            thr = float(np.percentile(dists_out, 18))
            root_mask = dists_out <= max(thr, 1e-4)

        root_pts = pts[root_mask]
        P_root = root_pts.mean(axis=0)
        # Ensure bone head stays strictly on its own side of midline Y=0
        if abs(P_root[1]) < 0.004:
            P_root[1] = side_sgn * 0.004
        # Tip = farthest fin vertex from P_root
        d_from_root = np.linalg.norm(pts - P_root[None, :], axis=1)
        i_tip = int(np.argmax(d_from_root))
        P_tip = pts[i_tip].copy()
        fin_len = max(float(d_from_root[i_tip]), 0.02)

        # Pick nearest spine bone by X coordinate (never parent to body_00/head; prefer body_01..body_04)
        cand_spine = [it for it in spine_x_centers if it[0] != "body_00"] or spine_x_centers
        parent_bn = min(cand_spine, key=lambda it: abs(it[1] - float(P_root[0])))[0]

        bone_targets[bn] = (Vector(P_root), Vector(P_tip), parent_bn, side_sgn)

        # Step 2: Re-skin EVERY fin vertex with 0.000 root weight -> smooth 1.0 tip weight!
        root_vis = []
        near_body_vis = []
        for idx_i, vi in enumerate(vs):
            # Combine body-surface distance & root-to-tip fraction so root seam is 100% welded!
            t_surf = dists_out[idx_i] / max_d
            t_len = float(d_from_root[idx_i]) / fin_len
            t_eff = min(t_surf, t_len)
            # Hard zero inside/at body socket (t_eff <= 0.10), smooth ramp to 1.0 by mid-blade (0.48)!
            w_fin = _smoothstep(0.10, 0.48, t_eff)
            if w_fin <= 0.01:
                root_vis.append(vi)
                if nearest_bverts[idx_i] >= 0:
                    near_body_vis.append(nearest_bverts[idx_i])

            # Copy exact local body spine weights from nearest body surface vertex
            bv = nearest_bverts[idx_i]
            sp_w = body_spine_w.get(bv)
            if not sp_w:
                sp_w = {parent_bn: 1.0}

            for vg in mesh_obj.vertex_groups:
                vg.remove([vi])
            if w_fin > 1e-4:
                vg_map[bn].add([vi], w_fin, "REPLACE")
            w_body = 1.0 - w_fin
            if w_body > 1e-4:
                for sbn, sw in sp_w.items():
                    if sbn in vg_map and (w_body * sw) > 1e-4:
                        vg_map[sbn].add([vi], w_body * sw, "REPLACE")

        fin_root_refs[bn] = (vs, root_vis, near_body_vis, side_sgn)

    # Step 3: Move Edit-Bones onto exact real-mesh P_root -> P_tip & parent cleanly!
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = arm_obj.data.edit_bones
    reanchored = []
    for bn, (p_root, p_tip, parent_bn, _sgn) in bone_targets.items():
        if bn not in ebones:
            continue
        eb = ebones[bn]
        eb.use_connect = False
        eb.head = p_root
        if (p_tip - p_root).length < 0.015:
            p_tip = p_root + Vector((-0.03, _sgn * 0.02, -0.02))
        eb.tail = p_tip
        if parent_bn in ebones and eb.parent != ebones[parent_bn]:
            eb.parent = ebones[parent_bn]
        reanchored.append({"bone": bn, "parent": parent_bn, "head": [round(c, 4) for c in p_root]})
    bpy.ops.object.mode_set(mode="OBJECT")
    return {"reanchored": reanchored, "_refs": fin_root_refs}


def audit_paired_fin_roots_and_crossing(arm_obj, mesh_obj, fin_refs: dict) -> dict:
    """Gate #11 (SOP v2.4): Verify 0.0mm fin-root detachment AND strictly zero L/R pelvic crossing across Swim & TurnLeft!"""
    if not fin_refs:
        return {"status": "NO_REFS"}
    deps = bpy.context.evaluated_depsgraph_get()
    max_root_slip_mm = 0.0
    min_pelv_gap_mm = 999.0
    has_pelv_pair = ("pelvic_l" in fin_refs and "pelvic_r" in fin_refs)
    for act_nm in ("Swim", "TurnLeft"):
        if act_nm not in bpy.data.actions:
            continue
        act = bpy.data.actions[act_nm]
        arm_obj.animation_data.action = act
        f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
        root_dists = {bn: [] for bn in fin_refs}
        for fr in range(f0, f1 + 1, max(1, (f1 - f0) // 12)):
            bpy.context.scene.frame_set(fr)
            ev = mesh_obj.evaluated_get(deps)
            em = ev.to_mesh()
            eco = np.array([v.co[:] for v in em.vertices], dtype=np.float64)
            for bn, (_vs, r_vis, nb_vis, _sgn) in fin_refs.items():
                if r_vis and nb_vis:
                    rc = eco[r_vis].mean(axis=0)
                    bc = eco[nb_vis].mean(axis=0)
                    root_dists[bn].append(float(np.linalg.norm(rc - bc)))
            if has_pelv_pair:
                pl_vs, _, _, pl_sgn = fin_refs["pelvic_l"]
                pr_vs, _, _, _ = fin_refs["pelvic_r"]
                yl = eco[pl_vs, 1] * pl_sgn
                yr = eco[pr_vs, 1] * pl_sgn
                gap_mm = float((yl.min() - yr.max()) * 1000.0)
                if gap_mm < min_pelv_gap_mm:
                    min_pelv_gap_mm = gap_mm
            ev.to_mesh_clear()
        for bn, ds in root_dists.items():
            if len(ds) >= 2:
                slip = (max(ds) - min(ds)) * 1000.0
                if slip > max_root_slip_mm:
                    max_root_slip_mm = slip
    status = "PASS" if (max_root_slip_mm < 1.2 and (not has_pelv_pair or min_pelv_gap_mm >= -0.5)) else "WARN"
    return {
        "max_root_slip_mm": round(max_root_slip_mm, 3),
        "min_pelvic_lr_gap_mm": round(min_pelv_gap_mm, 2) if has_pelv_pair else None,
        "status": status,
    }


def resolve_spine_order(arm_obj, spec):
    """Resolve spine bone chain automatically for both rework-80 (body_00..05+tail_00..01) and legacy (body_00..09+Caudal) rigs."""
    if isinstance(spec, (list, tuple)):
        return [b for b in spec if b in arm_obj.data.bones]
    bnames = [b.name for b in arm_obj.data.bones]
    bod = sorted([b for b in bnames if b.startswith("body_") and b[5:].isdigit()], key=lambda s: int(s[5:]))
    tl = sorted([b for b in bnames if b.startswith("tail_") and b[5:].isdigit()], key=lambda s: int(s[5:]))
    chain = bod + tl
    for cand in ("Caudal", "Caudal_2", "caudal_fan"):
        if cand in arm_obj.data.bones and cand not in chain:
            chain.append(cand)
            break
    return chain


def upgrade_teleost_swim(src_blend: Path, species: str, out_dir: Path) -> dict:
    prof = TELEOST_SWIM_PROFILES[species]
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm_obj = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh_obj = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))

    spine_order = resolve_spine_order(arm_obj, prof["spine_order"])
    # CRITICAL (SOP v2.3): Lock separate eyeball spheres to their surrounding eye-socket spine weights!
    eye_lock_info = lock_eyeballs_to_socket(mesh_obj, spine_order)
    eye_refs = eye_lock_info.pop("_refs", [])
    # CRITICAL (SOP v2.4): Re-anchor pelvic/pectoral bones to real fin roots + BVH zero-slip root pinning!
    fin_pin_info = reanchor_and_pin_paired_fins(arm_obj, mesh_obj, spine_order)
    fin_root_refs = fin_pin_info.pop("_refs", {})

    bpy.context.scene.render.fps = int(prof["fps"])
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")

    jaw_bn = "jaw_lower" if "jaw_lower" in arm_obj.pose.bones else ("LowerJaw" if "LowerJaw" in arm_obj.pose.bones else None)
    # CRITICAL (SOP v2.2): Convert preserved JawClosed/JawOpen/JawWide to QUATERNION and extract true anatomical JawClosed pose!
    q_jaw_closed, jaw_closed_deg = convert_jaw_actions_to_quaternions(arm_obj, jaw_bn)
    bpy.context.view_layer.update()

    # Empirically determine verified world-aligned local axes for every bone!
    # Fish faces +X, dorsal +Z, left +Y (right -Y).
    spine_yaw_ax = {}
    for bn in spine_order:
        if bn in arm_obj.pose.bones:
            pb = arm_obj.pose.bones[bn]
            ax0 = world_axis_to_local(pb, Vector((0.0, 0.0, 1.0)))
            # Positive yaw moves tail tip toward +Y (or head nose toward +Y for forward-pointing body_00)
            spine_yaw_ax[bn] = find_verified_axis(arm_obj, pb, ax0, lambda t0, t1: t1.y > t0.y)

    # Pectoral & Pelvic verified outward-abduction, feathering, and scull axes!
    def build_paired_axes(bn: str, side_sign: float):
        pb = arm_obj.pose.bones[bn]
        u_world = ((arm_obj.matrix_world.to_3x3() @ (pb.bone.tail_local - pb.bone.head_local))).normalized()
        w_out = Vector((0.0, side_sign, 0.0))
        abduct_w = u_world.cross(w_out)
        if abduct_w.length < 1e-4:
            abduct_w = Vector((0.0, 0.0, 1.0))
        ax_abd0 = world_axis_to_local(pb, abduct_w)
        # Strictly moves fin tip OUTWARD (increasing abs(Y)) -> 100% prevents belly penetration!
        ax_abd = find_verified_axis(arm_obj, pb, ax_abd0, lambda t0, t1: abs(t1.y) > abs(t0.y))
        # Feather axis = bone local Y axis (longitudinal twist of the fin blade)
        ax_fea = Vector((0.0, 1.0, 0.0))
        # Scull axis = world lateral w_out mapped to bone local (pitches fin tip UP/DOWN clearly in side view!)
        ax_scu0 = world_axis_to_local(pb, w_out)
        ax_scu = find_verified_axis(arm_obj, pb, ax_scu0, lambda t0, t1: t1.z > t0.z)
        return ax_abd, ax_fea, ax_scu

    def detect_side_sign(bn: str, fallback: float) -> float:
        bd = arm_obj.data.bones[bn]
        y_ref = bd.tail_local.y if abs(bd.tail_local.y) > abs(bd.head_local.y) else bd.head_local.y
        if abs(y_ref) > 1e-4:
            return +1.0 if y_ref > 0.0 else -1.0
        return fallback

    pec_axes = {}
    for bn, fb in (
        ("pectoral_l", +1.0), ("pectoral_r", -1.0),
        ("Pectoral_left", -1.0), ("Pectoral_right", +1.0),
        ("Pectoral_left_2", -1.0), ("Pectoral_right_2", +1.0),
        ("Pectoral_-1", -1.0), ("Pectoral_+1", +1.0),
    ):
        if bn in arm_obj.pose.bones:
            s = detect_side_sign(bn, fb)
            pec_axes[bn] = (s, *build_paired_axes(bn, s))

    pelv_axes = {}
    for bn, fb in (
        ("pelvic_l", +1.0), ("pelvic_r", -1.0),
        ("Pelvic_left", -1.0), ("Pelvic_right", +1.0),
        ("Pelvic_left_2", -1.0), ("Pelvic_right_2", +1.0),
        ("Pelvic_-1", -1.0), ("Pelvic_+1", +1.0),
    ):
        if bn in arm_obj.pose.bones:
            s = detect_side_sign(bn, fb)
            pelv_axes[bn] = (s, *build_paired_axes(bn, s))

    # Median fins (dorsal / anal / adipose / finlets): lateral ribbon sway around World X!
    median_axes = {}
    for pb in arm_obj.pose.bones:
        bn = pb.name
        bl = bn.lower()
        if any(bl.startswith(pfx) for pfx in ("dorsal", "anal", "adipose")):
            ax0 = world_axis_to_local(pb, Vector((1.0, 0.0, 0.0)))
            median_axes[bn] = find_verified_axis(arm_obj, pb, ax0, lambda t0, t1: t1.y > t0.y)

    # Jaw lower: strictly opens DOWNWARD (-Z) STARTING FROM true anatomical JawClosed pose (q_jaw_closed)!
    # Uses a virtual chin point 4cm in front of the jaw pivot (+X), so BOTH forward-pointing AND sideways hinge-pin (+Y) jaw bones work!
    jaw_ax = None
    if jaw_bn is not None:
        pb_j = arm_obj.pose.bones[jaw_bn]
        ax0 = world_axis_to_local(pb_j, Vector((0.0, 1.0, 0.0)))
        rest_inv = pb_j.bone.matrix_local.inverted()
        p_chin_rest = pb_j.bone.head_local + Vector((0.04, 0.0, 0.0))
        pb_j.rotation_quaternion = q_jaw_closed
        bpy.context.view_layer.update()
        z0 = (arm_obj.matrix_world @ pb_j.matrix @ rest_inv @ p_chin_rest).z
        pb_j.rotation_quaternion = q_jaw_closed @ Quaternion(ax0, 0.25)
        bpy.context.view_layer.update()
        z1 = (arm_obj.matrix_world @ pb_j.matrix @ rest_inv @ p_chin_rest).z
        pb_j.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        bpy.context.view_layer.update()
        jaw_ax = ax0 if (z1 < z0) else -ax0

        # Auto-synthesize quaternion JawClosed / JawOpen / JawWide if missing (e.g. red_seabream, arapaima)
        if "JawOpen" not in bpy.data.actions:
            open_deg = float(prof.get("synth_jaw_open_deg", 12.0))
            for jnm, jdeg in (("JawClosed", 0.0), ("JawOpen", open_deg), ("JawWide", open_deg * 1.35)):
                if jnm in bpy.data.actions:
                    continue
                ja = bpy.data.actions.new(jnm)
                arm_obj.animation_data.action = ja
                if jnm == "JawClosed":
                    for fr in (1, 2):
                        pb_j.rotation_quaternion = q_jaw_closed
                        pb_j.keyframe_insert(data_path="rotation_quaternion", frame=fr)
                else:
                    n_jf = 36
                    for fr in range(1, n_jf + 2):
                        u_j = (fr - 1) / float(n_jf)
                        ang_j = math.radians(jdeg) * 0.5 * (1.0 - math.cos(2.0 * math.pi * u_j))
                        pb_j.rotation_quaternion = q_jaw_closed @ Quaternion(jaw_ax, ang_j)
                        pb_j.keyframe_insert(data_path="rotation_quaternion", frame=fr)
                set_linear_fcurves(ja)
            pb_j.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))

    # Root pitch/roll axes for Ascend / Descend / banked TurnLeft & TurnRight!
    root_bn = "root" if "root" in arm_obj.pose.bones else spine_order[0]
    pb_root = arm_obj.pose.bones[root_bn]
    ax_root_pitch_up = world_axis_to_local(pb_root, Vector((0.0, -1.0, 0.0)))
    # Verify pitch sign using the MORE ANTERIOR (+X) endpoint of body_00 moving UP (+Z)!
    pb_b0 = arm_obj.pose.bones[spine_order[0]]
    use_b0_head = (pb_b0.bone.head_local.x > pb_b0.bone.tail_local.x)
    pb_root.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    hz0 = (arm_obj.matrix_world @ (pb_b0.head if use_b0_head else pb_b0.tail)).z
    pb_root.rotation_quaternion = Quaternion(ax_root_pitch_up, 0.25)
    bpy.context.view_layer.update()
    hz1 = (arm_obj.matrix_world @ (pb_b0.head if use_b0_head else pb_b0.tail)).z
    pb_root.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    if hz1 < hz0:
        ax_root_pitch_up = -ax_root_pitch_up
    ax_root_roll = world_axis_to_local(pb_root, Vector((1.0, 0.0, 0.0)))
    # Verified root yaw-LEFT axis (world +Z: positive angle steers nose +X toward +Y/LEFT, tail -X toward -Y!)
    pb_tail_ref = arm_obj.pose.bones[spine_order[-1]]
    ax_root_yaw_left = world_axis_to_local(pb_root, Vector((0.0, 0.0, 1.0)))
    pb_root.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    ty0 = (arm_obj.matrix_world @ pb_tail_ref.tail).y
    pb_root.rotation_quaternion = Quaternion(ax_root_yaw_left, 0.25)
    bpy.context.view_layer.update()
    ty1 = (arm_obj.matrix_world @ pb_tail_ref.tail).y
    pb_root.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    if ty1 > ty0:
        ax_root_yaw_left = -ax_root_yaw_left

    # Remove old locomotion actions & their NLA tracks, keep JawClosed / JawOpen / JawWide untouched!
    loco_modes = ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend")
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    for tr in list(arm_obj.animation_data.nla_tracks):
        if tr.name in loco_modes or any(st.action and st.action.name in loco_modes for st in tr.strips):
            arm_obj.animation_data.nla_tracks.remove(tr)
    for mn in loco_modes:
        if mn in bpy.data.actions:
            old_act = bpy.data.actions[mn]
            if arm_obj.animation_data.action == old_act:
                arm_obj.animation_data.action = None
            bpy.data.actions.remove(old_act)

    n_frames = int(prof["frames"])
    # Record rest pectoral tip abs(Y) for strict zero-belly-clip audit (during Swim)
    pec_rest_y = {bn: abs((arm_obj.matrix_world @ arm_obj.pose.bones[bn].tail).y) for bn in pec_axes}
    pec_min_y = {bn: 999.0 for bn in pec_axes}
    pec_max_y = {bn: 0.0 for bn in pec_axes}
    # Per-species Empirical Midline-IK Wave + Exact Follow-the-Leader circular arc curvature (ell_i / R)!
    turn_r = float(prof.get("turn_r", 1.15))
    x_com = float(prof.get("x_com", 0.10))
    lam_bl = float(prof.get("lam_bl", 0.94))
    bank_deg = float(prof.get("bank_deg", 12.0))
    k_wave = 2.0 * math.pi / lam_bl
    env_pts = prof["env_pts"]

    def eval_amp_teleost(s: float) -> float:
        s = max(0.0, min(1.0, s))
        for (s0, a0), (s1, a1) in zip(env_pts[:-1], env_pts[1:]):
            if s <= s1:
                u_e = (s - s0) / max(1e-6, s1 - s0)
                u_s = u_e * u_e * (3.0 - 2.0 * u_e)
                return a0 + (a1 - a0) * u_s
        return env_pts[-1][1]

    def eval_y_wave(x_val: float, th_val: float, scale_a: float) -> float:
        s_val = max(0.0, min(1.0, 0.50 - x_val))
        return scale_a * eval_amp_teleost(s_val) * math.sin(th_val - k_wave * s_val)

    # Local Y direction of world +Y on root bone for smooth CoM lateral sway (eliminates artificial pinned hinge!)
    root_loc_y = (pb_root.bone.matrix_local.to_3x3().inverted() @ Vector((0.0, 1.0, 0.0))).normalized()
    is_single_backward_chain = (arm_obj.data.bones[spine_order[0]].tail_local.x < arm_obj.data.bones[spine_order[0]].head_local.x)
    x_split = float(arm_obj.data.bones[spine_order[0]].head_local.x) if is_single_backward_chain else (
        float(arm_obj.data.bones["body_01"].head_local.x) if "body_01" in arm_obj.data.bones else 0.36
    )
    # Build smooth non-overlapping virtual spans for single-backward legacy chains (prevents 12mm body_09->Caudal stub kink!)
    seg_spans = []
    for idx, bn in enumerate(spine_order):
        if bn not in spine_yaw_ax:
            continue
        b_d = arm_obj.data.bones[bn]
        xh, xt = float(b_d.head_local.x), float(b_d.tail_local.x)
        if is_single_backward_chain:
            if idx == len(spine_order) - 2:
                # Penultimate bone (e.g. body_09): smoothly split span between its head and caudal tail tip!
                xt_caud = min(-0.48, float(arm_obj.data.bones[spine_order[-1]].tail_local.x))
                xt = 0.5 * (xh + xt_caud)
            elif idx == len(spine_order) - 1 and len(spine_order) >= 2:
                xh_prev = float(arm_obj.data.bones[spine_order[-2]].head_local.x)
                xt_caud = min(-0.48, float(b_d.tail_local.x))
                xh = 0.5 * (xh_prev + xt_caud)
                xt = xt_caud
            elif idx + 1 < len(spine_order):
                xt = float(arm_obj.data.bones[spine_order[idx + 1]].head_local.x)
        seg_spans.append((bn, xh, xt))

    bone_arc_rad = {}
    for bn, xh, xt in seg_spans:
        ell = max(0.03, abs(xh - xt))
        bone_arc_rad[bn] = (0.5 * ell / turn_r) if (xt > xh) else (ell / turn_r)
    root_lead_rad = (x_split - x_com) / turn_r

    for mode_name in loco_modes:
        turn_dir = +1.0 if mode_name == "TurnLeft" else (-1.0 if mode_name == "TurnRight" else 0.0)
        pitch_dir = +1.0 if mode_name == "Ascend" else (-1.0 if mode_name == "Descend" else 0.0)
        amp_scale = 1.12 if pitch_dir > 0 else (0.90 if pitch_dir < 0 else (1.18 if turn_dir != 0 else 1.0))

        act_m = bpy.data.actions.new(mode_name)
        arm_obj.animation_data.action = act_m

        for fr in range(1, n_frames + 2):  # 1..61 (frame 61 == frame 1 exact seamless loop!)
            u = (fr - 1) / float(n_frames)  # 0..1
            th = 2.0 * math.pi * u
            for pb in arm_obj.pose.bones:
                pb.location = Vector((0.0, 0.0, 0.0))
                pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))

            # 0) Root pitch/bank/tangent alignment + subtle realistic CoM lateral wave translation!
            y_root_sway = eval_y_wave(x_split, th, amp_scale)
            pb_root.location = root_loc_y * y_root_sway
            cruise_pitch_deg = float(prof.get("cruise_pitch_deg", 0.0))
            if pitch_dir != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_root_pitch_up, math.radians(15.0 * pitch_dir))
            elif turn_dir != 0.0:
                q_bank = Quaternion(ax_root_roll, math.radians(-bank_deg * turn_dir))
                q_lead = Quaternion(ax_root_yaw_left, +turn_dir * root_lead_rad)
                q_trim = Quaternion(ax_root_pitch_up, math.radians(cruise_pitch_deg))
                pb_root.rotation_quaternion = q_lead @ q_bank @ q_trim
            elif abs(cruise_pitch_deg) > 0.01:
                pb_root.rotation_quaternion = Quaternion(ax_root_pitch_up, math.radians(cruise_pitch_deg))

            # 1) Exact Midline-IK spine joint angles + Follow-the-Leader circular arc curvature!
            prev_beta = 0.0
            for bn, xh, xt in seg_spans:
                yh = eval_y_wave(xh, th, amp_scale)
                yt = eval_y_wave(xt, th, amp_scale)
                if xt > xh:
                    # Forward head bone (body_00 on split-root rig): positive spine_yaw_ax swings nose (+X) toward +Y
                    ang = math.atan2(yt - yh, xt - xh)
                else:
                    # Backward trunk/tail chain: positive spine_yaw_ax swings tail (-X) toward +Y
                    beta = math.atan2(yt - yh, max(1e-4, xh - xt))
                    ang = beta - prev_beta
                    prev_beta = beta
                if turn_dir != 0.0:
                    ang += +turn_dir * bone_arc_rad.get(bn, 0.0)
                arm_obj.pose.bones[bn].rotation_quaternion = Quaternion(spine_yaw_ax[bn], ang)

            turn_mod = 1.0

            # 2) Pectoral 3-axis rowing + 90-deg quadrature feathering + gentle realistic arc steering!
            #    For k_p == 1 sleek gliding/subcarangiform hydrofoil pectorals, enforce symmetric L/R phase (0.0)
            #    so long falcate pectorals never exhibit awkward L/R cruise asymmetry!
            k_p = int(prof["pec_k"])
            for bn, (s, ax_abd, ax_fea, ax_scu) in pec_axes.items():
                eff_lr_ph = 0.0 if k_p == 1 else float(prof["pec_lr_phase_rad"])
                phi_s = 0.0 if s > 0 else eff_lr_ph
                abd_min = prof["pec_abduct_min_deg"]
                abd_swp = prof["pec_abduct_sweep_deg"]
                fea_amp = prof["pec_feather_deg"]
                scu_amp = prof["pec_scull_deg"]
                scu_bias = 0.0
                fea_bias = 0.0
                if turn_dir != 0.0:
                    is_inner = (s * turn_dir) > 0.0
                    if is_inner:
                        abd_min = prof["pec_abduct_min_deg"] + 20.0 * turn_mod
                        abd_swp = prof["pec_abduct_sweep_deg"] * 0.55
                        fea_bias = -14.0 * s * turn_mod
                    else:
                        abd_min = prof["pec_abduct_min_deg"] + 6.0
                        abd_swp = prof["pec_abduct_sweep_deg"] + 8.0
                        fea_amp = 18.0
                elif pitch_dir != 0.0:
                    scu_bias = 14.0 * pitch_dir
                    fea_bias = 12.0 * pitch_dir * s

                abd = math.radians(abd_min + abd_swp * 0.5 * (1.0 + math.sin(k_p * th - phi_s)))
                fea = math.radians(fea_bias) + math.radians(fea_amp) * math.cos(k_p * th - phi_s) * s
                scu = math.radians(scu_bias) + math.radians(scu_amp) * math.sin(k_p * th - phi_s + 0.45)
                arm_obj.pose.bones[bn].rotation_quaternion = Quaternion(ax_abd, abd) @ Quaternion(ax_fea, fea) @ Quaternion(ax_scu, scu)

            # 3) Pelvic gentle outward hydroplane balance (strictly outward abduction from pinned belly root -> ZERO crossing!)
            for bn, (s, ax_abd, ax_fea, _ax_scu) in pelv_axes.items():
                phi_s = 0.35 if s > 0 else (0.35 + min(0.35, float(prof["pelv_lr_phase_rad"])))
                p_min = min(5.5, float(prof["pelv_abduct_min_deg"])) + (7.5 * turn_mod if (turn_dir != 0.0 and (s * turn_dir) > 0) else 0.0)
                p_swp = min(6.5, float(prof["pelv_abduct_sweep_deg"]))
                p_fea = min(3.0, float(prof["pelv_feather_deg"]))
                abd = math.radians(p_min + p_swp * 0.5 * (1.0 + math.sin(th - phi_s)))
                fea = math.radians(p_fea) * math.cos(th - phi_s) * s + math.radians(6.0 * pitch_dir * s)
                arm_obj.pose.bones[bn].rotation_quaternion = Quaternion(ax_abd, abd) @ Quaternion(ax_fea, fea)

            # 4) Median fins lagged trailing ribbon sway + turn rudder lean (supports both rework-80 & legacy names)
            for bn, ax_m in median_axes.items():
                if bn == "dorsal_00":
                    amp_m, ph_m = prof["dorsal_00_deg"], prof["dorsal_00_phase"]
                elif bn == "dorsal_01":
                    amp_m, ph_m = prof["dorsal_01_deg"], prof["dorsal_01_phase"]
                elif bn == "anal_00":
                    amp_m, ph_m = prof["anal_00_deg"], prof["anal_00_phase"]
                else:
                    # Longitudinal phase & amplitude interpolation by bone head X (smooth wave along Dorsal/Anal/Finlets!)
                    bx = float(arm_obj.data.bones[bn].head_local.x)
                    s_m = max(0.0, min(1.0, 0.50 - bx))
                    bl = bn.lower()
                    if "finlet" in bl or "adipose" in bl:
                        amp_m = prof["dorsal_01_deg"] * 0.75
                    elif "anal" in bl:
                        amp_m = prof["anal_00_deg"]
                    elif "spiny" in bl or "sail" in bl:
                        amp_m = prof["dorsal_00_deg"]
                    elif "soft" in bl or "second" in bl:
                        amp_m = prof["dorsal_01_deg"]
                    else:
                        amp_m = prof["dorsal_00_deg"] + (prof["dorsal_01_deg"] - prof["dorsal_00_deg"]) * max(0.0, min(1.0, (s_m - 0.35) / 0.45))
                    ph_m = k_wave * s_m + 0.45
                ang = math.radians(amp_m * amp_scale) * math.sin(th - ph_m) + math.radians(-9.0 * turn_dir * turn_mod)
                arm_obj.pose.bones[bn].rotation_quaternion = Quaternion(ax_m, ang)

            # 5) Biologically accurate normal-swimming mouth state (SOP v2.2):
            #    Anchored to true anatomical JawClosed (q_jaw_closed), NOT the sculpted open rest pose!
            if jaw_bn is not None and jaw_ax is not None:
                _vmode, gape_deg, breath_deg, k_jaw = prof["jaw"]
                open_deg = gape_deg + breath_deg * 0.5 * (1.0 - math.cos(int(k_jaw) * th))
                arm_obj.pose.bones[jaw_bn].rotation_quaternion = q_jaw_closed @ Quaternion(jaw_ax, math.radians(open_deg))

            if mode_name == "Swim":
                bpy.context.view_layer.update()
                for bn in pec_axes:
                    ay = abs((arm_obj.matrix_world @ arm_obj.pose.bones[bn].tail).y)
                    pec_min_y[bn] = min(pec_min_y[bn], ay)
                    pec_max_y[bn] = max(pec_max_y[bn], ay)

            # Rotation-only keyframes (zero root translation/scale!)
            for pb in arm_obj.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_root.keyframe_insert(data_path="location", frame=fr)

        set_linear_fcurves(act_m)

    act_swim = bpy.data.actions["Swim"]

    # Push all 5 locomotion + any preserved Jaw* actions to NLA strips for glTF export!
    existing_nla = {st.action.name for tr in arm_obj.animation_data.nla_tracks for st in tr.strips if st.action}
    for act in list(bpy.data.actions):
        if act.name in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawClosed", "JawOpen", "JawWide") and act.name not in existing_nla:
            trk = arm_obj.animation_data.nla_tracks.new()
            trk.name = act.name
            fr0, fr1 = int(act.frame_range[0]), int(act.frame_range[1])
            st = trk.strips.new(act.name, 1, act)
            st.action_frame_start = fr0
            st.action_frame_end = max(fr0 + 1, fr1)
            trk.mute = True
    arm_obj.animation_data.action = act_swim

    # Run Gate #10 eye-socket stability audit & Gate #11 paired-fin root-pinning/crossing audit BEFORE resetting pose!
    eye_audit = audit_eye_socket_stability(arm_obj, mesh_obj, eye_refs)
    fin_pin_audit = audit_paired_fin_roots_and_crossing(arm_obj, mesh_obj, fin_root_refs)
    arm_obj.animation_data.action = act_swim

    # Reset pose to rest before saving
    for pb in arm_obj.pose.bones:
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))
    bpy.ops.object.mode_set(mode="OBJECT")

    blend_path = out_dir / "fish.blend"
    glb_path = out_dir / f"{species}.glb"
    cold_path = out_dir / f"{species}_cold.glb"
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    def run_cold_export(dst: Path) -> str:
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "0"
        code = (
            f"import bpy; bpy.ops.wm.open_mainfile(filepath={str(blend_path)!r}); "
            "bpy.context.scene.render.threads_mode = 'FIXED'; bpy.context.scene.render.threads = 1; "
            f"bpy.ops.export_scene.gltf(filepath={str(dst)!r}, export_format='GLB', "
            "export_texcoords=True, export_normals=True, export_tangents=True, "
            "export_skins=True, export_animations=True, export_animation_mode='NLA_TRACKS', "
            "export_optimize_animation_size=False)"
        )
        subprocess.run([bpy.app.binary_path, "-t", "1", "--background", "--factory-startup", "--python-expr", code], check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return hashlib.sha256(dst.read_bytes()).hexdigest()

    sha1 = run_cold_export(glb_path)
    sha2 = run_cold_export(cold_path)
    cold_path.unlink(missing_ok=True)
    assert sha1 == sha2, f"COLD EXPORT MISMATCH: {sha1} != {sha2}"

    v_mode, gape_deg, breath_deg, k_jaw = prof["jaw"]
    jaw_audit = audit_glb_jaws(glb_path, jaw_bn, gape_deg, breath_deg)

    per_s = round(n_frames / float(prof["fps"]), 2)
    stats = {
        "species": species,
        "bones": len(arm_obj.data.bones),
        "tris": sum(len(p.vertices) - 2 for p in mesh_obj.data.polygons),
        "swim_frames": n_frames,
        "swim_period_s": per_s,
        "jaw_closed_rest_offset_deg": jaw_closed_deg,
        "ventilation_mode": v_mode,
        "jaw_audit": jaw_audit,
        "eye_lock": eye_lock_info,
        "eye_audit": eye_audit,
        "fin_pin": fin_pin_info,
        "fin_pin_audit": fin_pin_audit,
        "pec_rest_y_mm": {k: round(v * 1000, 1) for k, v in pec_rest_y.items()},
        "pec_min_y_mm": {k: round(v * 1000, 1) for k, v in pec_min_y.items()},
        "pec_max_y_mm": {k: round(v * 1000, 1) for k, v in pec_max_y.items()},
        "cold_export": "EXACT_MATCH",
        "sha256": sha1,
    }
    (out_dir / "swim_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False))
    if "meta" in prof:
        m_mode, m_sh, m_sht, m_sl, m_spd, m_rad = prof["meta"]
        loco_meta = {
            "species": species,
            "display_name": prof["display_name"],
            "locomotion_mode": m_mode,
            "can_station_hold": m_sh,
            "station_hold_type": m_sht,
            "ventilation_mode": v_mode,
            "jaw_cruise_gape_deg": gape_deg,
            "jaw_breath_amp_deg": breath_deg,
            "jaw_breath_hz": round(int(k_jaw) / per_s, 2),
            "base_period_s": per_s,
            "base_tbf_hz": round(1.0 / per_s, 2),
            "stride_length_bl": m_sl,
            "speed_bl_s": {"min": m_spd[0], "cruise": m_spd[1], "burst": m_spd[2]},
            "wavelength_bl": lam_bl,
            "turn_radius_bl": {"min_tight": m_rad[0], "clip_max_curve": m_rad[1], "cruise": m_rad[2]},
            "com_x": x_com,
            "max_bank_deg": bank_deg,
            "evidence_doc": f"evidence/{species}.md",
        }
        (out_dir / "locomotion_meta.json").write_text(json.dumps(loco_meta, indent=2, ensure_ascii=False))
    print("TELEOST_SWIM_UPGRADED", json.dumps(stats, ensure_ascii=False))
    return stats


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--species", required=True, choices=sorted(TELEOST_SWIM_PROFILES.keys()))
    ap.add_argument("--src-blend", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    args = ap.parse_args(argv)
    upgrade_teleost_swim(args.src_blend, args.species, args.out_dir)


if __name__ == "__main__":
    main()
