//! Fixed local RPC to the independently provisioned CX helper.
use crate::tv::remote_shortcuts::{Action, Reply};
#[cfg(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support"))))]
pub fn execute(action: Action) -> Reply {
    use std::io::{BufRead, BufReader, Read, Write};
    use std::os::unix::net::UnixStream;
    let Ok(mut socket) = UnixStream::connect("/tmp/plx-remote/control.sock") else { return Reply::Unavailable; };
    let timeout = Some(std::time::Duration::from_secs(4));
    if socket.set_read_timeout(timeout).is_err() || socket.set_write_timeout(timeout).is_err() { return Reply::Unavailable; }
    let command = match action { Action::Status => "status\n", Action::Enable => "enable\n", Action::Disable => "disable\n", Action::AutoOn => "auto-on\n", Action::AutoOff => "auto-off\n" };
    if socket.write_all(command.as_bytes()).is_err() { return Reply::Unknown; }
    let mut text = String::new();
    if BufReader::new(socket.take(1024)).read_line(&mut text).is_err() || !text.ends_with('\n') { return Reply::Unknown; }
    crate::tv::remote_shortcuts::parse_reply(&text)
}
#[cfg(not(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support")))))]
pub fn execute(_action: Action) -> Reply { Reply::Unavailable }
