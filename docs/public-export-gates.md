# Public export verification adaptations

These changes apply only to the local public staging source. Workflows remain disabled.

## Source certificates

Both certificate gates pin the root Cargo manifest byte-for-byte. The fork changed only
its telemetry documentation comments; dependency declarations, feature graph, lockfile,
generator sources and configuration are unchanged. Only that manifest hash and each
certificate's canonical digest were updated. Existing namespace/source pins were preserved;
no new opaque type or source variant was admitted.

## Workflow policy

Upstream activation tests assumed live builds and publication. Staging tests instead require
exactly one unconditional false job-level condition for every workflow job, including reusable
jobs. The dormant build, permissions and dependency checks remain. Enabling a workflow later
requires an explicit policy change; a green staging gate does not qualify any hosted service.

## Calibration chronology

A fresh snapshot collapses every imported capture into the same Git commit. Sorting those ties
by directory name selected an older 320 kbps recording. `docs/measurements/export-chronology.json`
records the original capture order, mechanically derived from add-commit positions at its
recorded source revision. It carries directory names, not private Git history or credentials.
The calibrator uses this order only to resolve same-commit ties; later/uncommitted captures keep
the existing Git precedence. Regression checks cover reversed directory enumeration and a new
capture preceding the imported set. Measurement logs and Rust calibration values are unchanged.

These are host verification repairs, not new device measurements or ARM release qualification.
