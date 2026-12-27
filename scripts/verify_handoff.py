#!/usr/bin/env python3
"""Check model/sidecar integrity before handing a folder to an importer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Common"))
from jam_ta_core.sidecar import verify_export_pair
from jam_ta_core.reporting import write_json_atomic

MODEL_SUFFIXES = {".fbx", ".obj", ".glb", ".usd", ".usda", ".usdc"}


def discover(inputs):
    models = set()
    for raw in inputs:
        path = Path(raw)
        if path.is_file() and path.suffix.lower() in MODEL_SUFFIXES:
            models.add(path.absolute())
        elif path.is_dir() and not path.is_symlink():
            models.update(p.absolute() for p in path.rglob("*")
                          if p.is_file() and p.suffix.lower() in MODEL_SUFFIXES)
        else:
            raise ValueError(f"Expected model file or directory: {path}")
    if not models:
        raise ValueError("No supported model files")
    return sorted(models, key=str)


def check(inputs, warnings_as_errors=False):
    results = [verify_export_pair(path) for path in discover(inputs)]
    failed = sum(r["status"] != "MATCH" or r.get("source_errors", 0) > 0
                 or (warnings_as_errors and r.get("source_warnings", 0) > 0) for r in results)
    return {"schema": "jam-ta-tools.handoff-check.v1", "model_count": len(results),
            "failed": failed, "warnings_as_errors": warnings_as_errors, "models": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+")
    parser.add_argument("--output", type=Path, help="Optional JSON report; must be a new .json file")
    parser.add_argument("--warnings-as-errors", action="store_true")
    args = parser.parse_args()
    try:
        output = args.output
        if output is not None and (output.exists() or output.is_symlink()
                 or output.suffix.lower() != ".json"):
            raise ValueError("Output must be a new .json file")
        result = check(args.inputs, args.warnings_as_errors)
        print(json.dumps(result, indent=2))
        if output is not None:
            write_json_atomic(output, result)
        return 1 if result["failed"] else 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
