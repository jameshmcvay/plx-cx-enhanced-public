//! Bounded, independent DTS-core inspection at playback resolve time. No player queue,
//! active transfer handle, or persistent capability is modified by this reader.
use plx_media_codecs::{dts::CoreFormat, subtitle_extract::{Job, ReadOutcome, ReadSeek}};
use plx_playback_contract::subtitle::SideStop;
use std::sync::{Arc, mpsc};
use std::time::Duration;

const MAX_BYTES: usize = 8 * 1024 * 1024;
const MAX_PACKETS: usize = 4096;
const MAX_TIME: Duration = Duration::from_secs(30);

/// A ceiling, not a startup delay: finish as soon as the requested tracks have enough evidence.
/// The timeout includes opening the file, so sleeping disks do not turn a quick connect failure
/// into a lasting negative capability. A future playback can inspect again.
pub fn inspect(_off: &plx_base::task::OffFrame, url: &str, ordinals: &[usize]) -> Vec<(usize, CoreFormat)> {
    if ordinals.is_empty() || !plx_media_codecs::ffi::abi_ok() { return Vec::new(); }
    let until = std::time::Instant::now() + MAX_TIME;
    let stop = SideStop::new();
    let Some(_deadline) = Deadline::start(stop.clone(), MAX_TIME) else { return Vec::new(); };
    let Ok(source) = crate::subtitle_job::SideIo::open_until(url, &stop, Some(until)) else { return Vec::new(); };
    let input = LimitedInput { source, remaining: MAX_BYTES };
    let Ok(mut job) = Job::open(Box::new(input), false) else { return Vec::new(); };
    let found = job.inspect_dts_cores(ordinals, MAX_PACKETS);
    if stop.is_set() { Vec::new() } else { found }
}

/// Measure only the chosen audio track, against this attempt's already narrowed capabilities.
/// Clear inherited evidence even when no probe is eligible; cached metadata cannot authorize audio.
pub fn inspect_tracks(off: &plx_base::task::OffFrame, url: &str,
    tracks: &mut [plx_data::metadata::Stream], selected: i64, caps: &plx_platform::devcaps::Caps,
) {
    for track in tracks.iter_mut() { track.dts_core = None; }
    let Some(position) = tracks.iter().position(|track| track.id == selected && selected > 0
        && matches!(plx_platform::devcaps::audio_codec_id(&track.codec).as_ref(), "dts")
        // DTS deliberately refuses an unknown width; use the smallest possible core
        // here only to check whether inspection could qualify any native result.
        && caps.native_audio_track("dts", 1, 32000, false)
        && !caps.native_audio_track("dts", track.channels, track.sampling_rate, false)) else { return; };
    let Ok(ordinal) = usize::try_from(plx_data::metadata::audio_ordinal(tracks, position)) else { return; };
    for (found, core) in inspect(off, url, &[ordinal]) {
        if found == ordinal && caps.native_audio_track("dts", i64::from(core.channels), i64::from(core.sample_rate), false) {
            tracks[position].dts_core = Some((i64::from(core.channels), i64::from(core.sample_rate)));
        }
    }
}

/// Deadline wake ownership outlives the demux and transport. Disconnecting the channel joins
/// immediately after a quick probe instead of leaving a sleeping thread behind for 30 seconds.
struct Deadline { done: Option<mpsc::Sender<()>>, thread: Option<std::thread::JoinHandle<()>> }
impl Deadline {
    fn start(stop: Arc<SideStop>, duration: Duration) -> Option<Self> {
        let (done, wait) = mpsc::channel();
        let thread = plx_base::task::spawn_small_keeping("DTS probe deadline", move || {
            if wait.recv_timeout(duration) == Err(mpsc::RecvTimeoutError::Timeout) { stop.trigger(); }
        })?;
        Some(Self { done: Some(done), thread: Some(thread) })
    }
}
impl Drop for Deadline {
    fn drop(&mut self) {
        drop(self.done.take());
        if let Some(thread) = self.thread.take() { let _ = thread.join(); }
    }
}

/// Count total delivered bytes, including reads after seeks. Reopening a range cannot replenish
/// the allowance. Transport-level buffering is separate and remains bounded by its own reader.
struct LimitedInput { source: Box<dyn ReadSeek>, remaining: usize }
impl ReadSeek for LimitedInput {
    fn read(&mut self, dst: &mut [u8]) -> ReadOutcome {
        if self.remaining == 0 || self.source.cancelled() { return ReadOutcome::End; }
        let size = dst.len().min(self.remaining);
        match self.source.read(&mut dst[..size]) {
            ReadOutcome::Bytes(n) if n <= size => { self.remaining -= n; ReadOutcome::Bytes(n) }
            ReadOutcome::Bytes(_) => ReadOutcome::Failed,
            other => other,
        }
    }
    fn seek(&mut self, absolute: i64) -> bool {
        self.remaining > 0 && !self.source.cancelled() && self.source.seek(absolute)
    }
    fn size(&self) -> i64 { self.source.size() }
    fn cancelled(&self) -> bool { self.remaining == 0 || self.source.cancelled() }
}

#[cfg(test)]
mod tests {
    use super::*;
    struct Bytes { at: usize }
    impl ReadSeek for Bytes {
        fn read(&mut self, dst: &mut [u8]) -> ReadOutcome {
            dst.fill(1); self.at += dst.len(); ReadOutcome::Bytes(dst.len())
        }
        fn seek(&mut self, absolute: i64) -> bool { self.at = absolute as usize; true }
        fn size(&self) -> i64 { 100 }
        fn cancelled(&self) -> bool { false }
    }
    #[test]
    fn an_unavailable_native_decoder_clears_inherited_core_evidence_without_io() {
        let mut tracks = [plx_data::metadata::Stream {
            id: 7, codec: "dca".into(), channels: 8, dts_core: Some((6, 48000)),
            ..Default::default()
        }];
        inspect_tracks(&plx_base::task::OffFrame::for_test(), "not-a-network-url", &mut tracks,
            7, &plx_platform::devcaps::Caps::assumed());
        assert!(tracks[0].dts_core.is_none());
        assert_eq!(tracks[0].channels, 8);
    }

    #[test]
    fn seeking_does_not_replenish_the_probe_read_budget() {
        let mut input = LimitedInput { source: Box::new(Bytes { at: 0 }), remaining: 5 };
        let mut buffer = [0; 4];
        assert_eq!(input.read(&mut buffer), ReadOutcome::Bytes(4));
        assert!(input.seek(0));
        assert_eq!(input.read(&mut buffer), ReadOutcome::Bytes(1));
        assert!(input.cancelled());
        assert!(!input.seek(0));
        assert_eq!(input.read(&mut buffer), ReadOutcome::End);
    }
    #[test]
    fn deadline_wakes_a_blocked_transport_and_a_finished_probe_cancels_its_timer() {
        let stop = SideStop::new();
        let (send, receive) = mpsc::channel();
        stop.publish_sock(move || { let _ = send.send(()); });
        let deadline = Deadline::start(stop.clone(), Duration::from_millis(20)).unwrap();
        receive.recv_timeout(Duration::from_secs(2)).expect("transport wake");
        assert!(stop.is_set());
        drop(deadline);
        let stop = SideStop::new();
        let deadline = Deadline::start(stop.clone(), Duration::from_secs(30)).unwrap();
        let began = std::time::Instant::now();
        drop(deadline);
        assert!(began.elapsed() < Duration::from_secs(1), "no parked timer after success");
        assert!(!stop.is_set());
    }
}
