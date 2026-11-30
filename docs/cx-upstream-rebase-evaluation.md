# CX upstream migration evaluation — 2026-11-15

## Reading this review

The sections below are chronological checkpoints. A pending item in an older
checkpoint is superseded only by a later result for that item. The integration was
subsequently installed, tested by the owner, and backed up to the private remote.
The latest accepted executable source is `a9552fa3c`; see the final checkpoint below.
Hardware acceptance in inherited CX documents still belongs to the builds named
there. The local acceptance and later device checkpoints distinguish host checks,
source compatibility review and actual owner testing; none qualifies every path.

## Checkpoints and scope

Evaluation branch: `cx-upstream-rebase-eval`, created from `7ac94aae` on
`cx-media-versions`. The latter remains the installed, verified stable baseline.
Upstream fetched from `GLinnik21/plx-native` is `f74ea063`; the shared base is
`cd3f0646`. No upstream application changes have been applied to the working tree,
no rebase is in progress, and no TV commands were run for this evaluation.

The installed baseline's private IPK SHA-256 is
`ca5f97bd8838201145a60c8040a5a65f3602275ba75db08952e7d9b1148694e8`.
A local copy is retained as `/tmp/plx-stable-7ac94aae.ipk`; temporary storage is not
an archival backup. Preserve this artifact and the existing private rollback backups
before building or installing a replacement. Never publish its activator payload.

## Measured divergence

- 84 fork-side commits and 558 upstream-side commits since the shared base.
- 30 fork commits touch only documentation, research, or text files; this is a
  path-based classification, not a claim that all research is inert.
- 244 paths changed on our side, 2,007 upstream; 114 paths overlap.
- `git merge-tree --write-tree 7ac94aae f74ea063` reports 89 conflicted paths,
  including four modify/delete conflicts. This computes a trial integration tree
  without changing the index or working files. It is NOT a completed rebase, and
  its conflict count is not the number of conflicts an 84-commit replay would hit.
- The deleted/modified files are `appkit/src/player_hud.rs`,
  `media/src/ff_packet_framing_tests.rs`, `media/src/player/ffi_host.rs`, and
  `media/src/player/playurl.rs` (all under `rust-modules/`).

Counts describe paths and history, not semantic change size. Generated replay
recordings and moved code inflate textual diffs.

## Feature disposition

| Area | Evidence in current upstream | Proposed treatment |
|---|---|---|
| Startup companion, countdown, cancellation, worker recovery | Our coordinator, helpers and platform adapters are separate fork additions | Carry their final implementation and safety tests; reconnect the new app lifecycle and preserve stable LS2 identities |
| DTS activation and live readiness | Our `webos/dts_readiness.rs` and activation worker are absent upstream | Preserve activation guards and late capability checks; do not replace surround passthrough with software stereo fallback |
| DTS core extraction | Upstream already contains `dts_core_packet` in `play-feed/src/ff.rs`; the shared base had it too | Use the current implementation; qualify CX readiness/routing around it rather than copying an old demux file |
| Dolby Vision P7 → P8.1 | Upstream added conversion in `17eb48b9` and active-area sanitizing in `8859e4ba`; conversion now lives in `play-feed` | Compare both implementations before selecting any conversion policy; preserve our strict declaration/packet guards and CX fixtures (see comparison below) |
| Version selection | Upstream uses typed `MediaId`, `versions_panel`, `version_list`, and route version tests | Evaluate its routing while preserving our missing-version refusal. Port our tap/hold Play/Resume UX, remembered choices, chevron, cancellation and resume confirmation. Migrate saved Part IDs by resolving metadata; never reinterpret a Part ID as a Media ID |
| Pre-play audio/subtitle choices | Our `preplay_tracks.rs` is a fork addition | Preserve the behavior and selected-file stream identity using upstream's routing and UI primitives |
| Low/High buffer preference | No equivalent of our preference identified in the inspected upstream paths | Port the policy into the new feed/backend interfaces; preserve the unchanged startup threshold |
| Seeking, chapters and audio startup | Upstream has newer acquisition, seek and audio-backpressure fixes; our engine also changed | Compare behavior and regressions, not whole files. Keep our tests and port only remaining CX-specific behavior |
| Privacy, Rakuten, USB Ethernet Remap | Our controllers/platform adapters are separate fork additions | Preserve reversible guards, saved choices and menu entry; adapt Settings/schema registration |
| Private stable packaging | Our package/ELF rules and pinned activator integrate mostly outside the conflicted paths | Audit even clean merges: package IDs, companion roles, no FPS/dev triggers, payload hashes and release-only configuration must remain correct |
| USB standby/Wi-Fi wake research | Separate opt-in experiment tools and evidence | Retain as research, default off; do not promote experiments into startup behavior |

## Recommendation

Build a new integration branch from the pinned upstream commit and forward-port the
final feature delta in coherent steps. Do not mechanically replay all 84 commits:
the first fork commit combines many subsystems, later commits include qualification
history, and upstream now supplies implementations we would otherwise duplicate.
Retain the original fork branch/history as the provenance and rollback reference.

1. Establish upstream's host and ARM build baseline, with no TV deployment.
2. Port packaging, enhancement controllers and the companion, then adapt app lifecycle,
   preferences, menu registration and windowless preparation.
3. Port DTS activation/readiness and CX playback policy through the current backend
   interfaces. Physical feed mechanisms now live in `play-feed`; the neutral runner is
   `media/src/player/backend.rs`, with application-owned adapters. Reintroducing the old
   engine files would undo that architecture.
4. Port pre-play tracks, version persistence/UX, buffering and diagnostic visibility.
   Reuse current upstream code only where comparison and regression evidence establish equivalent or deliberately improved behavior.
5. Reconcile documentation and regenerate replay anchors from real synthetic recordings.
6. Qualify an actual private stable package before any household install.

## Acceptance and rollback

- Regression tests cover activation pending/error states; scoped version persistence;
  removed/reordered versions; per-file tracks; no autoplay on cancellation; cached Home
  titles; resume/start-over behavior; and Low/High startup thresholds.
- Run the committed-tree host gate, shipping-feature check, simulator navigation/layout
  and ARM build. Module/build changes require the repository's build-benchmark evidence.
- Perform firmware compatibility review for moved FFI/Starfish/curl boundaries; a clean
  merge or host test cannot establish native behavior.
- Before device testing, back up the installed package AND state. Upstream schema changes
  may make restoring only an old binary insufficient. Stable-only toolkit identities mean
  a parallel debug install cannot by itself qualify the companion.
- Device qualification must cover fresh-boot countdown cancellation/application, all four
  enhancements, DTS and Dolby audio, HDR/DV P5/P8/P7, chapters/repeated seeks, selected-file
  playback, and USB route/remap restoration. Use the TV lock and the user's current availability.
- Preserve the no-firmware-flash-patching constraint. Runtime experiments remain RAM-only;
  app/state installation is a separate explicitly authorized operation.
- Initial audio silence and deep-standby USB power/Wi-Fi wake remain unresolved; migration
  must not claim those solved without new evidence.

This evaluation ran no build gates because it changes only this report. The trial
integration is intentionally unbuilt and unqualified; it is not a candidate for installation.

## Required acceptance rule

The owner requires implementation comparison before accepting any upstream replacement
for functionality we already implemented. Newer code, cleaner architecture, a feature
name, or a passing upstream suite alone is not acceptance evidence. For each overlap,
record source behavior, failure policy, tests, CX evidence, and a keep/combine/replace
verdict. The table above is a migration inventory, not approval to adopt those implementations.
No upstream behavior has been accepted or ported during this review.

## Detailed comparison: Dolby Vision conversion

Sources: our `7ac94aae` `media/src/ff.rs`, `data/src/metadata.rs`, and
`media/src/ff_packet_framing_tests.rs`; upstream `f74ea063` `play-feed/src/ff.rs`,
`play-feed/src/ff_packet_framing_tests.rs`, `play-feed/src/dv_start.rs`, and
`data/src/metadata.rs`. Paths below are relative to `rust-modules/`.

| Behavior | Our implementation | Upstream implementation | Assessment |
|---|---|---|---|
| Conversion primitive | `DoviRpu::convert_with_mode(To81)` | Same library/API and mode | Same core algorithm; not evidence that surrounding policy is equivalent |
| Output | Base video unchanged, EL discarded, RPU converted; no FEL reconstruction | Same intended output | Preserve both fixture sets and compare actual output, including dynamic metadata |
| Eligibility | P7, compatibility ID exactly 6, base present; route requires HEVC, RPU/EL and positive TV capability; file guard additionally rejects compressed metadata | Conversion predicate is P7 + EL + nonzero compatibility ID | Ours has stricter structural checks; keep them pending evidence for broadening |
| Route/file agreement | `profile7_mode` checks actual configuration against the frozen presentation before feed | Demux arms conversion from file configuration independently, even without a DV declaration | Preserve explicit agreement and test missing/disagreeing metadata; independent decisions are not equivalent |
| Conversion failure | Bad/non-P7 RPU or truncated P7 packet clears output and fails demux | Non-P7 RPU is returned unchanged; an unconvertible RPU is dropped and video continues; truncated NAL parsing can stop with partial output | Strict failure versus tolerant continuation is a deliberate policy difference. Do not silently replace ours |
| DV disabled/HDR10 | P7 HDR10 mode strips both RPU and EL, retaining static HDR | Conversion is armed even without a DV node, retaining rewritten RPUs while relying on the undeclared HDR10 base | Needs an explicit output-policy test, not a feature-name match |
| Active-area offsets | Preserved | New Level-5 sanitizing, with raster/aspect heuristics and a per-stream latch | Potential improvement, separately reviewable. It treats any non-16:9 raster with nonzero offsets as foreign; this assumption needs our cropped/letterboxed fixtures and CX pictures |
| Resume/seek | Our existing qualified seek path and conversion are stateless per RPU | New `dv_start` guard can withdraw DV and reload as HDR10 after non-IDR landings on selected firmware or a timed no-picture condition | Conditional downgrade must be evaluated against our seek behavior and actual firmware; retain diagnostics; CX production stays report-only while active recovery awaits separate qualification |
| Tests inspected | FEL and generated MEL, preserved base/static HDR/CM metadata, residual removal, repeated packet determinism, bad/truncated packets, frozen-route mismatch | Reference MEL byte-for-byte expected output, FEL profile check, layer identification, P8 pass-through, bad-RPU drop, area tests and landing-guard tests | Complementary strengths. Retain our failure/metadata tests and add upstream reference-output/area cases |

Preliminary verdict: **combine selectively; no wholesale replacement**. Keep our
strict eligibility, frozen declaration agreement and explicit failure semantics until
comparison tests justify changing them. Evaluate upstream's reference fixtures, active-area
repair and landing recovery individually. Source inspection does not prove which policy
looks better on the CX, and no new TV qualification was performed here.

## Detailed comparison: version picker and selected-file routing

Sources: our `screens/src/preplay_tracks.rs`, `screens/src/detail/mod.rs`,
`plex/src/plex/session.rs`, `media/src/route/plan.rs`; upstream
`screens/src/versions_panel.rs`, `screens/src/detail/mod.rs`,
`appkit/src/version_list.rs`, `plex/src/plex/models.rs`,
`media/src/route/plan.rs`, and `media/src/route/decision_version_tests.rs`.

| Behavior | Our implementation | Upstream implementation | Assessment |
|---|---|---|---|
| Entry point | Tap Play/Resume prompts if needed; saved choice plays immediately; hold reopens; chevron and focused hint | Separate Play Version hero disc and item-menu page, with anchored compact popup | Preserve our recently accepted UX; upstream is not a drop-in replacement |
| Choice identity | Stable Part ID, freshly resolved to Media index | Typed `MediaId`, freshly resolved to Media index | Upstream's type is useful. Existing saved Part IDs require metadata mapping, never numeric reinterpretation |
| Persistence | Per profile + server machine identity + title; bounded 256 choices; cleared on sign-out | No equivalent persistent choice found in the inspected picker/session/route implementation | Preserve our scope, account-bound clearing and restart persistence |
| Removed choice | Detail reopens chooser; unresolved selected-file playback refuses substitution | Route explicitly logs that the version is gone and plays the default | Keep our refusal/re-prompt behavior; do not silently play another edition |
| Version labels | Resolution, codec, explicit Dolby Vision/HDR/SDR, container, audio, bitrate and filename | Resolution/bitrate, plus differing video/audio/channel/container/size facts to reduce repetition | Consider upstream's concise differing-facts approach, while retaining DV distinction and useful file identification |
| Resuming another file | Explicit Resume / Start from beginning confirmation | Chosen version plays via normal hero resume logic | Preserve our confirmation rather than silently sharing a timestamp across different edits |
| Show hero | Our picker requires the detail's own file; show-level episode selection is separate | `hero_versions` can expose versions of the episode a show hero will play | Upstream has broader coverage worth adopting after matching our intent/persistence rules |
| Default choice | Ordinary existing default unless a choice was saved | Can choose a directly decodable version when the first is unsupported; URI-aware alternatives share the metadata response | Useful policy candidate for unchosen titles; must never override explicit/saved choice |
| Per-file bitrate/tracks | Fresh selected-file data supplies codecs, streams, index and bitrate | Same propagation principle, with dedicated version/quality regression cases | Reuse the tests and current routing abstractions if our pre-play selections survive all retries/fallbacks |
| Cancellation | Back dismisses without playing; Back from resume choice returns to version list | Back dismisses compact panel; selecting a row sends PlayVersion | Preserve cancellation and the extra resume step; verify focus/hold with simulator |

Preliminary verdict: **keep our UX and persistence; evaluate upstream's typed routing,
show-hero coverage and default-version policy as components**. A rebase must not introduce
its silent missing-version fallback. The current fork's cached-Home-title regression
must remain a migration test.

## Still pending before acceptance

DTS core extraction/routing versus live CX readiness, Low/High buffering versus the
new feed lifecycle, chapter and ordinary seek recovery, diagnostic visibility, and
shared packaging/lifecycle boundaries still need equivalent detailed comparisons.
Do not treat their inventory entries as approved replacements. This review inspected
source and existing tests; it did not run cross-implementation fixtures or build the
trial integration. Those are the next evidence tier, followed by device qualification
only when a concrete candidate exists and the TV is available.

## Integration started

`cx-upstream-integration` starts from pinned upstream `f74ea063`. The installed
`cx-media-versions` branch remains at `7ac94aae`; `cx-upstream-rebase-eval` preserves
the comparison. The owner selected our Dolby Vision and version-picker behavior
for preservation. No candidate is device-qualified until every CX feature is
ported and the acceptance checks above pass.

### Controller foundation checkpoint

The standalone CX tools, coordinator, package protections and platform interfaces
are ported. Named startup-kit calls reuse upstream LS2 `register_as` with the same
fixed client name. No native symbol or ABI layout was added. Platform tests passed
(461) and ten helper suites passed (209 tests), using fake operations and loopback
only. App lifecycle/menu wiring and playback ports remain pending. This checkpoint
is not an installable replacement for the household build.

### Dolby Vision feed port

The new feed boundary now carries frozen P7 intent. Conversion requires CCID 6,
BL/RPU/EL and uncompressed metadata; malformed packets fail without partial output.
HDR10 mode removes RPU and EL. Active-area repair remains testable but disabled in
the CX live feed. The landing guard reports without automatic HDR10 downgrade;
upstream active-recovery tests opt in explicitly. These are local policy/framing
checks, not new device qualification. Version-picker and app wiring ports remain pending.

### Checkpoint verification (6d12a930)

The production feature check (`play-feed,play-uri`, debug defaults disabled) passed.
The media hostsim suite reported 2417 passed, 0 failed, 104 ignored. Feed and data
suites reported 342 and 1627 passing tests respectively. `make check` stopped at
unchanged upstream `range_io::tests::abort_during_connect_unblocks_far_inside_the_connect_timeout`:
its TEST-NET connection returned Transport(7) before the expected cancellation;
the isolated test reproduced this in 0.14 seconds. This is not a green full gate.

The separate Python gate completed all 146 steps, exposing two foundation
integration omissions: the CX seek-identity fixture needed its header and a gate
entry, and three bounded helper socket reads needed protocol-buffer classification.
Those are corrected in the following checkpoint; the network test remains unresolved.

### Version-choice storage and route checkpoint

The original `media_choices` wire format now lives in upstream's flattened
`Preferences`, with a declared profile-scoped, account-bound row. Legacy and
canonical DB8 round trips preserve Part IDs; sign-out removes the choices. The
original 256-entry retention and profile/server/title scoping are retained.

An explicit MediaId that cannot be resolved now returns a typed unavailable-version
verdict before MDE negotiation or track writes. It never substitutes the default
file. A localized message directs the viewer to choose another version. Tests first
demonstrated both the lost public preference and default-file substitution, then
passed after the port. The subsequent UI checkpoints below add PartId-to-MediaId mapping, choice capture,
the Play/Resume popup, hold hint, and resume/start confirmation.

### Version identity and interaction policy

Version facts now carry stable Part IDs, filenames and a separate Dolby Vision flag.
A single remaining file retains its metadata so existing saved choices can still be
resolved. Part-to-Media resolution refuses missing or ambiguous matches and does
not depend on array order. Shared pure policy covers tap-to-play a saved choice,
hold-to-reopen, re-prompting for a disappeared file, and asking Resume/Start when
changing editions with a resume position. These policies are tested and connected to the popup in the checkpoint below;
simulator verification remains required before the accepted UI can be claimed restored.

### Detail picker execution and discoverability

Detail now resolves the saved Part ID from captured account/server inputs before
Play/Resume. An unchosen multi-file title opens a centered chooser; a saved file
plays on tap, and holding Play/Resume reopens the chooser. The control carries a
trailing arrow and a localized hold hint. There is no separate Version disc.
Choosing another edition with a resume point asks Resume or Start from beginning;
Back returns to the selected version row before dismissing. The app executor
persists the selected Part ID through the session update queue.

Local iteration evidence: screen suite `2154 passed; 0 failed`; shipping feature
check passed. This is not final verification: simulator pixels, recorder fixtures,
full version labels, pre-play tracks, and the cached-Home route remain outstanding.

The centered chooser now also retains our full per-file format summary, Dolby Vision/HDR/SDR label, filename and saved-file checkmark. Context menus keep their compact comparison layout. Long filenames cannot expand the popup beyond the screen margins. The format regression was observed failing before the port and passing afterward.

### Pre-play track data foundation

Each MediaVersion now captures its own audio and subtitle lists through the same
stream converter used by playback metadata. Empty lists remain omitted from recorded
values. PreplayTracks binds choices to a Part ID: switching files clears both choices,
missing stream IDs revert to automatic, and subtitle zero retains an explicit Off.
The missing per-version tracks were reproduced by a failing regression before the
port. Local data suite: `1631 passed; 0 failed`; shipping feature check passed.
The subsequent checkpoints connect this foundation to request resolution and the
title-screen control.

Picker simulator evidence (synthetic loopback server, isolated runtime): inspected
`/tmp/plx-cx-picker-sim/shot-1.png` and `shot-2.png` at 1920×1080. Play arrow/hold hint,
centered popup, complete format labels, filenames and active checkmark rendered
correctly. The first simulator was blocked in SDL Cocoa_GL_SwapWindow's condition
wait (stack sample captured); the existing local `novsync` trigger allowed rendering.
This is UI evidence, not TV performance or playback qualification.

### Pre-play request and resolve wiring

Playback requests now retain file-scoped pre-play choices, with explicit item and
movie request entry points. Resolve validates the choices against the selected
Part's fresh streams before MDE negotiation. Explicit audio must not silently choose
a playable sibling; explicit subtitle Off overrides the server's selected subtitle.
Retries before a selection lands retain launch choices; a later known in-player
selection supersedes them. Loopback tests cover the actual MDE audio ID, Part scope,
subtitle Off, and retry precedence. Local media suite: `2138 passed; 0 failed;
104 ignored`; shipping feature check passed. The ignored device-dependent cases
are not verified by this run. The subsequent checkpoints restore the pre-play screen and app effect wiring.

### Pre-play form and registered screen

The shared local form restores Audio, Subtitles, Automatic, explicit Off, Done and
Back-retains-edits behavior, with the existing codec/channel formatter. A registered
opaque screen captures only the requested version's streams and reports edited
choices to its owning Detail instance; a missing version does not substitute the
first file. Table motion participates in the recorder shape. Titles are localized
across all shipped languages. Appkit suite: `957 passed; 0 failed`; screen suite:
`2156 passed; 0 failed`. The following checkpoint connects the title-screen entry. Recorder fixtures still
need regeneration after the integration's shape changes.


### Connected pre-play controls

The title's Audio & subtitles button now opens the local form, receives its choices
and carries them through the Play effect. Choices remain tied to the playable leaf
and file, so another edition or episode cannot inherit them. The Play/Resume arrow
and hold behavior remain intact; all existing hero actions are retained.

Synthetic loopback simulator captures show the control, explicit audio selection,
and the same choice after Back and reopening. Visual inspection caught the table
being drawn over its heading; the screen now supplies the shared sectioned-table
frame. Before/after artifacts are `/tmp/plx-preplay-layout-before.png` and
`/tmp/plx-preplay-layout-after.png`; retained selection is visible in
`/tmp/plx-cx-picker-sim/shot-4.png`. These are local UI observations, not TV playback
qualification.

Remaining edge: when a saved file has disappeared, the tracks button currently
refuses to expose the default edition's tracks but gives no feedback. That flow
still needs an explicit unavailable-file response. Cached-Home routes, recorder
fixtures and the full integration gates also remain outstanding.


### Recorder compatibility boundary

The application test exposed a historical fingerprint probe incorrectly rebuilding
its frozen census from today's screen shapes. Its historical vectors and constants
remain unchanged. A separate failing regression proved that the key-only legacy
adapter could also admit the old tapes despite the changed product shapes. Admission
now checks the complete current shape under the historical frame envelope before
allowing that adapter. Incompatible tapes are rejected before boot.

The existing recordings still require fresh synthetic recording and `rerecord`;
passing the host compatibility tests does not satisfy `make check-replay`.


### Enhancement executor and playback admission

The webOS port now registers the existing startup-kit, DTS, privacy, Rakuten and
USB-remap transports plus the DTS readiness reader. Registration invokes no
maintenance operation. Typed preference effects reach those controllers on workers
after the Bridge's existing controlled-replay rejection. Completion wakes the
presentation loop through the current worker notification API.

Startup handoff, USB remapping, privacy changes and DTS work preserve the fork's
playback restrictions. The Bridge includes both its live playback publication and
bound video plane; the executor also checks an outstanding resolve. The common
route-request entry refuses DTS busy/uncertain state before changing the session,
covering queue and reconfiguration requests as well as ordinary starts. A regression
first demonstrated the missing refusal.

This checkpoint supplies execution, not a finished enhancement menu: screen/form
registration, verified-toggle flow, stable lifecycle packaging and live DTS capability
policy remain outstanding. No device command was run.


### Enhancement page restoration

Restored the existing startup-kit, Rakuten, privacy and USB-remap page implementations
and registered them in the current Settings family with new, non-conflicting IDs.
Their carried tests cover status-only opening, confirmed receipts, disabled mutations
after unknown status, active-run refusal, USB confirmation and shared-form fit.
Existing upstream page identities and preference behavior remain in place.

This was an intermediate page checkpoint; the following checkpoint connects the
index and account-menu entry. The DTS page remains outstanding. English, Spanish and Belarusian
strings retain the fork's copy; the nine newer locales temporarily contain English
for the new enhancement strings and require translation before completion. Screen
shape pins moved explicitly; old replay artifacts still need genuine rerecording.


### Enhancement index and menu entry

A dedicated Enhancements index now opens from the account menu between Sign out
and Settings. It uses the shared Settings-family navigation and table layout without
loading account preferences. Child boot targets retain the index in their return
trail. Stable action keys are preserved, and the opening-focus tests prove that a
missing profile-switch row falls onto Enhancements rather than Sign out.

The local synthetic simulator rendered the index at 1920×1080; inspected artifact:
`/tmp/plx-enhancement-index-sim/shot-1.png`. It shows Startup kit, Rakuten shortcut,
TV privacy and USB Ethernet Remap (eth0). DTS and remaining fork controls still
need adding before this index is complete. Device glyphs/playback remain untested.


### Codec-override storage and policy foundation

The DTS page also owns the fork's install-wide codec overrides. Their original
wire format, including the retired `activator` visibility bit, is restored as a
registered preference with malformed-value fallback to Auto. Legacy session and
canonical public/protected round trips are covered; the preference remains
declared install-wide and non-account-bound. The following checkpoint extends the
host sign-out fallback to preserve those choices.

Comparison caught a non-equivalent carry-forward: the old override implementation
rebuilt the entire audio list from its four editable codecs, dropping upstream's
Opus/FLAC and other codecs. A failing regression demonstrated the loss. Overrides
now alter only the chosen codecs and retain unrelated channel limits and video
capabilities. Explicit DTS enable keeps the conservative six-channel fallback.

This foundation is not yet wired into live capability selection or the DTS/codec
UI. The current preference architecture uses a separate install-wide write path
rather than the live per-profile `Choice` list; the following worker seam provides
that writer, while the page itself remains pending.


### Codec-choice retention through sign-out

Retained install preferences now carry codec choices alongside language and UI
resolution. The same retained model handles canonical helper reads and the host's
credential-free fallback file. Old fallback files remain readable; default codec
choices remain omitted. Deferred-load identity includes the codec values. The
file-backend delete-all operation resets them with the rest of that retained file.

An isolated host sign-out regression first demonstrated the loss. Tests cover its
returned credential-free state, persisted fallback, mock canonical-helper clearing,
and changed codec identity. No household account or real helper was contacted.


### Device-audio worker receipts

The app now accepts a read-only device-audio snapshot request and an install-wide
codec save request. Capability/readiness reads run on a small worker; saves use the
existing retained storage worker. A screen can consume receipts without reading
process-global device/session state or blocking rendering. Controlled replay still
refuses preference effects before any executor runs.

The codec writer confirms only a durable write or an already stored identical
choice. Host tests cover a persisted choice with credentials preserved, an identical
pick avoiding a rewrite, and a damaged record being refused unchanged even when the
requested choice is Auto. These are worker/storage foundations: the DTS and codec
pages and live capability policy still require wiring, and no device was contacted.


### DTS and codec pages on the upstream screen stack

Enhancements now links to DTS and codec support. The DTS page has no visibility
switch: its toggle waits for explicit verification, activation requires confirmation,
and turning an active toggle off offers the existing reboot warning with Cancel
selected. A failed restart or lost readiness invalidates verification without
claiming that DTS is Off. Opening the page starts no activation or status command.

Codec pages request captured worker facts before enabling choices. Their first
snapshot focuses the stored choice; subsequent snapshots preserve the cursor.
A pending or refused save leaves the previous choice displayed. Starting a save
retires any older snapshot so its late reply cannot overwrite the save receipt.
Explicit codec enable still requires confirmation. The page uses shared forms,
TableScreen and DecisionPrompt and reads no device/session globals.

The copied English, Spanish and Belarusian strings are retained. As with the other
ported enhancement pages, the nine newer language catalogs currently contain
English placeholders for these additional strings; translation completion remains
outstanding. Live codec capability policy is still pending. These controls do not
yet establish that a particular codec actually plays on the TV. Advanced grouping
and the remaining developer controls are still part of the migration checklist.


Local verification for the DTS/codec page checkpoint (`988db19b8`):

- Screens: `test result: ok. 2179 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`.
- Shipping feature check and simulator build passed; module-layer check passed.
- Inspected mock-only simulator artifacts under `/tmp/plx-device-audio-sim/`:
  `shot-1.png` (unverified DTS), `shot-2.png` (Cancel-first confirmation),
  `shot-5.png` (Enhancements index), `shot-6.png` (codec list),
  `shot-7.png` (DTS picker), and `shot-8.png` (saved Disabled choice retained and
  focused after Back/reopen). The mock choice was restored to Auto afterwards.
- Simulator developer FPS text is present in these captures; they are not a stable
  release package or device verification. No TV connection or deployment occurred.


### Audio policy composition with upstream recovery

Comparing the old codec gates to upstream exposed two regressions in a naive port:
removing AC3 from the advertised list did not stop Force Direct Play, and explicit
enable could revive a codec removed by a measured refusal. Both were reproduced by
failing host tests before the policy change.

An attempt capability value now distinguishes explicit audio policy exclusions from
native decoder failures. Disabled excludes the codec from forced native feed and
from lossy software recovery; unrelated codecs remain unchanged. A complete native
refusal retains its zero ceiling, so enabling a codec cannot erase that evidence.
The pure `start_caps_with_audio` composition applies captured choices/readiness
before the current-build learned refusals. Unknown/incomplete managed DTS cannot be
overridden by Enabled. The boot snapshot and existing attempts remain unchanged.

The application still calls the original start wrapper: wiring this composition to
live starts remains pending. In particular, the DTS readiness reader can hash local
libraries, so it must be captured off-frame rather than inserted blindly into the
main-thread start callback. These tests prove policy composition, not native audio
output, core extraction, or complete live start integration.


Verification on committed policy checkpoint `6bb3efd94`:

- Platform: `test result: ok. 467 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`.
- Plex: `test result: ok. 812 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`.
- Media: `test result: ok. 2139 passed; 0 failed; 104 ignored; 0 measured; 0 filtered out`.
- Shipping feature check and module-layer check passed. The ignored media cases are
  not coverage, and these host results are not evidence of native TV playback.


### Live codec choices and off-frame DTS readiness

The app play-start wrapper now captures saved codec choices with the learned refusal
record. A regression first showed that Enabled was still ignored at this edge;
it now reaches the attempt while later preference edits leave that captured value
unchanged. Movie, episode, preplay, queue transport and development starts use this
shared wrapper.

The existing resolve worker checks local DTS activation readiness before planning
or requesting a Plex decision. An OffFrame witness keeps library stat/hash checks
off rendering; this check does not inspect a media file or wake server disks.
The worker can only narrow the captured capabilities. Its accepted plan carries
that same value into the decoder/recovery ladder; generation and contract freshness
checks run before installation. A stale-generation regression confirms it cannot
replace the current attempt. Same-episode feed recovery retains its existing ladder.
Unknown or incomplete readiness excludes DTS while permitting other valid audio
routes. A panic in the readiness reader produces a refused plan rather than a Load.

This connects ordinary live policy; it does not yet restore late DTS-HD core
inspection, prove ARC sound, or finish the remaining playback/customization audit.


Live policy checkpoint `1c1447bb1` verification:

- App: `test result: ok. 1389 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`.
- Media: `test result: ok. 2140 passed; 0 failed; 104 ignored; 0 measured; 0 filtered out`.
- Shipping feature check and module-layer check passed; the tree was clean for the gates.
- No device qualification or deployment. The remaining DTS-HD work is the selected
  track's late core inspection (`measure_dts_cores` and transient `dts_core` evidence
  on the stable branch), not a replacement of upstream's existing core extractor.


### Shared DTS core parser and transient sample evidence

Upstream's existing packet-normalization implementation moved unchanged into
`media-codecs::dts::core_packet`; the physical feed calls that shared function.
The stable fork's conservative channel/rate parser is ported beside it. This avoids
a second parser drifting from what the decoder is actually fed. No FFmpeg symbol,
struct offset, library binding or dependency changed in this checkpoint.

`CoreEvidence` requires four matching supported core frames for each requested
container audio ordinal. Unrequested tracks contribute nothing; malformed or
contradictory headers permanently refuse that ordinal for the probe. Evidence is
fresh for each probe and is not serializable. Tests cover the real DTS fixture,
HD-extension removal, word-swapped frames, unsupported headers, insufficient
frames, multiple ordinals, and contradictions.

This is the byte-inspection foundation. The bounded independent demux/transport,
transient metadata attachment, core-aware Plex decision, and source-label handling
still need connecting before late DTS-HD routing is restored. No new server or TV
read is performed by this checkpoint.


Shared-parser checkpoint `5d4d10680` verification:

- Media codecs: `test result: ok. 27 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`.
- Feed: `test result: ok. 342 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`.
- Shipping feature and module-layer checks passed. A source comparison confirmed
  the moved packet-normalization function is identical apart from its public name.
- No FFI or linkage behavior changed; inspection transport and native qualification
  remain outstanding, as does the integration branch's overall build benchmark.

### Bounded DTS inspection transport (local checkpoint)

The independent probe now owns an extraction job, an 8 MiB delivered-byte budget,
a 4,096 packet ceiling and a 30-second cancellation timer. It asks only for the
requested container audio ordinals and returns transient four-frame core evidence.
Range seeks cannot replenish the byte allowance. The job reuses existing bundled
FFmpeg bindings and does not create audio decoders or touch the playback transfer.

HTTP connection, redirect and range opens share the original absolute deadline;
the private curl path retains its published, persistent abort flag. A local server
that accepts but never returns headers reproduced the missing HTTP deadline: the
regression failed at 2.008 seconds without it and passed at 0.08 seconds with it.
The existing side-subtitle reader keeps its no-deadline behavior.

This remains an implementation checkpoint: real container demux coverage and late
selected-file/track routing are still pending. Neither this probe nor its result is
connected to production playback selection yet. No TV access or deployment.

### DTS container evidence test

A deterministic in-memory Matroska fixture now exercises `Job::inspect_dts_cores`
through the staged bundled FFmpeg. Its video/AC-3/DTS ordering distinguishes the
DTS container stream index (2) from its audio ordinal (1). It checks exact requested
ordinals, refusal to borrow evidence from another audio stream, the packet ceiling,
early EOF, and a conflicting core header followed by otherwise matching frames.
No server, external encoder or TV is needed. The test is included in `make
check-ffmpeg` and can be run directly with the staged host libraries:

```
cd rust-modules
CARGO_INCREMENTAL=0 cargo test --lib -p plx_media_codecs --features test-support dts_probe_demuxes -- --ignored
```

This proves demux/ordinal bookkeeping against the bundled host library, not native
DTS playback or the still-pending selected-track integration. The integration's
required before/after build benchmark remains outstanding.

### Late selected-track DTS routing

The bounded probe is now called by the playback resolve worker after version and
source-track selection and URI-original qualification, for streamable Feed sources
whose video can play directly in Auto mode. Only the intended audio stream can
qualify. It uses the attempt's captured, readiness-narrowed capabilities. Forced,
preview, disabled-direct-play and unsupported-video paths do not start this probe.

Fresh evidence lives on a local copy of the audio list. Source channel/rate labels
remain unchanged, and `dts_core` is excluded from metadata serialization. Playback
eligibility uses the verified core values; the selected-track MDE request alone
widens its DTS source-label ceiling. Transcoder output profiles and global/device
capabilities are unchanged. Probe failure is inconclusive and is not cached.

Pure tests cover source-label preservation, no evidence reuse across tracks or
serialization, native capability refusal and request-local profile construction.
A full mock-PMS resolve with the real container probe is still needed to prove the
complete chosen-version/selected-track request sequence. Native playback remains
unverified; there has been no TV access or deployment.

### Full selected-version DTS resolve regression

The local mock PMS now serves the real deterministic Matroska body for the chosen
second version. The test runs metadata → version/track selection → bounded demux
probe → scoped MDE → resulting Original plan. It asserts the default version is
never probed, the selected Part probe precedes MDE, mediaIndex/audioStreamID match,
only verified core evidence widens the request profile, and published source
metadata and captured capabilities remain unchanged. Cases cover four valid
frames, only three frames, AC-3 selected instead, and unavailable native DTS.

This caught a real integration error: the probe precondition asked whether DTS
with an unknown channel count could play, whereas upstream deliberately refuses
unknown DTS widths. The fixture failed before the probe, then passed after the
precondition checked the minimum possible core width; actual evidence still has
to satisfy the measured channel/rate limits. No capability widening is inferred
from that precondition. The test is part of `make check-ffmpeg` (devtriggers enables
the mock registry) and runs only against loopback plus the bundled host library.
Native CX playback remains unverified; no TV or actual Plex server was accessed.

### Deterministic connect-abort fixture

The full-gate blocker from the upstream curl test was reproduced again:
TEST-NET-1 returned `Transport(7)` before the scheduled abort. Its replacement
holds the TLS-handshake phase of curl's connect window on a local listener. The
peer observes the ClientHello before triggering `abort_active` and remains open
until the call returns, so neither external routing nor peer EOF can supply the
expected cancellation. The focused test passes. This changes test coverage only;
production transport behavior is unchanged. It exercises the TLS phase of connect,
not a kernel TCP SYN timeout or DNS cancellation.

### First green full integration host gate

`make check` passed on clean commit `ac1ba00ca` after the deterministic connect-abort
fixture, screen registry paths, breadcrumb lint and cap classifications were fixed.
The tree remained clean after the gate. Evidence is in
`/tmp/plx-cx-full-check-caps.log` (local ephemeral log):

- Rust default suite and host-simulator suite: passed.
- Media default: `test result: ok. 2145 passed; 0 failed; 105 ignored; 0 measured; 0 filtered out; finished in 37.36s`
- Media hostsim: `test result: ok. 2426 passed; 0 failed; 105 ignored; 0 measured; 0 filtered out; finished in 57.63s`
- Python: all 147 steps passed; harness passed.

Ignored bundled-library/device cases are not made green by the host gate. The DTS
real-container and complete mock-PMS resolve cases were run explicitly in their
preceding checkpoints. This does not complete the migration: Low/High buffering,
remaining enhancement/debug UI and lifecycle/package work, simulator/replay
acceptance, the build benchmark and ARM stable artifact remain outstanding.
The installed stable build, main and remotes remain untouched.

### Low/High read-ahead core port

The install-wide `high_buffer` preference now captures Low (10 MiB video / 1 MiB
audio) or High (40 MiB / 4 MiB) into the typed Feed open and its physical executor.
The same captured policy sizes the adaptive plant's reserve model. The active
backend reports its policy through `FeedDiag`, so diagnostics do not read the next
playback's preference or reach into another backend's state. Later setting changes
cannot resize an already captured open. Decoder payload limits, feed lead and
startup priming policy are unchanged.

Host regression tests exercise the production queue allocator (High reads past
Low's watermark, then parks), captured-open immutability, active diagnostic mirrors,
and retained preference behavior across sign-out/local-data deletion. The preference
is backward compatible and defaults to Low; absent/invalid values do not enable it.
The Settings picker and its accepted placement are still pending, so this is not yet
a complete user-facing buffer feature. Native timing remains unverified.

### Buffer picker restored and inspected locally

`ece19d145` restores Playback buffer immediately after Default quality. Low/High
uses the shared settings form and picker, reads the frame's retained session input,
and saves through the storage worker's durable receipt. It remains available when
no Plex profile is seated because the preference is install-wide. Failure leaves
the picker open without optimistically changing the checked choice.

On this clean commit, the preferences suite reported:
`test result: ok. 67 passed; 0 failed; 0 ignored; 0 measured; 2113 filtered out; finished in 0.85s`
The shipping feature-set check also passed. The suite includes catalog text-fit
checks; this is not the full integration gate.

The 1920×1080 macOS simulator was inspected against a new loopback-only synthetic
PMS: Playback list, Low checked, selecting High and returning to the list, then
reopening with High checked. The runtime's session record contains the enabled
buffer preference. Local ephemeral captures are `/tmp/plx-buffer-sim/shot-1.png`
through `shot-4.png`. The first run stalled in SDL Cocoa_GL_SwapWindow (stack sample
`/tmp/plx-buffer-sim.sample`); the existing simulator-only `novsync` trigger allowed
rendering. Its debug FPS overlay is not a release-build check or a TV measurement.
Both local processes were stopped after inspection. No TV or real Plex access,
deployment or push occurred. Remaining integration and release checks still apply.

### Playback wait diagnostics and Advanced menu

The restored `playback_debug_text` preference defaults off and remains readable from
older fork sessions. Normal Connecting/Buffering read-outs now draw the shared
spinner alone; enabling the preference adds the caption. Failure pages retain their
reason and recovery actions regardless of this switch. Rendering reads the captured
host frame through `PlayerLike`, not a session/global lookup inside the painter.
The actual draw-census regression checks both caption visibility and retained ink.

Enhancements again separates Startup, DTS, Remote and Privacy from Advanced.
Advanced holds playback debug text, USB Ethernet remapping and codec overrides.
The debug picker waits for durable storage before dismissing; a refusal keeps it
open with its error. The current copy describes wait text only: gating audio-method
details and pre-play diagnostic badges remains pending. Advanced page rendering and
navigation still need simulator inspection. Its state-kind bit changes the screen
schema; the schema pin was updated, but replay anchors have not been re-recorded.

The full screen run caught three Buffer-related navigation expectations missed by
the earlier focused suite. They now drive the real added row and check High as the
stored selection before returning to its row; the Force confirmation walk passes
through Buffer before Direct Play. No device work was performed.

### Diagnostic visibility and Advanced simulator acceptance

`30952eb1b` gates audio playback-method suffixes with the captured debug preference;
ordinary codec/channel labels remain. A real menu regression first reproduced the
unwanted conversion suffix, then verified Off → On → Off without losing track
identity. Debug mode keeps the prior geometry baseline; normal mode may shrink
width while retaining its anchor, height and subtitle/style geometry. The affected
committed suites passed (appkit 960, screens 2181), as did the shipping feature check.

`885f61b4b` similarly gates title-screen route predictions. Normal facts bypass the
prediction entirely; debug mode retains it, including Direct Play/Direct Stream.
A recording-painter test reproduced the conversion text and then checked both
modes while keeping the ordinary year fact. The committed screen suite reported
2182 passed, zero failures; the shipping feature check passed.

The 1920×1080 synthetic macOS run on `885f61b4b` inspected Enhancements → Advanced
→ Playback debug text, Off → On → Off, and Back returning to the original Advanced
row. Captures `/tmp/plx-advanced-sim/shot-1.png` through `shot-6.png` were opened.
The simulator used `novsync`; its FPS/freeze overlays are development instruments,
not a release-package or TV-performance result. Neither startup activation nor
remapping was invoked. The simulator and its loopback mock were stopped afterward.

### Windowless startup preparation restored

`7d4216fcf` restores the original fork's fixed `plxAudioPreparationV1` JSON entry
before ordinary C boot, after Sentry spool recognition. The Rust parser accepts
only explicit boolean true in direct parameters or SAM's `parameters` envelope,
refuses malformed/oversized requests, and accepts no commands or paths. The C path
emits the worker's protocol marker, keeps the jail alive for at most 120 one-second
sleeps, and exits without opening/truncating application logs or booting the UI.

A new executable host fixture includes the real C shim with inert dependencies and
an accelerated sleep: it failed against the missing path (normal log entry reached)
and passes after restoration, asserting the marker and bounded wait. All 24 CX audio
Python tests and the Rust envelope-parser test passed on the committed tree; the
shipping feature-set check passed. This restores a missing protocol, not new native
qualification. ARM linking, full package/companion lifecycle acceptance and the
broader migration checklist remain outstanding. No device or real Plex access,
deployment, main merge or push occurred.


### Private ARM release package checkpoint

Committed source `f21dc0968` built locally with `FLAVOR=stable RELEASE=1`,
`PLX_PRIVATE_CX_BUILD=1` and the pinned activator input. The build needed the
pinned Sentry source download and the pinned toolchain's ARM standard library;
both are now installed. Shared build-cache access was required on this host.

The actual `com.beb.plxnative_0.10.0_arm.ipk` passed all packaging assertions:
stable identity, release features without the developer trigger surface, package
layout and linked-object provenance. The final ELF gate reported:
`PASS actual IPK: 7 linked ELF files verified; 8 private activator ELF files hash-pinned`.
The packaged binary contains the exact `PLX_AUDIO_PREPARATION_V1` protocol marker
required by the startup worker. This proves packaging, not a successful device
startup or playback run.

A private copy is retained at `/tmp/plx-cx-release-f21dc096/`; the original stable
rollback artifact still matches the SHA-256 recorded at the start of this audit.
No package was installed or published. The source tree was clean after building.

The offline firmware inventory check on the staged app, resolving bundled
libraries from the same stage, reports OK for the available 3.4.0 through 11.2.0
inventories and missing symbols for 1.2.0, 1.4.0 and 2.2.3. Its nonzero aggregate
exit reflects those older inventories. It does not establish CX runtime behavior
or replace the firmware compatibility review.

Still outstanding: current full host/replay acceptance, genuine replacement
recordings, before/after build benchmark, remaining feature comparisons and UX
edges (including feedback when a remembered file is no longer available).


### Hostsim fixture correction and fresh replay capture

The full host gate on `ca7723a37` exposed two `FeedDiag` constructors behind
`hostsim` that lacked the new buffer policy. `cec33121c` updates the scripted
sample, mailbox helper and sampled-row comparison, so the diagnostics regression
now also proves High survives ingestion instead of reading an idle mailbox. The
focused hostsim run reports `test result: ok. 4 passed; 0 failed; 0 ignored;
0 measured; 2528 filtered out`. The full gate must be rerun; its Python branch
was cancelled when the hostsim compilation failed.

The current simulator refused all three old anchors in both modes with
`incompatible controlled state shape`. Fresh synthetic recordings were captured
with `tests/focusfp.sh --rec --only 1,6,12`. macOS SDL blocked in
`Cocoa_GL_SwapWindow` on the initial attempt (stack sample retained privately);
the existing no-vsync trigger allowed the flows to complete. All new captures
pass the closed-alphabet check after admitting exactly the mock's deterministic
external subtitle stream key, with its construction documented in the alphabet.

The candidate Home and Filmography-return recordings replay SAME in both modes
with every difference counter zero (294 and 1109 frames respectively). The
1437-frame Settings candidate is refused during recording load as invalid or
incompatible and still needs diagnosis. No committed anchor has been replaced.
Evidence remains under `/tmp/plx-cx-replay-acceptance` and
`/tmp/plx-cx-replay-novsync`; these are synthetic host results, not device tests.


### Replay replacement and full-gate follow-up

The Settings capture refusal was `Malformed { line: 10546, what: "record JSON/budget" }`,
confirmed by calling the built UI crate's loader from a temporary local diagnostic.
Shortening inter-key/idle pauses while retaining the complete key sequence produced
1210 frames and passed the flow's route assertions. All three final candidates
then passed both replay modes with zero differences: Home 294 frames, Settings
1210, Filmography-return 1109. `rerecord` has now replaced the old anchors while
preserving their flags; the replay README records the capture settings.

The full host gate on `70b34b4dd` passed its cargo and harness branches but failed
one of 147 Python steps: test registration did not recognise the C startup fixture
executed transitively by `test_cx_audio.py`. Its explicit coverage entry now names
that wrapper; the registration suite passes 16 tests and the audio suite passes
24 tests. This is not yet a green full gate on the replacement recordings.

The next playback audit found an unresolved preservation gap: current `src/starfish.c`
still uses the upstream `player+0x04` pipeline layout, and exported-window selection
in `play-feed/src/seek.rs` chooses NativeSeek. The accepted CX implementation instead
used exact loaded-library build IDs, `player+0x28`, and its guarded segment path.
`src/seek-layout.h` and its synthetic identity test alone do not restore that behavior.
The cached CX libpf still hashes to the value documented in `cx-inplace-seek.md`.
The selector/ABI path and recovery semantics need comparison and porting before any
candidate is considered ready for device testing.


### Verified CX seek selection restored

`dcc7cc60d`'s committed replay anchors passed all six runs with zero differences
(`/tmp/plx-cx-replay-committed.log`). The subsequent seek audit reproduced the
exported-window mismatch in a regression: verified CX evidence still selected
NativeSeek instead of Segment. `e7a65fa54` restores the accepted stable branch's
exact C build-ID/pointer-access block byte for byte and exposes its memoized
result through `VideoSink::verified_segment_layout` and the refusing sink.
Unknown sinks return false. Only a verified exported-window pair takes Segment;
unverified firmware retains upstream policy and explicit developer selection wins.

Committed verification: `test result: ok. 4 passed; 0 failed; 0 ignored; 0 measured;
340 filtered out` for the seek selectors, the synthetic ELF identity test passes,
the shipping feature check passes, and the ARM C shim compiles with warnings
denied. The module gate is green. No new vendor symbol or private offset was
introduced: this is a restoration of the documented, previously accepted CX ABI.
It does not yet qualify upstream's changed landing/recovery state machine on CX.
The next comparison must preserve our stale-position fencing and chapter recovery
without bringing back full reloads on ordinary seeks. The earlier packaged
checkpoint predates this restoration and must be rebuilt before acceptance.


### CX stale native-position admission restored

The accepted fork delayed presentation admission until a native clock report fell
within two seconds of the first accepted post-seek keyframe. Upstream's new gate
armed immediately at Feed acceptance. Two regressions reproduced the difference:
an old three-second callback was replayed after a 120-second seek, and an old
callback arriving last replaced an already matching callback.

`0285ff869` restores the timestamp fence for a verified CX Segment landing through
the new NativeGate owner. The expected timestamp is in sink units, matching the
callback before playback-speed conversion. Unverified/native-seek paths keep
upstream admission. Rejected Feed and retired epochs cannot publish latched
positions; the tolerance comparison uses overflow-safe absolute difference.

On the committed tree the complete feed crate reports `test result: ok. 347 passed;
0 failed; 0 ignored; 0 measured; 0 filtered out`; the shipping-feature check passes.
The paired stale-position tests were observed failing before the restoration.
This is gate-level evidence: real feeder/pump coverage, the accepted CX watchdog
clock/timing, and the late-audio-behind-video filter still need reconciliation with
upstream's changed SegmentLanding machinery. No device verification is claimed.


### CX seek recovery clock and late audio restored

`2f988cd8` carries the frame clock through the feed presentation contract. A verified
CX Segment landing gets the accepted fork's three-second recovery budget from the
first accepted keyframe, rather than mixing native-clock and frame-clock origins.
A matching native clock completes the landing without waiting for an unavailable
display counter; a retired deadline cannot reload a newer seek. Committed host
pump coverage reports `test result: ok. 43 passed; 0 failed; 0 ignored; 0 measured;
2491 filtered out`; the shipping feature check passes. These are simulated sink
and pump results, not fresh device evidence.

The next regression reproduced a late producer push after a chapter jump: old
audio at two seconds reached the sink after video landed at 40:07. The restored
CX-only filter compares queued audio against the landed video base, preserving
the two-second preroll tolerance even when the audio high-water was reset. The
upstream stale-ahead and backpressure handling remains in place. The initial
regression failed with four packets accepted instead of two; after the change the
four audio-backpressure tests pass locally. Final committed gates and the final
release package remain pending.


### Full-gate follow-up and companion inventory

The late-audio change `d98f70e69` passed its committed four-test feeder suite,
shipping feature check and module gate. The full gate then rejected a test-only
branch in the host sink's layout-evidence method. `d6433016c` makes that method
read one simulated evidence value (false by default; only test support can set
it), keeping host production and tests on the same seam. The fork/global gates
pass without widening their ledgers.

The following full run reached default unit tests and exposed four stale fixture
checks after the accepted rerecording. They still used the legacy unwrapped
Session DTO or expected current anchors to have the historical fingerprint.
The correction uses the production profile-aware initial decoder, checks the
codec-6 boot envelope explicitly, and compares current anchors with the current
census. Frozen historical vectors and their assertions remain unchanged. These
were test-preflight failures; the actual six simulator replay runs had already
passed. The full gate must still be rerun after this correction.

Source inventory against `7ac94aae` finds no differences in `tools/tv-enhancements`,
`tools/tv-usb-ethernet-helper.py`, or `tools/usb-ethernet`. Their host suites remain
registered in the full gate. This preserves the existing companion's countdown,
cancellation, workers and guarded installation implementation; the restored native
windowless entry and bridge integration require their own evidence above. Stable
source does not contain a separate Plx network-priority selector. The USB helper
explicitly preserves existing routes while ConnMan owns default routes; it does
not introduce a Plx-only connection policy. USB standby research remains opt-in.


### Full host checkpoint and unavailable remembered-file feedback

`0cb32d2e7` passed `make check` on a clean committed tree: cargo 170 seconds,
all 147 Python steps 294 seconds, and the 742-test harness passed with its two
reported skips. The hostsim media result is `test result: ok. 2430 passed;
0 failed; 105 ignored; 0 measured; 0 filtered out`; ignored fixture tests still
need their explicit tier. Log: `/tmp/plx-cx-full-check-fixtures.log`.

Two new regressions then reproduced the missing-version UI edge: Tracks emitted
no panel for a removed remembered file, and a track sheet given the missing Part
ID could substitute the default edition. The sheet now resolves the captured Part
ID strictly, presents localized guidance with Done as its only action when the
file is unavailable, and dismisses without delivering replacement selections.
The existing Part ID field carries the identity, so no recorder schema was added.
Both regression cases pass in the 20-test missing-item screen selection. The
final committed gates and visual simulator inspection for this change remain due.


### Missing-file sheet simulator acceptance

On committed `9aa2db2af`, the missing-item screen selection reports
`test result: ok. 20 passed; 0 failed; 0 ignored; 0 measured; 2164 filtered out`,
and the shipping feature check passes. The desktop simulator was rebuilt from
that tree and booted against a loopback synthetic server with a complete Demo
household and an absent remembered Part ID. The first preview lacked a seated
mock profile and did not exercise that lookup; it is not acceptance evidence.

The corrected preview renders the unavailable-file guidance and Done as its sole
focusable action at 1920×1080. Back and Done both return to the title without
starting playback, and the synthetic remembered Part ID remains unchanged.
Inspected artifacts: `/tmp/plx-cx-missing-tracks-sim2/shot-1.png` (message),
`shot-2.png` (returned title), and that directory's event log. Both temporary
simulator/server instances were stopped. This is host layout/navigation evidence,
not LG text-rendering or device playback qualification. The visible counter is
from the developer simulator; stable-package FPS exclusion remains a separate gate.


### Startup-kit localization pass

Replaced the startup-kit and enhancement-index English placeholders in Catalan,
German, French, Hungarian, Italian, Dutch, Polish, Portuguese and Russian. The
existing Belarusian and Spanish translations are preserved. German “Countdown”
is intentional shared vocabulary. The copy retains full-restart semantics, the
20-second cancellation window, close-Plx handoff, verification-before-retry and
read-only preview behavior.

The first layout run exposed overlong toggle labels and details; the translations
were shortened rather than shrinking typography or relaxing fit checks. The
startup form then reports `test result: ok. 1 passed; 0 failed; 0 ignored;
0 measured; 2183 filtered out`. Localization-boundary checks and their 17 tests
pass. This completes this group of strings, not all enhancement translations;
DTS, USB, privacy and remote-control copy still need their remaining placeholders
replaced and checked.


### Privacy and remote localization pass

Translated the Rakuten shortcut and TV privacy groups in the nine remaining
catalogs. The privacy text keeps service recognition/advertising scope, full-restart
expiry, manual restoration, partial-state recovery and the streaming-app advertising
exception. The remote text preserves status verification and reconnect/refusal
behavior. No controller behavior changed. Fit checks initially rejected long toggle
labels and shortcut detail lines; shorter labels retain the full explanation in
supporting copy. The complete preferences suite then reports `test result: ok.
68 passed; 0 failed; 0 ignored; 0 measured; 2116 filtered out`.

Remaining enhancement localization is concentrated in USB, DTS/device-audio and
the codec/advanced labels. These remaining placeholders are still open work.


### USB-remap localization pass

Translated USB-remap controls, checks, confirmation, interruption, rollback and
recovery copy in the nine remaining catalogs. The requested feature name
“USB Ethernet Remap (eth0)” remains unchanged. The copy preserves whole-TV network
impact, temporary lifetime, adapter/firmware refusal, stop-playback requirements,
and verification after an uncertain outcome. This is a catalog-only change; no
network controller or automatic-start behavior changed. The preferences suite,
including USB rows across languages and failure states, passes all 68 tests.
DTS/device-audio and codec/advanced labels remain to be translated.


### DTS restart and shared audio labels localized

Translated DTS restart confirmation/outcomes, the advanced/codec headings, and
short device-audio actions/readouts in the nine remaining catalogs. Technical
“DTS passthrough” and established “Auto” labels remain where appropriate. Restart
copy distinguishes temporary enhancements from retained settings/permanent work;
failed and uncertain restart replies remain distinct. Wider localized On/Off and
codec values exposed additional fit failures in shared rows. Shortened codec
readouts and the affected French USB/Portuguese Rakuten details resolve those
failures without reducing font sizes or weakening checks. Localization boundaries
and the 68-test preferences suite pass. Seventeen longer DTS/device-audio messages
remain untranslated in those catalogs.

### Enhancement message localization completed

Translated the remaining seventeen device-audio activation, verification, refusal,
repair and recovery messages in the nine remaining catalogs. The existing timing,
full-restart lifetime, stop-playback instructions and uncertain-outcome recovery
semantics are preserved. An audit of every settings key added since pinned upstream
finds only intentional matching terms: Auto, DTS passthrough, the requested USB
Ethernet Remap (eth0) name, and German Countdown. Localization-boundary checks pass;
the preferences suite reports `test result: ok. 68 passed; 0 failed; 0 ignored;
0 measured; 2116 filtered out`. These checks cover catalog integrity and measured
preference rows, not native TV typography or hardware activation.

### Cached Home playback recalls the saved file

The committed localization tree (`02d92395e`) passed the complete host gate; its
media hostsim result was `test result: ok. 2430 passed; 0 failed; 105 ignored;
0 measured; 0 filtered out`. That gate predates this playback correction.

Comparing the stable shared request entry point exposed a missing port: detail
pages recalled saved files, but direct Home/queue starts did not. A new synthetic
PMS regression reproduced selection of Part 3134/index 0 instead of remembered
Part 3130/index 1. Requests now capture the saved Part identity under the seated
profile, requested server and title, separately from pre-play track choices.
Explicit Media IDs win; previews and unseated launches do not recall preferences.
The worker maps the saved Part to a unique Media ID using fresh metadata, bypasses
cached default codecs/tracks/bitrate, and refuses a missing or ambiguous file.
Retries carry the captured identity rather than rereading a changed preference.
The existing pre-play track mismatch semantics are unchanged.

The focused version suite passes 46 tests with one ignored native-FFmpeg case;
that ignored case remains outside this result. This restores the Home request
behavior locally, not native playback qualification. No device access occurred.

### Dolby Vision source badge restored and inspected

The bundled host-FFmpeg tier passed, including the selected-file DTS-core MDE
fixture: `test result: ok. 43 passed; 0 failed; 0 ignored; 0 measured;
2212 filtered out`. The separate container probe also passed. These are real
local demux/library calls against generated fixtures, not TV output claims.

The source-format audit found an omitted UI port: the DV SVG had survived but its
icon registration and detail-row drawing had not. A recording-painter regression
observed zero DV marks on a DV movie. Restored the movie/episode-only badge through
the shared hero identity layout, including reserved width, rectangular texture
rasterization and the stable cap-band alignment that keeps the y descender from
raising the lettering. Show/season pages remain unlabelled. The same badge ground
serves text and logo chips. Restored the asset's existing trademark/source notice;
the SVG itself is unchanged from the stable fork.

The regression passes, and a shared layout test checks measured/drawn agreement,
width reservation and cap-band alignment. Built the macOS simulator and inspected
`/tmp/plx-cx-dv-badge-sim/shot-1.png`: the synthetic DV title shows a correctly
proportioned, aligned logo between its resolution and CC chips. The simulator used
only the local synthetic PMS and Discover stand-in; no TV or real account was used.
The simulator and mock server were stopped after capture. This qualifies local
layout, not LG rasterization. Release FPS exclusion remains a separate package gate.


### Source compatibility and prose review

Manual firmware-compatibility review against pinned upstream is **source-only**
at this checkpoint; the final ELF/package must still be rebuilt and graded.
The dynlib macro, FFmpeg ABI tables and load order, curl declarations, ACB binding,
URI backend, hard-library list and expected DT_NEEDED inventories are unchanged.
The curl diff changes only the deterministic loopback cancellation fixture.
The added Starfish accessor is an app-local C function with matching Rust `c_int`
declaration; the CX private offsets and loaded-library build-ID gate are retained
from the stable fork and documented in `cx-inplace-seek.md`. No new hard vendor
symbol is added. The windowless preparation export uses the matching C string/int
ABI and runs before the normal app boot. This review cannot prove native behavior,
transitive loader dependencies or the contents of a not-yet-built final package.

The prose audit found stale navigation paths for audio overrides, playback debug
text and buffer selection; those now match the current menu. The README again
identifies the personal fork and distinguishes this local candidate from the
installed, previously accepted stable build. Historical trial reports remain dated
rather than being rewritten as current qualification.

### High-buffer image captions preserved

The final buffer comparison found that the larger A/V queues survived but the
image-caption store still used Low's 40 MiB ceiling. Two regressions reproduced
this: High retained two large display sets instead of four, and the real demux
observer reported Low for an active High playback. Both failed before the fix
and pass afterward (one test in each of `plx_media` and `plx_play_feed`).

Caption retention now carries the producing playback's buffer policy through the
demux observer and side reader. The image store uses 40/80 MiB, preserving its
existing time pruning and current-cue protection. The observer test also retires
the playback and proves an old producer cannot sample the next session's policy.
The side reader is stopped and joined before a replacement engine starts.
The text/ASS store is upstream's newer bounded architecture (8,192 events per
track, selected-track and shared-unselected byte limits), not the removed
512/2048 text-cue store; the buffer documentation now states that distinction.
These are local retention checks, not TV memory-pressure qualification.

The pinned upstream benchmark completed all three rounds on a clean worktree.
Its unit suite failed `range_io::tests::abort_during_connect_unblocks_far_inside_the_connect_timeout`
in each round; build timings remain recorded in the local JSON report. This
baseline failure is not a passing gate and will be shown alongside the integration
comparison. The upstream ARM timing was skipped because no baseline staticlib
was staged. Final integration gates and package verification are still pending.
## Build comparison — final integration candidate

Pinned upstream `f74ea0632563` versus integration `51ae9390af3a`; three interleaved rounds per tree, same host/toolchain. Both reports confirm a clean starting and restored tree. These measure build costs, not TV playback performance.

| Scenario | Upstream median (min–max), s | Integration median (min–max), s |
|---|---:|---:|
| No-op host test build | 0.08 (0.08–0.18) | 0.08 (0.08–0.22) |
| Edit leaf (plx_base cbuf.rs), non-incremental | 28.36 (26.01–29.52) | 27.10 (27.04–28.00) |
| Edit leaf (plx_machine landgate.rs), non-incremental | 27.29 (25.51–27.42) | 27.04 (26.67–28.13) |
| Edit leaf (plx_platform devcaps.rs), non-incremental | 26.57 (25.17–29.35) | 27.42 (26.66–27.59) |
| Edit leaf (plx_gfx overdraw.rs), non-incremental | 17.90 (17.83–19.23) | 17.73 (17.25–17.80) |
| Edit leaf (plx_net stream_redirect.rs), non-incremental | 25.73 (24.95–25.97) | 24.32 (24.28–24.44) |
| Edit leaf (plx_ui dwell.rs), non-incremental | 16.79 (16.42–17.39) | 16.71 (16.66–16.87) |
| Edit leaf (plx_plex retry.rs), non-incremental | 23.40 (23.33–23.61) | 23.69 (23.57–23.70) |
| Edit leaf (plx_telemetry window.rs), non-incremental | 21.24 (21.01–24.18) | 21.57 (21.33–21.57) |
| Edit leaf (plx_data tape.rs), non-incremental | 20.17 (19.50–22.23) | 20.35 (20.05–20.50) |
| Edit leaf (plx_session scripted.rs), non-incremental | 14.07 (13.56–15.63) | 14.37 (14.15–14.57) |
| Edit leaf (plx_media units.rs), non-incremental | 16.26 (15.59–17.70) | 16.55 (16.37–16.80) |
| Edit leaf (plx_appkit skip_pill.rs), non-incremental | 13.90 (13.71–15.91) | 14.64 (14.44–14.69) |
| Edit leaf (plx_screens clock_readout.rs), non-incremental | 12.20 (12.19–13.42) | 12.92 (12.89–13.48) |
| Edit leaf (app coldstart.rs), non-incremental | 7.26 (7.23–7.98) | 7.50 (7.45–7.63) |
| Edit hub (plx_ui lib.rs), non-incremental | 15.74 (15.60–17.50) | 16.51 (16.44–16.97) |
| Edit leaf (plx_base cbuf.rs), incremental | 9.77 (9.75–10.07) | 9.93 (9.79–9.96) |
| Edit hub (plx_ui lib.rs), incremental | 4.44 (4.34–4.54) | 4.59 (4.51–4.73) |
| Unit suite run (default features) | 43.14 (42.68–44.49) | 43.29 (41.97–44.52) |

Upstream’s unit suite failed its connection-abort fixture in all three rounds (13,484 passed, one failed, 120 ignored). Integration passed all three rounds (13,611 passed, zero failed, 122 ignored); the deterministic local connection-abort fixture is included. The unit timing row therefore compares different result sets and is not a speedup claim. Both ARM timing rows were skipped because neither tree had a tvdev staticlib staged; the separately required stable ARM build remains the target-build evidence. No environmental warnings were emitted; the JSON retains load and swap samples. Small changes inside the reported ranges are measurement noise.

### Final committed-tree gates and desktop replay stall

On `51ae9390a`, the full `make check` completed successfully with a clean tree
before and after. The media hostsim result was `test result: ok. 2435 passed;
0 failed; 105 ignored; 0 measured; 0 filtered out`; ignored cases are not claimed
as exercised. The actual bundled host-FFmpeg tier separately passed its container
probe and all 43 selected native-library cases, including image subtitles and
selected-version DTS-core routing. Shipping-feature compilation passed as well.

The final replay attempt exposed a host presentation stall: the first Settings
fixture timed out at 300 seconds. A two-second stack sample stayed in
`Cocoa_GL_SwapWindow` → `SDL_WaitConditionTimeoutNS` → `_pthread_cond_wait`.
A temporary macOS display-awake assertion did not release that existing context;
the following fixture did complete. This identifies a display-swap wait, not a
Plex request or a changed recording. Desktop replay now disables that physical
refresh wait because its clock comes from the recording. Live/recording boots
and the TV retain their existing policy. The recordings and acceptance budgets
are unchanged; the corrected replay still requires a fresh result.

## Final local acceptance — 2026-11-16

Executable source is committed at `027bed322` on `cx-upstream-integration`.
The final full `make check` passed on that clean tree, which remained clean after
completion. Shipping compilation with no default features and both playback
backends passed. The rebuilt committed simulator passed all six replay modes:
three fixtures, zero failures, zero presentation/input/result/landing/effect/focus/
hit differences; the Settings, filmography and Home fixtures graded 1,210, 1,109
and 294 frames respectively in each mode. No recordings or tolerance budgets were
changed for the desktop presentation correction.

The actual host-FFmpeg checks passed on `51ae9390a` (the same media/feed code as the
final executable): one real container-probe test and `test result: ok. 43 passed;
0 failed; 0 ignored; 0 measured; 2213 filtered out`. The final full hostsim media
suite reports `test result: ok. 2435 passed; 0 failed; 105 ignored; 0 measured;
0 filtered out`. The ignored cases are not part of these passing claims.
The build comparison above predates only the desktop replay pacing correction
and its report; no build configuration or module layout changed afterward.

### Preserved behavior and evidence

| Requirement | Final disposition and local evidence |
|---|---|
| Compare overlapping implementations before accepting upstream | Detailed DV/version/routing comparisons above; retained CX failure semantics and accepted UX while adapting to upstream module boundaries. Original stable history remains available. |
| Startup kit and four enhancements | Companion/coordinator, cancellation/countdown, worker receipts, recovery, DTS, reversible privacy, Rakuten and USB Ethernet Remap preserved; controller/lifecycle/packaging regressions pass. Toolkit identities and pinned payload are present in the private stable package. |
| DTS readiness and core routing | Late, request-scoped readiness/capability decisions, bounded inspection and retry behavior, selected-file/audio-ordinal evidence; real FFmpeg selected-version MDE case passes. No receiver-output claim is made. |
| Dolby Vision | CX strict P7-to-8.1 eligibility, declaration agreement, metadata preservation and atomic failure retained with fixtures; upstream active-area repair is not enabled and automatic HDR10 downgrade remains report-only for CX. No FEL reconstruction claim. |
| Version and track UX | Accepted Play/hold-Resume chooser, chevron/hint, scoped Part-ID memory, explicit resume confirmation and cancellation; Home recall and missing-file refusal regressions, per-file pre-play track tests and synthetic simulator inspection. |
| Low/High buffering | Captured engine policy, original startup prime, 10/1 versus 40/4 MiB A/V queues, 40/80 MiB image-caption store; regression tests cover retention and retired producers. Text captions use the newer bounded ASS store as documented. |
| Chapter/seek behavior | Stable library build-ID gate and CX segment path, native-position landing fence, frame-clock recovery and late-audio handling retained with regressions; firmware runtime acceptance still requires the TV. |
| Enhancements and diagnostics UX | Account-menu entry, feature toggles/status guards, DTS reboot warning, Advanced controls, localized copy and debug text off by default; synthetic simulator captures inspected at the checkpoints above and final renderer replays pass. |
| Dolby Vision badge | Original SVG, source-format guard, proportional sizing and accepted cap-band alignment restored; draw/layout tests and inspected synthetic screenshot. |
| Stable release packaging | Actual ARM release package passes identity, feature, trigger, asset, ELF provenance and exact private-payload hash assertions. FPS drawing is gated by `devtools`, excluded by the verified release feature set. |
| Offline compatibility | Source boundary review plus the final packaged ELF graded against cached firmware inventories; no new device qualification is inferred. |
| Preserve household installation and rollback | No deployment, TV command, main merge or push. Stable branch remains `7ac94aae`; rollback IPK hash still matches the value recorded above. |

### Final private artifact

Built with `FLAVOR=stable RELEASE=1`, private CX packaging enabled and the pinned
activator input. All packaging assertions passed, followed by:
`PASS actual IPK: 7 linked ELF files verified; 8 private activator ELF files hash-pinned`.
The archive's app binary exactly matches the stripped packaging stage and contains
`PLX_AUDIO_PREPARATION_V1`. Identity is `com.beb.plxnative`, title `PlxNative`,
version `0.10.0`, with release features `play-uri,play-feed` and no developer
trigger surface or FPS overlay. This is a local private candidate, not a published
upstream release; inherited upstream release notes are not this fork's acceptance
report.

Artifact: `pkg/com.beb.plxnative_0.10.0_arm.ipk`.
SHA-256: `47cf688fa0bd5b6e4687fd8e9231bb6d90f71e19b3b962aa2ad7cb4228cda447`.
A second private copy and gate logs are retained in `/tmp/plx-cx-release-027bed322/`;
that temporary directory is not an archival backup. Build warnings are the pinned
compiler's existing `neon`/`soft-float` target-feature warnings, not failed gates.

Final offline loader results: available inventories 3.4.0 through 11.2.0 resolve;
1.2.0, 1.4.0 and 2.2.3 lack symbols. The gate minimum was 4.4.2 and passed. This
checks imported libraries/symbols, not playback, firmware private offsets or panel
output. The source compatibility review above remains the separate evidence for
those boundaries.

Local scope is complete. Before any install, obtain current device authorization,
back up installed state as well as the package, and perform the device acceptance
list above. Initial audio silence and USB deep-standby/Wi-Fi wake remain unresolved
research; this migration does not claim to fix them. No flash patching was done.


### First TV installation and version-hold regression

The owner authorized installing the stable integration package after the old IPK,
installed application, enhancement state and private DB8 settings were backed up.
The installed candidate binary matched the packaged hash. The owner confirmed
that the app runs and DTS works; this does not qualify all playback paths.

The owner reported that the version arrow/hint appeared but choosing a version did
not work. Comparison with `cx-media-versions` found that integration had restored
upstream's non-holdable hero group while retaining CX's `PressHold` handler. The
new `cx_multi_version_play_group_accepts_remote_holds` regression failed with
`Control` instead of `Card`. Restore the shared press machine's holdable group for
multi-version titles, keeping ordinary controls for zero/one version. The earlier
selection-unit and simulator acceptance did not cover this input-policy seam.

Commit `442c013fe` passed `make check` and `make check-nodef`; the screen suite
reported `test result: ok. 2186 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`.
The private stable release passed all packaging assertions and the actual-IPK
ELF gate. After the owner authorized installation, the installed binary matched
the packaged hash and launched with `features=release`. The owner confirmed
that holding OK opens the version chooser correctly and chose to keep this build
for extended stability testing. Broader stability acceptance remains pending;
no main merge or push was performed.


### Accepted build and main promotion — 2026-11-29

The owner reported stable use of the integration, accepted the restored audio-track
name/details layout, and tested the detail artwork reveal and focused-title preload.
The final accepted executable source is `a9552fa3c`: ready artwork no longer waits
for detail metadata, episode stills use the same key before and after metadata, and
cold artwork retains the owner's chosen 250 ms allowance. The owner confirmed that
this version works well and authorized promoting the accepted integration to main.

The full host gate and shipping-feature check passed on that clean commit. The
screen suite reported `test result: ok. 2189 passed; 0 failed; 0 ignored; 0 measured;
0 filtered out; finished in 31.83s`. Synthetic simulator cases showed a ready logo
and a stable text fallback for a slow logo. Stable ARM packaging and actual-IPK ELF
assertions passed; all 119 installed files matched the package and the newly launched
process reported `features=release`. These checks are not a measured TV latency or
frame-rate claim. Current and previous private IPKs, installed-app backups, and
private DB8 snapshots are retained locally outside tracked source.

The promotion branch reconciles main's older squash `d7a0ef197`, whose tree exactly
matches historical `20649e072`, without changing the accepted source tree. Current
status prose is updated separately. The benchmark table and source compatibility
review above remain the evidence for the underlying upstream port; the subsequent
audio/artwork changes do not change build configuration, module layout or native ABI.
Initial audio silence and USB deep-standby/Wi-Fi wake remain separate research.
