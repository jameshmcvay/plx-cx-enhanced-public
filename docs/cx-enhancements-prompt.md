# CX enhancements prompt investigation — 2026-11-01

The native notification dialogue is available on this CX. A root-originated
`com.webos.notification/createAlert` request returned an alert ID, and the owner
confirmed that the harmless preview appeared. The first prompt disappeared at
its 45-second timeout. A second prompt used a 120-second timeout. Closing each
specific returned alert ID with `closeAlert` returned success. Neither test
contained enhancement operations: button and dismissal actions requested only a
fixed test toast. No startup hook, application install, service registration or
firmware change was made.

The owner did not reach the first Back test before timeout. At the time of this
record, no observation confirms Back's callback or either button's callback on
the second attempt. Those remain pending, despite the implementation evidence
below. No system-level screenshot was obtained; appearance evidence is the
owner's observation.

## Evidence from the installed firmware

Read-only copies were inspected locally; vendor source and binaries are not
included in this repository. Relevant SHA256 fingerprints:

| Installed file | SHA256 |
| --- | --- |
| `/usr/sbin/notificationmgr` | `ee6506b9d441a06e7af62bfa66ca2053a2f0252b3d5c7f63cf8203ea867c29ac` |
| `SystemUI/Notification/Alert.qml` | `cf820cd5d1f8ba3297bf020cc152f10ab07bdeb764854921fb92bf4409b2a445` |
| `SystemUI/Notification/AlertView.qml` | `f458f3e96eefe4f54386ad3deef2b319cd2d096e89c33fb597ffae953aa1d663` |
| `SystemUI/Notification/Services.qml` | `90102f67117d2e006a76e149fcb2fd4c8b8045d1d07b1df0d30d5b211e65ab7e` |

The QML paths above are under `/usr/lib/qt5/qml/`. The installed
`com.webos.notification.api.json` lists create/close alert methods, but no alert
update method. This is consistent with the renderer's model handling:

- Alert model handling removes a specific timestamp for close, clears the list
  for close-all, or inserts an incoming alert. Matching duplicates are removed
  and replaced. No in-place text update path was found in that handler.
- Button activation clears the generic close callback, invokes the selected
  button action, and removes the alert.
- Other removal invokes the close callback when one exists. Thus generic
  dismissal and timeout share a callback; it is not a unique "Back pressed" event.
- The timeout is a delegate timer. Initial focus uses the requested button focus,
  otherwise the first button.
- The service binary includes an explicit UI-not-ready message-queue path.
  Therefore a successful create receipt alone cannot prove visible presentation.

These findings support basic native prompts, but do not establish the display
acknowledgement and ongoing visibility guarantees needed by our countdown policy.
Recreating an alert every second would reset/replace UI state; it is not an
acceptable implementation of a live countdown.

## Next implementation decision

Keep native alerts as a possible static confirmation/failure-summary surface.
For the proposed visible countdown, use a small dedicated UI unless a supported
in-place update and visibility-reporting path is subsequently established. The
existing local prototype remains dry-run only. A TV UI still needs lifecycle,
remote navigation, Back/Home cancellation and service-caller qualification before
any privileged enhancement operation is connected.

The TV's Wi-Fi became unreachable during the first inventory attempt. The owner
hard-rebooted it; SSH returned and the installed USB controller reported Ready.
Only read-only inventory commands had been issued before that dropout. The
network failure's cause was not determined by this notification investigation.

## Shared-service foundations — 2026-11-01

The production policy, worker runtime and fixed worker transports now live in
`tools/tv-enhancements/` in this repository. The standalone app and privileged
daemon are being qualified separately. Automatic application remains unarmed.

A temporary, lease-protected probe over USB Ethernet compiled and imported all
five Python modules with the CX's Python 2 interpreter. Its status-only requests
authenticated the existing root helpers using Linux `SO_PEERCRED` and returned:

- USB recognition: `ready` (the interface rename is not applied).
- Rakuten: `active` (the existing independent boot policy is still in control).
- Privacy: helper unavailable after reboot.
- DTS: refused locally because the installed marker selects the older v1 worker.
  No DTS LS2 request or DSP operation was sent.

The temporary probe files were removed and the lease released. No enhancement,
startup policy, network route, installed app or service was changed by this probe.
This establishes Python compatibility and the existing helpers' status protocol;
it does not establish activation, playback-idle admission, UI visibility or boot
behavior for the new coordinator.

The installed `/usr/lib/node_modules/webos-service/lib/message.js` has SHA256
`c122cffff4d6a1a09879bd4b04e8a6523d3fd7e24244383445cf1b0552774f85`.
Its `Message.sender` comes from the LS2 application ID (with WAM's PID suffix
removed), or from `senderServiceName()` for service callers. This is the source
for a bridge's caller allowlist, not a field to accept from a payload. The root
socket must separately authenticate the bridge process; accepting any Node
process or any member of group 5000 is insufficient. That installed-process
identity and end-to-end bridge qualification remain pending.

## Native bridge decision

A built-in `info` call (not `status` or `activate`) started the existing DTS Node
service without invoking its worker. Its process used the parent app's jail,
all UID fields matched its assigned app UID, and all GID fields were 5000. Node
rewrites/truncates its process title, so argv cannot prove which script it runs.
More importantly, the developer app/service trees and their parents are writable
by other local users on this set. Checking a script pathname/hash at request time
cannot prove which code a previously started interpreter loaded.

The bridge is therefore a small native executable. The rehearsal daemon compared
the kernel-backed `/proc/<peer>/exe` device/inode with a protected root-owned
source bound over the packaged executable. The production design below replaces
those manual binds with a held descriptor for the verified installed executable.
It also validates the app UID range/GID and the bridge validates LS2's application
ID, including only the numeric WAM PID suffix. The root daemon exposes fixed
coordinator methods, not paths, commands or arbitrary feature scripts.

ABI evidence for the CX's `/usr/lib/libluna-service2.so.3.21.2`:
SHA256 `e083e504c50d47f6cd0e45d27d8c77e16dd5c80c79f666547d7b053dc25fc365`.
The bridge's public LS2 symbols were present in the device library. Disassembly
of `LSRegisterCategoryAppend` shows 12-byte method entries with callback at +4 and
flags at +8; `LSErrorInit` writes seven words through +24. Compile-time assertions
pin those layouts against the real NDK header. `LSMessageGetApplicationID` delegates
to the transport's app-ID accessor and normalizes an empty ID to NULL. There are
no private structure offsets or stub libraries in the new bridge. A successful
ARM link alone does not establish on-device LS2 authorization; that remains a
required rehearsal check.

## Standalone rehearsal on the CX — 2026-11-01

App/package `nz.jhm.tvenhancements` version 0.1.0 was installed through the existing
root-accessible app installer. IPK SHA256:
`584ce2566b35c83751e34fb048b7c1bfeb8d6847b0427ae27a441b05584a5fb5`.
Code commit `1cb83978` passed `make check`, including the native bridge caller
self-test, package reproducibility, socket framing and UI policy. The ARM bridge
linked against the real NDK libraries. A local 1920x1080 browser capture was opened
and inspected for layout; it was a fixed-response fixture, not device evidence.

The temporary root daemon is explicitly in `--rehearsal` mode. All four workers
are simulated; their records live under `/tmp/plx-tv-enhancements/rehearsal/`,
separate from the production state and runtime. No enhancement was applied and
no startup hook was installed. This rehearsal does not prove persistence.

The first real UI request was rejected correctly: the app jail did **not** inherit
the protected host service-file bind mount. Its bridge executable had the original
package inode, different from the protected source. Binding the protected source
also onto the jail's service executable and restarting only the identified bridge
fixed the round trip. The installed/root path, jail path and running `/proc/.../exe`
then had the same device/inode. The second app close/relaunch retained this mount.
The production installer/startup must handle both views and newly created jails;
binding only the host service path is insufficient.

The owner confirmed these live tests:

- Feature choices appeared after the bridge correction.
- **Preview selected → Back during countdown:** the app closed. The receipt was
  `skipped`, reason `skip`, with all four rows still `pending` and no work begun.
- **Preview selected → let countdown finish:** all four rows ticked off in order
  and the app closed automatically. Receipt polling observed DTS, privacy,
  Rakuten and USB individually `running`, then `complete` with a cleared guard.
  The transition to applying was approximately 30 seconds after the attempt
  began; the surface-manager visibility log confirmed closure after completion.

The owner requested UX wording/layout polish at the end; functional integration
comes first. Home/foreground-loss behavior, selected-subset behavior on the TV,
real workers, new-jail recovery and fresh-boot startup still need qualification.
The older v1 DTS worker was installed during these preview tests; none invoked it.

## DTS v2 installation and first transport check

After saving and validating a private backup of the installed Plx application,
services and package metadata, the private debug IPK was installed successfully
(`statusValue: 30`, `state: installed`). Its marker is `cx-04.64.00-v2` and its ARC
payload matches the qualified hash recorded in the audio recovery document.

The first standalone DTS status request failed before launching a service caller:
this firmware's Python has `os.openpty`, `fcntl` and `termios`, but no `pty` module.
The transport and audio coordinator now use `os.openpty` directly. Regression tests
reproduce that missing module and exercise a PTY reply. This install is not yet
proof of complete activation, readiness or sound; the rehearsal daemon remains
simulated and no new startup hook has been installed.

The corrected package (`4e06a0b53f81a3b198ba2d4b16fbe49ed2e47a0c79b0b5d837fa0c5caf23b38b`)
was installed after `make check` passed on commit `7d316d81`. The real transport
then returned schema-2 `INACTIVE`, `outcomeUnknown: false`. One call through the
shared DTS worker adapter completed in about 30 seconds and returned
`{"state":"active","code":""}`; this includes a fresh post-activation status.
The root-owned readiness record, mount journal and Plx jail's ARC hash were read
back, and Plx reopened. The owner then confirmed a DTS receiver indication but
initial silence; immediate sound remains unresolved and is deferred at the owner's
request in favour of the startup kit. This
qualifies the individual worker path, not real multi-feature UI progress or boot
installation; the standalone daemon remains in rehearsal mode.

## Boot presentation implementation

The production runtime now consumes its durable boot-attempt claim and launches
only the fixed Enhancements app, asynchronously and at most once. Status and Skip
remain responsive during the launch call. A successful launch reply does not
start the timer: only the app's visible-display acknowledgement does. A failed
launch skips an unpresented attempt; a late reply cannot override a real display
acknowledgement or a newer manual attempt. This path is host-tested, but no boot
hook is installed yet and fresh-boot presentation still needs device validation.

Production bridge authentication now opens the installed executable with
`O_NOFOLLOW`, requires a root-owned regular inode without group/other write access,
and compares its bytes with the protected companion reference. The daemon retains
that descriptor, preventing inode reuse after pathname replacement; requests must
still come from that exact executable device/inode. A same-content replacement
does not inherit authentication. Descriptor close-on-exec prevents child service
callers from retaining the lease. This avoids relying on host-to-jail bind mount
propagation. Host tests cover replacement, symlinks, writable files and different
bytes.

After `make check` passed on `611f10c5`, the idle rehearsal daemon was backed up
and replaced with companion bundle
`39b8c809add42e5aabebdcbf331e248084c2f8bea2424b44f6813a9ed7f6912d`.
Only its identified daemon/bridge processes were stopped, and only the two bind
mounts whose identities matched the rehearsal source were removed. The original
packaged bridge was then visible in both host and jail at device/inode
`45880:161320`. The replacement daemon held that inode on descriptor 5; the
restarted unprivileged bridge executed the same inode. No bridge mounts remained.

A fixed app-identity LS2 `rpc` status request completed through the native bridge
and returned `returnValue: true`, `rehearsal: true` and the unchanged successful
preview receipt. No UI launch or feature activation was part of this background
check. This qualifies the replacement authentication path on the CX; fresh-boot
startup and real multi-feature progress remain unqualified. Persistent companion
installation, privacy helper provisioning, Rakuten boot-policy migration and Plx
client reuse are still outstanding.

## Guarded companion installation

Commit `7190c14c` passed `make check` and the companion was packaged with SHA256
`f198384f38b35930391bf935f4dfff6924915171b09a09c68471ebe52fd488a9`.
The CX compiled every staged Python file with its Python 2 interpreter and
verified the explicit manifest before installation. The installer saved the exact
SSH startup script, migrated Rakuten's independent autostart setting to Off, and
started the real coordinator with `automatic: false`, `rehearsal: false`, `phase: idle`.

Startup backup SHA256:
`e3efaec45e2504ba5149cf00b6ff6fa3a6536ea22ffca0245a3e24f1310d42c1`.
Installed startup SHA256:
`3b8ff9b5a4535c4d81ba604ef4d4e560603d1fc3930606fa973d4d88dca813ca`.
The two added hooks detach only after SSH's existing success paths. The original
USB/Rakuten controller hooks remain intact. Post-install status showed Privacy
restored, USB ready, and Rakuten active for this boot with autostart false.
No enhancement operation was sent by installation itself. The owner made the TV
available; idle Plx was closed and the real Enhancements app was opened for its
first manual run. Fresh-boot launch, standby, uninstall/reinstall and Plx client
reuse remain to be qualified.

The first real manual run completed successfully, confirmed by the owner. Receipt
`665da9292333419787f495d1a0cd3dc2` entered countdown at uptime 5857.21, applying at
5887.31 and complete at 5901.61. DTS and Rakuten returned `already_active`; Privacy
and USB returned `active`. The persistent operation guard was null afterward.
The USB route used its renamed `eth0` interface, while its restoration journal
retained the original interface identities. This proves real dispatch and both
previously inactive operations; fresh DTS activation inside the kit remains a
separate boot test.

The first full boot did **not** show the prompt. At uptime 60.77 the installer log
showed the daemon refusing `unsafe bridge executable`, before creating any boot
attempt. Readback found the packaged bridge and DTS marker root-owned with mode
`0777`; the protected bridge remained `0555`, and both bridge hashes were still
`61d446b2727097d388190b232c4568d2c951f3cabba306b3486915acb2bdd0c1`.
Privacy's controller had started but no feature worker had run; USB had its original
`eth1` name. The bridge authentication refusal was correct.

Startup now verifies these two fixed packaged files and replaces changed modes
with fresh protected inodes using the known payloads. It does not merely chmod
an inode that an app could already have open for writing. A regression test keeps
an old write descriptor open and proves its writes cannot alter the replacement.
The daemon also rechecks its leased executable's mode and modification metadata
on requests. The corrected full-boot result follows below.

## Corrected fresh boot and remaining foreground handoff

Commit `86a93d69` passed `make check`. Before replacement, the installed companion's
guarded uninstall restored the original startup SHA256 above and Rakuten's saved
autostart preference, while archiving its configuration and receipts. Reinstallation
used companion SHA256
`707703a0c176934d99becc83d4d82bb0c8b487ccbc2922f705e67c5c9d669965`.
The owner then authorised the real automatic boot test.

On the second full boot, the protected bridge was recreated with mode `0555` and
the coordinator started successfully. Receipt `0fd4fa1496d8417bb5db217277a1fccc`
claimed the boot at uptime 36.59. Countdown was observed at 39.60 and 48.54;
dispatch was observed at 68.87. DTS completed at 112.54, Privacy at 118.56,
Rakuten at 119.06, and USB at 124.33. All four rows ended `active` and the
operation guard cleared. This qualifies automatic boot dispatch with fresh DTS
activation, rather than only the previous manual run's `already_active` case.
The owner missed the cancellation window, so real fresh-boot Back cancellation
remains unqualified.

The owner saw Plx in the foreground afterward. The DTS worker deliberately opens
Plx to create its jail when necessary, and reopens it after preparing and checking
the audio views. Those normal launches displace the Enhancements progress app.
The app stops polling while hidden, so this run does **not** qualify continuous
visible progress or automatic closing of the progress app.

A bounded, playback-free foreground experiment established the limitation of
SAM preload on this client. The CX's installed
`/etc/palm/schemas/sam/applicationManager.launch.schema` accepts `preload` strings
`full`, `semi-full`, `partial`, `minimal`, and `criu`. An initial unsupported value
was rejected with `invalid parameters`; it launched nothing. With `preload: full`,
SAM returned success, but `getForegroundAppInfo` changed from the Enhancements
app to Plx after its normal window opened. Thus preload alone is not the fix.
The schema also lists `launchHidden`; the harvested SAM binary contains no matching
string, so its presence in the schema is not evidence of working native support.

The inspected SAM SHA256 is
`269ddb213a903a6d3c71d3503fa2230ae77729546be2500516cd32c15bb1e1fd`.
Its launch-item factory parses preload and the native lifecycle code passes it
to the executable. Plx's current boot shim does not implement a preload entry.
The next implementation should provide a bounded, explicit preparation entry
that creates no window, performs no playback or account access, and lets the DTS
worker qualify the jail without foreground launches. It must detect unsupported
client versions before activation and preserve the normal in-Plx activation flow.
Do not compensate by repeatedly foregrounding the progress app: that would also
override deliberate user dismissal or app switching. The DTS initial-silence issue
remains separately deferred.

The local implementation now includes that explicit windowless entry. SAM launch
parameters select `plxAudioPreparationV1: true`; the native boot shim recognises it
before SDL, Plex, media or normal-log initialisation, waits for at most 120 seconds,
and exits. The DTS worker's new fixed `activateQuietly` method uses this entry and
closes it after verifying the prepared views. Its preflight requires the compiled
protocol marker and refuses an already-running ordinary Plx session. Cleanup checks
both its captured PIDs and their preparation parameters before closing anything.
Normal in-Plx `activate` retains its foreground reopen behavior.

Status advertises the supported preparation protocol. The standalone transport
refuses inactive old workers/clients before dispatch, and only maps activation to
`activateQuietly`; there is no foreground fallback. Already-active DTS requires
no preparation. Regression tests first failed against the old worker and now cover
quiet ordering, cleanup, version refusal and fixed launch parameters. The subsequent
gates and device qualification are recorded below.

The first debug package (`7231bfc9d924614c0947f426b1ec68d3ec8ffedbf883b878746cefc39626902d`)
passed `make check`, the shipping feature check, ARM link and package checks. Its
app-only device trial revealed a native lifecycle v2 envelope: SAM puts the
requested `params` object under argv JSON **`parameters`**, alongside
`interfaceVersion: 2`. The initial parser expected `params`, so it fell through
to normal Plx startup. No DTS operation ran. The captured argument is now a failing
regression fixture, followed by the parser/cleanup correction. Quiet launch also
requires its actual running processes to match preparation mode before proceeding.

## Windowless preparation and full boot qualification

The correction in `c3b2fa3f` passed `make check` on a clean committed tree,
`cargo +nightly check --lib --no-default-features` with incremental compilation off,
the ARM build, and actual IPK checks (eight linked ELF files and eight pinned private
activator ELF files). The C/Rust entry uses a fixed `const char *`/`c_int` ABI and
adds no firmware-library binding. The loader matrix matches the saved installed
binary: webOS 3.4.0 through 11.2.0 pass; the existing older 1.x/2.x missing-symbol
results are unchanged. This is loader evidence, not playback qualification.

Installed private debug IPK SHA256:
`98f1eb3509b3e6a035a48120e00ac920804941ff9331409e3660084fb613765a`.
The app-only trial created a real Plx jail and a process with the v2 preparation
parameters. After four seconds, SAM still reported `nz.jhm.tvenhancements` in the
foreground, Plx's normal event-log hash was unchanged, and the worker successfully
closed its preparation process. No activation or playback ran in this trial.

The companion was upgraded via guarded uninstall/reinstall, retaining its old
configuration, receipts and startup backup in an archive. The new companion SHA256
is `6f9c5987c3f020fe4282a55bc3deae3688dfa6448aa293bd65cfa0697a5f1d18`.
The windowless process supplied the same Plx identity during installation; it
closed afterward. Automatic application of all four features was restored through
the authenticated bridge. The existing completed receipt survived the upgrade.

A full reboot then produced boot nonce `c584cd6510f446fda3912c3dfaac88b8` and run
`c17161c97a9247779a339b6305fb107e`. Eighteen read-only samples covered uptime 69.79
through 132.11. Every applying sample reported Enhancements in the foreground,
including fresh DTS preparation. At uptime 119.44 all four rows were `active`, the
operation guard was null, and Enhancements was still foreground. At 122.67 the
foreground was `com.webos.app.hdmi1`, consistent with the UI's success auto-close.
No key or app-switch command was sent during that run. Owner confirmation of the
visible progress is requested separately; real fresh-boot Back cancellation remains
untested because the prior cancellation window was missed.

Finally, an idle coordinator restart changed its PID while preserving the exact
boot receipt bytes, selected configuration, terminal phase and active rows. It
did not create another attempt; the operation guard remained null. The first
over-strict comparison also compared `remaining`: completed live snapshots report
zero, whereas a reconstructed terminal snapshot reports the unused default 30.
The completed UI does not display a countdown. The durable-receipt check excludes
that transient presentation field; no production behavior was changed for the test.

Remaining acceptance work includes real boot cancellation, standby/no-repeat,
Plx's shared-service client and final UI polish. Initial DTS silence remains
outside this startup-kit work at the owner's request.


## Plx shared-service integration (local development)

Plx now has an Enhancements → Startup kit page for the coordinator's saved
selection, automatic-boot preference and last-run receipt. The root coordinator
merges one preference per request, preserving concurrent changes from the other
interface. The Rakuten page no longer exposes its independent autostart policy; boot
choices live in the shared Startup kit page.

The native transport uses the existing LS2 application-identity call and fixed
endpoints. Apply selected creates a waiting run, launches the standalone UI and
closes Plx; only the visible standalone app starts the 30-second countdown.
Opening existing progress does not create a new run. Playback blocks both
handoffs. A failed handoff attempts cancellation of the known pre-dispatch run;
an uncertain mutation is never retried automatically.

The bridge allowlist adds the exact debug Plx identity and rejects prefix/suffix
impostors. No new firmware ABI is bound. This local integration still requires
committed-tree gates, simulator inspection and real jailed-client qualification
before deployment is considered verified.

### Integration checkpoint: 74e8a913

The integration is committed on `cx-audio-robustness` in `7e77d57b`, followed by
`74e8a913` for the route-word registration, status-first opening focus and copy.
No integration artifacts have been installed on the TV yet.

Focused checks passed for coordinator edits (31), runtime/workers (31), standalone
packaging/UI policy (10), the typed native protocol/handoff (6), startup screen
state/text fit (3), and the manifest/heartbeat alphabet (5). The opening-row test
first failed with RowKey(0) and then passed with Verify status at RowKey(7).
All three shipped languages pass the real form builder's text-fit checks.

The full `make check` on `7e77d57b` passed its Python branch and all layer crates,
but the application crate failed: two missing startup-kit alphabet entries and
one incompatible committed replay shape. `74e8a913` fixes the alphabet failures;
its focused alphabet test passes. The replay fixtures have NOT been altered or
accepted. They still carry state shape `9714998681938010607`; the new shape is
`3081095496573276062`. Regenerate the three synthetic anchors with the repository
recording tools and prove Targets/Resolve before rerunning the full gate.

The shipping-feature check on `74e8a913` passed with incremental compilation off.
Its private debug IPK built and passed actual-archive verification (eight linked
ELF files and eight hash-pinned activator ELF files). SHA256:
`d7c5dd006488b58cba227c90026231247fbfeb9a7bab2d65f5ea13daba3bf069`.
The firmware matrix is unchanged: 15 DT_NEEDED and 350 undefined dynamic symbols;
3.4.0 through 11.2.0 pass, with the existing older 1.x/2.x failures unchanged.
Manual ABI review found no new firmware binding: the client uses the existing
LS2 application-identity call, and the bridge change adds only an exact caller ID.

The standalone IPK SHA256 is
`d8c79a3355524d780cb032518dc255800860d7745622e55ebf3990a24b4044dc`;
the companion bundle SHA256 is
`9f31cfd57f2c61fec0d53970121c7dabe2781342fc5622ef170cef61e81c3d69`.
These remain local under `/tmp/plx-startup-package`. Upgrade the installed bridge
and its protected reference through guarded companion uninstall/reinstall; do not
replace a leased executable in isolation. Preserve the existing automatic choice,
selection and completed receipt, and use windowless preparation for the installer
UID check.

Local visual inspection used the built-in synthetic PMS and a 1920×1080 canvas.
The host correctly reports the unavailable TV service and disables feature edits.
The final capture places Verify status first and uses startup-specific copy.
Two host-environment problems were measured: SDL3's Cocoa buffer swap waits on a
condition indefinitely with vsync, and unoptimized PNG encoding exceeds the debug
watchdog's two-second limit. A stack sample identifies `Cocoa_GL_SwapWindow`; the
macOS crash report identifies PNG filtering/encoding. The existing `novsync` and
`guard=log` development switches allow this layout-only capture. They are not
performance evidence and were not applied on the TV.

Fresh controlled recording still hangs at the first swap: controlled bootstrap
ignores `novsync`. Both the normal recording attempt and the documented
`SDL_MAC_OPENGL_ASYNC_DISPATCH=1` environment experiment failed to reach Home.
Both processes ended; no recording was imported. Resolve this host recording
issue without rewriting recorded hashes or skipping the replay gate.

Useful local evidence: `/tmp/plx-startup-check.log`,
`/tmp/plx-startup-shipping.log`, `/tmp/plx-startup-arm.log`,
`/tmp/plx-startup-fwcompat.log`, `/tmp/plx-startup-focus-regression.log`,
`/tmp/plx-startup-focus-fixed.log`, `/tmp/plx-startup-words.log`,
`/tmp/plx-startup-kit.png`, `/tmp/plx-startup-sim-sample.txt`, and
`/tmp/plx-startup-record{,-async}.log`. The capture script is
`/tmp/plx-startup-capture.py`. No TV lock is held and no verification process
is intentionally left running.

### Recording follow-up

The measured Cocoa swap hang is resolved for controlled macOS recording by using
the existing host software frame budget at 60 Hz and swap interval zero. WSLg
retains its existing policy; replay/dumps remain unpaced and TV timing is unchanged.
The policy regression test passes. All three synthetic anchors were freshly
recorded, checked and imported with `plxnative-rec rerecord`; all six Targets/Resolve
replays report SAME with zero differences (201/512/338 frames). No recorded hashes
were patched. The full committed-tree gate remains the next check.

### Integrated package and cancellation qualification: 8d602869

The clean committed tree passed `make check`, the shipping-feature check, and all
six renderer-backed replay cases. The application result includes:

```
test result: ok. 678 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 10.88s
```

All layer suites also passed. The ARM debug package passed actual-IPK verification
(eight linked ELF files and eight hash-pinned activator files), with SHA256
`2e04fc4a510969bdc3ff240a15301f8532bddb9300ec7ba7ed04da4b04bd0499`.
The firmware compatibility matrix remains unchanged. Host-only recording timing
was the only runtime change after the previous compatibility review.

That Plx package, standalone IPK `d8c79a3355524d780cb032518dc255800860d7745622e55ebf3990a24b4044dc`
and companion `9f31cfd57f2c61fec0d53970121c7dabe2781342fc5622ef170cef61e81c3d69`
are installed. The previous companion was archived by its guarded uninstall.
The first reinstall correctly refused USB `recovery_required`: the saved adapter
identity had interface index 8, while the current adapter at the same sysfs path
had index 14. The cause of that re-enumeration was not determined. No receipt or
identity check was bypassed. A full reboot cleared the temporary rename state,
and the unmodified installer then passed. Saved automatic startup and all four
feature choices were restored through the serialized coordinator.

The fresh boot with the integrated companion created run
`acef409de65a48d892eaef0b128d0a5d`. Enhancements was foreground with 30 seconds
remaining at uptime 40.97. At uptime 45.67, with 25 seconds remaining and the
foreground identity rechecked, the firmware's `networkinput/sendSpecialKey` method
sent Back. At uptime 50.94 the receipt was `skipped`, reason `skip`, every feature
row remained `pending`, and HDMI was foreground. This tests the real web-app Back
handler, not a direct coordinator cancellation request.

A standby/wake cycle retained boot nonce `bc70f4bb2fac4ede81f77fe1bc728d2e` and the
identical skipped attempt. No second countdown appeared. Wake-on-LAN took 118
seconds; this is the observed wake delay, not a diagnosed networking cause.

The native Plx client is installed but its actual jailed caller identity and
handoff remain unqualified. The guest-session driver refused because this checkout
has no `tests/manifest.local.json`; it did not fall through to the owner account.
A read-only guest-profile lookup awaits authorization. Standalone UI checks can
continue independently. DTS initial silence remains deferred; UI polish remains
separate from these functional checks.

Local evidence: `/tmp/plx-startup-check-final.log`,
`/tmp/plx-startup-shipping-final.log`, `/tmp/plx-startup-replays-committed.log`,
`/tmp/plx-startup-arm-postgate.log`, `/tmp/plx-startup-fwcompat-final.log`,
`/tmp/plx-startup-boot-cancel.log` and `/tmp/plx-startup-standby.log`.

A final manual run, started through the root coordinator API and acknowledged by
the visible standalone app, completed all four fresh operations. Run
`7267fdfad92943d99739687699458b93` ended `complete`, all four rows `active`, guard
`null`; the UI closed automatically and HDMI was foreground. Automatic startup
remains enabled with all four features selected. No Plex playback was started.
The final evidence is `/tmp/plx-startup-final-apply.log` and its observations JSON.

An attempted UP/Enter navigation test did not reach Preferences as expected: the
app closed before the first preference edit. Readback proved the configuration
unchanged. This does not qualify the new on-TV preference toggle path, and the
cause of the navigation discrepancy was not determined. The generic TV capture
endpoint is absent on this CX, so no new panel screenshot was obtained. Do not
mistake the earlier simulator capture for a capture of the television.

Resume with the standalone app installed and the TV on HDMI, enhancements active.
No TV lease or verification process is intentionally left running. Next: resolve
the guest test identity with authorization, qualify Plx's real status/preferences
and Apply handoff, then finish the requested UI polish. No push was requested.

### Standalone preference controls qualified

The failed keyboard-path navigation test above was repeated successfully through
this firmware's remote-control input path. Read-only inspection of
`/usr/sbin/network-input-service` (SHA256
`de54b17306d3f58bbee8fe768be02e9f9a7dc7bbc002fc2847e5b8b44db07351`)
shows `Service::handle_sendSpecialKey` at ELF address `0x17128` reading `rcu` as a
string and comparing it with `"true"`. That branch selects
`UInputWriter::getNetworkRcuInputWriter`; the default selects the keyboard writer.
The handler then reads `key` and calls `sendSpecialKey` on the selected writer.
The test payload was therefore `{"key":"UP","rcu":"true"}` (and correspondingly
DOWN, ENTER and BACK), not a JSON boolean or an inferred numeric key code.

With the standalone app foreground on its completed page, remote UP → ENTER
opened Preferences. Automatic startup was toggled Off and On, and readback through
the coordinator confirmed each change. Four DOWN presses selected USB Ethernet;
its saved choice was removed and restored, while Automatic and the other three
choices stayed unchanged. Back closed the app. Final readback showed the original
all-selected/automatic configuration, the same completed run, and HDMI foreground.
No enhancement was reapplied and no app code was changed to make this test pass.
This qualifies the standalone web UI's `set_preference` calls through the real
bridge, not the native Plx caller.

Local evidence includes `/tmp/plx-input-special-raw.txt`,
`/tmp/plx-input-special-asm.txt`, `/tmp/plx-startup-preferences-rcu.py`, and the
successful device-tool output. The firmware copy stays outside the repository.
The TV lock was released after the test.

The remaining native-client check can also be user-driven: the owner opens Plx's
Startup kit page and verifies its status, while the agent observes only diagnostic
state. This avoids the external guest-token lookup and avoids automated navigation
on a household Plex identity. Await that observation before claiming the native
caller/handoff is qualified. UI polish remains afterward.

### Standalone presentation polish (local only)

The standalone preferences page now uses the heading "Startup choices" instead of
repeating the app name. Automatic startup is labelled "Apply after a full restart"
and visually separated from the feature selection. Preference values and progress
statuses have reserved spacing; action spacing uses margins consistently with the
CX runtime. The countdown explicitly says "Press Back to skip."

Completed and skipped messages describe the recorded run rather than claiming
current enhancement state or preventing a later manual run. No RPC, countdown,
worker, cancellation, or preference-save behavior changed.

Local Chromium renders of preferences, countdown, applying, complete, skipped,
failed and restart-required states were inspected at 1920×1080. Evidence is in
`/tmp/plx-startup-polish-*.png`; these are synthetic states using the production
HTML/CSS/JavaScript, not television captures. This polish is not deployed. Final
panel appearance and the native Plx caller/handoff still need device qualification.

On clean commit `7dc694a6`, `python3 ci/test_enhancements_app.py` passed all 10
tests, including UI policy and deterministic package checks. The local candidate
is `/tmp/plx-startup-polished-package/nz.jhm.tvenhancements_0.1.0_arm.ipk`, SHA256
`85c3bb69fdd27501b742c4124be8a731aa68e6eec7299a1c6aa2bc1b540df944`.
It reuses the bridge extracted from the hash-verified installed package; the
companion archive is byte-identical to the tested installed companion
`9f31cfd57f2c61fec0d53970121c7dabe2781342fc5622ef170cef61e81c3d69`.
An older loose bridge binary was detected by the initial archive comparison and
replaced before finalizing the candidate. Nothing was installed on the TV.

### Native client failure reproduced with a synthetic guest

The remaining native test no longer requires a real Plex guest token. The existing
`tv-session.sh up --guest --mock` path was used with `settings=startup-kit` and the
existing `pms-origin` fixture override. A temporary, token-free local config let
the driver validate the mock identity; it was removed when the mock stopped.
The installed executable matches the earlier verified IPK (MD5
`7c9fdff8ec275c830c734384ed9ba866`). The local unstripped executable has a different
hash, so it was preserved and restored around the driver's comparison; no deploy
was performed. The native log confirms the debug install, injected test identity,
synthetic PMS version and `overlay=startup_kit` before any key was sent.

The actual native page reports "Startup kit unavailable. Check its installation."
Its controls remain unverified; DOWN/OK did not edit the coordinator configuration.
The coordinator still has automatic startup and all four choices enabled, with
the same completed run. This is a reproduced integration failure, not merely a
pending user observation. The app's own capture is
`/tmp/plx-startup-native-status.jpg`; identity and route evidence is in
`/tmp/plx-startup-native-failure.log`. The failure now needs the native bus setup
stage/code, which the integration previously discarded; targeted failure logging
was added without changing RPC or retry behavior.

The synthetic session was closed, its triggers cleared, and the TV lock released.
The panel was restored after the test; the temporary mute request was undone with
an accepted `setMuted(false)` reply. This CX's `getVolume` response lacks a mute
field, so the generic driver's "muted=unknown" is not evidence of mute state.
No playback or enhancement application was started. Next: build and inspect the
native failure diagnostic, fix the evidenced cause, then repeat status, preference
and handoff checks. The standalone UI polish remains undeployed.

### Native integration cause identified

Clean commit `4830ad94` passed `make check` and the shipping-feature check. One
exact suite result was:

```
test result: ok. 678 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 11.32s
```

The ARM IPK passed its eight linked-ELF and eight private-activator checks. Only the
diagnostic Plx executable was deployed atomically after checking the old hash and
confirming it was not running. Its MD5 is `0ffbd4ccec492817ac2d91ecca1b2270`; the
previous executable is preserved on the TV at `/tmp/startup-native-before-4830ad94`.
No bridge or companion was replaced. The diagnostic added no firmware calls or
ABI changes; the manual compatibility review found only existing-error logging.

The repeated synthetic-guest test produced the actual failure:

```
startup-kit: bus failed stage=call code=Some(-1031) (code -1031: LSCallFromApplication with application ID com.beb.plxnative.debug but not privileged)
```

Evidence: `/tmp/plx-startup-bus-device.log`, `/tmp/plx-startup-bus-check.log`,
`/tmp/plx-startup-bus-shipping.log`, `/tmp/plx-startup-bus-arm.log`.
The native registration succeeds; application-ID attachment is rejected before
the RPC reaches the bridge. The standalone web app's successful calls do not
qualify this native path. No user account lookup is needed for further tests.

Read-only inspection confirms the generated native role is `regular`. It allows
the app ID and the anonymous name, with no separate enhancement-client name.
The library copied for local analysis is `/usr/lib/libluna-service2.so.3.21.2`,
SHA256 `e083e504c50d47f6cd0e45d27d8c77e16dd5c80c79f666547d7b053dc25fc365`.
It exports `LSMessageGetSender` and `LSMessageGetSenderServiceName`, but no public
sender-PID or sender-executable getter. Private transport credential getters exist;
their presence alone is not authority to bind them or assume an object layout.
The local copy is `/tmp/plx-startup-ls2/bin/libluna-service2.so.3.21.2`.

Next: establish a normal native call path with authenticated sender identity. Do
not solve this by making Plx generally privileged, accepting a caller-supplied app
ID, or allowing arbitrary anonymous callers. A narrowly named client role would
need verified provisioning and guarded rollback; private credential access would
need actual firmware ABI evidence. Neither approach has been implemented yet.
After the diagnostic run, the synthetic session was closed, triggers cleared,
panel restored and lock released. Its local mock stopped and temporary config was
removed. All enhancement choices and the prior completed receipt are unchanged.

### Narrow native client implementation

The candidate now registers `com.beb.plxnative.debug.enhancements` using the
existing `LSRegister` ABI and sends ordinary `LSCallOneReply` requests. Calls are
serialized while that fixed name is registered. It neither attaches an app ID nor
changes Plx to a privileged role. The bridge accepts the exact hub-authenticated
sender service name (with no attached application ID); the standalone WAM identity
path remains separate. The new public bridge getter `LSMessageGetSenderServiceName`
is exported at `0x13e70` in the pinned CX library and delegates to transport sender
metadata. Its signature matches the NDK's public header; no private offsets are
used in the implementation.

Read-only firmware evidence: `/usr/sbin/ls-control scan-services` subscribes to
`configScanComplete`, signals the hub to reload, then waits for completion. The
candidate installer bounds this command and checks its completion output. It
backs up the native app's private/public role JSON and client permissions before
adding the exact client name. The role stays regular, with outbound destinations
limited to the enhancement service and application manager. The client receives
the existing public group and the generated enhancement-service group.

Host regression cases first failed before the policy existed, then passed with
exact rollback, later-edit preservation, foreign/privileged-role rejection,
duplicate-key and symlink rejection, interrupted writes, and reload-failure
recovery. Installer integration also covers failure after role application and
uninstall after rejected preparation. This implementation is not yet deployed or
device-qualified; the TV still has the diagnostic binary and previous companion.

### Named native client qualified on the CX

Implementation `927047b5` passed `make check`, the shipping-feature cargo check,
and the ARM debug IPK build on the committed tree. One exact suite result was:

```
test result: ok. 678 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 10.53s
```

All other suites passed too. Actual-IPK verification checked eight linked ELF
files and eight hash-pinned activator files. Native firmware compatibility stayed
at the established 3.4 floor; the bridge passed all fourteen checked firmware
sets. The new bridge getter received a manual ABI/compatibility review against
the CX library and public header. Evidence: `/tmp/plx-startup-named-check.log`,
`/tmp/plx-startup-named-shipping.log`, `/tmp/plx-startup-named-arm.log`, and the
`/tmp/plx-startup-named-*-fwcompat.log` reports.

Installed artifacts from that implementation:

- Native IPK: `e5af318a34cb333d3ea60362995734b3d1203ab9a06f67eebe715b3899f2510e`.
  The debug executable deployed directly from its matching build has MD5
  `8c9228cbea060e47a33eeee7143dd624`; the previous executable is retained on the TV.
- Standalone IPK: `19bbb9ebd63cd02f215115d667322eba3a8759250894b0ca385c1fd46df9cee5`.
- Companion archive: `3c3d0bf0c6d94ec3a01e95403cad7f245ff9b6c60876209b7216c013911292e7`.

The first upgrade encountered USB `recovery_required` after the old companion's
successful guarded uninstall. No recovery check was bypassed. A full reboot
cleared the temporary state; the USB controller reported `ready`, and the normal
new installer succeeded. The standalone package and all recovery archives were
preserved. A future upgrade driver should check worker admission before removing
the old companion, as the later rollback qualification did.

The running native process continued to report invalid registration permissions
after the role rescan. Closing and reopening Plx resolved it: the actual CX UI
showed known saved choices and enabled controls. The test used only the synthetic
PMS guest (`1.41.0.0000-synthetic`), with no real account or playback writes.
Native Automatic off/on and USB selection off/on were confirmed from coordinator
readback, restoring automatic startup with all four features selected.

Native Apply opened the standalone app at 28 seconds remaining and closed Plx.
The first injected Back used `rcu:"true"`; the bus accepted the request, but the
countdown did not cancel. That attempt (`1fad1a107b8444b0aba05849dd80a316`)
completed real DTS, privacy and USB activation, with Rakuten already active,
and cleared the restart-required flag. The next native handoff used the keyboard
Back path (`rcu:"false"`): attempt `5eeb31fed3c8414798312b188c1f08e9` changed
from countdown at 28 seconds to `skipped`, reason `skip`, at 26 seconds. Every row
remained pending and foreground returned to HDMI. Do not equate an accepted
network-input reply with a key delivered to the web app. The earlier successful
RCU preference tests remain historical evidence, not proof for this failed injection.

A separate guarded uninstall of the new companion restored all three native permission
files and the SSH startup file byte for byte. Reinstall recreated the narrow
permissions, restored the saved choices, and preserved both boot and completed
attempt receipts byte for byte without dispatching another run. The independent
Rakuten preference and the operation guard passed the normal installer checks.
The uninstall archive and original permissions were retained on the TV.

Evidence: `/tmp/plx-startup-named-status.jpg` (opened and inspected),
`/tmp/plx-startup-named-handoff.json`, `/tmp/plx-startup-named-handoff-back.json`,
`/tmp/plx-startup-named-apply.json`, and the assertions in
`/tmp/plx-startup-role-rollback.py`. The documentation follow-up changes prose
only; the installed implementation and package hashes above identify the tested
runtime artifacts. Initial DTS silence remains deferred at the owner's request.

The final full reboot produced boot nonce `20af57b45c36456b934b663a95e08a6a`
and automatic run `05ba91935b05488ab13ecc3254e04f19`. At uptime 44.98 seconds,
Enhancements was foreground with 29 seconds remaining and every row pending.
At uptime 74.34, DTS was applying with the same app foreground. By uptime 129.48,
all four rows were active, `restart_required` was false and HDMI was foreground.
Every observation also validated all three native permission files against the
protected expected bytes. Automatic startup and all four selections survived.
Evidence: `/tmp/plx-startup-named-final-boot.json`.

A fresh synthetic native process after that boot displayed **Last run: Completed**,
Automatic On and all four choices On. Its captured UI was inspected and its log
contained the synthetic identity without startup-kit bus errors. This qualifies
the persistent named client, not just the pre-reboot process. The small standalone
copy/layout polish is included in the deployed IPK; a cosmetic review on the panel
can remain a separate follow-up. Initial DTS silence is not solved by this work.

Native **Open startup kit** also opened the historical completed run without
changing its ID or starting a new attempt. The terminal window was explicitly
closed through application manager during cleanup; an accepted injected Back
reply alone was not counted as proof of closing it. Synthetic triggers and the
local fixture/config were removed, the panel was Active, HDMI was foreground,
and the TV lease was released. The prose-only follow-up passed the 24 installer
and 15 transport tests; transport socket tests required the normal local-socket
permission outside the sandbox. No runtime code changed after device qualification.

### Twenty-second countdown and button focus

At the owner's request, the coordinator countdown is now 20 seconds. The progress
bar takes its maximum from the coordinator's `seconds` field. Plx accepts the
current 20-second and previous 30-second snapshots during staged upgrades or
rollback, while refusing a remaining value above the reported duration. Its
settings copy describes the new duration. Earlier 30-second observations above
remain evidence for the version tested at that time.

Standalone buttons retain one rounded fill as the focus cue. The additional CSS
outline is removed for both `:focus` and `:focus-visible`; the former is necessary
on the older CX browser. The before capture showed the doubled highlight, and the
updated 1920×1080 fixture was opened and inspected. Coordinator timing and native
snapshot compatibility regressions were observed failing before the changes and
passing after them. Back at the new deadline still prevents worker dispatch.

The owner also reported the FPS counter returning in the debug build. Its draw
path was unconditional whenever `devtools` was enabled. It now requires the
explicit `fps-counter` diagnostic trigger, so ordinary debug launches and captures
have no counter. The trigger is classified as diagnostic and does not suppress
the profile picker. Frame-rate logging is unchanged. The captured before image
is `/tmp/plx-startup-fps-before.jpg`; device after-capture follows the new build.

The owner confirmed the revised buttons look clean on the actual TV. The
20-second native handoff completed as run `41593c82ee8245aea5261c6b9d4c9a4a`,
retaining all four selections and returning to HDMI. The owner then requested a
smooth countdown bar. It now uses display-only animation-frame interpolation
between whole-second service updates; repeated snapshots do not restart it.
Visibility loss, closing, failures and terminal phases stop the animation.
Reaching zero in the drawing model never dispatches a worker or changes phase.

The owner requested the displayed feature name **USB Ethernet Remap (eth0)**.
Both the standalone choices/progress label and native enhancement title use it.
Stored worker identities and historical receipt labels are unchanged, preserving
receipt compatibility. A real TV capture of the debug build confirmed that the
unarmed FPS overlay is absent (`/tmp/plx-startup-fps-after.jpg`).
