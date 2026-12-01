# Public staging destinations

The source repository is public. No website, installer, update feed or reporting
service is activated by source publication. The separately authorized read-only source-audit
workflow is active; publishing jobs remain disabled. Dependabot version updates are disabled separately:
its retained recipe lives at `ci/dependabot.disabled.yml`, outside GitHub’s active
configuration paths. Repository Actions settings alone do not disable Dependabot.

## Unconfigured fork services

- `ci/nightly.py` uses the same reserved `.invalid` origin as `site/CNAME` and the
  documentation renderer. Its `latest-json` and `repo-json` commands return an
  unavailable result / empty package list without querying GitHub or downloading assets.
  Pure rendering helpers remain testable. Configuring a real feed requires an explicit
  policy change, actual hosting, package review and updated tests.
- Main-site download, support, fork privacy and documentation links lead to a local
  publication-status page. Upstream source, historical discussions and credit evidence
  remain attribution links. Site metadata and sitemap use the invalid staging origin;
  robots excludes the entire staging site.
- The inherited CI dashboard reads same-origin data files, including explicit local
  fixture overrides, rather than the upstream repository's metrics branch. Fork commit
  links name the public source repository; dashboard hosting remains disabled.
- Rendered documentation and install/troubleshooting/nightly source guides explicitly
  identify their staging status. The retained marketing pages and media are references,
  not a qualified public product website; their copy and branding still need review.

## Deliberately retained references

- HUD schema identifiers remain upstream protocol identifiers. Rewriting them would
  change a format contract rather than configure hosting.
- Credits, historic issues/commits, source attribution, upstream localization guidance,
  dependency source URLs and hash-pinned build-tool mirrors remain references to their
  actual sources. A source link is not a promise that upstream supports this fork.
- The app's optional HUD gallery still uses `https://huds.plxnative.com` and the upstream
  signed-index trust keys. It is opened explicitly, not an app update feed. Changing or
  disabling it requires a separate runtime/data-layer decision and verification.
- Lab transport is separately configured; test examples naming the upstream lab are
  fixtures, not a newly configured fork service.

This is a destination-policy audit, not a claim that the app makes no network requests.
Plex/account/server operations remain necessary. Reporting configuration is documented
in `cx-telemetry-build.md` and `PRIVACY.md`.
