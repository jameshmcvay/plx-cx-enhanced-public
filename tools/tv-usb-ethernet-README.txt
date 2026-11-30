CX USB Ethernet companion
=========================

The Plx debug app includes Settings > Advanced & diagnostics > USB Ethernet.
The companion is a separate root installation: an ordinary app update cannot
install root code. Install it once on the supported rooted CX. Its controller
starts after root SSH at boot, but NEVER applies the network workaround on boot.

In Plx: Verify status, then turn Recognise USB Ethernet on and confirm. Turn it
off and confirm to restore the original interface names and saved routes. Both
operations briefly interrupt networking across the TV. Plx refuses while its own
playback is active or pending; stop other apps' playback before confirming.
The feature remains temporary: a full reboot returns it to Off. Standby or Quick
Start is not a full reboot. The installed controller remains available afterward.

Scope and routing
-----------------
USB eth1 becomes eth0; the unplugged built-in port becomes plxlan0. The inspected
CX connection-manager binary ignores wired services named anything but eth0.
By default, only the pinned firmware and one ASIX ax88179_178a adapter with carrier are allowed.
A plugged-in built-in cable, extra USB wired adapter, or occupied name is refused.

Existing custom IPv4 main-table routes on these interfaces are journalled BEFORE
any link changes, re-added using the new name after enable, and re-added under the
original name on restore. Explicit source addresses must be present before adding
their routes. Add is used rather than replace: conflicting newer routes are never
overwritten. If a concurrent network-manager update wins an add race, restoration
allows up to five seconds of settling (shared across failed adds on an interface)
and accepts it only after re-reading the exact expected route; a different route
or a still-missing route remains an error. Device identities, names, flags and
routes are checked again before the journal is cleared. Unsupported route syntax, custom IPv6 routes or more than 16 custom
routes per interface are refused. ConnMan still owns DHCP, default routes,
connected prefixes and router advertisements. No new connection priority policy
is invented, and this is not a Plx-only network selector.

Active requires the recorded identities, USB carrier and saved custom routes to
be present. No background loop fights later network changes. If a route disappears
or an adapter changes, Verify status reports recovery required. Restore checks
identities before touching devices and retains its journal until names, admin
flags and saved routes are restored. Application requests never adopt a new
interface identity. A separate root-only recovery operation is described below.
DHCP changes, replug and routing-policy rules still warrant separate qualification.

Build and install
-----------------
On the development computer:
    python3 tools/package-usb-ethernet.py /tmp/plx-cx-usb-ethernet.tar.gz

Copy that archive to the TV over the existing root SSH connection, then as root:
    mkdir -p /tmp/plx-usb-package
    tar -xzf /tmp/plx-cx-usb-ethernet.tar.gz -C /tmp/plx-usb-package
    python /tmp/plx-usb-package/plx-usb-ethernet/install.py install

The deterministic bundle includes helper.py, start.sh, install.py, this README,
the project licence and SHA256 checksums. It contains no firmware binaries,
network addresses or credentials. The installer checks every payload, preserves
an exact startup backup and receipt under /var/lib/plx-usb-ethernet, syntax-checks
the proposed startup, then atomically extends BOTH reviewed SSH success paths.
The companion runs asynchronously with SSH's lock descriptor closed; failures do
not prevent SSH starting. Unrecognised or subsequently edited startup is refused.
Reinstalling the same bundle starts/checks the existing controller. For a different
bundle, uninstall the previous companion first. The app itself remains installed.

    python /var/lib/plx-usb-ethernet/install.py status
    python /var/lib/plx-usb-ethernet/install.py start
    python /var/lib/plx-usb-ethernet/install.py uninstall

Uninstall restores active networking first, stops only the PID whose executable
arguments identify this helper, restores the exact saved SSH startup only if its
hash still matches, and removes only the companion directory. Later startup edits
cause a refusal rather than being overwritten. A failed install retains its backup
and receipt for recovery; inspect the error and use guarded uninstall before retry.
The installer never replaces root SSH, Rakuten support, DTS or privacy activation.

Security and recovery
---------------------
The root-owned /tmp/plx-usb-ethernet journal and socket last for this boot only.
The app socket accepts status/apply/restore, with SO_PEERCRED and the caller's exact
private Plx executable checked; root is also allowed. App UID changes across a
reinstall are supported without widening the executable allowlist. The controller
holds a process-lifetime lock; only its holder removes a stale socket. Accepted
transactions finish even if the app disconnects. Starting the controller never
reapplies an interrupted change: Verify status and Restore remain explicit.
No firmware, saved network configuration or persistent feature-on flag is written.

Qualification
-------------
Host tests cover route loss, rollback, conflicts, replacement adapters, caller
checks, Python 2 startup, deterministic packaging and guarded startup restoration.
The 2026-10-31 CX qualification confirmed installation, repeated installation,
exact SSH startup restoration on uninstall, and the actual Plx Verify/On/Off flow.
The integrated helper preserved both existing custom IPv4 routes while active
and restored their original names, interface identities and admin flags on Off.
LG's connection API reported wired connected while active. A fresh controller
start remained Off. Regression fixtures cover this firmware's omitted device
names, transient linkdown route flag and Python 2 descriptor inheritance.
The 2026-11-01 full system reboot also passed with the installed bundle SHA256
d3b737bb408864a7efe8d9fad8ae3b5e9ef0caa8201cb479fb6f2084187561bc.
SSH and the controller returned without a manual helper launch; status was Ready
at 36 seconds of uptime. The temporary reboot marker disappeared and uptime reset
(the firmware reused its reported boot UUID). USB remained eth1 with carrier,
the built-in port remained eth0, no rename journal or plxlan0 existed, and all
installed payload checksums matched. This qualifies startup while the workaround
is Off; rebooting from an active or interrupted rename remains a separate case.

Guarded explicit recovery after re-enumeration
--------------------------------------------------------------
Fresh activations now retain a USB hardware fingerprint when available: vendor,
product, device revision, serial and MAC, alongside the existing physical interface
path and driver. Missing metadata does not prevent ordinary apply/restore, but
it prevents recovery across a changed kernel interface index. Legacy receipts
without this previously captured fingerprint are deliberately refused.

Only root may send `recover\n` to the existing control socket. This operation
can update the saved USB interface index when the single wired USB adapter has
already returned as eth0 with carrier, all hardware fields/path/driver match,
the recorded built-in interface is still parked and unplugged, the old index is
absent, and all saved routes are present. It checks again before publishing the
receipt. It never renames an interface, changes a link, adds routes or changes
power policy. A subsequent Restore then uses the new exact index with the
original names, admin flags and routes. Status remains read-only.

The explicit operation is not a Plx UI feature. The opt-in observer below can
invoke it automatically; the installed start script does not enable that option. It does not fix a
missing adapter, missing route, wrong interface name or loss of USB voltage.
Those cases still report recovery_required and need separate qualification.
Host tests cover the changed-index path and subsequent Restore, mismatched or
missing hardware fields, occupied names, route loss, index reuse, an identity
change during inspection, save failure and root-only access. A read-only run of
the fingerprint collector on the CX's Python 2.7 returned complete metadata for
the ASIX adapter. A temporary RAM-only candidate subsequently passed changed-index recovery after
normal standby on the CX (index 8 to 11). Restore completed on a guarded retry;
an awake diagnostic exposed a route-transition race: the same destination was
still routed through Wi-Fi before the expected USB route appeared. The bounded
exact-route observation above then passed three consecutive live apply/restore
cycles without manual retry. The installed controller and boot hook were not
replaced. The automatic reconciliation trial below covers this same returning
adapter case; broader wake qualification remains pending.

Experimental notification-driven recovery (disabled by default)
--------------------------------------------------------------
A temporary test controller may be started with:
    python helper.py serve auto --recover-after-wake
The installed start.sh intentionally omits this flag. No boot policy has changed.

The option subscribes to kernel link/address/IPv4-route notifications. A valid
kernel notification starts a 30-second observation window, with checks at most
once per second and no timer while idle. Further notifications do not extend a
running window; a later event may start a new one after it ends. An unchanged
interface, an Off/interrupted state or a legacy receipt stops observation early.
The observer invokes only the guarded receipt reconciliation above: no rename,
link changes, route replay, activation or power commands. Successful recovery is
logged without hardware identifiers. Manual requests and observation run on one
serialized owner; Restore takes precedence and cannot be undone by a queued
observation. Network-event loss triggers a fresh guarded observation. A failed
notification socket leaves manual controls available and writes one diagnostic.

The parser uses Linux's fixed netlink framing and verifies kernel origin using
the recvfrom peer. LG's published 4.4 source shows that rtmsg_fib can copy the
initiating request's port and sequence into notification headers, so those fields
are not treated as sender authentication. Background:
https://docs.kernel.org/userspace-api/netlink/intro.html

Host tests cover bounded scheduling, delayed routes, Off/interrupted/legacy
receipts, replacements, name conflicts, root-only dispatch and malformed frames.
A read-only probe on the CX's Python 2.7 subscribed successfully and parsed a
kernel link-inventory response (seven frames, two recognised data datagrams).
That checks the socket/parser ABI. A subsequent RAM-only trial of 78ad1238 also
passed normal standby/manual wake: the observer updated the saved index from 8
to 11 without a recover command. Restore passed on the first attempt, and the
unchanged original controller was restored and verified. This qualifies that
observed re-enumeration case; it does not prove recovery of missing interfaces or
routes, retained USB voltage, or Wake-on-LAN. The installed start script still
omits the flag, and no startup-kit integration has been made.

Experimental CDC remap qualification (disabled by default)
--------------------------------------------------------
A temporary root controller can additionally use --allow-cdc-remap. This enables
fresh Apply/Restore for the observed AX88179A CDC-NCM presentation: driver
cdc_ncm, USB IDs 0b95:1790, revision 0200, a complete serial/MAC fingerprint, and
interface usb4/4-1/4-1:2.0. Its original usbN name is saved and restored. Carrier,
the pinned connection manager, a single wired USB adapter, and an unplugged
built-in port remain required. The installed start script does not enable it.

The controller only remaps an already working CDC interface. It neither chooses
a USB configuration nor loads/reorders drivers, issues USB vendor requests, or
changes standby policy. It does not adopt an existing ASIX receipt after wake:
a changed driver/path/name still reports recovery_required. Start qualification
with the old remap fully restored and no outstanding journal; never delete a
stale journal to force it through. Restore can load a valid CDC receipt even
after restarting the controller without the opt-in.

Host fixtures cover fresh Apply/Restore, usbN custom routes, journal reload,
rollback after each link-change failure, replacement devices, unsupported
identities/topologies, flag validation and refusal to adopt a stale ASIX receipt.
CDC renaming, DHCP, LG wired status, throughput and standby recovery have not yet
been tested on the TV. This is preparation for a temporary device trial, not an
installed wake-recovery fix or proof of retained USB power.
