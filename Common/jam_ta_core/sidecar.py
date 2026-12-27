"""Engine-facing metadata sidecars written next to exported models."""

from __future__ import annotations

import os
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from typing import Iterable, Dict, Any

from .models import AssetReport
from .reporting import write_json_atomic
from .export_profiles import export_format, export_extension


def build_export_sidecar(
    export_file: str,
    reports: Iterable[AssetReport],
    source_host: str,
    profile_id: str,
    suite_version: str = "3.0.0",
    metadata: Dict[str, Any] | None = None,
    asset_set: Dict[str, Any] | None = None,
    export_profile_id: str | None = None,
) -> Dict[str, Any]:
    assets = []
    for report in reports:
        metrics = report.metrics
        assets.append({
            "name": report.object_name,
            "status": report.status,
            "error_count": report.error_count,
            "warning_count": report.warning_count,
            "metrics": {
                "model_vertices": int(metrics.get("model_vertices", 0)),
                "triangles": int(metrics.get("triangles", 0)),
                "render_vertices": int(metrics.get("render_vertices", 0)),
                "material_slots": int(metrics.get("material_slots", 0)),
                "uv_channels": int(metrics.get("uv_channels", 0)),
                "deform_bones": int(metrics.get("deform_bones", 0)),
                "max_skin_influences": int(metrics.get("max_skin_influences", 0)),
                "mesh_buffer_bytes": int(metrics.get("mesh_buffer_bytes", 0)),
                "vertex_stride_bytes": int(metrics.get("vertex_stride_bytes", 0)),
                "index_size_bytes": int(metrics.get("index_size_bytes", 0)),
                "texel_density_px_per_m": float(metrics.get("texel_density_px_per_m", 0.0)),
                "texel_density_spread_percent": float(metrics.get("texel_density_spread_percent", 0.0)),
                "texel_density_islands": int(metrics.get("texel_density_islands", 0)),
                "uv_island_count": int(metrics.get("uv_island_count", 0)),
                "uv_mirrored_islands": int(metrics.get("uv_mirrored_islands", 0)),
                "uv_overlap_faces": int(metrics.get("uv_overlap_faces", 0)),
                "uv_utilization_percent": float(metrics.get("uv_utilization_percent", 0.0)),
                "uv_min_padding_px": float(metrics.get("uv_min_padding_px", 0.0)),
                "lightmap_uv_channel": int(metrics.get("lightmap_uv_channel", -1)),
                "lightmap_overlap_faces": int(metrics.get("lightmap_overlap_faces", 0)),
                "lightmap_min_padding_px": float(metrics.get("lightmap_min_padding_px", 0.0)),
                "material_count": int(metrics.get("material_count", 0)),
                "texture_count": int(metrics.get("texture_count", 0)),
                "missing_texture_count": int(metrics.get("missing_texture_count", 0)),
                "udim_texture_count": int(metrics.get("udim_texture_count", 0)),
                "texture_reference_bytes": int(metrics.get("texture_reference_bytes", 0)),
                "texture_uncompressed_bytes": int(metrics.get("texture_uncompressed_bytes", 0)),
                "modular_grid_cm": float(metrics.get("modular_grid_cm", 0.0)),
                "modular_dimensions_cm": list(metrics.get("modular_dimensions_cm", [])),
                "modular_dimensions_on_grid": bool(metrics.get("modular_dimensions_on_grid", True)),
                "modular_position_on_grid": bool(metrics.get("modular_position_on_grid", True)),
            },
            "textures": [
                {
                    "name": str(texture.get("name", "")),
                    "source_name": os.path.basename(str(texture.get("path", "") or texture.get("name", "")).replace(chr(92), "/")),
                    "semantic": str(texture.get("semantic", "unknown")),
                    "width": int(texture.get("width", 0)),
                    "height": int(texture.get("height", 0)),
                    "color_space": str(texture.get("color_space", "")),
                    "is_udim": bool(texture.get("is_udim", False)),
                    "udim_tiles": int(texture.get("udim_tiles", 1)),
                    "reference_bytes": int(texture.get("memory", {}).get("game_reference_bytes", 0)),
                }
                for texture in report.metadata.get("material_analysis", {}).get("textures", [])
            ],
            "issues": [
                {
                    "rule_id": issue.rule_id,
                    "severity": issue.severity,
                    "title": issue.title,
                    "category": issue.category,
                }
                for issue in report.sorted_issues()
                if issue.severity in {"ERROR", "WARNING"}
            ],
        })

    return {
        "schema": "jam-ta-tools.export-sidecar.v3",
        "suite_version": suite_version,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_host": source_host,
        "profile_id": profile_id,
        "export_profile_id": export_profile_id or "",
        "export_format": export_format(export_profile_id or "GENERIC_FBX"),
        "export_extension": export_extension(export_profile_id or "GENERIC_FBX"),
        "export_file": os.path.basename(export_file),
        "metadata": metadata or {},
        "asset_set": asset_set or {},
        "assets": assets,
    }


def sidecar_path_for_export(export_file: str) -> str:
    stem, _extension = os.path.splitext(export_file)
    return stem + ".jammeta.json"


def write_export_sidecar(
    export_file: str,
    reports: Iterable[AssetReport],
    source_host: str,
    profile_id: str,
    suite_version: str = "3.0.0",
    metadata: Dict[str, Any] | None = None,
    asset_set: Dict[str, Any] | None = None,
    export_profile_id: str | None = None,
) -> str:
    path = sidecar_path_for_export(export_file)
    document = build_export_sidecar(
        export_file,
        reports,
        source_host=source_host,
        profile_id=profile_id,
        suite_version=suite_version,
        metadata=metadata,
        asset_set=asset_set,
        export_profile_id=export_profile_id,
    )
    # Bind metadata to the bytes actually delivered. Legacy callers constructing
    # a sidecar without a model remain supported, but cannot pass integrity verification.
    model = Path(export_file)
    if model.is_file():
        document["artifact"] = fingerprint_model(model)
    return write_json_atomic(path, document)


def fingerprint_model(path):
    """Streaming digest and size of the primary model, not its dependencies."""
    digest = hashlib.sha256()
    size = 0
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return {"size_bytes": size, "sha256": digest.hexdigest()}


def verify_export_pair(model_path):
    """Detect missing, stale or corrupt primary-model/sidecar pairs.

    A digest match does not establish authenticity, importer compatibility,
    geometry integrity or the contents of any companion textures/materials.
    """
    import json
    model = Path(model_path)
    sidecar = Path(sidecar_path_for_export(str(model)))
    result = {"file": str(model), "status": "INVALID", "detail": ""}
    def fail(status, message):
        result.update(status=status, detail=message)
        return result
    if not model.is_file() or model.is_symlink():
        return fail("MISSING_MODEL", "Expected a regular model file")
    if not sidecar.is_file() or sidecar.is_symlink():
        return fail("MISSING_SIDECAR", "Expected a regular sibling .jammeta.json")
    try:
        document = json.loads(sidecar.read_text(encoding="utf-8"))
        if document["schema"] != "jam-ta-tools.export-sidecar.v3":
            return fail("INVALID", "Unexpected sidecar schema")
        if document["export_file"] != model.name:
            return fail("MISMATCH", "Sidecar refers to a different filename")
        assets = document["assets"]
        if not isinstance(assets, list) or not assets or any(not isinstance(asset, dict) for asset in assets):
            return fail("INVALID", "No valid source asset records")
        if any(type(asset.get(field)) is not int or asset[field] < 0
               for asset in assets for field in ("error_count", "warning_count")):
            return fail("INVALID", "Invalid source issue counts")
        errors = sum(asset["error_count"] for asset in assets)
        warnings = sum(asset["warning_count"] for asset in assets)
        result.update(source_errors=errors, source_warnings=warnings)
        binding = document.get("artifact")
        if binding is None:
            return fail("UNBOUND", "Legacy metadata has no model fingerprint; re-export")
        if (not isinstance(binding, dict) or type(binding.get("size_bytes")) is not int
                or binding["size_bytes"] <= 0 or not isinstance(binding.get("sha256"), str)
                or len(binding["sha256"]) != 64
                or any(c not in "0123456789abcdef" for c in binding["sha256"])):
            return fail("INVALID", "Invalid model fingerprint")
        if fingerprint_model(model) != binding:
            return fail("MISMATCH", "Model size or SHA-256 differs from exported metadata")
        return fail("MATCH", "Primary model bytes match the sidecar")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return fail("INVALID", str(exc))
