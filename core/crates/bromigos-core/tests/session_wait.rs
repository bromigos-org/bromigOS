//! The wait in `session.rs`'s `Proc::spawn`, checked on scripted `/proc` reads so the
//! race behind its flakes (#1081) happens every time: the command line already says
//! `sleep` while the environment is still empty.

#[path = "support/proc_ready.rs"]
mod proc_ready;

use std::cell::Cell;
use std::rc::Rc;
use std::time::Duration;

use proc_ready::wait_ready;

const CMDLINE: &[u8] = b"sleep\x0060\x00";
/// What `Proc::spawn` waits for in a Wayland client's environment.
const OUTER: Option<&[u8]> = Some(b"WAYLAND_DISPLAY=wayland-outer");

/// How many times a scripted read was called.
type Reads = Rc<Cell<usize>>;

/// Answers `reads` in turn (the last one again once they run out), counting calls.
fn script(
    reads: Vec<(&'static [u8], &'static [u8])>,
) -> (impl FnMut() -> (Vec<u8>, Vec<u8>), Reads) {
    let n = Rc::new(Cell::new(0));
    let count = n.clone();
    let read = move || {
        let i = count.get();
        count.set(i + 1);
        let (c, e) = reads[i.min(reads.len() - 1)];
        (c.to_vec(), e.to_vec())
    };
    (read, n)
}

#[test]
fn a_wayland_client_waits_past_an_empty_environment() {
    let (read, n) = script(vec![
        (CMDLINE, b""),
        (CMDLINE, b""),
        (
            CMDLINE,
            b"PATH=/usr/bin\x00WAYLAND_DISPLAY=wayland-outer\x00",
        ),
    ]);
    wait_ready(read, OUTER, Duration::from_secs(2)).unwrap();
    assert_eq!(n.get(), 3, "ready only once environ holds the variable");
}

#[test]
fn a_non_client_waits_past_an_empty_environment() {
    let (read, n) = script(vec![(CMDLINE, b""), (CMDLINE, b"PATH=/usr/bin\x00")]);
    wait_ready(read, None, Duration::from_secs(2)).unwrap();
    assert_eq!(n.get(), 2, "ready only once environ is not empty");
}

#[test]
fn only_the_exact_entry_counts_for_a_wayland_client() {
    let (read, n) = script(vec![
        (CMDLINE, b"WAYLAND_DISPLAY=wayland-outer-2\x00"),
        (CMDLINE, b"XWAYLAND_DISPLAY=wayland-outer\x00"),
        (CMDLINE, b"WAYLAND_DISPLAY=wayland-outer\x00"),
    ]);
    wait_ready(read, OUTER, Duration::from_secs(2)).unwrap();
    assert_eq!(n.get(), 3);
}

#[test]
fn before_the_exec_the_parents_environment_does_not_count() {
    // Until the exec, cmdline and environ are still the test binary's own.
    let (read, n) = script(vec![
        (
            b"/tmp/session-abc\x00",
            b"WAYLAND_DISPLAY=wayland-outer\x00",
        ),
        (CMDLINE, b"WAYLAND_DISPLAY=wayland-outer\x00"),
    ]);
    wait_ready(read, OUTER, Duration::from_secs(2)).unwrap();
    assert_eq!(n.get(), 2);
}

#[test]
fn an_environment_that_never_comes_is_said_not_passed_over() {
    let (read, _) = script(vec![(CMDLINE, b"")]);
    let why = wait_ready(read, OUTER, Duration::from_millis(50)).unwrap_err();
    assert!(why.contains("WAYLAND_DISPLAY=wayland-outer"), "{why}");
    let (read, _) = script(vec![(CMDLINE, b"")]);
    let why = wait_ready(read, None, Duration::from_millis(50)).unwrap_err();
    assert!(why.contains("a non-empty environment"), "{why}");
}
