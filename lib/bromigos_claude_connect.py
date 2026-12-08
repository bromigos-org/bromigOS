"""`bromigos connect claude`: a Claude subscription into the Claude pool every company shares.

Every Claude subscription the agents work on is in one development pool, shared by all the
companies (the engine's docs/accounts.md, "The Claude pool"). A founder adds one, rotates one's
token or names one, once, here:

  * `claude setup-token` runs in a terminal of its own (the browser sign-in, as always). What it
    prints reaches this terminal with the token cut out: from the moment the token starts, nothing
    more of its output is shown, and this command says how long the token was instead;
  * the token is taken from that output, cleaned with the rules of the engine's
    scripts/add_account.py (terminal control sequences and white space out), held to the shape of
    a setup token, and proved: one tiny request with it, in an empty settings directory;
  * it goes to the lab's connections receiver (POST /v1/connect/claude/store, with the sign-in
    `bromigos login` keeps), which writes it into the pool's entry as merged lab code. It is never
    printed, written to a file or passed as an argument here.

Standard library only; `claude` is run as a program.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

TOKEN_RE = re.compile(r"sk-ant-oat[0-9]{2}-[A-Za-z0-9_-]{40,400}")
LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,'()&-]{0,39}")
TOKEN_START = b"sk-ant-"
# Terminal control sequences, as scripts/add_account.py takes them out: CSI, OSC, two-byte.
_CONTROL_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[ -~]")
_NOT_PRINTABLE_RE = re.compile(r"[^!-~]")
_TOKEN_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")


class Problem(Exception):
    def __init__(self, words: str, code: int = 3):
        super().__init__(words)
        self.words, self.code = words, code


def clean(pasted: str) -> str:
    """The engine's add_account.py `clean`: no terminal control sequences, no white space, nothing
    that is not printable ASCII."""
    return _NOT_PRINTABLE_RE.sub("", _CONTROL_RE.sub("", pasted))


class Shield:
    """What `claude setup-token` prints, passed on to the terminal with the token cut out: once the
    token's first characters appear, nothing more of the output is shown (it may wrap over lines,
    with the terminal's sequences in it). Everything is kept, in memory only, for `token`."""

    def __init__(self):
        self.seen = bytearray()
        self.hidden = False
        self._held = b""

    def feed(self, data: bytes) -> bytes:
        self.seen += data
        if self.hidden:
            return b""
        data = self._held + data
        at = data.find(TOKEN_START)
        if at >= 0:
            self.hidden, self._held = True, b""
            return data[:at] + b"[the token: not shown]\r\n"
        # Hold back a tail that could be the start of the token's first characters.
        keep = 0
        for size in range(min(len(TOKEN_START) - 1, len(data)), 0, -1):
            if TOKEN_START.startswith(data[-size:]):
                keep = size
                break
        self._held = data[len(data) - keep:] if keep else b""
        return data[:len(data) - keep] if keep else data

    def token(self) -> str:
        return token_in(self.seen.decode("utf-8", "replace"))


def token_in(output: str) -> str:
    """The setup token in what `claude setup-token` printed: from its start, through a wrap onto
    the next line (a line break and the indent), up to a blank line or anything that isn't one of
    its characters. '' when there is none."""
    text = _CONTROL_RE.sub("", output).replace("\r", "")
    at = text.find("sk-ant-oat")
    if at < 0:
        return ""
    out, i = [], at
    while i < len(text):
        ch = text[i]
        if ch in _TOKEN_CHARS:
            out.append(ch)
            i += 1
            continue
        if ch == "\n":
            j = i + 1
            while j < len(text) and text[j] == " ":
                j += 1
            if j < len(text) and text[j] in _TOKEN_CHARS and not text[i + 1:j].count("\n"):
                i = j
                continue
        break
    return clean("".join(out))


def run_setup_token(shield: Shield, argv=("claude", "setup-token"), in_fd=None, out_fd=None) -> int:
    """`claude setup-token` in a terminal of its own (it opens the browser and waits for the
    sign-in): what it prints goes through `shield` to this terminal, what is typed here goes to
    it. Its exit status. However it ends (done, an error, Ctrl-C, SIGTERM), this terminal is put
    back (lib/bromigos_term.py): Claude Code's screen turns on keyboard modes it turns off only in
    what it prints after the token, which the shield never shows."""
    import pty
    import select
    import sys
    import tty

    import bromigos_term as T

    if in_fd is None:
        in_fd = sys.stdin.fileno() if sys.stdin and sys.stdin.isatty() else None
    if out_fd is None:
        out_fd = sys.stdout.fileno()
    stdin = in_fd if T.is_tty(in_fd) else None
    with T.child_screen(stdin, out_fd) as modes:
        try:
            pid, fd = pty.fork()
        except OSError as error:
            raise Problem(f"could not open a terminal for `claude setup-token`: {error.strerror}", 2) from error
        if pid == 0:                               # the child: claude in the new terminal
            try:
                os.execvp(argv[0], list(argv))
            except OSError:
                os._exit(127)
        try:
            if stdin is not None:
                tty.setraw(stdin)
            while True:
                ready, _w, _x = select.select([fd] + ([stdin] if stdin is not None else []), [], [])
                if fd in ready:
                    try:
                        data = os.read(fd, 4096)
                    except OSError:                # the child's terminal closed: it ended
                        break
                    if not data:
                        break
                    out = shield.feed(data)
                    if out:
                        modes.feed(out)            # what reached this terminal, not what was hidden
                        os.write(out_fd, out)
                if stdin is not None and stdin in ready:
                    typed = os.read(stdin, 1024)
                    if typed:
                        os.write(fd, typed)
        finally:
            try:
                os.close(fd)
            except OSError:
                pass
        _pid, status = os.waitpid(pid, 0)
    code = os.waitstatus_to_exitcode(status)
    if code == 127:
        raise Problem("there is no `claude` on this computer: install Claude Code, then run this again", 2)
    return code


def signs_in(token: str, run=subprocess.run) -> tuple:
    """(True, "") when one small request made with the token is answered, as the engine's
    add_account.py proves it: in an empty settings directory, the token in `claude`'s environment
    only, cut out of anything quoted back."""
    with tempfile.TemporaryDirectory(prefix="connect-claude-") as empty:
        env = {"PATH": os.environ.get("PATH", ""), "HOME": empty, "CLAUDE_CONFIG_DIR": empty, "CLAUDE_CODE_OAUTH_TOKEN": token, "TERM": "dumb"}
        try:
            done = run(["claude", "-p", "Reply with the single word: ok", "--model", "haiku", "--output-format", "json"],
                       env=env, cwd=empty, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return False, "no answer within two minutes"
        except OSError as error:
            return False, f"could not run claude: {error.strerror}"
    try:
        result = json.loads(done.stdout)
    except ValueError:
        result = None
    if done.returncode == 0 and isinstance(result, dict) and result.get("is_error") is False:
        return True, ""
    why = str(result.get("result")) if isinstance(result, dict) else (done.stderr or done.stdout or "no output")
    return False, why.replace(token, "<token>").strip()[:300]


def pool_numbers(doc: dict) -> set:
    """The account numbers the pool has, from every company's Connections list."""
    numbers = set()
    for c in doc.get("connections") or []:
        for e in (c or {}).get("entries") or [] if isinstance(c, dict) else []:
            ident = str((e or {}).get("id") or "") if isinstance(e, dict) else ""
            if ident.startswith("claude_") and ident[len("claude_"):].isdigit():
                numbers.add(int(ident[len("claude_"):]))
    return numbers


def next_free(numbers: set) -> int:
    number = 1
    while number in numbers:
        number += 1
    return number
