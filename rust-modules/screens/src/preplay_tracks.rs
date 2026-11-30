//! Pre-play track choices. Changes stay local until Detail starts the selected file.
use std::{borrow::Cow, convert::Infallible};
use plx_appkit::preplay_tracks::{Id, Model};
use plx_data::pms::{MediaVersion, PreplayTracks};
use plx_machine::machine::{Canon, Cx, Delivery, Edge, Effects, EntryId, Fx, GroupId, Handled,
    InputKind, InstanceId, Key, LogicalState, Machine, MachineId, NavOp};
use plx_plex::plex::{MediaId, ServerId};
use plx_ui::form::{Activation, FormTable, RowKey};
use plx_ui::route_screen::{RouteGround, RouteLayout};
use plx_ui::screen::{DrawFrame, FocusSource, HitSource, RenderStrategy, Screen, ScreenEvent};
use plx_ui::table_screen::{Header, TablePart};
use plx_ui::frame::Budget;
use crate::registry::{AppLike, AppMsg, PageMemory};

pub const SHAPE: &str = "PreplayTracks{arg:{host:u32,sid:u32,rk:str,version:opt<u64>,part:u64,audio:opt<u64>,subtitle:opt<u64>},page:u32,picks:{part:u64,audio:opt<u64>,subtitle:opt<u64>},selection:u32,audio:[{id:u64,label:str}],subs:[{id:u64,label:str}],table:TableViewMotion}";
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Arg {
    pub host: InstanceId, pub sid: ServerId, pub rk: String,
    pub version: Option<MediaId>, pub picks: PreplayTracks,
}
pub fn write_picks(c: &mut Canon, picks: PreplayTracks) {
    c.u64(picks.part_id as u64);
    for value in [picks.audio, picks.subtitle] { c.bool(value.is_some()).u64(value.unwrap_or(0) as u64); }
}
impl LogicalState for Arg {
    fn write(&self, c: &mut Canon) {
        c.u32(self.host.0).u32(u32::from(self.sid.raw())).str(&self.rk)
            .bool(self.version.is_some()).u64(self.version.map_or(0, |v| v.0 as u64));
        write_picks(c, self.picks);
    }
    fn probe(&self, out: &mut String) { out.push_str("preplay-tracks"); }
}
pub struct PreplayTracksScreen {
    entry: EntryId, arg: Arg, model: Model,
    form: FormTable<Id, Id, Infallible>, ground: RouteGround, ground_ready: bool,
}
impl PreplayTracksScreen {
    pub fn new(entry: EntryId, arg: Arg, versions: &[MediaVersion]) -> Self {
        let selected = if arg.picks.part_id > 0 {
            // A remembered Part ID is authoritative; a missing or ambiguous file is not
            // permission to expose the default edition's tracks.
            plx_data::pms::version_for_part(versions, arg.picks.part_id)
                .filter(|id| arg.version.is_none_or(|requested| requested == *id))
                .and_then(|id| versions.iter().find(|v| v.id == id))
        } else {
            match arg.version { Some(id) => versions.iter().find(|v| v.id == id), None => versions.first() }
        };
        let model = selected.map_or_else(
            || Model::new(0, arg.picks, Vec::new(), Vec::new()),
            |v| Model::new(v.part_id, arg.picks, v.audio.clone(), v.subs.clone()));
        let mut s = Self { entry, arg, model, form: FormTable::new(plx_ui::table_screen::BAND_BASE),
            ground: RouteGround::new(), ground_ready: false };
        s.rebuild(); s
    }
    fn rebuild(&mut self) {
        self.form.table.compact = false;
        self.form.set(self.model.form(), Some(&self.model.selected()));
    }
    fn view<H: AppLike>(&self) -> TablePart<'_> {
        TablePart { table: &self.form.table, frame: RouteLayout::screen().sectioned_table(),
            group: GroupId(0), entry: self.entry, uncommitted: false, has_band: false, keys: Some(&self.form) }
    }
    fn finish<H: AppLike<Memory = PageMemory>>(&self, fx: &mut Effects<'_, H>) {
        fx.push(Fx::Nav(NavOp::Dismiss(self.entry)));
        if self.model.picks.part_id <= 0 { return; }
        fx.push(Fx::Deliver(MachineId::Instance(self.arg.host), Delivery::Screen(ScreenEvent::App(
            AppMsg::PreplayTracks { sid: self.arg.sid, rk: self.arg.rk.clone(), version: self.arg.version, picks: self.model.picks }))));
    }
}
impl LogicalState for PreplayTracksScreen {
    fn write(&self, c: &mut Canon) {
        self.arg.write(c); c.u32(self.model.page as u32); write_picks(c, self.model.picks);
        c.u32(self.form.selected_key().map_or(0, |k| k.0));
        for tracks in [&self.model.audio, &self.model.subs] {
            c.seq(tracks.len());
            for track in tracks { c.u64(track.id as u64).str(&plx_appkit::preplay_tracks::label(track)); }
        }
        self.form.table.write_motion(c);
    }
    fn probe(&self, out: &mut String) { out.push_str("preplay-tracks"); }
}
impl<H: AppLike<Memory = PageMemory>> Machine<H> for PreplayTracksScreen {
    type Ev = ScreenEvent<H>;
    fn step(&mut self, ev: &Self::Ev, _: &Cx<'_, H>, fx: &mut Effects<'_, H>) -> Handled {
        match ev {
            ScreenEvent::Tick(t) => { self.form.table.update(t.dt(), RouteLayout::screen().sectioned_table().h); }
            ScreenEvent::FocusMoved { to, .. } => {
                self.form.note_engine_key(Some(RowKey(to.elem)));
                if let Some(i) = self.form.index_of_key(RowKey(to.elem)) { self.form.table.sel = i as i32; }
            }
            ScreenEvent::Activate(key) => {
                if let Some(Activation::Action(id)) = self.form.index_of_key(RowKey(*key)).and_then(|i| self.form.activate(i)) {
                    if self.model.activate(id) { self.finish(fx); } else { self.rebuild(); }
                    fx.invalidate(plx_machine::present::Provenance::Input);
                }
            }
            ScreenEvent::Input(input) if matches!(input.kind, InputKind::Key { key: Key::Back, edge: Edge::Down, .. }) => {
                if self.model.back() { self.finish(fx); } else { self.rebuild(); }
                fx.invalidate(plx_machine::present::Provenance::Input);
            }
            _ => return Handled::No,
        }
        Handled::Yes
    }
}
plx_ui::focusable_via_view!(PreplayTracksScreen, H: [AppLike<Memory = PageMemory>], view);
impl<H: AppLike<Memory = PageMemory>> Screen<H> for PreplayTracksScreen {
    fn name(&self) -> &'static str { "preplay_tracks" }
    fn state(&self) -> &dyn LogicalState { self }
    fn crumb(&self, _: &Cx<'_, H>) -> Option<Cow<'_, str>> { None }
    fn prepare(&mut self, _: &mut Budget, _: &Cx<'_, H>) {}
    fn draw(&mut self, f: &mut DrawFrame<'_, '_, H>) {
        if self.ground.draw_host(f.painter.alpha(f.page_alpha)) { f.request_frame(); }
        Header::new(RouteLayout::screen(), None, self.model.title(), "").paint(f.painter, f.measure);
        let frame = RouteLayout::screen().sectioned_table();
        plx_ui::screen::Part::<H>::draw(&mut self.view::<H>(), f, frame);
        self.ground_ready = f.page_alpha >= 0.995;
    }
    fn ground_ready(&self) -> bool { self.ground_ready }
    fn render(&self) -> RenderStrategy { RenderStrategy::Page }
    fn focus_source(&self) -> FocusSource { FocusSource::Engine }
    fn hit_source(&self) -> HitSource { HitSource::Engine }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn a_missing_remembered_part_never_exposes_the_default_versions_tracks() {
        let versions = [MediaVersion { id: MediaId(1), part_id: 10,
            audio: vec![plx_data::metadata::Stream { id: 11, ..Default::default() }], ..Default::default() }];
        let arg = Arg { host: InstanceId(1), sid: ServerId::UNSET, rk: "film".into(),
            version: None, picks: PreplayTracks { part_id: 99, ..Default::default() } };
        let sheet = PreplayTracksScreen::new(EntryId(2), arg, &versions);
        assert!(sheet.model.audio.is_empty(), "a removed saved file must not substitute the default edition");
        assert_eq!(sheet.model.picks.part_id, 0);
        assert_eq!(sheet.model.selected(), Id::Done);
    }

    #[test]
    fn the_sheet_captures_the_selected_file_and_does_not_substitute_a_missing_one() {
        let versions = [MediaVersion { id: MediaId(1), part_id: 10,
            audio: vec![plx_data::metadata::Stream { id: 11, ..Default::default() }], ..Default::default() },
            MediaVersion { id: MediaId(2), part_id: 20,
            audio: vec![plx_data::metadata::Stream { id: 21, ..Default::default() }], ..Default::default() }];
        let arg = Arg { host: InstanceId(1), sid: ServerId::UNSET, rk: "film".into(),
            version: Some(MediaId(2)), picks: PreplayTracks { part_id: 20, audio: Some(21), subtitle: Some(0) } };
        let sheet = PreplayTracksScreen::new(EntryId(2), arg.clone(), &versions);
        assert_eq!(sheet.model.audio[0].id, 21);
        assert_eq!(sheet.model.picks, arg.picks);
        let missing = PreplayTracksScreen::new(EntryId(3), Arg { version: Some(MediaId(9)), ..arg }, &versions);
        assert!(missing.model.audio.is_empty());
        assert_eq!(missing.model.picks, PreplayTracks::default());
    }
}
