# CX ARC startup correction — 2026-10-12 checkpoint

This preserves the source of the audio-startup fix tested on OLED55CX6LA / O20B0 /
firmware 04.64.00 with the cap14 + Layer6c activation stack. The owner confirmed
normal movie audio starts immediately after the correction. Ten synthetic starts
passed: four AC3, four EAC3 and two DTS. The matched Layer6c control failed two of
four starts, one in each Dolby format.

This is a source and evidence checkpoint, **not an updated activator release**.
The successful live setup uses volatile mounts for the current boot. The bundled
Activator 0.2.0 package, its hashes, its one-attempt activation receipt and the app's
normal playback implementation are unchanged. No automatic startup hook was added.
Cold-boot reapplication, other TV apps, eARC and speaker output are not qualified.
No firmware, vendor libraries, IPKs, credentials or raw Plex account logs are included.

## Failure and correction

At a silent start, DSP1 INCTRL_10 was running but reported overflow protection=1
and inbyte/outbyte=0/0. The receiver detected no incoming stream. Pause/resume or
seeking cleared protection and restored output. Sending native command 0x520c0004
with one uint32 zero parameter also restored both Dolby formats without pausing.
That command was a diagnostic, not a polling workaround in the final fix.

The native ARC routing path can enable protection after liblxa's existing OFF
request. The patch repeats KADP_AUDIO_SetProtectMode(renderer, 0) immediately after
a successful KADP_AUDIO_ConnectOutput call for ARC ES (output index 3). It preserves
the original return value, callee-saved registers and stack alignment. Connection
errors, PCM and SPDIF do not enter the added repair. The unchanged error cleanup
helper is modeled in the emulator. Why activation exposes LG's ordering problem
has not been established; the protection failure itself is experimentally causal.

The authored Thumb hook is in `arc_post_connect.S`. The patch changes only the
call at 0x13bba, checked zero padding at 0x1eb20..0x1eb40, and the executable ELF
segment sizes. PLT targets are ConnectOutput=0x4e6c and SetProtectMode=0x4f24.
The original function's output argument is at caller SP+0x24; the hook's 16-byte
save moves its load to SP+0x34. No new dynamic import or DT_NEEDED is introduced.
The fixed image hash restricts this patch to the exact examined firmware library.

## Plex isolation was a separate requirement

The host's bind mounts were invisible inside `com.beb.plxnative.debug`'s jail.
Live process mappings proved that host-only library experiments still loaded the
stock library. Those early candidate A/B results are invalid, not patch failures.

The successful setup exposed all three items explicitly inside the app jail:

1. The corrected liblxa, built on the already-qualified Layer6c image.
2. The activated `/tmp/gstshadow` plugin directory.
3. An app-owned RAM copy of the activated GStreamer registry, bound over the app's
   old registry. Its original cache was preserved below the bind mount.

Without the registry step, synthetic DTS was rejected by native Load before the
audio decoder opened. With all three steps, both DTS starts loaded and produced
advancing ARC output. The first DTS harness attempt also had a fixture-server
allowlist mistake; it is excluded from all success/failure counts.

## Reproduce offline

Supply your separately held Layer6c library. Python 3 builds the exact tested
image without contacting a TV or executing vendor code:

```sh
python3 build_patch.py /path/to/layer6c.so /tmp/arc-postconnect.so
python3 verify_arm.py /path/to/layer6c.so /tmp/arc-postconnect.so
```

The builder refuses unknown input and existing output paths. The verifier requires
Unicorn and Capstone and executes 256 actual ARM/Thumb cases at two ASLR bases,
with modeled KADP calls; emulation cannot establish receiver output. The helpers
`arm_machine.py` and `armplt.py` were preserved from the existing Layer6c research
rig, so no sibling checkout or temporary workstation path is required.

| Image | SHA-256 |
| --- | --- |
| Input Layer6c | `749a962138bf9b0262ff84bb059e44c6a1c5f569a75523c53dd644d73dc59d20` |
| Corrected output | `bbefbf710e3a603dbaf637d60c11e4515eadbe2389d5465f4031f197e3af3e48` |

To reassemble the authored hook with an ARM GNU toolchain:

```sh
arm-webos-linux-gnueabi-as -mthumb -o /tmp/arc-hook.o arc_post_connect.S
arm-webos-linux-gnueabi-ld -Ttext=0x1eb20 --defsym=connect_output=0x4e6c \
  --defsym=set_protect_mode=0x4f24 -e arc_post_connect \
  -o /tmp/arc-hook.elf /tmp/arc-hook.o
arm-webos-linux-gnueabi-objcopy -O binary --only-section=.text \
  /tmp/arc-hook.elf /tmp/arc-hook.bin
```

Those 32 bytes must equal `build_patch.HOOK`. The complete rebuilt library must
match the output hash above before it is considered the tested correction.

## Evidence and live recovery source

`evidence/verified-candidate-starts.json` records the ten successful starts with
verified live library mappings and advancing DSP output. The matched control and
the owner's subsequent audible confirmation are recorded alongside it. These are
historical hardware results, not tests rerun by importing this checkpoint.

`historical-tv-scripts/` retains the exact guarded deployment/rollback scripts
used during diagnosis, plus their existing Layer6c helper dependency. They are
**historical scripts, not a general installer**: the leaf script pins the original
boot ID, registry hashes are specific to that captured state, and the paths target
one debug-app jail. Do not remove those guards to reuse them after a reboot.
Do not invoke the helper's legacy host-swap entry point; it is present for imports.
The qualified jail path uses normal unmounts and preserves the host Layer6c bind.

During the original boot, rollback was: acquire the TV lock, close the app normally,
verify no audio/VENC consumers, run the staged `arc-jail-registry-swap.py restore`,
and relaunch. It restores registry, plugin directory and liblxa views. Applying
or restoring during playback is refused. A full boot clears these volatile mounts.

## Product integration follow-up

The [v2 coordinator](../../docs/cx-audio-recovery.md) now implements the complete operation
locally, deriving this exact image at packaging time. It has not yet been device-qualified.
The requirements below remain the acceptance criteria.

## Remaining device qualification

A future activator release must deliberately version the corrected library and
bundle hashes, account for app jail creation/recreation and its private registry,
verify the mapped library rather than only the host path, and qualify activation
plus playback after a cold boot. Preserve idle checks and the one-attempt DSP
boundary; do not rerun activation in an already-activated boot to install this
library-only correction. No kernel/DSP restart was needed for the tested fix.

The normal no-FPS app restored before the owner's confirmation had executable hash
`f5e411256483b2cf084121729910f6ae05403015f995b2221dbde0f7a2abc337`.
Its source revision was `3c0805c3991b4feeba6851c84e1598b76fa61b65`.
