//! Local remote-shortcut policy; the device port supplies the transport.
use std::sync::OnceLock;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action { Status, Enable, Disable, AutoOn, AutoOff }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status { Active, Disabled, Waiting, Unsupported }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reply { State { status: Status, enabled: bool, autostart: bool }, Unavailable, Unknown }
static EXECUTOR: OnceLock<fn(Action) -> Reply> = OnceLock::new();
pub fn install_executor(executor: fn(Action) -> Reply) { let _ = EXECUTOR.set(executor); }
pub fn execute(action: Action) -> Reply { EXECUTOR.get().map_or(Reply::Unavailable, |run| run(action)) }
pub fn parse_reply(text: &str) -> Reply {
    let Ok(root) = serde_json::from_str::<serde_json::Value>(text) else { return Reply::Unknown; };
    if root["version"] != 1 || root["returnValue"] != true { return Reply::Unknown; }
    let (Some(enabled), Some(autostart)) = (root["enabled"].as_bool(), root["autostart"].as_bool()) else { return Reply::Unknown; };
    let status = match root["state"].as_str() {
        Some("active") if enabled => Status::Active,
        Some("disabled") if !enabled && !autostart => Status::Disabled,
        Some("waiting") if enabled => Status::Waiting,
        Some("unsupported") if enabled => Status::Unsupported,
        _ => return Reply::Unknown,
    };
    Reply::State { status, enabled, autostart }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn remote_status_requires_a_consistent_complete_receipt() {
        let text = r#"{"version":1,"returnValue":true,"state":"active","enabled":true,"autostart":false}"#;
        assert_eq!(parse_reply(text), Reply::State { status: Status::Active, enabled: true, autostart: false });
        assert_eq!(parse_reply(&text.replace("\"enabled\":true", "\"enabled\":false")), Reply::Unknown);
        assert_eq!(parse_reply(&text.replace("\"returnValue\":true", "\"returnValue\":false")), Reply::Unknown);
        assert_eq!(parse_reply(&text.replace("active", "disabled")), Reply::Unknown);
        assert_eq!(parse_reply(&text.replace("\"autostart\":false", "\"autostart\":null")), Reply::Unknown);
        assert_eq!(parse_reply(r#"{"returnValue":true}"#), Reply::Unknown);
    }
}
