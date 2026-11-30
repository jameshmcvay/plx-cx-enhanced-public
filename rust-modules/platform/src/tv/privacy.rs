//! Fixed boot-only privacy controls. The executor is installed by the device port.
use std::sync::OnceLock;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action { Status, Apply, Restore }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reply { Blocked, Restored, Partial, Unavailable, Unsupported, PlaybackActive, Unknown }
static EXECUTOR: OnceLock<fn(Action) -> Reply> = OnceLock::new();
pub fn install_executor(executor: fn(Action) -> Reply) { let _ = EXECUTOR.set(executor); }
pub fn execute(action: Action) -> Reply { EXECUTOR.get().map_or(Reply::Unsupported, |run| run(action)) }

/// Never infer a successful block from a transport receipt or a single service.
pub fn parse_reply(text: &str) -> Reply {
    let Ok(root) = serde_json::from_str::<serde_json::Value>(text) else { return Reply::Unknown; };
    if root["version"] != 1 || root["returnValue"] != true || root["scope"] != "boot" { return Reply::Unknown; }
    match root["state"].as_str() {
        Some("blocked") if root["services"]["acr"] == "blocked" && root["services"]["ads"] == "blocked" => Reply::Blocked,
        Some("restored") if root["services"]["acr"] == "restored" && root["services"]["ads"] == "restored" => Reply::Restored,
        Some("partial") => Reply::Partial,
        Some("unsupported") => Reply::Unsupported,
        _ => Reply::Unknown,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn privacy_requires_both_services_and_boot_scope() {
        let blocked = r#"{"version":1,"returnValue":true,"scope":"boot","state":"blocked","services":{"acr":"blocked","ads":"blocked"}}"#;
        assert_eq!(parse_reply(blocked), Reply::Blocked);
        assert_eq!(parse_reply(&blocked.replace("blocked", "restored")), Reply::Restored);
        assert_eq!(parse_reply(&blocked.replace("\"ads\":\"blocked\"", "\"ads\":\"restored\"")), Reply::Unknown);
        assert_eq!(parse_reply(&blocked.replace("boot", "persistent")), Reply::Unknown);
        assert_eq!(parse_reply(&blocked.replace("true", "false")), Reply::Unknown);
        assert_eq!(parse_reply(r#"{"returnValue":true}"#), Reply::Unknown);
    }
}
