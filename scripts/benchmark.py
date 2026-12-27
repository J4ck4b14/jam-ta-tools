#!/usr/bin/env python3
"""Run native Blender benchmarks in fresh processes; retain evidence and timing."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Common"))
from jam_ta_core.reporting import write_json_atomic


def summarize(results):
    groups = []
    for size in sorted({record["size"] for record in results}):
        rows = [r for r in results if r["size"] == size]
        passed = [r["result"] for r in rows if r["status"] == "PASS"]
        phases = sorted({key for data in passed for key in data["seconds"]})
        groups.append({"assets": size, "attempts": len(rows), "passed": len(passed),
                       "median_seconds": {key: statistics.median(data["seconds"][key] for data in passed)
                                          for key in phases},
                       "range_seconds": {key: [min(data["seconds"][key] for data in passed),
                                               max(data["seconds"][key] for data in passed)] for key in phases}})
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--sizes", nargs="+", type=int, default=[10, 50, 250, 1000])
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--export-count", type=int, default=10)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--save-fixtures", action="store_true")
    args = parser.parse_args()
    if any(n <= 0 for n in args.sizes) or args.repeat <= 0 or args.export_count < 0 or args.timeout <= 0:
        parser.error("sizes, repeat and timeout must be positive; export count nonnegative")
    if len(set(args.sizes)) != len(args.sizes):
        parser.error("size list must not contain duplicates")
    try:
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.error(str(exc))
    records = []
    for size in args.sizes:
        for iteration in range(1, args.repeat + 1):
            case = output / f"{size:05d}-run-{iteration:02d}"
            command = [args.blender, "-b", "--factory-startup", "--disable-autoexec",
                       "--python-exit-code", "5", "--python", str(ROOT / "tests/host/benchmark_blender.py"),
                       "--", "--size", str(size), "--output", str(case), "--export-count", str(args.export_count)]
            if args.save_fixtures:
                command.append("--save-fixture")
            record = {"size": size, "iteration": iteration, "status": "RUNNER_ERROR", "folder": case.name}
            with (output / (case.name + ".log")).open("w", encoding="utf-8") as log:
                try:
                    proc = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout)
                    record["exit_code"] = proc.returncode
                    result = json.loads((case / "result.json").read_text())
                    if result["schema"] != "jam-ta-tools.benchmark.v1" or result["assets"] != size:
                        raise ValueError("Unexpected benchmark result")
                    record["result"] = result
                    record["status"] = "PASS" if proc.returncode == 0 and result["passed"] else "FAIL"
                except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
                    record["error"] = str(exc)
            records.append(record)
            print(f"{size:5d} assets, run {iteration}: {record['status']}", flush=True)
            write_json_atomic(output / "summary.json", {"schema": "jam-ta-tools.benchmark-summary.v1",
                              "runs": records, "groups": summarize(records)})
    with (output / "manual_timing_template.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["assets", "trial", "workflow", "operator", "hardware", "setup_seconds",
                         "inspection_seconds", "repair_seconds", "export_seconds", "review_seconds",
                         "findings_correct", "repairs_correct", "notes"])
        for size in args.sizes:
            for iteration in range(1, args.repeat + 1):
                for workflow in ("manual", "tool_assisted"):
                    writer.writerow([size, iteration, workflow] + [""] * 10)
    print("Human timing is intentionally blank; benchmark timings are machine execution only.")
    return 0 if all(r["status"] == "PASS" for r in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
