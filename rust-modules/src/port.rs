//! The webOS port: the one table that fills the `tv` interfaces, and the C entry that installs it.
//!
//! Everything outside this module reaches the television through `plx_platform::tv`; this is the only
//! place that names `webos`, `keymanager`, `system` and the native video sink together. Its functions keep
//! their own `cfg(any(hostsim, test))` arms, so the simulator installs this same table and behaves
//! as it always did.
use std::os::raw::{c_char, c_int};

fn audio_preparation_request(raw: &[u8]) -> bool {
    if raw.len() > 4096 {
        return false;
    }
    let Ok(value) = serde_json::from_slice::<serde_json::Value>(raw) else {
        return false;
    };
    // SAM's native lifecycle versions use either the parameters directly or a
    // launch envelope. This is a mode switch only, never a command or a path.
    let params = value.get("parameters").unwrap_or(&value);
    params.get("plxAudioPreparationV1").and_then(|v| v.as_bool()) == Some(true)
}

/// Recognise the fixed, windowless jail-preparation entry before any app boot.
///
/// # Safety
/// The caller supplies a valid NUL-terminated argv string, or null.
#[no_mangle]
pub unsafe extern "C" fn plx_audio_preparation_requested(raw: *const c_char) -> c_int {
    if raw.is_null() {
        return 0;
    }
    c_int::from(audio_preparation_request(unsafe { std::ffi::CStr::from_ptr(raw) }.to_bytes()))
}

#[cfg(test)]
mod audio_preparation_tests {
    use super::audio_preparation_request;

    #[test]
    fn only_explicit_boolean_requests_enter_preparation() {
        assert!(audio_preparation_request(br#"{"plxAudioPreparationV1":true}"#));
        assert!(audio_preparation_request(br#"{"parameters":{"plxAudioPreparationV1":true},"interfaceMethod":"registerApp","appId":"com.beb.plxnative.debug","reason":"undefined","event":"launch","interfaceVersion":2,"@system_native_app":true,"preload":"full"}"#));
        assert!(!audio_preparation_request(br#"{"params":{"plxAudioPreparationV1":true},"id":"test"}"#));
        for raw in [b"{}".as_slice(), b"null", b"[]", b"not json",
            br#"{"plxAudioPreparationV1":false}"#, br#"{"plxAudioPreparationV1":"true"}"#,
            br#"{"plxAudioPreparationV1":1}"#, br#"{"parameters":null,"plxAudioPreparationV1":true}"#] {
            assert!(!audio_preparation_request(raw));
        }
        assert!(!audio_preparation_request(&vec![b' '; 4097]));
    }
}


#[cfg(all(not(feature = "hostsim"), not(test), feature = "play-feed"))]
const SINK: &dyn plx_platform::tv::sink::VideoSink = &plx_platform::webos::video_sink::StarfishSink;
#[cfg(all(feature = "hostsim", feature = "play-feed"))]
const SINK: &dyn plx_platform::tv::sink::VideoSink = &crate::app::adapters::hostsim::HOST_SINK;
#[cfg(any(
    all(feature = "hostsim", not(feature = "play-feed")),
    all(not(feature = "hostsim"), any(test, not(feature = "play-feed"))),
))]
const SINK: &dyn plx_platform::tv::sink::VideoSink = &plx_platform::tv::sink::NoSink;

// URI-only native builds retain the display vtable without the packet-feed vtable.
#[cfg(all(not(feature = "hostsim"), not(test)))]
const DISPLAY: &dyn plx_platform::tv::sink::DisplaySink = &plx_platform::webos::video_sink::StarfishSink;
#[cfg(any(feature = "hostsim", test))]
const DISPLAY: &dyn plx_platform::tv::sink::DisplaySink = SINK;

static PORT: plx_platform::tv::Port = plx_platform::tv::Port {
    probe_device: plx_platform::webos::probe,
    start_capability_probe: plx_platform::webos::caps::start_probe,
    repair_sandbox: plx_platform::webos::jail_repair::execute,
    seal: plx_platform::keymanager::seal,
    open: plx_platform::keymanager::open,
    remove: plx_platform::keymanager::remove,
    system_locale: plx_platform::webos::system_locale,
    sound_output: plx_platform::webos::sound_output,
    go_home: plx_platform::webos::go_home,
    poll_home: plx_platform::webos::poll_home,
    deliver_toast: plx_platform::webos::toast::deliver,
    bind_window: plx_platform::webos::bind_window,
    grab_surface: crate::system::sys_grab_wayland,
    release_surface: crate::system::sys_release_wayland,
    arm_opaque_region: crate::system::opaque_region_init,
    opaque_route: crate::system::opaque_route,
    clear_opaque_region: crate::system::clear_opaque_region,
    pump_bus: crate::system::ls2_pump,
    frame_probe_request: crate::system::frame_probe_request,
    frame_probe_prepare_begin: crate::system::frame_probe_prepare_begin,
    frame_probe_prepare_end: crate::system::frame_probe_prepare_end,
    frame_probe_waiting: crate::system::frame_probe_waiting,
    frame_probe_acquired: crate::system::frame_probe_acquired,
    frame_probe_fields: crate::system::frame_probe_fields,
    sink: SINK,
    display_sink: DISPLAY,
    uri_media: plx_platform::webos::URI_MEDIA,
};

/// The C shim's entry (`src/main.c`) and the simulator's (`src/bin/sim.rs`): install the port, then
/// hand over to `app::run_application`.
#[no_mangle]
pub extern "C" fn plex_run(pms_host: *const c_char, pms_port: c_int) -> c_int {
    let _ = plx_platform::tv::install(&PORT);
    install_enhancements();
    #[cfg(target_os = "linux")]
    let _ = plx_platform::storage::client::install_activator(plx_platform::webos::activate_storage_helper);
    crate::app::run_application(pms_host, pms_port)
}

/// `src/main.c` hands over SAM's launch payload (`argv[1]`) before `plex_run`. Kept raw in
/// `tv::launch`; `app::deeplink` reads it once the app has a session to act in.
///
/// # Safety
/// `json` is NULL or a NUL-terminated string that outlives the call.
#[no_mangle]
pub unsafe extern "C" fn plx_launch_args(json: *const c_char) {
    if json.is_null() {
        return;
    }
    let raw = unsafe { std::ffi::CStr::from_ptr(json) }.to_string_lossy();
    plx_platform::tv::launch::offer(&raw);
}

#[cfg(all(test, feature = "hostsim", feature = "play-feed"))]
mod tests {
    use super::PORT;

    /// The app's plane boot resolves the display through `display_installed()` (this table's
    /// `display_sink`), where media's old `acb_init` resolved it through `player::display()`. In
    /// the simulator both must be the host sink, never `NoSink`: a boot that read `NoSink` would
    /// report no plane to every backend and nothing in a simulator run would say so.
    #[test]
    fn the_simulator_port_display_is_the_host_sink_the_acb_init_reads() {
        let host = std::ptr::from_ref(&crate::app::adapters::hostsim::HOST_SINK).cast::<()>();
        assert_eq!(std::ptr::from_ref(PORT.display_sink).cast::<()>(), host,
            "display_installed() is the host sink");
        assert_eq!(std::ptr::from_ref(PORT.sink).cast::<()>(), host, "so is the video sink");
    }
}

/// Register maintenance transports without running any maintenance operation.
fn install_enhancements() {
    plx_platform::tv::enhancements::install_executor(plx_platform::webos::enhancements::execute);
    plx_platform::tv::dts::install_executor(plx_platform::webos::dts::execute);
    plx_platform::tv::dts::install_readiness(plx_platform::webos::dts::readiness);
    plx_platform::tv::privacy::install_executor(plx_platform::webos::privacy::execute);
    plx_platform::tv::remote_shortcuts::install_executor(plx_platform::webos::remote_shortcuts::execute);
    plx_platform::tv::usb_ethernet::install_executor(plx_platform::webos::usb_ethernet::execute);
}
