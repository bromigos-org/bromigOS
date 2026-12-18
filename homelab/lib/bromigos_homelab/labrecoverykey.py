"""`bromigos lab recovery-key`: make the key that opens the lab's encrypted backups on the day the
lab and its Vault are gone. You keep the key; the lab only ever gets its public half.

In order:

  1. it reads which public keys the lab repository already names (helm/k3s-datastore-backup/
     files/recipients.txt) and stops if yours is there;
  2. it makes an age key in memory and shows it once, on a screen of its own that leaves nothing
     in your terminal's history. Save it in your password manager, and on paper;
  3. it hides the key and asks for its last characters, from where you saved it. Without them
     nothing was made: no public key is printed, and the key is forgotten;
  4. it prints the public key, one line that starts with age1. Anyone may see that one. Send it to
     whoever keeps the lab repository, or name your checkout with --homelab and it's written there.

The key is never written to a disk or a log and never leaves this command's own screen. If a program
that records the terminal (an AI session, asciinema, script) runs this shell, it says so and asks first.

One key can be lost. --second makes another that opens the same backups by itself: keep it in
another place, or with somebody you trust.

    bromigos lab recovery-key [--second] [--replace] [--homelab PATH]

  --second          make the second key (the first must be there)
  --replace         make a new key in place of the one that's there (the second, with --second). It
                    asks twice. Backups made until then still open only with the keys of their day
  --homelab PATH    your own checkout of the lab repository: read from it, and write the public key
                    into it (else bromigos's own up-to-date copy is read, and nothing is written)

To open a backup, `age -d -i - -o OUT BACKUP` asks for the key: paste it, then Ctrl+D.

Exit status: 0 a key was made, 1 stopped and nothing was made, 2 a bad option, 3 something it
needs is missing.
"""
from __future__ import annotations

import json
import os
import re
import resource
import shutil
import subprocess
import sys

from . import labvault
from .labvault import BAD, FAILED, OK, Stop

RECIPIENTS = os.path.join("helm", "k3s-datastore-backup", "files", "recipients.txt")
PUBLIC = re.compile(r"age1[a-z0-9]{58}")
PRIVATE = re.compile(r"AGE-SECRET-KEY-1[A-Z0-9]{58}")
SLOTS = ("first", "second")
LAST = 8
USAGE = "bromigos lab recovery-key [--second] [--replace] [--homelab PATH]"
# What an AI session, or a recorder, leaves in the environment of the shells it starts; and the
# names of the programs themselves, for those that leave nothing.
RECORDED = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SANDBOX", "GEMINI_CLI",
            "CURSOR_AGENT", "OPENCODE", "AI_AGENT", "ASCIINEMA_REC")
RECORDERS = {"claude", "codex", "gemini", "opencode", "cursor-agent", "aider", "ghost", "asciinema", "script"}


def say(words):
    print(f"bromigos lab recovery-key: {words}", file=sys.stderr)


def state_file(environ):
    base = environ.get("XDG_STATE_HOME") or os.path.join(environ.get("HOME") or labvault.HOME, ".local", "state")
    return os.path.join(base, "bromigos", "lab", "recovery-keys.json")


class Terminal:
    """/dev/tty itself, whatever stdout and stderr are connected to."""

    def __init__(self):
        try:
            self.out = open("/dev/tty", "w", encoding="utf-8")
            self.inp = open("/dev/tty", encoding="utf-8", errors="replace")
        except OSError:
            raise Stop("this shows a key once, so it needs a terminal of your own: open one and run it there") from None

    def write(self, words):
        self.out.write(words + "\n")
        self.out.flush()

    def ask(self, words):
        self.out.write(words)
        self.out.flush()
        line = self.inp.readline()
        if not line:
            raise KeyboardInterrupt
        return line.strip()

    def screen(self, on):
        # The alternate screen isn't part of the history. Cleared before it goes, and the history
        # too where a terminal has no alternate screen.
        self.out.write("\033[?1049h\033[H\033[2J" if on else "\033[H\033[2J\033[3J\033[?1049l")
        self.out.flush()

    def clear(self):
        self.out.write("\033[H\033[2J\033[3J")
        self.out.flush()


def recorder(environ, proc="/proc", pid=None):
    """What may be recording this terminal, or ""."""
    for name in RECORDED:
        if environ.get(name):
            return f"${name} is set"
    pid = os.getppid() if pid is None else pid
    for _ in range(40):
        try:
            with open(f"{proc}/{pid}/stat", encoding="utf-8", errors="replace") as handle:
                stat = handle.read()
        except OSError:
            return ""
        name = stat[stat.index("(") + 1:stat.rindex(")")]
        if name in RECORDERS:
            return f"it was started from {name}"
        pid = int(stat[stat.rindex(")") + 1:].split()[1])
        if pid <= 1:
            return ""
    return ""


def make(run=subprocess.run):
    """(private, public), through a pipe alone. The classic kind, which every age opens and whose
    public key is one short line: since 1.4 age-keygen makes a post-quantum one (2,000 characters)
    unless told not to, and before 1.3 it doesn't know the option."""
    for args in (["age-keygen", "-pq=false"], ["age-keygen"]):
        done = run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=False)
        private, public = PRIVATE.search(done.stdout or ""), PUBLIC.search(done.stdout or "")
        if done.returncode == 0 and private and public:
            return private.group(), public.group()
    raise Stop("age-keygen made no key this command can use", FAILED)


def named(path):
    """The public keys a recipients file names, in order."""
    try:
        with open(path, encoding="utf-8") as handle:
            return [line.strip() for line in handle if PUBLIC.fullmatch(line.strip())]
    except FileNotFoundError:
        return []


def remembered(path):
    """The public keys made here: one that isn't in the lab repository yet counts too."""
    try:
        with open(path, encoding="utf-8") as handle:
            kept = json.load(handle)
        return {slot: kept[slot] for slot in SLOTS if PUBLIC.fullmatch(str(kept.get(slot)))}
    except (OSError, ValueError, AttributeError):
        return {}


def write(path, keys):
    """The file with these public keys, its comments kept."""
    with open(path, encoding="utf-8") as handle:
        rest = [line.rstrip("\n") for line in handle if not PUBLIC.fullmatch(line.strip())]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(rest + keys) + "\n")


def show(tty, private, slot):
    """Show it once; True when its last characters came back."""
    groups = " ".join(private[i:i + 4] for i in range(0, len(private), 4))
    for attempt in range(3):
        tty.screen(True)
        try:
            tty.write(f"Your lab's {slot} recovery key. It opens every backup of the lab made from now on, and it is\n"
                      "shown only here. Save it in your password manager, and write it on paper.\n\n"
                      f"    {private}\n\nThe same, in groups of four, to check a copy on paper:\n\n    {groups}\n")
            tty.ask("When it's saved, press Enter. The key is hidden then. ")
            tty.clear()
            typed = tty.ask(f"From where you saved it, type the key's last {LAST} characters: ")
            if re.sub(r"\s", "", typed).upper() == private[-LAST:]:
                return True
            if attempt < 2:
                tty.ask("Those aren't its last characters. Press Enter to see the key again. ")
        finally:
            tty.screen(False)
    return False


def recovery_key(argv, tty=None, fetch=None, environ=None, which=shutil.which, run=subprocess.run, recording=None):
    opts, args = {"second": False, "replace": False, "homelab": ""}, list(argv)
    while args:
        a = args.pop(0)
        if a in ("--second", "--replace"):
            opts[a[2:]] = True
        elif a == "--homelab" and args:
            opts["homelab"] = args.pop(0)
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    environ = os.environ if environ is None else environ
    if not which("age-keygen"):
        raise Stop("this needs age-keygen on this computer (package age)")
    tty = tty or Terminal()
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch, say=say)
    path, state = os.path.join(homelab, RECIPIENTS), state_file(environ)
    in_lab, kept = named(path), remembered(state)
    keys = {**kept, **dict(zip(SLOTS, in_lab))}
    slot = SLOTS[opts["second"]]
    there = keys.get(slot)
    if slot == "second" and "first" not in keys:
        raise Stop("there is no first key yet: run it without --second", FAILED)
    if there and not opts["replace"]:
        where = "the lab repository names it" if there in in_lab else "made on this computer, and not in the lab repository yet"
        raise Stop(f"there is a {slot} key already, {there} ({where}). Nothing was made. "
                   + ("" if slot == "second" or "second" in keys else "For another that opens the backups too: --second. ")
                   + "For a new one in its place: --replace" + (" --second" if slot == "second" else ""), FAILED)
    if opts["replace"] and not there:
        raise Stop(f"there is no {slot} key to replace: run it without --replace", FAILED)

    why = (recording or recorder)(environ)
    if why:
        tty.write(f"This terminal may be recorded ({why}): whatever it shows, an AI session or a recording keeps.\n"
                  "The key would be in it. Open a terminal of your own and run this there.")
        if tty.ask('To show the key here all the same, type "show it here": ') != "show it here":
            raise Stop("stopped; nothing was made", FAILED)
    if there:
        tty.write(f"This makes a new {slot} key in place of {there}.\n"
                  "Every backup made so far still opens only with the keys of its day, so keep the old one.")
        if tty.ask('Replace it? Type "replace": ') != "replace":
            raise Stop("stopped; nothing was made", FAILED)
        if tty.ask("And the last 4 characters of the public key it replaces: ") != there[-4:]:
            raise Stop("stopped; nothing was made", FAILED)

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))        # a crash leaves no copy of the memory
    private, public = make(run)
    saved = show(tty, private, slot)
    del private
    if not saved:
        raise Stop("the key wasn't saved, so it was forgotten: nothing was made. Run it again for a new one", FAILED)

    os.makedirs(os.path.dirname(state), mode=0o700, exist_ok=True)
    with open(state, "w", encoding="utf-8") as handle:
        json.dump({**kept, slot: public}, handle)
    if opts["homelab"] and os.path.isfile(path):
        new = [public if key == there else key for key in in_lab]
        write(path, new if public in new else new + [public])
        say(f"written to {RECIPIENTS} in your checkout; commit it. The public key:")
    else:
        say("saved and checked. Send this public key to whoever keeps the lab repository; anyone may see it:")
    print(public)
    if slot == "first" and "second" not in keys:
        say("if that one key is lost, so is every backup. For a second, kept in another place: bromigos lab recovery-key --second")
    return OK


def main(argv):
    if "-h" in argv or "--help" in argv or argv[:1] == ["help"]:
        print(__doc__.strip())
        return OK
    try:
        return recovery_key(argv)
    except Stop as stop:
        say(stop.words)
        return stop.code
    except KeyboardInterrupt:
        print(file=sys.stderr)
        say("stopped; nothing was made, and the key was forgotten")
        return FAILED
