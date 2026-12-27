"""Optional acceptance smoke test, requires licensed Maya/mayapy (not a mock)."""
from pathlib import Path
import json
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Maya"))
import maya.standalone
maya.standalone.initialize(name="python")
try:
    import maya.cmds as cmds
    import ta_tools as ta
    from jam_ta_core import write_report_json
    cmds.file(new=True, force=True)
    obj = cmds.polyCube(name="SM_Clean", width=100, height=100, depth=100)[0]
    clean = ta.maya_asset_doctor_analyze_object(obj, profile_id="GENERIC_GAME")
    assert clean.metrics["triangles"] == 12, clean.metrics
    assert clean.metrics["model_vertices"] == 8, clean.metrics
    cmds.setAttr(obj + ".scaleX", -1)
    broken = ta.maya_asset_doctor_analyze_object(obj, profile_id="GENERIC_GAME")
    assert any(i.rule_id == "transform.negative_scale" and i.is_blocking for i in broken.issues)
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "report.json")
        write_report_json(path, [broken])
        assert json.loads(Path(path).read_text())["error_count"] > 0
    print("PASS: Maya geometry, scale validation and JSON smoke")
finally:
    maya.standalone.uninitialize()
