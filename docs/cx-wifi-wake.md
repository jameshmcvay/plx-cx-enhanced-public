# CX Wi-Fi wake investigation

This follows the [USB standby investigation](cx-usb-standby.md). The objective is
reliable network wake while USB Ethernet is used for normal playback. Keeping the
external USB adapter powered through deep standby remains a separate outcome.

## Reproduced failure

On 2026-11-01, a clean standby test with all experimental kernel hooks removed
failed to wake the TV using its verified Wi-Fi MAC. Both network paths dropped
about 10 seconds after normal power-off. The standard wake tool sent its magic
packet after 30 seconds continuously unreachable; SSH did not return within its
60-second wake window. The owner confirmed the screen stayed off. The subsequent
power-on log reported `remoteKey`, not network wake. No wake setting changed in
this test.

Read-only checks before the trial found:

- The configured wake MAC matches `wlan0`, not the USB adapter.
- ConnMan's global `WOLWOWLMode` is true.
- `iw phy phy0 wowlan show` reports magic-packet wake enabled; `wlan0` maps to
  that PHY. The other PHY does not support the query.
- The internal Wi-Fi USB device has wake enabled; its USB root hub reports
  disabled. This alone is not a diagnosis of LG's vendor wake path.
- ConnMan's Wi-Fi technology is powered and connected, with `WOWL=false`.
  An awake value alone does not establish the eventual suspend configuration.

The captured suspend log supplies the missing transition: `wpa_supplicant` sends
`WOW enable 0` before the driver's `mtk_cfg80211_suspend` reports
`Wow:1, WowEnable:0` and takes its `CFG80211 suspend link down` path. Thus the
advertised generic wake setting does not describe the effective vendor setting.

A second, observational cycle captured only D-Bus `SetProperty` calls for
`WOWL` and `WOWL_ACTIVATE`. It identified `/usr/sbin/webos-connman-adapter` as the
sender of `WOWL=false` before suspend. The recorder resolved the sender's process
identity while capturing. It was stopped and removed after remote wake, and the
TV lease was released. No policy override was applied.

## Policy recovered from the installed firmware

The running network service executable matches the firmware archive, including
its `/proc/PID/exe` hash. Its mapped `libwca-support.so.1.0.0` owns the power
policy. Installed and archived hashes match:

| Binary | SHA-256 |
| --- | --- |
| `webos-connman-adapter` | `9c55e81fa6f621bec01d06fa6b2e77747662e61c251efbf081b4da164da8611c` |
| `libwca-support.so.1.0.0` | `142f6a2f4c4e897a51e2a809af5e9f27b0ed479b5e59adf154e11c2a19f1ee16` |
| `connmand` | `4d2106ff7fb526044bc297332d942214874c27891d0f3b353034d38b43e370b7` |
| `wpa_supplicant` | `1694b7fb83f4c52946bdadd4b662f3cca110e4008fef88a4ee921330c4a407fa` |

Addresses below use the private Ghidra image base of `0x10000`; subtract that
base for ELF-relative virtual addresses. Vendor code and raw captures remain
outside the repository.

- `libwca-support` selector `0x217c8` queries connected `ethernet` and `wifi`
  services. On its ordinary, non-B&O path, connected Ethernet selects wired wake
  and calls `set_wowl_state(0, ...)`. Otherwise, connected Wi-Fi may receive
  `set_wowl_state(1, ...)`, with wired wake disabled.
- `set_wowl_state` at `0x21578` updates ConnMan's `WOWL` property, then calls
  `micom_power_Set_WOWOnOff` with the same enabled value. For the normal-suspend
  context it also updates `WOWL_ACTIVATE`. Merely changing the generic nl80211
  magic-packet setting does not reproduce this coordination.
- ConnMan's `WOWL` setter reaches its Wi-Fi plugin, which sends `SET_WOWL <value>`
  to the supplicant through `PrivateCmd`. Its activation setter uses
  `WOWL_ACTIVATE` when enabled and `IDLE_MODE` when disabled.
- The existing API is
  `com.webos.service.connectionmanager/tv/setWolWowlStatus`, accepting `method`
  (`auto`, `wol`, `wowl`) and `state` (`enabled`, `disabled`). The corresponding
  `getWolWowlStatus` reports this TV as enabled/auto.
- A one-time explicit `wowl` selection is insufficient: prepare/suspend callbacks
  at `0x225d8` and `0x22368` call `0x219dc`, which reruns automatic selection and
  resets the method according to the global setting. The callback addresses were
  resolved from the actual LSCall registration and decoded as Thumb; the initial
  automatic disassembly did not recover these callbacks correctly.

With the current USB Ethernet remap, LG sees a connected Ethernet service and
chooses that wake path while disabling Wi-Fi wake. The earlier USB wake attempt
failed, so automatic selection leaves no demonstrated working network-wake path.
This establishes a concrete policy conflict; it does not yet prove Wi-Fi wake
will work once selected, or establish when that conflict was first introduced.

## RAM-only Ethernet-disconnect comparison

The owner explicitly requires all TV tests and changes to be RAM-only, with no
flash patches or persistent settings/startup changes. The following trial used
only `/tmp` after verifying that mount is `tmpfs`, and reversible interface
administrative state. Any lasting implementation remains local pending explicit
permission for persistence.

An awake qualification first took only the identified ASIX `eth0` interface down.
An independent on-TV timer restored its original up state after eight seconds;
the host verified restoration and removed the temporary helper. Identity checks
included the current kernel boot, MAC, USB device path, driver and configuration
1. No driver registration or device mode was changed.

The subsequent standby comparison left that interface administratively down,
with an independent 900-second restore deadline and explicit host cleanup after
wake. Normal panel-maintenance/suspend policy remained intact. The result:

- Both networks were first observed unreachable about 14 seconds after power-off.
- The driver logged `WOW enable 1`, `Wow:1, WowEnable:1`, and `enter WOW flow`.
  It submitted both packet-filter-capability and WoWLAN commands and logged
  `WoW process done`. The earlier explicit-disable path was therefore avoided.
- After 30 seconds continuously unreachable, the standard tool attempted Wi-Fi
  wake using the verified wireless MAC. SSH still did not return within 60 seconds.
  The owner confirmed the screen stayed off and woke it with the remote.
- The power log again reports `PowerOnReason=remoteKey`. Driver resume left the
  WoW flow. Normal `mem` suspend/resume occurred without a new kernel boot.
- The original Ethernet up state was explicitly restored. A final read-only
  check confirmed carrier, no remaining trial directory, and no TV lease.

This is a **successful wake-policy selection test, not a working wake fix**.
Ethernet preference explained why Wi-Fi wake was disabled in the baseline;
correcting that selection was insufficient for successful wake in this trial.
Do not install an automatic disconnect workaround on this evidence.

The owner has gone to bed; no further assisted standby trials are available this
session. Continue local analysis of packet delivery, the driver's effective wake
filters and the Wi-Fi-to-MICOM wake signal. The generic advertised magic-packet
setting and successful firmware-command submission do not prove that a packet
reaches the sleeping radio or wakes the controller. Do not conclude physical USB
power loss, an AP fault or a firmware fault without corresponding evidence.

## Local follow-up after the assisted tests

The Mac's directed-broadcast route uses its active LAN interface, whose IPv4
mask is `/24`, matching the wake tool's subnet-broadcast calculation. The tool's
payload construction is the usual six `0xff` bytes followed by sixteen copies
of the selected MAC. These checks do **not** establish over-the-air delivery to
the sleeping TV.

The archived `wlan_mt7668.ko` has SHA-256
`a6815cf88c2e708a05101ea6f071979ec16fc65892f84f3b8e184e2d83ec91a0`.
The BSP archive's `wifi.cfg` has SHA-256
`5bc05b1a7f68e5f8735133b1b1e0c8bf3f99bee38a7adf6bdfb045aa5298028e`.
Read-only checks after the owner reported the TV awake confirmed both hashes
match their installed counterparts.

- `kalWowProcess` submits the packet-filter and WoWLAN commands, then waits for
  two completion flags before logging `WoW process done`. That success message
  describes command completion, not recognition of a subsequent magic packet.
- `kalWowInit` initializes the cached wake-reason byte to `0xff`. Entering the
  WoW flow clears it to `0xff` again. `nicEventWakeUpReason` copies the reported
  event reason into that byte. Leaving WoW does not itself clear it in the
  inspected function.
- The `GET_WOW_REASON` command reaches a small getter (private Ghidra address
  `0x163440`) which parses the command buffer and formats the cached reason if
  it is not `0xff`. It makes no hardware command or policy-setting call. A blank
  reply can mean that no reason was recorded; it must not be reported as a
  measured power cut or proof that the radio never saw any packet.
- `wlanInitFeatureOption` supplies defaults of `WowHif=3`, `WowGpioPin=255`,
  `WowTriggerLevel=3`, `WowPinCnt=1` and `GpioInterval=0`. The archived `wifi.cfg`
  enables `Wow` but does not override these fields. Their hardware meanings and
  effective runtime values are not established; do not guess pin numbers or
  change them based on their names.

### Retrieving the diagnostic reply

The live `wpa_cli -i wlan0 driver GET_WOW_REASON` query returned only `OK`.
This is **not a measured empty wake-reason result**. The matching supplicant's
`wpa_driver_nl80211_driver_cmd` (`0xfe0fc`, image base `0x10000`) calls private
ioctl `0x89f1` but returns zero on success regardless of the reply buffer's
contents. Its caller therefore receives no diagnostic reply length.

The module's `android_private_support_driver_cmd` at `0x180f50` uses a 12-byte
command structure: a 32-bit buffer pointer followed by used and total lengths.
It dispatches the command and copies the response bytes back, including a NUL
for this getter's empty result. It does not copy an updated used-length field
back. The ARM32 supplicant supplies a 32-byte `ifreq` with the command pointer
at offset 16. These layouts come from the matching binaries; the LG kernel
source's `compat_ifr_data_ioctl` also explains the outer pointer conversion.

`tools/usb-standby/wifi_wake_reason.py` prepares a direct query using that ABI.
It accepts only the fixed getter, checks the userspace ABI, kernel, interface
module and installed module hash, and writes no files or policy. It reports an
uninterpreted reason number or `no_recorded_reason`; malformed replies, `OK`
and unchanged command text are errors. Host parser/refusal tests pass, but the
direct ioctl has **not been qualified on the TV**. An on-disk module hash also
does not prove its running code has never been modified; qualify only on the
known stock driver after experimental hooks are removed.

An awake packet-receiver attempt failed before binding because the TV's Python
socket module lacks the `SO_BINDTODEVICE` constant. The locally corrected
receiver uses value 25 from LG's kernel UAPI. Before it could run, both network
addresses became unreachable. The lock tool's automatic wake attempt was
stopped; no standby request or settings change was made. There is no successful
awake packet-delivery capture yet, and loss of SSH does not prove the screen
is off.

Next assisted test should qualify the direct read-only getter, check
receipt of the actual wake-tool packet on the awake Wi-Fi interface, and capture
the cached wake reason immediately after a controlled WoW-enabled cycle. This
separates delivery/filtering from the radio-to-controller wake signal before
another retention or wake-policy change. Keep the receiver narrowly filtered,
bounded and RAM-only. The raw driver logs contain sensitive key-material dumps;
keep them private and publish only the selected, sanitized findings above.
