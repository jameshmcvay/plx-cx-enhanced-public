//! Temporary USB Ethernet identity policy. The device port owns the local helper transport.
use std::sync::OnceLock;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action { Status, Apply, Restore }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reply { Ready, Active, Restored, NoAdapter, Unsupported, Conflict, RecoveryRequired, RolledBack, Refused, Unavailable, Unknown, PlaybackActive }
impl Reply {
    pub fn action(self) -> Option<Action> {
        match self { Self::Ready | Self::Restored => Some(Action::Apply), Self::Active | Self::RecoveryRequired => Some(Action::Restore), _ => None }
    }
}
static EXECUTOR: OnceLock<fn(Action) -> Reply> = OnceLock::new();
pub fn install_executor(executor: fn(Action) -> Reply) { let _ = EXECUTOR.set(executor); }
pub fn execute(action: Action) -> Reply { EXECUTOR.get().map_or(Reply::Unavailable, |run| run(action)) }
pub fn parse_reply(text: &str) -> Reply {
    let Ok(root) = serde_json::from_str::<serde_json::Value>(text) else { return Reply::Unknown; };
    if root["version"] != 1 || root["scope"] != "boot" { return Reply::Unknown; }
    match root["state"].as_str() {
        Some("ready") => Reply::Ready, Some("active") => Reply::Active,
        Some("restored") => Reply::Restored, Some("no_adapter") => Reply::NoAdapter,
        Some("unsupported") => Reply::Unsupported, Some("conflict") => Reply::Conflict,
        Some("recovery_required") => Reply::RecoveryRequired, Some("rolled_back") => Reply::RolledBack,
        Some("refused") => Reply::Refused, _ => Reply::Unknown,
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_known_boot_scoped_receipts_allow_changes() {
        assert_eq!(parse_reply(r#"{"version":1,"scope":"boot","state":"active"}"#).action(), Some(Action::Restore));
        for text in ["{}", "garbage", r#"{"version":2,"scope":"boot","state":"ready"}"#, r#"{"version":1,"scope":"persistent","state":"ready"}"#] {
            assert_eq!(parse_reply(text), Reply::Unknown);
            assert_eq!(parse_reply(text).action(), None);
        }
        assert_eq!(Reply::RecoveryRequired.action(), Some(Action::Restore));
        assert_eq!(Reply::RolledBack.action(), None, "verify again after failure");
    }
}
