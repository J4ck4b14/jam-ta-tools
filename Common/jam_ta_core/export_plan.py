"""Preflight helpers for deterministic exports.

A plan is plain serializable data. UI code can show it, CI can serialize it and
an exporter can use the same target path without rebuilding the filename rules.
"""

from __future__ import annotations

import os
import re
from typing import Dict, Iterable, Optional

from .export_profiles import export_extension, export_format, get_export_profile


def build_export_plan(
    export_folder: str,
    base_name: str,
    export_profile_id: str,
    member_names: Optional[Iterable[str]] = None,
    write_sidecar: bool = True,
) -> Dict[str, object]:
    folder = os.path.abspath(os.path.expanduser(str(export_folder or ".")))
    safe_name = str(base_name or "").strip()
    if (not safe_name or safe_name in {".", ".."} or safe_name.endswith(".")
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', safe_name)
            or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", safe_name.split(".")[0])):
        raise ValueError("Invalid portable export name: {0!r}".format(base_name))
    extension = export_extension(export_profile_id)
    filepath = os.path.normpath(os.path.join(folder, safe_name + extension))
    sidecar = os.path.splitext(filepath)[0] + ".jammeta.json" if write_sidecar else ""
    members = [str(name) for name in (member_names or [])]
    profile = get_export_profile(export_profile_id)

    # OBJ also writes a sibling material library. Other exporters may produce
    # format-specific dependencies; these are not part of this plan.
    companions = [os.path.splitext(filepath)[0] + ".mtl"] if extension == ".obj" else []
    paths = [filepath] + ([sidecar] if sidecar else []) + companions
    export_exists = os.path.lexists(filepath)
    sidecar_exists = bool(sidecar and os.path.lexists(sidecar))
    existing_paths = [path for path in paths if os.path.lexists(path)]

    return {
        "base_name": safe_name,
        "folder": folder,
        "filepath": filepath,
        "filename": os.path.basename(filepath),
        "extension": extension,
        "format": export_format(export_profile_id),
        "profile_id": str(profile.get("id", export_profile_id)),
        "profile_label": str(profile.get("label", export_profile_id)),
        "member_count": len(members),
        "members": members,
        "write_sidecar": bool(write_sidecar),
        "sidecar_path": sidecar,
        "export_exists": export_exists,
        "sidecar_exists": sidecar_exists,
        "has_conflict": bool(existing_paths),
        "paths": paths,
        "existing_paths": existing_paths,
    }


def format_export_plan(plan: Dict[str, object]) -> str:
    replacement = []
    if plan.get("export_exists"):
        replacement.append("export exists")
    if plan.get("sidecar_exists"):
        replacement.append("sidecar exists")
    if any(path not in {plan.get("filepath"), plan.get("sidecar_path")} for path in plan.get("existing_paths", [])):
        replacement.append("companion exists")
    suffix = " · " + ", ".join(replacement) if replacement else ""
    members = int(plan.get("member_count", 0) or 0)
    member_label = " · {0} member(s)".format(members) if members else ""
    return "{0} · {1}{2}{3}".format(
        plan.get("format", ""),
        plan.get("filepath", ""),
        member_label,
        suffix,
    )


def check_batch_plans(plans, overwrite=False):
    """Reject duplicate targets (including case-insensitive collisions) before writes."""
    owners = {}
    conflicts = []
    for plan in plans:
        for path in plan["paths"]:
            key = os.path.realpath(path).casefold()
            if key in owners:
                conflicts.append("Duplicate target: {0}".format(path))
            owners[key] = plan["base_name"]
        for path in plan["existing_paths"]:
            if not overwrite or os.path.islink(path) or not os.path.isfile(path):
                conflicts.append("Existing target: {0}".format(path))
    return conflicts
