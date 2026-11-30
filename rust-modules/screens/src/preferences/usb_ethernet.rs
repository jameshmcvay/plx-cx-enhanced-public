//! Explicit, temporary USB Ethernet maintenance; never triggered by playback or opening a page.
use super::*;
use plx_platform::i18n::msg;
use plx_platform::tv::usb_ethernet::{Action, Reply};
use plx_ui::decision_prompt::{DecisionPrompt, PromptStep};
use plx_ui::screen::{At, Dir, Focusable, GroupSpec, Placed, Step};
use super::super::family::ALERT_GROUP;
use super::super::registry::ALERT;

#[derive(Clone, Copy, PartialEq, Eq)]
enum Id { Toggle, Status }
impl FormId for Id { fn key(&self) -> RowKey { RowKey(match self { Self::Toggle => 0, Self::Status => 1 }) } }
struct State { selected: u32, busy: bool, reply: Option<Reply>, status: String, confirm: u8, affirmative: bool, scroll: u32 }
impl LogicalState for State {
    fn write(&self, c: &mut Canon) {
        c.u32(self.selected).bool(self.busy).u8(self.reply.map_or(255, |r| r as u8)).str(&self.status)
            .u8(self.confirm).bool(self.affirmative).u32(self.scroll);
    }
    fn probe(&self, out: &mut String) { out.push_str(&format!("usb-ethernet sel={} busy={} confirm={}", self.selected, self.busy, self.confirm)); }
}
pub const SHAPE: &str = "UsbEthernetV1{selected:u32,busy:bool,reply:u8,status:str,confirm:u8,affirmative:bool,scroll:u32}";
pub struct UsbEthernetPage {
    entry: EntryId, state: State, form: FormTable<Id, Action, SettingsPage>,
    alert: DecisionPrompt, proposed: Option<Action>, pending: Option<Receiver<Reply>>,
}
fn usb_form(busy: bool, reply: Option<Reply>) -> Form<Id, Action, SettingsPage> {
    let action = reply.and_then(Reply::action);
    let recovery = reply == Some(Reply::RecoveryRequired);
    let active = reply == Some(Reply::Active);
    let toggle = if recovery { Row::new(msg::settings_usb_restore()).detail(msg::settings_usb_restore_detail()) }
        else { Row::new(msg::settings_usb_toggle()).toggle(active)
            .value(if action.is_none() { msg::settings_enhancements_not_verified() }
                else if active { msg::settings_device_audio_on() } else { msg::settings_device_audio_off() })
            .detail(if action.is_none() { msg::settings_dts_verify_first() } else { msg::settings_usb_temporary() }) };
    Form::new().section(FormSection::new("")
        .item(Id::Toggle, if recovery { RowKind::Button } else { RowKind::Toggle }, action.unwrap_or(Action::Status), toggle)
        .disabled(busy || action.is_none())
        .item(Id::Status, RowKind::Button, Action::Status,
            Row::new(msg::settings_remote_refresh()).detail(msg::settings_usb_verify_detail()))
        .disabled(busy))
}
fn reply_text(reply: Reply) -> &'static str { match reply {
    Reply::Ready => msg::settings_usb_ready(), Reply::Active => msg::settings_usb_active(),
    Reply::Restored => msg::settings_usb_restored(), Reply::NoAdapter => msg::settings_usb_no_adapter(),
    Reply::Unsupported => msg::settings_usb_unsupported(), Reply::Conflict => msg::settings_usb_conflict(),
    Reply::RecoveryRequired => msg::settings_usb_recovery(), Reply::RolledBack => msg::settings_usb_rolled_back(),
    Reply::Refused => msg::settings_usb_refused(), Reply::Unavailable => msg::settings_usb_unavailable(),
    Reply::Unknown => msg::settings_usb_unknown(), Reply::PlaybackActive => msg::settings_usb_playback(),
} }
impl UsbEthernetPage {
    pub fn new(entry: EntryId) -> Self {
        let mut page = Self { entry, state: State { selected: 1, busy: false, reply: None,
            status: msg::settings_usb_copy().into(), confirm: 0, affirmative: false, scroll: 0 },
            form: FormTable::new(BAND), pending: None, proposed: None,
            alert: DecisionPrompt::new(ALERT_GROUP, ALERT, ALERT + 1, msg::settings_device_audio_cancel_c(), msg::settings_device_audio_continue_c()) };
        page.rebuild(); page
    }
    fn rebuild(&mut self) {
        let keep = self.form.selected_id().copied().or(Some(Id::Status));
        self.form.table.compact = false; self.form.table.header_ink = theme::TEXT_READING; self.form.table.list_focused = true;
        self.form.set(usb_form(self.state.busy, self.state.reply), keep.as_ref());
    }
    fn view(&self) -> TableScreen<'_> {
        TableScreen::new(Header::new(RouteLayout::screen(), Some(msg::settings_advanced_title()),
            msg::settings_usb_title(), &self.state.status), &self.form.table, GroupId(0), self.entry).keyed(&self.form)
    }
    fn focus(&self, fx: &mut Effects<'_, InnerHost>, group: GroupId) {
        fx.push(Fx::Deliver(MachineId::Instance(InstanceId(0)), Delivery::Screen(ScreenEvent::Enter(
            Enter::Fresh { focus: if group == ALERT_GROUP { FocusTarget::FirstInGroup(group) }
                else { FocusTarget::Elem(FocusKey { entry: self.entry, elem: self.state.selected }) } }))));
    }
    fn start(&mut self, action: Action, fx: &mut Effects<'_, InnerHost>) {
        if self.pending.is_some() { return; }
        let (reply, receive) = mpsc::channel(); self.pending = Some(receive);
        self.state.busy = true; self.state.reply = None; self.state.status = msg::settings_usb_working().into();
        self.rebuild();
        fx.push(Fx::App(AppFx::Preferences(PreferenceCmd::UsbEthernet { action, reply })));
        fx.invalidate(plx_machine::present::Provenance::Input);
    }
    fn activate(&mut self, key: u32, fx: &mut Effects<'_, InnerHost>) {
        if self.state.busy { return; }
        let Some(action) = form_activate(&self.form, key, fx) else { return; };
        if action == Action::Status { self.start(action, fx); return; }
        self.proposed = Some(action); self.state.confirm = if action == Action::Apply { 1 } else { 2 };
        self.state.affirmative = false;
        self.alert = DecisionPrompt::new(ALERT_GROUP, ALERT, ALERT + 1, msg::settings_device_audio_cancel_c(), msg::settings_device_audio_continue_c());
        self.alert.open(if action == Action::Apply { msg::settings_usb_confirm_on_c() } else { msg::settings_usb_confirm_off_c() }, msg::settings_usb_confirm_body());
        self.state.scroll = self.alert.scroll_target_bits();
        self.focus(fx, ALERT_GROUP); fx.invalidate(plx_machine::present::Provenance::Input);
    }
}
impl Machine<InnerHost> for UsbEthernetPage {
    type Ev = ScreenEvent<InnerHost>;
    fn step(&mut self, ev: &Self::Ev, cx: &Cx<'_, InnerHost>, fx: &mut Effects<'_, InnerHost>) -> Handled {
        match self.alert.step(ev, cx) {
            PromptStep::Pass => (),
            PromptStep::Done(handled) => {
                self.state.affirmative = self.alert.choice(); self.state.scroll = self.alert.scroll_target_bits(); return handled;
            }
            PromptStep::Answer(yes) => {
                self.state.confirm = 0;
                if let Some(action) = self.proposed.take().filter(|_| yes) { self.start(action, fx); }
                self.focus(fx, GroupId(0)); fx.invalidate(plx_machine::present::Provenance::Input); return Handled::Yes;
            }
        }
        match ev {
            ScreenEvent::Tick(t) => {
                self.alert.update(t.dt());
                let landed = self.pending.as_ref().and_then(|rx| match rx.try_recv() {
                    Ok(reply) => Some(reply), Err(mpsc::TryRecvError::Disconnected) => Some(Reply::Unknown),
                    Err(mpsc::TryRecvError::Empty) => None,
                });
                if let Some(reply) = landed {
                    self.pending = None; self.state.busy = false; self.state.reply = Some(reply);
                    self.state.status = reply_text(reply).into(); self.rebuild();
                    fx.invalidate(plx_machine::present::Provenance::Landing(MachineId::Session));
                }
                self.form.table.update(t.dt(), RouteLayout::screen().sectioned_table().h); Handled::Yes
            }
            ScreenEvent::FocusMoved { to, .. } => { form_focus(&mut self.form, to.elem); self.state.selected = to.elem; Handled::Yes }
            ScreenEvent::Activate(key) => { self.activate(*key, fx); Handled::Yes }
            ScreenEvent::Input(InputEvent { kind: InputKind::Key { key: Key::Right, at_edge: true, .. }, .. }) => {
                if let Some(key) = cx.focus.current.and_then(|k| form_right_target(&self.form, k.elem)) { self.activate(key, fx); }
                Handled::Yes
            }
            ScreenEvent::Input(InputEvent { kind: InputKind::Key { key: Key::Back, edge: Edge::Down, .. }, .. }) if self.state.busy => Handled::Yes,
            _ => Handled::No,
        }
    }
}

impl Focusable<InnerHost> for UsbEthernetPage {
    fn groups(&self, cx: &Cx<'_, InnerHost>, out: &mut Vec<GroupSpec>) {
        if !self.alert.groups(out, cx.measure) {
            Focusable::<InnerHost>::groups(&self.view(), cx, out)
        }
    }
    fn group_of(&self, key: &u32, cx: &Cx<'_, InnerHost>) -> Option<GroupId> {
        match self.alert.group_of(*key) {
            Some(answer) => answer,
            None => Focusable::<InnerHost>::group_of(&self.view(), key, cx),
        }
    }
    fn neighbour(&self, key: FocusKey<u32>, dir: Dir, cx: &Cx<'_, InnerHost>) -> Step<u32> {
        match self.alert.neighbour(key, dir) {
            Some(step) => step,
            None => Focusable::<InnerHost>::neighbour(&self.view(), key, dir, cx),
        }
    }
    fn place(&self, key: &u32, cx: &Cx<'_, InnerHost>, at: At) -> Option<Placed> {
        match self.alert.place(*key, cx.measure) {
            Some(placed) => placed,
            None => Focusable::<InnerHost>::place(&self.view(), key, cx, at),
        }
    }
    fn reconcile(&self, want: FocusKey<u32>, cx: &Cx<'_, InnerHost>) -> FocusKey<u32> {
        if let Some(key) = self.alert.reconcile(want) {
            return key;
        }
        if self.alert.owns(want.elem) {
            return FocusKey { entry: self.entry, elem: self.state.selected };
        }
        Focusable::<InnerHost>::reconcile(&self.view(), want, cx)
    }
    fn seat(&self, g: GroupId, from: Placed, cx: &Cx<'_, InnerHost>) -> FocusKey<u32> {
        match self.alert.seat(g, self.entry) {
            Some(key) => key,
            // A list is entered on its CHECKED option (the cursor the page opened on), wherever the
            // entry comes from — the push's `FirstInGroup` included, which a page-emitted Enter
            // cannot outrun (the surface queues its own after the page's mount effects).
            None if g == GroupId(0) && self.form.table.n_rows() > 0 =>
                FocusKey { entry: self.entry, elem: self.state.selected },
            None => Focusable::<InnerHost>::seat(&self.view(), g, from, cx),
        }
    }
}

impl Screen<InnerHost> for UsbEthernetPage {
    fn name(&self) -> &'static str { "usb_ethernet" }
    fn state(&self) -> &dyn LogicalState { &self.state }
    fn crumb(&self, _cx: &Cx<'_, InnerHost>) -> Option<Cow<'_, str>> { Some(Cow::Borrowed(msg::settings_advanced_title())) }
    fn prepare(&mut self, _b: &mut Budget, _cx: &Cx<'_, InnerHost>) {}
    fn draw(&mut self, f: &mut DrawFrame<'_, '_, InnerHost>) {
        plx_ui::screen::Part::<InnerHost>::draw(&mut self.view(), f, Rect::FULL);
        self.alert.draw(f, self.entry);
    }
    fn render(&self) -> RenderStrategy { RenderStrategy::Page }
    fn focus_source(&self) -> FocusSource { FocusSource::Engine }
    fn hit_source(&self) -> HitSource { HitSource::Engine }
}

#[cfg(test)]
mod tests {
    use super::*;
    use super::super::tests::{drive, tick};
    #[test]
    fn opening_does_nothing_and_verify_is_read_only() {
        let _serial = plx_base::testlock::serial();
        let mut page = UsbEthernetPage::new(EntryId(0));
        assert!(drive(&mut page, tick(), 1).iter().all(|e| !matches!(&e.fx, Fx::App(AppFx::Preferences(_)))));
        assert!(drive(&mut page, ScreenEvent::Activate(0), 0).iter().all(|e| !matches!(&e.fx, Fx::App(AppFx::Preferences(_)))));
        let effects = drive(&mut page, ScreenEvent::Activate(1), 1);
        assert!(effects.iter().any(|e| matches!(&e.fx, Fx::App(AppFx::Preferences(PreferenceCmd::UsbEthernet { action: Action::Status, .. })))));
    }
    #[test]
    fn both_directions_require_confirmation_and_do_not_auto_apply() {
        let _serial = plx_base::testlock::serial();
        for reply in [Reply::Ready, Reply::Active, Reply::RecoveryRequired] {
            let mut page = UsbEthernetPage::new(EntryId(0));
            page.state.reply = Some(reply); page.rebuild();
            let effects = drive(&mut page, ScreenEvent::Activate(0), 0);
            assert_eq!(page.proposed, reply.action());
            assert_ne!(page.state.confirm, 0);
            assert!(!page.state.affirmative);
            assert!(effects.iter().all(|e| !matches!(&e.fx, Fx::App(AppFx::Preferences(_)))));
            let effects = drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(1)), ALERT);
            assert!(effects.iter().all(|e| !matches!(&e.fx, Fx::App(AppFx::Preferences(_)))));
            assert_eq!(page.state.confirm, 0, "cancel closes the prompt");
            for _ in 0..60 { drive(&mut page, tick(), 0); }
            drive(&mut page, ScreenEvent::Activate(0), 0);
            let effects = drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(2)), ALERT + 1);
            let sender = effects.iter().find_map(|e| match &e.fx {
                Fx::App(AppFx::Preferences(PreferenceCmd::UsbEthernet { action, reply: sender })) => {
                    assert_eq!(Some(*action), reply.action()); Some(sender)
                }
                _ => None,
            }).expect("confirmation dispatches exactly the selected operation");
            assert!(page.state.busy);
            sender.send(Reply::Unknown).unwrap();
            drive(&mut page, tick(), 0);
            assert_eq!(page.state.reply, Some(Reply::Unknown));
            assert!(drive(&mut page, ScreenEvent::Activate(0), 0).iter().all(|e| !matches!(&e.fx, Fx::App(AppFx::Preferences(_)))));
        }
    }
    #[test]
    fn rows_fit_all_languages_and_failure_states() {
        let mut failures = Vec::new();
        for language in plx_platform::i18n::SHIPPED {
            let _guard = plx_platform::i18n::language_on_this_thread_for_test(language);
            for reply in [None, Some(Reply::Ready), Some(Reply::Active), Some(Reply::RecoveryRequired), Some(Reply::Unknown)] {
                let mut form = FormTable::new(BAND); form.table.compact = false;
                form.set(usb_form(false, reply), None);
                failures.extend(form.table.app_fit_failures(RouteLayout::screen().sectioned_table().w, language.tag()));
            }
        }
        assert!(failures.is_empty(), "{}", failures.join("\n"));
    }
}
