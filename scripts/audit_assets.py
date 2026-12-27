#!/usr/bin/env python3
"""Read-only batch validation of trusted DCC scene files; one process per scene."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES = {".blend": "blender", ".ma": "maya", ".mb": "maya"}
FIELDS = ("scene", "object", "severity", "rule_id", "title", "message", "components")


def discover(inputs):
    files = set()
    for path in inputs:
        path = Path(path).resolve()
        if path.is_file() and path.suffix.lower() in SUFFIXES:
            files.add(path)
        elif path.is_dir():
            files.update(p.resolve() for p in path.rglob("*")
                         if p.is_file() and p.suffix.lower() in SUFFIXES)
        else:
            raise ValueError(f"Not a scene file or directory: {path}")
    if not files:
        raise ValueError("No .blend, .ma or .mb files found")
    return sorted(files, key=str)


def command(scene, args, report, junit):
    common = ["--profile", args.profile, "--output", str(report), "--junit", str(junit)]
    if args.profiles:
        common += ["--profiles", str(Path(args.profiles).resolve())]
    for rule in args.rules:
        common += ["--rules", str(Path(rule).resolve())]
    if args.warnings_as_errors:
        common += ["--warnings-as-errors"]
    if scene.suffix.lower() == ".blend":
        return [args.blender, "--background", "--factory-startup", "--disable-autoexec",
                str(scene), "--python-exit-code", "5", "--python",
                str(ROOT / "Blender/jam_validate_blend.py"), "--", *common]
    return [args.mayapy, str(ROOT / "Maya/jam_validate_maya.py"), str(scene), *common]


def read_report(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["schema"] != "jam-ta-tools.asset-report.v1":
        raise ValueError("Unexpected report schema")
    assets = report["assets"]
    if not isinstance(assets, list) or report["asset_count"] != len(assets):
        raise ValueError("Invalid asset count")
    for asset in assets:
        if not isinstance(asset["issues"], list):
            raise ValueError("Invalid issues")
        if any(issue["severity"] not in {"ERROR", "WARNING", "INFO"} for issue in asset["issues"]):
            raise ValueError("Invalid severity")
    for field, severity in (("error_count", "ERROR"), ("warning_count", "WARNING")):
        actual = sum(issue["severity"] == severity for asset in assets for issue in asset["issues"])
        if report[field] != actual:
            raise ValueError("Inconsistent report totals")
    return report


def audit(scene, args, output, index):
    prefix = f"{index:04d}-{scene.stem}"
    folder = output / prefix
    folder.mkdir()
    report, junit, log = folder / "report.json", folder / "junit.xml", folder / "host.log"
    started = time.monotonic()
    record = {"scene": str(scene), "host": SUFFIXES[scene.suffix.lower()],
              "status": "RUNNER_ERROR", "assets": 0, "errors": 0, "warnings": 0,
              "returncode": None, "detail": "", "log": str(log.relative_to(output))}
    rows = []
    try:
        with log.open("w", encoding="utf-8") as handle:
            completed = subprocess.run(command(scene, args, report, junit),
                                       stdout=handle, stderr=subprocess.STDOUT,
                                       timeout=args.timeout, check=False)
        record["returncode"] = completed.returncode
        data = read_report(report)
        expected = (4 if not data["asset_count"] else 2 if data["error_count"] else
                    3 if args.warnings_as_errors and data["warning_count"] else 0)
        # Some host versions translate SystemExit; never infer success from a zero
        # process status alone. Require a report and consistent validation outcome.
        if completed.returncode != expected:
            raise ValueError(f"Host exit {completed.returncode}; expected {expected}")
        record.update(assets=data["asset_count"], errors=data["error_count"],
                      warnings=data["warning_count"], status={0: "PASS", 2: "BLOCKED",
                      3: "BLOCKED", 4: "EMPTY"}[expected],
                      report=str(report.relative_to(output)), junit=str(junit.relative_to(output)))
        for asset in data["assets"]:
            for issue in asset["issues"]:
                rows.append(dict(scene=str(scene), object=asset["object_name"],
                                 severity=issue["severity"], rule_id=issue["rule_id"],
                                 title=issue["title"], message=issue["message"],
                                 components=json.dumps(issue.get("components", []), ensure_ascii=False)))
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
        record["detail"] = str(exc)
    if record["status"] in {"EMPTY", "RUNNER_ERROR"}:
        rows.append(dict(scene=str(scene), object="", severity="ERROR",
                         rule_id="audit." + record["status"].lower(), title=record["status"],
                         message=record["detail"] or "No meshes validated", components="[]"))
    record["seconds"] = round(time.monotonic() - started, 3)
    return record, rows


def csv_cell(value):
    # Prevent interpreting untrusted asset or rule names as spreadsheet formulas.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", help="Scene files or directories (recursive)")
    parser.add_argument("--output", required=True, help="New directory for audit results")
    parser.add_argument("--blender", default="blender", help="Path to Blender executable")
    parser.add_argument("--mayapy", default="mayapy", help="Path to Maya Python executable")
    parser.add_argument("--profile", default="GENERIC_GAME")
    parser.add_argument("--profiles", help="Project profile JSON")
    parser.add_argument("--rules", action="append", default=[], help="Trusted Python module (repeatable)")
    parser.add_argument("--warnings-as-errors", action="store_true")
    parser.add_argument("--timeout", type=float, default=300, help="Seconds per scene")
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        scenes = discover(args.inputs)
        output = Path(args.output).resolve()
        output.mkdir(parents=True, exist_ok=False)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    records, rows = [], []
    for index, scene in enumerate(scenes, 1):
        record, findings = audit(scene, args, output, index)
        records.append(record)
        rows.extend(findings)
        print(f"[{index}/{len(scenes)}] {record['status']}: {scene.name}", flush=True)
    (output / "summary.json").write_text(json.dumps({
        "schema": "jam-ta-tools.batch-audit.v1", "profile": args.profile,
        "warnings_as_errors": args.warnings_as_errors, "scenes": records,
    }, indent=2) + "\n", encoding="utf-8")
    rows.sort(key=lambda row: ({"ERROR": 0, "WARNING": 1, "INFO": 2}[row["severity"]],
                              row["scene"], row["object"], row["rule_id"]))
    with (output / "issues.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({k: csv_cell(v) for k, v in row.items()} for row in rows)
    # Machine errors take precedence over asset failures.
    return 2 if any(r["status"] == "RUNNER_ERROR" for r in records) else (
        1 if any(r["status"] != "PASS" for r in records) else 0)


if __name__ == "__main__":
    sys.exit(main())
