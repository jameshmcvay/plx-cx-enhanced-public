//! Shared startup-kit protocol. Preferences and run receipts belong to the root
//! coordinator; clients retain only confirmed snapshots and never activate locally.
use serde::{Deserialize, Serialize};
use std::sync::OnceLock;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Feature { Dts, Privacy, Rakuten, Usb }
pub const FEATURES: [Feature; 4] = [Feature::Dts, Feature::Privacy, Feature::Rakuten, Feature::Usb];
impl Feature {
    pub fn key(self) -> &'static str { match self {
        Self::Dts => "dts", Self::Privacy => "privacy", Self::Rakuten => "rakuten", Self::Usb => "usb",
    } }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Preference { Automatic, Feature(Feature) }
impl Preference {
    pub fn key(self) -> &'static str { match self { Self::Automatic => "automatic", Self::Feature(f) => f.key() } }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action { Status, Set(Preference, bool), Apply, Open }
impl Action { pub fn leaves_app(self) -> bool { matches!(self, Self::Apply | Self::Open) } }

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Phase { Idle, Waiting, Countdown, Applying, Complete, Skipped, Failed, Suspended }
impl Phase {
    pub fn busy(self) -> bool { matches!(self, Self::Waiting | Self::Countdown | Self::Applying) }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum StepState { Pending, Running, Active, AlreadyActive, Failed, Unknown }
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Config { pub schema: u8, pub automatic: bool, pub selected: Vec<Feature> }
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Step { pub feature: Feature, pub state: StepState, pub code: String }
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Snapshot {
    pub schema: u8,
    pub run: String,
    pub phase: Phase,
    pub reason: String,
    pub seconds: u8,
    pub remaining: u8,
    pub config: Config,
    pub rows: Vec<Step>,
    pub restart_required: bool,
    pub can_acknowledge_restart: bool,
    pub rehearsal: bool,
}
impl Snapshot {
    pub fn editable(&self) -> bool { !self.phase.busy() && !self.rehearsal }
    pub fn can_apply(&self) -> bool {
        self.editable() && !self.restart_required && !self.config.selected.is_empty()
    }
    fn valid(&self) -> bool {
        let unique = |values: &[Feature]| values.len() <= 4 && values.iter().enumerate()
            .all(|(i, value)| !values[..i].contains(value));
        let code = |text: &str| text.len() <= 64 && text.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_');
        // Accept the previous coordinator during a staged upgrade or rollback.
        self.schema == 1 && self.config.schema == 1 && matches!(self.seconds, 20 | 30) && self.remaining <= self.seconds
            && self.run.len() == 32 && self.run.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
            && unique(&self.config.selected) && unique(&self.rows.iter().map(|r| r.feature).collect::<Vec<_>>())
            && code(&self.reason) && self.rows.iter().all(|r| code(&r.code))
            && (!self.can_acknowledge_restart || self.restart_required)
            && (self.phase != Phase::Complete || (!self.rows.is_empty() && !self.restart_required &&
                self.rows.iter().all(|r| matches!(r.state, StepState::Active | StepState::AlreadyActive))))
    }
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error { Unavailable, Unknown, Refused, PlaybackActive }
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Reply { State(Snapshot), HandedOff, Error(Error) }
static EXECUTOR: OnceLock<fn(Action) -> Reply> = OnceLock::new();
pub fn install_executor(executor: fn(Action) -> Reply) { let _ = EXECUTOR.set(executor); }
pub fn execute(action: Action) -> Reply { EXECUTOR.get().map_or(Reply::Error(Error::Unavailable), |run| run(action)) }

pub fn parse_reply(text: &str) -> Reply {
    #[derive(Deserialize)]
    struct Wire { #[serde(rename = "returnValue")] accepted: bool, status: Option<Snapshot> }
    if text.len() > 32768 { return Reply::Error(Error::Unknown); }
    match serde_json::from_str::<Wire>(text) {
        Ok(Wire { accepted: true, status: Some(snapshot) }) if snapshot.valid() => Reply::State(snapshot),
        Ok(Wire { accepted: false, .. }) => Reply::Error(Error::Refused),
        _ => Reply::Error(Error::Unknown),
    }
}

pub fn request(action: Action) -> Option<serde_json::Value> {
    Some(match action {
        Action::Status => serde_json::json!({"method":"status"}),
        Action::Set(key, enabled) => serde_json::json!({"method":"set_preference","key":key.key(),"enabled":enabled}),
        Action::Apply => serde_json::json!({"method":"start"}),
        Action::Open => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn wire() -> serde_json::Value { serde_json::json!({"returnValue":true,"status":{
        "schema":1,"run":"0123456789abcdef0123456789abcdef","phase":"idle","reason":"",
        "seconds":30,"remaining":30,"config":{"schema":1,"automatic":false,"selected":["dts","usb"]},
        "rows":[],"restart_required":false,"can_acknowledge_restart":false,"rehearsal":false
    }}) }
    #[test]
    fn only_complete_known_protocol_snapshots_enable_controls() {
        let good = wire();
        let Reply::State(snapshot) = parse_reply(&good.to_string()) else { panic!("valid snapshot"); };
        assert!(snapshot.editable() && snapshot.can_apply());
        for (key, value) in [("schema", serde_json::json!(2)), ("remaining", serde_json::json!(31)),
            ("phase", serde_json::json!("complete")), ("run", serde_json::json!("bad")),
            ("can_acknowledge_restart", serde_json::json!(true))] {
            let mut bad = good.clone(); bad["status"][key] = value;
            assert_eq!(parse_reply(&bad.to_string()), Reply::Error(Error::Unknown));
        }
        let mut duplicate = good;
        duplicate["status"]["config"]["selected"] = serde_json::json!(["dts","dts"]);
        assert_eq!(parse_reply(&duplicate.to_string()), Reply::Error(Error::Unknown));
        assert_eq!(parse_reply(r#"{"returnValue":true}"#), Reply::Error(Error::Unknown));
    }
    #[test]
    fn countdown_accepts_current_and_previous_service_during_upgrade() {
        for seconds in [20, 30] {
            let mut reply = wire();
            reply["status"]["seconds"] = serde_json::json!(seconds);
            reply["status"]["remaining"] = serde_json::json!(seconds);
            assert!(matches!(parse_reply(&reply.to_string()), Reply::State(_)));
            reply["status"]["remaining"] = serde_json::json!(seconds + 1);
            assert_eq!(parse_reply(&reply.to_string()), Reply::Error(Error::Unknown));
        }
        for seconds in [0, 19, 21, 31] {
            let mut reply = wire();
            reply["status"]["seconds"] = serde_json::json!(seconds);
            reply["status"]["remaining"] = serde_json::json!(0);
            assert_eq!(parse_reply(&reply.to_string()), Reply::Error(Error::Unknown));
        }
    }
    #[test]
    fn running_or_uncertain_work_cannot_be_applied_again() {
        let Reply::State(mut s) = parse_reply(&wire().to_string()) else { unreachable!() };
        s.phase = Phase::Applying; assert!(!s.editable() && !s.can_apply());
        s.phase = Phase::Suspended; s.restart_required = true; assert!(s.editable() && !s.can_apply());
        s.restart_required = false; s.rehearsal = true; assert!(!s.can_apply());
    }
    #[test]
    fn preferences_are_single_key_edits_not_stale_configuration_replacements() {
        assert_eq!(request(Action::Set(Preference::Feature(Feature::Usb), false)).unwrap(),
            serde_json::json!({"method":"set_preference","key":"usb","enabled":false}));
        assert_eq!(request(Action::Set(Preference::Automatic, true)).unwrap()["key"], "automatic");
    }
}
