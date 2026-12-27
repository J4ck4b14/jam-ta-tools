"""Serialization helpers for Asset Doctor reports."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from typing import Iterable, Dict, Any

from .models import AssetReport, json_data


def build_report_document(
    reports: Iterable[AssetReport],
    suite_version: str = "2.5.0",
    metadata: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    reports = list(reports)
    return {
        "schema": "jam-ta-tools.asset-report.v1",
        "suite_version": suite_version,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "asset_count": len(reports),
        "error_count": sum(report.error_count for report in reports),
        "warning_count": sum(report.warning_count for report in reports),
        "metadata": json_data(metadata or {}),
        "assets": [report.to_dict() for report in reports],
    }


def write_report_json(
    path: str,
    reports: Iterable[AssetReport],
    suite_version: str = "2.5.0",
    metadata: Dict[str, Any] | None = None,
) -> str:
    document = build_report_document(reports, suite_version=suite_version, metadata=metadata)
    return write_json_atomic(path, document)


def write_json_atomic(path, document):
    """Serialize before replacing a report, so errors cannot truncate an old report."""
    target = Path(path)
    payload = json.dumps(document, indent=2, allow_nan=False) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         delete=False) as handle:
            temporary = handle.name
            handle.write(payload)
        os.replace(temporary, target)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    return path
