//! Low-priority detail artwork for a card the viewer has dwelled on. Render state only.

/// The exact artwork keys the destination will resolve; no metadata or media-file reads.
#[derive(Clone, Copy)]
pub struct Artwork<'a> {
    pub server: u16,
    pub item: &'a str,
    pub backdrop: &'a str,
    pub logo: &'a str,
}

/// A focused title must stay put this long before speculative artwork may be requested.
pub const DWELL_MS: u32 = 250;

#[derive(Default)]
pub struct Warmup {
    target: Option<(u16, String, String, String)>,
    since: u32,
    finished: bool,
    logo_done: bool,
}

impl Warmup {
    fn due(&mut self, target: Option<Artwork<'_>>, ms: u32) -> bool {
        let same = self.target.as_ref().zip(target).is_some_and(|(old, new)|
            old.0 == new.server && old.1 == new.item && old.2 == new.backdrop && old.3 == new.logo);
        if !same {
            self.target = target.map(|a| (a.server, a.item.into(), a.backdrop.into(), a.logo.into()));
            self.since = ms;
            self.finished = false;
            self.logo_done = false;
        }
        self.target.is_some() && !self.finished && ms.wrapping_sub(self.since) >= DWELL_MS
    }

    /// Called by the render prepare pass. Returns whether the dwell needs another frame.
    /// Busy sources wake us on delivery; capacity refusal ends this dwell instead of spinning.
    pub fn prepare(&mut self, target: Option<Artwork<'_>>, ms: u32, idle: bool,
        mut warm: impl FnMut(Artwork<'_>, bool) -> crate::tex::Warm) -> bool {
        if !self.due(target, ms) {
            return self.target.is_some() && !self.finished;
        }
        if !idle { return false; }
        let Some(art) = target else { return false; };
        if !self.logo_done {
            self.logo_done = true;
            match warm(art, true) {
                crate::tex::Warm::Claimed => return true,
                crate::tex::Warm::Full => { self.finished = true; return false; }
                crate::tex::Warm::Known => {}
            }
        }
        warm(art, false);
        self.finished = true;
        false
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn art(item: &str) -> Artwork<'_> { Artwork { server: 1, item, backdrop: "art", logo: "logo" } }

    #[test]
    fn dwell_warms_only_the_current_title_after_250ms() {
        let mut warm = Warmup::default();
        assert!(!warm.due(Some(art("a")), 0));
        assert!(!warm.due(Some(art("b")), 200));
        assert!(!warm.due(Some(art("b")), 449));
        assert!(warm.due(Some(art("b")), 450));
        warm.finished = true;
        assert!(!warm.due(Some(art("b")), 900));
        assert!(!warm.due(None, 901));
        assert!(!warm.due(Some(art("b")), 902));
        assert!(warm.due(Some(art("b")), 1152));
    }
    #[test]
    fn visible_work_wins_and_only_one_new_request_is_admitted_per_pass() {
        use crate::tex::Warm;
        let mut warm = Warmup::default();
        assert!(warm.prepare(Some(art("a")), 0, true, |_, _| panic!("before dwell")));
        assert!(!warm.prepare(Some(art("a")), 250, false, |_, _| panic!("source busy")));
        let mut requests = Vec::new();
        assert!(warm.prepare(Some(art("a")), 300, true, |a, logo| {
            requests.push((a.item.to_owned(), logo)); Warm::Claimed
        }));
        assert_eq!(requests, [("a".into(), true)]);
        assert!(!warm.prepare(Some(art("a")), 301, false, |_, _| panic!("logo in flight")));
        assert!(!warm.prepare(Some(art("a")), 400, true, |a, logo| {
            requests.push((a.item.to_owned(), logo)); Warm::Claimed
        }));
        assert_eq!(requests, [("a".into(), true), ("a".into(), false)]);
        assert!(!warm.prepare(Some(art("a")), 900, true, |_, _| panic!("already warmed")));
    }

    #[test]
    fn refusal_stops_and_navigation_cancels_the_remaining_backdrop() {
        use crate::tex::Warm;
        let mut warm = Warmup::default();
        warm.prepare(Some(art("a")), 0, true, |_, _| panic!());
        assert!(!warm.prepare(Some(art("a")), 250, true, |_, _| Warm::Full));
        assert!(!warm.prepare(Some(art("a")), 500, true, |_, _| panic!("no capacity spin")));
        warm.prepare(Some(art("b")), 501, true, |_, _| panic!());
        assert!(warm.prepare(Some(art("b")), 751, true, |_, logo| {
            assert!(logo); Warm::Claimed
        }));
        assert!(!warm.prepare(None, 752, true, |_, _| panic!("left page")));
        assert!(warm.prepare(Some(art("b")), 753, true, |_, _| panic!("fresh dwell")));
    }

    #[test]
    fn server_identity_and_artwork_changes_restart_the_dwell() {
        let mut warm = Warmup::default();
        let mut target = art("a");
        assert!(!warm.due(Some(target), 0));
        target.server = 2;
        assert!(!warm.due(Some(target), 250));
        target.logo = "new-logo";
        assert!(!warm.due(Some(target), 500));
        assert!(warm.due(Some(target), 750));
    }

}
