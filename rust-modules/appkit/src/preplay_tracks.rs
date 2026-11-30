//! Local pre-play audio/subtitle form. It only edits captured choices: the owning screen
//! delivers them to Detail, and playback applies them later against fresh file metadata.
use std::convert::Infallible;
use plx_data::{metadata::Stream, pms::PreplayTracks};
use plx_platform::i18n::msg;
use plx_ui::form::{Form, FormId, FormSection, RowKey, RowKind};
use plx_ui::table::Row;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Page { Root, Audio, Subtitles }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Id { Audio, Subtitles, Done, Automatic, Off, Track(u16) }
impl FormId for Id {
    fn key(&self) -> RowKey {
        RowKey(match self {
            Self::Audio => 1, Self::Subtitles => 2, Self::Done => 3,
            Self::Automatic => 4, Self::Off => 5, Self::Track(i) => 100 + u32::from(*i),
        })
    }
}

pub struct Model {
    pub page: Page,
    pub picks: PreplayTracks,
    pub audio: Vec<Stream>,
    pub subs: Vec<Stream>,
}
impl Model {
    pub fn new(part_id: i64, picks: PreplayTracks, audio: Vec<Stream>, subs: Vec<Stream>) -> Self {
        Self { page: Page::Root, picks: picks.for_file(part_id, &audio, &subs), audio, subs }
    }
    pub fn title(&self) -> &'static str {
        match self.page { Page::Root => msg::browse_detail_tracks(), Page::Audio => msg::widgets_tracks_audio(),
            Page::Subtitles => msg::widgets_tracks_subtitles() }
    }
    pub fn selected(&self) -> Id {
        if self.picks.part_id <= 0 { return Id::Done; }
        match self.page {
            Page::Root => Id::Audio,
            Page::Audio => self.audio.iter().position(|s| Some(s.id) == self.picks.audio)
                .and_then(|i| u16::try_from(i).ok()).map(Id::Track).unwrap_or(Id::Automatic),
            Page::Subtitles if self.picks.subtitle == Some(0) => Id::Off,
            Page::Subtitles => self.subs.iter().position(|s| Some(s.id) == self.picks.subtitle)
                .and_then(|i| u16::try_from(i).ok()).map(Id::Track).unwrap_or(Id::Automatic),
        }
    }
    /// True asks the owner to close and retain choices. No request is sent to Plex here.
    pub fn activate(&mut self, id: Id) -> bool {
        if self.picks.part_id <= 0 { return id == Id::Done; }
        match (self.page, id) {
            (Page::Root, Id::Done) => return true,
            (Page::Root, Id::Audio) => self.page = Page::Audio,
            (Page::Root, Id::Subtitles) => self.page = Page::Subtitles,
            (Page::Audio | Page::Subtitles, Id::Automatic | Id::Off | Id::Track(_)) => {
                let audio = self.page == Page::Audio;
                if audio && id == Id::Off { return false; }
                let tracks = if audio { &self.audio } else { &self.subs };
                let value = match id {
                    Id::Automatic => None,
                    Id::Off => Some(0),
                    Id::Track(i) => match tracks.get(usize::from(i)).filter(|s| s.id > 0) {
                        Some(s) => Some(s.id), None => return false,
                    },
                    _ => unreachable!(),
                };
                if audio { self.picks.audio = value; } else { self.picks.subtitle = value; }
                self.page = Page::Root;
            }
            _ => {}
        }
        false
    }
    /// Back in a child list returns to the form; Back on the form retains edits and closes.
    pub fn back(&mut self) -> bool {
        if self.page == Page::Root { true } else { self.page = Page::Root; false }
    }
    pub fn form(&self) -> Form<Id, Id, Infallible> {
        let mut section = FormSection::new("");
        if self.picks.part_id <= 0 {
            return Form::new().section(section.note(msg::browse_detail_tracks_missing())
                .item(Id::Done, RowKind::Button, Id::Done, Row::new(msg::settings_done())));
        }
        if self.page == Page::Root {
            section = section
                .item(Id::Audio, RowKind::Button, Id::Audio,
                    selected_row(msg::widgets_tracks_audio(), &self.audio, self.picks.audio, false))
                .item(Id::Subtitles, RowKind::Button, Id::Subtitles,
                    selected_row(msg::widgets_tracks_subtitles(), &self.subs, self.picks.subtitle, true))
                .item(Id::Done, RowKind::Button, Id::Done, Row::new(msg::settings_done()));
        } else {
            let (tracks, picked) = if self.page == Page::Audio { (&self.audio, self.picks.audio) }
                else { (&self.subs, self.picks.subtitle) };
            section = section.item(Id::Automatic, RowKind::Button, Id::Automatic,
                Row::new(msg::browse_detail_tracks_auto()).checked(picked.is_none()));
            if self.page == Page::Subtitles {
                section = section.item(Id::Off, RowKind::Button, Id::Off,
                    Row::new(msg::widgets_tracks_off()).checked(picked == Some(0)));
            }
            for (i, track) in tracks.iter().enumerate().filter(|(_, s)| s.id > 0) {
                let Ok(i) = u16::try_from(i) else { break };
                let row = if self.page == Page::Audio {
                    crate::track_menu::audio_track_row(track, "")
                } else { Row::new(label(track)).server_label() };
                section = section.item(Id::Track(i), RowKind::Button, Id::Track(i),
                    row.checked(picked == Some(track.id)));
            }
        }
        Form::new().section(section)
    }
}

pub fn label(s: &Stream) -> String {
    let lang = if s.lang.is_empty() { &s.lang_code } else { &s.lang };
    let codec = crate::track_menu::audio_descriptor(s);
    [lang.as_str(), &s.title, &codec].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" · ")
}
fn selected_row(title: &'static str, tracks: &[Stream], selected: Option<i64>, subs: bool) -> Row {
    let row = Row::new(title);
    if subs && selected == Some(0) { return row.detail(msg::widgets_tracks_off()); }
    match selected.and_then(|id| tracks.iter().find(|s| s.id == id)) {
        Some(s) => row.detail(label(s)).server_detail(),
        None => row.detail(msg::browse_detail_tracks_auto()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn model() -> Model {
        Model::new(10, PreplayTracks::default(),
            vec![Stream { id: 11, lang: "English".into(), codec: "dts".into(), channels: 6, ..Default::default() }],
            vec![Stream { id: 12, codec: "srt".into(), ..Default::default() }])
    }
    #[test]
    fn unavailable_file_has_only_a_close_action_and_localized_guidance() {
        use plx_platform::i18n::{language_on_this_thread_for_test, SHIPPED};
        use plx_ui::form::FormTable;
        let mut missing = Model::new(0, PreplayTracks::default(), vec![], vec![]);
        assert_eq!(missing.selected(), Id::Done);
        assert!(!missing.activate(Id::Audio));
        assert_eq!(missing.page, Page::Root);
        assert!(missing.activate(Id::Done));
        let mut failures = Vec::new();
        for language in SHIPPED {
            let _guard = language_on_this_thread_for_test(language);
            for m in [&missing, &model()] {
                let mut form = FormTable::new(plx_ui::table_screen::BAND_BASE);
                form.set(m.form(), Some(&m.selected()));
                if m.picks.part_id == 0 {
                    assert_eq!(form.table.sections[0].rows.len(), 2);
                    assert_eq!(form.table.sections[0].rows[0].label, msg::browse_detail_tracks_missing());
                    assert!(form.table.sections[0].rows[0].sep, "guidance must not be actionable");
                }
                failures.extend(form.table.app_fit_failures(plx_ui::table::MENU_MAX_W, language.tag()));
            }
        }
        plx_ui::table::assert_no_fit_failures(&failures);
    }

    #[test]
    fn named_audio_keeps_technical_details_beneath_its_title() {
        let _en = plx_platform::i18n::language_on_this_thread_for_test(plx_platform::i18n::Preference::En);
        let mut m = model();
        m.audio[0].title = "Director commentary".into();
        m.audio[0].codec = "ac3".into();
        m.audio[0].bitrate = 640;
        m.activate(Id::Audio);
        let mut form = plx_ui::form::FormTable::new(plx_ui::table_screen::BAND_BASE);
        form.set(m.form(), Some(&m.selected()));
        let row = &form.table.sections[0].rows[1];
        assert_eq!(row.label, "English · Director commentary");
        assert_eq!(row.detail, "Dolby Digital 5.1 · 640 kbps");
        assert!(!m.activate(Id::Track(0)));
        assert_eq!(m.picks.audio, Some(11));
    }

    #[test]
    fn editing_is_local_and_off_is_distinct_from_automatic() {
        let mut m = model();
        assert!(!m.activate(Id::Audio));
        assert!(!m.activate(Id::Track(0)));
        assert_eq!(m.picks.audio, Some(11));
        m.activate(Id::Subtitles); m.activate(Id::Off);
        assert_eq!(m.picks.subtitle, Some(0));
        m.activate(Id::Subtitles);
        assert_eq!(m.selected(), Id::Off);
        m.activate(Id::Automatic);
        assert_eq!(m.picks.subtitle, None);
        assert!(m.activate(Id::Done));
    }
    #[test]
    fn back_retains_edits_and_invalid_rows_do_not_clear_them() {
        let mut m = model();
        m.activate(Id::Audio); m.activate(Id::Track(0));
        m.activate(Id::Audio); m.activate(Id::Track(99));
        assert_eq!(m.picks.audio, Some(11));
        assert_eq!(m.page, Page::Audio);
        assert!(!m.back()); assert!(m.back());
        let other = Model::new(20, m.picks, m.audio, m.subs);
        assert_eq!(other.picks.audio, None);
    }
}
