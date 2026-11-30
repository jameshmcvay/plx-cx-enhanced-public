//! DTS core packet normalization and conservative inspection. Pure byte parsing: no FFmpeg,
//! transport, device state or persisted capability is consulted.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CoreFormat { pub channels: u32, pub sample_rate: u32 }

/// Extract one DTS core access unit, dropping the DTS-HD extension substream. Matroska and
/// MOV demux return the complete packet; our bundled FFmpeg 9.0 has neither the dca parser nor
/// dca_core BSF enabled. The core size is the 14-bit FSIZE + 1 from its normalized header
/// (ETSI TS 102 114; FFmpeg 9.0 libavcodec/bsf/dca_core.c). No new FFmpeg ABI is needed.
/// Normalize the four core sync formats to 16-bit big endian before measuring. Extension-only,
/// truncated and malformed packets are rejected instead of sending HD data to the core decoder.
pub fn core_packet(packet: &[u8]) -> Option<std::borrow::Cow<'_, [u8]>> {
    use std::borrow::Cow;
    let sync: [u8; 4] = packet.get(..4)?.try_into().ok()?;
    let normalized = match sync {
        [0x7f, 0xfe, 0x80, 0x01] => Cow::Borrowed(packet),
        [0xfe, 0x7f, 0x01, 0x80] => {
            let mut bytes = packet.to_vec();
            for word in bytes.chunks_exact_mut(2) { word.swap(0, 1); }
            Cow::Owned(bytes)
        }
        [0x1f, 0xff, 0xe8, 0x00] | [0xff, 0x1f, 0x00, 0xe8] => {
            let little = sync[0] == 0xff;
            let mut bytes = Vec::with_capacity(packet.len() * 7 / 8);
            let (mut bits, mut count) = (0u32, 0u32);
            for word in packet.chunks_exact(2) {
                let word = if little { u16::from_le_bytes([word[0], word[1]]) }
                    else { u16::from_be_bytes([word[0], word[1]]) };
                bits = (bits << 14) | u32::from(word & 0x3fff);
                count += 14;
                while count >= 8 {
                    count -= 8;
                    bytes.push((bits >> count) as u8);
                }
            }
            Cow::Owned(bytes)
        }
        _ => return None,
    };
    let header = normalized.get(..10)?;
    let size = (((usize::from(header[5]) & 3) << 12)
        | (usize::from(header[6]) << 4) | (usize::from(header[7]) >> 4)) + 1;
    // The standard's minimum core frame length is 96 bytes. Never accept a size that points
    // back into the header or beyond the packet, including a truncated 14-bit word.
    if size < 96 || size > normalized.len() { return None; }
    Some(match normalized {
        Cow::Borrowed(bytes) => Cow::Borrowed(&bytes[..size]),
        Cow::Owned(mut bytes) => { bytes.truncate(size); Cow::Owned(bytes) }
    })
}

/// Read the base core format without confusing DTS-HD extension metadata for its channels.
pub fn core_format(packet: &[u8]) -> Option<CoreFormat> {
    let core = core_packet(packet)?;
    // ETSI TS 102 114 core header, as cross-checked against FFmpeg dca.c.
    // This measures the base core only. Embedded XCH/XXCH/X96 extensions need
    // their own parser; do not silently under-count them.
    let bits = |start: usize, count: usize| -> Option<usize> {
        let mut value = 0;
        for at in start..start.checked_add(count)? {
            value = (value << 1) | usize::from((core.get(at / 8)? >> (7 - at % 8)) & 1);
        }
        Some(value)
    };
    if bits(33, 5)? != 31 || (bits(39, 7)? + 1) % 8 != 0
        || bits(75, 1)? != 0 || bits(83, 1)? != 0 {
        return None;
    }
    let channels = *[1, 2, 2, 2, 2, 3, 3, 4, 4, 5].get(bits(60, 6)?)?;
    let rate = *[0, 8000, 16000, 32000, 0, 0, 11025, 22050,
        44100, 0, 0, 12000, 24000, 48000, 0, 0].get(bits(66, 4)?)?;
    let lfe = bits(85, 2)?;
    if rate == 0 || lfe == 3 { return None; }
    Some(CoreFormat { channels: channels + u32::from(lfe != 0), sample_rate: rate })
}

/// Per-open evidence for requested container audio ordinals. Four matching supported frames
/// are required; any malformed or contradictory frame permanently refuses that ordinal.
/// Never serialize or reuse this across files, track changes, or playback starts.
pub struct CoreEvidence(std::collections::BTreeMap<usize, Observation>);
#[derive(Default)]
struct Observation { format: Option<CoreFormat>, frames: u8, refused: bool }
impl CoreEvidence {
    pub fn new(ordinals: &[usize]) -> Self {
        Self(ordinals.iter().map(|ordinal| (*ordinal, Observation::default())).collect())
    }
    pub fn observe(&mut self, ordinal: usize, packet: &[u8]) {
        let Some(observation) = self.0.get_mut(&ordinal) else { return; };
        if observation.refused { return; }
        let Some(format) = core_format(packet)
            .filter(|f| matches!(f.sample_rate, 32000 | 44100 | 48000)) else {
                observation.refused = true; return;
            };
        if observation.format.is_some_and(|prior| prior != format) {
            observation.refused = true; return;
        }
        observation.format = Some(format);
        observation.frames = observation.frames.saturating_add(1).min(4);
    }
    pub fn finished(&self) -> bool {
        self.0.values().all(|v| v.refused || v.frames >= 4)
    }
    pub fn verified(&self) -> Vec<(usize, CoreFormat)> {
        self.0.iter().filter_map(|(ordinal, v)| {
            (!v.refused && v.frames >= 4).then_some(v.format).flatten().map(|f| (*ordinal, f))
        }).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn dts_core_format_uses_the_core_not_the_hd_extension() {
        let frame = include_bytes!("../../../tests/fixtures/dts-core-frame.dts");
        assert_eq!(core_format(frame), Some(CoreFormat { channels: 6, sample_rate: 48000 }));
        let mut hd = frame.to_vec();
        hd.extend_from_slice(&[0x64, 0x58, 0x20, 0x25, 0, 0, 0, 0]);
        assert_eq!(core_format(&hd), Some(CoreFormat { channels: 6, sample_rate: 48000 }));
        for word in hd.chunks_exact_mut(2) { word.swap(0, 1); }
        assert_eq!(core_format(&hd), Some(CoreFormat { channels: 6, sample_rate: 48000 }));
        assert_eq!(core_format(&frame[..frame.len() - 1]), None);
    }

    #[test]
    fn dts_core_format_refuses_unsupported_header_values() {
        let original = include_bytes!("../../../tests/fixtures/dts-core-frame.dts");
        // Bit offsets are the DTS core header fields, not container metadata.
        for (start, width, value) in [(60, 6, 63), (66, 4, 0), (75, 1, 1),
                                     (83, 1, 1), (85, 2, 3)] {
            let mut frame = original.to_vec();
            for bit in 0..width {
                let at = start + bit;
                let mask = 1 << (7 - at % 8);
                frame[at / 8] = (frame[at / 8] & !mask)
                    | (((value >> (width - 1 - bit)) & 1) << (7 - at % 8));
            }
            assert_eq!(core_format(&frame), None, "field at {start}");
        }
    }

    #[test]
    fn evidence_requires_four_frames_for_each_requested_ordinal() {
        let frame = include_bytes!("../../../tests/fixtures/dts-core-frame.dts");
        let mut evidence = CoreEvidence::new(&[1, 4]);
        for _ in 0..3 { evidence.observe(1, frame); }
        assert!(evidence.verified().is_empty());
        evidence.observe(0, frame); // Unrequested stream never provides evidence for another.
        evidence.observe(1, frame);
        assert_eq!(evidence.verified(), [(1, CoreFormat { channels: 6, sample_rate: 48000 })]);
        assert!(!evidence.finished());
        for _ in 0..4 { evidence.observe(4, frame); }
        assert!(evidence.finished());
        assert_eq!(evidence.verified().len(), 2);
    }

    #[test]
    fn malformed_or_conflicting_frames_cannot_be_rehabilitated_by_later_frames() {
        let frame = include_bytes!("../../../tests/fixtures/dts-core-frame.dts");
        for malformed in [true, false] {
            let mut evidence = CoreEvidence::new(&[0]);
            for _ in 0..3 { evidence.observe(0, frame); }
            let mut changed = frame.to_vec();
            if malformed { changed.truncate(8); }
            else { changed[8] = (changed[8] & !0x3c) | (8 << 2); } // 44.1 kHz, not 48 kHz.
            evidence.observe(0, &changed);
            for _ in 0..4 { evidence.observe(0, frame); }
            assert!(evidence.finished());
            assert!(evidence.verified().is_empty());
        }
        assert!(CoreEvidence::new(&[]).finished());
    }

}
