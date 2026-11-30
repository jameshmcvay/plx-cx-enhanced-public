//! Device audio policy and deliberately invoked DTS maintenance on the Settings stack.
use super::*;
use plx_platform::devcaps::audio::{Codec, Mode, Overrides};
use plx_platform::i18n::msg;
use plx_platform::tv::dts;
use crate::registry::DeviceAudioFacts;
use plx_ui::decision_prompt::{DecisionPrompt, PromptStep};
use plx_ui::screen::{At, Dir, Focusable, GroupSpec, Placed, Step};
use super::super::family::ALERT_GROUP;
use super::super::registry::ALERT;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Id { Codec(u8), Choice(Mode), Status, Activate }
impl FormId for Id {
    fn key(&self) -> RowKey { RowKey(match self {
        Self::Codec(i) => *i as u32, Self::Choice(m) => *m as u32,
        Self::Status => 5, Self::Activate => 6,
    }) }
}
#[derive(Clone, Copy, Debug)]
enum Action { Open, Save(Overrides), Invoke(dts::Action) }
enum Pending { Save(Overrides, Receiver<bool>), Service(Receiver<dts::Reply>) }

struct State {
    codecs: bool, codec: Option<Codec>, selected: u32, value: Overrides, status: String, busy: bool,
    confirm: u8, affirmative: bool, scroll: u32, verified: bool, active: bool,
}
impl LogicalState for State {
    fn write(&self, c: &mut Canon) {
        c.bool(self.codecs).u8(self.codec.map_or(255, |v| v as u8)).u32(self.selected)
            .bool(self.busy).str(&self.status).u8(self.confirm).bool(self.affirmative).u32(self.scroll);
        for codec in Codec::ALL { c.u8(self.value.get(codec) as u8); }
        c.bool(self.verified).bool(self.active);
    }
    fn probe(&self, out: &mut String) { out.push_str(&format!("device-audio sel={} busy={} confirm={}", self.selected, self.busy, self.confirm)); }
}

pub const SHAPE: &str = "DeviceAudioV4{codecs:bool,codec:u8,selected:u32,busy:bool,status:str,confirm:u8,affirmative:bool,scroll:u32,modes:[u8;4],verified:bool,active:bool,facts:opt<audio:str,measured:bool,readiness:u8,channels:map<str,u32>>,facts_seen:bool,fetching:bool,readiness_elapsed:u32,table:TableViewMotion}";

pub struct DeviceAudioPage {
    entry: EntryId, state: State, form: FormTable<Id, Action, SettingsPage>,
    readiness_elapsed: f32,
    facts: Option<DeviceAudioFacts>, facts_seen: bool, facts_pending: Option<Receiver<DeviceAudioFacts>>,
    alert: DecisionPrompt, proposed: Option<Action>, pending: Option<Pending>, copy: String,
}

fn mode_label(mode: Mode) -> &'static str { match mode {
    Mode::Auto => msg::settings_device_audio_auto(), Mode::Disabled => msg::settings_device_audio_disabled(),
    Mode::Enabled => msg::settings_device_audio_enabled(),
} }

fn reply_text(reply: dts::Reply) -> &'static str { match reply {
    dts::Reply::Active => msg::settings_device_audio_active(),
    dts::Reply::Inactive => msg::settings_device_audio_inactive(),
    dts::Reply::Refused => msg::settings_device_audio_refused(),
    dts::Reply::Unavailable => msg::settings_device_audio_unavailable(),
    dts::Reply::Unsupported => msg::settings_device_audio_unsupported(),
    dts::Reply::Busy => msg::settings_device_audio_busy(),
    dts::Reply::PlaybackActive => msg::settings_device_audio_playback_active(),
    dts::Reply::Unknown => msg::settings_device_audio_uncertain(),
    dts::Reply::RestartRequested => msg::settings_dts_restart_requested(),
    dts::Reply::RestartFailed => msg::settings_dts_restart_failed(),
    dts::Reply::RestartUnknown => msg::settings_dts_restart_unknown(),
    dts::Reply::RepairRequired => msg::settings_device_audio_repair_required(),
    dts::Reply::LegacyIncomplete => msg::settings_device_audio_legacy_incomplete(),
    dts::Reply::IdleRequired => msg::settings_device_audio_idle_required(),
    dts::Reply::Incompatible => msg::settings_device_audio_incompatible(),
    dts::Reply::PreflightFailed => msg::settings_device_audio_preflight_failed(),
    dts::Reply::AppReopenRequired => msg::settings_device_audio_app_reopen_required(),
} }

fn device_form(codecs: bool, codec: Option<Codec>, value: Overrides, caps: &plx_platform::devcaps::Caps,
    measured: bool, busy: bool, verified: bool, active: bool) -> Form<Id, Action, SettingsPage> {
    let mut section = FormSection::new("");
    if let Some(codec) = codec {
        for mode in [Mode::Auto, Mode::Disabled, Mode::Enabled] {
            section = section.item(Id::Choice(mode), RowKind::Choice, Action::Save(value.with(codec, mode)),
                Row::new(mode_label(mode)).checked(value.get(codec) == mode).dim(busy)).disabled(busy);
        }
    } else if codecs {
        for (i, codec) in Codec::ALL.into_iter().enumerate() {
            let provenance = if !measured { msg::settings_device_audio_unknown() }
                else if caps.audio_has(codec.id()) { msg::settings_device_audio_listed() }
                else { msg::settings_device_audio_absent() };
            let detail = format!("{} · {}", provenance, msg::settings_device_audio_unverified());
            section = section.item(Id::Codec(i as u8), RowKind::Nav(SettingsPage::DeviceCodec(i as u8)), Action::Open,
                Row::new(codec.label()).value(mode_label(value.get(codec))).detail(&detail).chevron(true).dim(busy)).disabled(busy);
        }
    } else {
        section = section.item(Id::Activate, RowKind::Toggle,
            Action::Invoke(if active { dts::Action::Restart } else { dts::Action::Activate }),
            Row::new(msg::settings_dts_title()).toggle(active)
                .value(if verified { if active { msg::settings_device_audio_on() } else { msg::settings_device_audio_off() } } else { msg::settings_enhancements_not_verified() })
                .detail(if verified { msg::settings_dts_toggle_detail() } else { msg::settings_dts_verify_first() }))
            .disabled(busy || !verified)
            .item(Id::Status, RowKind::Button, Action::Invoke(dts::Action::Status),
                Row::new(msg::settings_device_audio_status()).detail(msg::settings_device_audio_operation_detail()))
            .disabled(busy);
    }
    Form::new().section(section)
}

impl DeviceAudioPage {
    pub fn new(entry: EntryId, codec: Option<u8>) -> Self { Self::build(entry, codec, false) }
    pub fn codecs(entry: EntryId) -> Self { Self::build(entry, None, true) }
    fn build(entry: EntryId, codec: Option<u8>, codecs: bool) -> Self {
        let mut page = Self { entry, state: State {
            codecs, codec: codec.and_then(|i| Codec::ALL.get(i as usize).copied()), selected: 0,
            value: Overrides::default(),
            status: String::new(), busy: false, confirm: 0, affirmative: false, scroll: 0, verified: false, active: false,
        }, form: FormTable::new(BAND), readiness_elapsed: 2.0, facts: None, facts_seen: false, facts_pending: None, alert: DecisionPrompt::new(ALERT_GROUP, ALERT, ALERT + 1,
            msg::settings_device_audio_cancel_c(), msg::settings_device_audio_continue_c()),
            proposed: None, pending: None, copy: String::new() };
        page.rebuild(); page
    }
    fn view(&self) -> TableScreen<'_> {
        TableScreen::new(Header::new(RouteLayout::screen(), Some(if self.state.codec.is_some() { msg::settings_codecs_title() } else if self.state.codecs { msg::settings_advanced_title() } else { msg::settings_enhancements_title() }),
            self.state.codec.map_or(if self.state.codecs { msg::settings_codecs_title() } else { msg::settings_dts_title() }, Codec::label), &self.copy),
            &self.form.table, GroupId(0), self.entry).keyed(&self.form)
    }
    fn rebuild(&mut self) { self.rebuild_retaining(true); }
    fn rebuild_retaining(&mut self, retain: bool) {
        let keep = self.form.selected_id().copied().or_else(|| (!self.state.codecs && self.state.codec.is_none()).then_some(Id::Status)).filter(|_| retain)
            .or_else(|| (!retain).then(|| self.state.codec.map(|codec| Id::Choice(self.state.value.get(codec)))).flatten());
        self.copy = if self.state.status.is_empty() {
            if self.state.codec.is_some() { msg::settings_device_audio_codec_copy() }
            else if self.state.codecs { msg::settings_device_audio_copy() }
            else { msg::settings_dts_copy() }
        } else { &self.state.status }.to_owned();
        self.form.table.compact = false;
        self.form.table.header_ink = theme::TEXT_READING;
        self.form.table.list_focused = true;
        let assumed = plx_platform::devcaps::Caps::assumed();
        let (caps, measured) = self.facts.as_ref().map_or((&assumed, false), |facts| (&facts.caps, facts.measured));
        let needs_facts = self.state.codecs || self.state.codec.is_some();
        self.form.set(device_form(self.state.codecs, self.state.codec, self.state.value, caps,
            measured, self.state.busy || (needs_facts && self.facts.is_none()), self.state.verified, self.state.active), keep.as_ref());
        self.state.selected = self.form.key_at(self.form.table.sel.max(0) as usize).map_or(0, |k| k.0);
    }
    fn focus(&self, fx: &mut Effects<'_, InnerHost>, group: GroupId) {
        fx.push(Fx::Deliver(MachineId::Instance(InstanceId(0)), Delivery::Screen(ScreenEvent::Enter(
            Enter::Fresh { focus: if group == ALERT_GROUP { FocusTarget::FirstInGroup(group) }
                else { FocusTarget::Elem(FocusKey { entry: self.entry, elem: self.state.selected }) } }))));
    }
    fn start(&mut self, action: Action, fx: &mut Effects<'_, InnerHost>) {
        self.facts_pending = None; // Retire reads begun before this write; their result is stale.
        self.readiness_elapsed = 0.0;
        self.state.busy = true;
        self.state.status = if matches!(action, Action::Invoke(dts::Action::Restart)) { msg::settings_dts_restarting() } else { msg::settings_device_audio_working() }.into();
        match action {
            Action::Save(value) => {
                let (reply, receive) = mpsc::channel(); self.pending = Some(Pending::Save(value, receive));
                fx.push(Fx::App(AppFx::Preferences(PreferenceCmd::CodecOverrides { value, reply })));
            }
            Action::Invoke(action) => {
                let (reply, receive) = mpsc::channel(); self.pending = Some(Pending::Service(receive));
                fx.push(Fx::App(AppFx::Preferences(PreferenceCmd::DtsActivator { action, reply })));
            }
            Action::Open => { self.state.busy = false; }
        }
        self.rebuild(); fx.invalidate(plx_machine::present::Provenance::Input);
    }
    fn activate(&mut self, key: u32, fx: &mut Effects<'_, InnerHost>) {
        if self.state.busy { return; }
        let Some(action) = form_activate(&self.form, key, fx) else { return; };
        let confirmation = match action {
            Action::Save(value) if self.state.codec.is_some_and(|c| value.get(c) == Mode::Enabled && self.state.value.get(c) != Mode::Enabled) =>
                Some((2, msg::settings_device_audio_confirm_title_c(), msg::settings_device_audio_confirm_body())),
            Action::Invoke(dts::Action::Status) =>
                Some((3, msg::settings_device_audio_status_title_c(), msg::settings_device_audio_status_body())),
            Action::Invoke(dts::Action::Activate) =>
                Some((4, msg::settings_device_audio_activate_title_c(), msg::settings_device_audio_activate_body())),
            Action::Invoke(dts::Action::Restart) =>
                Some((5, msg::settings_dts_restart_title_c(), msg::settings_dts_restart_body())),
            _ => None,
        };
        if let Some((kind, title, body)) = confirmation {
            self.proposed = Some(action); self.state.confirm = kind; self.state.affirmative = false;
            let affirm = match action {
                Action::Invoke(dts::Action::Status) => msg::settings_device_audio_status_c(),
                Action::Invoke(dts::Action::Activate) => msg::settings_device_audio_activate_c(),
                Action::Invoke(dts::Action::Restart) => msg::settings_dts_restart_button_c(),
                _ => msg::settings_device_audio_continue_c(),
            };
            self.alert = DecisionPrompt::new(ALERT_GROUP, ALERT, ALERT + 1, msg::settings_device_audio_cancel_c(), affirm);
            self.alert.open(title, body); self.state.scroll = self.alert.scroll_target_bits();
            self.focus(fx, ALERT_GROUP); fx.invalidate(plx_machine::present::Provenance::Input);
        } else { self.start(action, fx); }
    }
}

impl Machine<InnerHost> for DeviceAudioPage {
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
                let landed = match &self.pending {
                    Some(Pending::Save(value, rx)) => match rx.try_recv() {
                        Ok(true) => { self.state.value = *value; Some(String::new()) }, Ok(false) | Err(mpsc::TryRecvError::Disconnected) => Some(msg::settings_device_audio_save_failed().into()),
                        Err(mpsc::TryRecvError::Empty) => None,
                    },
                    Some(Pending::Service(rx)) => match rx.try_recv() {
                        Ok(reply) => {
                            self.state.verified = matches!(reply, dts::Reply::Active | dts::Reply::Inactive | dts::Reply::RepairRequired);
                            if self.state.verified { self.state.active = reply == dts::Reply::Active; }
                            Some(reply_text(reply).into())
                        },
                        Err(mpsc::TryRecvError::Disconnected) => {
                            self.state.verified = false;
                            Some(msg::settings_device_audio_uncertain().into())
                        },
                        Err(mpsc::TryRecvError::Empty) => None,
                    },
                    None => None,
                };
                if let Some(status) = landed {
                    self.pending = None; self.state.busy = false; self.state.status = status;
                    self.rebuild(); fx.invalidate(plx_machine::present::Provenance::Landing(MachineId::Session));
                }
                if !self.state.busy {
                    self.readiness_elapsed = (self.readiness_elapsed + t.dt()).min(2.0);
                    let result = self.facts_pending.as_ref().map(|rx| rx.try_recv());
                    if let Some(result) = result {
                        match result {
                            Ok(facts) => {
                                let first = !self.facts_seen;
                                self.facts_seen = true;
                                self.state.value = facts.choices;
                                if self.state.verified && self.state.active && !dts::permits_audio(facts.readiness) {
                                    self.state.verified = false;
                                    self.state.status = msg::settings_device_audio_lost().into();
                                }
                                self.facts = Some(facts);
                                self.facts_pending = None;
                                self.rebuild_retaining(!first || (!self.state.codecs && self.state.codec.is_none()));
                                if first && (self.state.codecs || self.state.codec.is_some()) { self.focus(fx, GroupId(0)); }
                                fx.invalidate(plx_machine::present::Provenance::Landing(MachineId::Session));
                            }
                            Err(mpsc::TryRecvError::Disconnected) => {
                                self.facts_pending = None; self.facts = None;
                                if self.state.active { self.state.verified = false; }
                                self.state.status = msg::settings_device_audio_unavailable().into();
                                self.rebuild();
                                fx.invalidate(plx_machine::present::Provenance::Landing(MachineId::Session));
                            }
                            Err(mpsc::TryRecvError::Empty) => (),
                        }
                    }
                    let needs_facts = self.state.codecs || self.state.codec.is_some()
                        || (self.state.verified && self.state.active);
                    if needs_facts && self.facts_pending.is_none() && self.readiness_elapsed >= 2.0 {
                        self.readiness_elapsed = 0.0;
                        let (reply, receive) = mpsc::channel();
                        self.facts_pending = Some(receive);
                        fx.push(Fx::App(AppFx::Preferences(PreferenceCmd::DeviceAudioFacts { reply })));
                    }
                }
                self.form.table.update(t.dt(), RouteLayout::screen().sectioned_table().h); Handled::Yes
            }
            ScreenEvent::FocusMoved { to, .. } => { form_focus(&mut self.form, to.elem); self.state.selected = to.elem; Handled::Yes }
            ScreenEvent::Activate(key) => { self.activate(*key, fx); Handled::Yes }
            ScreenEvent::Input(InputEvent { kind: InputKind::Key { key: Key::Right, at_edge: true, .. }, .. }) => {
                if let Some(key) = cx.focus.current.and_then(|k| form_right_target(&self.form, k.elem)) {
                    self.activate(key, fx);
                }
                Handled::Yes
            }
            ScreenEvent::Input(InputEvent { kind: InputKind::Key { key: Key::Back, edge: Edge::Down, .. }, .. }) if self.state.busy => Handled::Yes,
            _ => Handled::No,
        }
    }
}

impl Focusable<InnerHost> for DeviceAudioPage {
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

impl LogicalState for DeviceAudioPage {
    fn write(&self, c: &mut Canon) {
        self.state.write(c);
        c.option(self.facts.as_ref(), |c, facts| {
            c.str(&facts.caps.audio).bool(facts.measured).u8(facts.readiness as u8);
            c.u32(facts.caps.audio_channels.len() as u32);
            for (codec, channels) in &facts.caps.audio_channels { c.str(codec).u32(*channels); }
        });
        c.bool(self.facts_seen).bool(self.facts_pending.is_some()).u32(self.readiness_elapsed.to_bits());
        self.form.table.write_motion(c);
    }
    fn probe(&self, out: &mut String) { self.state.probe(out); }
}

impl Screen<InnerHost> for DeviceAudioPage {
    fn name(&self) -> &'static str { "device_audio" }
    fn state(&self) -> &dyn LogicalState { self }
    fn crumb(&self, _cx: &Cx<'_, InnerHost>) -> Option<Cow<'_, str>> {
        Some(Cow::Borrowed(msg::settings_enhancements_title()))
    }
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
    use super::super::tests::{drive, tick, preference_commands};

    #[test]
    fn device_audio_never_calls_activator_on_open_and_requires_confirmation() {
        let _serial = plx_base::testlock::serial();
        let _session = plx_plex::plex::session::TempSession::new("device-audio-consent");
        let mut page = DeviceAudioPage::new(EntryId(0), None);
        assert_eq!(preference_commands(&drive(&mut page, tick(), 0)), 0);
        for key in [5, 6] {
            let mut page = DeviceAudioPage::new(EntryId(0), None);
            page.state.verified = true;
            page.rebuild();
            let emitted = drive(&mut page, ScreenEvent::Activate(key), key);
            assert_eq!(preference_commands(&emitted), 0);
            assert!(page.alert.is_open());
            assert!(!page.alert.choice());
            let emitted = drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(1)), ALERT);
            assert_eq!(preference_commands(&emitted), 0);
            assert!(!page.alert.is_open());
        }
        let mut page = DeviceAudioPage::new(EntryId(0), None);
        page.state.verified = true;
        page.rebuild();
        drive(&mut page, ScreenEvent::Activate(6), 6);
        let emitted = drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(2)), ALERT + 1);
        assert!(page.state.busy);
        assert!(emitted.iter().any(|e| matches!(&e.fx,
            Fx::App(AppFx::Preferences(PreferenceCmd::DtsActivator { action: dts::Action::Activate, .. })))));
        assert_eq!(preference_commands(&drive(&mut page, ScreenEvent::Activate(5), 5)), 0);
    }

    #[test]
    fn dts_toggle_waits_for_verification_and_restart_requires_explicit_confirmation() {
        let _serial = plx_base::testlock::serial();
        let _session = plx_plex::plex::session::TempSession::new("dts-toggle-verify");
        let mut page = DeviceAudioPage::new(EntryId(0), None);
        assert_eq!(preference_commands(&drive(&mut page, ScreenEvent::Activate(6), 6)), 0);
        assert!(!page.alert.is_open(), "unknown state must not offer activation");
        assert!(page.form.index_of_key(RowKey(4)).is_none(), "no visibility switch");
        drive(&mut page, ScreenEvent::Activate(5), 5);
        let effects = drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(1)), ALERT + 1);
        let reply = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::DtsActivator { action: dts::Action::Status, reply })) => Some(reply),
            _ => None,
        }).expect("explicit verification requested");
        reply.send(dts::Reply::Active).unwrap();
        drive(&mut page, tick(), 5);
        assert!(page.state.verified && page.state.active);
        assert_eq!(preference_commands(&drive(&mut page, ScreenEvent::Activate(6), 6)), 0);
        assert!(page.alert.is_open());
        assert!(!page.alert.choice(), "restart defaults to Cancel");
        assert!(page.state.active, "opening the prompt must not flip the toggle");
        assert_eq!(preference_commands(&drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(2)), ALERT)), 0);
        assert!(page.state.active && page.state.verified, "Cancel leaves DTS alone");
        for _ in 0..60 { drive(&mut page, tick(), 6); }
        drive(&mut page, ScreenEvent::Activate(6), 6);
        let effects = drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(3)), ALERT + 1);
        let reply = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::DtsActivator { action: dts::Action::Restart, reply })) => Some(reply),
            _ => None,
        }).expect("Restart is dispatched only after confirmation");
        reply.send(dts::Reply::RestartFailed).unwrap();
        drive(&mut page, tick(), 6);
        assert!(page.state.active, "a failed restart is not DTS Off");
        assert!(!page.state.verified, "verify again after a failed operation");
        assert_eq!(preference_commands(&drive(&mut page, ScreenEvent::Activate(6), 6)), 0);
    }

    fn audio_facts(choices: Overrides, readiness: dts::Readiness) -> DeviceAudioFacts {
        DeviceAudioFacts { choices, readiness, caps: plx_platform::devcaps::Caps::assumed(), measured: true }
    }

    #[test]
    fn codec_choices_wait_for_facts_and_only_confirm_a_durable_save() {
        let mut page = DeviceAudioPage::new(EntryId(0), Some(Codec::Dts as u8));
        assert_eq!(preference_commands(&drive(&mut page, ScreenEvent::Activate(Mode::Disabled as u32), 0)), 0);
        let effects = drive(&mut page, tick(), 0);
        let read = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::DeviceAudioFacts { reply })) => Some(reply),
            _ => None,
        }).expect("first tick requests read-only facts");
        read.send(audio_facts(Overrides::default(), dts::Readiness::Unmanaged)).unwrap();
        drive(&mut page, tick(), 0);
        assert!(page.facts.is_some());
        let effects = drive(&mut page, ScreenEvent::Activate(Mode::Disabled as u32), 0);
        let save = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::CodecOverrides { reply, .. })) => Some(reply),
            _ => None,
        }).expect("choice requests a save");
        assert_eq!(page.state.value.dts, Mode::Auto, "pending is not saved");
        save.send(false).unwrap();
        drive(&mut page, tick(), 0);
        assert_eq!(page.state.value.dts, Mode::Auto, "refusal keeps the observed choice");
        let effects = drive(&mut page, ScreenEvent::Activate(Mode::Disabled as u32), 0);
        let save = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::CodecOverrides { reply, .. })) => Some(reply),
            _ => None,
        }).unwrap();
        save.send(true).unwrap();
        drive(&mut page, tick(), 0);
        assert_eq!(page.state.value.dts, Mode::Disabled);
    }

    #[test]
    fn the_first_snapshot_seats_the_stored_choice() {
        let mut page = DeviceAudioPage::new(EntryId(0), Some(Codec::Dts as u8));
        let effects = drive(&mut page, tick(), 0);
        let reply = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::DeviceAudioFacts { reply })) => Some(reply),
            _ => None,
        }).unwrap();
        reply.send(audio_facts(Overrides::default().with(Codec::Dts, Mode::Enabled), dts::Readiness::Ready)).unwrap();
        drive(&mut page, tick(), 0);
        assert_eq!(page.form.selected_id(), Some(&Id::Choice(Mode::Enabled)));
    }

    #[test]
    fn starting_a_save_retires_an_older_snapshot() {
        let mut page = DeviceAudioPage::new(EntryId(0), Some(Codec::Dts as u8));
        page.facts = Some(audio_facts(Overrides::default(), dts::Readiness::Ready));
        page.rebuild();
        let effects = drive(&mut page, tick(), 0);
        let stale = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::DeviceAudioFacts { reply })) => Some(reply),
            _ => None,
        }).unwrap();
        drive(&mut page, ScreenEvent::Activate(Mode::Disabled as u32), 0);
        assert!(stale.send(audio_facts(Overrides::default(), dts::Readiness::Ready)).is_err(),
            "a late snapshot cannot replace the choice being saved");
    }

    #[test]
    fn enabling_a_codec_still_requires_confirmation_and_cancel_writes_nothing() {
        let mut page = DeviceAudioPage::new(EntryId(0), Some(Codec::Dts as u8));
        page.facts = Some(audio_facts(Overrides::default(), dts::Readiness::Unmanaged));
        page.facts_seen = true;
        page.rebuild();
        let effects = drive(&mut page, ScreenEvent::Activate(Mode::Enabled as u32), 0);
        assert_eq!(preference_commands(&effects), 0);
        assert!(page.alert.is_open());
        assert!(!page.alert.choice());
        let effects = drive(&mut page, ScreenEvent::PressCommit(plx_machine::machine::PressId(1)), ALERT);
        assert_eq!(preference_commands(&effects), 0);
        assert_eq!(page.state.value.dts, Mode::Auto);
    }

    #[test]
    fn lost_readiness_disables_the_dts_toggle_without_claiming_it_was_switched_off() {
        let mut page = DeviceAudioPage::new(EntryId(0), None);
        page.state.verified = true; page.state.active = true;
        let effects = drive(&mut page, tick(), 0);
        let read = effects.iter().find_map(|e| match &e.fx {
            Fx::App(AppFx::Preferences(PreferenceCmd::DeviceAudioFacts { reply })) => Some(reply),
            _ => None,
        }).unwrap();
        read.send(audio_facts(Overrides::default(), dts::Readiness::Unknown)).unwrap();
        drive(&mut page, tick(), 0);
        assert!(!page.state.verified);
        assert!(page.state.active, "unknown is not a confirmed Off");
        assert_eq!(preference_commands(&drive(&mut page, ScreenEvent::Activate(6), 6)), 0);
        assert!(!page.alert.is_open());
    }

    #[test]
    fn device_audio_rows_fit_all_shipped_languages_and_policy_states() {
        let mut failures = Vec::new();
        for language in plx_platform::i18n::SHIPPED {
            let _guard = plx_platform::i18n::language_on_this_thread_for_test(language);
            for mode in [Mode::Auto, Mode::Disabled, Mode::Enabled] {
                let value = Overrides { aac: mode, ac3: mode, eac3: mode, dts: mode, activator: true };
                for (codecs, codec, measured, verified, active) in [(false, None, true, false, false), (false, None, true, true, false), (false, None, true, true, true), (true, None, true, false, false), (true, None, false, false, false), (false, Some(Codec::Dts), true, false, false)] {
                    let mut form = FormTable::new(BAND);
                    form.table.compact = false;
                    form.set(device_form(codecs, codec, value, &plx_platform::devcaps::Caps::assumed(), measured, false, verified, active), None);
                    failures.extend(form.table.app_fit_failures(RouteLayout::screen().sectioned_table().w, language.tag()));
                }
            }
        }
        assert!(failures.is_empty(), "{}", failures.join("\n"));
    }
}
