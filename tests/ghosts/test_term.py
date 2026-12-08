"""The terminal put back after another program's screen, and Ctrl-C during `bromigos connect`'s
long waits (lib/bromigos_term.py), on a real pseudo-terminal.

`bromigos connect claude` once left Claude Code's keyboard modes on (its clean-up comes after the
token, which the shield never shows), and in the next command's wait Ctrl-C printed ^[[99;133u
instead of stopping it.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_term.py
"""
import contextlib
import io
import os
import select
import signal
import sys
import termios
import threading
import time
import unittest
from unittest import mock

from test_connect import CONNECT
from test_ghosts import G  # noqa: F401

import bromigos_claude_connect as CC
import bromigos_term as T

# What a full-screen program turns on, as Claude Code does (and a little more).
MODES_ON = ("\x1b[>1u\x1b[>4;2m\x1b[?1004h\x1b[?2004h\x1b[?1000h\x1b[?1002h\x1b[?1003h\x1b[?1006h"
            "\x1b[?1049h\x1b[?25l")
TOKEN = "sk-ant-oat01-" + "Ab3_-x" * 10
# A stand-in `claude setup-token`: the modes on, the token, then its clean-up, which the shield hides.
FAKE_CHILD = (f"import sys, time; sys.stdout.write({MODES_ON!r} + 'Your OAuth token:\\r\\n' + {TOKEN!r} + '\\r\\n'"
              " + '\\x1b[<u\\x1b[?1004l\\x1b[?2004l\\x1b[?1049l\\x1b[?25h'); sys.stdout.flush()")


def pty_pair(test):
    try:
        master, slave = os.openpty()
    except OSError as error:                   # no pseudo-terminals here
        test.skipTest(f"no pseudo-terminal: {error}")
    test.addCleanup(os.close, master)
    test.addCleanup(os.close, slave)
    attrs = termios.tcgetattr(slave)
    attrs[3] |= termios.ICANON | termios.ECHO | termios.ISIG
    termios.tcsetattr(slave, termios.TCSANOW, attrs)
    return master, slave


def drain(fd, wait=0.5):
    out = b""
    while select.select([fd], [], [], wait)[0]:
        try:
            data = os.read(fd, 65536)
        except OSError:
            break
        if not data:
            break
        out += data
        wait = 0.1
    return out


class Reset(unittest.TestCase):
    def assert_reset(self, written, alt_screen):
        for part in (T.KITTY_OFF, T.MODIFY_OTHER_KEYS_OFF, T.FOCUS_OFF, T.PASTE_OFF, T.MOUSE_OFF, T.CURSOR_ON):
            self.assertIn(part, written)
        self.assertIn(b"\x1b[<u" * 16 + b"\x1b[=0;1u", written, "the keyboard flags popped, then none")
        for mode in (b"1000", b"1002", b"1003", b"1006"):
            self.assertIn(b"\x1b[?" + mode + b"l", written)
        self.assertEqual(T.ALT_SCREEN_OFF in written, alt_screen)
        if alt_screen:
            self.assertLess(written.index(T.ALT_SCREEN_OFF), written.index(T.KITTY_OFF), "off the other screen first")

    def test_after_setup_token_the_terminal_is_put_back(self):
        master, slave = pty_pair(self)
        before = termios.tcgetattr(slave)
        shield = CC.Shield()
        code = CC.run_setup_token(shield, argv=(sys.executable, "-c", FAKE_CHILD), in_fd=slave, out_fd=slave)
        self.assertEqual(code, 0)
        self.assertEqual(shield.token(), TOKEN)
        written = drain(master)
        self.assertIn(b"[the token: not shown]", written)
        self.assertNotIn(TOKEN[10:].encode(), written)
        # The child's own clean-up came after the token and was hidden: ours comes last.
        self.assertNotIn(b"\x1b[?1004l\x1b[?2004l\x1b[?1049l", written)
        tail = written[written.index(b"[the token: not shown]"):]
        self.assert_reset(tail, alt_screen=True)
        self.assertEqual(termios.tcgetattr(slave), before, "the terminal settings it found")

    def test_put_back_on_an_error_ctrl_c_and_sigterm(self):
        master, slave = pty_pair(self)
        before = termios.tcgetattr(slave)
        for stop in (RuntimeError("broke"), KeyboardInterrupt(), "SIGTERM"):
            with self.assertRaises((RuntimeError, KeyboardInterrupt, SystemExit)) as caught:
                with T.child_screen(slave, slave) as modes:
                    import tty
                    tty.setraw(slave)
                    modes.feed(MODES_ON.encode()[:40])
                    modes.feed(MODES_ON.encode()[40:])
                    if stop == "SIGTERM":
                        os.kill(os.getpid(), signal.SIGTERM)
                        time.sleep(5)
                    raise stop
            if stop == "SIGTERM":
                self.assertEqual(caught.exception.code, 128 + signal.SIGTERM)
            self.assert_reset(drain(master), alt_screen=True)
            self.assertEqual(termios.tcgetattr(slave), before, stop)
        self.assertIs(signal.getsignal(signal.SIGTERM), signal.SIG_DFL, "SIGTERM's handler put back")

    def test_nothing_written_when_the_output_is_not_a_terminal(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        self.assertFalse(T.reset(w))
        self.assertFalse(select.select([r], [], [], 0)[0])
        self.assertFalse(T.reset(None))

    def test_the_alternate_screen_is_left_only_when_left_on(self):
        modes = T.Modes()
        modes.feed(b"\x1b[?104")
        modes.feed(b"9h text")
        self.assertTrue(modes.alt_screen)
        modes.feed(b"\x1b[?1049l")
        self.assertFalse(modes.alt_screen)
        self.assertNotIn(T.ALT_SCREEN_OFF, T.reset_bytes())


class CtrlC(unittest.TestCase):
    def test_ctrl_c_however_the_terminal_sends_it(self):
        for typed in (b"\x03", b"\x1b[99;5u", b"\x1b[99;133u", b"\x1b[99;5:1u", b"\x1b[99;5:2u", b"\x1b[99:67;7u",
                      b"\x1b[27;5;99~", b"x\x1b[I\x1b[99;5u"):
            self.assertTrue(T.is_interrupt(typed), typed)
        for typed in (b"\x1b[99u", b"\x1b[99;2u", b"\x1b[99;5:3u", b"\x1b[I", b"\x1b[O", b"\x1b[100;5u", b"c", b"\x1b[27;2;99~"):
            self.assertFalse(T.is_interrupt(typed), typed)

    def wait_reads_until(self, interrupt):
        """`connect github`'s wait for the lab, with the lab never ready, on a pseudo-terminal as the
        keyboard: (seconds it took to stop, what it printed, the terminal settings after)."""
        master, slave = pty_pair(self)
        before = termios.tcgetattr(slave)
        keyboard = os.fdopen(os.dup(slave), "rb", buffering=0)
        self.addCleanup(keyboard.close)
        timer = threading.Timer(0.3, interrupt, (master,))
        out = io.StringIO()
        started = time.monotonic()
        with mock.patch.object(G, "keep_asking", lambda *_a, **_k: {"why": "no_app"}), \
                mock.patch.object(G, "sleep", time.sleep), mock.patch.object(sys, "stdin", keyboard), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            timer.start()
            try:
                with self.assertRaises(KeyboardInterrupt):
                    CONNECT.wait_reads(None, "example-co", "example-org", "The App")
            finally:
                timer.cancel()
        took = time.monotonic() - started
        self.assertIn("Waiting for the lab to pick up the App", out.getvalue())
        self.assertLess(took, 5, "stopped at once, not after the 15 s pause or the 12 minutes")
        self.assertEqual(termios.tcgetattr(slave), before, "the terminal settings it found")

    def test_the_wait_stops_on_sigint(self):
        main = threading.main_thread().ident
        self.wait_reads_until(lambda _master: signal.pthread_kill(main, signal.SIGINT))

    def test_the_wait_stops_on_ctrl_c_sent_as_csi_u(self):
        # What the owner's terminal sent: ctrl with num lock (mods 1 + 4 + 128), which the terminal
        # driver never turns into SIGINT.
        self.wait_reads_until(lambda master: os.write(master, b"\x1b[I\x1b[99;133u"))

    def test_the_wait_puts_the_terminal_back_first(self):
        master, slave = pty_pair(self)
        with T.waiting(slave, slave):
            pass
        written = drain(master)
        self.assertIn(T.KITTY_OFF, written)
        self.assertIn(T.FOCUS_OFF, written)


if __name__ == "__main__":
    unittest.main()
