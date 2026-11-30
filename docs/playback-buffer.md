# Playback buffer preference

Settings → Video & playback → Playback buffer offers Low and High. Low is the default for new and
existing installs. The preference is local to the installation and is saved through the regular
durable preference transaction; it does not write Plex account settings.

A newly created streaming engine captures the preference. Its demux video/audio queue caps are
10/1 MiB in Low and 40/4 MiB in High. An active engine does not resize when the preference changes;
a new engine, including a reload, captures the then-current choice. The diagnostic readout and
adaptive reserve model use the active engine's caps. Ordinary in-place seeks retain them.

These are software read-ahead queues, distinct from LG's native decoder buffers. The native Load
payload, feed-ahead throttle, startup prime and seek prime are unchanged. Playback does not wait
for the larger queues to fill. Byte caps permit one access unit to overshoot, and the existing
24 MiB late-audio headroom can temporarily exceed the video base cap in either mode.

High adds 33 MiB to the normal A/V queue budget and raises the image-subtitle budget from
40 to 80 MiB, preserving room for captions in the longer read-ahead window. The producing
playback supplies this policy with its caption timing; changing the preference does not resize
an active playback. Image memory is used only as cues arrive, not preallocated.

The integrated text/ASS store replaces the old 512/2048-cue store. It permits up to 8,192 events
per track, subject to byte and time bounds: the selected track has an 8 MiB event/header budget,
and unselected tracks share a separate 8 MiB event pool. These bounds apply in both buffer modes.
Actual total memory also includes decoder surfaces, artwork, queue nodes and subtitle text. A buffer absorbs
brief delivery gaps; it cannot fix a connection whose sustained throughput is below the media rate.

Local validation covers preference parsing/persistence, picker routing and durable save, queue
backpressure, subtitle retention, localized layout, and compilation. A CX trial on 2026-10-31
deployed the debug build, inspected the picker, saved High through the UI, and confirmed the
40/4 MiB caps after relaunch. A generated 720p24 H.264/AAC clip played with a 40 Mbps server
limit: Play began with less than 1 MiB of video in the software queue, rather than waiting for
40 MiB. An in-place seek resumed and advanced normally. This checks startup policy, not a
controlled latency comparison. Receiver output, long-session memory pressure, large-file
playback and real network interruptions still need qualification. Connection selection is
separate future work.
