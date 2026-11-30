//! Host fixture for the one bundled FFmpeg loader and ABI gate.

use crate::ffi::{avcodec, avcodec_version, avformat, avformat_version, avutil,
    avutil_version, swap_abi_for_test};

/// Keep the host binding active until all fixture readers have stopped.
#[must_use]
pub struct HostFfmpeg {
    previous_abi_ok: bool,
}

impl Drop for HostFfmpeg {
    fn drop(&mut self) {
        swap_abi_for_test(self.previous_abi_ok);
    }
}

/// Bind the staged host libraries in dependency order and verify their ABI majors.
/// A nested guard restores the prior gate instead of closing its outer binding.
pub fn bind_host_ffmpeg() -> HostFfmpeg {
    plx_base::testlock::assert_held("bind_host_ffmpeg");
    let dir = std::env::var_os("PLX_FFMPEG_DIR")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../pkg"));
    for (what, verdict) in [
        ("avutil", avutil::load(Some(&dir))),
        ("avcodec", avcodec::load(Some(&dir))),
        ("avformat", avformat::load(Some(&dir))),
    ] {
        assert!(
            matches!(verdict, plx_base::dynlib::Loaded::Ok(_)),
            "{what}: no host FFmpeg in {} — run `make check-ffmpeg`",
            dir.display()
        );
    }
    let majors = unsafe {
        (
            avformat_version() >> 16,
            avcodec_version() >> 16,
            avutil_version() >> 16,
        )
    };
    assert_eq!(
        majors,
        (63, 63, 61),
        "the staged FFmpeg is not the one ff.rs is built for"
    );
    HostFfmpeg {
        previous_abi_ok: swap_abi_for_test(true),
    }
}

// Small deterministic Matroska: video, AC-3, then DTS. Audio ordinal 1 is
// container stream 2; confusing the two must never qualify the wrong track.
pub fn dts_container(frames: usize, conflicting: bool) -> Vec<u8> {
    fn element(id: &[u8], payload: &[u8]) -> Vec<u8> {
        let mut out = id.to_vec();
        let width = (1..=8).find(|n| payload.len() < (1usize << (7 * n)) - 1).unwrap();
        let size = (payload.len() as u64) | (1u64 << (7 * width));
        out.extend_from_slice(&size.to_be_bytes()[8 - width..]);
        out.extend_from_slice(payload);
        out
    }
    fn track(number: u8, kind: u8, codec: &[u8], detail: Vec<u8>) -> Vec<u8> {
        element(&[0xae], &[
            element(&[0xd7], &[number]), element(&[0x73, 0xc5], &[number]),
            element(&[0x83], &[kind]), element(&[0x86], codec), detail,
        ].concat())
    }
    let header = element(&[0x1a, 0x45, 0xdf, 0xa3], &[
        element(&[0x42, 0x86], &[1]), element(&[0x42, 0xf7], &[1]),
        element(&[0x42, 0xf2], &[4]), element(&[0x42, 0xf3], &[8]),
        element(&[0x42, 0x82], b"matroska"), element(&[0x42, 0x87], &[4]),
        element(&[0x42, 0x85], &[2]),
    ].concat());
    let video = element(&[0xe0], &[
        element(&[0xb0], &[16]), element(&[0xba], &[16]),
    ].concat());
    let audio = element(&[0xe1], &[
        element(&[0xb5], &48000f64.to_be_bytes()), element(&[0x9f], &[6]),
    ].concat());
    let tracks = element(&[0x16, 0x54, 0xae, 0x6b], &[
        track(1, 1, b"V_MPEG4/ISO/AVC", video),
        track(2, 2, b"A_AC3", audio.clone()), track(3, 2, b"A_DTS", audio),
    ].concat());
    let mut cluster = element(&[0xe7], &[0]);
    for i in 0..frames {
        let mut packet = vec![0x83]; // TrackNumber 3, not audio ordinal 3.
        packet.extend_from_slice(&(i as i16 * 10).to_be_bytes());
        packet.push(0x80);
        let mut core = include_bytes!("../../../tests/fixtures/dts-core-frame.dts").to_vec();
        if conflicting && i == 2 { core[8] = (core[8] & !0x3c) | (8 << 2); } // 44.1 kHz.
        packet.extend_from_slice(&core);
        cluster.extend(element(&[0xa3], &packet));
    }
    let segment = element(&[0x18, 0x53, 0x80, 0x67], &[
        element(&[0x15, 0x49, 0xa9, 0x66], &element(&[0x2a, 0xd7, 0xb1], &[0x0f, 0x42, 0x40])),
        tracks, element(&[0x1f, 0x43, 0xb6, 0x75], &cluster),
    ].concat());
    [header, segment].concat()
}
