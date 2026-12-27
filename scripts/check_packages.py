"""Verify release payload structure and shared source contents, not host compatibility."""
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))
from build_release import VERSION

def main():
    source = f"JAM_TA_Tools_V{VERSION}"
    expected = {
        f"JAM_TA_Tools_Blender_{VERSION}.zip": ("", ["__init__.py", "blender_manifest.toml",
            "ta_tools.py", "jam_validate_blend.py", "docs/TESTING.md"]),
        f"JAM_TA_Tools_Maya_{VERSION}.zip": ("JAMTATools/scripts/", ["JAMTATools.mod",
            "JAMTATools/scripts/ta_tools.py", "JAMTATools/scripts/jam_validate_maya.py",
            "JAMTATools/scripts/jam_ta_qt.py", "JAMTATools/docs/TESTING.md"]),
        f"JAM_TA_Tools_Unity_{VERSION}.zip": (None, ["com.jam.ta-tools/package.json",
            "com.jam.ta-tools/Editor/JamModelImportValidator.cs"]),
        f"JAM_TA_Tools_Unreal_{VERSION}.zip": (None, ["JAMTATools/JAMTATools.uplugin",
            "JAMTATools/Source/JAMTATools/Private/JAMTAStaticMeshValidator.cpp",
            "JAMTATools/Source/JAMTATools/Private/JAMTASkeletalMeshValidator.cpp"]),
        f"{source}_Source.zip": (None, [f"{source}/README.md", f"{source}/scripts/audit_assets.py",
            f"{source}/tests/host/blender_suite.py", f"{source}/tests/host/check_batch_blender.py",
            f"{source}/scripts/benchmark.py", f"{source}/scripts/verify_handoff.py",
            f"{source}/tests/host/benchmark_blender.py", f"{source}/tests/test_handoff.py",
            f"{source}/docs/TESTING.md"]),
    }
    for name, (prefix, required) in expected.items():
        with ZipFile(ROOT / "dist" / name) as package:
            names = package.namelist()
            assert package.testzip() is None, name
            assert len(names) == len(set(names)), name
            assert all(not PurePosixPath(n).is_absolute() and ".." not in PurePosixPath(n).parts
                       for n in names), name
            assert all(file in names for file in required), (name, set(required) - set(names))
            if prefix is not None:
                for file in (ROOT / "Common/jam_ta_core").glob("*.py"):
                    assert package.read(prefix + "jam_ta_core/" + file.name) == file.read_bytes(), file
            print("PASS:", name)

if __name__ == "__main__":
    main()
