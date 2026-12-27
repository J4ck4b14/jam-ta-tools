"""Model/metadata integrity checks; no game engine required."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Common"))
sys.path.insert(0, str(ROOT / "scripts"))
from jam_ta_core import AssetReport, ValidationIssue, write_export_sidecar
from jam_ta_core.sidecar import verify_export_pair
from verify_handoff import check


class Handoff(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.model = self.root / "example.fbx"
        self.model.write_bytes(b"fixture bytes")
        self.report = AssetReport("Example", "test", "GENERIC_GAME")

    def write_pair(self):
        return Path(write_export_sidecar(str(self.model), [self.report], "test", "GENERIC_GAME"))

    def test_match_and_changed_bytes(self):
        self.write_pair()
        self.assertEqual(verify_export_pair(self.model)["status"], "MATCH")
        self.model.write_bytes(b"changed bytes")
        self.assertEqual(verify_export_pair(self.model)["status"], "MISMATCH")

    def test_missing_and_unbound_sidecar(self):
        self.assertEqual(verify_export_pair(self.model)["status"], "MISSING_SIDECAR")
        path = self.write_pair()
        document = json.loads(path.read_text())
        document.pop("artifact")
        path.write_text(json.dumps(document))
        self.assertEqual(verify_export_pair(self.model)["status"], "UNBOUND")

    def test_malformed_sidecar_and_name_mismatch(self):
        path = self.write_pair()
        document = json.loads(path.read_text())
        document["export_file"] = "../other.fbx"
        path.write_text(json.dumps(document))
        self.assertEqual(verify_export_pair(self.model)["status"], "MISMATCH")
        path.write_text("not json")
        self.assertEqual(verify_export_pair(self.model)["status"], "INVALID")

    def test_invalid_asset_record_is_rejected(self):
        path = self.write_pair()
        document = json.loads(path.read_text())
        document["assets"] = [[]]
        path.write_text(json.dumps(document))
        self.assertEqual(verify_export_pair(self.model)["status"], "INVALID")

    def test_summary_excludes_failures_but_counts_attempts(self):
        from benchmark import summarize
        rows = [{"size": 10, "status": "PASS", "result": {"seconds": {"audit": 2}}},
                {"size": 10, "status": "FAIL"},
                {"size": 10, "status": "PASS", "result": {"seconds": {"audit": 4}}}]
        result = summarize(rows)[0]
        self.assertEqual(result["attempts"], 3)
        self.assertEqual(result["passed"], 2)
        self.assertEqual(result["median_seconds"]["audit"], 3)
        self.assertEqual(result["range_seconds"]["audit"], [2, 4])

    def test_source_error_and_strict_warning_gate(self):
        self.report.add_issue(ValidationIssue("test.warning", "Warning", "fixture", "Test"))
        self.write_pair()
        self.assertEqual(check([self.root])["failed"], 0)
        self.assertEqual(check([self.root], warnings_as_errors=True)["failed"], 1)
        self.report.add_issue(ValidationIssue("test.error", "Error", "fixture", "Test", "ERROR"))
        self.write_pair()
        self.assertEqual(check([self.root])["failed"], 1)

    def test_empty_directory_is_not_pass(self):
        self.model.unlink()
        with self.assertRaisesRegex(ValueError, "No supported"):
            check([self.root])


if __name__ == "__main__":
    unittest.main()
