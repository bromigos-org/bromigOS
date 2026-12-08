"""The terminal put back after another program's screen, and Ctrl-C that works during long waits.

Claude Code's screen (`claude setup-token`, which `bromigos connect claude` runs) turns on the
terminal's kitty keyboard flags (CSI > 1 u), xterm's modifyOtherKeys (CSI > 4 ; 2 m), focus
reports (CSI ? 1004 h) and bracketed paste (CSI ? 2004 h), and turns them off as it ends. But
`connect claude`'s shield shows nothing of what Claude prints after its token, that clean-up
included, and a program that is stopped or killed never cleans up at all. Left on, the terminal
sends Ctrl-C as ESC [ 99 ; 5 u, which the terminal driver doesn't know as an interrupt: the next
command gets no SIGINT, and every key and focus change prints codes like ^[[99;5u and ^[[I.

  * `child_screen()`: around a run of another program on this terminal. On the way out (done,
    an error, Ctrl-C, SIGTERM or SIGHUP) it writes `reset_bytes()` and puts back the terminal
    settings it saved (termios);
  * `waiting()`: around a long wait. It puts the terminal back first, then, while the wait lasts,
    reads what is typed and treats Ctrl-C sent as CSI u (or as modifyOtherKeys' CSI 27 ; 5 ; 99 ~)
    as the interrupt it is: SIGINT to the main thread, so the wait ends with KeyboardInterrupt
    like any Ctrl-C.

Nothing is written unless the output is a terminal. Standard library only.
"""
from __future__ import annotations

import contextlib
import os
import re
import select
import signal
import sys
import threading

# The kitty keyboard protocol keeps a stack of flags per screen: pop it empty (one pop per push;
# popping an empty stack is harmless), then set what is left to none for a terminal that
# keeps the flags apart from the stack.
KITTY_OFF = b"\x1b[<u" * 16 + b"\x1b[=0;1u"
MODIFY_OTHER_KEYS_OFF = b"\x1b[>4m"
FOCUS_OFF = b"\x1b[?1004l"
PASTE_OFF = b"\x1b[?2004l"
MOUSE_OFF = b"\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l"
CURSOR_ON = b"\x1b[?25h"
ALT_SCREEN_OFF = b"\x1b[?1049l"

# The alternate screen turned on or off in a program's output (1049, 1047 and the old 47).
_ALT = re.compile(rb"\x1b\[\?(?:1049|1047|47)([hl])")
# Ctrl-C as the kitty protocol sends it: CSI 99 [:alternates] ; modifiers [:event] [; text] u,
# the modifiers one more than their bits (ctrl is 4); event 3 is the key's release. And as
# xterm's modifyOtherKeys sends it: CSI 27 ; modifiers ; 99 ~.
_KITTY_KEY = re.compile(rb"\x1b\[99(?::[0-9:]*)?;([0-9]+)(?::([0-9]+))?(?:;[0-9:]*)?u")
_OTHER_KEY = re.compile(rb"\x1b\[27;([0-9]+);99~")


def _fd(stream) -> int | None:
    """A stream's file descriptor, or None (a stream in memory, as under a test's redirect)."""
    try:
        return stream.fileno() if stream is not None else None
    except (AttributeError, OSError, ValueError):
        return None


def is_tty(fd) -> bool:
    try:
        return fd is not None and os.isatty(fd)
    except (OSError, ValueError, TypeError):
        return False


def reset_bytes(alt_screen: bool = False) -> bytes:
    """What puts the terminal's modes back: off the alternate screen first when a program left it
    on (each screen keeps its own keyboard flags), the keyboard flags popped, focus reports,
    bracketed paste and mouse reports off, the cursor shown."""
    return ((ALT_SCREEN_OFF if alt_screen else b"") + KITTY_OFF + MODIFY_OTHER_KEYS_OFF + FOCUS_OFF + PASTE_OFF
            + MOUSE_OFF + CURSOR_ON)


def reset(out_fd: int | None = None, saved=None, in_fd: int | None = None, alt_screen: bool = False) -> bool:
    """Put the terminal back: `reset_bytes()` to `out_fd` (this program's output when None) when it
    is a terminal, and the settings `saved` (termios.tcgetattr's) on `in_fd`, typed input still
    pending dropped. True when the bytes were written. Never raises: a terminal that has gone
    away has nothing to put back."""
    out_fd = _fd(sys.stdout) if out_fd is None else out_fd
    wrote = False
    if is_tty(out_fd):
        try:
            os.write(out_fd, reset_bytes(alt_screen))
            wrote = True
        except OSError:
            pass
    if saved is not None and is_tty(in_fd):
        import termios
        try:
            termios.tcsetattr(in_fd, termios.TCSAFLUSH, saved)
        except (OSError, termios.error):
            pass
    return wrote


class Modes:
    """What a program's output left on that only its output says: the alternate screen. Fed every
    byte the program prints (a sequence may be cut between two reads)."""

    def __init__(self):
        self.alt_screen = False
        self._tail = b""

    def feed(self, data: bytes) -> None:
        both = self._tail + data
        found = _ALT.findall(both)
        if found:
            self.alt_screen = found[-1] == b"h"
        self._tail = both[-8:]


def is_interrupt(typed: bytes) -> bool:
    """Ctrl-C in what was typed, however the terminal sent it: the byte 0x03, kitty's CSI u with
    the ctrl bit (pressed or repeated, not released), or modifyOtherKeys' CSI 27 ; m ; 99 ~."""
    if b"\x03" in typed:
        return True
    for m in _KITTY_KEY.finditer(typed):
        mods, event = int(m.group(1) or 1), int(m.group(2) or 1)
        if (mods - 1) & 4 and event != 3:
            return True
    return any((int(m.group(1)) - 1) & 4 for m in _OTHER_KEY.finditer(typed))


def _in_main_thread() -> bool:
    return threading.current_thread() is threading.main_thread()


class _Stopped(SystemExit):
    pass


@contextlib.contextmanager
def child_screen(in_fd: int | None = None, out_fd: int | None = None):
    """Around a run of another program on this terminal (this program's input and output when
    None): the terminal settings are saved first,
    and on the way out, however it ends (SIGTERM and SIGHUP end it as SystemExit 128+signal, so
    this still runs), the terminal is put back (`reset`). Yields a `Modes` to feed the program's
    output to, when it passes through here."""
    in_fd = _fd(sys.stdin) if in_fd is None else in_fd
    out_fd = _fd(sys.stdout) if out_fd is None else out_fd
    saved = None
    if is_tty(in_fd):
        import termios
        try:
            saved = termios.tcgetattr(in_fd)
        except (OSError, termios.error):
            saved = None
    modes = Modes()
    before = {}
    if _in_main_thread():
        def stop(signum, _frame):
            raise _Stopped(128 + signum)
        for sig in (signal.SIGTERM, signal.SIGHUP):
            try:
                before[sig] = signal.signal(sig, stop)
            except (OSError, ValueError):
                pass
    try:
        yield modes
    finally:
        reset(out_fd, saved, in_fd, modes.alt_screen)
        for sig, handler in before.items():
            try:
                signal.signal(sig, handler)
            except (OSError, ValueError, TypeError):
                pass


def _watch(in_fd: int, wake: int, main_ident: int) -> None:
    """Read what is typed during a wait; a Ctrl-C in it is SIGINT to the main thread (its sleep or
    request is cut short there, as by a Ctrl-C the terminal driver turned into SIGINT)."""
    held = b""
    while True:
        try:
            ready, _w, _x = select.select([in_fd, wake], [], [])
        except (OSError, ValueError):
            return
        if wake in ready:
            return
        try:
            data = os.read(in_fd, 1024)
        except OSError:
            return
        if not data:
            return
        held = (held + data)[-64:]
        if is_interrupt(held):
            try:
                signal.pthread_kill(main_ident, signal.SIGINT)
            except (OSError, ValueError):
                pass
            return


@contextlib.contextmanager
def waiting(in_fd: int | None = None, out_fd: int | None = None):
    """Around a long wait (a lab or a browser being waited on): the terminal is put back first, so
    a Ctrl-C is a Ctrl-C again; while the wait lasts, what is typed is read here (not echoed),
    and Ctrl-C sent as CSI u still interrupts. SIGINT stays as it was: a plain Ctrl-C ends the
    wait with KeyboardInterrupt. The terminal settings are put back after."""
    in_fd = _fd(sys.stdin) if in_fd is None else in_fd
    out_fd = _fd(sys.stdout) if out_fd is None else out_fd
    reset(out_fd, None, None)
    if not (is_tty(in_fd) and _in_main_thread()):
        yield
        return
    import termios
    try:
        saved = termios.tcgetattr(in_fd)
        quiet = termios.tcgetattr(in_fd)
        quiet[3] = (quiet[3] & ~(termios.ICANON | termios.ECHO)) | termios.ISIG
        quiet[6][termios.VMIN], quiet[6][termios.VTIME] = 1, 0
        termios.tcsetattr(in_fd, termios.TCSANOW, quiet)
    except (OSError, termios.error):
        yield
        return
    wake_r, wake_w = os.pipe()
    watcher = threading.Thread(target=_watch, args=(in_fd, wake_r, threading.main_thread().ident), daemon=True)
    watcher.start()
    try:
        yield
    finally:
        try:
            os.write(wake_w, b"x")
        except OSError:
            pass
        watcher.join(2)
        for fd in (wake_r, wake_w):
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            termios.tcsetattr(in_fd, termios.TCSADRAIN, saved)
        except (OSError, termios.error):
            pass


__all__ = ["Modes", "child_screen", "is_interrupt", "is_tty", "reset", "reset_bytes", "waiting"]
