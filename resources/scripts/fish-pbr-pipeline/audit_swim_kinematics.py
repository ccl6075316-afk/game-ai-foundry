import bpy, math, sys, json
import numpy as np
from mathutils import Vector

mode = sys.argv[sys.argv.index("--") + 1]
blend_path = sys.argv[sys.argv.index("--") + 2]
axis_idx = 2 if mode == "whale" else 1  # Z for cetacean vertical wave, Y for fish/shark lateral wave

bpy.ops.wm.open_mainfile(filepath=blend_path)
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
arm.animation_data.action = bpy.data.actions["Swim"]
act = bpy.data.actions["Swim"]
fr0, fr1 = int(act.frame_range[0]), int(act.frame_range[1])
n_steps = max(24, fr1 - fr0)

# Sample 21 axial bins from snout (+0.50) to tail (-0.50) using actual mesh rest X
deps = bpy.context.evaluated_depsgraph_get()
bpy.context.scene.frame_set(fr0)
me_rest = mesh.data
xs_rest = np.array([v.co.x for v in me_rest.vertices])
ys_rest = np.array([v.co.y for v in me_rest.vertices])
zs_rest = np.array([v.co.z for v in me_rest.vertices])
# Restrict to midline core vertices (|y| small) to ignore pectoral fins!
y_lim = 0.045 if mode != "bass" else 0.035
core_mask = np.abs(ys_rest) < y_lim

stations = np.linspace(0.48, -0.48, 21)
station_vids = []
for sx in stations:
    idx = np.where(core_mask & (np.abs(xs_rest - sx) < 0.025))[0]
    if len(idx) < 3:
        idx = np.where(np.abs(xs_rest - sx) < 0.035)[0]
    station_vids.append(idx)

# Also find dorsal rostrum profile (+0.48 vs +0.28) for pitch trim audit
def top_z_at(x_t, coords):
    idx = np.where((np.abs(xs_rest - x_t) < 0.022) & (np.abs(ys_rest) < 0.035))[0]
    return float(np.percentile(coords[idx, 2], 95)) if len(idx) else 0.0

disp = np.zeros((n_steps, len(stations)), dtype=np.float64)
rostrum_angles = []
for ti in range(n_steps):
    fr = fr0 + (ti / float(n_steps)) * (fr1 - fr0)
    bpy.context.scene.frame_set(int(round(fr)))
    bpy.context.view_layer.update()
    me_ev = mesh.evaluated_get(deps).to_mesh()
    co = np.array([v.co[:] for v in me_ev.vertices], dtype=np.float64)
    for si, vids in enumerate(station_vids):
        disp[ti, si] = float(np.mean(co[vids, axis_idx]))
    z_nose = top_z_at(0.46, co)
    z_head = top_z_at(0.26, co)
    rostrum_angles.append(math.degrees(math.atan2(z_nose - z_head, 0.20)))
    mesh.evaluated_get(deps).to_mesh_clear()

# Remove mean per station to compute oscillation amplitude and phase (1st harmonic FFT!)
mean_pos = disp.mean(axis=0)
osc = disp - mean_pos[None, :]
p2p = (osc.max(axis=0) - osc.min(axis=0)) * 100.0  # in % BL (since L=1.0)
fft1 = np.fft.rfft(osc, axis=0)[1, :]  # fundamental harmonic
phases_rad = np.unwrap(-np.angle(fft1))
phases_deg = np.degrees(phases_rad - phases_rad[0])

# Measure phase difference between snout (si=0, x=+0.48) and tail tip (si=-1, x=-0.48)
raw_head_tail_deg = (math.degrees(np.angle(fft1[0]) - np.angle(fft1[-1])) + 180.0) % 360.0 - 180.0
# Wavelength from posterior active region (stations 6..18)
dphi = phases_rad[-2] - phases_rad[5]
dx = abs(stations[-2] - stations[5])
wl_bl = (2.0 * math.pi * dx / abs(dphi)) if abs(dphi) > 0.2 else 99.0

node_i = int(np.argmin(p2p[:12]))
print(f"\n=== BIOMECHANICAL AUDIT: {mode.upper()} ===")
print(f"  Period: {(fr1-fr0)/30.0:.2f}s ({30.0/(fr1-fr0):.2f} Hz)")
print(f"  Rostrum dorsal pitch: mean={np.mean(rostrum_angles):+.1f} deg | min={np.min(rostrum_angles):+.1f} deg | max={np.max(rostrum_angles):+.1f} deg")
print(f"  Amplitude envelope (% BL p2p): snout={p2p[0]:.1f}% | node@{stations[node_i]:+.2f} ({(0.5-stations[node_i])*100:.0f}% from nose)={p2p[node_i]:.1f}% | mid(0.0)={p2p[10]:.1f}% | ped(-0.35)={p2p[17]:.1f}% | tail(-0.48)={p2p[-1]:.1f}%")
print(f"  Head-to-Tail phase diff (mod 360): {raw_head_tail_deg:+.1f} deg (0 deg = IN-PHASE, +/-180 deg = SEESAW!)")
print(f"  Total unwrapped phase lag snout->tail: {phases_deg[-1]:+.1f} deg | Est wavelength lambda/L = {wl_bl:.2f} BL")
print("  Station profile (x | p2p% | phase_deg):")
for si in range(0, len(stations), 2):
    print(f"    x={stations[si]:+.2f} | p2p={p2p[si]:5.1f}% | phase={phases_deg[si]:+6.1f} deg")
