"""`bromigos owner-steps NAME`: a list of jobs in your lab that only its owner can do, one after another.

Some jobs need the owner's own sign-in, such as making a key or changing who may publish. The lab
repository keeps them as short lists (owner-steps/NAME.json). This command shows the list, signs you
in once, and then for each step:

  1. gets a fresh copy of the repository the step is in, at the newest merged commit;
  2. does a dry run: what is there now and what would change. Nothing is changed;
  3. asks you. Only after a yes does it make the change.

A step that fails, or that you say no to, doesn't stop the others. At the end it says what is done,
what isn't, and why. Run it again for what is left: a step that is already as wanted isn't asked again.
Which commit each step ran, and how it ended, is in ~/.local/state/bromigos/owner-steps.log.
Ctrl+C stops it at any point: the steps not done yet stay as they were.
Without a terminal it only does the dry runs.

    bromigos owner-steps NAME

The repositories come from where the private overlay's repos.default or repos.<name> says, else
GitHub (bromigos_homelab/managedrepos.py). When that can't be reached it stops: it never runs an
old copy.

It signs you in to Vault (`vault login`) and Google (`gcloud auth login`) only when a step needs it
and you aren't signed in already.

Exit status: 0 everything is done, 1 something isn't, 2 a wrong name or list, 3 the list couldn't be read.
"""
from __future__ import annotations

import contextlib
import json
import os
import pty
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import textwrap
import threading
import time

from . import labgatewaykeys, labidentity, labvault, managedrepos

OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
SCRIPT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*(?:/[A-Za-z0-9_][A-Za-z0-9._-]*)*")
ACCOUNT = re.compile(r"[A-Za-z0-9._%+][A-Za-z0-9._%+@-]{0,199}")
SIGN_INS = {"vault": "Vault", "google": "Google"}
STATES = {"done": "Done now", "already": "Already done", "again": "Check again", "not": "Not done"}
AGAIN = 75   # a step's exit status for "sent, but not there to see yet" (try again later, as in sysexits.h)
ALREADY = "Already as wanted"
NEWEST = "refs/bromigos/owner-steps"   # where the server's default branch is fetched to, in bromigos's own copy


def say(words="", indent=0, hang=0):
    pad = " " * indent
    width = max(40, min(shutil.get_terminal_size().columns, 92))
    print(textwrap.fill(words, width, initial_indent=pad, subsequent_indent=pad + " " * hang, break_long_words=False,
                        break_on_hyphens=False) if words else "", flush=True)


def log_path():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "bromigos", "owner-steps.log")


def log(words):
    """One line in the log, for whoever looks into it later. False when it can't be written, which stops nothing."""
    try:
        os.makedirs(os.path.dirname(log_path()), exist_ok=True)
        with open(log_path(), "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {words}\n")
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ fresh copies

def commit_of(folder):
    """The commit a copy is at; Stop when it has moved or a tracked file was changed since it was made."""
    code, head = managedrepos.git(["rev-parse", "HEAD"], cwd=folder)
    changed, files = managedrepos.git(["status", "--porcelain", "--untracked-files=no"], cwd=folder)
    if code or changed or not head:
        raise Stop("its copy of the code couldn't be read")
    if files:
        raise Stop("its copy of the code was changed, so it isn't the merged code any more")
    return head


def unchanged(folder, commit):
    if commit_of(folder) != commit:
        raise Stop("its copy of the code moved to another commit")


def inside(folder, path):
    """The file at `path` in a copy, or "" when there is none or a link leads out of the copy."""
    root, full = os.path.realpath(folder), os.path.realpath(os.path.join(folder, path))
    return full if full.startswith(root + os.sep) and os.path.isfile(full) else ""


@contextlib.contextmanager
def fresh_copy(repo, fetch=managedrepos.get):
    """(folder, commit): the repository's merged default branch as its Git server has it now, in a folder made for
    this and deleted after. bromigos's own copy (managedrepos) is only what it is made from, so a changed
    file or a branch there is never used, and another command moving that copy doesn't move this one."""
    try:
        kept = fetch(repo, say=lambda _line: None)
    except managedrepos.RepoError as error:
        raise Stop(str(error)) from None
    # managedrepos goes on with an old copy when the server is away. This asks the server itself, for its
    # default branch as it is now, and without an answer nothing runs. By the overlay's address when it has
    # one: a copy whose new server couldn't be reached still has the old one as its origin.
    server, newest = managedrepos.set_address(repo) or "origin", f"{NEWEST}-{os.getpid()}"   # a run's own, beside another's
    asked, _ = managedrepos.git(["fetch", "--quiet", "--no-tags", server, f"+HEAD:{newest}"], cwd=kept, quiet=False)
    code, commit = managedrepos.git(["rev-parse", "--verify", "--quiet", f"{newest}^{{commit}}"], cwd=kept)
    managedrepos.git(["update-ref", "-d", newest], cwd=kept)
    if asked or code or not commit:
        raise Stop(f"the newest {repo} couldn't be fetched, and an old copy is never used")
    with tempfile.TemporaryDirectory(prefix="owner-steps-", dir=os.path.dirname(kept), ignore_cleanup_errors=True) as root:
        folder = os.path.join(root, repo)
        try:
            if managedrepos.git(["worktree", "add", "--quiet", "--detach", folder, commit], cwd=kept)[0]:
                raise Stop(f"couldn't make a fresh copy of {repo}")
            if commit_of(folder) != commit:
                raise Stop(f"the fresh copy of {repo} isn't at its merged commit")
            yield folder, commit
        finally:
            managedrepos.git(["worktree", "remove", "--force", folder], cwd=kept)


# ------------------------------------------------------------------ the list

def read_list(folder, name):
    """The steps of owner-steps/NAME.json in the lab repository."""
    path = os.path.join("owner-steps", f"{name}.json")
    full = inside(folder, path)
    if not full:
        there, lists = [], os.path.join(os.path.realpath(folder), "owner-steps")
        with contextlib.suppress(OSError):
            there = sorted(file[:-5] for file in (os.listdir(lists) if os.path.realpath(lists) == lists else []) if file.endswith(".json")
                           and NAME.fullmatch(file[:-5]) and inside(folder, os.path.join("owner-steps", file)))
        raise Stop(f"your lab has no list called {name}, so nothing was done. " + (
            f"The lists it has: {', '.join(there)}." if there else
            "It has no lists at all yet. A list can be used once it's approved and in place, so try again later."), BAD)
    try:
        with open(full, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        raise Stop(f"the lab repository's {path} couldn't be read ({type(error).__name__})", BAD) from None

    def text(where, key):
        value = where.get(key) if isinstance(where, dict) else None
        if not isinstance(value, str) or not value.strip() or not value.isprintable():
            raise Stop(f"the lab repository's {path} has no proper \"{key}\"", BAD)
        return value.strip()

    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list) or not steps:
        raise Stop(f"the lab repository's {path} lists no steps", BAD)
    found = {"title": text(data, "title"), "account": str(data.get("google_account") or ""), "steps": []}
    for step in steps:
        one = {key: text(step, key) for key in ("title", "why", "repo", "script")}
        one["needs"] = step.get("needs") or []
        if not managedrepos.NAME.fullmatch(one["repo"]) or not SCRIPT.fullmatch(one["script"]):
            raise Stop(f"the lab repository's {path}: \"{one['title']}\" names no script in a repository", BAD)
        if not isinstance(one["needs"], list) or any(str(need) not in SIGN_INS for need in one["needs"]):
            raise Stop(f"the lab repository's {path}: \"{one['title']}\" needs a sign-in this doesn't know", BAD)
        found["steps"].append(one)
    if found["account"] and not ACCOUNT.fullmatch(found["account"]):
        raise Stop(f"the lab repository's {path}: its google_account isn't one", BAD)
    return found


@contextlib.contextmanager
def terminal_kept():
    """The terminal as it was, after a program that was stopped at a hidden prompt."""
    before = termios.tcgetattr(sys.stdin.fileno())
    try:
        yield
    finally:
        termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, before)


# ------------------------------------------------------------------ sign-ins

def vault_signed_in():
    """Asked of `vault` itself, as the steps' own calls are. Its answer has the token in it: never shown."""
    try:
        return subprocess.run(["vault", "token", "lookup"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=60).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def vault_login():
    """`vault login` on this terminal; -no-print, since it would show the token."""
    os.environ.pop("VAULT_TOKEN", None)   # an expired one there would win over the new sign-in
    return subprocess.run(["vault", "login", "-no-print"]).returncode == 0


def sign_in(need, account, tty):
    """One sign-in, asked for only when it isn't there. Stop when it can't be had."""
    tool = {"vault": "vault", "google": "gcloud"}[need]
    if not shutil.which(tool):
        raise Stop(f"{tool} isn't installed on this computer")
    if need == "vault":
        # the steps' own vault calls go where this one goes
        os.environ["VAULT_ADDR"] = labidentity.vault_addr()
        ca = os.path.join(os.path.expanduser("~"), ".config/homelab/homelab-ca.crt")
        if not os.environ.get("VAULT_CACERT") and os.path.isfile(ca):
            os.environ["VAULT_CACERT"] = ca
        there, login = vault_signed_in, vault_login
    else:
        # a token, a key file or another identity set there for something else would win over the account
        for other in [name for name in os.environ if name.startswith("CLOUDSDK_AUTH_")]:
            os.environ.pop(other)
        there, login = (lambda: labidentity.gcloud_signed_in(account)), (lambda: labidentity.gcloud_login(account))
    if there():
        return use(need, account)
    if not tty:
        raise Stop(f"you aren't signed in to {SIGN_INS[need]}, and this isn't a terminal to do it on")
    say(f"{SIGN_INS[need]}: please sign in" + (f" as {account}." if need == "google" and account else "."), 2)
    if need == "google":   # its page opens in a browser, and gcloud waits on after that is closed
        say("If you closed the window, press Ctrl+C and type the command again. Nothing has changed yet.", 2)
    with terminal_kept():
        done = login()
    if not done or not there():
        raise Stop(f"the {SIGN_INS[need]} sign-in didn't finish")
    use(need, account)


def use(need, account):
    """The steps' own gcloud calls are made as the account that was signed in, whichever is active."""
    if need == "google" and account:
        os.environ["CLOUDSDK_CORE_ACCOUNT"] = account


# ------------------------------------------------------------------ one step

def dry_run(script, folder):
    """(exit code, its lines), each shown as it comes. It can't ask: its input is closed."""
    lines, whole = [], False
    process = subprocess.Popen([script], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors="replace")

    def show():
        nonlocal whole
        with process.stdout:
            for line in process.stdout:
                line = labgatewaykeys.hide(line.rstrip())
                print(("    " + line).rstrip(), flush=True)
                if line.strip():
                    lines.append(line)
        whole = True
    shown = threading.Thread(target=show, daemon=True)
    shown.start()
    code = process.wait()
    shown.join(5)
    if not whole:   # something it left running holds its output, or it couldn't be shown: what it would do isn't known
        raise Stop("not all of its check could be shown, so it isn't offered")
    return code, list(lines)


def apply(step, script, folder):
    """Makes the change; step["ended"] is then how it ended. Whether Ctrl+C was pressed. The terminal is the step's
    own. Only its stderr, a terminal too, passes through here as it comes, to repeat its reason at the end.
    Ctrl+C reaches the step, which ends as it sees fit; this waits for it, so no change is left half told."""
    said, stopped = b"", False

    def pass_on():
        nonlocal said
        with contextlib.suppress(OSError):   # how a terminal says that everything using it has ended
            while chunk := os.read(here, 65536):
                said = (said + chunk)[-4000:]
                sys.stderr.buffer.write(chunk)
                sys.stderr.buffer.flush()
        os.close(here)

    def noted(_signal, _frame):
        nonlocal stopped
        stopped = True
    here, its = pty.openpty()
    with contextlib.suppress(OSError, ValueError, termios.error):
        termios.tcsetwinsize(its, termios.tcgetwinsize(sys.stdout.fileno()))
    step["ended"] = ("not", "you stopped it")
    through = threading.Thread(target=pass_on, daemon=True)
    usual = signal.signal(signal.SIGINT, noted)   # from before the step starts; the step itself has the usual one
    try:
        through.start()
        try:
            if stopped:
                return True
            with terminal_kept():
                process = subprocess.Popen([script, "--apply"], cwd=folder, stderr=its)
                code = process.wait()
        finally:
            os.close(its)
        through.join(2)   # not for ever: something it left running may hold its stderr
        last = reason([line for line in said.decode(errors="replace").splitlines() if line.strip()])
        if not code:
            step["ended"] = ("done", "")
        elif stopped:
            step["ended"] = ("not", "you stopped it while it was working")
        elif code == AGAIN:
            step["ended"] = ("again", last or "it may be done; its own words are above")
        else:
            step["ended"] = ("not", f"it failed: {last}" if last else "it failed, and its own words are above")
        return stopped
    finally:
        signal.signal(signal.SIGINT, usual)


def reason(lines):
    """A step's last line, to repeat in a sentence. Never cut inside it unsaid: "Don't delete it" once ended in "Do"."""
    last = "".join(c for c in lines[-1] if c.isprintable()).strip() if lines else ""
    last = labgatewaykeys.hide(last)
    if len(last) > 1000:
        return last[:1000].rsplit(" ", 1)[0] + " ... (the rest is above)"
    return last.rstrip(". ")


def ask(question):
    """A yes to this question: what was typed before it was on the screen was meant for something else."""
    termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    print(question, end="", flush=True)   # not input(): it writes the question to stderr, which may be a file
    answer = b""
    while not answer.endswith((b"\n", b"\r")):   # one at a time, so nothing typed after it waits for the next question
        typed = os.read(sys.stdin.fileno(), 1)
        if not typed:   # Ctrl+D: nobody is answering any more
            raise KeyboardInterrupt
        answer += typed
    return answer.strip().lower() in (b"y", b"yes")


def do_step(step, tty, fetch):
    """("done" | "already" | "again" | "not", why not, whether you pressed Ctrl+C)."""
    with fresh_copy(step["repo"], fetch) as (folder, commit):
        script = inside(folder, step["script"])
        if not script or not os.access(script, os.X_OK):
            return "not", "not ready yet: its script isn't merged", False
        log(f"{step['title']}: {step['repo']} {step['script']} at commit {commit}")
        say(f"Running the approved version from {step['repo']}. What it would do:", 2)
        print()
        code, lines = dry_run(script, folder)
        print()
        if code:
            return "not", "its check failed" + (f": {reason(lines)}" if lines else ""), False
        if any(line.startswith(ALREADY) for line in lines):
            say("Nothing to do here.", 2)
            return "already", "", False
        unchanged(folder, commit)
        if not tty:
            return "not", "only checked: run this in a terminal to do it", False
        if not ask("  Do this now? [y/N] "):
            return "not", "you said no", False
        unchanged(folder, commit)
        print()
        stopped = apply(step, script, folder)   # how it ended stands, whatever stops the tidying up after it
        print()
        if step["ended"][0] == "done":
            say("Done.", 2)
        return *step["ended"], stopped


# ------------------------------------------------------------------ the whole list

def run(name, fetch=managedrepos.get, tty=None):
    tty = all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)) if tty is None else tty
    # In every git call from here on, whatever a copy was told: a commit is what its name says, no hook runs,
    # and a changed file is seen. Nor does another repository's place, left in the environment, count.
    for part in ("DIR", "WORK_TREE", "INDEX_FILE", "COMMON_DIR", "OBJECT_DIRECTORY", "ALTERNATE_OBJECT_DIRECTORIES",
                  "NAMESPACE", "PREFIX", "SHALLOW_FILE", "GRAFT_FILE"):
        os.environ.pop(f"GIT_{part}", None)
    count, settings = int(os.environ.get("GIT_CONFIG_COUNT") or 0), {"core.hooksPath": os.devnull, "core.ignoreStat": "false",
                                                                     "core.fsmonitor": "false"}
    for number, (key, value) in enumerate(settings.items(), count):
        os.environ.update({f"GIT_CONFIG_KEY_{number}": key, f"GIT_CONFIG_VALUE_{number}": value})
    os.environ.update({"GIT_NO_REPLACE_OBJECTS": "1", "GIT_CONFIG_COUNT": str(count + len(settings))})
    say("Getting the newest list from your lab's repository.")
    with fresh_copy("homelab", fetch) as (folder, _commit):
        plan = read_list(folder, name)
    steps = plan["steps"]
    print()
    say(plan["title"])
    print()
    say(f"{len(steps)} step{'' if len(steps) == 1 else 's'}. Each one first shows what it would change, then asks you. "
        "Nothing changes without your yes. Ctrl+C stops at any point, and the steps not done yet stay as they are.")
    for number, step in enumerate(steps, 1):
        print()
        say(f"{number}. {step['title']}", 2, 3)
        say(step["why"], 5)

    refused, stopped = {}, False
    needs = [need for need in SIGN_INS if any(need in step["needs"] for step in steps)]
    if needs:
        print()
        say("Signing in first, so nothing asks for it later.")
        for need in needs:
            try:
                sign_in(need, plan["account"], tty)
                say(f"{SIGN_INS[need]}: signed in.", 2)
            except (Stop, OSError) as error:
                refused[need] = getattr(error, "words", f"the {SIGN_INS[need]} sign-in couldn't be started")
                say(f"{SIGN_INS[need]}: {refused[need]}.", 2)
            except KeyboardInterrupt:
                refused[need], stopped = f"you stopped the {SIGN_INS[need]} sign-in", True
                break

    results, logged = [], False
    for number, step in enumerate(steps, 1):
        if stopped:
            results.append(("not", "not started"))
            continue
        print()
        say(f"Step {number} of {len(steps)}: {step['title']}")
        without = [refused[need] for need in step["needs"] if need in refused]
        try:
            state, why = ("not", without[0]) if without else ("", "")
            if not state:
                state, why, stopped = do_step(step, tty, fetch)
        except Stop as stop:
            state, why = "not", stop.words
        except OSError as error:
            state, why = "not", f"it couldn't be started ({error.strerror or type(error).__name__})"
        except KeyboardInterrupt:
            print()
            (state, why), stopped = step.get("ended", ("not", "you stopped it")), True
        if state == "not":
            say(f"Not done. {why[:1].upper()}{why[1:]}.", 2)
        elif state == "again":
            say(f"Maybe done, so check again. {why[:1].upper()}{why[1:]}.", 2)
        results.append((state, why))
        logged = log(f"{step['title']}: {STATES[state]}{f' ({why})' if why else ''}")

    print()
    say("The result")
    for state, words in STATES.items():
        those = [(n, step, why) for n, (step, (is_, why)) in enumerate(zip(steps, results), 1) if is_ == state]
        if those:
            print()
            say(f"{words}:", 2)
        for number, step, why in those:
            say(f"{number}. {step['title']}" + (f" ({why})" if why else ""), 4, 3)
    print()
    if logged:
        say(f"The details are in {log_path().replace(os.path.expanduser('~'), '~', 1)}")
    if any(state in ("again", "not") for state, _ in results):
        say(f"To go on with what is left, type: bromigos owner-steps {shlex.quote(name)}")
        return FAILED
    say("Everything on the list is done.")
    return OK


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return OK if argv else BAD
    if len(argv) != 1 or not NAME.fullmatch(argv[0]):
        print("bromigos owner-steps: that isn't one list's name, so nothing was done. Type only the name, "
              "in small letters, numbers and dashes, such as: bromigos owner-steps first-setup", file=sys.stderr)
        return BAD
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")   # a letter this terminal doesn't have stops nothing
    try:
        return run(argv[0])
    except Stop as stop:
        print(f"bromigos owner-steps: {stop.words}", file=sys.stderr)
        return stop.code
    except KeyboardInterrupt:
        print(f"\nYou stopped it. To go on with what is left, type: bromigos owner-steps {argv[0]}", file=sys.stderr)
        return FAILED
