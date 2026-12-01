# Public-source CX device acceptance — 1 December 2026

The owner tested the public application on the existing provisioned LG CX. This
is qualification of that setup, not a fresh root installation or permission to
redistribute firmware-derived DTS assets.

## Artifact and installation

Application source: `18f9c608e476b5482ecfe81cdd8c5f95549f60f9`. The later
`a75d362d71e4b754ec7906ae0960c48f5ea69f86` checkout contains documentation-only
changes. The previously prepared public IPK has SHA-256
`be771b3e73eac0489f388a93a7656f8177ad7d12b7f976c1c568b13905657756`.
Its isolated source-bundle rebuild was byte-identical.

The device test used a local stable release package with the existing pinned DTS
input added through the documented local-build option. Comparison with the public
IPK found all 83 other common files byte-identical; package metadata added the DTS
service registration, and 35 private DTS files were added. All 118 installed app
and service files matched the local package. Settings were unchanged across
installation, rollback and reinstallation. The app reported `features=release`.
The private package and raw device/settings captures are not public release assets.

## Observed results

| Check | Evidence | Result |
| --- | --- | --- |
| DTS activation/playback | Owner heard DTS; service returned ACTIVE | Pass |
| Activation closes and reopens Plx | Documented coordinator lifecycle; no new fault record | Expected restart |
| Dolby Vision, seeking and chapter jumps | Owner confirmation | Pass |
| Version picker | Owner confirmation | Pass |
| Audio and subtitle selection | Owner confirmation | Pass |
| Automatic fresh-boot startup | Owner saw the suite; receipt complete with all four rows active | Pass |
| Back during fresh-boot countdown | Receipt skipped, reason skip; all four rows pending | Pass |
| Rollback to previous private stable and reinstall | Package hashes and settings readback | Pass |

A possible audio/video sync issue was reported once, but did not reproduce on the
subsequent public-source run. No title/timestamp or causal diagnosis was captured;
it is not a confirmed regression or evidence of a fix.

The startup checks exercised the existing companion installation and root setup
with the new Plx app. They do not prove fresh companion provisioning from public
sources, standby/no-repeat behavior, every codec/profile or other TV firmware.

## Public download distinction

The public IPK omits firmware-derived DTS components. For the tested integrated
DTS path, follow [locally built DTS inputs](cx-dts-build.md), which references the
[public DTS kit](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public).
That guide accepts locally rebuilt, hash-verified input without a private repo.
No on-TV asset-import flow exists. Do not describe the bare public download as
including the DTS activator or the provisioned startup/root environment.

Device acceptance does not clear the remaining distribution review in
[the runtime-source audit](cx-runtime-source-audit.md), or enable publishing jobs.
