# CX in-place seek ABI

The CX on Rockhopper 5.6.2-21 previously rebuilt the decoder on every direct-play
seek. The live log reproduced `reload_at: fresh Load`, decoder teardown and a new
HDR10 source notification on each jump; the owner observed SDR during buffering.
The exported-window path now permits in-place seek only for the exact loaded pair
below. Unknown builds retain reloads. This is an interoperability ABI description;
no LG binary or decompiled source is distributed.

| Library | SHA-256 | GNU build ID |
| --- | --- | --- |
| libplayerAPIs.so.1.0.0 | 6a6f072da57265ba491fd7025f53cbf9402f7c01ac728616e189b007e69bcbfa | 9f1aaabd322e62918b7cfcadc21f1be4a654f6ca |
| libpf-1.0.so.1.0.0 | 633df77bf53f383696df8dcb9aad070a367a2f24081e4aca88f4b843164433c2 | e0059080cedc33c6eeb0515b80b49f7d5c1968fb |

Evidence from the exact device libraries, inspected with ARM objdump:

- StarfishMediaAPIs::flush at 0x351ec and setTimeToDecode at 0x3a4a4
  dispatch through player at object+0x4c.
- AbstractPlayer::getPipeline at 0x43530 returns a shared_ptr from player+0x28.
  **This differs from the legacy +0x04 offset.** Calling this accessor directly
  would require owning/destructing its C++ shared_ptr return; the pinned pointer
  read borrows the pipeline for the already serialized main-thread call.
- CustomPlayer::setTimeToDecodeSpi at 0x857cc requires state 6 before dispatch;
  retain the existing content-info fallback when that call refuses.
- CustomPipeline::setContentInfo at 0x986bc copies 0x138 bytes to pipeline+0x600.
  setTimeToDecode at 0x88e08 stores the timestamp at pipeline+0x628, proving
  content-info ptsToDecode+0x28. config_contentinfo at 0x91fe4 initializes 0x138
  bytes and chooses source type 7 for ES (8 for the alternate source).
- sendSegmentEvent at 0x94bf0 reads that same timestamp and creates/sends new
  GStreamer segment events to both elementary-stream sinks. A bare flush is not
  sufficient: stale segments caused a delayed stall in the original implementation.
- Both ELF images have a GNU build-id note at mapped offset 0x114, wholly inside
  their initial readable PT_LOAD page. The runtime checks ELF class, endianness,
  architecture, ET_DYN, note shape and both IDs through dladdr/dlsym before any
  CX private-object access. No new hard vendor symbol imports are introduced.

Keep pause acknowledgement, callback-epoch fencing, segment re-anchoring and the
stuck-seek reload fallback. Hardware validation must include forward/backward
seeks, paused seeks, DTS sound and at least 60 seconds of playback after a seek.
Host checks and firmware loader compatibility cannot prove HDR continuity.

If neither timestamp setter succeeds, or the segment cannot be sent, both feed
lanes remain held. The next pump tick reloads the current seek (or the newest
coalesced target) immediately. Previously only later seeks used the fallback;
the failed jump fed against the old segment and lost its recovery guard. A failed
replacement also clears Seeking so the error can be shown. Host failure-injection
tests cover these paths and the successful content-info fallback; they do not
establish the cause of the owner's reported chapter stall, which still needs
device evidence.

The subsequent Venom device capture on 2026-10-15 showed a different failure:
the requested 3657.070 s chapter landed at that timestamp, both native reset calls
succeeded, and Play was issued, but the position callback reported about 3 s and
then stopped. A second capture reproduced 2407.450 s → about 2 s after several
successful chapter jumps. These are not incorrect chapter offsets.

First-keyframe Feed acceptance now keeps position callbacks fenced until a report
falls within two seconds of that keyframe's fed timestamp. A matching report can
arrive during Feed or afterward; an old report cannot replace it. If no matching
position arrives within three seconds of accepting the keyframe, the pump reloads
at the intended target. Audio more than two seconds behind the landed video base
is also discarded: a producer finishing an old push after the main-thread queue
drain must not seed the new audio clock. Host regressions reproduce the old-clock
overwrite, late audio acceptance and missing recovery. Device testing exposed the
watchdog clock mismatch described below.

The 2026-10-16 deployment recovered the chapter jump, but normal seeks also
escalated to full reloads. The position watchdog was armed from `vclock_ms`
(private presentation-clock origin) and checked against the pump frame clock.
Feed acceptance now receives the pump timestamp, so both ends use the same
clock. A regression drives the real feeders and pump with a distinct frame-clock
origin, verifies no early reload, and still requires recovery after three seconds.
Build `18f9ac81` was installed on the CX on 2026-10-16 with its running executable
hash verified. After the correction, the owner accepted the current playback
behavior and requested committing and pushing it. This is user acceptance of the
installed build, not an exhaustive seek or HDR-continuity stress test.

Account menu → Enhancements → Advanced & diagnostics → Playback debug text controls the working-state captions.
It defaults off, persists locally and leaves the spinner and failure messages
visible. The actual playback state and logs are unchanged.
