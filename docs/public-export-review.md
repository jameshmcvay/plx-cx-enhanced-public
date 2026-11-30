# Combined public-export review

Reviewed local Plx export through `0bad659` and local rootkit export `d532660`.
The [publication checklist](publication-checklist.md) records the final local evidence and decisions.
Plx and rootkit source repositories are public; no private repository
visibility, TV state or private source changed.
This is a source/publication readiness review, not release qualification.

## Findings and disposition

| Area | Finding | Next action |
| --- | --- | --- |
| Root provisioning | [Rootkit source](https://github.com/jameshmcvay/lg-cx-rootkit-public/tree/43e7f36147c3822083f1336f202e552f26720ba5) is public with fresh history, MIT licence, preserved root worker/startup and 59 passing offline tests. | Plx setup links pin this reviewed revision. Manual installation and historical qualification limits still apply. |
| Root dependencies | Official Homebrew 0.7.3 and its bundled Dropbear match both preserved pins. Offline preparation accepts the verified IPK directly. | Keep the download external; retain hash checks and manual provisioning/recovery limits. |
| DTS integration | Public DTS builder inputs match all 29 Plx pins; local packaging no longer needs the exact private installer container. | Public binary downloads must exclude firmware-derived payloads. DTS-enabled local builds are documented; on-TV asset import is not implemented. |
| Telemetry | Make/release defaults are off and reporting credentials are excluded; focused host checks passed. | Inspect the eventual ARM artifact and run release gates before shipping. |
| In-app support | Fork support copy now uses the public GitHub issues URL. No upstream support mailbox or private reporting promise remains in active catalogues. | Public issues are available; a private reporting channel remains unconfigured. |
| Hosted destinations | Nightly commands return empty feeds without network access; site origins use the invalid staging host, dashboard data is local, and inherited pages/guides are labelled staging. All jobs remain disabled. | Configure real hosting and review the inherited marketing content before any site or feed publication. See `public-destinations.md`; the optional upstream HUD gallery remains a separate runtime decision. |
| Privacy/security policies | Fork policy and app copy now describe endpoint-free defaults, public support and unavailable confidential reporting. Unconfigured consent switches and sign-in report actions are disabled. | Establish an actual private disclosure route before a public binary release; do not promise one prematurely. |
| Identity | Launcher artwork is replaced, but stable app/service IDs remain upstream-compatible. This is intentional for the household setup and affects every companion. | Decide public replacement-versus-coexistence behavior before changing IDs; a rename requires coordinated installer/runtime work. |
| Branding | Existing `TRADEMARKS.md` reserves upstream identity, and the owner has explicitly chosen to retain the approved Plx/Plex-inspired icon. | Retain the approved artwork. The owner decision is not a third-party permission determination. |
| Source/licences | Plx GPL notices, historical MIT grant and third-party notices remain; rootkit MIT/source attribution remain. Screenshot credit records exist. | The current 209-file asset inventory records four completed cleanup groups; the 17 fork identity files are retained by owner decision in `asset-review.md`. This candidate uses fresh history to exclude omitted assets. Complete corresponding-source checks for the final binary artifact. Existing credits are evidence to review, not a blanket licence clearance. |
| Verification | Rootkit's 59 offline tests pass; Plx's full host gate passes on `0bad659`, with prior shipping-feature checks passed but final ARM qualification outstanding. | Run full host/shipping/ARM gates after the remaining release configuration changes. Build/workflow PRs also require the repository's build benchmark evidence. |

## Publication order

1. Rootkit source is published at `43e7f36147c3822083f1336f202e552f26720ba5` with Actions disabled, no Pages site and no binary releases.
2. The owner approved Plx source publication. Approved artwork, endpoint-free
   defaults and pinned public rootkit links are retained. An installer still requires ARM/package/device qualification.
3. Keep private originals unchanged. The source publication did not alter their visibility.
4. Source publication does not authorize Actions, Pages, nightlies, telemetry uploads
   or binary distribution. Enable services only through a separately reviewed change.

Do not globally replace upstream URLs: attribution, licence references, protocol/schema
identifiers and test fixtures can legitimately retain upstream addresses.
