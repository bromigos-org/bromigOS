//! When a stand-in `sleep` is ready for `discover()` to read: shared by `session.rs`
//! (which waits on real processes) and `session_wait.rs` (which checks the waiting
//! itself on scripted `/proc` reads).

use std::time::{Duration, Instant};

/// Ready once `sleep` has exec'd (its command line says so) and its environment
/// shows what the test needs: the entry `want` (such as
/// `WAYLAND_DISPLAY=wayland-outer`) when given, otherwise any environment at all.
/// The command line alone is not enough: the kernel can show it a moment before the
/// new environment, which then reads empty.
pub fn ready(cmdline: &[u8], environ: &[u8], want: Option<&[u8]>) -> bool {
    cmdline.starts_with(b"sleep\0")
        && match want {
            Some(entry) => environ.split(|&b| b == 0).any(|e| e == entry),
            None => !environ.is_empty(),
        }
}

/// Reads `(cmdline, environ)` with `read` every 5 ms until [`ready`], or says what
/// never came once `within` has passed.
pub fn wait_ready(
    mut read: impl FnMut() -> (Vec<u8>, Vec<u8>),
    want: Option<&[u8]>,
    within: Duration,
) -> Result<(), String> {
    let deadline = Instant::now() + within;
    loop {
        let (cmdline, environ) = read();
        if ready(&cmdline, &environ, want) {
            return Ok(());
        }
        if Instant::now() >= deadline {
            let what = match want {
                Some(entry) => String::from_utf8_lossy(entry).into_owned(),
                None => "a non-empty environment".to_owned(),
            };
            return Err(format!(
                "did not show {what} in /proc/<pid>/environ within {} ms",
                within.as_millis()
            ));
        }
        std::thread::sleep(Duration::from_millis(5));
    }
}
