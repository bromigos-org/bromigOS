"""bromigos_route: where one of the owner's asks is worked, and why (`route_ask`, docs/coordinator-mcp.md).

The coordinator's Lead splits each of the owner's messages into its asks and files a ticket for each one
not tracked yet, the same turn, even when it is off the topic of the conversation. This says where each
ticket goes, in code the Lead calls, so the rule is the same every time and its reason is written on the
ticket:

    fleet   the lab's ghosts: product work in a repository the fleet may change. The default.
    local   a builder on this computer (`start_builder`, the company's builder host): work that needs
            this computer (a desktop or GUI render, the owner's own devices or this workstation's setup,
            secrets kept here, hardware), engine or lab files no ghost may change, or a fleet that is
            stuck or out of room.
    owner   the owner himself: money, legal matters, a secret only he holds or may change, arming.
            Nothing else is asked of him. (Sending as him is his too: no ghost or builder may, and the
            store and the builder host refuse it, so it is filed for him rather than started.)

    route(needs=..., words=..., repo=..., engine_repos=..., fleet=...) -> Route
    fleet_state(flow_answer, company) -> (state, words)     state: ok, stuck, full or unknown
    plan(route, company=..., title=..., why=..., done_when=..., asked=..., ...) -> the tool calls to make

Pure: nothing here reads or writes anything. `bromigos_mcp.Tools.t_route_ask` reads the company's flow for
`fleet_state` and answers `plan`'s steps for the Lead to make with `act`.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from bromigos_activity import redact
from bromigos_builders import RESERVED_WORDS

ROUTES = ("fleet", "local", "owner")

# What an ask may need, as the Lead names it (`needs`), and the plain words its reason uses.
OWNER_NEEDS = {
    "money": "it spends or moves money",
    "legal": "it is a legal matter",
    "secret": "it needs a secret only the owner holds or may change",
    "arming": "it arms something that acts with real money",
}
LOCAL_NEEDS = {
    "this_computer": "it needs this computer itself",
    "screen": "it needs a desktop or GUI render on this computer",
    "owner_device": "it needs the owner's own devices",
    "workstation": "it changes this workstation's own setup",
    "local_secret": "it uses keys and sign-ins kept on this computer",
    "hardware": "it needs hardware attached to this computer",
    "engine": "it changes the engine's files, which no ghost may change",
    "lab": "it changes lab files no ghost may change",
}
NEEDS = (*OWNER_NEEDS, *LOCAL_NEEDS)

# The owner's own matters, read in the ask's words too: the builder host's and the store's reserved words,
# so what the fleet and the builders refuse is what goes to the owner.
OWNER_WORDS = RESERVED_WORDS
# Money in plainer words than the reserved ones: paying, buying, a refund or an invoice is the owner's too.
MONEY_WORDS = re.compile(r"(?i)\b(pay|buy|purchase|invoice|refund)\b")
# Sending as him in his own words ("send it as me"): nobody but him may.
SEND_AS_WORDS = re.compile(r"(?i)\b(send(?:ing)? (?:it |this |that |them )?as (?:me|myself|him|her|the owner))\b")
SECRET_WORDS = re.compile(r"(?i)^(secrets?|credentials?|passwords?)$")
# Work only this computer can do, read in the ask's words when the Lead named no need.
LOCAL_WORDS = re.compile(
    r"(?i)\b(screenshots?|on this (?:computer|machine|workstation|desktop)|my (?:phone|pixel|watch|laptop|workstation|desktop|computer|machine)"
    r"|(?:the|this|his) workstation|workstation'?s? (?:config|setup|settings)|hyprland|waybar|dotfiles?|keyring|usb|bluetooth|hardware)\b")

# Who moves a card that waits for the fleet itself (agents sessions/waitwords.py MOVERS).
FLEET_MOVERS = ("queue", "ghost")

SAY = {"fleet": "Filed {ref} → fleet", "local": "Filed {ref} → builder here", "owner": "Filed {ref} → yours to decide"}


@dataclass
class Route:
    route: str                       # fleet, local or owner
    reason: str                      # one line: why this route
    kind: str | None = None          # for a builder: engine or lab (None: the store picks from the card)
    notes: list = field(default_factory=list)   # what the Lead should know (a fleet state unread, words to avoid)


def fleet_state(flow, company):
    """(state, words) of a company's fleet from `flow`'s answer: `full` when every work slot is in use, `stuck`
    when no ghost started work on the last two days while cards wait for one (the store's movers `queue` and
    `ghost`; a card waiting for a builder, the reviewer or a person doesn't count), `ok`, or `unknown` with why."""
    if not isinstance(flow, dict):
        return "unknown", "the fleet's flow was not read"
    queue = flow.get("ci_queue") if isinstance(flow.get("ci_queue"), dict) else {}
    slots = queue.get("slots") if isinstance(queue.get("slots"), dict) else {}
    used, room = slots.get("in_use"), slots.get("capacity")
    if isinstance(used, int) and isinstance(room, int) and room > 0 and used >= room:
        return "full", f"every work slot is in use ({used} of {room})"
    days = ((flow.get("companies") or {}).get(company) or {}).get("days") or []
    started = [d.get("started") for d in days[-2:] if isinstance(d, dict)]
    waiting = sum(h.get("count") or 0 for h in flow.get("held") or []
                  if isinstance(h, dict) and h.get("company") == company and h.get("mover") in FLEET_MOVERS)
    if len(started) == 2 and all(s == 0 for s in started) and waiting:
        return "stuck", f"no ghost started work in two days while {waiting} cards wait"
    if not days:
        return "unknown", "the flow had no days for this company"
    return "ok", "the fleet is taking work"


def route(needs=(), words="", repo=None, engine_repos=(), fleet=("unknown", "")):
    """Where an ask goes. `needs`: what the Lead says it needs (NEEDS); `words`: its title and why, read for the
    owner's matters and for work only this computer can do; `repo`: the repository it changes; `engine_repos`:
    the repositories no ghost may change; `fleet`: fleet_state's answer."""
    needs = [n for n in dict.fromkeys(needs or ()) if n in NEEDS]
    words = " ".join(str(words or "").split())         # "send it\nas me" reads as it is filed
    notes = []
    owner = [n for n in needs if n in OWNER_NEEDS]
    if owner:
        return Route("owner", "; ".join(OWNER_NEEDS[n] for n in owner), notes=notes)
    hits = sorted({m.group(1).lower() for pattern in (OWNER_WORDS, MONEY_WORDS, SEND_AS_WORDS) for m in pattern.finditer(words or "")})
    # Secrets kept on this computer are a builder's to use, not the owner's to give; the builder host still
    # refuses a card that speaks of them, so the ticket says it without those words.
    if hits and "local_secret" in needs and all(SECRET_WORDS.match(h) for h in hits):
        notes.append(f"the builder host refuses a card whose words say {', '.join(hits)}: word the ticket without them")
        hits = []
    if hits:
        return Route("owner", f"its words are the owner's matters ({', '.join(hits)})", notes=notes)
    kind = "lab" if "lab" in needs else None
    if repo and repo.lower() in {r.lower() for r in engine_repos if r} and "engine" not in needs:
        needs.append("engine")
    local = [n for n in needs if n in LOCAL_NEEDS]
    if local:
        return Route("local", "; ".join(LOCAL_NEEDS[n] for n in local), kind=kind or ("engine" if "engine" in local else None), notes=notes)
    seen = LOCAL_WORDS.search(words or "")
    if seen:
        return Route("local", f"it needs this computer (\"{seen.group(1)}\")", notes=notes)
    state, why = fleet if isinstance(fleet, (tuple, list)) and len(fleet) == 2 else ("unknown", "")
    if state in ("full", "stuck"):
        return Route("local", f"the fleet is {'out of room' if state == 'full' else 'stuck'}: {why}", notes=notes)
    if state == "unknown":
        notes.append(f"the fleet's state is unknown ({why or 'not read'}): the fleet by default")
    where = f"product work in {repo}" if repo else "product work"
    return Route("fleet", f"{where}, which the fleet may change", notes=notes)


ROUTE_LINE = {
    "fleet": "Route: the fleet (the lab's ghosts), because {reason}.",
    "local": "Route: a builder on the owner's computer, because {reason}. It needs a builder, not a ghost.",
    "owner": ("Route: the owner decides, because {reason}. Who can start it: Not yet: it follows the owner's answer."),
}


def key_of(company, title, date, repo=None):
    """The ticket's idempotency key: the same ask (company, repository and title) on the same day is filed once."""
    digest = hashlib.sha256(f"{company}\n{repo or ''}\n{' '.join(title.split()).casefold()}".encode()).hexdigest()[:12]
    return f"ask/{date}/{digest}"


def plan(r, company, title, why, done_when, asked, date, repo=None, size=None, tracked=None, labels=True):
    """The tool calls that file the ask's ticket and start its work, in order, each {tool, arguments}; `{ref}`
    in a later step's arguments is the filed ticket's ref. With `tracked` (a ref the ask already has), nothing
    is filed. `labels: False` for a file_ticket that takes none (a person's delegation: the lead labels it);
    the repository is said in the text either way ("Repository: …", which the lead's grooming reads first)."""
    line = ROUTE_LINE[r.route].format(reason=r.reason)
    # His words go on the ticket as he wrote them, less anything that looks like a secret (a pasted token or password).
    said = redact(" ".join(str(asked or "").split()))
    full_why = (f"{why.strip()}\n\nAsked by the owner on {date}, in his words: \"{said}\"\n\n{line}"
                + (f"\n\nRepository: {repo}" if repo else ""))
    steps = []
    ref = tracked or "{ref}"
    if not tracked:
        args = {"company": company, "title": " ".join(title.split()), "why": full_why, "done_when": done_when.strip(),
                "key": key_of(company, title, date, repo)}
        if size:
            args["size"] = size
        # A label that ends in "ready" starts work: the store refuses it to the seat, so such a repository is said in the text alone.
        if repo and labels and not repo.lower().endswith("ready"):
            args["labels"] = [f"repo:{repo}"]
            if r.route == "fleet":
                args["accept"] = True          # the owner asked for it: VECTOR's yes goes with the filing, and no lead reads it first
        steps.append({"tool": "file_ticket", "arguments": args})
    if r.route == "local":
        asks = f"{title}\n{done_when}\n{r.reason}"
        if RESERVED_WORDS.search(asks):
            r.notes.append(f"the builder host refuses an ask whose words say {RESERVED_WORDS.search(asks).group(1).lower()}: "
                           "word the title and done-when without it")
        args = {"company": company, "card": ref, "text": f"{' '.join(title.split())}. Done when: {done_when.strip()}",
                "why": r.reason[:300], "key": key_of(company, f"{title}\n{tracked or ''}", date, repo).replace("ask/", "build/", 1)}
        if not repo:
            r.notes.append("a builder works in one repository: give `repo` (without one the builder host takes the engine's)")
        elif "labels" not in (steps[0]["arguments"] if steps else {"labels": True}):
            r.notes.append(f"the builder host finds the repository by the card's repo: label, which {repo} can't have: "
                           "start it on a card that has one, or the host takes the engine's")
        if r.kind:
            args["kind"] = r.kind
        steps.append({"tool": "start_builder", "arguments": args})
    return steps, line
