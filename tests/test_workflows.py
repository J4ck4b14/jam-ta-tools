"""Regression tests for workflow failures and real JSON/report contracts."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Common"))
from jam_ta_core import (AssetReport, ValidationIssue, build_export_plan, check_batch_plans,
                         build_junit_xml, write_report_json, write_export_sidecar)
from scripts import audit_assets


class ReportRegression(unittest.TestCase):
    def test_nested_material_issues_are_json_serializable(self):
        report = AssetReport("SM_Broken", "Blender", "GENERIC_GAME")
        issue = ValidationIssue("texture.missing_source", "Missing", "Missing file", "Textures", "ERROR")
        report.add_issue(issue)
        report.metadata["material_analysis"] = {"issues": [issue]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            write_report_json(str(path), [report])
            data = json.loads(path.read_text())
            self.assertEqual(data["assets"][0]["metadata"]["material_analysis"]["issues"][0]["rule_id"], issue.rule_id)

    def test_invalid_json_does_not_destroy_old_report(self):
        report = AssetReport("SM_Bad", "test", "GENERIC_GAME", metrics={"bad": float("nan")})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text("original")
            with self.assertRaises(ValueError):
                write_report_json(str(path), [report])
            self.assertEqual(path.read_text(), "original")
            self.assertEqual(list(Path(temp).iterdir()), [path])

    def test_empty_junit_is_failure(self):
        root = ET.fromstring(build_junit_xml([]))
        self.assertEqual(root.attrib["failures"], "1")
        self.assertIsNotNone(root.find("testcase/failure"))

    def test_sidecar_omits_windows_texture_path(self):
        report = AssetReport("SM_Test", "test", "GENERIC_GAME")
        report.metadata["material_analysis"] = {"textures": [
            {"name": "albedo", "path": r"C:\private\albedo.png"}]}
        with tempfile.TemporaryDirectory() as folder:
            path = write_export_sidecar(str(Path(folder) / "test.fbx"), [report], "test", "GENERIC_GAME")
            data = json.loads(Path(path).read_text())
            self.assertEqual(data["assets"][0]["textures"][0]["source_name"], "albedo.png")


class ExportSafety(unittest.TestCase):
    def test_invalid_names_rejected_instead_of_traversing(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("", "../escape", r"..\escape", "C:asset", "NUL", "a?", "a."):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    build_export_plan(folder, name, "GENERIC_FBX")

    def test_duplicate_case_insensitive_targets_block_even_with_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            plans = [build_export_plan(folder, name, "GENERIC_FBX") for name in ("Crate", "crate")]
            self.assertTrue(check_batch_plans(plans, overwrite=True))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_obj_companion_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "Crate.mtl").write_text("material")
            plan = build_export_plan(folder, "Crate", "GENERIC_OBJ")
            self.assertTrue(plan["has_conflict"])
            self.assertTrue(check_batch_plans([plan]))
            self.assertFalse(check_batch_plans([plan], overwrite=True))

    def test_directory_is_never_an_overwritable_file(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "Crate.fbx").mkdir()
            plan = build_export_plan(folder, "Crate", "GENERIC_FBX")
            self.assertTrue(check_batch_plans([plan], overwrite=True))


class AuditRunner(unittest.TestCase):
    def test_recursive_discovery_deduplicates_and_ignores_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scene = root / "asset.blend"
            scene.touch()
            (root / "asset.blend1").touch()
            nested = root / "sub"; nested.mkdir()
            (nested / "asset.ma").touch()
            self.assertEqual(audit_assets.discover([root, scene]), [scene, nested / "asset.ma"])

    def test_existing_output_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            scene = Path(folder) / "asset.blend"
            scene.touch()
            with self.assertRaises(SystemExit) as exc:
                audit_assets.main([str(scene), "--output", folder])
            self.assertEqual(exc.exception.code, 2)

    def test_missing_host_is_runner_error_and_does_not_stop_later_scenes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); (root / "a.blend").touch(); (root / "b.blend").touch()
            output = root / "reports"
            result = audit_assets.main([str(root), "--output", str(output), "--blender", str(root / "missing")])
            self.assertEqual(result, 2)
            records = json.loads((output / "summary.json").read_text())["scenes"]
            self.assertEqual([r["status"] for r in records], ["RUNNER_ERROR", "RUNNER_ERROR"])

    def test_csv_formula_is_not_executed_as_formula(self):
        self.assertEqual(audit_assets.csv_cell("=SUM(1,2)"), "'=SUM(1,2)")
        self.assertEqual(audit_assets.csv_cell("SM_Crate"), "SM_Crate")


if __name__ == "__main__":
    unittest.main()
