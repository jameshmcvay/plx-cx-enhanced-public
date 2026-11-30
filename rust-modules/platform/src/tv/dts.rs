//! Explicit, fixed DTS Activator operations. Opening Settings never calls the service.
use std::sync::{OnceLock, atomic::{AtomicBool, Ordering}};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action { Status, Activate, Restart }

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reply {
    Active, Inactive, Refused, Unavailable, Unsupported, Busy, PlaybackActive,
    /// A timed-out operation may still be running remotely. Never retry automatically.
    Unknown,
    RestartRequested, RestartFailed, RestartUnknown,
    RepairRequired, LegacyIncomplete, IdleRequired, Incompatible, PreflightFailed, AppReopenRequired,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Readiness { Unmanaged, Ready, NotReady, Unknown }
static READINESS: OnceLock<fn() -> Readiness> = OnceLock::new();
pub fn install_readiness(reader: fn() -> Readiness) { let _ = READINESS.set(reader); }
pub fn readiness() -> Readiness { READINESS.get().map_or(Readiness::Unmanaged, |read| read()) }
pub fn permits_audio(state: Readiness) -> bool { matches!(state, Readiness::Unmanaged | Readiness::Ready) }
pub fn audio_allowed() -> bool { permits_audio(readiness()) }

static EXECUTOR: OnceLock<fn(Action) -> Reply> = OnceLock::new();
static BUSY: AtomicBool = AtomicBool::new(false);
static UNCERTAIN: AtomicBool = AtomicBool::new(false);

pub fn install_executor(executor: fn(Action) -> Reply) { let _ = EXECUTOR.set(executor); }
pub fn busy() -> bool { BUSY.load(Ordering::Acquire) }
pub fn uncertain() -> bool { UNCERTAIN.load(Ordering::Acquire) }

/// Admit on the frame thread after the explicit confirmation and idle-player check.
/// The permit also prevents a playback request while the worker is running.
pub fn admit() -> Option<Permit> {
    if uncertain() { return None; }
    BUSY.compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire).ok()?;
    Some(Permit(()))
}

pub struct Permit(());
impl Drop for Permit { fn drop(&mut self) { BUSY.store(false, Ordering::Release); } }
impl Permit {
    pub fn run(self, action: Action) -> Reply {
        let reply = std::panic::catch_unwind(||
            EXECUTOR.get().map_or(Reply::Unsupported, |execute| execute(action))
        ).unwrap_or(Reply::Unknown);
        if matches!(reply, Reply::Unknown | Reply::RestartRequested | Reply::RestartUnknown) || (action == Action::Activate && reply == Reply::Refused) { UNCERTAIN.store(true, Ordering::Release); }
        reply
    }
}

/// Grade complete v2 results and preserve conservative legacy compatibility. A v1
/// host-only ACTIVE result never proves that Plx has the corrected audio views.
pub fn parse_reply(text: &str) -> Reply {
    let Ok(root) = serde_json::from_str::<serde_json::Value>(text) else { return Reply::Unknown; };
    if root.get("outcomeUnknown").and_then(|v| v.as_bool()) == Some(true) { return Reply::Unknown; }
    if root["environment"]["schema"] == 2 {
        let env = &root["environment"];
        if env["outcomeUnknown"].as_bool() != Some(false) { return Reply::Unknown; }
        return match (root["returnValue"].as_bool(), env["state"].as_str(), env["code"].as_str()) {
            (Some(true), Some("ACTIVE"), _) => Reply::Active,
            (Some(true), Some("INACTIVE"), _) => Reply::Inactive,
            (Some(true), Some("REPAIR_REQUIRED"), _) => Reply::RepairRequired,
            (Some(false), Some("REFUSED"), Some("REPAIR_REQUIRED")) => Reply::RepairRequired,
            (Some(false), Some("REFUSED"), Some("IDLE_REQUIRED")) => Reply::IdleRequired,
            (Some(false), Some("REFUSED"), Some("INCOMPATIBLE")) => Reply::Incompatible,
            (Some(false), Some("REFUSED"), Some("PREFLIGHT_FAILED")) => Reply::PreflightFailed,
            (Some(false), Some("REFUSED"), Some("APP_REOPEN_REQUIRED")) => Reply::AppReopenRequired,
            _ => Reply::Unknown,
        };
    }
    match root.get("returnValue").and_then(|v| v.as_bool()) {
        Some(false) => return Reply::Refused,
        Some(true) => (),
        None => return Reply::Unknown,
    }
    let environment = &root["environment"];
    if environment["result"] != "EPHEMERAL_ROOT_PROVEN" || environment["uidAfter"] != 0
        || environment["firmware"] != "04.64.00" { return Reply::Unknown; }
    match environment["activation"]["state"].as_str() {
        Some("ACTIVE") => Reply::LegacyIncomplete,
        Some("INACTIVE") => Reply::Inactive,
        _ => Reply::Unknown,
    }
}

pub fn parse_restart_reply(text: &str) -> Reply {
    let Ok(root) = serde_json::from_str::<serde_json::Value>(text) else { return Reply::RestartUnknown; };
    match root["returnValue"].as_bool() {
        Some(true) => Reply::RestartRequested,
        Some(false) => Reply::RestartFailed,
        None => Reply::RestartUnknown,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn runtime_readiness_cannot_be_replaced_by_a_saved_preference() {
        assert!(!permits_audio(Readiness::NotReady));
        assert!(!permits_audio(Readiness::Unknown));
        assert!(permits_audio(Readiness::Ready));
        assert!(permits_audio(Readiness::Unmanaged));
    }

    #[test]
    fn complete_protocol_distinguishes_repair_and_safe_refusal() {
        let active = r#"{"returnValue":true,"environment":{"schema":2,"state":"ACTIVE","outcomeUnknown":false}}"#;
        assert_eq!(parse_reply(active), Reply::Active);
        assert_eq!(parse_reply(&active.replace("ACTIVE", "REPAIR_REQUIRED")), Reply::RepairRequired);
        assert_eq!(parse_reply(&active.replace("false", "true")), Reply::Unknown);
        let refusal = r#"{"returnValue":false,"environment":{"schema":2,"state":"REFUSED","code":"IDLE_REQUIRED","outcomeUnknown":false}}"#;
        assert_eq!(parse_reply(refusal), Reply::IdleRequired);
        assert_eq!(parse_reply(&refusal.replace("IDLE_REQUIRED", "unexpected")), Reply::Unknown);
    }

    #[test]
    fn restart_acknowledgement_is_not_proof_of_dts_off() {
        assert_eq!(parse_restart_reply(r#"{"returnValue":true}"#), Reply::RestartRequested);
        assert_eq!(parse_restart_reply(r#"{"returnValue":false}"#), Reply::RestartFailed);
        assert_eq!(parse_restart_reply(r#"{"returnValue":"true"}"#), Reply::RestartUnknown);
        assert_eq!(parse_restart_reply("{}"), Reply::RestartUnknown);
        assert_eq!(parse_restart_reply("truncated"), Reply::RestartUnknown);
    }

    #[test]
    fn dts_activator_reply_needs_live_evidence_not_just_return_value() {
        assert_eq!(parse_reply(r#"{"returnValue":true}"#), Reply::Unknown);
        assert_eq!(parse_reply(r#"{"returnValue":false}"#), Reply::Refused);
        assert_eq!(parse_reply(r#"{"returnValue":false,"outcomeUnknown":true}"#), Reply::Unknown);
        let reply = r#"{"returnValue":true,"environment":{"result":"EPHEMERAL_ROOT_PROVEN","uidAfter":0,"firmware":"04.64.00","activation":{"state":"ACTIVE"}}}"#;
        assert_eq!(parse_reply(reply), Reply::LegacyIncomplete);
        assert_eq!(parse_reply(&reply.replace("ACTIVE", "INACTIVE")), Reply::Inactive);
        assert_eq!(parse_reply(&reply.replace("04.64.00", "unknown")), Reply::Unknown);
        assert_eq!(parse_reply(&reply.replace("EPHEMERAL_ROOT_PROVEN", "READ_ONLY_AUDIT_PASS")), Reply::Unknown);
    }
}
