//! Local-only transport to the separately provisioned, boot-local root helper.
use crate::tv::privacy::{Action, Reply};

#[cfg(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support"))))]
pub fn execute(action: Action) -> Reply {
    use std::io::{BufRead, BufReader, Read, Write};
    use std::os::unix::net::UnixStream;
    let Ok(mut socket) = UnixStream::connect("/tmp/lg-tv-privacy/control.sock") else { return Reply::Unavailable; };
    let timeout = Some(std::time::Duration::from_secs(45));
    if socket.set_read_timeout(timeout).is_err() || socket.set_write_timeout(timeout).is_err() { return Reply::Unavailable; }
    let command = match action { Action::Status => b"status\n".as_slice(), Action::Apply => b"apply\n", Action::Restore => b"restore\n" };
    if socket.write_all(command).is_err() { return Reply::Unknown; }
    let mut text = String::new();
    if BufReader::new(socket.take(4096)).read_line(&mut text).is_err() || !text.ends_with('\n') { return Reply::Unknown; }
    crate::tv::privacy::parse_reply(&text)
}

#[cfg(not(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(any(test, feature = "test-support")))))]
pub fn execute(_action: Action) -> Reply { Reply::Unsupported }
