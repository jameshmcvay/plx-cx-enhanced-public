# TV Enhancements

This project lives in the Plx Native repository alongside its existing enhancement
workers. The standalone TV app and Plx use one coordinator for saved startup
choices and progress. It does not need a separate repository.
The companion now targets the normal release app, `com.beb.plxnative`.
See [the private release migration](../../docs/cx-private-release.md) when moving
an existing developer installation; historical device checks below used the
debug identity.

The current implementation contains a browser interaction prototype, shared
coordinator policy with durable storage, asynchronous worker hosting and fixed
device transports/adapters. The DTS adapter completed a real CX activation and
fresh readiness check; the owner reports DTS indication with initial silence,
whose investigation is deferred. The standalone app, native bridge and
root daemon are implemented and packaged separately. The persistent companion
is installed on the CX. A fresh boot automatically completed all four real
enhancements, including fresh DTS activation. The corrected windowless preparation
entry kept Enhancements in the foreground during a full boot run, followed by
return to HDMI after completion. Fresh-boot Back cancellation also passed: the real input service delivered Back,
the standalone app closed, and all workers remained pending. Standby/wake preserved the same skipped attempt and did not show another countdown. Plx's named native client is qualified on the CX:
status, saved Automatic and feature choices, handoff, real application and Back cancellation passed. The standalone Automatic and feature-choice toggles
have been verified through the real bridge using the CX remote-control input path.
See the recorded
[boot and foreground findings](../../docs/cx-enhancements-prompt.md#corrected-fresh-boot-and-remaining-foreground-handoff).
The browser preview still uses its original 15-second dry run and fixed selection;
completing it returns `would_apply`. The coordinator uses the agreed 20 seconds.
The standalone UI gives its initial read-only connection a bounded startup grace
period. A timeout or temporary refusal retries status while the screen remains
visible; closing or hiding it stops those retries. Once connected, lost replies
still stop the UI, and activation or preference commands are never replayed.

Run on the development computer:

```sh
python3 tools/tv-enhancements/preview.py
```

Open <http://127.0.0.1:8766>. Select **Start preview** to simulate a fresh boot.
Arrow keys move focus, Enter selects, and Escape skips. The initial focus is
**Skip this boot**. **Preview another boot** explicitly creates a new attempt.
Closing or hiding the page loses its visibility lease; it cannot later resume
and apply an expired countdown. The preview uses Plx theme colours and type-size
roles but is not a rendering of LG's native dialogue.

## Plx controls

Enhancements → Startup kit reads the coordinator's saved choices and last-run
receipt. Toggles are unavailable until status is known; changing a choice never
activates it immediately. Each interface sends a single preference edit, merged
by the coordinator, so a stale page cannot overwrite other choices.

Apply selected starts a new waiting attempt, opens the standalone app and closes
Plx. Only the standalone app's visible acknowledgement starts the countdown.
Open startup kit shows the current attempt or recovery controls without creating
another attempt. Both handoffs are refused during playback. Lost replies are
reported as uncertain and never trigger an automatic retry. A failed launch or
close attempts to cancel only the known waiting/countdown run.

The manual Rakuten page no longer exposes a second automatic-start toggle;
startup choices live under Enhancements → Startup kit. Manual enhancement controls remain separate from
saved startup choices. The last-run receipt is historical, not a fresh inspection
of manually changed feature state.

## Separation of responsibilities

- `coordinator.py`: shared 20-second policy, saved selection, ordered work dispatch,
  one boot attempt, progress rows and persistent suspension after an interrupted
  operation. It injects device work; it does not execute enhancement commands.
- `store.py`: atomic, owner-checked persistent configuration/operation guard and
  volatile boot identity/attempt receipt. The production daemon must hold a single
  instance lock and serialize all policy calls. The store itself is not a lock.
- `ci/test_enhancements_coordinator.py`: fault-injected policy and storage tests,
  included in `make check`; no device access.
- `runtime.py`: fixed RPC method dispatch and one asynchronous worker. The owning
  server thread alone changes receipts; status stays available while work runs.
  An exception or late result cannot erase an uncertain-operation guard.
  Production boot presentation launches the fixed app asynchronously once per
  durable boot claim. Launch success never substitutes for visible display;
  failed presentation skips the attempt without retrying or activating features.
- `daemon.py`: root Unix-socket host, singleton lock, bounded requests and
  executable-inode authentication. Its `--rehearsal` mode uses separate volatile
  receipts and simulated workers; it cannot invoke enhancement operations.
- `bridge.c`: unprivileged LS2 bridge for the standalone app and the exact
  `com.beb.plxnative.enhancements` native service name, authenticated by the
  hub. Plx uses ordinary calls; the CX refuses privileged application-ID
  attachment from a native app. The daemon
  opens its root-owned installed executable, compares its bytes with the protected
  reference and holds that descriptor for executable-inode authentication. A
  pathname replacement cannot inherit trust, and no jail bind mount is needed.
  There is no generic exec API.
- `app/`: standalone web UI, concise preferences, visible 20-second countdown,
  remote navigation, visibility-loss cancellation and live progress rows. Only an
  observed successful run closes automatically; reopening old results does not.
- `package.py`: deterministic, explicit-file IPK and separate companion payload.
  Packaging alone does not install or start the root daemon or create boot hooks.
- `install.py`, `start.sh`: guarded companion installation and boot provisioning.
  The exact reviewed SSH script is backed up before adding a detached hook to
  its two success paths. Rakuten's independent boot preference is saved and
  disabled; its controller and USB's existing controller remain installed.
  Privacy is staged into its boot-local directory with the original watchdog.
  Installation starts controllers with automatic enhancement application off.
  CX boot changes developer-package file modes to `0777`. Startup verifies the
  bridge against its protected reference and the DTS marker against its fixed
  v2 value, then replaces those known files with protected fresh inodes. Existing
  writable descriptors cannot alter the replacements. Changed bytes or symlinks
  are refused; caller authentication continues to reject writable executables.
- `native_roles.py`: grants the fixed native client name to Plx's existing regular
  executable role. Its outbound destinations are only this service and the app
  launcher. Exact backups of the two generated role files and client permissions
  are kept in the protected companion directory; later edits are refused, and
  uninstall restores original bytes. The firmware's bounded `ls-control` rescan
  reloads permissions without restarting the bus. A Plx process already running
  before the role update must be closed and reopened; a fresh native process
  successfully authenticated on the CX. Guarded uninstall and reinstall restored
  exact original role bytes and preserved the completed attempt and saved choices.
- `workers.py`: typed adapters for the existing helper receipts, an injected idle
  admission check, and verification after activation. USB runs last under the
  coordinator's ordering. Rakuten waits for its observer without resending enable.
- `transport.py`: bounded authenticated Unix socket clients and a fixed DTS Luna
  client. It refuses the old DTS worker marker rather than falling back to it.
  The Luna client is a fresh process; it does not use `preexec_fn` in a worker
  thread or cancel a service worker when the caller loses its reply.
- `ci/test_enhancements_workers.py`, `ci/test_enhancements_transport.py`: injected
  worker failures, nonblocking progress and disposable local-socket protocol tests.
- `prompt.py`: transport-independent state machine. Countdown starts only after
  display acknowledgement. Cancellation, missing visibility, clock rollback and
  terminal results cannot restart an attempt. Callers serialize events and supply
  monotonic time. A heartbeat gap greater than two seconds skips the attempt.
- `preview.py`: Python 3 loopback-only development server with fixed assets,
  same-origin POST checks and an attempt ID that rejects stale page actions.
  Its HTTP interface is **not** a proposed privileged TV interface.
- `index.html`, `theme.css`, `preview.js`: browser interaction preview. Browser
  visibility is a prototype signal, not proof that an LG alert is on screen.
- `ci/test_enhancements_prompt.py`: policy and HTTP protocol tests; also included
  in `make check`.

Run the focused suites:

```sh
python3 ci/test_enhancements_prompt.py
python3 ci/test_enhancements_coordinator.py
python3 ci/test_enhancements_workers.py
python3 ci/test_enhancements_transport.py
python3 ci/test_enhancements_app.py
python3 ci/test_enhancements_install.py
```

Build the standalone artifacts locally:

```sh
sh tools/tv-enhancements/build-bridge.sh /tmp/enhancements-bridge
python3 tools/tv-enhancements/package.py --bridge /tmp/enhancements-bridge --output /tmp/enhancements-package
```

The package ID is `nz.jhm.tvenhancements`, separate from Plx. The root companion's
fixed runtime socket is `/tmp/plx-tv-enhancements/control.sock`. The installer must
provide protected storage, the verified bridge reference and recovery before production
use. Do not add `daemon.py` directly to startup scripts.

The companion installer passed host tests, live installation, guarded uninstall
and reinstall, and automatic dispatch after a fresh boot. Idle coordinator restart
preserved the completed receipt without another attempt. The cancellation and
standby checks are recorded in the linked device checkpoint. Native role provisioning,
exact-byte rollback and reinstall have also passed on the CX. After installing the app IPK, unpack
the companion into a root-owned staging directory on the CX and run
`python -B install.py install` there. The existing private Plx app must be open
once so the installer can preserve its direct privacy-client UID during migration.
Close and reopen Plx after initial role provisioning. This is a controller
installation; it does not enable the saved automatic switch.

To remove the companion, run
`python -B /var/lib/plx-tv-enhancements/install.py uninstall` on the CX. It refuses
pending operations and later edits to the SSH script, native role files or Rakuten startup choice.
It restores the exact saved startup script, native role files and Rakuten boot preference, stops
the coordinator, and archives its files/preferences/receipts under
`/var/lib/plx-tv-enhancements.removed-<id>`. Current temporary effects and the
boot-local privacy helper are retained until a full reboot. The separately
installed Plx, Enhancements app, USB controller and Rakuten controller are not
removed. A different companion version must be uninstalled before replacement;
same-version installation is idempotent. Failed installs retain their backup and
receipt for guarded uninstall, rather than deleting evidence or guessing at repair.

The standalone UI is independent of the Rust renderer; a browser capture checks
its layout, while the CX must establish web-app lifecycle and service permissions.
The older browser prototype below remains useful as a separate dry run.

## Native-dialogue research

The initial CX native-dialogue trial is recorded in
[the firmware findings](../../docs/cx-enhancements-prompt.md). Display and timeout
worked, but the inspected alert model had no in-place update path or adequate
visible-presentation acknowledgement. The implementation therefore uses the
standalone app, with explicit visibility reporting and live progress, instead of
recreating system alerts during a countdown.

Homebrew Channel's upstream startup script uses
[`com.webos.notification/createAlert`](https://github.com/webosbrew/webos-homebrew-channel/blob/main/services/startup.sh).
That remains precedent for a simple alert, not support for live progress on this CX.

## Integration and acceptance

The coordinator policy owns one attempt per fresh boot, a saved selection,
serialized dispatch, receipts and persistent suspension after an uncertain or
interrupted activation. Device preflights remain the workers' responsibility.
Service startup must remain independent of SSH.
Standby and UI relaunch must not start another attempt. Our CX reuses its reported
boot UUID, so UUID changes cannot define fresh boots.

Reuse the existing bounded feature operations. Qualify complete DTS activation
and deferred Plx namespace preparation before unattended activation; keep its
one-attempt boundary and audio-idle checks. Cancellation ends the countdown, not
an in-flight DSP operation. Apply USB recognition last. The persistent installer
now provisions Privacy's boot-local helper without applying its feature.
Plx is another client of the same coordinator; its named native transport and handoff are qualified on the CX. The existing feature
helpers remain authoritative; a UI checkmark requires their verified result.

Acceptance checklist (see the device findings for completed checks):

1. Package the standalone UI and authenticated, fixed-method service bridge.
2. Host the runtime in a guarded daemon, qualify its playback-idle admission and
   activation adapters, and qualify the local DTS coordinator on the CX, including
   Plx's audio namespace preparation. The transport probe is not activation proof.
3. Add guarded installation, upgrade and uninstall. Preserve SSH and migrate the
   existing Rakuten autostart policy so Skip really skips selected enhancements.
4. Verify the on-TV 20-second countdown, Back/Skip, foreground loss and live rows:
   pending, applying, active, or failed. Close automatically only after success.
5. Verify reboot, standby, service restart, interrupted activation and uninstall.
   Prove actual audio and network behavior; host tests cannot establish either.

Keep UI copy short: **TV Enhancements**, **Applying in 20s**, **Apply now**,
**Skip this boot**, **Applying**, **Ready**, **Restart required**. Selection
checkboxes are editable preferences; progress checkmarks report completed work.
