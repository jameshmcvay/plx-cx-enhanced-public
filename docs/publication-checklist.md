# Public-source publication checklist — 30 November 2026

This records source-publication evidence and outstanding binary-release work.
Rootkit source was published separately with owner approval on 30 November 2026.
Plx source publication was subsequently approved. At that initial publication, no workflow
was enabled and no TV contacted. The later source-audit activation is recorded below.
The private originals and recovery backups remain separate.

## Historical pre-cleanup audit evidence

This table is retained as a historical record. The current candidate is derived from
`0bad659`, whose full host gate passed all 151 tooling steps and whose shipping-feature
check passed. Candidate-specific results are recorded alongside the repositories in
the local publication review; see [the snapshot record](../PUBLICATION-SNAPSHOT.md).

| Check | Plx public export | Rootkit public export |
| --- | --- | --- |
| Reviewed source HEAD | `8cc51c0423ee417bb37ff70775dbbdc722a8b870` | `d53266061701a838560db4a02861212ad7f92b9b` |
| Tracked files | 2,692 | 26 |
| Reachable unique blobs scanned | 2,745 (134,990,147 bytes) | 26 (106,830 bytes) |
| Credential-pattern / known-private-value scan | No findings | No findings |
| Commit email metadata | GitHub noreply only | GitHub noreply only |
| Working tree / remotes | Clean / none | Clean / none |
| Symlinks | Four; all resolve inside the export and exist | None |
| Host verification | Full `make check` passed: Rust, harness and all 151 tooling steps | 59 offline tests passed; startup shell syntax passed |
| Export manifest | Historical initial snapshot; later changes are Git commits | All recorded file hashes still match |

The scanner examined reachable blob, commit and tag bytes using the repository source-bundle
credential checks, including nested archives, and compared the two available known private
literals without printing them. This is bounded evidence, not a guarantee that arbitrary personal
information or unknown credentials cannot exist. Scope is locally reachable refs, not private
repositories' histories, deleted objects, account-side releases or Actions artifacts.

The `.pem` path candidate in Plx is `pkg/le-roots.pem`, a public ISRG certificate bundle, not a
private key. No tracked IPK, EPK, shared library or static library was found. Five small `.bin`
files total 1,455 bytes and are test fixtures, not firmware packages; their provenance is recorded
in the fixture READMEs. Public-source publication must retain their applicable provenance.

## Rootkit: source published

Published repository: [jameshmcvay/lg-cx-rootkit-public](https://github.com/jameshmcvay/lg-cx-rootkit-public/tree/43e7f36147c3822083f1336f202e552f26720ba5), revision `43e7f36147c3822083f1336f202e552f26720ba5`.

Proposed description: “Firmware-pinned LG CX root access and persistent SSH provisioning
source, with offline preparation, dependency verification and recovery documentation.”

- [x] Fresh history; MIT licence, notices and provenance retained.
- [x] No firmware, dependency packages, client keys, TV host keys or raw recovery captures included.
- [x] Root worker and persistent-SSH startup match the preserved private baseline byte-for-byte.
- [x] Homebrew Channel and Dropbear remain external, hash-pinned inputs. The retained official
  Homebrew 0.7.3 download still matches `d10bf3c753551d7c72fb7a92b20fcd2317e502a220ac668ba8e76f6ea78b363c`.
  This rechecks cached bytes, not current remote availability.
- [x] Exact model/firmware scope, historical acceptance, pending repeat-after-reboot test and
  manual provisioning/recovery limits are explicit. No automatic fresh installer is claimed.
- [x] Owner approved the concrete rootkit repository name and source-only publication.
- [x] Published the fresh source history, updated notices and verified all 28 remote files/modes
  against the local commit, including MIT licence and provenance.
- [x] Verified Actions disabled, Pages off, zero workflow runs and no binary releases.

No further TV test is required to publish the accurately qualified source record. This does not
qualify new models, firmware, automatic rollback or installation behavior.

## Plx: source publication approved

Public source repository: [jameshmcvay/plx-cx-enhanced-public](https://github.com/jameshmcvay/plx-cx-enhanced-public).

Proposed description: “A native Plex client enhanced for rooted LG CX TVs, with DTS
integration and a boot-time TV enhancement toolkit. Based on GLinnik21/plx-native.”

- [x] Fresh public history, fork privacy/contact wording and endpoint-free reporting defaults.
- [x] Host gates passed for the recorded export; publishing jobs remain disabled; nightly commands advertise no packages and
  make no network query; site origins are invalid staging placeholders.
- [x] Root/DTS responsibilities are separated in the setup documentation. Plx itself does not
  provision root or grant Developer Mode independence merely by installing an IPK.
- [x] GPL text, licence declaration, historical MIT grant and third-party notices retained.
- [x] All 116 demo-asset records have source, hash, licence, author and attribution fields.
  Generated credits are verified by tests. This verifies records, not each source's legal status.
- [x] Record the owner decision to retain the approved blue-chevron app icon and splash.
  See `docs/branding/README.md`; this does not establish third-party permission.
- [x] Complete the retained-asset inventory: [209 current hashed entries](asset-inventory.json), following the approved cleanup, including
  binary fixtures/HUD archives beyond the original image/video/font inventory.
- [x] Resolve website marks, sponsor/donation assets, the sample RPU and panel photograph
  in [the asset review](asset-review.md). App branding is retained by the owner decision above.
- [x] Prepare fresh publication history excluding omitted assets; run the candidate audit
  before approving publication.
  “Source-only” does not exempt retained assets or earlier reachable copies.
- [x] Owner approved the repository name/content and source-only publication.
- [x] Published rootkit first and pinned its actual public revision in Plx setup documentation.
  Plx public contact/source destinations are now available; public DTS source links and pins are retained.

For source publication, stable IDs can be documented as inherited compatibility identifiers.
Before distributing installers, explicitly choose replacement versus coexistence: stable IDs
currently overlap upstream and are shared by enhancement companions. Do not rename one component
in isolation. The optional upstream HUD gallery is a separate service decision, documented in
`public-destinations.md`; it is not a fork app-update feed.

## Subsequent source-readiness work

[PR #6](https://github.com/jameshmcvay/plx-cx-enhanced-public/pull/6) added the runtime coverage
index and enabled read-only source-audit CI with owner authorization.
[PR #7](https://github.com/jameshmcvay/plx-cx-enhanced-public/pull/7) packages the pinned runtime
sources and recipe snapshots, preserving documented test-fixture and template-link transformations.
[PR #8](https://github.com/jameshmcvay/plx-cx-enhanced-public/pull/8) provisions those materials
on clean build machines; the actual Linux acquisition check passed. All other workflow jobs remain
disabled. Local ARM/package and source-bundle validation have passed; these are not TV acceptance
or a decision that binary distribution is cleared. See [the runtime audit](cx-runtime-source-audit.md).

## Hold until a separate binary-release review

- Final release-artifact package inspection, matching source validation and recorded device acceptance.
- No firmware-derived DTS libraries/DSP payloads in public downloads. Local DTS-enabled builds
  remain documented; an on-TV asset-import flow is not implemented.
- Final stable branding/package identity, confidential reporting route, installation/recovery
  scope, and any still-needed simulator/device acceptance. The prior simulator capture timed out.
- Actual hosting/update origins, reviewed workflow activation, release credentials and distribution
  listings. A source push is not approval for any of those services.
- Repository-required PR review and build-benchmark evidence where the eventual PR touches build
  files/workflows. Local gate success does not replace those review requirements.

## Recommended next action

Review ARM build/package and corresponding-source readiness before any binary release. Do not flip either private repository public. Before any approved push, recheck the exact
committed tree, new history since this audit, remote target and publication notices. The counts
above deliberately identify the reviewed snapshots rather than claiming to describe future commits.

## Public-source device acceptance — 1 December 2026

[Recorded device acceptance](cx-public-device-acceptance.md) covers DTS, Dolby
Vision, seeking/chapters, version and track selection, automatic enhancement
application and countdown cancellation on the existing CX setup. The tested
local package adds the private DTS payload; public app files were compared and
matched, but this is not fresh provisioning or DTS qualification of the bare
public download. Rollback and reinstall preserved settings. Distribution and
workflow gates below remain separate from this device evidence.

## Source publication complete — 1 December 2026

The owner chose source distribution with local build/manual setup instructions,
and deferred downloadable installers. The repository is public; README entry
points cover the client, public DTS builder, rootkit and startup toolkit. Device
acceptance is recorded above. Firmware payloads and private history remain excluded.
Read-only source-audit CI remains enabled; publishing workflows remain disabled.
The earlier binary-release holds remain applicable only to a future binary release.
