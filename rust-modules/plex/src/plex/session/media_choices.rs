//! Preserved CX file choices: stable Part IDs, independent of Media array order.
use super::*;

/// A locally remembered file, scoped to the household profile and stable server identity.
#[derive(Serialize, Deserialize, Default, Clone, Debug, PartialEq, Eq)]
pub struct MediaChoice {
    pub user: String,
    pub machine_id: String,
    pub rating_key: String,
    pub part_id: i64,
}
impl Session {
    pub fn media_choice(&self, user: &str, machine: &str, rk: &str) -> Option<i64> {
        self.prefs.media_choices.iter().find(|v| v.user == user && v.machine_id == machine && v.rating_key == rk)
            .map(|v| v.part_id).filter(|id| *id > 0)
    }
    pub fn set_media_choice(&mut self, user: &str, machine: &str, rk: &str, part_id: i64) {
        if machine.is_empty() || rk.is_empty() || part_id <= 0 { return; }
        self.prefs.media_choices.retain(|v| !(v.user == user && v.machine_id == machine && v.rating_key == rk));
        self.prefs.media_choices.push(MediaChoice { user: user.into(), machine_id: machine.into(), rating_key: rk.into(), part_id });
        let excess = self.prefs.media_choices.len().saturating_sub(256);
        self.prefs.media_choices.drain(..excess);
    }
}
