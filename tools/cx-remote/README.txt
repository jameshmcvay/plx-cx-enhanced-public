Private CX remote shortcuts
===========================

Profile menu > Enhancements > Rakuten shortcut controls the separately provisioned root helper.
Opening the page only reads status; toggles remain disabled until that state is known.
Open Plx with Rakuten affects the current boot. Its old Keep after TV restart
control has moved to Enhancements > Startup kit, which saves the shared boot
selection. Turning the manual shortcut off also clears the helper's legacy
startup flag; it does not change the startup kit's separate saved selection.
The page refreshes status every three seconds while open.

No application account preferences, input maps or firmware files are modified.
The fixed target is com.beb.plxnative. Other flavors cannot control it.
Missing helpers are reported as unavailable; the app never installs root code.

Implementation
--------------
watch.c reads lginput2's existing motion-packet ring through /proc/PID/mem opened
O_RDONLY. The only supported ELF build ID is
e647954f9c67848ef4637b7b8c494344370e0855 (CX firmware 04.64.00).
HEAD_OFFSET 0x93818 counts completed writes; RING_OFFSET 0x93878 has 250 slots of
650 bytes. The writer copies the slot before incrementing the head. Only the
first 19 bytes are read. fd packets carry the big-endian key in bytes 17..18:
8049 Rakuten, 0000 release, 803e/803f motion. These were established by physical
remote captures and disassembly. No LG executable or disassembly is distributed.
Netflix (8056) and Amazon (805c) are ignored. Duplicate/held presses are suppressed.
The launch client's private PTY is needed for luna-send on this firmware.

The supervisor restarts failed observers with 1..16 second backoff. Every attach
revalidates the executable and begins at the current ring head, without replay.
Unsupported firmware stops observation until explicitly retried or next boot.
Children terminate when their parent dies. Stopping a shortcut reaps its observer
and launch clients. The existing observer lock prevents duplicate observers.

The controller uses /tmp/plx-remote/control.sock, accessible to the app group but
authenticates SO_PEERCRED and the caller's exact jailed executable (or root).
Only status/enable/disable/auto-on/auto-off are accepted; no paths or shell input.
The persistent directory is root-owned and not writable by the application.
Autostart is saved atomically with fsync. The controller stays available when the
shortcut is off, so Plx can re-enable it. It does not depend on an SSH session.

Build and validation
--------------------
WEBOS_SDK=/path/to/ndk sh tools/cx-remote/build.sh /tmp/plx-remote-stage
cc -std=c11 -Wall -Wextra -Werror -Os tools/cx-remote/watch.c -o /tmp/remote-test
/tmp/remote-test --self-test
/tmp/remote-test --service-self-test
Run the same tests on the TV binary. After provisioning, exercise the local
socket, disable/enable, observer termination/recovery and duplicate start. Test
standby/wake and a cold boot with the owner before claiming reboot verification.

Provisioning / rollback contract
-------------------------------
Install the verified staging directory as /var/lib/plx-remote, root-owned 0755;
watch and start.sh 0755, manifest 0644. Initially no autostart file means OFF.
Save the exact previous /var/lib/webosbrew/startup.sh before adding the optional
start.sh call after SSH is verified running, on BOTH successful return paths.
The companion must run asynchronously with SSH's descriptor 9 closed, and its
failure must be ignored by SSH startup. Never replace SSH startup with stock
Homebrew startup or write to the root filesystem. Check syntax and identities
before atomic replacement. Keep the original backup and an installed-file hash
for guarded rollback. The app and helper are provisioned separately deliberately.

To disable startup-kit persistence, deselect Rakuten in Enhancements > Startup kit.
Turning Open Plx with Rakuten off also clears the helper’s legacy autostart flag.
To uninstall:
first disable the shortcut, stop only the verified helper supervisor, restore the
exact saved SSH startup ONLY if the current file matches our installed hash,
then remove only the helper-owned directory and socket. Verify root SSH still
answers. Do not blindly restore a backup over subsequent startup changes.

The helper does not apply DTS patches or privacy blocks and does not change their
boot behavior. Source and UI are versioned together in the private fork.
