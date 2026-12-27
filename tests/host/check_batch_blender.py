"""Run full CLI against generated .blend files, verifying issue and exit contracts."""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]

def run(args, expected):
    completed = subprocess.run(args, cwd=ROOT, check=False)
    if completed.returncode != expected:
        raise RuntimeError(f"Expected exit {expected}, got {completed.returncode}: {args}")

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        scenes = base / "scenes"
        run([args.blender, "-b", "--factory-startup", "--python-exit-code", "5",
             "--python", str(ROOT / "tests/host/make_blender_fixtures.py"), "--", str(scenes)], 0)
        original = {p: digest(p) for p in scenes.glob("*.blend")}
        command = [sys.executable, str(ROOT / "scripts/audit_assets.py")]
        options = ["--blender", args.blender, "--timeout", "60"]
        report = base / "audit"
        run([*command, str(scenes), "--output", str(report), *options], 1)
        summary = json.loads((report / "summary.json").read_text())
        rows = {Path(r["scene"]).stem: r for r in summary["scenes"]}
        assert {k: v["status"] for k, v in rows.items()} == {
            "clean": "PASS", "warning": "PASS", "broken": "BLOCKED", "empty": "EMPTY"}
        assert rows["warning"]["warnings"] >= 1
        assert rows["broken"]["errors"] >= 2
        with (report / "issues.csv").open(encoding="utf-8-sig", newline="") as handle:
            findings = list(csv.DictReader(handle))
        assert {"uv.missing", "transform.negative_scale", "audit.empty", "transform.non_unit_scale"} <= {
            r["rule_id"] for r in findings}
        assert ET.parse(report / rows["empty"]["junit"]).getroot().attrib["failures"] == "1"
        assert ET.parse(report / rows["broken"]["junit"]).getroot().attrib["failures"] == str(rows["broken"]["errors"])
        strict = base / "strict"
        run([*command, str(scenes / "warning.blend"), "--output", str(strict),
             "--warnings-as-errors", *options], 1)
        assert json.loads((strict / "summary.json").read_text())["scenes"][0]["status"] == "BLOCKED"
        unknown = base / "unknown"
        run([*command, str(scenes / "clean.blend"), "--output", str(unknown),
             "--profile", "NONEXISTENT_PROFILE", *options], 2)
        assert json.loads((unknown / "summary.json").read_text())["scenes"][0]["status"] == "RUNNER_ERROR"
        assert {p: digest(p) for p in scenes.glob("*.blend")} == original
        print("PASS: real batch audit, warnings gate, empty gate, invalid profile, source hashes and report contracts")

if __name__ == "__main__":
    main()
