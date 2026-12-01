# Public source distribution

This public repository starts from a clean source snapshot of Plx CX Enhanced.
No private Git history, ignored inputs, installers, firmware, credentials or
workspace backups were copied. The owner approved publication to [https://github.com/jameshmcvay/plx-cx-enhanced-public](https://github.com/jameshmcvay/plx-cx-enhanced-public)
on 30 November 2026. The read-only public source-audit workflow was subsequently
authorized and enabled. Release, Pages, nightly and reusable build jobs remain
explicitly disabled.
Dependabot’s version-update recipe is retained at `ci/dependabot.disabled.yml`,
outside GitHub’s active configuration path. The site CNAME is an invalid placeholder. Do not enable workflows wholesale.

See the [combined export review](docs/public-export-review.md) for the concrete
remaining issues and publication order, and the [publication checklist](docs/publication-checklist.md)
for the reviewed revisions, evidence and outstanding owner decisions. The separate [rootkit source](https://github.com/jameshmcvay/lg-cx-rootkit-public/tree/43e7f36147c3822083f1336f202e552f26720ba5) is public as well.

## Current publication scope

On 1 December 2026 the owner chose to finish this publication as source with local
build instructions, without a downloadable installer. The public README links the
DTS kit, rootkit and manual companion setup. [Device acceptance](docs/cx-public-device-acceptance.md)
records the tested public app with locally supplied DTS assets on the provisioned CX.
Private history, credentials, raw device captures and firmware payloads remain private.

The following items apply only if binary distribution or hosted services are pursued
later. They do not represent unfinished work in this source-only publication, and
this scope decision does not resolve or waive their recorded review requirements.

## Deferred installer and service work

- The approved blue-chevron icon is retained by owner decision. Public app/service
  replacement-versus-coexistence remains a binary-release decision.
- Telemetry defaults to off in Make and release workflows; see
  [the build policy](docs/cx-telemetry-build.md). Local stable ARM packaging and source-bundle checks have passed; final
  device and distribution qualification remain outstanding.
- DTS local-input integration is implemented: see [the build guide](docs/cx-dts-build.md).
  Public downloads must still omit firmware-derived assets. An on-TV asset import
  flow is not implemented; a DTS-enabled package must be built locally.
- Root provisioning source and manual setup/recovery guidance are now public.
  This is not an automatic installer or new TV qualification. [The dependency audit](docs/cx-rootkit-public-audit.md)
  verified both pinned inputs from the official release. The [setup map](docs/cx-root-setup.md) records access,
  historical evidence and remaining gaps; no automatic installer is claimed.
- Fork contact/privacy screens now describe the public issue tracker and
  unavailable private reporting. Nightly feeds are empty, the site uses an invalid placeholder,
  and its CI dashboard reads local data only; see [destination review](docs/public-destinations.md).
  Historical references and upstream attribution remain; they must not be mistaken
  for support, hosted services or privacy commitments for this fork.
- Audit screenshots/third-party fixture provenance and complete the licensing and
  corresponding-source checks for the actual public artifact.
- Run build and test gates on the final public tree. Source scans are not build or
  device qualification. Workflow-policy tests permit the read-only public source-audit job
  and require all other jobs to remain disabled; further activation requires a deliberate
  policy and test update.

Documentation-only host paths and LAN addresses were replaced with examples.
Historical logs are retained for dependency/reference continuity, but their copied
text is sanitised and not a fresh measurement. Five historical release records
have telemetry endpoint literals omitted. The optional upstream OpenAPI reference
with credential-shaped examples is omitted. Code/test fixtures were retained.

`SOURCE-PROVENANCE.json` records the source revision and transformations without
copying private history. Upstream source attribution, LICENSE, LICENSING.md,
THIRD-PARTY-NOTICES.md and component licence texts remain in place.

The export manifest and provenance describe the initial snapshot at `59963bc`.
Subsequent development is recorded in Git; those initial hashes are not a manifest
of every later working tree.

The current fresh publication candidate is described in [PUBLICATION-SNAPSHOT.md](PUBLICATION-SNAPSHOT.md).
