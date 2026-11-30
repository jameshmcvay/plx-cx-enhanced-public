//! Remote shortcuts use the shared Settings form and asynchronous device effects.
use super::*;
use plx_platform::i18n::msg;
use plx_platform::tv::remote_shortcuts::{Action, Reply, Status};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Id { Rakuten = 0, Refresh = 2 }
impl FormId for Id { fn key(&self) -> RowKey { RowKey(*self as u32) } }
struct State { selected: u32, busy: bool, checked: bool, enabled: bool, known: bool, status: String }
impl LogicalState for State {
    fn write(&self, c: &mut Canon) { c.u32(self.selected).bool(self.busy).bool(self.checked).bool(self.enabled).bool(self.known).str(&self.status); }
    fn probe(&self, out: &mut String) { out.push_str(&format!("remote-shortcuts sel={} busy={}", self.selected, self.busy)); }
}
pub const SHAPE: &str = "RemoteShortcutsV2{selected:u32,busy:bool,checked:bool,enabled:bool,known:bool,status:str}";
pub struct RemoteShortcutsPage {
    entry: EntryId, state: State, form: FormTable<Id, Action, SettingsPage>, pending: Option<Receiver<Reply>>,
    poll_elapsed: f32,
}
fn remote_form(busy: bool, known: bool, enabled: bool) -> Form<Id, Action, SettingsPage> {
    let value = |on| if !known { msg::settings_enhancements_not_verified() } else if on { msg::settings_device_audio_on() } else { msg::settings_device_audio_off() };
    Form::new().section(FormSection::new("")
        .item(Id::Rakuten, RowKind::Toggle, if enabled { Action::Disable } else { Action::Enable },
            Row::new(msg::settings_remote_rakuten()).toggle(enabled).value(value(enabled)).detail(if known { msg::settings_remote_rakuten_detail() } else { msg::settings_dts_verify_first() }))
        .disabled(busy || !known)
        .item(Id::Refresh, RowKind::Button, Action::Status,
            Row::new(msg::settings_remote_refresh()).detail(msg::settings_remote_refresh_detail()).dim(busy)))
}
fn reply_text(reply: Reply) -> &'static str { match reply {
    Reply::State { status: Status::Active, .. } => msg::settings_remote_active(),
    Reply::State { status: Status::Disabled, .. } => msg::settings_remote_disabled(),
    Reply::State { status: Status::Waiting, .. } => msg::settings_remote_waiting(),
    Reply::State { status: Status::Unsupported, .. } => msg::settings_remote_unsupported(),
    Reply::Unavailable => msg::settings_remote_unavailable(), Reply::Unknown => msg::settings_remote_unknown(),
} }
impl RemoteShortcutsPage {
    pub fn new(entry: EntryId) -> Self {
        let mut page = Self { entry, state: State { selected: 0, busy: false, checked: false, enabled: false,
            known: false, status: msg::settings_remote_copy().into() },
            form: FormTable::new(BAND), pending: None, poll_elapsed: 0.0 };
        page.rebuild(); page
    }
    fn rebuild(&mut self) {
        let keep = self.form.selected_id().copied().or(Some(Id::Refresh));
        self.form.table.compact = false; self.form.table.header_ink = theme::TEXT_READING; self.form.table.list_focused = true;
        self.form.set(remote_form(self.state.busy, self.state.known, self.state.enabled), keep.as_ref());
    }
    fn view(&self) -> TableScreen<'_> {
        TableScreen::new(Header::new(RouteLayout::screen(), Some(msg::settings_enhancements_title()),
            msg::settings_remote_title(), &self.state.status), &self.form.table, GroupId(0), self.entry).keyed(&self.form)
    }
    fn start(&mut self, action: Action, fx: &mut Effects<'_, InnerHost>) {
        if self.pending.is_some() || (action != Action::Status && !self.state.known) || matches!(action, Action::AutoOn | Action::AutoOff) { return; }
        let (reply, receive) = mpsc::channel(); self.pending = Some(receive); self.state.checked = true;
        self.poll_elapsed = 0.0;
        if action != Action::Status { self.state.busy = true; self.state.status = msg::settings_remote_working().into(); self.rebuild(); }
        fx.push(Fx::App(AppFx::Preferences(PreferenceCmd::RemoteShortcuts { action, reply })));
        fx.invalidate(plx_machine::present::Provenance::Input);
    }
}
impl Machine<InnerHost> for RemoteShortcutsPage {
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
                    self.pending = None;
                    let status = reply_text(reply);
                    let (known, enabled) = match reply {
                        Reply::State { enabled, .. } => (true, enabled), _ => (false, false),
                    };
                    let changed = self.state.busy || self.state.status != status || self.state.known != known || self.state.enabled != enabled;
                    self.state.busy = false; self.state.status = status.into();
                    self.state.known = known; self.state.enabled = enabled;
                    if changed { self.rebuild(); fx.invalidate(plx_machine::present::Provenance::Landing(MachineId::Session)); }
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
plx_ui::focusable_via_view!(RemoteShortcutsPage, InnerHost, view);
impl Screen<InnerHost> for RemoteShortcutsPage {
    fn name(&self) -> &'static str { "remote_shortcuts" }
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
    fn opening_reads_only_and_unknown_state_cannot_toggle() {
        let _serial = plx_base::testlock::serial();
        let mut page = RemoteShortcutsPage::new(EntryId(0));
        let effects = drive(&mut page, tick(), 0);
        assert_eq!(effects.iter().filter(|e| matches!(&e.fx, Fx::App(AppFx::Preferences(PreferenceCmd::RemoteShortcuts { action: Action::Status, .. })))).count(), 1);
        assert!(drive(&mut page, ScreenEvent::Activate(0), 0).iter().all(|e| !matches!(&e.fx, Fx::App(AppFx::Preferences(_)))));
    }
    #[test]
    fn remote_rows_fit_all_shipped_languages_and_states() {
        let mut failures = Vec::new();
        for language in plx_platform::i18n::SHIPPED {
            let _guard = plx_platform::i18n::language_on_this_thread_for_test(language);
            for (known, enabled) in [(false, false), (true, false), (true, true)] {
                let mut form = FormTable::new(BAND); form.table.compact = false;
                form.set(remote_form(false, known, enabled), None);
                failures.extend(form.table.app_fit_failures(RouteLayout::screen().sectioned_table().w, language.tag()));
            }
        }
        assert!(failures.is_empty(), "{}", failures.join("\n"));
    }
}
