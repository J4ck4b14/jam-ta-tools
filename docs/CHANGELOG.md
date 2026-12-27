# Development changes — 3.0.0

- Blender: searchable/paged Asset Doctor worklist, per-asset/selection/scene repair previews, scope revalidation and historical comparison report.
- More restrictive positive-scale eligibility; hidden, shared, constrained, animated and delta-transform assets are excluded.
- Model/sidecar SHA-256 and size verification with a read-only handoff CLI.
- Repeatable native Blender benchmark, known expected findings, geometry/UV integrity checks, export sample, per-process timing/RSS, manual timing template, CI smoke.
- Host-level regression cases for stale plans, exclusions, issue filtering, report generation and pair integrity.
- Maya, Unity and Unreal remain preview integrations; no host certification or measured human time saved.

# Development changes — 2.5.0

- Blender Asset Doctor can inspect the active scene or selection; JSON includes all findings, refreshed for the current scope.
- Recursive, read-only scene audit with separate host processes, timeouts, JSON/JUnit/logs and CSV issue worklist.
- Empty and unknown-profile headless validation no longer succeed silently.
- Report serialization handles nested issue records; invalid JSON data cannot truncate a previous report.
- Batch preflight rejects duplicate export targets, including case-only collisions, and checks OBJ material companions. Export name validation is shared. Blender reuses its pre-export analysis for sidecars instead of analysing the same meshes twice.
- Blender scale auto-fix is restricted to uncomplicated, single-user meshes.
- Blender exporter status and output file checked; unavailable exporters fail explicitly.
- New generated-fixture, real Blender, batch CLI and packaging tests. Maya smoke available but not executed; Unity and Unreal bridge acceptance remains outstanding.
- Documentation distinguishes measured source data from estimates, verified cases from legacy functionality, and host tests from package builds.

No official version tag or release is implied by this development version number.
