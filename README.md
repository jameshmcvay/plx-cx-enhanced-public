# Plx CX Enhanced

**Available as source. Build locally; no prebuilt installer is distributed.**
Start with the [CX setup map](docs/cx-root-setup.md) and
[local DTS build guide](docs/cx-dts-build.md).

An LG CX-focused fork with DTS passthrough support, Dolby Vision handling, richer
playback controls, and a startup toolkit for rooted webOS televisions.

Built on [GLinnik21/plx-native](https://github.com/GLinnik21/plx-native), the native
Plex client by Gleb Linnik. Upstream provides the client and playback foundation;
this fork maintains our CX enhancements alongside integrated upstream changes.
See the [upstream project](https://github.com/GLinnik21/plx-native#readme) for its
broader feature overview, screenshots and supported televisions.

## What this fork adds

- **No ongoing Developer Mode requirement:** our rooted CX setup keeps Plx
  installed across reboots without Developer Mode session renewals, with persistent
  root SSH for maintenance. See [how this is provisioned](#installation-without-developer-mode).
- **TV enhancements:** DTS activation, temporary privacy controls, Rakuten-button
  remapping to Plx, and **USB Ethernet Remap (eth0)**, accessible from the account menu.
- **Startup toolkit:** saved feature choices, a smooth 20-second countdown,
  cancellation with Back, and per-step status in a standalone
  [TV Enhancements app](tools/tv-enhancements/README.md).
- **CX playback handling:** late DTS-core inspection, guarded audio readiness,
  Dolby Vision Profile 7 → 8.1 conversion policy, and firmware-guarded seeking
  with chapter-recovery handling.
- **Version and track selection:** a Play/Resume version popup, remembered file
  choices, audio/subtitle selection before playback, and track names with
  technical details underneath.
- **Browsing polish:** Dolby Vision source badges, artwork preloading while a
  title is focused, and a bounded detail-page reveal. Cold artwork gets up to
  250 ms; prepared artwork does not wait for metadata.
- **Playback preferences:** Low/High buffering without changing startup priming,
  with diagnostic playback text off by default.

## Compatibility and limits

The enhancements are developed and tested on our rooted LG CX. Firmware-specific
checks remain in place; this is not a compatibility promise for every webOS TV.
DTS-HD/DTS:X playback may use the embedded DTS core rather than pass through the
lossless or object-based stream. Profile 7 → 8.1 conversion does **not** provide
full FEL enhancement-layer decoding.

USB Ethernet remapping helps LG recognise the adapter as its wired connection;
it does not establish USB power retention during deep standby. USB standby and
Wi-Fi wake experiments remain separate research. Temporary privacy controls are
selective service controls, not a claim that all TV monitoring is disabled.

## Installation without Developer Mode

Our CX root-access and persistence work lets Plx remain installed and maintained
without keeping LG Developer Mode installed or renewing its session. This is a
property of the **provisioned rooted TV setup**, not something the Plx IPK alone
establishes.

The public [LG CX DTS passthrough kit](https://github.com/jameshmcvay/lg-cx-dts-passthrough-public)
is the source-available DTS and temporary-root foundation for our CX work. It
covers building the firmware-derived audio components locally and activating
DTS on the matched TV. Its current public setup uses Developer Mode and does not
install persistent root access or boot hooks; the persistent setup described
below is an additional layer.

The [public setup map](docs/cx-root-setup.md) explains the complete dependency chain.
The [CX rootkit source](https://github.com/jameshmcvay/lg-cx-rootkit-public/tree/43e7f36147c3822083f1336f202e552f26720ba5) now provides the guarded initial-root helper,
persistent-SSH baseline and manual provisioning/recovery documentation. Its offline
preparer is not an automatic TV installer. The public
[root research](https://github.com/jameshmcvay/lg-venc-root) documents a GFX-based
proof of concept; it is not a substitute for that provisioning guide.

On the recorded CX, Homebrew Channel's elevated boot activity starts key-only
root SSH, and a separate app-preservation arrangement keeps the installed apps
available. Developer Mode was removed and SSH returned after an owner power cycle.
Provisioning writes persistent configuration; it is not a RAM-only enhancement.
The offline rootkit bundle preparer is not an automatic TV installer.

The [TV Enhancements startup kit](tools/tv-enhancements/README.md) builds on that
existing setup to offer the countdown and reapply selected temporary enhancements.
Persistent app installation does not make runtime DTS patches permanent. Firmware
updates and other TV models are not covered by the recorded installation result.

## Source distribution

The source is public at [plx-cx-enhanced-public](https://github.com/jameshmcvay/plx-cx-enhanced-public). This fork is distributed as source, with local build and manual setup instructions.
No prebuilt installer is planned for this publication. Root access, the startup helpers,
and locally built DTS inputs are separate setup steps; cloning or building Plx does not
provision them automatically. Firmware-derived DTS payloads are not distributed.

The read-only public source-audit workflow is active. Installer releases, nightlies,
Pages and other publishing jobs remain disabled. See [publication scope](PUBLIC-EXPORT.md).

Device testing on the existing provisioned CX is recorded in
[the acceptance report](docs/cx-public-device-acceptance.md), including the distinction
between the public app and the locally bundled DTS payload.

## Building and documentation

- [Build and test guide](docs/building.md) for the inherited client build.
- [Local DTS build and packaging guide](docs/cx-dts-build.md), using the public
  DTS kit and your own firmware inputs; no private repository is required.
- [Root and companion setup map](docs/cx-root-setup.md) for the separate provisioning steps.
- [Startup toolkit](tools/tv-enhancements/README.md) for the enhancement coordinator.
- [Integration review](docs/cx-upstream-rebase-evaluation.md) for retained CX
  behaviour and integration evidence.
- [Upstream installation guide](https://github.com/GLinnik21/plx-native/blob/main/docs/install-and-verify.md)
  for upstream releases; those packages do not constitute this fork's enhancement bundle.

## Credits and licence


[GPL-3.0-or-later](LICENSE), © 2026 Gleb Linnik. The PlxNative name and its brand artwork are excluded — see
[`TRADEMARKS.md`](TRADEMARKS.md), which also carries the Plex and LG non-affiliation statements.
Third-party components and their licences are in
[`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md) and `licenses/` — notably the app ships its own
LGPL build of FFmpeg. Those notices and licence texts ship inside the `.ipk` too, so they travel
with the binary and not only with this repository.

This is an unofficial client, not affiliated with, endorsed by, or sponsored by Plex GmbH or LG
Electronics. "Plex", "Rotten Tomatoes", "IMDb", "TMDB", "LG" and "webOS" are trademarks of their
respective owners; where they appear in the app, they identify whose service or score is being shown.
