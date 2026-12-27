# Workflow guide

## Configure policy

Choose a built-in profile such as GENERIC_GAME or STRICT_01_STATIC. JSON files can add project-specific profiles; see `examples/project_profiles.example.json` in the source tree. Engine-named profiles are suggested policies, not engine certification. Use the same profile when comparing runs. Rule modules execute Python code, so review them before loading.

The batch audit uses fresh processes and explicitly selects its profile. Existing scene settings (e.g. modifier counts, texture size, custom numeric budget) may also affect Blender measurements. Set them in the source scene before expecting matching UI and CLI results. An unknown profile is a configuration error in both headless entry points.

## Inspect, fix, recheck

In Blender's Asset Doctor, **Selection** analyses selected meshes, **Scene** analyses mesh objects belonging to the active scene (including hidden objects). It sorts scene findings by error count then warnings. Filter by severity or repair candidacy, search asset names and rule titles/IDs, and page through eight assets at a time. Each asset displays up to eight matching findings; the JSON report remains complete. The JSON export refreshes the last selected audit scope with the active profile before writing; if you change selection, the selection-scope report follows the new selection.

An error is blocking only if validation and blocking are enabled in the export tool. A warning is advisory unless a separate gate treats it as an error. Info can be a deliberate aspect of an asset.

The automatic positive-scale fix has deliberately narrow eligibility in Blender. It skips linked/shared or non-editable mesh data, shape keys, modifiers, hierarchy, constraints, animation, delta transforms, non-positive scale, and objects hidden or excluded from the active view layer. The repair candidate marker describes the underlying issue; the dialog rechecks view-layer access. Other issues are not automatically modified.

Choose Repair selection / Repair scene, or Preview repair on a single asset. The dialog lists eligible scales and excluded assets (long lists are abbreviated). Cancel to leave data unchanged. Confirm to revalidate the scope, profile, names, object/mesh identity, scale and eligibility; if these changed, the operation refuses the stale preview before making changes. The implementation uses a Blender undo-enabled operator. The historical repair record lists outcome and before/after issue counts; export it to a new JSON filename. Undo does not turn the historical record into a current report. Re-audit after Undo or further edits. A batch that encounters an unexpected host error may have partially applied; inspect its outcomes (REFUSED, ERROR or NOT_VERIFIED), use Undo if necessary. Automatic repair never saves a scene. The more general authoring tools are explicit manual edits and do not inherit this safety claim.

## Export and review

Use a dedicated output folder. Choose a format, set batch mode, origin behaviour and sidecar option, and preview the targets. Batch preflight treats duplicate names (including case-only duplicates) as errors even if overwrite is enabled. OBJ plans include the possible sibling MTL. Portable filenames reject path separators, Windows reserved device names, and other invalid characters. Existing regular export files are replaceable only when overwrite is enabled.

A successful preflight is not a filesystem transaction. A later exporter error can leave earlier files in a batch or accompanying exporter-created files; inspect the output directory and host log. Preview cannot predict every external dependency or race with another process. Use a new folder for delivery-critical runs.

Sidecars are **source expectations**, not post-import measurements. Exporter modifiers, triangulation, tangent splits, material combining and engine import settings can alter the final mesh. The v3 sidecar stores compact mesh/UV/reference estimates, issue counts, and optionally Asset Set data. It does not certify the asset. Keep the FBX and corresponding sidecar together; do not reuse sidecars after re-export. New sidecars include primary model size and SHA-256; verify with `python scripts/verify_handoff.py ./exports`. The integrity gate reports MATCH, MISMATCH, MISSING_MODEL, MISSING_SIDECAR, INVALID or UNBOUND. Exit 0 means matching model bytes and no blocking source findings under the chosen warning policy; 1 means a failed gate; 2 means invalid input/output configuration. It is not an engine import test, dependency inventory or authentication mechanism. Plain JSON reports and audit logs may include local paths or asset data: review before sharing externally.

## Batch audit

See the README for recursive use. The CLI writes a new directory; use a new name for each run. Each scene runs once in its own process with a configurable timeout (default 300 seconds). No scene is saved. The tool reports:
- `PASS`: mesh assets analysed and no blocking issues under the selected warning policy.
- `BLOCKED`: assets failed the configured gate.
- `EMPTY`: no mesh assets analysed.
- `RUNNER_ERROR`: host unavailable, timeout, invalid profile, invalid/missing report or inconsistent process status.

The CSV is a worklist; filter by rule, severity, scene or object. JSON is the full structured report. Host logs help diagnose failures. Batch execution does not repair or export source scenes and is sequential to avoid opening many large scenes at once. Set a longer timeout for heavy UV layouts. Only use trusted scene files and rule scripts.

Individual Blender invocation:

```bash
blender -b --factory-startup --disable-autoexec asset.blend --python-exit-code 5 --python Blender/jam_validate_blend.py -- --profile GENERIC_GAME --output report.json --junit report.xml
```

The headless tool exits 0 on pass, 2 for asset errors, 3 if warnings are treated as errors, 4 for empty scenes; interpreter/host errors are separate. The batch tool maps outcomes to its own 0/1/2 codes.

## Maya

Preview integration. The Maya archive contains `JAMTATools.mod` next to `JAMTATools/scripts/`, including the shared core. Extract into your Maya modules directory (on Windows commonly `Documents/maya/modules`). Restart Maya. In the Python Script Editor:

```python
import ta_tools
ta_tools.show()
```

The optional Qt dashboard uses PySide6 (targeting Maya versions that include it). In a compatible host, run `import jam_ta_qt; jam_ta_qt.show_dashboard()`. Headless validation:

```bash
mayapy Maya/jam_validate_maya.py asset.ma --profile GENERIC_GAME --output report.json --junit report.xml
```

The Maya test runner requires its installed/licensed interpreter and applicable export plugins. The shared core tests do not establish Maya compatibility. Maya GLB export is not implemented by JAM. Maya USD is plugin-dependent.

## Interpretation limits

- Render vertices: progressive estimate from source corner normals, UVs and optional material splits. Importer-generated tangents, packing and geometry changes are outside the estimate.
- UV analysis: overlap is between separate islands; it is not an exhaustive self-overlap detector. Occupancy is approximate in complex overlapping layouts; padding assumes the selected texture size. Texel density uses UV area and geometry area, not actual sampled texture quality.
- Texture inventory: host-visible image/file nodes and naming/link clues, not an exhaustive evaluation of custom shader graphs, all UDIM tiles or final engine dependencies. Compression/memory calculations are reference models.
- Grid calculations: axis-aligned bounds; dimension compliance and placement compliance are separate.
- Other existing helpers: experimental until host-level tests cover them. Engine bridges are previews and must be compiled and tested with the actual engine.
