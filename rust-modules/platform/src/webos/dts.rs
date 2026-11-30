//! Fixed service calls only. A private package may carry its own activator service.
use crate::tv::dts::{Action, Reply};

pub fn readiness() -> crate::tv::dts::Readiness {
    #[cfg(unix)] { super::dts_readiness::read() }
    #[cfg(not(unix))] { crate::tv::dts::Readiness::Unmanaged }
}

/// The marker selects this package's service; absence preserves standalone integration.
/// An unreadable/unknown marker is an error, never a reason to switch backends and retry.
#[cfg(any(test, all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(feature = "test-support"))))]
fn endpoint(dir: &std::path::Path, app_id: &str, action: Action) -> Result<String, Reply> {
    // Installed Homebrew Channel's fixed root operation; no shell command or fallback.
    if action == Action::Restart { return Ok("luna://org.webosbrew.hbchannel.service/reboot".into()); }
    let service = match std::fs::read(dir.join("dts-activator-bundled")) {
        Ok(marker) if marker == b"cx-04.64.00-v1\n" || marker == b"cx-04.64.00-v2\n" => format!("{app_id}.dtsactivator"),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => "nz.jhm.dtsactivator.service".into(),
        _ => return Err(Reply::Unavailable),
    };
    let method = match action { Action::Status => "status", Action::Activate => "activate", Action::Restart => unreachable!() };
    Ok(format!("luna://{service}/{method}"))
}

#[cfg(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support"))))]
pub fn execute(action: Action) -> Reply {
    let uri = match endpoint(plx_base::paths::app_dir(), plx_base::paths::app_id(), action) {
        Ok(uri) => uri,
        Err(reply) => return reply,
    };
    let Ok(registration) = super::ls2::register() else {
        return if action == Action::Restart { Reply::RestartFailed } else { Reply::Unavailable };
    };
    let seconds = match action {
        Action::Status => 130,
        Action::Activate => 250,
        Action::Restart => 15,
    };
    match registration.call(&uri, "{}", std::time::Duration::from_secs(seconds)) {
        Ok(text) if action == Action::Restart => crate::tv::dts::parse_restart_reply(&text),
        Err(super::ls2::Fail::Timeout) if action == Action::Restart => Reply::RestartUnknown,
        Err(_) if action == Action::Restart => Reply::RestartFailed,
        Ok(text) => crate::tv::dts::parse_reply(&text),
        Err(super::ls2::Fail::Timeout) => Reply::Unknown,
        Err(_) => Reply::Unavailable,
    }
}

#[cfg(not(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support")))))]
pub fn execute(_action: Action) -> Reply { Reply::Unsupported }

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn restart_uses_only_the_existing_fixed_homebrew_method() {
        assert_eq!(endpoint(std::path::Path::new("/nonexistent"), "com.beb.plxnative.debug", Action::Restart).unwrap(),
            "luna://org.webosbrew.hbchannel.service/reboot");
        assert_eq!(execute(Action::Restart), Reply::Unsupported, "host tests never restart a device");
    }

    #[test]
    fn dts_package_selects_one_backend_without_fallback_on_bad_marker() {
        let root = std::env::temp_dir().join(format!("plx-dts-endpoint-{}", std::process::id()));
        std::fs::create_dir(&root).unwrap();
        assert_eq!(endpoint(&root, "com.beb.plxnative.debug", Action::Status).unwrap(),
            "luna://nz.jhm.dtsactivator.service/status");
        let marker = root.join("dts-activator-bundled");
        std::fs::write(&marker, b"cx-04.64.00-v1\n").unwrap();
        assert_eq!(endpoint(&root, "com.beb.plxnative.debug", Action::Activate).unwrap(),
            "luna://com.beb.plxnative.debug.dtsactivator/activate");
        std::fs::write(&marker, b"unknown-format").unwrap();
        assert_eq!(endpoint(&root, "com.beb.plxnative.debug", Action::Activate), Err(Reply::Unavailable));
        std::fs::remove_file(&marker).unwrap();
        std::fs::create_dir(&marker).unwrap();
        assert_eq!(endpoint(&root, "com.beb.plxnative.debug", Action::Status), Err(Reply::Unavailable));
        std::fs::remove_dir_all(root).unwrap();
    }
}
