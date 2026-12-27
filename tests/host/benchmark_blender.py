"""One reproducible native Blender benchmark case, launched by scripts/benchmark.py."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import platform
import sys
import time

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("JAM_BLENDER_PACKAGE", str(ROOT / "Blender")))
import ta_tools as ta
from jam_ta_core import write_export_sidecar
from jam_ta_core.sidecar import verify_export_pair
from jam_ta_core.reporting import write_json_atomic

RULES = {"transform.non_unit_scale", "transform.negative_scale", "uv.missing",
         "geometry.wire_edges", "texture.missing_source"}
CASES = ("clean", "positive_scale", "negative_scale", "missing_uv", "hidden_positive_scale",
         "wire_geometry", "missing_texture")


def elapsed(fn):
    start = time.perf_counter()
    result = fn()
    return result, time.perf_counter() - start


def create_fixture(size):
    # All source assets live in a disposable scene, not a customer's project.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.mesh.primitive_cube_add(size=1)
    template = bpy.context.object
    wire = bpy.data.meshes.new("FixtureWire")
    wire.from_pydata([(0, 0, 0), (1, 0, 0)], [(0, 1)], [])
    wire.update()
    material = bpy.data.materials.new("FixtureMissingTexture")
    material.use_nodes = True
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    image = bpy.data.images.new("FixtureMissing_BaseColor", width=16, height=16)
    image.source = "FILE"
    image.filepath = "//jam_fixture_nonexistent_source_BaseColor.png"
    node.image = image
    material.node_tree.links.new(node.outputs["Color"], material.node_tree.nodes.get("Principled BSDF").inputs["Base Color"])
    objects, expected, fixable = [], set(), set()
    for i in range(size):
        case = CASES[i % len(CASES)]
        obj = bpy.data.objects.new(f"SM_{i:04d}_{case}", (wire if case == "wire_geometry" else template.data).copy())
        bpy.context.collection.objects.link(obj)
        obj.location = (i % 40 * 3, i // 40 * 3, 0)
        if case in {"positive_scale", "hidden_positive_scale"}:
            obj.scale = (2, 1.5, 0.75)
            expected.add((obj.name, "transform.non_unit_scale"))
            if case == "positive_scale":
                fixable.add(obj.name)
            else:
                obj.hide_set(True)
        elif case == "negative_scale":
            obj.scale.x = -1
            expected.add((obj.name, "transform.negative_scale"))
        elif case == "missing_uv":
            obj.data.uv_layers.remove(obj.data.uv_layers.active)
            expected.add((obj.name, "uv.missing"))
        elif case == "wire_geometry":
            expected.update({(obj.name, "geometry.wire_edges"), (obj.name, "uv.missing")})
        elif case == "missing_texture":
            obj.data.materials.append(material)
            expected.add((obj.name, "texture.missing_source"))
        objects.append(obj)
    bpy.data.objects.remove(template, do_unlink=True)
    bpy.context.view_layer.update()
    return objects, expected, fixable


def signature(obj):
    mesh = obj.data
    matrix = obj.matrix_world
    return (tuple(tuple(matrix @ v.co) for v in mesh.vertices),
            tuple(tuple(edge.vertices) for edge in mesh.edges),
            tuple(tuple(poly.vertices) for poly in mesh.polygons),
            tuple((layer.name, tuple(tuple(item.uv) for item in layer.data)) for layer in mesh.uv_layers))


def equal_signature(before, after):
    return before[1:] == after[1:] and len(before[0]) == len(after[0]) and all(
        math.isclose(x, y, rel_tol=0, abs_tol=1e-5)
        for a, b in zip(before[0], after[0]) for x, y in zip(a, b))


def peak_rss_bytes():
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return rss if sys.platform == "darwin" else rss * 1024
    except (ImportError, AttributeError):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--export-count", type=int, default=10)
    parser.add_argument("--save-fixture", action="store_true", help="Save a pristine generated scene for manual timing")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if args.size <= 0 or args.export_count < 0:
        parser.error("size must be positive and export count nonnegative")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    ta.register()
    bpy.context.scene.ta_profile_id = "GENERIC_GAME"
    bpy.context.scene.ee_count_modifiers = False
    bpy.context.scene.ta_enforce_project_budget = False
    bpy.context.scene.ta_enforce_td_target = False
    (objects, expected, fixable), setup_seconds = elapsed(lambda: create_fixture(args.size))
    if args.save_fixture:
        bpy.ops.wm.save_as_mainfile(filepath=str(output / "pristine.blend"))
    before = {obj.name: signature(obj) for obj in objects}
    plan, audit_seconds = elapsed(lambda: ta.ta_repair_plan(bpy.context, "SCENE"))
    actual = {(report.object_name, issue.rule_id) for report in plan["reports"]
              for issue in report.issues if issue.rule_id in RULES}
    predicted_fixes = {entry["object"] for entry in plan["eligible"]}
    repair, repair_seconds = elapsed(lambda: ta.ta_apply_repair_plan(bpy.context, plan))
    bpy.context.view_layer.update()
    resolved = {item["object"] for item in repair["outcomes"] if item["status"] == "RESOLVED"}
    changed_geometry = [obj.name for obj in objects if not equal_signature(before[obj.name], signature(obj))]
    remaining = {(r.object_name, i.rule_id) for r in ta.ta_analyze_scene(bpy.context)
                 for i in r.issues if i.rule_id in RULES}
    expected_remaining = expected - {(name, "transform.non_unit_scale") for name in fixable}
    completed_exports = []
    problematic = {name for name, rule in expected_remaining
                   if rule != "transform.non_unit_scale"}
    candidates = [obj for obj in objects if obj.name not in problematic and obj.visible_get()]
    def export_sample():
        for obj in candidates[:args.export_count]:
            ta.ta_select_only(bpy.context, [obj], obj)
            report = ta.ta_asset_doctor_analyze_object(bpy.context, obj)
            target = output / (obj.name + ".fbx")
            ta.ta_export_selected_file(str(target), "GENERIC_FBX")
            write_export_sidecar(str(target), [report], "Blender", "GENERIC_GAME", export_profile_id="GENERIC_FBX")
            completed_exports.append(verify_export_pair(target))
    _, export_seconds = elapsed(export_sample)
    false_positive = sorted(actual - expected)
    false_negative = sorted(expected - actual)
    passed = (not false_positive and not false_negative and predicted_fixes == fixable
              and resolved == fixable and remaining == expected_remaining and not changed_geometry
              and not repair["review_errors"]
              and len(completed_exports) == min(args.export_count, len(candidates))
              and all(r["status"] == "MATCH" and not r["source_errors"] for r in completed_exports))
    document = {
        "schema": "jam-ta-tools.benchmark.v1", "passed": passed,
        "host": "Blender " + bpy.app.version_string, "platform": platform.platform(),
        "cpu": platform.processor(), "logical_cpus": os.cpu_count(),
        "assets": args.size, "cases": list(CASES), "rules_measured": sorted(RULES),
        "expected_findings": len(expected), "true_positives": len(expected & actual),
        "false_positives": false_positive, "false_negatives": false_negative,
        "expected_repairs": len(fixable), "predicted_repairs": len(predicted_fixes),
        "resolved_repairs": len(resolved), "unexpected_geometry_changes": changed_geometry,
        "unexpected_remaining_findings": sorted(remaining - expected_remaining),
        "missing_remaining_findings": sorted(expected_remaining - remaining),
        "repair": repair, "exported_models": len(completed_exports),
        "exports": completed_exports, "peak_process_rss_bytes": peak_rss_bytes(),
        "seconds": {"fixture_setup": setup_seconds, "audit_and_plan": audit_seconds,
                    "revalidate_repair_recheck": repair_seconds, "export_verify_sample": export_seconds}
    }
    write_json_atomic(output / "result.json", document)
    print(json.dumps({key: value for key, value in document.items() if key not in {"repair", "exports"}}, indent=2))
    if not passed:
        raise RuntimeError("Benchmark contract failed; see result.json")


if __name__ == "__main__":
    main()
