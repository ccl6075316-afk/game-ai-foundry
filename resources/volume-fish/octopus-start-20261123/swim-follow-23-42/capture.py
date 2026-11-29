"""Run the Godot review on a Windows private desktop and save its side-view frames."""

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
from ctypes import wintypes

import win32event
import win32process


STUDY = Path(__file__).resolve().parent
PROJECT = STUDY.parent / "arms-r26/review"
LOCAL_ENGINE = Path("E:/Godot_v4.6.1-stable_mono_win64/Godot_v4.6.1-stable_mono_win64.exe")


def run_on_hidden_desktop(command):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateDesktopW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    ]
    user32.CreateDesktopW.restype = wintypes.HANDLE
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    name = "OctopusFollow" + uuid.uuid4().hex
    desktop = user32.CreateDesktopW(name, None, None, 0, 0x01FF, None)
    if not desktop:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        startup = win32process.STARTUPINFO()
        startup.lpDesktop = name
        process, thread, _, _ = win32process.CreateProcess(
            None, subprocess.list2cmdline(command), None, None, False,
            subprocess.CREATE_NO_WINDOW, None, None, startup,
        )
        try:
            if win32event.WaitForSingleObject(process, 180_000) != 0:
                win32process.TerminateProcess(process, 6)
                raise TimeoutError("Godot capture exceeded 180 seconds")
            return win32process.GetExitCodeProcess(process)
        finally:
            thread.Close()
            process.Close()
    finally:
        user32.CloseDesktop(desktop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--asset", type=Path, default=STUDY / "swim.glb")
    parser.add_argument("--camera", type=Path, default=STUDY / "camera.json")
    parser.add_argument("--tips", action="store_true", help="Render only each arm's distal skin weights")
    parser.add_argument("--godot", default=os.getenv("GODOT_EXE") or shutil.which("godot") or LOCAL_ENGINE)
    args = parser.parse_args()
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    review = STUDY / "Review.gd"
    asset_digest = hashlib.sha256(args.asset.read_bytes()).hexdigest()
    camera_digest = hashlib.sha256(args.camera.read_bytes()).hexdigest() if args.camera.exists() else None
    pass_name = "tip" if args.tips else "side"
    log = dest / f"{pass_name}-capture.log"
    exit_code = run_on_hidden_desktop([
        str(args.godot), "--path", str(PROJECT), "--script", str(review),
        "--resolution", "720x720", "--rendering-method", "gl_compatibility",
        "--audio-driver", "Dummy", "--max-fps", "120", "--log-file", str(log),
        "--", "--asset", str(args.asset.resolve()), "--camera", str(args.camera.resolve()),
        "--plates", str(dest), *(["--tips"] if args.tips else []),
    ])
    if exit_code:
        return exit_code
    if f"Finished {pass_name} pass" not in log.read_text(encoding="utf8", errors="replace"):
        raise RuntimeError("Godot did not finish the requested frame pass")
    if hashlib.sha256(args.asset.read_bytes()).hexdigest() != asset_digest:
        raise RuntimeError("The GLB changed during this capture")
    stamp = {"asset_sha256": asset_digest, "review_sha256": hashlib.sha256(review.read_bytes()).hexdigest(),
             "camera_override_sha256": camera_digest}
    (dest / f"{pass_name}-capture.json").write_text(json.dumps(stamp, indent=2), encoding="utf8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
