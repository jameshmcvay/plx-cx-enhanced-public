# CX standby controller and secure firmware

This continues the [USB standby investigation](cx-usb-standby.md). It records
static interoperability findings for firmware 04.64.00, not a deployed patch or a
successful power-retention test. Proprietary firmware and decompiled listings
remain in the private analysis lab.

## Image provenance

The locally archived `Software_File_04.64.00.zip` contains an EPK identifying
itself as `04.64.00.01`, OTA family `HE_DTV_W20O_AFABABAA`. The extractor's
signature-verification pass and extraction pass both succeeded. Extraction was
local, with recursive filesystem extraction disabled; nothing was flashed.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| EPK | 1216298670 | `922aa0c7cb89e00aec5e7c7c6df4479d7dc09717d0b7c6354ffc8264c5cf4fe8` |
| `intmicom.pak` | 68080 | `169a0f016b1532850cb8b1e8ae13cd56b7ced7d32a66fa6487548110f7f0dd27` |
| `tzfw.pak` | 849184 | `58a81271a9aec9f2ad6f77b358b02f3ce1aba79cfd2c73660824605e1ed440fb` |

Read-only hashing of the installed partitions found:

- Both `intmicom` copies, partitions 35 and 46, match the complete extracted
  MICOM payload at offset zero.
- `tzfw` partition 32 matches the complete extracted payload at offset zero.
  Partition 43 differs. A subsequent read-only 8 KiB partition-metadata capture
  marks partition 32 `used=1, valid=1` and partition 43 `used=0, valid=1`.
  Their payload sizes match the hashed image. This identifies the selected
  installed copy; it is not a live trace of secure-firmware execution.
- The same metadata selects MICOM partition 35 (`used=1, valid=1`), with
  partition 46 marked `used=0, valid=1`. The table's 96-byte entries were checked
  against `/proc/partinfo` locations and the published partition structure.
- `/proc/partinfo` supplied the partition locations. The extractor's generated
  partition text was not usable for this partition-table format.

These hashes identify firmware, not device-specific secrets. Installed partition
numbers are observations for this set, not instructions for another TV.

## MICOM command and suspend handshake

Analyze `intmicom.pak` as little-endian Cortex/Thumb at `0x70000000`. Its reset
vector targets `0x70005744`; startup copies initialized data from `0x7000e20c`
to `0xf1016800` (length `0x6d0`) and clears the following BSS. Mapping that data is
necessary to interpret the global pointers. Function addresses below identify
this exact image, not exported APIs.

1. The command dispatcher at `0x70009478` subtracts one from the command before
   indexing its halfword jump table at `0x70009488`. Thus switch case `0x25`
   handles command `0x26`. This was cross-checked against Thumb instructions and
   the table, rather than inferred from a decompiler's case labels.
2. Its normal command-`0x26` branch stores packet byte 3 at `0xf1017922`. Exactly
   `1` queues state 7; other values queue state 2. The separate byte containing
   state 7 in the userspace packet does not select the state in this branch.
   An already-running shutdown timer has a separate reset/recovery branch.
3. The queued state handler at `0x70007e20` starts timer `0x65`, with interval 20
   and a countdown initialized to 8000. Its callback at `0x70007c3c` checks the
   byte at `0xf1016800`. A zero advances into state 7 through `0x700073e8`; expiry
   takes a different reset/shutdown path. Timer units are not established here.
4. Interrupt vector 45, handler `0x70002074`, reads the low 24 bits of register
   `0xf000408c`. Value `0x101` clears `0xf1016800`, releasing that wait. The same
   handler acknowledges through the interrupt block at `0xf0004280`.

Consequently, changing `real` is a power-state change, not an independently
qualified USB-retention flag. Suppressing the handoff may take a timeout path;
neither is ready for an experiment.

The userspace kernel-timeout command `0xd5` reaches `0x7000a0a8` and multiplies
its first payload byte by 200 into `0xf1017918`. This is distinct from the
state-7 countdown at `0xf1017920`; do not conflate them or assume that lengthening
one makes standby safe.

## Timed GPIO actions

State-7 entry at `0x700073e8` schedules several timers, then calls the SoC
power-domain sequence at `0x700031d4`. Timer dispatch is at `0x7000b7b4`.
The GPIO writer at `0x70000e50` uses MICOM banks starting at `0xf0102000` and
subsequent `0x1000` intervals. These are **not Linux GPIO numbers**.

The pin initializer at `0x70003d34` selects the following assignments for SoC
ID `0x1212`. This identifies outputs and software policy; the physical rail
names still require board-specific evidence.

| Timer | Callback | MICOM outputs / condition |
| --- | --- | --- |
| `0x10` | `0x70007d80` | Drives pins 0 and 17 low for its off action; some model paths also drive pin 2 low. |
| `0x34` | `0x70006f70` | Pin 3, unless its keep flag is set. |
| `0x35` | `0x70006fa0` | Pin 4, unless its keep flag is set. |
| `0x36` | `0x70006fd0` | Pin 5 on the applicable model path, subject to its keep flag. |
| `0x64` | `0x7000703c` | Pin 29, subject to a model condition and a keep flag. The successful suspend handshake sets this keep flag. |
| `0x66` | `0x70007078` | Pins 23 and 36, subject to a model condition and a keep flag. |
| `0x30` | `0x700071a0` | Pins 15 and 18. The off action retains them if WOW, WOBLE, or the real-suspend flag is set. |
| `0x31` | `0x70007164` | Pin 31 follows the WOL flag for its off action. Scheduling this timer is model-dependent. |

The WOW/WOBLE/WOL association follows actual command writes and callback reads:
commands `0xca`, `0xcb`, and `0x6b` populate offsets 10, 18, and 9 of the policy
structure at `0xf10169bf`. Command `0xd2` (Wi-Fi on/off) directly uses the pin-15
assignment. This supports distinguishing the internal wireless path from external
USB; it does **not** establish that either output feeds the external USB sockets.

The published driver labels command `0x34` as `MODULE5V_ONOFF`, but this MICOM
image's jump-table entry points directly to the common completion epilogue at
`0x7000969c`. Sending it would not exercise a dedicated 5 V control handler in
this image. A suggestive command name is insufficient evidence for a test.

## Secure-firmware side of the handshake

The first image in `tzfw.pak` is AArch64. Its header and self-relocation code
establish a base of `0x7f500000`. File bytes through `0x2acd0` cover this monitor's
initialized region; its BSS extends to `0x7f580950`. The later payload in the
package must not be treated as contiguous executable monitor code.

The SMC dispatcher at `0x7f50fd58` routes CPU_SUSPEND IDs `0x84000001` and
`0xc4000001` through the callback installed by `0x7f50fd08`. That callback,
`0x7f50fc24`, reaches `0x7f51192c`, which passes the final suspend function
`0x7f5114d4` through the platform callback sequence.

At `0x7f5114d4`, platform IPC selection 2 prepares:

- The MICOM handoff register: `0xf000408c`.
- The handoff value: `0x101`.
- The interrupt register: `0xf0004284`, written with 1.

The monitor copies a `0x23b0`-byte suspend routine from `0x7f528920` to SRAM at
`0xc1080040`. Its header supplies entry `0xc10822fc` and stack `0xc108fff0`.
The entry performs platform-configured preparation and, for selection 2, calls
`0xc10822b8`: that routine ORs the prepared value into the handoff register,
signals the prepared interrupt, and returns to a wait-for-interrupt loop.

This matches the MICOM interrupt handler's `0x101` condition exactly. It provides
the missing firmware-level link between CPU suspend and the controller's timed
shutdown. Partition metadata selects the analyzed TZ copy, but the runtime
platform selection remains to be confirmed before calling this an observed live
execution trace.

The MICOM state-7 path also contains writes to SoC power-domain registers
`0xf0005c00`, `0xf0004044`, and `0xf0005c08`. Those addresses are evidence of a
deeper power sequence, **not proposed register writes**. No supported external-USB
exception has yet been identified in that sequence.

## Next decision

Further static checks found that the archived GPIO library maps external
`USB1_CTRL`, `USB2_CTRL`, and `USB3_CTRL` to Linux GPIO90, GPIO95, and GPIO86 in
both chip-revision tables. Its separate `QSM_EN` maps to GPIO60. These names do
not identify the upstream regulator or prove an independently retainable rail.

The archived `secureboot.pak` has entry `0xc1080e00` in its header. Its
`disable_retention_by_micom` path sends value 1 through `0xf000408c` and signals
`0xf0004284`, waits for acknowledgement, then checks DDR retention-status
registers. It corresponds to the MICOM handler's value-1 branch. This is evidence
about the memory-resume sequence, not a demonstrated external-USB retention
setting. No boot-firmware code was changed.

Determine the board-level roles of the timed outputs, especially pins 0/17 and
the output(s) upstream of Linux GPIO90's switch. Then determine whether the
relevant policy can be changed temporarily without retaining the whole SoC,
interfering with panel maintenance, or bypassing overcurrent protection.

The [optional adapter-power experiment](../tools/usb-standby/README.md#optional-adapter-power-comparison)
has now completed its awake gates, forwarding baseline and combined-retention
cycle. All three targeted shutdown requests were omitted in the retention cycle,
with no GPIO90 low write in the isolated trace, but the owner still observed dark
adapter LEDs. Normal suspend/resume and restoration passed. This closes the
specific gap that the earlier VBUS-only trial left ASIX PHY/clock shutdown intact;
it does not identify a physical rail cut or exhaust other adapter suspend paths.

The temporary Linux hooks were removed after the comparison. No MICOM command,
secure-memory write or firmware update was performed for this analysis.
LEDs, ping, and retained GPIO state alone still do
not establish physical supply voltage. That limitation does not prevent further
software and firmware investigation, and it is not a request for a USB meter.
