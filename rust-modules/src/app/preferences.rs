//! Live executor for Settings preference effects. The bridge's controlled-IO guard must admit
//! the effect before this entrypoint: profile capture, thread admission and persistence all live
//! here, never in a screen constructor or step.
mod marker_access;
pub(crate) use marker_access::MarkerAccessRunner;
use plx_media::route::{choose, Choice, How};
use plx_plex::plex::account::{PreferenceError, PreferenceRequest};
use plx_plex::plex::session::{IntroSkipPref, CreditsSkipPref, DolbyVisionModePref, InstantDpadSeekingPref, UriEnginePref, DeckPressPref, DirectPlayModePref, HdrOverlayBrightnessPref, NextEpisodeModePref, QualityPref,
    SkipIntervalPref, SubtitlePositionPref, SubtitleSizePref, SubtitleTonePref, TrailerAutoplayPref, HudEndTimePref, UnderPostersPref};
use plx_screens::registry::{AccountPreferenceReply, PreferenceCmd};
use std::sync::mpsc::Sender;

/// The one place a Settings pick meets the write door: each row's own `SETTINGS` policy
/// (`How::settings`) decides whether the pick is confirmed first or published at once.
fn choose_setting(choice: Choice, reply: Sender<bool>) {
    match choice {
        Choice::IntroSkip(v) => choose::<IntroSkipPref>(v, How::settings::<IntroSkipPref>(reply)),
        Choice::CreditsSkip(v) => choose::<CreditsSkipPref>(v, How::settings::<CreditsSkipPref>(reply)),
        Choice::Quality(v) => choose::<QualityPref>(v, How::settings::<QualityPref>(reply)),
        Choice::DirectPlay(v) => choose::<DirectPlayModePref>(v, How::settings::<DirectPlayModePref>(reply)),
        Choice::NextEpisode(v) => choose::<NextEpisodeModePref>(v, How::settings::<NextEpisodeModePref>(reply)),
        Choice::InstantDpadSeeking(v) => choose::<InstantDpadSeekingPref>(v, How::settings::<InstantDpadSeekingPref>(reply)),
        Choice::UriEngine(v) => choose::<UriEnginePref>(v, How::settings::<UriEnginePref>(reply)),
        Choice::DolbyVision(v) => choose::<DolbyVisionModePref>(v, How::settings::<DolbyVisionModePref>(reply)),
        Choice::SkipInterval(v) => choose::<SkipIntervalPref>(v, How::settings::<SkipIntervalPref>(reply)),
        Choice::DeckPress(v) => choose::<DeckPressPref>(v, How::settings::<DeckPressPref>(reply)),
        Choice::UnderPosters(v) => choose::<UnderPostersPref>(v, How::settings::<UnderPostersPref>(reply)),
        Choice::TrailerAutoplay(v) => choose::<TrailerAutoplayPref>(v, How::settings::<TrailerAutoplayPref>(reply)),
        Choice::HudEndTime(v) => choose::<HudEndTimePref>(v, How::settings::<HudEndTimePref>(reply)),
        Choice::SubtitleSize(v) => choose::<SubtitleSizePref>(v, How::settings::<SubtitleSizePref>(reply)),
        Choice::SubtitlePosition(v) => choose::<SubtitlePositionPref>(v, How::settings::<SubtitlePositionPref>(reply)),
        Choice::SubtitleTone(v) => choose::<SubtitleTonePref>(v, How::settings::<SubtitleTonePref>(reply)),
        Choice::HdrOverlayBrightness(v) => choose::<HdrOverlayBrightnessPref>(v, How::settings::<HdrOverlayBrightnessPref>(reply)),
    }
}

pub(super) fn execute(command: PreferenceCmd, playback_active: bool) {
    match command {
        PreferenceCmd::DeviceAudioFacts { reply } => {
            plx_base::task::spawn_small("device-audio-facts", move || {
                let facts = plx_screens::registry::DeviceAudioFacts {
                    choices: plx_plex::plex::session::peek().prefs.codec_overrides,
                    caps: plx_platform::devcaps::caps().as_ref().clone(),
                    measured: plx_platform::devcaps::measured(),
                    readiness: plx_platform::tv::dts::readiness(),
                };
                let _ = reply.send(facts);
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::CodecOverrides { value, reply } => {
            let _ = plx_base::storage_worker::submit_retained(move || {
                let _ = reply.send(plx_plex::plex::session::set_codec_overrides(value));
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::StartupKit { action, reply } => {
            use plx_platform::tv::enhancements::{self, Error, Reply};
            if action.leaves_app() && (playback_active || plx_media::route::play_pending()) {
                let _ = reply.send(Reply::Error(Error::PlaybackActive));
            } else {
                plx_base::task::spawn("startup kit", move || {
                    let _ = reply.send(enhancements::execute(action));
                    plx_machine::present::wake_from_worker();
                });
            }
        }
        PreferenceCmd::UsbEthernet { action, reply } => {
            use plx_platform::tv::usb_ethernet::{self, Action, Reply};
            if action != Action::Status && (playback_active || plx_media::route::play_pending()) {
                let _ = reply.send(Reply::PlaybackActive);
            } else {
                plx_base::task::spawn("USB Ethernet", move || {
                    let _ = reply.send(usb_ethernet::execute(action));
                    plx_machine::present::wake_from_worker();
                });
            }
        }
        PreferenceCmd::RemoteShortcuts { action, reply } => {
            plx_base::task::spawn("remote shortcuts", move || {
                let _ = reply.send(plx_platform::tv::remote_shortcuts::execute(action));
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::TvPrivacy { action, reply } => {
            use plx_platform::tv::privacy::{self, Action, Reply};
            if action != Action::Status && (playback_active || plx_media::route::play_pending()) {
                let _ = reply.send(Reply::PlaybackActive);
            } else {
                plx_base::task::spawn("TV privacy", move || {
                    let _ = reply.send(privacy::execute(action));
                    plx_machine::present::wake_from_worker();
                });
            }
        }
        PreferenceCmd::DtsActivator { action, reply } => {
            use plx_platform::tv::dts::{self, Reply};
            if playback_active || plx_media::route::play_pending() {
                let _ = reply.send(Reply::PlaybackActive);
            } else if let Some(permit) = dts::admit() {
                plx_base::task::spawn("DTS Activator", move || {
                    let _ = reply.send(permit.run(action));
                    plx_machine::present::wake_from_worker();
                });
            } else { let _ = reply.send(if dts::uncertain() { Reply::Unknown } else { Reply::Busy }); }
        }
        // These commands need the Bridge's admitted, profile-scoped feature publication.
        PreferenceCmd::EnsureMarkerAccess => {}
        PreferenceCmd::ChooseMarker { reply, .. } => { let _ = reply.send(false); }
        PreferenceCmd::Choose(Choice::IntroSkip(_) | Choice::CreditsSkip(_), reply) => { let _ = reply.send(false); }
        PreferenceCmd::Load { reply } => {
            let Some(request) = PreferenceRequest::capture() else {
                let _ = reply.send(AccountPreferenceReply {
                    request: None, outcome: Err(PreferenceError::Unavailable),
                });

                return;
            };
            // A refused spawn drops the reply sender. The screen reports its disconnected
            // receipt as retryable without claiming that an account call ran.
            plx_base::task::spawn_small("acct-prefs", move || {
                let outcome = request.load();
                let _ = reply.send(AccountPreferenceReply { request: Some(request), outcome });
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::Save { request, base, update, reply } => {
            plx_base::task::spawn_small("acct-prefs", move || {
                let outcome = request.save(&base, update);
                let _ = reply.send(AccountPreferenceReply { request: Some(request), outcome });
                plx_machine::present::wake_from_worker();
            });
        }
        // Every live setting saves through the one write door, in `choose_setting`.
        PreferenceCmd::Choose(choice, reply) => choose_setting(choice, reply),
        PreferenceCmd::AutoSignIn { on, reply } => {
            let expected = plx_plex::plex::session::peek();
            let tenure = plx_plex::plex::session::tenure();
            let _ = plx_base::storage_worker::submit_retained(move || {
                let saved = plx_plex::plex::session::update_guarded_with_outcome(|current| {
                    if current.client_id != expected.client_id || current.account_token != expected.account_token { return None; }
                    (current.auto_sign_in() != on).then(|| current.with_auto_sign_in(on))
                }, || plx_plex::plex::session::tenure() == tenure).is_some_and(|write| write.outcome.persisted());
                let _ = reply.send(saved);
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::PlaybackDebugText { enabled, reply } => {
            let _ = plx_base::storage_worker::submit_retained(move || {
                let _ = reply.send(plx_plex::plex::session::set_playback_debug_text(enabled));
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::HighBuffer { enabled, reply } => {
            let _ = plx_base::storage_worker::submit_retained(move || {
                let _ = reply.send(plx_plex::plex::session::set_high_buffer(enabled));
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::UiResolution { mode, reply } => {
            let _ = plx_base::storage_worker::submit_retained(move || {
                let _ = reply.send(plx_plex::plex::session::set_ui_resolution(mode));
                plx_machine::present::wake_from_worker();
            });
        }
        PreferenceCmd::Language { language, reply } => {
            let _ = plx_base::storage_worker::submit_retained(move || {
                let _ = reply.send(plx_plex::plex::session::set_language(language));
                plx_machine::present::wake_from_worker();
            });
        }
    }
}

pub(super) fn execute_marker(command: PreferenceCmd, view: plx_appkit::skip_policy::MarkerPrefsView) {
    if let PreferenceCmd::ChooseMarker { kind, mode, scope, reply } = command {
        if scope == 0 || scope != view.scope || !view.granted(kind) {
            let _ = reply.send(false); return;
        }
        choose_setting(match kind { plx_data::metadata::MarkerKind::Intro => Choice::IntroSkip(mode),
            plx_data::metadata::MarkerKind::Credits => Choice::CreditsSkip(mode) }, reply);
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use plx_plex::plex::session::{self, Session};
    use std::sync::mpsc::{self, Sender, TryRecvError};

    struct FullStorageQueue(Option<Sender<()>>);
    impl FullStorageQueue {
        fn new() -> Self {
            plx_base::storage_worker::drain_for_test();
            let (release, held) = mpsc::channel();
            let (started, entered) = mpsc::channel();
            let guard = Self(Some(release));
            let _ = plx_base::storage_worker::submit(move || {
                started.send(()).unwrap();
                let _ = held.recv();
            }).unwrap();
            entered.recv_timeout(std::time::Duration::from_secs(5)).unwrap();
            for _ in 0..plx_base::storage_worker::CAPACITY {
                let _ = plx_base::storage_worker::submit(|| ()).unwrap();
            }
            assert!(matches!(plx_base::storage_worker::submit(|| ()),
                Err(plx_base::storage_worker::SubmitError::Full)));
            guard
        }
    }
    impl Drop for FullStorageQueue {
        fn drop(&mut self) {
            if let Some(release) = self.0.take() { let _ = release.send(()); }
            plx_base::storage_worker::drain_for_test();
        }
    }

    fn account() -> Session {
        Session { client_id: "preference-client".into(), account_token: "synthetic-account".into(),
            ..Default::default() }.with_auto_sign_in(false)
    }

    #[test]
    fn high_buffer_waits_for_durable_storage_under_backpressure() {
        let _serial = plx_base::testlock::serial();
        let _session = session::TempSession::new("app-buffer-full");
        session::save(&account());
        let queue = FullStorageQueue::new();
        let (reply, answer) = mpsc::channel();
        execute(PreferenceCmd::HighBuffer { enabled: true, reply }, false);
        assert_eq!(answer.try_recv(), Err(TryRecvError::Empty));
        assert!(!session::peek().prefs.high_buffer);
        drop(queue);
        assert_eq!(answer.try_recv(), Ok(true));
        assert_eq!(answer.try_recv(), Err(TryRecvError::Disconnected));
        session::invalidate_for_test();
        assert!(session::load().prefs.high_buffer);
    }

    #[test]
    fn debug_text_waits_for_durable_storage_under_backpressure() {
        let _serial = plx_base::testlock::serial();
        let _session = session::TempSession::new("app-debug-full");
        session::save(&account());
        let queue = FullStorageQueue::new();
        let (reply, answer) = mpsc::channel();
        execute(PreferenceCmd::PlaybackDebugText { enabled: true, reply }, false);
        assert_eq!(answer.try_recv(), Err(TryRecvError::Empty));
        assert!(!session::peek().prefs.playback_debug_text);
        drop(queue);
        assert_eq!(answer.try_recv(), Ok(true));
        assert_eq!(answer.try_recv(), Err(TryRecvError::Disconnected));
        session::invalidate_for_test();
        assert!(session::load().prefs.playback_debug_text);
    }

    #[test]
    fn auto_sign_in_retains_a_full_worker_queue_edit() {
        let _serial = plx_base::testlock::serial();
        let _session = session::TempSession::new("app-auto-sign-in-full");
        session::save(&account());
        let queue = FullStorageQueue::new();
        let (reply, answer) = mpsc::channel();
        execute(PreferenceCmd::AutoSignIn { on: true, reply }, false);
        assert_eq!(answer.try_recv(), Err(TryRecvError::Empty), "backpressure is not a terminal refusal");
        assert!(!session::peek().auto_sign_in());
        drop(queue);
        assert_eq!(answer.try_recv(), Ok(true));
        assert_eq!(answer.try_recv(), Err(TryRecvError::Disconnected), "exactly one terminal reply");
        session::invalidate_for_test();
        assert!(session::load().auto_sign_in(), "the actual preference command persisted its edit");
    }

    #[test]
    fn auto_sign_in_retained_edit_cannot_write_after_an_account_change() {
        let _serial = plx_base::testlock::serial();
        let _session = session::TempSession::new("app-auto-sign-in-stale");
        session::save(&account());
        let queue = FullStorageQueue::new();
        let (reply, answer) = mpsc::channel();
        execute(PreferenceCmd::AutoSignIn { on: true, reply }, false);
        let mut replacement = account();
        replacement.account_token = "replacement-account".into();
        session::save(&replacement);
        let before = std::fs::read(_session.path()).unwrap();
        drop(queue);
        assert_eq!(answer.try_recv(), Ok(false));
        assert_eq!(answer.try_recv(), Err(TryRecvError::Disconnected));
        assert_eq!(std::fs::read(_session.path()).unwrap(), before, "stale work writes nothing");
        assert!(!session::peek().auto_sign_in());
    }

    #[test]
    fn browse_preferences_retains_a_full_worker_queue_edit() {
        use plx_data::stores::browse::{BrowseCmd, BrowseStore, SecKind};
        use plx_data::stores::StoreJob;
        use plx_machine::job::Port;
        let _serial = plx_base::testlock::serial();
        let _session = session::TempSession::new("app-browse-preferences-full");
        session::save(&account());
        let mut store = BrowseStore::default();
        store.seed_pins_for_test(&[false]);
        assert!(store.run_for_test(BrowseCmd::ApplyPins(vec![(0, true)])));
        let mut jobs = store.take_jobs();
        assert_eq!(jobs.len(), 1);
        let StoreJob::BrowsePreferences(job, port) = jobs.remove(0) else { panic!("preference job") };
        let addr = job.addr;
        let observer = port.clone();
        let queue = FullStorageQueue::new();
        crate::app::adapters::stores::StoreRunner::live().start(StoreJob::BrowsePreferences(job, port));
        assert!(session::peek().pins_for("").is_none());
        drop(queue);
        session::invalidate_for_test();
        let mut persisted = session::load();
        let pins = persisted.pins_for("").expect("the live runner persisted the retained edit");
        assert!(pins.asked);
        assert_eq!(pins.on.len(), 1);
        assert_eq!(pins.on[0].machine_id, "mach-test");
        assert_eq!(pins.on[0].key, 1);
        // A terminal receipt cannot be overwritten by a later addressed refusal.
        observer.refused(addr);
        observer.done(addr, plx_data::browse::preferences_job::WriteOutcome::Finished(false));
        store.observe_pin_write();
        let mut newer = pins.clone();
        newer.off = std::mem::take(&mut newer.on);
        persisted.set_pins_for("", newer);
        session::save(&persisted);
        store.append_section_for_test(0, 2, "Other", SecKind::Movie);
        assert!(!store.pinned_for_test(0), "one successful terminal releases the optimistic pin overlay");
        assert!(store.take_jobs().is_empty(), "no duplicate preference job");
    }

    #[test]
    fn browse_preferences_retained_edit_cannot_write_after_an_account_change() {
        use plx_data::stores::browse::{BrowseCmd, BrowseStore};
        let _serial = plx_base::testlock::serial();
        let _session = session::TempSession::new("app-browse-preferences-stale");
        session::save(&account());
        let mut store = BrowseStore::default();
        store.seed_pins_for_test(&[false]);
        assert!(store.run_for_test(BrowseCmd::ApplyPins(vec![(0, true)])));
        let mut jobs = store.take_jobs();
        assert_eq!(jobs.len(), 1);
        let queue = FullStorageQueue::new();
        crate::app::adapters::stores::StoreRunner::live().start(jobs.remove(0));
        let mut replacement = account();
        replacement.account_token = "replacement-account".into();
        session::save(&replacement);
        let before = std::fs::read(_session.path()).unwrap();
        drop(queue);
        assert_eq!(std::fs::read(_session.path()).unwrap(), before, "stale work writes nothing");
        assert!(session::peek().pins_for("").is_none());
    }
}

#[cfg(test)]
mod enhancement_tests {
    #[test]
    fn dts_and_privacy_changes_are_refused_during_playback() {
        use plx_platform::tv::{dts, privacy};
        for action in [dts::Action::Status, dts::Action::Activate, dts::Action::Restart] {
            let (reply, receive) = std::sync::mpsc::channel();
            super::execute(super::PreferenceCmd::DtsActivator { action, reply }, true);
            assert_eq!(receive.try_recv().unwrap(), dts::Reply::PlaybackActive);
        }
        for action in [privacy::Action::Apply, privacy::Action::Restore] {
            let (reply, receive) = std::sync::mpsc::channel();
            super::execute(super::PreferenceCmd::TvPrivacy { action, reply }, true);
            assert_eq!(receive.try_recv().unwrap(), privacy::Reply::PlaybackActive);
        }
    }
    #[test]
    fn startup_handoffs_are_refused_during_playback() {
        use plx_platform::tv::enhancements::{Action, Error, Reply};
        for action in [Action::Apply, Action::Open] {
            let (reply, receive) = std::sync::mpsc::channel();
            super::execute(super::PreferenceCmd::StartupKit { action, reply }, true);
            assert_eq!(receive.try_recv().unwrap(), Reply::Error(Error::PlaybackActive));
        }
    }
    #[test]
    fn usb_interface_changes_are_refused_during_playback() {
        use plx_platform::tv::usb_ethernet::{Action, Reply};
        for action in [Action::Apply, Action::Restore] {
            let (reply, receive) = std::sync::mpsc::channel();
            super::execute(super::PreferenceCmd::UsbEthernet { action, reply }, true);
            assert_eq!(receive.try_recv().unwrap(), Reply::PlaybackActive);
        }
    }
}
