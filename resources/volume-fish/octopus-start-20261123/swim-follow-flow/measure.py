"""Measure visible wrist bending from the rendered silhouettes at native source timestamps.

Example: python measure.py --old path/to/old/plates --new path/to/new/plates --output flow-check.json
"""
import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d


PREVIOUS = Path(__file__).resolve().parent.parent / "swim-follow-23-42"
SOURCE = PREVIOUS.parent / "glide-r30/references/opposite.mp4"
FRAMES = np.arange(55, 101)
ARMS = [0, 1, 2, 6, 7]
STATIONS = np.arange(10, 30)


def unit(x):
    return x / np.maximum(1e-8, np.linalg.norm(x, axis=-1, keepdims=True))


def part_mask(image, source):
    if source:
        foreground = image[:, :, 2] > 76
    else:
        bg = np.median(image[:8, :8], axis=(0, 1))
        foreground = np.max(np.abs(image.astype(float) - bg), axis=2) > 4
    # Remove single-pixel flicker and small sucker gaps; keep the open spaces between wrists.
    smoothed = cv2.GaussianBlur(foreground.astype(np.float32), (0, 0), 1.0)
    return smoothed


def edge_points(field, guides):
    """Read both rasterized edges. A digitized arm serves only to place the sampling rays."""
    tangents = unit(np.gradient(gaussian_filter1d(guides, .8, axis=1), axis=1))
    normals = tangents[:, :, ::-1].copy()
    normals[:, :, 0] *= -1.
    offsets = np.arange(-31., 31.25, .25)
    rays = guides[:, :, None, :] + normals[:, :, None, :] * offsets[None, None, :, None]
    xy = rays.reshape((-1, len(offsets), 2)).astype(np.float32)
    values = cv2.remap(field, xy[:, :, 0], xy[:, :, 1], cv2.INTER_LINEAR).reshape(rays.shape[:-1])
    # Center and width only where the chosen foreground run has two visible boundaries.
    centers = np.full(guides.shape, np.nan)
    exterior = np.full(guides.shape, np.nan)
    widths = np.full(guides.shape[:2], np.nan)
    for arm in range(len(guides)):
        for j in STATIONS:
            v = values[arm, j]
            if arm in (2, 7):
                # The L_II lower outline and R_IV upper outline face open water.
                # A long uninterrupted background run rules out sampling internal ridges.
                outward = 1. if arm == 2 else -1.
                vout = v if outward == 1. else v[::-1]
                candidates = []
                for edge in np.where((vout[:-1]>.5) & (vout[1:]<=.5))[0]:
                    t = offsets[edge]+.25*(.5-vout[edge])/(vout[edge+1]-vout[edge])
                    if -6. < t < 19. and vout[edge-16:edge-5].mean() > .85 and np.max(vout[edge+12:edge+40])<.15:
                        candidates.append(t)
                if len(candidates)==1:
                    exterior[arm,j] = guides[arm,j]+normals[arm,j]*outward*candidates[0]
            starts = np.where((v[:-1] < .5) & (v[1:] >= .5))[0]
            ends = np.where((v[:-1] >= .5) & (v[1:] < .5))[0]
            intervals = []
            for i in starts:
                tail = ends[ends > i]
                if not len(tail):
                    continue
                k = tail[0]
                a = offsets[i] + .25 * (.5-v[i])/(v[i+1]-v[i])
                b = offsets[k] + .25 * (.5-v[k])/(v[k+1]-v[k])
                if 4 <= b-a <= 32 and abs((a+b)/2.) <= 13 and a < 6 and b > -6:
                    intervals.append((a,b))
            if not intervals:
                continue
            a,b = min(intervals, key=lambda ab: abs(ab[0]+ab[1]))
            centers[arm,j] = guides[arm,j] + normals[arm,j]*(a+b)/2.
            widths[arm,j] = b-a
    return centers,widths,exterior


def hook_pixels(fields, tip):
    """Count the rendered silhouette in a fixed open-water patch around L_III."""
    x, y = np.rint(tip).astype(int)
    radius = 16
    rows = slice(y-radius, y+radius+1)
    cols = slice(x-radius, x+radius+1)
    # Fixed 33x33 native review pixels. The originally digitized tip locates
    # the same patch for every take, without translating or warping the model.
    target = fields[0][rows,cols] >= .5
    record = []
    for field in fields:
        model = field[rows,cols] >= .5
        overlap = np.count_nonzero(model & target)
        union = np.count_nonzero(model | target)
        record.append({"source_pixels":int(target.sum()),"model_pixels":int(model.sum()),
                       "overlap_pixels":overlap,"union_pixels":union,
                       "intersection_over_union":round(overlap/union,4)})
    return record


def measure_views(folders):
    data = json.loads((PREVIOUS / "reference_tracks.json").read_text(encoding="utf8"))
    if data["source_sha256"] != hashlib.sha256(SOURCE.read_bytes()).hexdigest():
        raise ValueError("The reference video does not match the arm-identity annotations")
    if not np.array_equal(data["frames"][:len(FRAMES)], FRAMES):
        raise ValueError("The annotation frames do not cover the requested timestamps")
    side = 2. * np.asarray(data["side"])
    cap = cv2.VideoCapture(str(SOURCE))
    if abs(cap.get(cv2.CAP_PROP_FPS) - 24.) > .01:
        raise ValueError("The native timestamp comparison requires a 24 fps reference")
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(FRAMES[0]))
    tracks, widths, outlines = [], [], []
    tip_patches = {}
    for f in FRAMES:
        ok, image = cap.read()
        if not ok:
            raise RuntimeError(f"Could not decode source frame {f}")
        images = [cv2.resize(image,(720,720),interpolation=cv2.INTER_AREA)]
        for folder in folders:
            model = cv2.imread(str(folder / f"side-{f:03}.png"))
            if model is None or model.shape[:2] != (720,720):
                raise RuntimeError(f"Expected a whole, uncropped 720-square Godot capture for {f}")
            images.append(model)
        centers, diameters, edges = [], [], []
        fields = [part_mask(im, k==0) for k, im in enumerate(images)]
        if 65 <= f <= 80 or 86 <= f <= 100:
            tip_patches[int(f)] = hook_pixels(fields, side[f-55,1,-1])
        for field in fields:
            c,w,e = edge_points(field,side[f-55])
            centers.append(c)
            diameters.append(w)
            edges.append(e)
        tracks.append(centers)
        widths.append(diameters)
        outlines.append(edges)
    cap.release()
    pos = np.swapaxes(tracks,0,1)
    wide = np.swapaxes(widths,0,1)
    valid = np.isfinite(pos).all(axis=(0,4))
    # Exclude ambiguous intersections where another visible guide lies close to this sample.
    for i in range(len(FRAMES)):
        for a in ARMS:
            if data["visibility"][i][a] != "visible_distal":
                valid[i,a] = False
                continue
            others = [b for b in ARMS if b != a and data["visibility"][i][b]=="visible_distal"]
            branches = side[i,others].reshape((-1,2))
            distance = np.linalg.norm(side[i,a,:,None,:]-branches[None,:,:],axis=-1).min(axis=1)
            valid[i,a] &= distance >= 14.
    for a in set(range(8))-set(ARMS):
        valid[:,a] = False
    pos[:,~valid] = np.nan
    return pos,wide,np.swapaxes(outlines,0,1),tip_patches,data["source_sha256"]


def angle(v):
    return np.rad2deg(np.arctan2(v[...,1],v[...,0]))


def change(v,axis):
    return (np.diff(v,axis=axis)+180.)%360.-180.


def stats(a):
    a = a[np.isfinite(a)]
    if not len(a):
        return {"n":0}
    return {"n":len(a), "median":round(float(np.median(a)),3),
            "p90":round(float(np.percentile(a,90)),3),"mean":round(float(a.mean()),3)}


def outside_angles(outlines):
    # A line fit through five successive silhouette samples suppresses pixel-scale
    # contour noise without smoothing across time. The test can therefore detect stalls.
    angles = np.full(outlines.shape[:-1],np.nan)
    for j in range(12,28):
        pts = outlines[:,:,:,j-2:j+3]
        dist = np.arange(-2,3)/10.
        tangent = np.einsum("vfasd,s->vfad",pts,dist)
        angles[:,:,:,j] = angle(tangent)
    common = np.isfinite(angles).all(0)
    angles[:,~common] = np.nan
    velocity=change(angles,1)
    accel=change(velocity,1)
    turn=(angles[:,:,:,3:]-angles[:,:,:,:-3]+180)%360-180
    metric=[]
    for i in range(len(outlines)):
        metric.append({
            "edge_tangent_error_deg":stats(abs(angles[i]-angles[0])),
            "edge_tangent_acceleration_deg_per_frame2":stats(abs(accel[i])),
            "edge_turn_error_degrees":stats(abs(turn[i]-turn[0])),
            "edge_turn_change_error_degrees_per_frame":stats(abs(np.diff(turn[i],axis=0)-np.diff(turn[0],axis=0))),
        })
        # In this region the lower outside arm visibly straightens before its
        # middle develops its next reverse bend. Keep one fixed test for all takes.
        values=angles[i,:,2,18]-angles[i,:,2,13]
        window=(FRAMES>=79)&(FRAMES<=95)
        crossings=[]
        for f in np.flatnonzero(window[:-1] & window[1:] & (values[:-1]>=0.) & (values[1:]<0.)):
            t=FRAMES[f]+values[f]/(values[f]-values[f+1])
            crossings.append(round(float(t),2))
        metric[-1]["L_II_midshaft_event"]={
            "image_edge":"outer edge facing open water; two local tangents through five edge samples each",
            "stations_of_32":[13,18],"source_frame_window":[79,95],
            "positive_to_negative_turn_frames":crossings,
            "f88_bearings_deg":[round(float(n),2) if np.isfinite(n) else None
                                for n in angles[i,88-55,2,[13,18]]],
            "f88_turn_deg":round(float(values[88-55]),2) if np.isfinite(values[88-55]) else None,
        }
    return metric,angles


def report(pos):
    # Angle of a 4-station chord and its evolution; translation does not enter this quantity.
    bearing = angle(pos[:,:,:,4:]-pos[:,:,:,:-4])
    velocity = change(bearing,1)
    acceleration = change(velocity,1)
    bend = (bearing[:,:,:,3:]-bearing[:,:,:,:-3]+180.)%360.-180.
    metrics = []
    for i in range(len(pos)):
        metrics.append({
            "visible_shaft_angle_error_degrees":stats(abs((bearing[i]-bearing[0]+180.)%360.-180.)),
            "angular_velocity_error_degrees_per_frame":stats(abs(velocity[i]-velocity[0])),
            "angular_acceleration_degrees_per_frame2":stats(abs(acceleration[i])),
            "bend_shape_error_degrees":stats(abs(bend[i]-bend[0])),
            "bend_change_error_degrees_per_frame":stats(abs(change(bend[i],0)-change(bend[0],0))),
        })
    return metrics


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--old",type=Path,required=True)
    ap.add_argument("--new",type=Path)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--scratch",type=Path,help="Optional independent edge observations for inspection")
    args=ap.parse_args()
    folders=[args.old]+([args.new] if args.new is not None else [])
    observed,widths,edges,tip_patches,source_sha=measure_views(folders)
    outer,angles=outside_angles(edges)
    result = {
        "method":"Pixel centers between opposite silhouette edges, at observed arm stations 10..29 of 32. 720-square, fixed unregistered camera. 24 fps samples 55..100. Occluded or merged edges excluded across all compared takes. Surface material identities across views are inferred.",
        "source_sha256":source_sha,
        "source_sample_frames":FRAMES.tolist(),
        "source_fps":24,
        "captures":[json.loads((p/"side-capture.json").read_text(encoding="utf8"))["asset_sha256"] for p in folders],
        "metrics": dict(zip(["reference","previous","new"],report(observed)))
    }
    result["exterior_contour_metrics"] = dict(zip(["reference","previous","new"],outer))
    labels = ["reference","previous","new"][:len(folders)+1]
    for key, first, last in (("L_III_distal_silhouette",65,80),
                             ("L_III_second_curl_silhouette",89,98),
                             ("L_III_final_tip_silhouette",99,100)):
        local = [f for f in tip_patches if first <= f <= last]
        measurements = {}
        for i, tag in enumerate(labels):
            per_frame = {f:tip_patches[f][i]["intersection_over_union"] for f in local}
            measurements[tag] = {
                "mean_frame_IoU":round(float(np.mean(list(per_frame.values()))),4),
                "per_frame_IoU":per_frame,
            }
        result[key] = {
            "method":"Unregistered 33x33 review pixels surrounding the original distal L_III identity marker. Source and Godot masks use the same slight edge prefilter. Includes changes in position, width and shape.",
            "frames":[first,last], "measurements":measurements,
        }
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf8")
    if args.scratch:
        np.savez(args.scratch,observed=observed,widths=widths,edges=edges,angles=angles)
    print(json.dumps(result["metrics"],indent=2))


if __name__=="__main__":
    main()
