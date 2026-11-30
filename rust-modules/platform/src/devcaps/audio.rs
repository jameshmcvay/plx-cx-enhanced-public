//! User choices are policy, never evidence that an output has produced sound.
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Mode {
    #[default]
    Auto,
    Disabled,
    Enabled,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Codec { Aac, Ac3, Eac3, Dts }

impl Codec {
    pub const ALL: [Self; 4] = [Self::Aac, Self::Ac3, Self::Eac3, Self::Dts];
    pub const fn id(self) -> &'static str {
        match self { Self::Aac => "aac", Self::Ac3 => "ac3", Self::Eac3 => "eac3", Self::Dts => "dts" }
    }
    pub const fn label(self) -> &'static str {
        match self { Self::Aac => "AAC", Self::Ac3 => "Dolby Digital", Self::Eac3 => "Dolby Digital Plus", Self::Dts => "DTS core" }
    }
}

/// Install-wide, opt-in preferences. Absent or malformed storage restores Auto.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Overrides {
    pub aac: Mode,
    pub ac3: Mode,
    pub eac3: Mode,
    pub dts: Mode,
    /// Legacy visibility preference retained for storage compatibility; no longer gates DTS controls.
    pub activator: bool,
}

impl Overrides {
    pub fn is_default(&self) -> bool { *self == Self::default() }
    pub fn get(self, codec: Codec) -> Mode {
        match codec { Codec::Aac => self.aac, Codec::Ac3 => self.ac3, Codec::Eac3 => self.eac3, Codec::Dts => self.dts }
    }
    pub fn with(mut self, codec: Codec, mode: Mode) -> Self {
        *match codec { Codec::Aac => &mut self.aac, Codec::Ac3 => &mut self.ac3,
            Codec::Eac3 => &mut self.eac3, Codec::Dts => &mut self.dts } = mode;
        self
    }
    /// Apply the request's captured readiness. An explicit enable cannot bypass an incomplete
    /// managed activation; an unmanaged set continues to use its own measured capabilities.
    pub fn apply_with_readiness(mut self, caps: &super::Caps, readiness: crate::tv::dts::Readiness) -> super::Caps {
        if !crate::tv::dts::permits_audio(readiness) { self.dts = Mode::Disabled; }
        self.apply(caps)
    }

    /// Keep every measured video bound, and every unrelated audio bound. Explicit
    /// enable supplies a conservative channel ceiling only where none was advertised.
    pub fn apply(self, caps: &super::Caps) -> super::Caps {
        let mut result = caps.clone();
        let mut audio: Vec<&str> = caps.audio.split(',').filter(|id| !id.is_empty()).collect();
        for codec in Codec::ALL {
            let id = codec.id();
            match self.get(codec) {
                Mode::Disabled => {
                    audio.retain(|existing| *existing != id);
                    result.audio_channels.remove(id);
                    result.audio_disabled.insert(id.into());
                    result.app_lossy_in_force.remove(id);
                }
                Mode::Auto => {}
                Mode::Enabled => {
                    // Explicit enable does not erase a measured firmware/learned refusal.
                    if result.audio_disabled.contains(id) || result.native_ceiling.get(id) == Some(&0) { continue; }
                    if !audio.contains(&id) { audio.push(id); }
                    let fallback = if codec == Codec::Aac { 2 } else { 6 };
                    let limit = result.audio_channels.entry(id.into()).or_insert(fallback);
                    if *limit == 0 { *limit = fallback; }
                    if let Some(native) = result.native_ceiling.get(id) { *limit = (*limit).min(*native); }
                }
            }
        }
        result.audio = audio.join(",");
        result
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn audio_override_is_scoped_and_does_not_invent_verification() {
        let caps = super::super::Caps::assumed();
        assert_eq!(Overrides::default().apply(&caps), caps);
        let enabled = Overrides::default().with(Codec::Dts, Mode::Enabled).apply(&caps);
        assert!(enabled.audio_supports("dts", 6));
        assert!(!enabled.audio_supports("dts", 8));
        assert_eq!(enabled.hevc_max, caps.hevc_max);
        assert_eq!(enabled.audio_channels.get("ac3"), caps.audio_channels.get("ac3"));
        assert!(!Overrides::default().with(Codec::Ac3, Mode::Disabled).apply(&caps).audio_has("ac3"));
        assert!(!caps.audio_has("dts"));
    }
}

#[cfg(test)]
mod integration_tests {
    use super::*;
    #[test]
    fn explicit_disable_also_refuses_forced_feed_and_software_recovery() {
        let caps = super::super::Caps::assumed().with_app_lossy();
        let disabled = Overrides::default().with(Codec::Ac3, Mode::Disabled)
            .with(Codec::Dts, Mode::Disabled).apply(&caps);
        assert!(!disabled.forced_feeds_audio_track("ac3", 6));
        assert!(!disabled.app_may_decode_lossy("dca"));
        assert!(!disabled.app_decodes_lossy_track("dca", 2, 48000, true));
        assert!(!disabled.with_app_lossy_for("dts").audio_has("dts"));
    }

    #[test]
    fn explicit_enable_does_not_erase_a_measured_native_limit() {
        let caps = super::super::Caps::assumed().without(&super::super::Facet::Audio {
            codec: "ac3".into(), channels: 6,
        });
        let enabled = Overrides::default().with(Codec::Ac3, Mode::Enabled).apply(&caps);
        assert!(enabled.audio_supports("ac3", 2));
        assert!(!enabled.audio_supports("ac3", 6));
        let absent = super::super::Caps::assumed().without(&super::super::Facet::Audio {
            codec: "ac3".into(), channels: 2,
        });
        assert!(!Overrides::default().with(Codec::Ac3, Mode::Enabled).apply(&absent).audio_has("ac3"));
    }

    #[test]
    fn managed_readiness_cannot_be_overridden_by_explicit_enable() {
        use crate::tv::dts::Readiness;
        let policy = Overrides::default().with(Codec::Dts, Mode::Enabled);
        let caps = super::super::Caps::assumed().with_app_lossy();
        for readiness in [Readiness::NotReady, Readiness::Unknown] {
            let result = policy.apply_with_readiness(&caps, readiness);
            assert!(!result.audio_has("dts"));
            assert!(!result.forced_feeds_audio_track("dca", 6));
            assert!(!result.app_may_decode_lossy("dts"));
        }
        for readiness in [Readiness::Ready, Readiness::Unmanaged] {
            assert!(policy.apply_with_readiness(&super::super::Caps::assumed(), readiness).audio_supports("dts", 6));
        }
    }

    #[test]
    fn attempt_composition_keeps_refusals_and_freezes_the_captured_choice() {
        use crate::tv::dts::Readiness;
        use super::super::{Caps, Refusal, start_caps_with_audio, firmware_on_this_thread_for_test};
        let _firmware = firmware_on_this_thread_for_test("cx", "build", Caps::assumed());
        let enable = Overrides::default().with(Codec::Dts, Mode::Enabled);
        let rows = [Refusal { codec: "dts".into(), channels: 6, build: "build".into() }];
        let first = start_caps_with_audio(&rows, enable, Readiness::Ready);
        assert!(first.audio_supports("dts", 2));
        assert!(!first.audio_supports("dts", 6));
        let second = start_caps_with_audio(&[], enable.with(Codec::Dts, Mode::Disabled), Readiness::Ready);
        assert!(!second.audio_has("dts"));
        assert!(first.audio_supports("dts", 2), "later choices do not mutate an existing attempt");
        assert!(!super::super::caps().audio_has("dts"), "boot evidence remains unchanged");
    }

    #[test]
    fn overrides_retain_unrelated_upstream_audio_codecs() {
        let mut caps = super::super::Caps::assumed();
        caps.audio.push_str(",opus,flac");
        caps.audio_channels.insert("opus".into(), 8);
        caps.audio_channels.insert("flac".into(), 8);
        assert_eq!(Overrides::default().apply(&caps), caps);
        let changed = Overrides::default().with(Codec::Dts, Mode::Enabled).apply(&caps);
        assert!(changed.audio_has("opus") && changed.audio_has("flac"));
        assert_eq!(changed.audio_channels.get("opus"), Some(&8));
    }
}
