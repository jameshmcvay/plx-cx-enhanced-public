//! Shared startup choices. Only confirmed service replies drive the controls.
use super::*;
use plx_platform::i18n::msg;
use plx_platform::tv::enhancements::{Action, Error, Feature, Phase, Preference, Reply, Snapshot, FEATURES};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Id { Automatic, Dts, Privacy, Rakuten, Usb, Apply, Open, Refresh }
impl FormId for Id { fn key(&self) -> RowKey { RowKey(*self as u32) } }
struct State { selected: u32, busy: bool, checked: bool, snapshot: Option<Snapshot>, status: String }
impl LogicalState for State {
    fn write(&self, c: &mut Canon) {
        c.u32(self.selected).bool(self.busy).bool(self.checked)
            .str(&serde_json::to_string(&self.snapshot).expect("startup snapshot serializes")).str(&self.status);
    }
    fn probe(&self, out: &mut String) { out.push_str(&format!("startup-kit sel={} busy={} known={}", self.selected, self.busy, self.snapshot.is_some())); }
}
pub const SHAPE: &str = "StartupKitV1{selected:u32,busy:bool,checked:bool,snapshot:opt<StartupSnapshotV1>,status:str}";
pub struct StartupKitPage {
    entry: EntryId, state: State, form: FormTable<Id, Action, SettingsPage>, pending: Option<Receiver<Reply>>, poll_elapsed: f32,
}
fn feature_label(feature: Feature) -> &'static str { match feature {
    Feature::Dts => msg::settings_dts_title(), Feature::Privacy => msg::settings_tv_privacy_title(),
    Feature::Rakuten => msg::settings_remote_rakuten(), Feature::Usb => msg::settings_usb_title(),
} }
fn phase_label(phase: Phase) -> &'static str { match phase {
    Phase::Idle => msg::settings_startup_idle(), Phase::Waiting => msg::settings_startup_waiting(),
    Phase::Countdown => msg::settings_startup_countdown(), Phase::Applying => msg::settings_startup_applying(),
    Phase::Complete => msg::settings_startup_complete(), Phase::Skipped => msg::settings_startup_skipped(),
    Phase::Failed => msg::settings_startup_failed(), Phase::Suspended => msg::settings_startup_suspended(),
} }
fn startup_form(busy: bool, snapshot: Option<&Snapshot>) -> Form<Id, Action, SettingsPage> {
    let editable = !busy && snapshot.is_some_and(Snapshot::editable);
    let value = |on| if snapshot.is_none() { msg::settings_enhancements_not_verified() }
        else if on { msg::settings_device_audio_on() } else { msg::settings_device_audio_off() };
    let automatic = snapshot.is_some_and(|s| s.config.automatic);
    let mut choices = FormSection::new("")
        .item(Id::Automatic, RowKind::Toggle, Action::Set(Preference::Automatic, !automatic),
            Row::new(msg::settings_startup_automatic()).toggle(automatic).value(value(automatic)).detail(msg::settings_startup_automatic_detail()))
        .disabled(!editable);
    for (feature, id) in FEATURES.into_iter().zip([Id::Dts, Id::Privacy, Id::Rakuten, Id::Usb]) {
        let on = snapshot.is_some_and(|s| s.config.selected.contains(&feature));
        choices = choices.item(id, RowKind::Toggle, Action::Set(Preference::Feature(feature), !on),
            Row::new(feature_label(feature)).toggle(on).value(value(on))).disabled(!editable);
    }
    let mut actions = FormSection::new("");
    if let Some(s) = snapshot {
        actions = actions.item(Id::Apply, RowKind::Button, Action::Apply,
            Row::new(msg::settings_startup_apply()).detail(msg::settings_startup_apply_detail()))
            .disabled(busy || !s.can_apply())
            .item(Id::Open, RowKind::Button, Action::Open,
                Row::new(msg::settings_startup_open()).detail(msg::settings_startup_open_detail()))
            .disabled(busy || s.rehearsal);
    }
    let verify = FormSection::new("").item(Id::Refresh, RowKind::Button, Action::Status,
        Row::new(msg::settings_remote_refresh()).detail(msg::settings_startup_refresh_detail())).disabled(busy);
    Form::new().section(verify).section(choices).section(actions)
}
impl StartupKitPage {
    pub fn new(entry: EntryId) -> Self {
        let mut page = Self { entry, state: State { selected: Id::Refresh as u32, busy: false, checked: false,
            snapshot: None, status: msg::settings_startup_copy().into() },
            form: FormTable::new(BAND), pending: None, poll_elapsed: 0.0 };
        page.rebuild(); page
    }
    fn rebuild(&mut self) {
        let keep = self.form.selected_id().copied().or(Some(Id::Refresh));
        self.form.table.compact = false; self.form.table.header_ink = theme::TEXT_READING; self.form.table.list_focused = true;
        self.form.set(startup_form(self.state.busy, self.state.snapshot.as_ref()), keep.as_ref());
    }
    fn view(&self) -> TableScreen<'_> {
        TableScreen::new(Header::new(RouteLayout::screen(), Some(msg::settings_enhancements_title()),
            msg::settings_startup_title(), &self.state.status), &self.form.table, GroupId(0), self.entry).keyed(&self.form)
    }
    fn start(&mut self, action: Action, fx: &mut Effects<'_, InnerHost>) {
        if self.pending.is_some() { return; }
        let allowed = match action {
            Action::Status => true,
            Action::Set(_, _) => self.state.snapshot.as_ref().is_some_and(Snapshot::editable),
            Action::Apply => self.state.snapshot.as_ref().is_some_and(Snapshot::can_apply),
            Action::Open => self.state.snapshot.as_ref().is_some_and(|s| !s.rehearsal),
        };
        if !allowed { return; }
        let (reply, receive) = mpsc::channel(); self.pending = Some(receive); self.state.checked = true;
        self.poll_elapsed = 0.0;
        if action != Action::Status { self.state.busy = true; self.state.status = msg::settings_startup_working().into(); self.rebuild(); }
        fx.push(Fx::App(AppFx::Preferences(PreferenceCmd::StartupKit { action, reply })));
        fx.invalidate(plx_machine::present::Provenance::Input);
    }
    fn land(&mut self, reply: Reply) -> bool {
        let (snapshot, status, busy) = match reply {
            Reply::State(s) => {
                let status = if s.rehearsal { msg::settings_startup_preview().into() }
                    else { format!("{} {}: {}", msg::settings_startup_copy(), msg::settings_startup_last_run(), phase_label(s.phase)) };
                (Some(s), status, false)
            }
            Reply::HandedOff => (None, msg::settings_startup_working().into(), true),
            Reply::Error(error) => (None, match error {
                Error::Unavailable => msg::settings_startup_unavailable(), Error::Unknown => msg::settings_startup_unknown(),
                Error::Refused => msg::settings_startup_refused(), Error::PlaybackActive => msg::settings_startup_playback(),
            }.into(), false),
        };
        let changed = self.state.snapshot != snapshot || self.state.status != status || self.state.busy != busy;
        self.state.snapshot = snapshot; self.state.status = status; self.state.busy = busy;
        changed
    }
}
impl Machine<InnerHost> for StartupKitPage {
    type Ev = ScreenEvent<InnerHost>;
    fn step(&mut self, ev: &Self::Ev, cx: &Cx<'_, InnerHost>, fx: &mut Effects<'_, InnerHost>) -> Handled {
        match ev {
            ScreenEvent::Tick(t) => {
                self.poll_elapsed += t.dt();
                if !self.state.busy && (!self.state.checked || self.poll_elapsed >= 3.0) { self.start(Action::Status, fx); }
                let landed = self.pending.as_ref().and_then(|rx| match rx.try_recv() {
                    Ok(reply) => Some(reply), Err(mpsc::TryRecvError::Disconnected) => Some(Reply::Error(Error::Unknown)),
                    Err(mpsc::TryRecvError::Empty) => None,
                });
                if let Some(reply) = landed {
                    self.pending = None;
                    if self.land(reply) { self.rebuild(); fx.invalidate(plx_machine::present::Provenance::Landing(MachineId::Session)); }
                }
                self.form.table.update(t.dt(), RouteLayout::screen().sectioned_table().h); Handled::Yes
            }
            ScreenEvent::FocusMoved { to, .. } => { form_focus(&mut self.form, to.elem); self.state.selected = to.elem; Handled::Yes }
            ScreenEvent::Activate(key) => {
                if !self.state.busy { if let Some(action) = form_activate(&self.form, *key, fx) { self.start(action, fx); } }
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
plx_ui::focusable_via_view!(StartupKitPage, InnerHost, view);
impl Screen<InnerHost> for StartupKitPage {
    fn name(&self) -> &'static str { word::STARTUP_KIT }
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
    use plx_platform::tv::enhancements::Config;
    use plx_ui::form::Activation;
    fn snapshot() -> Snapshot { Snapshot { schema: 1, run: "0123456789abcdef0123456789abcdef".into(),
        phase: Phase::Idle, reason: String::new(), seconds: 30, remaining: 30,
        config: Config { schema: 1, automatic: true, selected: FEATURES.to_vec() }, rows: vec![],
        restart_required: false, can_acknowledge_restart: false, rehearsal: false } }
    #[test]
    fn opening_only_reads_and_lost_status_disables_every_mutation() {
        let _serial = plx_base::testlock::serial();
        let mut page = StartupKitPage::new(EntryId(0));
        assert_eq!(page.form.selected_id(), Some(&Id::Refresh));
        assert_eq!(page.form.opening_key(), Some(Id::Refresh.key()));
        let effects = drive(&mut page, tick(), 0);
        assert!(effects.iter().any(|e| matches!(&e.fx, Fx::App(AppFx::Preferences(PreferenceCmd::StartupKit { action: Action::Status, .. })))));
        page.land(Reply::State(snapshot())); page.rebuild();
        assert!(matches!(page.form.activate(page.form.index_of_key(Id::Dts.key()).unwrap()), Some(Activation::Action(Action::Set(Preference::Feature(Feature::Dts), false)))));
        page.land(Reply::Error(Error::Unknown)); page.rebuild();
        assert!(page.form.activate(page.form.index_of_key(Id::Dts.key()).unwrap()).is_none());
        assert!(page.form.index_of_key(Id::Apply.key()).is_none());
    }
    #[test]
    fn edits_wait_for_receipts_and_an_active_run_cannot_be_started_again() {
        let _serial = plx_base::testlock::serial();
        let mut page = StartupKitPage::new(EntryId(0));
        page.land(Reply::State(snapshot())); page.rebuild();
        let effects = drive(&mut page, ScreenEvent::Activate(Id::Dts as u32), Id::Dts as u32);
        assert!(effects.iter().any(|e| matches!(&e.fx, Fx::App(AppFx::Preferences(PreferenceCmd::StartupKit { action: Action::Set(Preference::Feature(Feature::Dts), false), .. })))));
        assert!(page.state.snapshot.as_ref().unwrap().config.selected.contains(&Feature::Dts), "no optimistic preference write");
        let mut running = snapshot(); running.phase = Phase::Applying;
        page.land(Reply::State(running)); page.rebuild();
        assert!(page.form.activate(page.form.index_of_key(Id::Apply.key()).unwrap()).is_none());
    }
    #[test]
    fn startup_rows_fit_every_language_and_service_state() {
        let mut failures = Vec::new();
        for language in plx_platform::i18n::SHIPPED {
            let _guard = plx_platform::i18n::language_on_this_thread_for_test(language);
            for state in [None, Some(snapshot()), Some({ let mut s = snapshot(); s.phase = Phase::Applying; s })] {
                let mut form = FormTable::new(BAND); form.table.compact = false;
                form.set(startup_form(false, state.as_ref()), None);
                failures.extend(form.table.app_fit_failures(RouteLayout::screen().sectioned_table().w, language.tag()));
            }
        }
        assert!(failures.is_empty(), "{}", failures.join("\n"));
    }
}
