//! Centered version chooser opened from Detail's Play/Resume control.
//!
//! The captured rows stay stable while metadata refreshes behind the popup. The saved file
//! is selected when present. Switching editions with a resume point asks whether to resume
//! or start over; Back returns to the version list before dismissing. Choices are delivered
//! to the owning Detail instance, which remembers the file and starts playback.

use std::borrow::Cow;
use std::convert::Infallible;

use plx_data::pms::MediaVersion;
use plx_plex::plex::{MediaId, ServerId};
use crate::registry::{AppLike, AppMsg, PageMemory};
use plx_ui::frame::Budget;
use plx_machine::machine::{
    Canon, Cx, Delivery, Edge, Effects, EntryId, FocusKey, Fx, GroupId, Handled, InputKind,
    InstanceId, Key, LogicalState, Machine, MachineId, NavOp,
};
use plx_ui::screen::{
    Activate, At, AxisMask, Dir, DrawFrame, EdgeRule, ElemKind, FocusSource, Focusable, GroupKind,
    GroupSpec, Hover, HitSource, Placed, RenderStrategy, Screen, ScreenEvent, Scrim, Seat, Step,
    Stop,
};
use plx_ui::form::{Form, FormId, FormSection, FormTable, RowKey, RowKind};
use plx_ui::table::Row;
use plx_ui::Rect;

/// The fields [`VersionsPanelScreen::write`] canonicalises, for the recorder's shape pin (§5.4).
pub const SHAPE: &str =
    "VersionsPanel{arg:VersionsArg{host:u32,sid:u32,rk:str,previous:opt<u64>,resume_ms:u64,from_start:bool,anchor:[u32;4]},versions:[i64],pending:opt<u64>,sel:i32,table:TableViewMotion}";

/// What the container is asked to present: the Detail instance the choice is reported to, the item
/// whose versions these are, and the drawn rect of the disc it hangs off (bit-preserving, so a
/// canonical argument holds it without float equality).
#[derive(Clone, PartialEq, Eq, Debug)]
pub struct VersionsArg {
    pub host: InstanceId,
    pub sid: ServerId,
    pub rk: String,
    pub anchor: [u32; 4],
    pub previous: Option<MediaId>,
    pub resume_ms: i64,
    pub from_start: bool,
}

impl LogicalState for VersionsArg {
    fn write(&self, c: &mut Canon) {
        c.u32(self.host.0).u32(u32::from(self.sid.raw())).str(&self.rk);
        c.bool(self.previous.is_some()).u64(self.previous.map_or(0, |id| id.0) as u64)
            .u64(self.resume_ms as u64).bool(self.from_start);
        for value in self.anchor {
            c.u32(value);
        }
    }
    fn probe(&self, out: &mut String) {
        out.push_str("versions_arg");
    }
}

/// A row's identity: its position in the list captured at open (a dynamic list's documented key).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum VersionRow { Version(u16), Resume, Start }

#[derive(Clone, Copy)]
pub enum VersionAction { Version(MediaId), Resume, Start }

impl FormId for VersionRow {
    fn key(&self) -> RowKey {
        RowKey(match self { Self::Version(n) => u32::from(*n), Self::Resume => 1 << 16, Self::Start => (1 << 16) + 1 })
    }
}

/// The pinned ~20px corner radius, the item menu's and *Also available*'s.
const PANEL_RAD: f32 = 20.0;
const RISE: f32 = plx_ui::popover::Popover::RISE;

pub struct VersionsPanelScreen {
    entry: EntryId,
    arg: VersionsArg,
    /// The versions the rows were built from, in the server's order.
    versions: Vec<MediaVersion>,
    pending: Option<MediaId>,
    pub form: FormTable<VersionRow, VersionAction, Infallible>,
}

impl VersionsPanelScreen {
    pub fn new(entry: EntryId, arg: VersionsArg, versions: &[MediaVersion]) -> Self {
        let mut form = FormTable::new(plx_ui::table_screen::BAND_BASE);
        // rows carry a sub-line: the track menu's size class
        form.table.compact = false;
        let selected = arg.previous.and_then(|id| versions.iter().position(|v| v.id == id)).unwrap_or(0);
        form.set(Form::new().section(plx_appkit::version_list::section_selected(versions, arg.previous, VersionRow::Version, |v| VersionAction::Version(v.id))), Some(&VersionRow::Version(selected as u16)));
        Self { entry, arg, versions: versions.to_vec(), pending: None, form }
    }

    fn show_versions(&mut self, selected: Option<MediaId>) {
        let row = selected.and_then(|id| self.versions.iter().position(|v| v.id == id)).unwrap_or(0);
        self.form.set(Form::new().section(plx_appkit::version_list::section_selected(&self.versions, self.arg.previous,
            VersionRow::Version, |v| VersionAction::Version(v.id))), Some(&VersionRow::Version(row as u16)));
        self.pending = None;
    }

    fn back<H: AppLike>(&mut self, fx: &mut Effects<'_, H>) {
        if let Some(selected) = self.pending {
            self.show_versions(Some(selected));
            fx.invalidate(plx_machine::present::Provenance::Input);
        } else {
            self.dismiss(fx);
        }
    }

    /// Centered popup, matching the CX Play/Resume chooser.
    pub fn frame(&self, measure: &dyn plx_machine::machine::Measure) -> Rect {
        let width = self.form.table.measured_width(measure)
            .min(plx_ui::consts::SCR_W - 2.0 * plx_ui::consts::MARGIN_X);
        let height = self.form.table.measured_height()
            .min(plx_ui::consts::SCR_H - 2.0 * plx_ui::consts::MARGIN_X);
        Rect::new((plx_ui::consts::SCR_W - width) / 2.0,
            (plx_ui::consts::SCR_H - height) / 2.0, width, height)
    }

    fn dismiss<H: AppLike>(&self, fx: &mut Effects<'_, H>) {
        fx.push(Fx::Nav(NavOp::Dismiss(self.entry)));
    }

    /// Close, and report row `elem`'s version to the page. Takes the elem, not the cursor: a click
    /// names the stop it hit (`AltSourcesScreen::commit`).
    fn commit<H: AppLike>(&mut self, elem: u32, fx: &mut Effects<'_, H>) {
        let Some(plx_ui::form::Activation::Action(action)) = self.form.index_of_key(RowKey(elem))
            .and_then(|i| self.form.activate(i)) else { return };
        let (media, from_start) = match action {
            VersionAction::Version(media) => {
                if plx_appkit::version_list::needs_resume_choice(&self.versions, self.arg.previous,
                    media, self.arg.resume_ms, self.arg.from_start) {
                    self.pending = Some(media);
                    let section = FormSection::new(plx_appkit::version_list::title())
                        .item(VersionRow::Resume, RowKind::Button, VersionAction::Resume,
                            Row::new(plx_platform::i18n::msg::browse_detail_resume()))
                        .item(VersionRow::Start, RowKind::Button, VersionAction::Start,
                            Row::new(plx_platform::i18n::msg::browse_detail_play_start()));
                    self.form.set(Form::new().section(section), Some(&VersionRow::Resume));
                    fx.invalidate(plx_machine::present::Provenance::Input);
                    return;
                }
                (media, self.arg.from_start)
            }
            VersionAction::Resume => { let Some(media) = self.pending else { return }; (media, false) }
            VersionAction::Start => { let Some(media) = self.pending else { return }; (media, true) }
        };
        self.dismiss(fx);
        fx.push(Fx::Deliver(MachineId::Instance(self.arg.host),
            Delivery::Screen(ScreenEvent::App(AppMsg::PlayVersion { media, from_start }))));
    }

}

impl<H: AppLike<Memory = PageMemory>> Machine<H> for VersionsPanelScreen {
    type Ev = ScreenEvent<H>;
    fn step(&mut self, ev: &Self::Ev, cx: &Cx<'_, H>, fx: &mut Effects<'_, H>) -> Handled {
        match ev {
            ScreenEvent::Tick(tick) => {
                self.form.table.sel = cx
                    .focus
                    .current
                    .filter(|key| key.entry == self.entry)
                    .and_then(|key| self.form.index_of_key(RowKey(key.elem)))
                    .map_or(self.form.table.sel, |i| i as i32);
                self.form.table.update(tick.dt(), self.frame(cx.measure).h);
                Handled::Yes
            }
            ScreenEvent::FocusMoved { to, .. } => {
                if let Some(i) = self.form.index_of_key(RowKey(to.elem)) {
                    self.form.table.sel = i as i32;
                }
                fx.invalidate(plx_machine::present::Provenance::Input);
                Handled::Yes
            }
            ScreenEvent::Activate(elem) => {
                self.commit(*elem, fx);
                Handled::Yes
            }
            ScreenEvent::PressCommit(_) => {
                if let Some(key) = cx.focus.current {
                    self.commit(key.elem, fx);
                }
                Handled::Yes
            }
            ScreenEvent::Input(input) => match input.kind {
                InputKind::Key { key: Key::Back, edge: Edge::Down, .. } => {
                    self.back(fx);
                    Handled::Yes
                }
                _ => Handled::No,
            },
            _ => Handled::No,
        }
    }
}

/// One column of `Bare` rows over the table's own cursor, *Also available*'s `Focusable`.
impl<H: AppLike<Memory = PageMemory>> Focusable<H> for VersionsPanelScreen {
    fn groups(&self, cx: &Cx<'_, H>, out: &mut Vec<GroupSpec>) {
        out.push(GroupSpec {
            id: GroupId(0),
            kind: GroupKind::Column,
            seat: Seat::Remembered,
            reachable: AxisMask::BOTH,
            edge: [EdgeRule::Stop; 4],
            extent: self.frame(cx.measure),
            len: self.form.focusable_len(),
            elem: ElemKind::Bare,
        });
    }
    fn group_of(&self, elem: &u32, _cx: &Cx<'_, H>) -> Option<GroupId> {
        self.form.index_of_key(RowKey(*elem)).map(|_| GroupId(0))
    }
    fn neighbour(&self, key: FocusKey<u32>, dir: Dir, _cx: &Cx<'_, H>) -> Step<u32> {
        let delta = match dir {
            Dir::Up => -1,
            Dir::Down => 1,
            _ => return Step::Edge,
        };
        match self.form.step_key(RowKey(key.elem), delta) {
            Some(next) => Step::Move(FocusKey { entry: self.entry, elem: next.0 }),
            None => Step::Edge,
        }
    }
    fn place(&self, elem: &u32, cx: &Cx<'_, H>, _at: At) -> Option<Placed> {
        let index = self.form.index_of_key(RowKey(*elem))?;
        let rect = self.form.table.row_frame(self.frame(cx.measure), index as i32)?;
        Some(Placed { rect, rest_rect: rect, clip: self.frame(cx.measure), index: Some(index as u32) })
    }
    fn reconcile(&self, want: FocusKey<u32>, cx: &Cx<'_, H>) -> FocusKey<u32> {
        if self.group_of(&want.elem, cx).is_some() {
            want
        } else {
            FocusKey { entry: self.entry, elem: self.form.selected_key().or_else(|| self.form.opening_key()).map_or(0, |k| k.0) }
        }
    }
    fn seat(&self, _g: GroupId, _from: Placed, _cx: &Cx<'_, H>) -> FocusKey<u32> {
        FocusKey {
            entry: self.entry,
            elem: self.form.selected_key().or_else(|| self.form.opening_key()).map_or(0, |k| k.0),
        }
    }
}

impl LogicalState for VersionsPanelScreen {
    fn write(&self, c: &mut Canon) {
        self.arg.write(c);
        c.seq(self.versions.len());
        for version in &self.versions {
            c.u64(version.id.0 as u64);
        }
        c.bool(self.pending.is_some()).u64(self.pending.map_or(0, |id| id.0) as u64);
        c.u32(self.form.table.sel as u32);
        self.form.table.write_motion(c);
    }
    fn probe(&self, out: &mut String) {
        out.push_str("versions");
    }
}

impl<H: AppLike<Memory = PageMemory>> Screen<H> for VersionsPanelScreen {
    fn name(&self) -> &'static str {
        "versions"
    }
    fn state(&self) -> &dyn LogicalState {
        self
    }
    fn crumb(&self, _cx: &Cx<'_, H>) -> Option<Cow<'_, str>> {
        None
    }
    fn prepare(&mut self, _b: &mut Budget, _cx: &Cx<'_, H>) {}
    fn scrim(&self) -> Scrim {
        Scrim::dim(plx_ui::theme::underlay::DIM_PANEL)
    }
    fn draw(&mut self, f: &mut DrawFrame<'_, '_, H>) {
        let appear = f.page_alpha;
        let r = self.frame(f.measure);
        let p = f.painter.alpha(appear).translate(0.0, RISE * (1.0 - appear));
        let measure = f.measure;
        let field = f.underlay;
        plx_ui::profile::phase("dt.versions", || {
            plx_ui::widgets::panel_ground(p, r, PANEL_RAD, field, plx_ui::widgets::Ground::Sheet);
            self.form.table.draw(p, r, measure);
        });
        let hit_p = f.painter.alpha(appear);
        for index in 0..self.form.table.n_rows() as usize {
            let Some(elem) = self.form.key_at(index).map(|k| k.0) else {
                continue;
            };
            if let Some(placed) = <Self as Focusable<H>>::place(self, &elem, f.cx, At::Drawn) {
                f.stop(
                    hit_p,
                    Stop {
                        key: FocusKey { entry: self.entry, elem },
                        rect: placed.rect,
                        rest_rect: placed.rest_rect,
                        clip: placed.clip,
                        hover: Hover::Focus,
                        activate: Activate::Immediate,
                    },
                );
            }
        }
    }
    fn render(&self) -> RenderStrategy {
        RenderStrategy::Page
    }
    fn focus_source(&self) -> FocusSource {
        FocusSource::Engine
    }
    fn hit_source(&self) -> HitSource {
        HitSource::Engine
    }
    fn as_any(&self) -> Option<&dyn std::any::Any> {
        Some(self)
    }
    fn as_any_mut(&mut self) -> Option<&mut dyn std::any::Any> {
        Some(self)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use plx_machine::machine::Host;
    use plx_ui::screen::ScreenArg;

    #[derive(Clone)]
    struct Arg;
    impl LogicalState for Arg {
        fn write(&self, _: &mut Canon) {}
        fn probe(&self, _: &mut String) {}
    }
    impl ScreenArg for Arg {
        fn chrome(&self) -> plx_machine::machine::Chrome {
            plx_machine::machine::Chrome::None
        }
        fn id(&self) -> plx_machine::machine::ScreenId {
            plx_machine::machine::ScreenId(1)
        }
        fn title(&self) -> Option<&str> {
            None
        }
        fn same_instance(&self, _: &Self) -> bool {
            true
        }
    }
    struct HostFixture;
    impl Host for HostFixture {
        type Arg = Arg;
        type Fx = crate::registry::AppFx;
        type Msg = AppMsg;
        type Elem = u32;
        type Views<'a> = ();
        type Init = Arg;
        type Memory = PageMemory;
    }

    fn panel() -> VersionsPanelScreen {
        let anchor = [500.0f32, 600.0, 64.0, 64.0].map(f32::to_bits);
        VersionsPanelScreen::new(
            EntryId(3),
            VersionsArg { host: InstanceId(9), sid: ServerId::from_raw(1), rk: "42".into(), anchor, previous: None, resume_ms: 0, from_start: false },
            &plx_appkit::version_list::sample(),
        )
    }

    #[test]
    fn saved_file_has_a_checkmark_and_long_filenames_stay_onscreen() {
        let mut versions = plx_appkit::version_list::sample();
        versions[1].file = format!("/films/{}.mkv", "long-edition-name".repeat(30));
        let p = VersionsPanelScreen::new(EntryId(3), VersionsArg {
            host: InstanceId(9), sid: ServerId::from_raw(1), rk: "42".into(),
            anchor: [0; 4], previous: Some(versions[1].id), resume_ms: 0, from_start: false,
        }, &versions);
        assert!(!p.form.table.sections[0].rows[0].checked);
        assert!(p.form.table.sections[0].rows[1].checked);
        let frame = p.frame(&plx_base::fontcov::advances::ShippedMeasure);
        assert!(frame.x >= plx_ui::consts::MARGIN_X);
        assert!(frame.x + frame.w <= plx_ui::consts::SCR_W - plx_ui::consts::MARGIN_X);
    }

    /// OK on a row closes the panel and reports THAT version to the page that opened it.
    #[test]
    fn a_row_reports_its_version_to_the_host_page() {
        let mut p = panel();
        let mut out = Vec::new();
        let mut present = plx_machine::present::Present::new();
        let mut fx: Effects<'_, HostFixture> =
            Effects::new(&mut out, MachineId::Instance(InstanceId(4)), &mut present);
        p.commit(1, &mut fx);
        let fx: Vec<_> = out.into_iter().map(|e| e.fx).collect();
        assert!(matches!(fx.first(), Some(Fx::Nav(NavOp::Dismiss(EntryId(3))))), "the panel closes");
        let played = fx.iter().find_map(|f| match f {
            Fx::Deliver(MachineId::Instance(InstanceId(9)), Delivery::Screen(ScreenEvent::App(AppMsg::PlayVersion { media: m, from_start: false }))) => Some(*m),
            _ => None,
        });
        assert_eq!(played, Some(plx_appkit::version_list::sample()[1].id), "the host page is told which version");
    }
    #[test]
    fn changing_editions_waits_for_resume_choice_and_back_does_not_play() {
        let mut p = panel();
        p.arg.resume_ms = 42_000;
        let mut out = Vec::new();
        let mut present = plx_machine::present::Present::new();
        {
            let mut fx: Effects<'_, HostFixture> = Effects::new(&mut out, MachineId::Instance(InstanceId(4)), &mut present);
            p.commit(1, &mut fx);
        }
        assert!(out.is_empty(), "selecting another edition must not play or dismiss yet");
        assert!(p.pending.is_some());
        assert_eq!(p.form.opening_key(), Some(VersionRow::Resume.key()));
        {
            let mut fx: Effects<'_, HostFixture> = Effects::new(&mut out, MachineId::Instance(InstanceId(4)), &mut present);
            p.back(&mut fx);
        }
        assert!(p.pending.is_none());
        assert!(out.is_empty(), "Back returns to versions without playing");
        assert_eq!(p.form.selected_key(), Some(VersionRow::Version(1).key()));
        {
            let mut fx: Effects<'_, HostFixture> = Effects::new(&mut out, MachineId::Instance(InstanceId(4)), &mut present);
            p.back(&mut fx);
        }
        assert!(matches!(out[0].fx, Fx::Nav(NavOp::Dismiss(EntryId(3)))));
        assert!(!out.iter().any(|e| matches!(e.fx, Fx::Deliver(..))));
    }

    #[test]
    fn confirmation_reports_resume_or_start_for_the_selected_edition() {
        for from_start in [false, true] {
            let mut p = panel();
            p.arg.resume_ms = 42_000;
            let mut out = Vec::new();
            let mut present = plx_machine::present::Present::new();
            let mut fx: Effects<'_, HostFixture> = Effects::new(&mut out, MachineId::Instance(InstanceId(4)), &mut present);
            p.commit(1, &mut fx);
            p.commit(if from_start { VersionRow::Start } else { VersionRow::Resume }.key().0, &mut fx);
            let played = out.iter().find_map(|e| match &e.fx {
                Fx::Deliver(_, Delivery::Screen(ScreenEvent::App(AppMsg::PlayVersion {media, from_start}))) => Some((*media, *from_start)),
                _ => None,
            });
            assert_eq!(played, Some((plx_appkit::version_list::sample()[1].id, from_start)));
        }
    }

}
