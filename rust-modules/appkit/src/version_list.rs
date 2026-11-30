//! **The Play Version list**: one row per version (`Media[]` entry) of a movie or episode, drawn
//! on two surfaces — the item menu's Play Version page (`screens::item_menu`) and the panel the
//! Detail hero's Play/Resume control opens (`screens::versions_panel`). One builder, so the two can
//! share version identity while fitting their different available widths.
//!
//! Pure over its inputs ([`MediaVersion`]s and the caller's row identity and action), so the
//! labels and the fit are host-testable without a menu or a page.
use plx_data::pms::MediaVersion;
use plx_ui::form::{FormId, FormSection, RowKind};
use plx_ui::table::Row;

/// The Play/Resume button's decision, computed from the same metadata the popup will show.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum VersionIntent {
    Play(Option<plx_plex::plex::MediaId>),
    Choose { selected: Option<plx_plex::plex::MediaId> },
}

/// Tap plays a remembered file; an unchosen multi-version title or a missing remembered
/// file opens the picker. Holding the button reopens it when a choice can be made.
/// `saved_part` is a Part ID from our stable fork, never a MediaId or an array index.
pub fn play_intent(versions: &[MediaVersion], saved_part: Option<i64>, held: bool) -> VersionIntent {
    let selected = saved_part.and_then(|part| plx_data::pms::version_for_part(versions, part));
    if (held && versions.len() >= 2)
        || (saved_part.is_some() && selected.is_none())
        || (saved_part.is_none() && versions.len() >= 2) {
        VersionIntent::Choose { selected }
    } else {
        VersionIntent::Play(selected)
    }
}

/// A different edition may use a different timeline: selecting it while resuming requires
/// an explicit Resume / Start from beginning choice. The default first file counts as the
/// previous edition until a choice has been remembered.
pub fn needs_resume_choice(versions: &[MediaVersion], previous: Option<plx_plex::plex::MediaId>,
    picked: plx_plex::plex::MediaId, resume_ms: i64, from_start: bool) -> bool {
    !from_start && resume_ms > 0
        && previous.or_else(|| versions.first().map(|v| v.id)) != Some(picked)
}

/// The list's heading: "Play Version".
pub fn title() -> &'static str {
    plx_platform::i18n::msg::browse_menu_play_version_title()
}

/// **The list as one section**, in the server's order: row `n` is `versions[n]`, identified by
/// `id(n)` and reporting `act(&versions[n])`. Every row is a button that plays.
pub fn section<Id: FormId, A, D>(
    versions: &[MediaVersion],
    id: impl Fn(u16) -> Id,
    act: impl Fn(&MediaVersion) -> A,
) -> FormSection<Id, A, D> {
    build_section(versions, None, compact_labels(versions), id, act)
}

/// Detail supplies its saved file so the checkmark stays distinct from the focused row.
pub fn section_selected<Id: FormId, A, D>(
    versions: &[MediaVersion],
    selected: Option<plx_plex::plex::MediaId>,
    id: impl Fn(u16) -> Id,
    act: impl Fn(&MediaVersion) -> A,
) -> FormSection<Id, A, D> {
    build_section(versions, selected, labels(versions), id, act)
}

fn build_section<Id: FormId, A, D>(
    versions: &[MediaVersion], selected: Option<plx_plex::plex::MediaId>,
    rows: Vec<(String, String)>, id: impl Fn(u16) -> Id, act: impl Fn(&MediaVersion) -> A,
) -> FormSection<Id, A, D> {
    let mut sec = FormSection::new(title());
    for (n, (v, (label, detail))) in versions.iter().zip(rows).enumerate() {
        let mut row = Row::new(label).server_label()
            .checked(selected.map_or(n == 0, |picked| picked == v.id));
        if !detail.is_empty() {
            row = row.detail(detail).server_detail();
        }
        sec = sec.item(id(n as u16), RowKind::Button, act(v), row);
    }
    sec
}

/// The CX picker keeps the complete format summary on every row and the file's basename
/// below it. Identical codecs must not hide the filename that distinguishes two editions.
pub fn labels(versions: &[MediaVersion]) -> Vec<(String, String)> {
    versions.iter().enumerate().map(|(index, v)| {
        let res = plx_ui::fmt::resolution(&v.resolution, v.width, v.height).unwrap_or_default();
        let codec = v.vcodec.to_ascii_uppercase();
        let range = if v.dolby_vision { "Dolby Vision" }
            else if v.hdr { "HDR" } else if !codec.is_empty() { "SDR" } else { "" };
        let container = v.container.to_ascii_uppercase();
        let audio = v.acodec.to_ascii_uppercase();
        let rate = if v.kbps > 0 { format!("{:.1} Mbps", v.kbps as f64 / 1000.0) }
            else { String::new() };
        let mut label = join_present(&[&res, &codec, range, &container, &audio, &rate], " · ");
        if label.is_empty() {
            label = format!("{} {}", plx_platform::i18n::msg::browse_detail_play_version(), index + 1);
        }
        let file = v.file.rsplit(['/', '\\']).next().unwrap_or_default().to_owned();
        (label, file)
    }).collect()
}

// Context menus retain their compact comparison; the centered chooser shows full file facts.
fn compact_labels(versions: &[MediaVersion]) -> Vec<(String, String)> {
    let video = |v: &MediaVersion| {
        let codec = crate::info_panel::video_codec_name(&v.vcodec);
        if v.hdr { format!("{codec} HDR") } else { codec }
    };
    let audio = |v: &MediaVersion| {
        let codec = plx_data::metadata::friendly_codec(&v.acodec);
        let channels = match v.channels {
            1 => plx_platform::i18n::msg::widgets_tracks_mono().to_string(),
            2 => plx_platform::i18n::msg::widgets_tracks_stereo().to_string(),
            6 => "5.1".to_string(),
            8 => "7.1".to_string(),
            _ => String::new(),
        };
        join_present(&[&codec, &channels], " ")
    };
    let container = |v: &MediaVersion| v.container.to_ascii_uppercase();
    let size = |v: &MediaVersion| if v.size > 0 { plx_ui::fmt::bytes(v.size, (1, 0, 0)) } else { String::new() };
    let facts: [&dyn Fn(&MediaVersion) -> String; 4] = [&video, &audio, &container, &size];
    let differs: Vec<bool> = facts
        .iter()
        .map(|f| versions.iter().map(|v| f(v)).collect::<std::collections::HashSet<_>>().len() > 1)
        .collect();
    versions
        .iter()
        .map(|v| {
            let rate = if v.kbps > 0 { plx_ui::fmt::bitrate(v.kbps) } else { String::new() };
            let res = plx_ui::fmt::resolution(&v.resolution, v.width, v.height).unwrap_or_default();
            let label = join_present(&[&rate, &res], " \u{b7} ");
            let shown: Vec<String> = facts
                .iter()
                .zip(&differs)
                .filter(|(_, d)| **d)
                .map(|(f, _)| f(v))
                .collect();
            let shown: Vec<&str> = shown.iter().map(String::as_str).collect();
            (label, join_present(&shown, " \u{b7} "))
        })
        .collect()
}

fn join_present(parts: &[&str], sep: &str) -> String {
    parts.iter().filter(|p| !p.is_empty()).copied().collect::<Vec<_>>().join(sep)
}

/// A pair of versions that differ in video and size and share audio and container: the fixture
/// both surfaces' tests read, so a row the menu fits and the panel fits are the same row.
#[cfg(any(test, feature = "test-support"))]
pub fn sample() -> Vec<MediaVersion> {
    let common = MediaVersion { acodec: "eac3".into(), channels: 6, container: "mkv".into(), ..Default::default() };
    vec![
        MediaVersion {
            id: plx_plex::plex::MediaId(3082), kbps: 25_200, resolution: "4k".into(), vcodec: "hevc".into(),
            size: 30 << 30, hdr: true, ..common.clone()
        },
        MediaVersion {
            id: plx_plex::plex::MediaId(3086), kbps: 10_900, resolution: "1080".into(), vcodec: "h264".into(),
            size: 8 << 30, ..common
        },
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use plx_ui::form::{Form, FormTable, RowKey};
    use std::convert::Infallible;

    #[derive(Clone, Copy, PartialEq, Eq, Debug)]
    struct Pos(u16);
    impl FormId for Pos {
        fn key(&self) -> RowKey {
            RowKey(u32::from(self.0))
        }
    }

    #[test]
    fn cx_play_and_hold_preserve_saved_files_and_reprompt_when_the_file_disappears() {
        use plx_plex::plex::MediaId;
        let a = MediaVersion { id: MediaId(7), part_id: 901, ..Default::default() };
        let b = MediaVersion { id: MediaId(8), part_id: 902, ..Default::default() };
        let versions = [a.clone(), b.clone()];
        assert_eq!(play_intent(&versions, None, false), VersionIntent::Choose { selected: None });
        assert_eq!(play_intent(&versions, Some(902), false), VersionIntent::Play(Some(MediaId(8))));
        assert_eq!(play_intent(&versions, Some(902), true), VersionIntent::Choose { selected: Some(MediaId(8)) });
        assert_eq!(play_intent(&[b, a.clone()], Some(901), false), VersionIntent::Play(Some(MediaId(7))));
        assert_eq!(play_intent(&[a.clone()], Some(902), false), VersionIntent::Choose { selected: None });
        assert_eq!(play_intent(&[a], None, false), VersionIntent::Play(None));
        assert_eq!(play_intent(&[], Some(901), false), VersionIntent::Choose { selected: None });
    }

    #[test]
    fn cx_changing_editions_asks_how_to_resume_without_penalising_the_same_file() {
        use plx_plex::plex::MediaId;
        let versions = [MediaVersion { id: MediaId(7), ..Default::default() },
            MediaVersion { id: MediaId(8), ..Default::default() }];
        assert!(needs_resume_choice(&versions, None, MediaId(8), 42_000, false));
        assert!(!needs_resume_choice(&versions, None, MediaId(7), 42_000, false));
        assert!(!needs_resume_choice(&versions, Some(MediaId(8)), MediaId(8), 42_000, false));
        assert!(needs_resume_choice(&versions, Some(MediaId(8)), MediaId(7), 42_000, false));
        assert!(!needs_resume_choice(&versions, None, MediaId(8), 0, false));
        assert!(!needs_resume_choice(&versions, None, MediaId(8), 42_000, true));
    }

    #[test]
    fn cx_rows_keep_full_format_facts_and_filename_even_when_versions_match() {
        let _g = plx_platform::i18n::language_on_this_thread_for_test(plx_platform::i18n::Preference::En);
        let mut versions = sample();
        versions[0].dolby_vision = true;
        versions[0].file = "/films/Film.Directors.Cut.mkv".into();
        versions[1].file = "C:\\films\\Film.Theatrical.mkv".into();
        let rows = labels(&versions);
        assert_eq!(rows[0].0, "4K · HEVC · Dolby Vision · MKV · EAC3 · 25.2 Mbps");
        assert_eq!(rows[1].0, "1080p · H264 · SDR · MKV · EAC3 · 10.9 Mbps");
        assert_eq!(rows[0].1, "Film.Directors.Cut.mkv");
        assert_eq!(rows[1].1, "Film.Theatrical.mkv");
        let same = vec![versions[0].clone(), versions[0].clone()];
        assert_eq!(labels(&same)[0], rows[0]);
        assert!(labels(&[MediaVersion::default()])[0].0.contains('1'));
    }

    /// The list fits a menu panel in every shipped language, measured with the device's advances.
    #[test]
    fn the_list_fits_in_every_language() {
        use plx_platform::i18n::{language_on_this_thread_for_test, SHIPPED};
        let measure = plx_base::fontcov::advances::ShippedMeasure;
        let mut out = Vec::new();
        for language in SHIPPED {
            let _guard = language_on_this_thread_for_test(language);
            let mut form: FormTable<Pos, plx_plex::plex::MediaId, Infallible> = FormTable::new(plx_ui::table_screen::BAND_BASE);
            form.set(Form::new().section(section(&sample(), Pos, |v| v.id)), None);
            form.table.compact = false;
            let tag = format!("{} versions", language.tag());
            out.extend(form.table.menu_cap_failure(&measure, &tag));
            out.extend(form.table.app_fit_failures(plx_ui::table::MENU_MAX_W, &tag));
            out.extend(form.table.app_fit_failures_hugged(&tag));
        }
        plx_ui::table::assert_no_fit_failures(&out);
    }
}
