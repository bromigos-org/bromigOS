"""The other doctors' findings, for `bromigos doctor`'s one list (docs/doctor.md, "The other doctors").

  lab     `bromigos lab doctor --json`      the lab's services
  ghost   `ghost doctor --models --json`    ghost's jobs and the models they run on
  fleet   `bromigos shift doctor --json`    the shift doctor's last run, through your company's connection

Each is asked with its own command, which stays as it is, and only where it's set up. One that fails or
takes too long is said to be unavailable and hides nothing. Everything they say is somebody else's
text: it is shown, never run, and none of it is ever safe to automate.
"""
import concurrent.futures as cf
import json
import os
import tomllib

NAMES = {"lab": "the lab", "ghost": "ghost", "fleet": "the ghosts' shift"}
TIMEOUT = {"lab": 60, "ghost": 20, "fleet": 30}
LAB_STATUS = {"fail": "fail", "warn": "warn", "ok": "ok", "skip": "unknown"}
STATUSES = ("fail", "warn", "unknown", "ok")
CONFIDENCE = ("sure", "likely")


class NotSetUp(Exception):
    """This computer doesn't have that part."""


class Unavailable(Exception):
    """It is set up, but it gave no answer."""


def said(value, most=400):
    """Somebody else's text on one line, without what could steer a terminal."""
    text = " ".join("".join(ch if ch.isprintable() else " " for ch in str(value if value is not None else "")).split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def row(source, check, id, status, what, where="", detail="", say="", commands=(), since=None, confidence="unknown", look=""):
    """One finding in bromigos_doctor's form. What the other doctor doesn't say stays unknown."""
    wrong = status != "ok"
    return {"id": f"{source}.{said(id, 160)}", "check": said(check, 60), "source": source, "status": status, "what": said(what, 200),
            "where": said(where, 120) or NAMES[source], "since": since if wrong else None,
            "confidence": "sure" if not wrong else confidence if confidence in CONFIDENCE and status != "unknown" else "unknown",
            "detail": said(detail), "fix": {"say": said(say) or "It names no fix.", "commands": list(commands)} if wrong else None,
            "safe_to_automate": False, "proof": {"look": look, "helped": None} if wrong else None}


def asked(env, source, argv):
    """(the command's JSON, what it said beside it)."""
    rc, out, err = env.run(argv, timeout=TIMEOUT[source])
    try:
        doc = json.loads(out)
        if isinstance(doc, dict):
            return doc, err
    except ValueError:
        pass
    raise Unavailable(said(err.strip().splitlines()[-1] if err.strip() else f"`{' '.join(argv)}` ended with {rc} and no answer", 200))


def rows_of(value):
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def lab(env, company=None):
    if not env.find("bromigos-lab"):
        raise NotSetUp("bromigos-lab isn't installed")
    doc, _ = asked(env, "lab", ["bromigos-lab", "doctor", "--json"])
    if not isinstance(doc.get("findings"), list):
        raise Unavailable("its answer holds no findings")
    found = [f for f in rows_of(doc["findings"]) if doc.get("configured") or f.get("check") == "ghosts"]
    if not found and not doc.get("configured"):
        raise NotSetUp("no lab is connected")
    return [row("lab", f.get("check"), f.get("id"), LAB_STATUS.get(f.get("status"), "unknown"), f.get("title"), f.get("source"),
                f.get("detail"), f.get("fix"), look=f"`bromigos lab doctor --check {said(f.get('check'), 60)}` says it is fine")
            for f in found]


def ghost(env, company=None):
    if not env.find("ghost") or not os.path.isfile(os.path.join(env.config_home, "ghost-shift/ghost.json")):
        raise NotSetUp("ghost isn't set up")
    # without --check: it reads its own settings, no key, and asks no server
    doc, beside = asked(env, "ghost", ["ghost", "doctor", "--models", "--json"])
    if not isinstance(doc.get("rows"), list):
        raise Unavailable("its answer holds no jobs")
    found = []
    idle = [said(r.get("address"), 60) for r in rows_of(doc["rows"]) if r.get("unavailable")]
    if idle:
        n = len(idle)
        found.append(row("ghost", "models", "models.jobs", "warn", f"{n} job{'s have' if n != 1 else ' has'} no model to run on: "
                         f"{', '.join(idle[:5])}{' and more' if n > 5 else ''}", "ghost.json", say="Connect a model for them.",
                         commands=["ghost setup"], confidence="sure", look="`ghost doctor --models` names a model for each job"))
    for r in rows_of(doc.get("roles")):
        if isinstance(r.get("spent"), dict):
            ends = said(r["spent"].get("resets_at"), 40)
            found.append(row("ghost", "models", f"models.spent.{said(r.get('role'), 60)}", "warn",
                             f"The plan behind ghost's role {said(r.get('role'), 60)} ran out", "ghost.json",
                             f"It starts again at {ends}." if ends else "", "Wait for it, or give the role another model.",
                             ["ghost doctor --models"], confidence="likely", look="a job starts on that plan again"))
    for line in beside.splitlines():
        if line.startswith("Sessions to your account:"):
            lost = "can't be told" in line
            found.append(row("ghost", "sessions", "sessions.sent", "unknown" if lost else "warn",
                             "Whether ghost's sessions reach your account can't be told" if lost else "Sessions of ghost's don't reach your account",
                             detail=line.split(":", 1)[1], say="Send them now.", commands=["ghost sync"], confidence="sure",
                             look="`ghost doctor --models` no longer says so"))
    return found or [row("ghost", "models", "models.all", "ok", "Every job has a model set")]


def store_named(env):
    path = env.environ.get("BROMIGOS_GHOSTS_CONFIG") or os.path.join(env.config_home, "bromigos/ghosts.toml")
    try:
        with open(path, "rb") as f:
            return bool(tomllib.load(f).get("url"))
    except (OSError, ValueError):
        return False


def fleet(env, company=None):
    if not env.find("bromigos-shift") or not store_named(env):
        raise NotSetUp("no company is connected")
    doc, _ = asked(env, "fleet", ["bromigos-shift", "doctor", "--json", *(["--company", company] if company else [])])
    name, last = said(doc.get("company"), 63), doc.get("last_run")
    again = f"`bromigos shift doctor --company {name}` shows a later run without it"
    if not isinstance(last, dict):
        return [row("fleet", "shift", "shift.run", "unknown", "The shift doctor told of no finished run", name,
                    say="See its reports.", commands=["bromigos shift doctor"], look=again)]
    digest = said(last.get("digest_url"), 300)
    if not isinstance(last.get("findings"), list):
        return [row("fleet", "shift", "shift.findings", "unknown", "What the shift doctor found can't be told from here", name,
                    f"It last ran at {said(last.get('at'), 40) or 'an unknown time'}. Your company's connection carries that it ran, "
                    "but not what it found.", f"Read its digest: {digest}" if digest else "See its reports.",
                    [] if digest else ["bromigos shift doctor"], look="this line gives way to its findings")]
    found = []                                      # in this list's own form already: read, checked and cut, never trusted
    for f in rows_of(last["findings"]):
        mend, proof = (f.get(k) if isinstance(f.get(k), dict) else {} for k in ("fix", "proof"))
        commands = mend.get("commands") if isinstance(mend.get("commands"), list) else []
        since = f.get("since")
        found.append(row("fleet", f.get("check"), f.get("id") or f.get("check"), f.get("status") if f.get("status") in STATUSES else "unknown",
                         f.get("what"), f"{name}: {said(f.get('where'), 90)}" if f.get("where") else name, f.get("detail"),
                         mend.get("say") or f"Read its digest{': ' + digest if digest else '.'}", [said(c) for c in commands[:12]],
                         since if isinstance(since, int) and not isinstance(since, bool) and since > 0 else None, f.get("confidence"),
                         said(proof.get("look"), 200) or again))
    return found or [row("fleet", "shift", "shift.all", "ok", "The shift doctor found nothing")]


SOURCES = {"lab": lab, "ghost": ghost, "fleet": fleet}


def one(env, name, company):
    try:
        return {"source": name, "state": "read", "why": None}, SOURCES[name](env, company)
    except NotSetUp as e:
        return {"source": name, "state": "not set up", "why": str(e)}, []
    except Unavailable as e:
        why = str(e)
    except Exception as e:  # an answer in a form nobody thought of hides nothing either
        why = f"its answer can't be read: {type(e).__name__}: {said(e, 200)}"
    return {"source": name, "state": "unavailable", "why": why}, [
        row(name, "source", "source", "unknown", f"{NAMES[name][0].upper()}{NAMES[name][1:]} can't be reached: its findings are missing here",
            detail=why, say="Ask it by itself to see why.", commands=[COMMANDS[name]], look="its findings are in this list")]


COMMANDS = {"lab": "bromigos lab doctor", "ghost": "ghost doctor --models", "fleet": "bromigos shift doctor"}


def read(env, names, company=None):
    """[(how asking it went, its findings)] for each of `names`, all at the same time."""
    with cf.ThreadPoolExecutor(max(1, len(names))) as pool:
        return list(pool.map(lambda n: one(env, n, company), names))
