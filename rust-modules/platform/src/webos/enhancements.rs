//! Fixed shared-coordinator RPC and explicit handoff to its standalone UI.
use crate::tv::enhancements::{Action, Error, Reply};

#[cfg(any(test, all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(feature = "test-support"))))]
mod handoff {
    use super::*;
    use crate::tv::enhancements::{parse_reply, request, Phase};
    use serde_json::{json, Value};
    pub const RPC: &str = "luna://nz.jhm.tvenhancements.service/rpc";
    const LAUNCH: &str = "luna://com.webos.applicationManager/launch";
    const CLOSE: &str = "luna://com.webos.applicationManager/closeByAppId";

    /// No retry after an uncertain write. Only the standalone app acknowledges
    /// visibility; Plx cannot start a hidden countdown or dispatch a worker.
    pub fn run(action: Action, app_id: &str, mut call: impl FnMut(&str, Value) -> Result<String, Error>) -> Reply {
        if app_id != "com.beb.plxnative" { return Reply::Error(Error::Unavailable); }
        let payload = request(action).unwrap_or_else(|| json!({"method":"status"}));
        let response = match call(RPC, payload) {
            Ok(text) => parse_reply(&text), Err(error) => return Reply::Error(error),
        };
        if !action.leaves_app() { return response; }
        let Reply::State(snapshot) = response else { return response; };
        if snapshot.rehearsal || (action == Action::Apply && snapshot.phase != Phase::Waiting) {
            return Reply::Error(Error::Unknown);
        }
        let accepted = |result: Result<String, Error>| -> Result<(), Error> {
            let text = result?;
            match serde_json::from_str::<Value>(&text).ok().and_then(|v| v.get("returnValue").and_then(Value::as_bool)) {
                Some(true) => Ok(()), Some(false) => Err(Error::Refused), None => Err(Error::Unknown),
            }
        };
        let launched = accepted(call(LAUNCH, json!({"id":"nz.jhm.tvenhancements"})));
        let result = launched.and_then(|()| accepted(call(CLOSE, json!({"id":app_id}))));
        if let Err(error) = result {
            // Cancel only this known pre-dispatch attempt. In-flight work is
            // deliberately immune to UI failure; a stale run is refused.
            if matches!(snapshot.phase, Phase::Waiting | Phase::Countdown) {
                let _ = call(RPC, json!({"method":"ui","event":"failed","run":snapshot.run}));
            }
            return Reply::Error(error);
        }
        Reply::HandedOff
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        fn snapshot(phase: &str) -> String { json!({"returnValue":true,"status":{
            "schema":1,"run":"0123456789abcdef0123456789abcdef","phase":phase,"reason":"",
            "seconds":30,"remaining":30,"config":{"schema":1,"automatic":false,"selected":["dts"]},
            "rows":[],"restart_required":false,"can_acknowledge_restart":false,"rehearsal":false
        }}).to_string() }
        #[test]
        fn stable_install_can_read_startup_status() {
            assert!(matches!(run(Action::Status, "com.beb.plxnative", |_, _| Ok(snapshot("idle"))), Reply::State(_)));
            assert_eq!(run(Action::Status, "com.beb.plxnative.debug", |_, _| panic!("foreign install must not call the coordinator")), Reply::Error(Error::Unavailable));
        }
        #[test]
        fn handoff_orders_start_launch_close_without_acknowledging_visibility() {
            let mut calls = Vec::new();
            assert_eq!(run(Action::Apply, "com.beb.plxnative", |uri, payload| {
                calls.push((uri.to_string(), payload));
                Ok(if calls.len() == 1 { snapshot("waiting") } else { r#"{"returnValue":true}"#.into() })
            }), Reply::HandedOff);
            assert_eq!(calls, vec![(RPC.into(), json!({"method":"start"})),
                (LAUNCH.into(), json!({"id":"nz.jhm.tvenhancements"})),
                (CLOSE.into(), json!({"id":"com.beb.plxnative"}))]);
        }
        #[test]
        fn launch_or_close_failure_cancels_known_attempt_and_never_retries() {
            for fail_at in [2, 3] {
                let mut calls = Vec::new();
                assert_eq!(run(Action::Apply, "com.beb.plxnative", |uri, payload| {
                    calls.push((uri.to_string(), payload));
                    if calls.len() == fail_at { Err(Error::Unknown) }
                    else { Ok(snapshot("waiting")) }
                }), Reply::Error(Error::Unknown));
                assert_eq!(calls.len(), fail_at + 1);
                assert_eq!(calls.last().unwrap().1["event"], "failed");
                assert_eq!(calls.iter().filter(|(_, p)| p["method"] == "start").count(), 1);
            }
        }
        #[test]
        fn uncertain_start_and_read_only_status_never_launch_or_close() {
            for action in [Action::Status, Action::Apply] {
                let mut calls = 0;
                let result = run(action, "com.beb.plxnative", |_, _| {
                    calls += 1; Err(Error::Unknown)
                });
                assert_eq!(result, Reply::Error(Error::Unknown)); assert_eq!(calls, 1);
            }
            let mut calls = 0;
            assert!(matches!(run(Action::Status, "com.beb.plxnative", |_, _| {
                calls += 1; Ok(snapshot("idle"))
            }), Reply::State(_)));
            assert_eq!(calls, 1);
        }
    }
}

#[cfg(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support"))))]
pub fn execute(action: Action) -> Reply {
    let app_id = plx_base::paths::app_id();
    if app_id != "com.beb.plxnative" { return Reply::Error(Error::Unavailable); }
    // One fixed bus name: serialize overlapping workers from closing/reopening
    // pages instead of racing two registrations for the same identity.
    static CLIENT: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let Ok(_client) = CLIENT.lock() else { return Reply::Error(Error::Unavailable); };
    let registration = match super::ls2::register_as(Some(c"com.beb.plxnative.enhancements")) {
        Ok(registration) => registration,
        Err(error) => {
            plx_base::eventlog::log(&format!("startup-kit: {error}"));
            return Reply::Error(Error::Unavailable);
        }
    };
    handoff::run(action, app_id, |uri, payload| {
        registration.call(uri, &payload.to_string(), std::time::Duration::from_secs(5))
            .map_err(|error| match error {
                super::ls2::Fail::Timeout => {
                    plx_base::eventlog::log("startup-kit: bus reply timed out");
                    Error::Unknown
                }
                super::ls2::Fail::Setup { stage, code, detail } => {
                    plx_base::eventlog::log(&format!("startup-kit: bus failed stage={stage} code={code:?} ({detail})"));
                    Error::Unavailable
                }
            })
    })
}
#[cfg(not(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support")))))]
pub fn execute(_action: Action) -> Reply { Reply::Error(Error::Unavailable) }
