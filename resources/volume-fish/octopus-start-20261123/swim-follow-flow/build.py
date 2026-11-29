"""Rebuild the editable shot, cold-export it independently and finalize the runtime normals."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys

from flow_normals import repair

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "swim-follow-23-42"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finish(pose):
    asset = HERE / "swim.glb"
    check_file = HERE / "source-check.json"
    report = json.loads(check_file.read_text(encoding="utf8"))
    if not report["cold_export_identical"] or digest(asset) != digest(pose / "cold.glb"):
        raise ValueError("The two stock exports must match before finalizing surface shading")
    stock = digest(asset)
    normal_report = repair(asset, pose / "runtime.glb")
    repair(pose / "cold.glb", pose / "cold-runtime.glb")
    if digest(pose / "runtime.glb") != digest(pose / "cold-runtime.glb"):
        raise ValueError("Cold export finalization is not repeatable")
    # Copy into the destination directory before replacement, including when the
    # user's scratch directory and the project live on different volumes.
    import shutil
    temporary = HERE / "swim.tmp.glb"
    shutil.copyfile(pose / "runtime.glb", temporary)
    temporary.replace(asset)
    report.update(glb_sha256=digest(asset), stock_glb_sha256=stock, stock_cold_export_identical=True,
                  cold_export_identical=True, posed_skin_normal_errors=normal_report,
                  export_finalizer="flow_normals.py on both the authored and independently reopened export")
    check_file.write_text(json.dumps(report, indent=2), encoding="utf8")


def run(work, blender):
    donor, pose = work / "donor", work / "pose"
    donor.mkdir(parents=True, exist_ok=True)
    pose.mkdir(parents=True, exist_ok=True)
    background = [str(blender), "-b", "-t", "4", "--python-exit-code", "8", "-P"]
    subprocess.run(background + [str(HERE / "read_donor.py"), "--", str(donor)], check=True)
    subprocess.run([sys.executable, str(HERE / "flow.py"), str(donor), str(pose)], check=True)
    for tool in ("bake.py", "check.py"):
        subprocess.run(background + [str(OLD / tool), "--", "--destination", str(HERE), str(pose)], check=True)
    finish(pose)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("work", type=Path)
    ap.add_argument("--blender", type=Path, default=Path("E:/blender/blender.exe"))
    ap.add_argument("--finish-only", action="store_true", help="Finalize an already cold-checked pose directory")
    args = ap.parse_args()
    if args.finish_only:
        finish(args.work)
    else:
        run(args.work, args.blender)
