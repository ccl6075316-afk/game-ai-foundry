"""Draw the same outward-facing wrist edge measured in three native renders at one source time."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from measure import PREVIOUS
sys.path.insert(0, str(PREVIOUS))
from compare import FRAME_TICKS, START, STOP, TIMEBASE, read_pair


def draw(old, new, observations, output):
    frame = 88
    _, source, candidate = next(row for row in read_pair(new) if row[0] == frame)
    previous = cv2.imread(str(old / f"side-{frame:03}.png"))
    edge = np.load(observations)["edges"][:, frame-55, 2]
    anchor = edge[0, 16]
    left, top = np.rint(anchor - [135, 95]).astype(int)
    width, height = 270, 190
    sheet = Image.new("RGB", (1220, 343), "#18252a")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 19)
    colors = ["#edb967", "#d9d9d9", "#63d8e8"]
    for i, (image, label) in enumerate(zip((source, previous, candidate), ("Seedance 原片", "项目章鱼 · 上一版", "项目章鱼 · 本版"))):
        x = 10 + i * 405
        image = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        image = image.crop((left, top, left+width, top+height)).resize((398, 280), Image.Resampling.LANCZOS)
        sheet.paste(image, (x, 43))
        pen.text((x, 8), label + "   3.67 秒", fill="white", font=font)
        # Show the source in all three panels, at exactly the same coordinates.
        for view in dict.fromkeys([0, i]):
            pts = edge[view, 11:22]
            for a, b in zip(pts, pts[1:]):
                if np.isfinite([a,b]).all():
                    line = (np.array([a,b]) - [left,top]) * [398/width,280/height] + [x,43]
                    pen.line([tuple(p) for p in line], fill=colors[view], width=2)
    sheet.save(output)


def wrist_video(old, new, path):
    tracks = json.loads((PREVIOUS / "reference_tracks.json").read_text(encoding="utf8"))
    tips = np.asarray(tracks["side"])[:, 1, -1] * 2.
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 19)
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "1192x352", "-r", str(TIMEBASE), "-i", "-", "-an", "-c:v", "libx264",
               "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for f, source, candidate in read_pair(new):
            previous = cv2.imread(str(old / f"side-{f:03}.png"))
            x, y = np.rint(tips[f - 55]).astype(int)
            box = (x - 114, y - 132, x + 94, y + 13)
            sheet = Image.new("RGB", (1192, 352), "#18252a")
            pen = ImageDraw.Draw(sheet)
            for j, (array, title) in enumerate(zip((source, previous, candidate), ("Seedance 原片", "项目章鱼 · 上一版", "项目章鱼 · 本版"))):
                im = Image.fromarray(cv2.cvtColor(array, cv2.COLOR_BGR2RGB))
                panel = im.crop(box).resize((388, 270), Image.Resampling.LANCZOS)
                sheet.paste(panel, (8+394*j, 42))
                pen.text((8+394*j, 7), title, font=font, fill="white")
            pen.text((8, 319), "腕尖局部  ·  原速  ·  三栏取自同一位置", fill="#c5d5d7", font=font)
            start = max(START, f*FRAME_TICKS)
            pen.text((1181, 319), f"原片 {start/TIMEBASE:.2f} 秒", fill="#c5d5d7", font=font, anchor="ra")
            ticks = min(STOP, (f+1)*FRAME_TICKS)-start
            encoder.stdin.write(sheet.tobytes()*ticks)
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("Wrist playback encoding failed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("old", "new", "observations", "output"):
        ap.add_argument(name, type=Path)
    ap.add_argument("--wrist-video", type=Path)
    args = ap.parse_args()
    draw(args.old, args.new, args.observations, args.output)
    if args.wrist_video:
        wrist_video(args.old, args.new, args.wrist_video)
