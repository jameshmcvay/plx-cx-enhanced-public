# CX DTS development fork

**Current local development:** [complete CX audio activation and recovery](cx-audio-recovery.md)
adds the ARC correction, guarded Plx view repair and live playback-readiness gating. The v2
coordinator is not yet device-qualified. The original 0.2.0 integration below is historical
where it describes host-only activation or byte-identical service behaviour.

This fork adds bounded DTS core inspection, device audio policy, native DTS activation controls
with a standalone or privately bundled worker, and temporary TV privacy controls. Building it
does not contact or change a television. Desktop tests cannot establish audible output or
permanent installation.

## Audio policy and routing

Account menu > Enhancements > Advanced & diagnostics > Audio codec overrides distinguishes the TV codec table from confirmed sound. All output is
labelled unverified: neither a codec row nor a successful activation proves a receiver heard DTS.
On the CX, missing runtime readiness removes DTS regardless of the saved override. Otherwise
Auto follows the table; Disabled removes that codec from normal profiles and Force Direct Play;
Enabled supplies membership with the recorded channel limit, or a conservative 2-channel AAC /
6-channel AC3, EAC3 or DTS limit if no limit exists. Preferences are install-wide, default Auto,
and are applied to subsequent playback decisions. They do not modify the hardware evidence.

Plex's `dca` stream codec and `dca-ma` Media codec are normalized to the `dts` family on
JSON ingestion. Track profile, title and source channel count stay intact. Previously those
aliases failed the local audio eligibility check even with DTS Enabled, causing an AAC remux.
Normalization also lets the existing core probe and native DTS payload recognize those tracks;
it does not claim DTS-HD output or bypass channel/core validation.

When Auto sees a DTS source whose channels exceed the effective limit or are unknown, a separate
Part reader inspects up to 8 MiB / 4096 packets / 30 seconds. Four matching core headers, with a
supported channel count and 32, 44.1 or 48 kHz sample rate, are required. This can admit a 7.1
DTS-HD source containing a supported 5.1 core. It does not admit extension-only DTS-HD, unknown
channel modes, embedded XCH/XXCH/X96, corrupt/truncated headers or changing core formats.
The source label is preserved and proof is not persisted. A fresh resolve clears old proof.
The audio menu uses the measured core channel count for capability checks and marks these tracks
as “Plays DTS core”; the source’s 7.1 label alone must not claim server conversion.

Only the explicit selected track's MDE request relaxes the DTS source-label channel ceiling.
Normal transcoder output profiles keep the effective device limit. The demuxer still strips HD
extensions and refuses unsupported or changing core formats during playback. Core probe failure
logs an unverified reason and keeps normal channel restrictions, allowing ordinary server
conversion. A runtime format failure uses the existing demux failure path.

## Optional Activator interface

The DTS passthrough toggle starts disabled until **Verify status** returns a verified active or
inactive result. There is no separate visibility switch. Opening the page and starting the app
never call the DTS service. Verification, activation and turning DTS off each have a
default-Cancel confirmation. The ordinary package uses these fixed activation endpoints:

- `luna://nz.jhm.dtsactivator.service/status`, empty JSON payload.
- `luna://nz.jhm.dtsactivator.service/activate`, empty JSON payload.

Standalone/legacy calls invoke DTS Activator 0.2.0's temporary-root worker; the v2 bundled
coordinator adds complete app-view preparation around that unchanged worker. This interface is intended for the
prepared OLED55CX6LA on firmware 04.64.00. Public source and ordinary packages contain no
firmware or patch payloads. A private debug package can now include the activator service itself,
as described below. Both backends use the same native Enhancements controls, focus navigation,
confirmation dialogs and result messages; no separate activator UI is launched.

The app admits calls only while its playback is idle, prevents new playback during the call,
and leaves the system-wide firmware/idle/receipt checks to Activator. The v2 coordinator explicitly
closes/reopens Plx when activation or repair is requested. Activate before the first
playback after a full boot: a process can retain LG audio plugins after stopping, so merely
stopping a previously used player may not satisfy Activator's idle check. Other TV apps must be
idle too. Use the previously validated HDMI ARC / Pass Through configuration; speaker decoding
is not established by this work.

V2 accepts typed complete-operation results and independently gates playback on local runtime
evidence. A legacy nested ACTIVE result is reported as incomplete, not ready for Plx. Transport success alone is insufficient. A timeout or malformed reply
leaves the outcome unknown; an uncertain activation also blocks further in-app maintenance/playback because a partial
attempt may need reboot. V2 preflight refusals preserve their specific, retryable result. There is no automatic retry. Follow the displayed
instructions and fully reboot the TV before restarting the app after an uncertain operation.
LS2 service permission and foreground/background operation still require device testing.

## Private bundled activator

Build a single debug IPK using the locally held, TV-tested DTS Activator 0.2.0 IPK:

```sh
PLX_DTS_ACTIVATOR_IPK=/absolute/path/to/nz.jhm.dtsactivator_0.2.0_all.ipk \
  make FLAVOR=debug WEBOS_SDK=/path/to/webos-sdk ipk
```

The input must match SHA-256
`7f4ac97d7e116821f3ee6d8d8d5c44d0d9d88aaae97ed671491736572ba081fa`.
Packaging reads the archive without executing or extracting its programs. It copies only the
29 pinned worker/launcher/bundle files and supplies a two-method service wrapper plus the v2
coordinator and derived ARC library. The original
worker, firmware/model/kernel guards, idle checks, payload hashes and one-attempt receipt remain
byte-identical. The original app UI and diagnostic/root-proof endpoints are not included.
No private input is downloaded or committed. Stable/nightly bundling is refused. This debug IPK
is for local development, not a public binary release; it contains privately supplied vendor
assets and retains the upstream development branding.

The package registers `<app id>.dtsactivator` alongside its storage service, following LG's
[service naming requirement](https://webostv.developer.lge.com/develop/references/services-json).
An exact `dts-activator-bundled` marker in the app directory selects that service. Without it,
the existing standalone endpoints remain available. An invalid marker or failed service call
never triggers a fallback attempt. Archive checks verify all service byte hashes, executable
modes and package membership even without access to the private source IPK. `make ipk` without
the environment variable creates a fresh ordinary package; `make deploy` does not install this
additional service or marker, so it cannot substitute for installing the bundled IPK.

In Profile menu > Enhancements > DTS passthrough, choose **Verify status**, then use the toggle.
Turning On activates DTS or repairs its Plx views; turning Off asks to restart the TV and clear temporary enhancements.
The restart uses the installed Homebrew Channel
`luna://org.webosbrew.hbchannel.service/reboot` method with an empty payload, never a caller-supplied
command or a fallback execution path. This fixed method was confirmed in the installed CX service
source. A restart acknowledgement is shown only as requested, not as proof that DTS is off; an
unconfirmed request is never retried automatically. Cancel does nothing. The actual reboot is
not exercised by UI validation. No startup or boot hook is installed. Full boot clears the
volatile audio patches, even if the package persists.

The original cross-process lock path is intentionally preserved. The standalone and bundled
services can receive different app UIDs: a lock left by the other identity refuses further work.
Use one activator per boot. After using the standalone app, fully reboot before testing the
bundled one. Do not remove the lock or receipt to work around a refusal. The bundled Node service
latches unknown/killed/timed-out worker results until its process exits, while typed preflight
refusals stay retryable; this supplements the worker's persistent
per-boot checks and the player's unknown-outcome latch, and does not replace a full reboot.

Offline private-payload verification:

```sh
PLX_TEST_DTS_ACTIVATOR_IPK=/absolute/path/to/nz.jhm.dtsactivator_0.2.0_all.ipk \
  python3 -m unittest discover -s ci -p test_storage_service_package.py -v
```

The ordinary suite uses synthetic bytes and a mocked Node process runner. The optional test
verifies the real private archive and every bundle manifest entry without running the worker.
The package, service authorization, VENC access in the generated native-service jail, first-boot
activation, audible ARC playback and persistence must still be tested at home.

## Permanent installation boundary

This development branch does not alter Developer Mode or persistence. Preserve the existing
rooted TV's working persistence arrangement. When home, first verify the existing activator and
persistence state, then install a separately identified development package through the existing
root/Homebrew-compatible installation path. Do not reinstall Developer Mode as a shortcut.
Verify the new app survives a cold boot with Developer Mode absent, and separately verify whether
DTS activation must be repeated after that boot. Package persistence and audio patch activation
are different properties. No deployment or TV connection was performed during development.

## Verification and review

Run `make check`, the shipping-feature cargo check, `make` with the webOS SDK, and the desktop
simulator with a fresh runtime root and synthetic data. The additional ignored
`dts_core_probe_reads_real_frames_without_starting_playback` test uses bundled host FFmpeg and a
loopback server; run it explicitly after `make sim-macos` or `make check-ffmpeg` stages FFmpeg.
The UI tests cover explicit confirmation and all shipped locale row widths.

Manual FFI review: the probe reuses the pinned bundled FFmpeg's existing functions and structs;
no dynamic symbol, library candidate, SONAME, ABI declaration or library load order changed.
Its private AVIO owns its byte budget and deadline, and teardown uses the existing side-reader
RAII. Activator calls reuse the existing LS2 registration/call/context lifecycle, on a worker
thread. No new external native dependency was introduced. An ARM link and firmware symbol matrix
remain separate evidence from actual LG playback and LS2 authorization.

## Verified ARC startup checkpoint (2026-10-12)

The [ARC startup checkpoint](../research/arc-startup-2026-10-12/README.md) preserves
the owner-confirmed first-playback audio correction, its reproducible source and
the matched device tests. It also records the required per-app library, plugin and
registry views. This later hardware work supersedes the development-only status
above for that specific volatile setup. The shipped Activator 0.2.0 bundle remains
unchanged; this checkpoint does not add automatic activation or cold-boot recovery.

## Boot-only TV privacy trial

Profile menu > Enhancements > TV privacy has a **Pause TV tracking and ads** toggle and
**Verify status**. Opening the page only reads status; the toggle is disabled until both services
have a verified state. On applies the temporary block; Off restores the services. Partial or
unknown results disable the toggle and expose **Restore TV services** for recovery. Apply and
Restore are refused while Plx playback is active. The
fixed local protocol controls only ACR (`acr2`) and advertising (`admanager`); it does not
change consent settings, audio patches, diagnostics, assistant services or app preloading.

`tools/tv-privacy-helper.py` is separately provisioned as root under `/tmp/lg-tv-privacy/`
on the tested CX firmware 04.64.00. It is **not installed by packaging, app launch or any boot
hook**. The page refreshes status every three seconds and never reapplies automatically. The UI remains
in the app after a reboot, but reports the helper unavailable until it
is provisioned again. This deliberate limitation keeps the experiment boot-local.

The helper authenticates Unix-socket callers using kernel peer credentials, the provisioned
Plx UID and its exact private-debug executable path. It accepts only status/apply/restore,
checks both original firmware executable hashes before changing either service, and uses
removable bind mounts without overwriting those executables. A separate 60-second recovery
process restores services if an apply is interrupted; a verified successful apply remains
active until Restore or a full TV restart. Apply/Restore are idempotent. ACR may need a forced
termination after its graceful shutdown stalls. Unknown outcomes are never reported as success.

Each recovery process now checks that it owns the active transaction while holding the
same lock as Apply/Restore. A delayed watchdog from a failed or interrupted older attempt
cannot undo a newer block. A completed Apply or Restore disarms recovery, and a failed
watchdog launch leaves any older recovery ownership intact without changing services.
Host regressions cover these transitions; this changes neither the service list nor the
boot-only lifetime. On 2026-10-24 the corrected helper recovered a deliberately interrupted
apply on the CX, restored both original executable hashes, and passed Apply → Restore →
Apply. The final block remained active past the watchdog window, with the socket visible
inside Plx. No startup installation or Plx executable change was needed for this helper update.

Emergency restore over the existing root SSH connection:

```sh
python /tmp/lg-tv-privacy/helper.py restore
```

A full reboot clears the helper and blocks; standby can retain them. Restarting Plx retains
them. Do not reboot merely to test this while other experimental DTS patches are boot-local.
Owner testing should cover fresh DTS and Dolby playback, pause/seek/resume, Home and remote
controls, other apps, HDMI/ARC switching, standby/wake and normal use over several days.
Host checks and process health alone do not establish audible playback or long-term stability.

## Pre-play tracks and sleeping storage (2026-10-15)

Movie and episode detail pages offer **Audio & subtitles** before Play or Resume.
Choices stay local to that detail page and are sent with the playback request; opening the
sheet does not read media bytes, start playback, or change Plex account preferences. Automatic
retains the usual selection policy, while Subtitles Off is an explicit override. A chosen
unsupported audio track is converted instead of silently replaced with another track.

DTS core inspection runs during playback preparation, after fresh metadata is available.
An explicit audio choice limits inspection to that track. The 30-second deadline accommodates
a sleeping disk's first response; inspection returns immediately once four matching core
headers are found. It adds no fixed wait and retains the existing byte and packet limits.
An inconclusive probe remains unknown and leaves the conservative server-conversion route.
The delayed-response regression reproduces the old four-second failure and verifies both a
five-second delayed response and an immediately available file using bundled host FFmpeg.

Playback-method annotations in track lists and detail-page facts now follow **Settings >
Advanced & diagnostics > Playback debug text**, off by default. Source codec/channel labels and HDR/Dolby
Vision badges remain visible. The setting also retains its connecting/buffering diagnostics.
