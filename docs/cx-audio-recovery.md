# Complete CX audio activation (local development)

This replaces the split operation exposed by the October 31 incident: the NAS served media,
but DTS loads failed while Plx still advertised DTS. The temporary host patches and Plx jail
views were missing. Fresh activation plus the qualified ARC correction restored audible output.
The v2 package was installed on the CX on November 1. The guarded activation and
fresh post-activation status both succeeded, with the ARC/plugin/registry views
and schema-2 readiness record verified. The owner confirmed the receiver shows
DTS, but playback is **initially silent**. Immediate audio is not qualified; that
investigation is deferred at the owner's request while the startup kit is built.
The first standalone status call stopped
before reaching the service because CX Python omits `pty`. Both callers now use
the device-confirmed `os.openpty` primitive; regression tests exercise the calls
with the optional module unavailable.

## Contract

The private debug package uses `cx-04.64.00-v2`, service version 0.3.0. Packaging still accepts
only the pinned Activator 0.2.0 source archive. It keeps all 29 original files byte-identical,
adds the authored `cx_audio.py` coordinator, and derives `bundle/plx_arc.so` from the qualified
Layer6c input using the existing ARC builder. The derived hash must be
`bbefbf710e3a603dbaf637d60c11e4515eadbe2389d5465f4031f197e3af3e48`.
No vendor payload is committed or downloaded. Ordinary packages still build without one.

The fixed `status` and `activate` endpoints accept only `{}`. The original worker still proves
its own temporary root identity, checks the exact firmware/model/kernel, and holds the original
cross-process lock. Status runs the original hardware inspection and checks Plx's views.
Opening the page does not invoke that privileged operation.

An explicit activation:

1. Inspects host state; refuses unknown/partial DSP state using the existing restart requirement.
2. Checks the payload and refuses other apps' loaded audio resources. If needed, launches only
   the fixed Plx app to create its jail, without any media parameters or remote key injection.
3. Closes Plx and waits for exit. Rechecks system-wide audio/VENC idleness.
4. Runs the original guarded activation **only if inactive**. Its one-attempt receipt, DSP/kernel
   checks, bundle hashes and original registry-write behaviour are preserved.
5. Installs the ARC library, activated plugins and registry as temporary bind mounts in Plx's
   jail. An ownership journal records the original hashes; unknown mounts are never adopted.
6. Verifies all views, publishes a root-owned readiness record, reopens Plx, and verifies again.
   Already loaded library inodes must match the prepared files. Recreated/missing views fail closed.

No startup hook, persistent root daemon, firmware replacement or automatic retry is added.
The application may close before the initiating service reply arrives; the relaunched application
uses fresh local evidence, not a saved UI success flag. The fixed close/launch service lifecycle
survived the November 1 activation and returned a verified Active result after
Plx reopened. Recreated-jail repair and interrupted-operation recovery still need
separate device qualification.

## Failure and recovery

| Result | Meaning and next step |
| --- | --- |
| Inactive | No activation has occurred. The toggle can request complete activation. |
| Repair required | Host DTS is active but Plx views are incomplete. Explicit activation repairs the views without rerunning DSP activation. |
| Idle required | Another app holds audio resources. Stop it, then verify status. |
| Preflight failed / incompatible | Refused before audio mutation; inspect installation/firmware. This is not automatically an uncertain DSP attempt. |
| Restart required / unknown | DSP activation began and failed, the host is partial, or the worker timed out/died. Never retry automatically or remove its receipt. |
| App reopen required | The fixed app launch failed. Open Plx and verify status. This is not reported as complete success. |
| Legacy incomplete | A v1/standalone worker verified host DTS only. Install the complete bundle before claiming Plx readiness. |

Reversible mount failures unwind only the binds installed by that transaction, in reverse order,
and only while their source inode still matches. An existing journal permits explicit repair of
known partial mounts; missing journals, changed originals or foreign mounts require investigation
or reboot. Original files remain below the mounts. An interrupted DSP operation remains governed
by the original one-attempt boundary, even after restarting the service.

## Playback readiness and enhancement status

On the exact CX model, the application requires a v2 readiness record plus matching hashes for the
ARC library, five DTS plugins and registry **in its own namespace**. It also rejects mismatched
already loaded library inodes. Every check re-stats files; only hashes of unchanged identities
are cached. A boot UUID is never accepted as readiness evidence: the October 31 reboot retained
the same reported UUID while uptime reset and the temporary setup disappeared.

When readiness is absent/unknown, effective DTS capability is disabled even if the codec table or
saved override says Enabled. Normal and forced profiles cannot advertise DTS, and selected tracks
use the existing compatible server-conversion policy. Other codecs and video capability remain
unchanged. The policy does not promise that every file has a compatible server conversion route.
Non-CX TVs retain their native codec policy; simulator runs do not access TV state.

These local checks touch neither NAS media nor the privileged worker and do not reprobe DSP RAM
on every frame/playback decision. Full hardware proof remains the explicit status/activation
operation; a matching file view alone is not evidence of receiver sound. Receiver and resume
behaviour remain device acceptance checks.

The DTS page invalidates an On state when local readiness disappears. The privacy page now polls
its existing read-only status operation every three seconds, just as the Rakuten page already does.
Neither page silently reapplies an enhancement. Privacy remains boot-only; Rakuten retains its
separate current-state and saved-startup switches.

## Validation and later TV acceptance

Local tests inject failures at the preflight, DSP, mount, publication and relaunch boundaries;
check rollback ownership/order, safe-refusal propagation and timeout latching; verify cached-file
replacement and stale mappings; and exercise DTS capability suppression and privacy-state refresh.
Private archive checks reproduce the qualified ARC hash without executing the payload.

Before installation is treated as qualified, test: fresh boot activation before any playback;
activation after Plx has played Dolby audio; refusal while another app holds audio; first-play DTS
and Dolby sound; app close/reopen; standby/resume; full reboot; missing/recreated jail; controlled
mount failure/rollback; and loss of SSH mid-operation. Use synthetic playback and receiver checks,
not real account writes. Test the actual DTS Off reboot action separately. No automatic boot
activation should be enabled as part of this milestone.
