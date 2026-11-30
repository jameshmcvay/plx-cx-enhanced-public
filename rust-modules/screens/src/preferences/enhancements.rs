//! Device enhancements use the Settings family's shared stack, with their own menu entry.
use super::*;
use plx_platform::i18n::msg;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Id { Startup, Remote, Privacy, Usb, Dts, Codecs, Advanced, DebugText }
impl FormId for Id { fn key(&self) -> RowKey { RowKey(*self as u32) } }
pub const SHAPE: &str = "EnhancementsIndexV2{advanced:bool,selected:opt<u32>,table:TableViewMotion}";

fn enhancement_form(advanced: bool) -> Form<Id, (), SettingsPage> {
    let mut rows = FormSection::new("");
    let destinations = if advanced { vec![
        (Id::DebugText, SettingsPage::Picker(PickerKind::PlaybackDebugText), msg::settings_playback_debug_text()),
        (Id::Usb, SettingsPage::UsbEthernet, msg::settings_usb_title()),
        (Id::Codecs, SettingsPage::DeviceCodecs, msg::settings_codecs_title()),
    ] } else { vec![
        (Id::Startup, SettingsPage::StartupKit, msg::settings_startup_title()),
        (Id::Dts, SettingsPage::DeviceAudio, msg::settings_dts_title()),
        (Id::Remote, SettingsPage::RemoteShortcuts, msg::settings_remote_title()),
        (Id::Privacy, SettingsPage::TvPrivacy, msg::settings_tv_privacy_title()),
        (Id::Advanced, SettingsPage::EnhancementAdvanced, msg::settings_advanced_title()),
    ] };
    for (id, page, label) in destinations {
        rows = rows.item(id, RowKind::Nav(page), (), Row::new(label).chevron(true));
    }
    Form::new().section(rows)
}

pub struct EnhancementsPage { advanced: bool, entry: EntryId, form: FormTable<Id, (), SettingsPage> }
impl EnhancementsPage {
    pub fn new(entry: EntryId) -> Self { Self::build(entry, false) }
    pub fn advanced(entry: EntryId) -> Self { Self::build(entry, true) }
    fn build(entry: EntryId, advanced: bool) -> Self {
        let mut form = FormTable::new(BAND);
        form.table.compact = false;
        form.table.header_ink = theme::TEXT_READING;
        form.table.list_focused = true;
        form.set(enhancement_form(advanced), None);
        Self { advanced, entry, form }
    }
    fn view(&self) -> TableScreen<'_> {
        TableScreen::new(Header::new(RouteLayout::screen(), self.advanced.then_some(msg::settings_enhancements_title()),
            if self.advanced { msg::settings_advanced_title() } else { msg::settings_enhancements_title() }, ""), &self.form.table, GroupId(0), self.entry).keyed(&self.form)
    }
}
impl LogicalState for EnhancementsPage {
    fn write(&self, c: &mut Canon) {
        c.bool(self.advanced);
        c.option(self.form.selected_id(), |c, id| { c.u32(id.key().0); });
        self.form.table.write_motion(c);
    }
    fn probe(&self, out: &mut String) { out.push_str(if self.advanced { "enhancement-advanced" } else { "enhancements" }); }
}
impl Machine<InnerHost> for EnhancementsPage {
    type Ev = ScreenEvent<InnerHost>;
    fn step(&mut self, ev: &Self::Ev, cx: &Cx<'_, InnerHost>, fx: &mut Effects<'_, InnerHost>) -> Handled {
        match ev {
            ScreenEvent::Tick(t) => { self.form.table.update(t.dt(), RouteLayout::screen().sectioned_table().h); Handled::Yes }
            ScreenEvent::FocusMoved { to, .. } => { form_focus(&mut self.form, to.elem); Handled::Yes }
            ScreenEvent::Activate(key) => { form_activate(&self.form, *key, fx); Handled::Yes }
            ScreenEvent::Input(InputEvent { kind: InputKind::Key { key: Key::Right, at_edge: true, .. }, .. }) => {
                if let Some(key) = cx.focus.current.and_then(|k| form_right_target(&self.form, k.elem)) {
                    form_activate(&self.form, key, fx);
                }
                Handled::Yes
            }
            _ => Handled::No,
        }
    }
}
plx_ui::focusable_via_view!(EnhancementsPage, InnerHost, view);
impl Screen<InnerHost> for EnhancementsPage {
    fn name(&self) -> &'static str { if self.advanced { "enhancement-advanced" } else { "enhancements" } }
    fn state(&self) -> &dyn LogicalState { self }
    fn crumb(&self, _: &Cx<'_, InnerHost>) -> Option<Cow<'_, str>> { None }
    fn prepare(&mut self, _: &mut Budget, _: &Cx<'_, InnerHost>) {}
    fn draw(&mut self, f: &mut DrawFrame<'_, '_, InnerHost>) { plx_ui::screen::Part::<InnerHost>::draw(&mut self.view(), f, Rect::FULL); }
    fn render(&self) -> RenderStrategy { RenderStrategy::Page }
    fn focus_source(&self) -> FocusSource { FocusSource::Engine }
    fn hit_source(&self) -> HitSource { HitSource::Engine }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn index_rows_fit_all_languages_and_only_navigate() {
        for language in plx_platform::i18n::SHIPPED {
            let _guard = plx_platform::i18n::language_on_this_thread_for_test(language);
            let page = EnhancementsPage::new(EntryId(0));
            assert!(page.form.table.app_fit_failures(RouteLayout::screen().sectioned_table().w, language.tag()).is_empty());
            let advanced = EnhancementsPage::advanced(EntryId(1));
            assert!(advanced.form.table.app_fit_failures(RouteLayout::screen().sectioned_table().w, language.tag()).is_empty());
            assert!(page.form.index_of_key(Id::DebugText.key()).is_none());
            for id in [Id::DebugText, Id::Usb, Id::Codecs] {
                assert!(page.form.index_of_key(id.key()).is_none());
                assert!(matches!(advanced.form.activate(advanced.form.index_of_key(id.key()).unwrap()), Some(plx_ui::form::Activation::Push(_))));
            }
            for id in [Id::Startup, Id::Dts, Id::Remote, Id::Privacy, Id::Advanced] {
                assert!(matches!(page.form.activate(page.form.index_of_key(id.key()).unwrap()), Some(plx_ui::form::Activation::Push(_))));
            }
        }
    }
}
