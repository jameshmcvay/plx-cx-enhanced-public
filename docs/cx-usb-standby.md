# CX USB Ethernet during standby

Observed on the owner's OLED55CX6LA, firmware 04.64.00, with the ASIX AX88179A
adapter using `ax88179_178a`. These results concern this set and firmware.

## Baseline observation, 2026-11-01

After a normal power-off request, both USB Ethernet and Wi-Fi remained reachable
for approximately 5 minutes 51 seconds. They then stopped responding together.
The owner heard the TV's relay and saw the adapter LEDs go out.

LG's power log recorded `Active → Active Standby`, followed by
`Active Standby → Suspend` with reason `pnwashDoneOff`. The kernel recorded
`PM: Preparing system for sleep (mem)` and suspension of USB device `4-1`.
After remote-button wake, the boot identity was unchanged: this was system
suspend/resume, not a full reboot. The log identifies a panel-maintenance
completion transition; its timing is not a fixed USB timeout.

The adapter's runtime power control was already `on`, with no runtime-suspended
time. This rules out ordinary runtime autosuspend as the explanation for this
observed shutdown. Kernel documentation distinguishes runtime autosuspend from
system suspend: [`power/control=on` still allows system suspend](https://docs.kernel.org/driver-api/usb/power-management.html).

## Reversible USB wake experiment

A read-only `ETHTOOL_GWOL` query reported magic-packet wake supported and already
enabled (`supported=0x21`, `enabled=0x20`). USB device and root-hub `power/wakeup`
were both `disabled`. A second trial temporarily enabled those two settings,
without changing LG power policy, Quick Start+, or panel maintenance.

Both interfaces became unreachable about 11 seconds after standby in that trial.
After 30 seconds continuously unreachable, three USB magic packets were sent;
neither interface returned within the following 90 seconds. A subsequent Wi-Fi
Wake-on-LAN attempt also timed out. This did not establish working remote wake
through deeper standby. No observer was present to confirm LED/power state in
this second trial; ping failure alone does not measure USB voltage.

The TV subsequently returned with `PowerOnReason=remoteKey`, not evidence of
a delayed magic-packet wake. The original wake settings were restored from the
private backup, and both were verified `disabled` after a full reboot.
No persistent wake tweak was installed. Avoid suppressing `pnwashDoneOff` or
keeping the whole TV awake merely to maintain USB power.

The [Wi-Fi wake follow-up](cx-wifi-wake.md) identifies LG's Ethernet-first wake
selection and records a RAM-only comparison that enabled the Wi-Fi driver's WoW
path. Network wake still failed in that comparison; it is not a working fix.

## Remap recovery limitation

After the first suspend/resume, the USB interface kept its device path and driver
but received a different kernel interface index. The remap controller refused the
old identity-bound receipt as `recovery_required`. A full reboot cleared the
boot-local receipt and restored a clean setup. The guarded explicit recovery and
opt-in automatic receipt reconciliation described below are local candidates.
The installed helper remains unchanged; automatic repair of missing names or
routes is not implemented.

## Firmware follow-up: external port power path

Read-only investigation used the set's own on-disk kernel
`Image.lz4-4.4.84-219.jcl4tvmr.6`, decoded locally from LG's `LZ4P` block format.
Decoded ARM64 image SHA-256:
`bbfdf09811294676367a9642153830cace3549fe1e906918eab78e3f24ffd328`.
The image base agrees with the live symbol table: `ffffffc000088000`.
No live kernel memory was patched or read for this analysis.

| Evidence | Finding |
| --- | --- |
| Adapter topology | ASIX interface → USB `4-1` → `usb4` → `generic-ehci.2`; PHY `lg1k-usb2phy.2` |
| Internal Wi-Fi topology | USB `5-1` → `usb5` → `generic-ehci.3`; a separate controller |
| ConnMan settings | `WOLWOWLMode=true` already |
| External controller / PHY sysfs | Neither exposes a `power/wakeup` control; device and USB root hub do |
| PHY wake callback | `lg1k_usb_phy_set_wakeup` at `ffffffc00051e1a8` logs that wake setting is unsupported and returns zero without configuring hardware |
| Late-suspend callback | `lg1k_usb2_suspend_late` at `ffffffc00051e720` calls `lg1k_usbphy_set_vbus(..., 0)` after saving registers |
| Registration | `lg1k_usb2_pm_ops` contains that late-suspend callback; the earlier captured kernel log shows `lg1k-usb2phy.2: suspend_late phy` |
| Port power implementation | `lg1k_usbphy_set_vbus` at `ffffffc00051e360` uses the parsed control GPIO, when valid, and writes the requested raw output value |
| Device-tree wiring | `/soc/usb@c3420000/phy@c3420000`: `ctrl-gpios` resolves through phandle 10 / GPIO bank base 88 / offset 2 to **GPIO90**; `ocd-gpios` resolves to **GPIO91** |
| Current signal | GPIO90 is exported, direction `out`, raw value `1`, `active_low=0` |

The PHY registration also installs the unsupported wake callback. The suspend
routine does not consult the adapter/root-hub wake settings before its call to
turn VBUS off. This is a concrete lower-level limitation of the generic wake
experiment, not evidence that a different sysfs wake value will solve it.

The live capture below confirms the GPIO90 writes in this suspend/resume path.
**What remains unproven:** neither the static call nor the GPIO trace measures
USB voltage, or establishes whether the standby microcontroller independently
removes the USB supply after the relay operates. Retaining port power also would
not, by itself, prove Ethernet can wake the SoC.
Do not disable the GPIO globally: the power-control helper has callers beyond
late suspend, and overcurrent handling must remain functional.

### Recorder qualification

The kernel has the `gpio_value` and `gpio_direction` tracepoints even though the
function tracer is disabled. A short live qualification created a private tracefs
mount and isolated trace instance, filtered both events to GPIO90, and captured
`gpio_value: 90 get 1` from a read of the existing signal. It then disabled the
instance, removed it and unmounted the temporary tracefs mount. No GPIO writes,
standby request, playback input or persistent setting change was made.

### Live standby/resume capture, 2026-11-01

An isolated trace instance recorded only `gpio_value` and `gpio_direction` for
GPIO90, with a 64 KiB per-CPU buffer and a 900-second wall-clock bound. A userspace
reader sampled the signal every two seconds; the kernel tracepoints retained the
suspend/resume writes while userspace was frozen. No GPIO values, USB wake
settings, or power policy were changed by the recorder.

| Kernel/trace time (s) | Observation |
| --- | --- |
| 9189.755242 | LG: `Screen Saver → Active Standby`, reason `remoteKey` |
| 9195.197569 | LG: `Active Standby → Suspend`, reason `homekit` |
| 9196.301670 | Kernel: `lg1k-usb2phy.2: suspend_late phy` |
| 9196.301689–9196.301702 | `kworker/u8:2`: GPIO90 `set 0`, direction output, `set 0` |
| 9196.301705 | Kernel: `lg1k-usb2phy.2: vbus turn off` |
| 9196.803269–9196.803274 | `kworker/u8:51`: GPIO90 `set 1`, direction output, `set 1` |
| 9196.803278 | Kernel: `lg1k-usb2phy.2: vbus turn on` |
| 9199.813530 | LG: `Suspend → Active`, reason `localKey` |

The trace retained all 17 recorded events (`entries-in-buffer/entries-written:
17/17`). Its clock excludes deep sleep: the roughly half-second between low and
high is **not** the wall-clock duration of standby. Host probes first saw both
network paths down about 11 seconds after the standby request and USB Ethernet
back about 221 seconds after it. The owner confirmed the adapter LEDs went out
and then manually woke the TV. A Wi-Fi wake attempt overlapped the eventual
manual wake; the recorded `localKey` reason does not establish successful WoL.
The boot identity was unchanged.

This confirms that the external port's PHY driver actively drives its configured
VBUS control low during late suspend and restores it during resume. The matching
driver logs make this stronger than inferring a cause from network loss alone.
It still does not prove that preserving this signal would preserve the upstream
5 V supply or enable network wake.

After resume, USB Ethernet returned as `eth0` with carrier, but its interface
index changed from 8 to 11. The remap helper again reported `recovery_required`;
its receipt was not rewritten or reapplied. The trace process, isolated instance
and temporary tracefs mount were removed, the TV lease was released, and USB
device/root-hub wake settings remained `disabled`.

### Next experiment boundary

Investigate a reversible, per-port way to retain the VBUS control through late
suspend, with firmware identity checks and a defined rollback, before attempting
it on the TV. A userspace loop cannot maintain the signal while userspace is
frozen. Do not replace the shared VBUS helper or suppress all PHY suspend work:
its other callers and overcurrent handling must remain functional. A successful
power-retention experiment would still require separate confirmation of actual
USB power and wake capability. Keep normal TV suspend and OLED maintenance intact.


### Guarded module qualification, 2026-11-01

The inert probe from commit `1e1c5701` passed on the live TV: code fingerprints,
module ABI and PHY identity matched (`id=2`, control 90, overcurrent 91). It was
unloaded and its temporary directory removed; GPIO90 remained high. No power
policy, GPIO value or instruction was changed by that probe.

The next candidate is implemented under `tools/usb-standby/`: a RAM-only module
that loads inert and requires explicit arming. It changes only the identified
late-suspend call and restores it after resume/abort, cancellation or awake
expiry. The live outcome and remaining power-supply uncertainty are recorded below. See
[the tool instructions](../tools/usb-standby/README.md) for qualification gates,
controls and failure cleanup; there is no boot or Plx integration.


### One-cycle retention result, 2026-11-01

Commit `2c1939ec` passed the awake device gate with `retain=0`: inert load,
invalid-command rejection, arm/cancel, unload refusal while pinned, five-second
expiry, explicit pin release, and a fresh stock-code probe after unloading.
Offline checks passed seven Python tests and 1,728 C scope combinations plus
branch boundaries. Both ARM64 module artifacts passed layout, exported-import
and relocation checks. Those host checks do not establish USB power behavior.

The subsequent `retain=1` trial intercepted exactly one external-port suspend
request. The isolated GPIO90 trace retained all seven events, with no low write:

| Kernel/trace time (s) | Observation |
| --- | --- |
| 10656.709235 | Hook explicitly armed for normal suspend |
| 10664.477045 | PHY2 late-suspend callback entered |
| 10664.477051 | Hook skipped PHY2's VBUS-off request |
| 10664.477095 / 10664.477122 | PHY1 and PHY0 still logged their normal VBUS-off calls |
| 10664.970171–10664.970178 | Original resume path wrote GPIO90 high |
| 10665.053095 | Hook restored stock instruction: error 0, installed 0, skipped 1 |

The owner checked later and found the adapter LEDs off; the precise time they
went out was not observed. Both network paths stopped responding about 11 seconds
after the standby request. Manual wake was recorded as `localKey` roughly 40
minutes later, with the same boot identity. The trace clock excludes deep sleep.
The bounded host collector had already expired, so collection and explicit pin
release were completed after that manual wake. Before cancellation, status
confirmed automatic restoration had already succeeded (`armed=0`, `installed=0`,
`pinned=1`, `skipped=1`, `error=0`).

**Conclusion:** the single Linux VBUS-off call was successfully suppressed, but
that did not preserve visible adapter activity or network reachability. This is
not proof that the upstream USB 5 V supply stayed on or went off: GPIO tracepoints
do not measure voltage, and hardware/firmware can affect a signal outside this
instrumented Linux path. Do not promote this experiment into a startup feature.

On resume, the adapter reset, logged `device firmware changed`, disconnected and
re-enumerated. USB Ethernet eventually returned as `eth0` with carrier; its
interface index changed from 14 to 17. This sequence also does not by itself
prove loss of the USB supply. No remap receipt was rewritten.

Both test modules were unloaded, the fresh probe verified stock code, and the
isolated trace instance, mount and temporary trial directory were removed.
GPIO90 was high; USB device and root-hub wake settings remained disabled. The TV
lease was released. No boot hook or persistent setting was installed.

### Next distinction: adapter suspension versus supply loss

The captured kernel's `ax88179_suspend` at `ffffffc0004f7168` (240 bytes) matches
LG's source in the relevant operations: after `usbnet_suspend`, it clears receive
enable in register `0x22`, sets `0x30` in PHY control `0x26`, writes zero to clock
select `0x33`, and stops receive operation with zero in `0x0b`. The captured resume
function restores PHY/clock/receive operation. This is a separate suspend path
that the VBUS experiment deliberately left intact; it is a plausible contributor
to dark LEDs, not a demonstrated explanation of their state in this trial.

A voltage measurement could distinguish actual supply loss from adapter state,
but it is not a prerequisite for continuing firmware analysis or reversible
experiments. The owner explicitly requested continuing without a meter. Trace
adapter/controller suspend, configuration changes and wake signalling on their
own evidence; leave actual port voltage unknown unless measured. Retaining
voltage alone would still not establish Wake-on-LAN support. Keep normal suspend
and OLED maintenance intact in either case.


### Optional measurement and recovery groundwork

A read-only inspection of `/sys/class/power_supply`, `/sys/class/hwmon` and
`/sys/bus/iio/devices` found no exposed devices on this TV. That does not prove
there is no internal voltage sensor, but no usable USB voltage measurement was
found through these standard interfaces. The owner currently has no USB power
meter. Actual voltage during deep standby therefore remains unmeasured; further
power-control patching must not treat dark LEDs as evidence of supply loss.

If a voltage trial becomes available, use an inline USB meter on the same external port,
with the adapter still connected and working before standby. Record voltage
while awake, after screen-off, after the relay/deep-suspend transition, and after
remote wake. Confirm the meter passes data and does not change the adapter's USB
path before comparing with the earlier captures. Let OLED maintenance complete
normally. Measure the stock behavior first, then repeat with the scoped hook
only if needed; a stock-only measurement does not establish the hook's voltage
outcome. A dark or unreadable meter display alone is not a voltage reading.

Independent of voltage, new helper activations can now record a complete USB
fingerprint before a future re-enumeration. A root-only `recover` operation can
reconcile a changed index only when physical path, driver, USB IDs, revision,
serial and MAC still match and the expected topology and routes already exist.
It changes only the helper receipt; normal Restore then works against the new
exact interface identity. Legacy receipts cannot acquire missing provenance
retroactively. See [the companion instructions](../tools/tv-usb-ethernet-README.txt).
The metadata reader was checked read-only on the actual TV before the temporary
recovery qualification recorded below. The installed controller remains unchanged.

The subsequent sections record the fresh-activation/wake/recover/restore and
bounded automatic reconciliation trials. Missing routes or names still need
separate recovery design and qualification. The voltage measurement and resulting
power fix if feasible, independent WoL qualification, and justified startup-kit
integration remain separate requirements.


### Explicit recovery qualification and Restore race, 2026-11-01

A fresh full boot cleared the legacy receipt. Automatic enhancement activation
was temporarily disabled for that boot and the original automatic preference was
restored immediately afterward. The installed controller was stopped only while
the candidate from `f10cfeb8` ran from RAM; its installed payload and boot hook
were not replaced. Fresh activation recorded a complete hardware fingerprint.

Normal standby again dropped both network paths after about 11 seconds. Following
manual wake, the USB interface index changed from 8 to 11. The original strict
status reported `recovery_required`; explicit root `recover` recognised the
matching hardware and returned `active`. It updated only the receipt, leaving
the original name, admin flags and saved route intact for Restore.

The first Restore attempt reported `recovery_required` after returning the
interfaces to their original names. Read-only inspection found both exact
identities, original names/admin flags and saved route present. A guarded retry
then returned `restored`; the receipt was removed and the unchanged installed
controller returned `ready`.

An awake-only diagnostic reproduced the Restore failure twice. The first route
read found no saved route, then `ip route add` failed with `RTNETLINK answers:
File exists`. On the later guarded retry the exact expected route was present.
This demonstrates a route-creation race with another network actor; identifying
that actor specifically as ConnMan is an inference from its ownership of wired
network setup, not process-attribution evidence.

The helper now re-reads routes after a failed add and accepts success only if the
exact expected route is present. Conflicting and absent routes still preserve
the failure; it never uses route replacement. Regression tests first reproduced
the old exception and now cover both the successful race and refused conflicts.
Automatic recovery, supply-voltage measurement and WoL qualification remain open.


The first immediate recheck still refused on the TV: the exact saved route was
absent immediately after `File exists`, then appeared by the later retry. The
candidate now observes for up to five seconds after a failed add, sharing that
settling budget across routes on each interface, without issuing replacement or
repeated add commands. Its journal is cleared only after a fresh final check of
both identities, names, admin flags and saved routes. The delayed-arrival and
replacement-during-restore regressions failed first and pass with this change.


The bounded-settling candidate (`9105fc02`) then passed three consecutive live
awake apply/restore cycles without a manual retry. In every observed failed-add
window, a route for the same destination was present on `wlan0`, not the target
`eth1`. The exact expected `eth1` route became available about 3.08–3.28 seconds
later, and Restore completed after verifying it. No competing Wi-Fi route was
deleted or replaced. This qualifies the reproduced route-transition case; it does
not establish unattended recovery for every suspend/replug topology.


After testing, a final full reboot returned the TV to its unchanged installed
startup flow. The coordinator reached `complete` with all four originally selected
enhancements active/already active and the original configuration intact. The
installed USB helper hash matched its pre-test value; no temporary helper file or
USB test module remained. These fixes are local candidate code, not an installed
startup-kit update.


### Opt-in automatic receipt recovery candidate

The helper now has an experimental `--recover-after-wake` option. It subscribes
to kernel network notifications and opens a bounded observation window; it calls
only the previously guarded receipt recovery after a matching adapter returns.
There is no continuous idle polling and no automatic interface/route mutation.
The installed start script does not enable it. Missing names/routes that do not
settle naturally still require further recovery design and qualification.

A read-only kernel query qualified the notification socket and frame reader on
the CX's Python 2.7: subscription succeeded, a link dump completed with seven
frames, and two data datagrams were recognised. The socket was closed and no
network or power configuration changed. Host scheduling and refusal tests passed;
that read-only check alone cannot establish recovery through a standby cycle.
The device gate below exercises fresh fingerprinted activation, normal
standby/wake, receipt recovery without a root recover command, Restore, and
original-controller rollback. The USB-voltage measurement and independent WoL
gates remain open.

### Automatic receipt recovery qualification, 2026-11-01

Candidate `78ad1238` ran from RAM with `--recover-after-wake`; the installed
payload and startup hook were preserved. Fresh activation saved interface index
8 and a complete hardware fingerprint. Both network paths stopped answering
about 11 seconds after normal standby, then returned after the owner woke the TV
with the remote. No power-retention module or wake-setting change was involved.

The first post-wake status was already `active`, with saved interface index 11.
The controller logged that it had reconciled the returning adapter identity.
The host trial sent no `recover` command: its post-wake requests were read-only
status checks. This qualifies automatic receipt reconciliation for this observed
re-enumeration case, not every possible missing-interface or routing failure.

Restore passed on its first attempt, removed the receipt, and returned both exact
interfaces to their saved original names. The temporary helper was stopped and
removed; the original installed helper passed its manifest/hash check and
returned `ready`. No automatic recovery option has been enabled persistently.

A final full reboot completed the unchanged startup flow with all four originally
selected enhancements active/already active. Original preferences and the
installed helper hash matched; no temporary helper or USB test modules remained.

This result establishes neither retained USB voltage nor working WoL. A physical
voltage measurement is still needed to distinguish supply loss from adapter
suspension; the LED observation cannot settle that distinction.

### Controller reset and adapter configuration diagnosis

Further analysis proceeded without a voltage measurement. The captured kernel's
`ehci_pdata` at `ffffffc0018034f8` has flags byte `0x46`. Its actual
`ehci_platform_probe` tests bit 6 at `ffffffc000542178` and sets the private
reset-on-resume byte. `ehci_platform_resume` passes that byte to `ehci_resume`,
whose forced-reset branch calls `usb_root_hub_lost_power` and resets the controller.
This policy does not measure port voltage: a reset/lost-power software path is
therefore not proof that the physical supply disappeared. The published source
baseline uses a different bit position; the captured instruction/table pair is
the authority for this firmware.

`usb_reset_and_verify_device` can report `device firmware changed` for differing
device/BOS/configuration/serial descriptors or certain failed descriptor reads.
That message alone does not prove firmware was updated. Five existing dynamic
debug sites in `hub.c` were temporarily enabled for configuration/serial checks
and reset-resume retry. Their original flags were saved and restored exactly;
the private debugfs mount and recorder were removed after each trial. No driver
patch, network-policy change or power hook was used.

The first recorder expired during the long standby and restored flags before
asynchronous USB resume finished. It cannot exclude any descriptor branch. A
repeat with a 30-second post-wake grace captured the complete sequence. The
configuration/serial failure diagnostics did not appear; the earlier device/BOS
comparisons remain candidates, not an identified byte difference.

The repeat did reveal a concrete configuration transition:

| Kernel time (s) | Observation |
| --- | --- |
| 731.026779 | Adapter reset on wake |
| 731.228347 | Descriptor comparison reports `device firmware changed`; logical disconnect follows |
| 731.846480 onward | Old ASIX driver accesses configuration 2 interfaces `4-1:2.0` and `4-1:2.1`; repeated control-transfer errors `-32` |
| 735.258422 | Another USB disconnect; both temporary network interfaces are removed |
| 736.006714 onward | Adapter re-enumerates and eventually binds as configuration 1, `4-1:1.0` |

ASIX's [official driver](https://github.com/ASIXElectronics/asix-usb-nic-linux-driver/tree/42feb1252fe0669845a8d6714bcc77bfc19eea1d)
provides directly relevant compatibility handling: `ax_probe` refuses to bind a
non-1 configuration and requests configuration 1 first. Its
[`50-ax_usb_nic.rules`](https://github.com/ASIXElectronics/asix-usb-nic-linux-driver/blob/42feb1252fe0669845a8d6714bcc77bfc19eea1d/50-ax_usb_nic.rules)
also selects configuration 1 for this USB product. LG's older driver lacks that
probe guard. The manufacturer driver additionally has distinct AX88179A
system-suspend/resume operations, rather than the older AX88179 register sequence.
These are leads for targeted compatibility work, not proof that replacing the
whole driver will preserve standby power or enable WoL.

Read-only inspection found no rule mentioning this USB vendor, the ASIX driver,
or `bConfigurationValue` in the TV's standard `/etc`, `/lib`, `/usr/lib` and `/run`
udev rule directories. Next: qualify a temporary, adapter-specific
configuration-1 correction before considering broader driver changes. Preserve
the original rule/policy and exact device identity; do not write adapter
flash/eFuse or disable controller resets on this evidence.

After both diagnostic trials, a full reboot completed the original startup flow
with all four selected enhancements active. The installed USB helper hash and
saved preferences were unchanged, with no temporary helper or test modules.
Both recorders had already verified exact debug-flag rollback and removal of
their debugfs mounts and temporary files before that reboot.

### Temporary configuration rule trial

Candidate `b1cda485` staged an exact-port/serial/USB-ID rule in the TV's tmpfs
`/run/udev/rules.d`. The rule acted only on USB-device add events in a non-1
configuration; it did not trigger existing devices or replace any installed
driver/helper. Twelve host refusal/audit tests passed on the committed tree.

The TV entered normal standby and both network paths stopped responding after
about 11 seconds. After manual wake, the udev capture contained the trial marker,
proving that the rule matched. It did **not** prevent the bad bind sequence:

| Kernel/event time (s) | Observation |
| --- | --- |
| 470.247019 | USB controller resets the adapter |
| 470.449125 | Descriptor mismatch leads to the first disconnect |
| 470.626814 onward | New enumeration; old driver still operates on configuration 2 |
| 474.571078 | Second disconnect |
| 474.575437 | Completed udev add event carries the configuration-rule marker |
| 475.316757 onward | Adapter returns in configuration 1 |

Both the baseline and rule trial had two disconnects and extensive register
errors. The rule trial still logged 120 configuration-2 driver lines. These
single captures do not establish a performance improvement; the proposed
userspace rule is ineffective at preventing early driver binding and must not
be promoted into the startup kit.

LG's `generic_probe` chooses and sets a USB configuration, registering its
interfaces and allowing drivers to bind. Its later `usb_notify_add_device` call
is a separate in-kernel notifier, not the udev event source; hooking that notifier
would also be too late to prevent the initial bind. The observed udev rule did
not win that race. The next candidate needs an earlier configuration-selection
or driver-bind guard, with firmware ABI and rollback qualification; another
udev ordering tweak is not a demonstrated fix.

The trial removed its exact rule, reloaded udev, stopped its event monitor and
removed its temporary files. Final USB configuration was 1. The installed remap
helper's stale receipt was handled separately by a normal full reboot.
That reboot completed with all four selected enhancements active, the original
preferences and installed helper hash unchanged, and no temporary helper or
kernel test module present. No configuration rule was installed persistently.

### Early ASIX probe guard: lifecycle passes, recovery does not

Candidate `012036f1` wraps only the qualified ASIX probe using normal driver
unregistration/registration APIs. It preserves the stock suspend/resume callbacks
and patches no kernel instructions. The completed awake gate used `correct=0`:
inert load, invalid-command rejection, armed-unload refusal, explicit cancellation,
five-second expiry, pin release, and inert stock-callback requalification all
passed. USB carrier returned after each awake registration transition.

The first harness incorrectly treated `enabled=0` as completed restoration.
Restoration disables correction before it unregisters/re-registers the driver;
the harness raced that operation and received `EBUSY`. A subsequent capture
verified successful restoration and unload. The corrected repeat waited for
`changed=0`, `registered=1`, and `error=0` as well, with bounded `EBUSY` retries,
and completed all checks. This was a harness failure, not a successful first run.

Before the corrected repeat, an ordinary wake exposed another state: USB Ethernet
was reachable as `usb0`, using `cdc_ncm` in configuration 2 with three advertised
configurations. Wi-Fi had no IP address. No experimental module or trial directory
was present at that point. The earlier registration tests had restored the stock
callback table but had not restored its position in the driver list. LG's source
baseline adds registrations at the tail (`drivers/base/bus.c:bus_add_driver`),
and device attachment visits drivers in list order. Changed order is therefore
the supported explanation for CDC winning the bind; callback requalification
alone does not prove original probe precedence. A normal reboot restored ASIX,
configuration 1, `eth0`, Wi-Fi, and the original startup enhancements before the
repeat gate.

The subsequent `correct=1` standby capture showed:

| Kernel time (s) | Observation |
| --- | --- |
| 208.566 | Guard armed, forwarding the existing configuration-1 probe |
| 219.545 | Main-kernel device suspend begins |
| 221.618 onward | Existing ASIX resume path reports register-transfer errors |
| 225.017 | ASIX transmit queue watchdog fires |
| 226.819 | Descriptor mismatch and logical USB disconnect |
| 227.735 | `cdc_ncm` binds configuration 2 as `usb0` |
| 230.857 | CDC reports its network link connected |

Both network paths returned. The guard remained enabled with `attempts=0`,
`queued=0`, `refused=0`, `forwarded=1`, and `error=0`: the correcting branch was
never reached. This is not evidence that early configuration correction works.
It also does not eliminate the old driver's resume errors, which happen before
the new enumeration. No retained-power or WoL claim follows from this capture.

During rollback, a scoped sysfs write selected configuration 1 over the Wi-Fi
control path. ASIX bound as `eth0`, but carrier did not return within 30 seconds.
The driver reported register `0x0040` read errors (`-32`). Explicit cancellation
then restored the stock callback and re-registered ASIX; another 30-second wait
still had no carrier. Carrier failure must not prevent callback restoration:
the host finished cancellation, verified `changed=0`, `registered=1`, `pinned=0`,
and `error=0`, unloaded the guard, and loaded/unloaded the inert probe successfully.
Both temporary modules and the trial files were removed before the final reboot.

Consequently neither a successful bind nor configuration 1 alone is a sufficient
recovery check. Any next candidate must verify carrier, address/route recovery,
driver identity and remap reconciliation. Investigate the AX88179A-specific
initialization and system-resume differences before promoting a configuration
rule or this guard; this trial does not identify the exact missing register
sequence. The working CDC fallback is another separately testable recovery path,
not yet a qualified replacement for the current remap.

The final normal reboot restored ASIX/configuration 1 with carrier up on `eth0`.
All four originally selected startup enhancements completed; preferences and
the installed USB helper hash matched the baseline. No temporary helper or any
of the four USB investigation modules remained. The kernel boot UUID happened
to remain identical across the observed uptime reset, so UUID equality alone
must not be used to distinguish standby from this TV's reboot path.

The pinned manufacturer source provides the next concrete comparison:
`ax88179a_772d.c:ax88179a_system_resume` checks/enables PHY power, selects
`AX_FW_MODE_179A`, and calls the chip's `hw_init`. Its bind path also explicitly
selects that mode. This identifies a comparison target but does not isolate
which operation failed on the CX. A reversible implementation still needs
qualification.

### Parked recovery milestone: qualify the working CDC path

ASIX's [AX88179A product documentation](https://www.asix.com.tw/en/product/USBEthernet/High-Speed_USB_Ethernet/AX88179A)
explicitly supports Linux's native CDC-NCM driver. The
[driver author's AX88179A hardware-support patch](https://lists.openwall.net/linux-kernel/2026/09/14/2127)
implements a separate bind, PHY/MAC setup, interrupt handling and packet path.
This supports treating the observed CDC link as an intentional supported mode,
and argues against transplanting a single newer-driver command into the old
driver. It does not establish that LG's CDC implementation is reliable over
repeated standby, or that it keeps USB power available.

The local remap helper now has a default-off, root-provisioned
`--allow-cdc-remap` experiment for a fresh, already-working CDC interface on the
observed port. It preserves the original `usbN` name and routes for Restore.
Its normal startup and ASIX recovery behavior remain unchanged. In particular,
it refuses to adopt an outstanding ASIX receipt with changed driver/path/name;
automatic migration is not implemented by this option.

If resumed, this recovery trial has a narrower success condition than USB power retention:

1. Restore the original remap completely before arranging a CDC presentation;
   retain a Wi-Fi control path and bounded rollback for any separate driver
   selection experiment. Do not discard an interrupted journal.
2. Capture CDC identity, configuration, carrier, addresses and routes. Apply the
   temporary CDC-enabled remap, confirm LG reports wired connected, and measure
   a fixed test download against an ASIX baseline without Plex-account writes.
3. Restore and verify original names, identities, admin flags and saved routes;
   remove the temporary helper and return to the installed startup configuration.
4. Only after those checks pass, qualify repeated standby and recovery. A new
   automatic transition from an existing ASIX receipt needs its own transaction
   and rollback tests. A successful fresh CDC remap does not prove that transition.

Keeping USB power available through deep standby and enabling WoL remain separate
open outcomes. No CDC helper, driver-selection policy or mode command has been
deployed as part of this local preparation.


## Current priority: retain USB power through standby

The owner's requested outcome is power retention during standby. The CDC/remap
work above is parked: successful recovery after wake does not satisfy that
outcome. The investigation now follows the complete standby path, with OLED
maintenance and normal power-on behavior preserved. A USB voltage meter is not a
prerequisite for further firmware analysis; physical voltage remains unmeasured.

### Standby control flow recovered from this firmware

The following combines decompilation of the captured userspace binaries,
disassembly of the captured kernel, the live device tree, and the existing
standby logs. It is a control-flow map, not a successful retention experiment.

| Stage | Evidence and behavior |
| --- | --- |
| Screen-off / active standby | Existing logs show `Active → Active Standby`, followed later by `Suspend`. In the long observed cycle, the latter transition followed `pnwashDoneOff`; it is not a fixed USB timer. |
| Suspend request to MICOM | `tvpowerd:PowerStatesMgr::setDeviceSuspend` calls `AServicePower::setDeviceState` with state 3 and mode `off`. That branch sends `powerStatus=suspend`, `real=1`, and the reason to `com.webos.service.micomservice/requestInstantControlCommand`. |
| MICOM service preparation | `micomservice:Controller::requestInstantControlCommand` maps `suspend`/`off` to command state 7. `mw_Set_InstantControlCommand` first sets the instant-kernel timeout to `0x28`, reads/applies `UartBaudRate`, stores `LastPowerSaveStatus`, records the reason, and sends the command. The timeout's units are not established here. |
| MICOM transport | `libmicom_power:micom_power_Set_InstantControlCommand` sends four bytes through `micom_write`: command `0x26`, state 7, the reason byte, and the real-suspend byte. The captured `libmicom_cmnio:micom_write` calls `HAL_UCOM_WriteCommand`, which separates the first command byte from the remaining three payload bytes and calls `UCOM_KADP_Write`. `UCOM_KADP_CtrlWrite` uses ioctl `0x4028750a`; the controller interpretation is now traced separately below. |
| Actual Linux suspend entry | `tvpowerd:PowerStatesMgr::stateSuspendReady` opens `/dev/lgib` and issues ioctl `0x6901`. The captured kernel's `lgib_ioctl` at `ffffffc0000f0920` handles that exact command by calling `pm_suspend(3)` (suspend-to-RAM). This identifies the entry point without assuming that `sleepd` or a `/sys/power/state` write drives this TV. |
| Device shutdown | Existing kernel logs show the adapter's system-suspend callback, followed by controller/PHY and late/noirq callbacks. The external USB PHY's VBUS-off call is the already-qualified GPIO90 path; the ASIX callback also disables parts of the adapter. |
| UCOM late suspend | The captured kernel's `UCOM_DevSuspend` immediately returns zero. `o20_ucom_suspend` reads/logs the disable flag and returns zero. These two callbacks contain no supply-switch operation; this does not establish what the previously sent MICOM command does. |
| CPU / secure-firmware handoff | `lg1k_pm_enter` enters CPU and cluster PM and calls `cpu_suspend`. `lg1k_cpu_suspend_finish` calls PSCI CPU_SUSPEND with power state `0x01010000`. The TV's live PSCI device-tree method is `smc`, so the handoff uses a secure monitor call. The captured Linux image does not contain the subsequent secure-firmware implementation. |
| Return or failure | `stateSuspendReady` resumes execution after the ioctl returns and queries the MICOM power-on reason. Its error path explicitly logs that a failed suspend will be followed by key-timeout power-off. Blocking the ioctl is therefore not a demonstrated safe way to retain USB power. |

The published LG kernel baseline helps interpret the names, but the actual kernel
is authoritative. For example, the published `lgib_suspend_to_ram` includes an
autosleep lock, whereas this captured `lgib_ioctl` directly calls `pm_suspend`.
Do not transplant source behavior without checking this build.

The captured NYX `system_suspend` backend tries `/usr/sbin/suspend_action` and
otherwise sleeps briefly. Read-only checks found neither that action nor
`/usr/sbin/resume_action` on this set. The concrete `/dev/lgib` call above is the
useful path to follow; the generic backend alone is not evidence of the TV's
actual suspend sequence.

### What remains to resolve

The next layer is recorded in [the controller and secure-firmware analysis](cx-standby-controller.md).
Both installed MICOM copies match the analyzed image. Command `0x26` with
`real=1` queues state 7; other values queue state 2. The matching secure-firmware
archive contains the CPU-to-controller handoff and the controller contains timed
GPIO shutdown actions. None of this establishes USB supply retention yet.

1. Match the controller's timed GPIO outputs to the external USB regulator and
   its upstream supply. Its GPIO numbering is separate from Linux GPIO90. Do not
   treat `real=0`, a Wi-Fi wake setting, or an unimplemented command name as an
   external-USB retention control.
2. Establish the selected secure-firmware platform parameters. Partition metadata
   now selects the installed slot matching the analyzed archive; that does not
   by itself prove which runtime platform branch executes. Identify whether a
   supported supply policy can retain external USB independently of the SoC's
   power-domain shutdown.
3. Examine how active-standby policy, Quick Start and panel-maintenance completion
   select this path. A supported retention policy would be preferable to bypassing
   the state machine. Keeping the main system awake must be identified as a
   different power state, with its power cost, rather than called deep-standby
   retention.
4. Design the next bounded, RAM-only experiment from the identified control point.
   Preserve panel maintenance and overcurrent protection, verify restoration, and
   distinguish supply retention, adapter suspension and network wake as separate
   outcomes.

The earlier GPIO-retention trial suppressed the PHY's off write but did not keep
the adapter visibly/network-active. That result neither proves a physical rail
cut nor rules out another retention policy. No standby policy, firmware, MICOM
setting or driver was changed during this control-flow investigation.

Additional captured-binary fingerprints (SHA-256):

- `tvpowerd`: `6659e7da757d37a85c74daf4582783ee126f58a130d39cebcec3b79cb39661e3`
- `micomservice`: `d51840e61f3f21591daf85d72b6d82e3329bda0e9937a63a8550c3ffe66bc9ad`
- `libmicom_power.so.1.0.0`: `a66cd4234f364f076673f0256c561bc39c34b052dd35bee7aeae38cb1fb12a72`
- `libmicom_cmnio.so.1.0.0`: `c05342f8c61e0e4e1a1a8076c7d11e8695a2415c2a4b9a66c4fa3d74c2ae5ba0`
- `libhal_ucom.so.2.0.1`: `b6336ce5c61a2753f368c245fc47c3f276763b8cbf6fb1add68039c9175650f3`

Vendor binaries, decompilation listings and device identifiers remain in the
private local lab; none are copied into the repository.

### Combined VBUS and adapter-power comparison

On 2026-11-01 the three-site `cx_usb_hold` build completed a controlled comparison
on the pinned CX firmware. Module SHA-256:
`c7e66cf5fbbb46058ec0c9aa4dad5acbd6933900954ee1a45a196e49efcb109c`.

Before standby, the awake gate passed inert load, invalid-input rejection,
arm/cancel, armed-unload refusal, short expiry, explicit pin release and stock
code requalification. Mode 2 was also loaded inert and unloaded. The host policy
and transaction tests, captured-kernel audit and ARM module/import/relocation
audit passed before these device runs.

| Observation | Forwarding baseline | Combined retention |
| --- | --- | --- |
| Parameters | `retain=0 adapter_mode=1` | `retain=1 adapter_mode=2` |
| ASIX PHY / clock hook entries | 1 / 1 | 1 / 1 |
| Omitted VBUS / PHY / clock writes | 0 / 0 / 0 | 1 / 1 / 1 |
| GPIO90 low writes in isolated trace | Two writes of 0 | None |
| Owner's standby observation | Adapter lights went out | Adapter lights went out |
| Both ping paths first observed down after power-off | About 351 seconds | About 11 seconds |
| Normal suspend/resume, same kernel boot | Yes | Yes |
| Restored instructions / restoration errors | 3 / 0 | 3 / 0 |
| Final adapter configuration / carrier | 1 / up | 1 / up |

The baseline power log reports `Active Standby → Suspend` with reason
`pnwashDoneOff`, accounting for the long pre-suspend delay without shortening
panel maintenance. Both cycles entered Linux `mem` suspend and returned after
remote wake. Ping loss is not evidence of USB power loss: the CPU sleeps too.

In the combined cycle the kernel logged all three omissions before late/noirq
suspend. Resume restored the stock instructions automatically; explicit cancel
then verified restoration and released the module pin. Both modules, temporary
files, isolated trace instance and mount were removed, and the TV lease released.
No driver registration order, startup helper, persistent setting or firmware was
changed. The adapter still disconnected/re-enumerated after wake; the combined
capture initially saw carrier down, followed by a separate read-only check
confirming configuration 1, stock ASIX binding and carrier up. Recovery was not
instantaneous and is separate from retention.

**Conclusion:** omitting these three specific shutdown requests is insufficient
to keep the adapter visibly active through standby. The result removes the
unexecuted-hook and explicit ASIX PHY/clock-powerdown explanations for this
comparison. It does not prove voltage loss, exclude USB suspend behavior inside
the adapter, or establish that retention is impossible. Continue mapping the
controller/secure-firmware power sequence and upstream supply policy; do not
integrate this hook into the startup kit as a fix.
