# Benchmark methodology

The benchmark runs the native Blender code in a disposable scene, not a customer's asset library. Use Blender 4.3.2 for comparability with CI. The small scene test runs in CI; the full matrix is available locally.

```bash
python scripts/benchmark.py --sizes 10 50 250 1000 --repeat 3 --export-count 10 --output benchmark-01 --save-fixtures
```

A new output directory is required. Each size/repeat is a fresh background Blender process. A failed trial stays in the summary and logs; it is never silently counted as a pass. Group medians/ranges include only successful runs, with the pass count visible. Nonzero exit means at least one test or host failed. Output includes each trial's JSON, native log, sampled FBX and sidecars, and optional pristine `.blend` fixtures. The manual timing CSV starts blank.

## Fixtures and assertions

The same seven types repeat in order to compare asset-count scaling rather than changing workload difficulty at each size: clean cube, positive scale, negative scale, missing UV, hidden positive scale, wire-only mesh, missing texture. The templates are deliberately simple. This is not a stress test of million-polygon geometry, rigs, complex materials or UV islands.

Expected object/rule pairs are generated independently from the validator. Five rule IDs are measured: `transform.non_unit_scale`, `transform.negative_scale`, `uv.missing`, `geometry.wire_edges`, `texture.missing_source`. The harness requires zero extra/missing pairs for those IDs, the expected repair set, verified removal of only those eligible positive-scale findings, preservation of expected remaining targeted findings, unchanged world vertex positions (absolute tolerance 1e-5), topology and UV tuples, and verified primary FBX/sidecar pairs. For other rules, see the native integration and core regression suites; this benchmark does not establish their detection precision.

The benchmark exports up to the requested count of non-blocking visible clean/repaired assets, not all assets by default. The native integration suite exercises FBX, OBJ and GLB roundtrip counts separately. Export timing includes analysis, the host exporter, writing metadata and hashing/verification.

## Measurements

- `fixture_setup`: generated scene construction.
- `audit_and_plan`: full-scene native validation plus repair preview.
- `revalidate_repair_recheck`: fresh scope validation, repair batch and outcome scan.
- `export_verify_sample`: analysis/export/sidecar write and pair checks for a capped sample.
- `peak_process_rss_bytes`: process peak resident memory when the OS exposes it; includes Blender runtime and fixtures, not incremental add-on memory.

Startup, fixture saving, result serialization and the independent postcondition checks are outside the timed phases. Timings are wall-clock machine execution, not artist effort. Hardware/OS/host are recorded; compare runs on equivalent systems. Avoid inferring production performance or time saved from synthetic cubes.

## Development evidence (3.0.0)

One reference run on Linux, Blender 4.3.2, 9 logical CPUs visible to the process (CPU model not reported), three fresh trials per size. Times in seconds are medians; RSS is the highest process peak across the three trials. Each row's findings/repairs/exports are per trial.

| Assets | Trials passed | Expected findings | Verified repairs | Audit + plan (s) | Revalidate + repair + recheck (s) | Exported sample / seconds | Peak RSS (MiB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 3/3 | 9 | 2 | 0.011 | 0.017 | 4 / 0.126 | 209.7 |
| 50 | 3/3 | 49 | 7 | 0.038 | 0.072 | 10 / 0.166 | 216.8 |
| 250 | 3/3 | 249 | 36 | 0.167 | 0.483 | 10 / 0.218 | 228.3 |
| 1000 | 3/3 | 1000 | 143 | 0.840 | 3.945 | 10 / 0.210 | 278.0 |

Across all 12 trials: 3,921 expected object/rule pairs detected, zero false-positive or false-negative pairs for the five measured rules; 564 verified positive-scale repairs; no unexpected vertex-position, topology or UV changes in the generated fixtures; 102 FBX/sidecar pairs matched. Counts include repeat trials, not distinct production assets. These are development measurements in one environment, not claimed workstation timings or an improvement over a manual workflow.

## Human comparison protocol

1. Save fixtures with the command above. Open a copy of the pristine scene for each independent trial (do not reuse repaired scenes). Keep profile, hardware, asset count, expected deliverable and export sample identical.
2. Alternate manual and tool-assisted runs. For manual, use normal Blender workflows to identify the five target rule types; apply scale only to visible eligible positive-scale objects, then export the same visible clean/repaired sample. Do not consult the answer key during inspection.
3. For tool-assisted, use Asset Doctor, scene repair preview, comparison review, and Easy Export. Record setup, inspection, repair, export, review and correction of mistakes. Match the scope and output to the manual trial. Include time to review results, not just machine execution. Do not count automated hash verification as an equivalent manual step unless the same file-integrity check is required in both.
4. Compare the observed rule pairs and repair set to the expected manifest described by fixture names and the benchmark. A faster but incorrect trial is a failure, not a speed improvement. Complete the blank CSV for every trial; distinguish operator and order effect.
5. For comparable successful trials, report medians and ranges for total elapsed human time and compute `(manual - assisted) / manual * 100`. Report incomplete trials separately.

A machine benchmark is useful now; honest human productivity numbers require actual timed human trials. Neither the Python core nor the benchmark certifies Maya, Unity or Unreal.
