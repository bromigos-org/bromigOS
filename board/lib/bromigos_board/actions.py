"""Actions from the board's page (docs/board.md, "Actions"): a fixed verb on an app or plug, run
as root by a helper of root's own, never as free text.

The API runs as the board's user and has no rights on systemd or anywhere else. Two folders
carry a request across to root and its answer back, each written by one side only:

  /run/bromigos-board/requests   the board's user's. The API puts <id>.json here, whole.
  /run/bromigos-board/results    root's (group bromigos-board reads). The helper puts <id>.json
                                 here: {schema, ok, job, words} or {schema, ok: false, code, words}.

1. The API checks the request's shape and writes it (ask). It starts nothing: it can't.
2. bromigos-board-act.path sees the folder isn't empty and starts bromigos-board-act.service: as
   root, `bromigos-board act`, in a sandbox that can write those two folders, the code stores and
   the activity records, and nothing else.
3. The helper takes every request out of the folder (drain), one at a time. It reads each once,
   through a descriptor and never a link, deletes it, and checks it again: the board's user wrote
   it, it's recent, the verb is one of VERBS, the app is an id in the provisioning catalogue, and
   root's [board] actions in /etc/bromigos/server.toml lists the verb. It builds the command
   itself, from those checked words only:

     bromigos-activity run --kind KIND --title WORDS --subject app:ID:NAME --lock apps --via board
       --device BROWSER --detach --json -- /usr/bin/bromigos lab apps VERB ID [--delete-data --yes]

4. It writes its answer in root's folder. The answer's words are fixed: nothing a request said is
   ever quoted in it. The API reads the answer back for the page. The job's record and its steps
   then come through the activity stream like any other job's.

A job's own actions go the same way: answering the question a job asks, stopping a job that says
stopping is safe, and starting again a job that ended badly and may be started again. The page
names the job by its whole id; the helper finds that record among root's own (the activity
records), checks that the job is in a state that allows it, and runs

     bromigos-activity answer JOB CHOICE --json
     bromigos-activity cancel JOB --json
     bromigos-activity retry JOB --via board --device BROWSER --detach --json

with the id and the choice it checked, and nothing else from the request.

Cycling power needs an explicit power-cycle:NAME permission and a local unit for that plug.
The helper starts the catalogue's fixed command as an activity job. Like deleting an app's
data, this needs a code from `sudo bromigos server board code`, typed again for it.
Root notes each code it makes in a folder only root can read (/var/lib/bromigos-board-root/codes),
besides the board's own record. The helper takes a code for a deletion only when both records are
there, and removes both: the board's user can't make such a code, and a code that signed a
browser in can't delete anything.
"""
import contextlib
import json
import os
import pwd
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time

from . import SCHEMA, auth, paths

REQUESTS = paths.RUN + "/requests"          # the board's user's: requests, waiting for root's helper
RESULTS = paths.RUN + "/results"            # root's: the helper's answers, for the board's group to read
ROOT_STATE = "/var/lib/bromigos-board-root"     # root's only (0700): what the board's user must not be able to write
ROOT_CODES = ROOT_STATE + "/codes"          # each code root made, as its SHA-256: {expires_at}
# (\Z, not $: an id is 16 hex digits and nothing after them, not even a newline)
REQUEST_ID = re.compile(r"[0-9a-f]{16}\Z")
REQUEST_FILE = re.compile(r"([0-9a-f]{16})\.json\Z")
APP_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
# the closed list: `bromigos lab apps`'s own verbs, each with its activity kind and title.
# Removing keeps the app's data; with delete_data it goes for good (`remove --delete-data --yes`),
# which needs a fresh console code in the request, checked by root (DESIGN §1: destructive
# actions ask for a fresh approval even inside a session)
VERBS = {
    "restart": ("app.restart", "Restarting {name}"),
    "add": ("app.install", "Adding {name}"),
    "remove": ("app.remove", "Removing {name}, keeping its data"),
}
DELETE_TITLE = "Removing {name} and deleting its data"
DELETE_DATA = "delete-data"             # its word in [board] actions
# a job's own actions: `bromigos activity`'s verbs, each under its word in [board] actions and
# in a request
JOB_VERBS = {"answer": "job.answer", "cancel": "job.cancel", "retry": "job.retry"}
JOB_WORDS = {"job.answer": "Answered.", "job.cancel": "Stopped.", "job.retry": "Started again."}
# a job's id, whole, as the activity records name it (20261110-1200-app.restart-photos-1a2b)
# ([0-9], never \d: \d is any script's digit, and "２0261110" isn't an id)
JOB_ID = re.compile(r"[0-9]{8}-[0-9]{4}-[a-z0-9][a-z0-9.-]{0,80}-[0-9a-f]{4}\Z"
                    # a lab job's (docs/activity.md, "Lab jobs"): a ComfyUI prompt, a job feed's run
                    r"|comfy-[a-z0-9]{1,24}-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z"
                    r"|feed-[a-z0-9][a-z0-9._-]{0,63}\Z")
ANSWER_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")       # a question's id, and a choice's
DEFAULT_ACTIONS = (*VERBS, DELETE_DATA, *JOB_VERBS.values())
POWER = "power-cycle"
POWER_TITLE = "Cycling power to {name}"
ENDED = ("succeeded", "failed", "rolled-back", "cancelled", "interrupted")       # the activity records' final states
RETRY_FROM = ("failed", "rolled-back", "cancelled", "interrupted")
REQUEST_MAX_AGE_MS = 60_000
REQUEST_MAX_BYTES = 4096
RESULT_WAIT_S = 10.0
RESULT_KEEP_S = 60.0                    # an answer older than this is swept by the helper
TEMP_KEEP_S = 60.0                      # so is a request left half-written
LINGER_S = 3.0                          # the helper waits this long for more requests before it ends
RUN_MAX_S = 300.0                       # and ends anyway after this long: the path unit starts it again if need be
# Every refusal's words, fixed: nothing a request said is ever quoted in an answer
REFUSALS = {
    "unknown-verb": "The board can't do that: it can restart, add and remove apps, cycle a configured plug, "
                    "and answer, stop or start again a job.",
    "unknown-app": "That isn't an app in the catalogue.",
    "bad-request": "The request isn't one the board makes.",
    "no-request": "There's no such request (it was used already, or never made).",
    "too-old": "The request is too old: ask again from the page.",
    "not-allowed": "This server doesn't let the board do that ([board] actions in /etc/bromigos/server.toml).",
    "power-needs-code": "Cycling power needs a fresh code from sudo bromigos server board code at the server.",
    "needs-code": "Deleting an app's data needs a fresh code: run sudo bromigos server board code at the server, "
                  "and type it here. A code that signed a browser in doesn't count.",
    "job-failed": "The job didn't start. The server's log says why: journalctl -u bromigos-board-act.service",
    # a job's own actions
    "no-job": "There's no such job: its record may have been cleared away.",
    "ended": "That job has already ended.",
    "not-asking": "That job isn't asking that now: it was answered already, or the question changed.",
    "bad-choice": "That isn't one of the question's answers.",
    "not-safe": "Stopping that job now isn't safe. Its card says why.",
    "cant-retry": "That job can't be started again from here: it didn't end badly, or it wasn't started as safe to "
                  "start again.",
    "not-taken": "The job didn't take that in time. Look at its card, and try again.",
    "danger-needs-code": "That answer can't be undone, so it needs a fresh code: run sudo bromigos server board code "
                         "at the server, and type it here. A code that signed a browser in doesn't count.",
}


class Refused(Exception):
    """A refusal: its code, and that code's own fixed words."""

    def __init__(self, code):
        super().__init__(REFUSALS[code])
        self.code, self.words = code, REFUSALS[code]


def check_shape(verb, app, delete_data=False, code=None):
    """What both sides check first: a verb on the list, an app id that is a plain word, and
    deleting data only with remove and a code."""
    if not isinstance(verb, str) or (verb not in VERBS and verb != POWER):
        raise Refused("unknown-verb")
    if not isinstance(app, str) or not APP_ID.match(app):
        raise Refused("unknown-app")
    if delete_data not in (True, False):
        raise Refused("bad-request")
    if delete_data and verb != "remove":
        raise Refused("unknown-verb")
    if (delete_data or verb == POWER) and not (isinstance(code, str) and 0 < len(code) <= 32):
        raise Refused("power-needs-code" if verb == POWER else "needs-code")


def check_job_shape(verb, job, question=None, choice=None, code=None):
    """What both sides check first of a job's action: a verb on the list, a job's whole id, and for
    an answer the question's id and the choice's, each a plain word, and maybe a code (for a
    choice the job marks as can't be undone)."""
    if not isinstance(verb, str) or verb not in JOB_WORDS:
        raise Refused("unknown-verb")
    if not isinstance(job, str) or not JOB_ID.match(job):
        raise Refused("no-job")
    if verb == "job.answer":
        if not isinstance(question, str) or not ANSWER_ID.match(question):
            raise Refused("not-asking")
        if not isinstance(choice, str) or not ANSWER_ID.match(choice):
            raise Refused("bad-choice")
        if code is not None and not (isinstance(code, str) and 0 < len(code) <= 32):
            raise Refused("bad-request")
    elif question is not None or choice is not None or code is not None:
        raise Refused("bad-request")


def browser_words(text):
    """The browser's name as the job's device: plain letters only, short."""
    return re.sub(r"[^A-Za-z0-9 .-]", "", str(text or ""))[:40] or "a browser"


def _old(dfd, name, seconds):
    try:
        return time.time() - os.stat(name, dir_fd=dfd, follow_symlinks=False).st_mtime > seconds
    except OSError:
        return False


# ---------------------------------------------------------------- the API's side
def ask_page(doc, session):
    if doc.get("verb") == POWER and set(doc) - {"code"} != {"verb", "app"}:
        raise Refused("bad-request")
    return ask(doc.get("verb"), doc.get("app"), session, delete_data=doc.get("delete_data", False), code=doc.get("code"))


def ask(verb, app, session, now=None, delete_data=False, code=None):
    """Write the request, whole, into the board's own folder; its id. bromigos-board-act.path
    sees it there. Nothing is started from here: the API has no right to start anything."""
    check_shape(verb, app, delete_data, code)
    now = paths.now_ms() if now is None else now
    rid = secrets.token_hex(8)
    doc = {"schema": SCHEMA, "id": rid, "verb": verb, "app": app, "at": now, "session": session.get("id"),
           "browser": session.get("browser"), "delete_data": bool(delete_data)}
    if delete_data or verb == POWER:
        doc["code"] = code           # root checks it and uses it up; the request lives a few seconds
    dfd = paths.open_folder(paths.at(REQUESTS))
    try:
        # (never over a request that is there: an id is used once)
        paths.write_at(dfd, rid + ".json", paths.dump(doc), 0o640, replace=False)
    finally:
        os.close(dfd)
    return rid


def ask_job(verb, job, session, now=None, question=None, choice=None, code=None):
    """Write the request for a job's own action (verb: answer, cancel or retry), as ask() does
    for an app's; its id. `code`: a fresh console code, for a choice the job marks as can't be
    undone; root checks it and uses it up."""
    word = JOB_VERBS.get(verb) if isinstance(verb, str) else None
    check_job_shape(word, job, question, choice, code)
    now = paths.now_ms() if now is None else now
    rid = secrets.token_hex(8)
    doc = {"schema": SCHEMA, "id": rid, "verb": word, "job": job, "at": now, "session": session.get("id"),
           "browser": session.get("browser")}
    if word == "job.answer":
        doc.update(question=question, choice=choice)
        if code is not None:
            doc["code"] = code
    dfd = paths.open_folder(paths.at(REQUESTS))
    try:
        paths.write_at(dfd, rid + ".json", paths.dump(doc), 0o640, replace=False)
    finally:
        os.close(dfd)
    return rid


def result(rid):
    """The helper's answer to request rid, from root's folder; None while there is none."""
    if not REQUEST_ID.match(str(rid)):
        return None
    doc = paths.read_json(os.path.join(paths.at(RESULTS), rid + ".json"))
    return doc if isinstance(doc, dict) else None


def wait(rid, timeout=RESULT_WAIT_S, sleep=time.sleep, poll=0.1):
    """The helper's answer, or None when it hasn't given one in time. The answer is left where
    it is: the folder is root's, and the helper sweeps it."""
    end = time.monotonic() + timeout
    while True:
        doc = result(rid)
        if doc is not None or time.monotonic() >= end:
            return doc
        sleep(poll)


# ---------------------------------------------------------------- root's side
def board_ids():
    """(uid, gid) of the board's user; in a stand-in root, this process's own (the tests' one
    user plays both parts). (None, None) when the server has no such user."""
    if paths.stand_in():
        return os.getuid(), None
    try:
        pw = pwd.getpwnam(paths.USER)
        return pw.pw_uid, pw.pw_gid
    except KeyError:
        return None, None


def board_uid():
    return board_ids()[0]


@contextlib.contextmanager
def root_folder(path, mode, gid=None):
    """A descriptor of one of root's own folders, made when it's missing (its parent is root's)."""
    path = paths.at(path)
    if not os.path.lexists(path):
        os.makedirs(path, mode=mode, exist_ok=True)
        fd = paths.open_folder(path)
        try:
            if gid is not None:
                os.fchown(fd, -1, gid)
            os.fchmod(fd, mode)
        finally:
            os.close(fd)
    dfd = paths.open_folder(path)
    try:
        yield dfd
    finally:
        os.close(dfd)


def note_code(code, expires_at, now=None):
    """Root, as it makes a sign-in code and before it steps down: note the code in root's own
    folder too. Only a code noted here can ever approve a deletion."""
    now = paths.now_ms() if now is None else now
    code = auth.valid_code(code)
    if not code:
        raise ValueError("not a code")
    with root_folder(ROOT_CODES, 0o700) as dfd:
        for name in os.listdir(dfd):                        # the out-of-date ones go
            doc = auth._read(dfd, name) if auth.RECORD.match(name) else None
            if auth.RECORD.match(name) and (not doc or not isinstance(doc.get("expires_at"), int) or doc["expires_at"] <= now):
                auth._drop(dfd, name)
        paths.write_at(dfd, auth._sha(code) + ".json", paths.dump({"made_at": now, "expires_at": int(expires_at)}), 0o600)


def use_delete_code(text, now=None):
    """True once for a code that root made, that is inside its ten minutes, and that hasn't
    signed a browser in: its record is in root's folder and in the board's. Both are removed."""
    now = paths.now_ms() if now is None else now
    code = auth.valid_code(text)
    if not code:
        return False
    name = auth._sha(code) + ".json"
    try:
        with root_folder(ROOT_CODES, 0o700) as rfd:
            doc = auth._read(rfd, name)
            if not doc:
                return False                     # root never made it (or it was used): whatever the board's folder says
            if not auth._drop(rfd, name):
                return False                     # of two that try, one has it
            # the board's own record goes when the code signs a browser in: it must still be there
            try:
                with auth.folder(paths.CODES, make=False) as bfd:
                    there = auth._drop(bfd, name)
            except OSError:
                there = False
    except OSError:
        return False
    return bool(there and isinstance(doc.get("expires_at"), int) and now < doc["expires_at"])


def _remove(dfd, name):
    """Whatever is at `name` in the requests folder, gone: a file, a link (never followed), or a
    folder with all that is in it. A request that couldn't be removed would be read again at the
    helper's next look, and the next, for as long as it ran."""
    try:
        os.unlink(name, dir_fd=dfd)
    except FileNotFoundError:
        pass
    except (IsADirectoryError, PermissionError):
        # (unlink of a folder: EISDIR on Linux, EPERM elsewhere). rmtree opens through dir_fd and
        # never follows a link inside it
        shutil.rmtree(name, dir_fd=dfd, ignore_errors=True)
    except OSError:
        pass


def read_request(dfd, rid):
    """Request rid, read once and deleted. It must be a plain, small file that the board's user
    wrote: a link is never followed, and a FIFO never waited on."""
    name = rid + ".json"
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=dfd)
    except FileNotFoundError:
        raise Refused("no-request") from None
    except OSError:
        _remove(dfd, name)
        raise Refused("bad-request") from None
    try:
        st = os.fstat(fd)
        uid = board_uid()
        if not stat.S_ISREG(st.st_mode) or st.st_size > REQUEST_MAX_BYTES or uid is None or st.st_uid != uid:
            raise Refused("bad-request")
        raw = os.read(fd, REQUEST_MAX_BYTES + 1)
    finally:
        os.close(fd)
        _remove(dfd, name)
    try:
        doc = json.loads(raw)
    except ValueError:
        raise Refused("bad-request") from None
    if not isinstance(doc, dict) or doc.get("id") != rid:
        raise Refused("bad-request")
    return doc


def plug_command(plug):
    """Only a commissioned instance, never a template, a link or a writable unit."""
    from bromigos_homelab import provcatalog
    try:
        argv = provcatalog.power_cycle(plug)
        if not argv:
            return None
        unit = os.lstat(paths.at("/etc/systemd/system/" + argv[-1]))
    except (OSError, ValueError):
        return None
    if stat.S_ISREG(unit.st_mode) and unit.st_uid == os.geteuid() and not unit.st_mode & 0o022:
        return argv
    return None


def allowed_verbs():
    """Root's [board] actions. A power action is always opt-in, by plug name."""
    import tomllib
    try:
        with open(paths.at(paths.SERVER_TOML), "rb") as f:
            b = tomllib.load(f).get("board") or {}
    except (OSError, ValueError):
        b = {}
    v = b.get("actions", list(DEFAULT_ACTIONS)) if isinstance(b, dict) else list(DEFAULT_ACTIONS)
    if not isinstance(v, list):
        return []
    return [word for word in v if isinstance(word, str) and (word in DEFAULT_ACTIONS or word.startswith(POWER + ":"))]


def offered():
    """What the page may ask for on this server, for the board's document (`actions`): root's
    [board] actions, and nothing while actions aren't set up (no requests folder). Root reads
    this as it gathers the readings; the page shows a control only for what is listed."""
    if not os.path.isdir(paths.at(REQUESTS)):
        return []
    return [word for word in allowed_verbs() if word in DEFAULT_ACTIONS or plug_command(word.split(":", 1)[1])]


def catalogue():
    from bromigos_homelab import provcatalog
    return provcatalog.by_id()


def command(verb, app, name, browser, delete_data=False):
    """The job's argv, built here from checked words only. On a server every command is its
    whole path (paths.tool)."""
    if verb == POWER:
        kind, title, subject, lock = "power.cycle", POWER_TITLE, "plug", "power"
        argv = plug_command(app)
        if not argv:
            raise Refused("not-allowed")
    else:
        kind, title = VERBS[verb]
        subject, lock = "app", "apps"
        argv = [paths.tool("bromigos"), "lab", "apps", verb, app]
        if delete_data:
            title = DELETE_TITLE
            argv += ["--delete-data", "--yes"]
    return [paths.tool("bromigos-activity"), "run", "--kind", kind, "--title", title.format(name=name),
            "--subject", f"{subject}:{app}:{name}", "--lock", lock, "--via", "board", "--device", browser_words(browser),
            "--detach", "--json", "--", *argv]


def job_record(job):
    """Root's own record of job `job` (the activity records), or None: looked up by its whole id."""
    try:
        import bromigos_activity as A
        rec = A.find(A.Env(), job)
    except Exception:           # no such job, no records, no bromigos-core: there is no such job
        return None
    return rec if isinstance(rec, dict) and rec.get("id") == job else None


def job_command(verb, job, choice, browser):
    """A job's action as argv, from checked words only: the id root found a record for, and for an
    answer a choice that record offers."""
    tool = paths.tool("bromigos-activity")
    if verb == "job.answer":
        return [tool, "answer", job, choice, "--json"]
    if verb == "job.cancel":
        return [tool, "cancel", job, "--json"]
    return [tool, "retry", job, "--via", "board", "--device", browser_words(browser), "--detach", "--json"]


# what `bromigos activity` says when the job itself refuses (its "refused"), as the board's codes
REFUSED_AS = {"ended": "ended", "not-asking": "not-asking", "no-such-choice": "bad-choice", "unsafe": "not-safe",
              "not-retryable": "cant-retry"}


def decide_job(doc, now, run, log, record=None):
    """A request for a job's own action that was read: checked again against root's record of the
    job, and passed to `bromigos activity`. The answer."""
    verb, job, question, choice = doc.get("verb"), doc.get("job"), doc.get("question"), doc.get("choice")
    check_job_shape(verb, job, question, choice, doc.get("code"))
    if not isinstance(doc.get("at"), int) or isinstance(doc.get("at"), bool) or not 0 <= now - doc["at"] <= REQUEST_MAX_AGE_MS:
        raise Refused("too-old")
    if verb not in allowed_verbs():
        raise Refused("not-allowed")
    rec = (record or job_record)(job)
    if not rec:
        raise Refused("no-job")
    state = rec.get("state")
    if verb == "job.answer":
        q = rec.get("question") if isinstance(rec.get("question"), dict) else None
        if state in ENDED:
            raise Refused("ended")
        # the question's id is in the request so that an answer to a question that was replaced is refused
        if state != "needs-you" or not q or q.get("id") != question:
            raise Refused("not-asking")
        picked = next((c for c in q.get("choices") or [] if isinstance(c, dict) and c.get("id") == choice), None)
        if picked is None:
            raise Refused("bad-choice")
        # a choice the job marks as can't be undone (`[id!]`, "danger") takes what deleting an
        # app's data takes: a fresh code that root made, used up here. The session alone isn't
        # enough, whoever started the job (DESIGN §1: what can't be undone asks again)
        if picked.get("danger") is not False and picked.get("danger") is not None and not use_delete_code(doc.get("code"), now):
            raise Refused("danger-needs-code")
    elif verb == "job.cancel":
        if state in ENDED:
            raise Refused("ended")
        if not rec.get("cancel_safe"):
            raise Refused("not-safe")
    elif state not in RETRY_FROM or "retry" not in (rec.get("can") or []):
        raise Refused("cant-retry")
    argv = job_command(verb, job, choice, doc.get("browser"))
    run = run or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL))
    try:
        r = run(argv)
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"bromigos-board: the job's command didn't run: {e}")
        raise Refused("not-taken") from None
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = None
    out = out if isinstance(out, dict) else {}
    # started again: the new job's id (its record, where there's no systemd to hand the job to)
    new = out.get("id") or (out.get("job") or {}).get("id") if verb == "job.retry" else job
    new = new if isinstance(new, str) and JOB_ID.match(new) else None
    refused = r.returncode == 3 or out.get("ok") is False
    if refused or (r.returncode != 0 and not (verb == "job.retry" and new)):
        # the job refused in the moment between root's look and the command's, or the command failed
        code = REFUSED_AS.get(out.get("refused")) if refused else None
        if not code:
            log("bromigos-board: the job's command failed: " + ((r.stderr or r.stdout or "").strip().splitlines() or ["no word why"])[-1][:300])
        raise Refused(code or "not-taken")
    return {"schema": SCHEMA, "ok": True, "job": new, "words": JOB_WORDS[verb]}


def decide(doc, now, run, cat, log):
    """A request that was read: checked again, and its job started. The answer."""
    if doc.get("verb") in JOB_WORDS:
        return decide_job(doc, now, run, log)
    verb, app, delete_data = doc.get("verb"), doc.get("app"), doc.get("delete_data", False)
    check_shape(verb, app, delete_data, doc.get("code"))
    if not isinstance(doc.get("at"), int) or isinstance(doc.get("at"), bool) or not 0 <= now - doc["at"] <= REQUEST_MAX_AGE_MS:
        raise Refused("too-old")
    allowed = allowed_verbs()
    action = f"{POWER}:{app}" if verb == POWER else verb
    if action not in allowed or (delete_data and DELETE_DATA not in allowed):
        raise Refused("not-allowed")
    if verb == POWER:
        name, title = app, POWER_TITLE
    else:
        cat = catalogue() if cat is None else cat
        if app not in cat:
            raise Refused("unknown-app")
        name = cat[app].get("job") or cat[app].get("name") or app
        title = DELETE_TITLE if delete_data else VERBS[verb][1]
    argv = command(verb, app, name, doc.get("browser"), delete_data)
    if (delete_data or verb == POWER) and not use_delete_code(doc.get("code"), now):
        raise Refused("power-needs-code" if verb == POWER else "needs-code")
    run = run or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL))
    try:
        r = run(argv)
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"bromigos-board: the job's command didn't run: {e}")
        raise Refused("job-failed") from None
    if r.returncode != 0:
        log("bromigos-board: the job didn't start: " + ((r.stderr or r.stdout or "").strip().splitlines() or ["no word why"])[-1][:300])
        raise Refused("job-failed")
    try:
        job = json.loads(r.stdout).get("id")
    except (ValueError, AttributeError):
        job = None
    return {"schema": SCHEMA, "ok": True, "job": job if isinstance(job, str) else None,
            "words": title.format(name=name) + "."}


def answer(rid, out):
    """The helper's answer, in root's folder, for the board's group to read."""
    with root_folder(RESULTS, 0o750, board_ids()[1]) as dfd:
        paths.write_at(dfd, rid + ".json", paths.dump(out), 0o640, board_ids()[1])


def act(rid, run=None, now=None, cat=None, log=None, dfd=None):
    """Root: take request `rid` out of the folder, check it again and start its job. The answer,
    also written in root's results folder for the API."""
    log = log or (lambda words: print(words, file=sys.stderr))
    now = paths.now_ms() if now is None else now
    if not REQUEST_ID.match(str(rid)):
        return {"schema": SCHEMA, "ok": False, "code": "bad-request", "words": REFUSALS["bad-request"]}
    own = dfd is None
    try:
        if own:
            dfd = paths.open_folder(paths.at(REQUESTS))
        try:
            out = decide(read_request(dfd, rid), now, run, cat, log)
        finally:
            if own:
                os.close(dfd)
    except Refused as e:
        out = {"schema": SCHEMA, "ok": False, "code": e.code, "words": e.words}
    except OSError as e:
        log(f"bromigos-board: request {rid}: {e}")
        out = {"schema": SCHEMA, "ok": False, "code": "bad-request", "words": REFUSALS["bad-request"]}
    log(f"bromigos-board: request {rid}: " + ("started " + str(out.get("job")) if out["ok"] else "refused (" + out["code"] + ")"))
    try:
        answer(rid, out)
    except OSError as e:
        log(f"bromigos-board: request {rid}: its answer couldn't be written: {e}")
    return out


def sweep_results(now=None):
    """Answers older than a minute, removed (the API read them long ago, or stopped waiting)."""
    with contextlib.suppress(OSError):
        with root_folder(RESULTS, 0o750, board_ids()[1]) as dfd:
            for name in os.listdir(dfd):
                if _old(dfd, name, RESULT_KEEP_S):
                    with contextlib.suppress(OSError):
                        os.unlink(name, dir_fd=dfd)


def drain(run=None, cat=None, linger=None, poll=0.1, sleep=time.sleep, clock=time.monotonic, log=None,
          run_max=RUN_MAX_S):
    """Root: take every request out of the folder, one at a time, until the folder has had none
    for `linger` seconds. Returns how many it handled.

    Each request is handled once: it is deleted as it is read. None is lost: one that arrives
    while this runs is seen on the next look, and one that arrives as this ends starts the helper
    again (bromigos-board-act.path looks at the folder when the service stops). Anything else in
    the folder is removed: a request left half-written a minute ago, a link, a folder."""
    log = log or (lambda words: print(words, file=sys.stderr))
    linger = LINGER_S if linger is None else linger
    handled, quiet_since = 0, clock()
    started = quiet_since
    dfd = paths.open_folder(paths.at(REQUESTS))
    try:
        while True:
            busy = False
            for name in sorted(os.listdir(dfd)):
                if clock() - started >= run_max:
                    return handled               # long enough: what's left starts the helper again
                m = REQUEST_FILE.match(name)
                if m:
                    act(m.group(1), run=run, cat=cat, log=log, dfd=dfd)
                    handled += 1
                    busy = True
                elif name.startswith(".") and name.endswith(".tmp") and not _old(dfd, name, TEMP_KEEP_S):
                    continue                     # the API is writing it now
                else:
                    log(f"bromigos-board: removed what isn't a request from the requests folder ({len(name)} letters long)")
                    _remove(dfd, name)
                    busy = True
            sweep_results()
            if busy:
                quiet_since = clock()
            elif clock() - quiet_since >= linger:
                return handled
            else:
                sleep(poll)
    finally:
        os.close(dfd)
