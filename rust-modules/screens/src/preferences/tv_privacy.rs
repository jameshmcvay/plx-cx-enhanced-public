//! Explicit boot-only ACR/advertising controls on the shared Settings stack.
use super::*;
use plx_platform::i18n::msg;
use plx_platform::tv::privacy::{Action, Reply};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Id { Status, Apply, Restore }
impl FormId for Id { fn key(&self) -> RowKey { RowKey(*self as u32) } }
struct State { selected: u32, busy: bool, checked: bool, status: String, reply: Option<Reply> }
impl LogicalState for State {
    fn write(&self, c: &mut Canon) { c.u32(self.selected).bool(self.busy).bool(self.checked).str(&self.status).u8(self.reply.map_or(255, |r| r as u8)); }
    fn probe(&self, out: &mut String) { out.push_str(&format!("tv-privacy sel={} busy={}", self.selected, self.busy)); }
}
pub const SHAPE: &str = "TvPrivacyV2{selected:u32,busy:bool,checked:bool,status:str,reply:u8}";
pub struct TvPrivacyPage {
    entry: EntryId, state: State, form: FormTable<Id, Action, SettingsPage>, pending: Option<Receiver<Reply>>, poll_elapsed: f32,
}
fn privacy_form(busy: bool, reply: Option<Reply>) -> Form<Id, Action, SettingsPage> {
    let known = matches!(reply, Some(Reply::Blocked | Reply::Restored));
    let blocked = reply == Some(Reply::Blocked);
    let mut section = FormSection::new("")
        .item(Id::Apply, RowKind::Toggle, if blocked { Action::Restore } else { Action::Apply },
            Row::new(msg::settings_tv_privacy_toggle()).toggle(blocked)
                .value(if known { if blocked { msg::settings_device_audio_on() } else { msg::settings_device_audio_off() } } else { msg::settings_enhancements_not_verified() })
                .detail(if known { msg::settings_tv_privacy_apply_detail() } else { msg::settings_dts_verify_first() }))
        .disabled(busy || !known);
    if matches!(reply, Some(Reply::Partial | Reply::Unknown)) {
        section = section.item(Id::Restore, RowKind::Button, Action::Restore,
            Row::new(msg::settings_tv_privacy_restore()).detail(msg::settings_tv_privacy_restore_detail()))
            .disabled(busy);
    }
    Form::new().section(section.item(Id::Status, RowKind::Button, Action::Status,
        Row::new(msg::settings_tv_privacy_status()).detail(msg::settings_tv_privacy_status_detail())).disabled(busy))
}

fn reply_text(reply: Reply) -> &'static str { match reply {
    Reply::Blocked => msg::settings_tv_privacy_blocked(), Reply::Restored => msg::settings_tv_privacy_restored(),
    Reply::Partial => msg::settings_tv_privacy_partial(), Reply::Unavailable => msg::settings_tv_privacy_unavailable(),
    Reply::Unsupported => msg::settings_tv_privacy_unsupported(), Reply::PlaybackActive => msg::settings_tv_privacy_playback(),
    Reply::Unknown => msg::settings_tv_privacy_unknown(),
} }
impl TvPrivacyPage {
    pub fn new(entry: EntryId) -> Self {
        let mut page = Self { entry, state: State { selected: 0, busy: false, checked: false,
            status: msg::settings_tv_privacy_copy().into(), reply: None }, form: FormTable::new(BAND), pending: None, poll_elapsed: 0.0 };
        page.rebuild(); page
    }
    fn rebuild(&mut self) {
        let keep = self.form.selected_id().copied().or(Some(Id::Status));
        self.form.table.compact = false;
        self.form.table.header_ink = theme::TEXT_READING;
        self.form.table.list_focused = true;
        self.form.set(privacy_form(self.state.busy, self.state.reply), keep.as_ref());
    }
    fn view(&self) -> TableScreen<'_> {
        TableScreen::new(Header::new(RouteLayout::screen(), Some(msg::settings_enhancements_title()),
            msg::settings_tv_privacy_title(), &self.state.status), &self.form.table, GroupId(0), self.entry).keyed(&self.form)
    }
    fn start(&mut self, action: Action, fx: &mut Effects<'_, InnerHost>) {
        if self.state.busy { return; }
        let (reply, receive) = mpsc::channel();
        self.poll_elapsed = 0.0;
        self.pending = Some(receive); self.state.busy = true; self.state.checked = true;
        self.state.status = msg::settings_tv_privacy_working().into();
        fx.push(Fx::App(AppFx::Preferences(PreferenceCmd::TvPrivacy { action, reply })));
        self.rebuild(); fx.invalidate(plx_machine::present::Provenance::Input);
    }
}
impl Machine<InnerHost> for TvPrivacyPage {
    type Ev = ScreenEvent<InnerHost>;
    fn step(&mut self, ev: &Self::Ev, cx: &Cx<'_, InnerHost>, fx: &mut Effects<'_, InnerHost>) -> Handled {
        match ev {
            ScreenEvent::Tick(t) => {
                self.poll_elapsed += t.dt();
                if !self.state.checked || self.poll_elapsed >= 3.0 { self.start(Action::Status, fx); }
                let landed = self.pending.as_ref().and_then(|rx| match rx.try_recv() {
                    Ok(reply) => Some(reply), Err(mpsc::TryRecvError::Disconnected) => Some(Reply::Unknown),
                    Err(mpsc::TryRecvError::Empty) => None,
                });
                if let Some(reply) = landed {
                    self.pending = None; self.state.busy = false; self.state.reply = Some(reply); self.state.status = reply_text(reply).into();
                    self.rebuild(); fx.invalidate(plx_machine::present::Provenance::Landing(MachineId::Session));
                }
                self.form.table.update(t.dt(), RouteLayout::screen().sectioned_table().h); Handled::Yes
            }
            ScreenEvent::FocusMoved { to, .. } => { form_focus(&mut self.form, to.elem); self.state.selected = to.elem; Handled::Yes }
            ScreenEvent::Activate(key) => {
                if !self.state.busy {
                    if let Some(action) = form_activate(&self.form, *key, fx) { self.start(action, fx); }
                }
                Handled::Yes
            }
            ScreenEvent::Input(InputEvent { kind: InputKind::Key { key: Key::Right, at_edge: true, .. }, .. }) => {
                if !self.state.busy {
                    if let Some(key) = cx.focus.current.and_then(|k| form_right_target(&self.form, k.elem)) {
                        if let Some(action) = form_activate(&self.form, key, fx) { self.start(action, fx); }
                    }
                }
                Handled::Yes
            }
            _ => Handled::No,
        }
    }
}
plx_ui::focusable_via_view!(TvPrivacyPage, InnerHost, view);
impl Screen<InnerHost> for TvPrivacyPage {
    fn name(&self) -> &'static str { "tv_privacy" }
    fn state(&self) -> &dyn LogicalState { &self.state }
    fn crumb(&self, _cx: &Cx<'_, InnerHost>) -> Option<Cow<'_, str>> { Some(Cow::Borrowed(msg::settings_enhancements_title())) }
    fn prepare(&mut self, _b: &mut Budget, _cx: &Cx<'_, InnerHost>) {}
    fn draw(&mut self, f: &mut DrawFrame<'_, '_, InnerHost>) { plx_ui::screen::Part::<InnerHost>::draw(&mut self.view(), f, Rect::FULL); }
    fn render(&self) -> RenderStrategy { RenderStrategy::Page }
    fn focus_source(&self) -> FocusSource { FocusSource::Engine }
    fn hit_source(&self) -> HitSource { HitSource::Engine }
}

#[cfg(test)]
mod tests {
    use super::*;
    use super::super::tests::{drive, tick};
    #[test]
    fn opening_only_reads_status_and_busy_presses_do_not_apply() {
        let _serial = plx_base::testlock::serial();
        let mut page = TvPrivacyPage::new(EntryId(0));
        let emitted = drive(&mut page, tick(), 0);
        assert!(emitted.iter().any(|e| matches!(&e.fx, Fx::App(AppFx::Preferences(PreferenceCmd::TvPrivacy { action: Action::Status, .. })))));
        assert!(!emitted.iter().any(|e| matches!(&e.fx, Fx::App(AppFx::Preferences(PreferenceCmd::TvPrivacy { action: Action::Apply | Action::Restore, .. })))));
        assert!(drive(&mut page, ScreenEvent::Activate(1), 1).iter().all(|e| !matches!(&e.fx, Fx::App(AppFx::Preferences(_)))));
    }
    #[test]
    fn periodic_read_replaces_stale_on_state_without_reapplying() {
        let _serial = plx_base::testlock::serial();
        let mut page = TvPrivacyPage::new(EntryId(0));
        page.state.checked = true; page.state.reply = Some(Reply::Blocked);
        page.poll_elapsed = 3.0;
        let effects = drive(&mut page, tick(), 0);
        let reply = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::TvPrivacy { action: Action::Status, reply })) => Some(reply),
            _ => None,
        }).expect("refresh only reads status");
        reply.send(Reply::Unavailable).unwrap();
        drive(&mut page, tick(), 0);
        assert_eq!(page.state.reply, Some(Reply::Unavailable));
        assert!(drive(&mut page, ScreenEvent::Activate(1), 1).iter().all(|e| !matches!(&e.fx, Fx::App(_))));
    }

    #[test]
    fn privacy_toggle_uses_verified_state_and_keeps_recovery_for_partial_results() {
        let _serial = plx_base::testlock::serial();
        let mut page = TvPrivacyPage::new(EntryId(0));
        assert!(drive(&mut page, ScreenEvent::Activate(1), 1).iter().all(|e| !matches!(&e.fx, Fx::App(_))));
        let effects = drive(&mut page, tick(), 0);
        let reply = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::TvPrivacy { action: Action::Status, reply })) => Some(reply),
            _ => None,
        }).unwrap();
        reply.send(Reply::Blocked).unwrap();
        drive(&mut page, tick(), 0);
        let effects = drive(&mut page, ScreenEvent::Activate(1), 1);
        let reply = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::TvPrivacy { action: Action::Restore, reply })) => Some(reply),
            _ => None,
        }).expect("turning a verified On toggle off restores services");
        assert_eq!(page.state.reply, Some(Reply::Blocked), "no optimistic Off state");
        reply.send(Reply::Partial).unwrap();
        drive(&mut page, tick(), 1);
        assert!(drive(&mut page, ScreenEvent::Activate(1), 1).iter().all(|e| !matches!(&e.fx, Fx::App(_))));
        assert!(drive(&mut page, ScreenEvent::Activate(2), 2).iter().any(|e| matches!(&e.fx,
            Fx::App(AppFx::Preferences(PreferenceCmd::TvPrivacy { action: Action::Restore, .. })))));
    }

    #[test]
    fn tv_privacy_rows_fit_all_shipped_languages() {
        let mut failures = Vec::new();
        for language in plx_platform::i18n::SHIPPED {
            let _guard = plx_platform::i18n::language_on_this_thread_for_test(language);
            for reply in [None, Some(Reply::Blocked), Some(Reply::Restored), Some(Reply::Partial), Some(Reply::Unknown), Some(Reply::Unavailable)] {
            let mut form = FormTable::new(BAND);
            form.table.compact = false;
            form.set(privacy_form(false, reply), None);
            failures.extend(form.table.app_fit_failures(RouteLayout::screen().sectioned_table().w, language.tag()));
            }
        }
        assert!(failures.is_empty(), "{}", failures.join("\n"));
    }
}
