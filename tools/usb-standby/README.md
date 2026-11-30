# CX USB standby investigation

This directory contains qualification tools and an **experimental, one-cycle
RAM-only hook**. It is not an installed enhancement or a proven USB power fix. The observed behavior and
firmware evidence are in [the standby record](../../docs/cx-usb-standby.md).

## Read-only Wi-Fi wake diagnostic

`wifi_wake_reason.py` queries only the qualified MT7668 driver's cached wake
reason. It bypasses the supplicant wrapper which hides the reply, checks the
ARM32 userspace/kernel/module identity, and makes no policy or file writes.
It is Python 2.7 compatible and can be supplied to `python -B -` through SSH
stdin, without copying a script onto the TV. Hold the TV lease during initial
device qualification and confirm reachability first: lock acquisition can
automatically send wake packets if the TV is unreachable.

The parser and host refusal checks run with:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/usb-standby -p 'test_wifi_wake_reason.py' -v
```

The direct ioctl is **not yet device-qualified**. A recorded reason is numeric;
no event meanings are assumed. An empty cache does not prove a power cut or
failed packet delivery. See [the Wi-Fi investigation](../../docs/cx-wifi-wake.md)
for binary provenance, ABI evidence and the next bounded trial.

## Configuration-selection experiment

`config_trial.py` is a separate userspace experiment, with no kernel hook. Run it
as root under the TV lease with the qualified adapter's sysfs port as its sole
argument. It requires the pinned CX kernel, USB IDs `0b95:1790`, revision `0200`,
a safe serial string and an initially working configuration 1. It writes one
rule under the verified tmpfs `/run/udev/rules.d`, matching that exact port,
serial and IDs. On a later USB-device add event in another configuration, the
rule selects configuration 1 and attaches an event marker. It does not trigger
existing devices, install a driver, change wake policy, or write adapter flash.

The experiment records USB udev events and before/after kernel logs under the
root-only `/tmp/plx-usb-config-trial`; these contain private hardware identifiers
and must not be committed. Wait for `ready.json` before normal standby. After
wake, create `stop` in that directory. A 900-second wall-clock expiry also ends
the experiment. Both paths allow 30 seconds for asynchronous USB resume before
removing the exact rule and reloading udev. Sleep can defer cleanup until wake.
Check `rollback.json` and `finished.json`, rule absence, and normal network
operation before deleting the capture. A changed rule is deliberately left for
inspection; do not overwrite another actor's content during cleanup.

This does not repair the installed remap helper's stale interface receipt. Keep
that separate: a final normal reboot restores a clean startup when testing with
the old installed helper. No startup-kit integration is part of this trial.
Host refusal tests are `python3 -m unittest discover -s tools/usb-standby -p
'test_config_trial.py' -v`; only a real wake capture can establish effectiveness.

**Live result:** the rule matched on the CX, but the old driver had already bound
configuration 2 by then. Both baseline and trial had two disconnects and repeated
register errors before returning to configuration 1. Rule removal/reload and
capture cleanup passed. Retain this tool as a reproducible negative experiment;
do not enable it in the startup kit as a fix. See the standby record for timings.

`cx_usb_config_probe.c` is the next **inert qualification module**, not a fix. It
checks the captured USB registration/probe/configuration APIs and their struct
layouts, verifies the stock ASIX callback table and absence of dynamic IDs, and
requires exactly one matching adapter on port `4-1` with one bound interface in
configuration 1. It refuses other bound devices. It never calls registration,
unregistration or configuration-changing APIs. Unload it immediately after
collecting its result. A pass would qualify only those reads, not a future
probe guard's registration lifecycle or standby behavior.

`cx_usb_config_guard.c` is the explicitly armed candidate. Loading is inert.
`control=arm` unregisters the qualified stock ASIX driver, drains probes, wraps
its probe callback while unregistered, then registers it again. This briefly
disconnects/reconnects the adapter. The original suspend/resume and data-path
callbacks remain intact; no kernel instruction is patched. All registration
changes serialize with system suspend through the qualified `pm_mutex`.

With `correct=1`, only the saved root hub, port, USB IDs/revision and serial may
request configuration 1 before stock probing. Other devices and configuration 1
go straight to the stock probe. The kernel owns the asynchronous request and
device reference; the incorrect probe returns `-ENODEV`. At most eight requests
are allowed per arming. The default `correct=0` exercises registration and
rollback without selecting a configuration.

The root-only `/sys/module/cx_usb_config_guard/parameters/control` accepts `arm`
and `cancel`; `status` reports registration, counters and errors. The module
pins itself before changing registration. Cancel unregisters the wrapper,
drains probes, restores the callback and re-registers the original driver before
releasing the pin. An unexpected callback or new dynamic ID refuses rollback
and retains the module for inspection: never force-unload it. The
`timeout_seconds` setting (5–900, default 900) automatically attempts restoration
after that much awake kernel time; explicit cancel still verifies rollback and
releases the pin. Expiry can briefly reconnect USB Ethernet.

Qualification order: inert probe; awake arm/cancel with `correct=0`; invalid
command and armed-unload refusal; short expiry and explicit pin release; stock
probe recheck; only then a `correct=1` standby trial over the Wi-Fi control path.
Use the single-TV lease. No startup registration or installed helper replacement
is included. Host policy checks build `test_config_policy.c` with a standard C
compiler; the ARM module/import/relocation checks and device lifecycle checks
remain separate gates. The inert probe passed on the CX; the guard's live gates
passed for awake cancellation, timed expiry, unload refusal and stock-callback
requalification. Poll the full restoration state (`enabled=0`, `changed=0`,
`registered=1`, `error=0`), not just `enabled=0`: disabling correction precedes
the potentially slow unregister/register operation. A concurrent control write
can return `EBUSY`; use a bounded retry, never force-unload.

**Live standby result: not a configuration-recovery fix.** Re-registering ASIX
changes its position in the driver's probe order. After wake, `cdc_ncm` claimed
configuration 2 before the wrapped ASIX probe ran; correction counters stayed
zero. Callback restoration does not restore the original driver order. An
explicit return to configuration 1 then bound ASIX but did not recover carrier,
including after stock re-registration. The guard was cancelled and unloaded,
and the inert probe passed. See the standby record for evidence and final
recovery. Do not integrate this candidate into the startup kit.

Run against private captures of the decoded on-disk kernel and its symbol table:

```sh
python3 tools/usb-standby/audit_kernel.py --image /private/lab/Image --symbols /private/lab/kallsyms
python3 -m unittest discover -s tools/usb-standby -p 'test_*.py' -v
cc -Wall -Wextra -Werror tools/usb-standby/test_policy.c -o /tmp/cx-usb-policy-test
/tmp/cx-usb-policy-test
cc -Wall -Wextra -Werror tools/usb-standby/test_patch_transaction.c -o /tmp/cx-usb-patch-test
/tmp/cx-usb-patch-test
```

The audit refuses any image other than the measured CX kernel, checks the symbol
addresses and relevant function digests, and decodes the late-suspend call. It
does not contact a TV, read live memory, generate a deployable patch, or claim a
live patch is qualified. The firmware files themselves stay outside the repo.

`cx_usb_probe.c` is a separate, inert kernel module. It checks compile-time
layouts, live code fingerprints and the target PHY's identity, then releases
its device reference. It does not write GPIOs, patch instructions, register PM
hooks or install any boot persistence. Loading it is still device work requiring
the TV lease. Unload it immediately after collecting its result.

LG's [CX source catalogue](https://opensource.lge.com/product/list?keyword=OLED55CX6LA)
lists `webOS 5.0 JO_2.0_2.tar.gz` (release 511222). Its SoC package includes
`kdriver/kernel/linux-4.4-lg115x.tgz`, Linux 4.4.84. Archive SHA256:
`e01f2fadcc5a65b8e6f62380def123895902da5f2604dabbdad16430ed934493`.
This is a published source baseline, **not proof of an exact running-kernel
source match**. Configure headers for the captured TV configuration and compare
the result against the stock module and disassembly before use.

For a prepared matching kernel tree and Linux cross-toolchain, `Kbuild` provides
the normal external-module build entry point:

```sh
make -C "$KERNEL_TREE" M="$PWD/tools/usb-standby" ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE" modules
```

The stock `a8303.ko` has a 768-byte module structure, init relocation at `0x158`,
exit at `0x2d8`, and vermagic `4.4.84 SMP preempt mod_unload aarch64`. Its SHA256 is
`8c2d5338d314a3e77b1368e118e2a95a2052a4a6af2c4a27278c0171a802a9b4`.
The probe's layout assertions also cover the PHY and device fields it reads;
the device mutex/driver offsets were checked in `device_release_driver` and
`__device_attach`. A probe PASS establishes these specific checks only; it does
not qualify the proposed retention hook or its rollback.

## One-cycle experiment

By default, `cx_usb_hold.c` implements a temporary kernel module intercepting the **single call site**
from `lg1k_usb2_suspend_late` to `lg1k_usbphy_set_vbus`, at callback offset `0x104`.
The shared VBUS helper itself must stay intact. The replacement call forwards
to the original helper unless all of these conditions hold:

- An explicitly armed, normal suspend experiment is in progress.
- The argument is the previously verified `lg1k-usb2phy.2` object.
- Its platform ID is 2, control GPIO is 90, overcurrent GPIO is 91, and requested VBUS value is zero.

Only then does the hook omit that call. It must never force the GPIO high: if
another path has already switched the port off, it must stay off. Calls from
shutdown, reset/recovery, or fault handling must remain routed to the original
helper, as must calls for other PHYs. Normal register save/restore and the resume
callback remain unchanged. Hibernate/freeze uses the same callback and must not
accidentally activate the exception.

## Qualification and rollback requirements

Before loading anything on the set:

1. Obtain and inspect LG's matching source/configuration and prove the module ABI
   against the running kernel. A matching `vermagic` alone is insufficient:
   the captured configuration enables `CONFIG_MODULE_IGNORE_SUBVER`, disables
   `CONFIG_MODVERSIONS`, and permits module unloading without forced unloading.
2. Check the full captured image hash, live function integrity, resolved symbols,
   target object identity and exact original call instruction. Refuse any mismatch.
3. Prove the module hook is in ARM64 `BL` range. Never truncate an out-of-range
   displacement. `audit_kernel.py` exercises the signed range arithmetic only.
4. Serialize arming/restoring with the kernel's suspend mutex. The captured
   `pm_suspend` uses `pm_mutex` and calls notifier event 3 before freezing, then
   event 4 before releasing that mutex. Do not recursively lock it in a notifier.
5. Use the kernel's synchronized instruction-patching primitive, not a raw
   userspace memory write. The captured `aarch64_insn_patch_text_sync` calls
   `stop_machine`; its callback uses the instruction writer and cache flush.
6. Keep module code resident while a patched branch can reach it. Restore and
   read back the exact original instruction before allowing unload. On an
   unexpected instruction, refuse to overwrite it and retain the module rather
   than leaving a branch into freed memory. Disable the exception first so that
   a resident hook forwards all calls while restoration is pending.
7. Load inert first. Test arm/cancel while awake before any standby test. The
   eventual trial must expire without a suspend and restore after one resume or
   an aborted suspend, with explicit cleanup checked by the host controller.

No boot hook, flash write, persistent power setting, or Plx menu integration is
part of this experiment. Full reboot is a fallback for a RAM-only experiment,
not a substitute for verified in-session rollback. Keep panel maintenance and
normal system suspend intact.

### Optional adapter-power comparison

The previous VBUS-only trial left ASIX's PHY and clock shutdown intact. The new
load-only `adapter_mode` parameter permits a separate comparison:

- `0` (default): the original one-site VBUS experiment.
- `1`: install two additional ASIX suspend call-site hooks, count matching calls,
  and forward every request unchanged. Use `retain=0` for the stock-power baseline.
- `2`: during an armed normal-suspend window, omit only the matching adapter's
  PHY-powerdown and clock-off writes. Combine with `retain=1` for the retention
  trial. This does not preserve USB power by itself.

The additional sites are `ffffffc0004f7200` (PHY register `0x26`, index/size 2,
bits `0x30` set) and `ffffffc0004f7224` (clock register `0x33`, index/size 1,
value zero). `usbnet_suspend`, receive shutdown at `0x22`/`0x0b`, host-controller
suspend and stock resume stay intact. No ASIX flash, MICOM or OLED setting is
changed. The adapter's runtime autosuspend must remain disabled for the trial;
the hook window is defined by the normal-system-suspend notifier, not by a new
power-management policy.

`cx_usb_adapter_abi.h` checks full function fingerprints and the optimized
five-argument PHY writer versus the seven-argument clock writer. It also checks
`usbnet` fields against the captured probe/suspend instructions, and reuses the
exact-device qualification for one AX88179A, revision `0200`, configuration 1,
port `4-1` under `usb4`, with the stock ASIX driver. No driver registration or
probe order is changed. The in-flight network object must match both the saved
object and the referenced USB device; pointer reuse alone cannot match.

All installed call sites are restored and read back after wake, cancellation,
expiry or aborted suspend. A partial write or foreign instruction retains the
module pin; other owned sites are still restored without overwriting the foreign
site. The host fault-injection harness exercises this actual restoration routine.
Never force-unload. `phy_seen`/`clock_seen` count matching hook entries;
`phy`/`clock` count omitted writes; `sites` is 1 or 3.

Qualify the new build independently: load inert, arm/cancel while awake, check
unload refusal while pinned, test short expiry and recheck stock fingerprints.
Then run a mode-1 forwarding standby cycle and verify both hook counters and all
three restored instructions. Only afterward run mode 2 with VBUS retention.
Watch adapter LEDs and Ethernet link separately from IP reachability: the TV's
CPU will still sleep. A retained link is evidence of a powered Ethernet PHY;
lost ping alone is expected and does not establish power loss. Repeat any
successful retention result across standby/wake cycles before integration.

**Three-site live result, 2026-11-01:** awake cancellation, unload refusal,
expiry and stock-fingerprint requalification passed. A forwarding standby cycle
reached both ASIX hooks and restored all three instructions. The combined
retention cycle omitted one VBUS-off, one PHY-powerdown and one clock-off request;
the isolated GPIO90 trace recorded no low write. The owner still observed the
adapter lights going out. Both cycles resumed normally, restored all three
instructions, and completed explicit cancellation, unload and trace cleanup.
USB Ethernet recovered in configuration 1 with carrier. This is a qualified
negative comparison, **not a power-retention fix**. See the
[recorded comparison](../../docs/cx-usb-standby.md#combined-vbus-and-adapter-power-comparison).

The historical live gates below describe the earlier VBUS-only artifact.

## What would count as success

Repeat the isolated GPIO trace with the experiment active and confirm other PHYs
still follow their original suspend paths. Obtain an observation of adapter LEDs
or USB voltage throughout deep standby; a retained GPIO alone does not prove
the upstream supply survived. Separately assess wake capability and USB
re-enumeration/remap recovery. Host tests and a successful module build cannot
establish any of those device behaviors.

## Controls and current qualification

The original inert probe passed on the TV on 2026-11-01, was unloaded, and its
temporary files were removed. GPIO90 remained high. This proves the checked live
fingerprints and layouts, not retention behavior.

The hold module loads inert. `retain=0` (default) forwards all VBUS requests,
including while armed; `retain=1` enables the scoped exception. `timeout_seconds`
accepts 5–900 seconds (default 900). These load parameters are read-only afterward.
The root-only sysfs `control` accepts `arm` or `cancel`; `status` reports whether
the hook is armed, installed and pinned, plus skipped calls and restoration error.
Arming checks identity again and refuses any outstanding pin from a prior trial.

The module restores the original call after resume/abort, on expiry while awake,
or on cancellation. It remains pinned after automatic restoration: explicit
`cancel` verifies restoration and releases that pin before `rmmod`. An unexpected
instruction is never overwritten. Failed restoration keeps the module resident
with retention disabled. Never force-unload it. The expiry uses kernel jiffies;
it is an awake arming deadline, not a promise to wake the TV from deep sleep.

The initial device gate must use `retain=0`: check inert load, invalid-command
rejection, arm/cancel, refusal to unload while pinned, and timeout restoration.
Then unload and rerun the inert probe to verify stock code. Only after that gate
passes may a separate, captured `retain=1` standby trial begin.

Manual compatibility review covers exported imports, ARM64 relocations, module
and parameter/notifier layouts, synchronized patching, and unload ordering. In
LG's kernel source, `free_module` removes the parameter sysfs group before freeing
module code; removal drains active callbacks. Thus explicit pin release at the
end of `control_set` cannot free its executing code. Module exit unregisters the
notifier and stops the expiry thread before dropping the device reference.
Hibernate and snapshot notifier paths use the same system-sleep mutex. The hook
never vetoes a power transition or writes a GPIO directly.


The awake gate and one captured retention cycle have now completed successfully
as **hook/rollback tests**, not as a USB power fix. The hook skipped exactly one
VBUS-off call and restored stock code on resume; the owner still observed dark
adapter LEDs later in standby and neither network path remained reachable.
Voltage was not measured. Both modules and all trial configuration were removed.
See the standby record for timings, adapter re-enumeration and the next diagnostic
distinction. Do not integrate this hook into the startup kit on this evidence.
