# Testing and evidence

A feature is considered host-tested only when native host code is run against a known fixture and its result is asserted. Static inspection, successful packaging and core tests alone do not establish host compatibility.

## Evidence matrix

| Capability | Core coverage | Blender 4.3.2 integration | Other hosts |
|---|---|---|---|
| Mesh triangle/vertex counts, required UVs, negative scale | Report model | Known cube, missing UV, negative scale | Maya smoke provided, not run |
| Texture-source diagnostics and report serialization | Inventory rules, nested issue/JSON regression | Real image texture node with missing source | Not run |
| UV overlap and texel density | UV/island math, density samples | Two known 1 m² quads, coincident UVs, 1024 px/m | Not run |
| Reference buffer cost and render-vertex splits | Unit tests | Cube counts; estimates are not compared to GPU allocation | Engine bridge not run |
| Modular dimensions and placement | Unit tests | Known 100 cm cube shifted 25 cm | Not run |
| Asset Set membership and LOD reduction | Unit tests | Two equal-cost LODs, convex cube | Not run |
| Conservative scale application | — | World geometry and selection preserved; shared mesh/modifier, hidden/negative/delta transforms excluded; stale preview refuses all; before/after report | Not run |
| Worklist | — | Filtering preserves original indices; operator registration and repair/report execution | Full interactive dialog and Undo require manual acceptance |
| Model handoff | Hash, stale/missing/malformed/legacy pair and source warning/error gates | Real FBX pair checked | Not an importer test |
| Benchmark | Summary and CLI evidence | Native fixtures with five targeted rules, positive-scale repairs, geometry/UV invariants and sample FBX handoff; CI smoke | Not run |
| Batch target preview/preflight | Duplicate/case collisions, invalid names, OBJ material companion, directory conflicts | Existing output retained; duplicate prefix blocks all writes | Maya adapter changed, not run |
| FBX export and metadata | Sidecar schema/serialization | Native FBX roundtrip, triangle/UV counts; batch files and restored matrices/selection | Not run |
| OBJ and GLB | Preset format/extension | Native export and reimport of simple mesh | Not run |
| USD | Preset only | Conditional test; skip if exporter absent, verify explicit rejection | Not run |
| Scene/batch audit | Discovery, runner errors, CSV safety, empty report | Four generated scenes, strict warning gate, bad profile, source hashes and JSON/JUnit/CSV | Maya runner path not run |
| Unity / Unreal imported-data checking | Sidecar producer tests only | Not applicable | Not compiled or run here |

Legacy utilities (arbitrary rigging helpers, planar UV tools, LOD generation, collision generation, rename/origin tools, heatmap authoring, full GUI interaction) remain in the project as experimental/work in progress. Do not interpret the table as proof of those flows. The test bank covers specified fixtures and not every topology, modifier stack, material graph or rig.

## Run the bank

From repository root, no third-party packages are needed for Python tests:

```bash
python -m unittest discover -s tests -v
python build_release.py
python scripts/check_packages.py
```

Native Blender tests (no source scenes changed):

```bash
blender -b --factory-startup --python-exit-code 5 --python tests/host/blender_suite.py
python tests/host/check_batch_blender.py
python scripts/benchmark.py --sizes 10 50 --repeat 1 --export-count 4 --output bench-smoke
```

Use `--blender /path/to/blender` for the batch test if necessary. To exercise the packaged add-on's scripts instead of repository imports, extract the Blender ZIP to a temporary directory, then set the environment variable `JAM_BLENDER_PACKAGE` to that directory before running `blender_suite.py`. Tests register/unregister the actual package code in a background editor, not in an open production scene.

Optional Maya acceptance smoke (installed, licensed Maya; not part of automated CI):

```bash
mayapy tests/host/maya_smoke.py
```

This checks cube counts, negative scale and JSON from the real Maya adapter. A failure is an actionable compatibility result, not a reason to weaken the assertion.

## Fixture bank for manual exploration

Generate four disposable, saved Blender scenes:

```bash
blender -b --factory-startup --python-exit-code 5 --python tests/host/make_blender_fixtures.py -- fixtures
python scripts/audit_assets.py fixtures --output audit-fixtures
```

Note: the second command is expected to return **1**, since some fixtures intentionally fail. Use a new directory for the output.

| Scene | Expected (GENERIC_GAME) |
|---|---|
| clean.blend | PASS; 8 source vertices, 12 triangles, 1 UV layer |
| warning.blend | PASS with warning: scale not applied; BLOCKED with strict warning gate |
| broken.blend | BLOCKED: negative scale and missing UV |
| empty.blend | EMPTY and a failed JUnit case, never silently PASS |

The integration runner also tests an invalid profile and confirms SHA-256 of every source scene is unchanged. Check the per-scene report and log on unexpected outcomes. A skip is not a pass.

## Acceptance checklist for the preview integrations

Use throwaway projects. Record host/version, OS, commit, test input, expected result, actual result and log. Mark each PASS, FAIL, BLOCKED or NOT RUN (not "supported").

1. **Maya:** module loads and panel opens; run the smoke test above; repeat clean/warning/negative-scale tests with `jam_validate_maya.py`; test a two-object FBX batch, duplicate target and selection/transform restoration; reimport the FBX. Confirm source counts and sidecar fields. Test OBJ and USD separately with their plugins. Test namespace handling and rigs before use on production files.
2. **Unity:** in an empty Unity 6 project, install the package, confirm no compiler errors, import a test FBX plus the sibling sidecar described below. Run the manual validation menu. Inspect the console for counts and compare to the inspector; with a source error or deliberately altered metric, confirm diagnostics are emitted and import settings remain unchanged. Test a malformed and missing sidecar, multi-mesh FBX and texture remapping.
3. **Unreal:** build a disposable C++ project with the plugin enabled and Data Validation available. Import a test FBX while preserving its source path, keep sidecar beside the FBX, validate the asset. Repeat with a deliberately altered triangle count and source error. Verify actual diagnostic severity, and repeat with a genuine rigged mesh for the skeletal validator. A static-mesh pass does not verify skeletal support.

For the engine tests, use the generated clean fixture: export it through Easy Export with sidecar enabled. Create separate copies of the export folder for clean, metric-mismatch, source-error and malformed JSON cases. Modify the copies rather than the original. For a metric mismatch increase `assets[0].metrics.triangles`; for source error set `assets[0].error_count` to 1 and status to ERROR. Record the observed results, including absence of a diagnostic. Check that the importer did not silently change project settings.

## CI and measuring performance

The workflow checks core tests, archive integrity and expected package members, and runs an installed Blender binary in a separate job. Maya/Unity/Unreal require different licensed/installed executables; absent hosts never count as a pass. Review logs and skipped cases before citing results. No speed-up percentage is claimed. See [benchmark methodology](BENCHMARK.md) and its raw JSON/log output. Batch reports expose elapsed seconds per scene and a count of findings; if measuring time saved, compare an actual manual workflow with a repeatable batch workflow on the same scenes and hardware, and report both setup and review time, not just runtime.
