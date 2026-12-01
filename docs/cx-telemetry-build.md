# Telemetry build policy

This public staging fork defaults to `TELEMETRY=off` for Make builds and for
stable, release-candidate and nightly workflows. Publishing jobs remain disabled
until the separate public-release review is complete; the read-only source audit is active.

Off mode removes both Sentry/PostHog credential pairs from the compiler environment,
even when supplied by the shell, Make command line or local JSON configuration.
The existing endpoint checks therefore report unconfigured. No telemetry Cargo
feature or runtime consent bypass is introduced. The existing configuration stamp
changes when effective endpoint values change, invalidating the previous build.

The CI off-mode check rejects nonempty endpoint variables or a nonempty telemetry
stamp. The Sentry upload step is skipped, so an off-mode release does not need a
Sentry upload token. Local debug symbols and ELF/package checks are retained.
Sentry Native remains linked: this change controls configuration and reporting,
not dependency removal or package size. Local stable ARM packaging and source-bundle
validation have passed. Those checks do not establish TV behavior or distribution clearance.

## Optional reporting builds

A maintainer can explicitly use `TELEMETRY=production` or `TELEMETRY=development`.
Only the selected pair reaches the compiler. Production uses `PLX_SENTRY_DSN`
and `PLX_POSTHOG_KEY`; development uses the corresponding `_DEV` variables or the
existing ignored `pkg/telemetry.local.json`. Use your own destinations and establish
your privacy/support policy before distributing such a build. Existing app consent
is still required; selecting a build mode does not grant user consent.

The reusable workflow accepts those same explicit modes and retains its configured
endpoint and symbol-upload checks. The public release callers explicitly select off.
Direct Cargo invocations bypass Make's policy: do not supply endpoint environment
variables to direct Cargo when checking an endpoint-free build. Shipping goes through
the documented Make/release path.

## Offline checks

`python3 -B ci/test_public_telemetry.py` exercises the real Make compiler-environment
query, inherited and command-line values, local JSON, explicit mode selection, invalid
modes, workflow defaults and rejection of inconsistent build stamps. These checks do
not establish device behavior or replace inspection of the eventual ARM package.
