"""Compare the Godot capture and the Seedance source at the source's original cadence."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


STUDY = Path(__file__).resolve().parent
SOURCE = STUDY.parent / "glide-r30/references/opposite.mp4"
# At 120 ticks per second both the 24 fps source and the requested cut boundaries are integral.
TIMEBASE = 120
START = 276
STOP = 504
FRAME_TICKS = 5
FRAMES = range(START // FRAME_TICKS, (STOP - 1) // FRAME_TICKS + 1)
SIDE = 720


def read_pair(folder):
    source = cv2.VideoCapture(str(SOURCE))
    if not source.isOpened() or abs(source.get(cv2.CAP_PROP_FPS) - 24.0) > 0.001:
        raise ValueError("Expected a readable 24 fps source")
    source.set(cv2.CAP_PROP_POS_FRAMES, FRAMES.start)
    try:
        for frame in FRAMES:
            decoded, reference = source.read()
            model = cv2.imread(str(folder / f"side-{frame:03}.png"))
            if not decoded or model is None or model.shape[:2] != (SIDE, SIDE):
                raise ValueError(f"Could not read the registered pair at source frame {frame}")
            yield frame, cv2.resize(reference, (SIDE, SIDE), interpolation=cv2.INTER_AREA), model
    finally:
        source.release()


def largest_mask(visible):
    count, labels, stats, _ = cv2.connectedComponentsWithStats(visible.astype(np.uint8))
    if count < 2:
        raise ValueError("No lit octopus silhouette")
    index = int(stats[1:, cv2.CC_STAT_AREA].argmax() + 1)
    x, y, w, h = stats[index, :4].tolist()
    return labels == index, [x, y, x + w, y + h]


def compare(pairs):
    phases = []
    for frame, ref, model in pairs:
        start_tick = max(START, frame * FRAME_TICKS)
        end_tick = min(STOP, (frame + 1) * FRAME_TICKS)
        row = {"source_frame": frame, "source_s": start_tick / TIMEBASE,
               "model_s": (start_tick - START) / TIMEBASE, "ticks": end_tick - start_tick}
        bg = model[0, 0].astype(int)
        b, model_box = largest_mask(np.max(np.abs(model.astype(int) - bg), axis=2) > 2)
        red = ref[:, :, 2]
        scores = {}
        for threshold in (72, 90, 110):
            a, ref_box = largest_mask((red > threshold) & (red > ref[:, :, 0] * 0.84))
            scores[str(threshold)] = round(np.count_nonzero(a & b) / np.count_nonzero(a | b), 4)
            if threshold == 90:
                row.update({"ref_bbox_xyxy": ref_box, "model_bbox_xyxy": model_box})
        row["silhouette_iou"] = scores
        phases.append(row)
    return phases


def common_crop(phases):
    boxes = np.array([r[k] for r in phases for k in ("ref_bbox_xyxy", "model_bbox_xyxy")])
    x0, y0 = boxes[:, :2].min(axis=0)
    x1, y1 = boxes[:, 2:].max(axis=0)
    return (max(0, int(x0) - 32), max(0, int(y0) - 28),
            min(SIDE, int(x1) + 32), min(SIDE, int(y1) + 28))


def compare_tips(folder, phases):
    reference = json.loads((STUDY / "reference_tracks.json").read_text(encoding="utf8"))
    tags = reference["tags"]
    colors = [(255 if i & 1 else 0, 255 if i & 2 else 0, 255 if i & 4 else 0)
              for i in range(1, 8)] + [(255, 55, 55)]
    visible = {tag: [] for tag in tags}
    eyes = []
    for phase in phases:
        frame = phase["source_frame"]
        encoded = cv2.imread(str(folder / f"tip-{frame:03}.png"))
        if encoded is None:
            raise ValueError(f"Missing tip diagnostic for frame {frame}")
        rows, cols = np.where(encoded.max(axis=2) > 128)
        rgbs = encoded[rows, cols, ::-1].astype(int)
        frame_idx = reference["frames"].index(frame)
        iris = np.max(np.abs(rgbs - (0, 128, 255)), axis=1) <= 5
        if not np.any(iris):
            raise ValueError(f"Near pupil has no pixels in diagnostic frame {frame}")
        model_eye = np.array([cols[iris].mean(), rows[iris].mean()]) + 0.5
        ref_eye = np.array(reference["eye"][frame_idx]) * SIDE / 360.0
        eyes.append({"frame": frame, "ref_xy": ref_eye.round(2).tolist(),
                     "model_xy": model_eye.round(2).tolist()})
        for arm, (tag, color) in enumerate(zip(tags, colors)):
            if reference["visibility"][frame_idx][arm] != "visible_distal":
                continue
            belongs = np.max(np.abs(rgbs - color), axis=1) <= 5
            if not np.any(belongs):
                continue
            model = np.array([cols[belongs].mean(), rows[belongs].mean()]) + 0.5
            ref = np.array(reference["side"][frame_idx][arm][-1]) * SIDE / 360.0
            visible[tag].append({"frame": frame, "ref_xy": ref.round(2).tolist(),
                                 "model_tip_patch_xy": model.round(2).tolist(),
                                 "patch_pixels": int(belongs.sum())})
    result = {}
    for tag, rows in visible.items():
        result[tag] = {"matched_visible_frames": len(rows), "samples": rows}
        if not rows:
            continue
        for key in ("ref_xy", "model_tip_patch_xy"):
            xs = np.array([r[key][0] for r in rows])
            near_max = [r["frame"] for r, x in zip(rows, xs) if x >= xs.max() - 2.0]
            result[tag][key + "_rightmost_within_2px_frames"] = near_max
        error = np.array([np.subtract(r["ref_xy"], r["model_tip_patch_xy"]) for r in rows])
        result[tag]["median_tip_patch_distance_px"] = round(float(np.median(np.linalg.norm(error, axis=1))), 2)
    return {"measurement": "Unlit GPU pass on the actual deformed skin. Centroid of visible pixels "
                            "predominantly weighted to the two terminal bones, compared with the annotated "
                            "reference tip. Rows exclude occluded and partial reference tips or a hidden model "
                            "patch. Names are inferred from wrist roots. A projected material patch can sit "
                            "slightly proximal to the anatomical endpoint.",
            "near_eye_material": eyes, "arms": result}


def publish_video(output, pairs, phases, crop):
    left, top, right, bottom = crop
    panel_w = 626
    panel_h = round((bottom - top) * panel_w / (right - left))
    width = 2 * panel_w + 30
    height = (panel_h + 94 + 1) // 2 * 2
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    title = ImageFont.truetype(str(font_path), 23)
    label = ImageFont.truetype(str(font_path), 17)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
        "-pix_fmt", "rgb24", "-video_size", f"{width}x{height}", "-framerate", str(TIMEBASE),
        "-i", "-", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "17",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for (frame, ref, model), phase in zip(pairs, phases):
            panel = Image.new("RGB", (width, height), "#18252a")
            pen = ImageDraw.Draw(panel)
            pen.text((10, 8), "Seedance 原片", font=title, fill="#e8eeec")
            pen.text((20 + panel_w, 8), "项目章鱼 · Godot 实机", font=title, fill="#e8eeec")
            for x, image in ((10, ref), (20 + panel_w, model)):
                cut = image[top:bottom, left:right]
                rgb = Image.fromarray(cv2.cvtColor(cut, cv2.COLOR_BGR2RGB))
                panel.paste(rgb.resize((panel_w, panel_h), Image.Resampling.LANCZOS), (x, 49))
            pen.text((10, 55 + panel_h), "原速  ·  固定机位  ·  2.30–4.20 秒", font=label, fill="#c5d5d7")
            pen.text((width - 12, 55 + panel_h), f"原片 {phase['source_s']:.2f} 秒  /  帧 {frame}",
                     font=label, fill="#c5d5d7", anchor="ra")
            encoder.stdin.write(panel.tobytes() * phase["ticks"])
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("ffmpeg could not encode the comparison")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--output", type=Path, default=STUDY / "compare.mp4")
    parser.add_argument("--report", type=Path, default=STUDY / "screen-check.json")
    args = parser.parse_args()
    stamp = json.loads((args.capture / "side-capture.json").read_text(encoding="utf8"))
    have_tips = (args.capture / f"tip-{FRAMES.start:03}.png").is_file()
    if have_tips:
        other = json.loads((args.capture / "tip-capture.json").read_text(encoding="utf8"))
        if stamp != other:
            raise ValueError("The full and wrist-tip frames came from different Godot or asset revisions")
    pairs = list(read_pair(args.capture))
    phases = compare(pairs)
    crop = common_crop(phases)
    publish_video(args.output, pairs, phases, crop)
    report = {
        "source": "../glide-r30/references/opposite.mp4",
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "godot_capture": stamp,
        "source_s_interval": [2.3, 4.2], "source_fps": 24,
        "encoded_fps": TIMEBASE, "ticks": sum(p["ticks"] for p in phases),
        "registered_full_frame": [SIDE, SIDE], "fixed_crop_xyxy": crop,
        "silhouette_method": "Model: largest component differing from the flat background by over 2/255 "
                             "in any channel. Source: largest neutral bright component, tested at three "
                             "thresholds. Boxes refer to the complete 720x720 images before cropping.",
        "mean_silhouette_iou_threshold90": round(float(np.mean([p["silhouette_iou"]["90"] for p in phases])), 4),
        "frames": phases,
    }
    if have_tips:
        report["tip_diagnostics"] = compare_tips(args.capture, phases)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    print("Compared", len(phases), "source frames,", report["ticks"], "ticks; mean silhouette IoU",
          report["mean_silhouette_iou_threshold90"])


if __name__ == "__main__":
    main()
