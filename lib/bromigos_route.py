"""bromigos_route: where one of the owner's asks is worked, and why (`route_ask`, docs/coordinator-mcp.md).

The coordinator's Lead splits each of the owner's messages into its asks and files a ticket for each one
not tracked yet, the same turn, even when it is off the topic of the conversation. This says where each
ticket goes, in code the Lead calls, so the rule is the same every time and its reason is written on the
ticket:

    fleet   the lab's ghosts: the default, for every repository. Ghosts change the engine and the lab's
            configuration too, with two companies' reviews, so a repository is never a reason against
            them. Nor is a full fleet: it is meant to be full, and the ticket waits in line.
    local   a builder on this computer (`start_builder`, the company's builder host): work that needs
            this computer (a desktop or GUI render, the owner's own devices or this workstation's setup,
            secrets kept here, hardware), a file no ghost can change yet (`guarded_file`, only when the
            Lead names it), or a fleet that is stuck.
    owner   the owner: money, legal matters, a secret only they hold or may change, arming, and what only
            they say yes to: a sign-in as them, who may approve, sending or signing as them, their private
            space, deleting data. Nothing else is asked of them. The ticket's own line says "Who can start
            it: Not yet", which the fleet's grooming keeps from every ghost until they have answered.

The Lead says so by naming the need. A word alone (contract, secret, pay) sends nothing to the owner and
starts nothing: the ticket is filed without a yes, asks on it whether the work itself does what the word
names, and the fleet's lead reads that before a ghost may start. Until 31 December 2026 such a word was
enough. The fleet held 65 tickets by one that day; of 20 read by hand none needed the owner.

    route(needs=..., words=..., repo=..., fleet=...) -> Route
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
    "owner_only": "only the owner says yes to it: a sign-in as them, who may approve, sending or signing as them, their private space, deleting data",
}
LOCAL_NEEDS = {
    "this_computer": "it needs this computer itself",
    "screen": "it needs a desktop or GUI render on this computer",
    "owner_device": "it needs the owner's own devices",
    "workstation": "it changes this workstation's own setup",
    "local_secret": "it uses keys and sign-ins kept on this computer",
    "hardware": "it needs hardware attached to this computer",
    # What the agents repository still shuts to every ghost (its docs/security.md, "What ghosts never change"): nothing
    # opens a workflow, and only a person's own line opens a file that instructs agents. A file that decides who may
    # approve is not one of them: a ghost may write it, and a person merges it whoever wrote it.
    "guarded_file": "it changes a workflow file or a file that instructs agents, which no ghost can change yet",
}
NEEDS = (*OWNER_NEEDS, *LOCAL_NEEDS)
# Needs from before 2026-12-27, when the engine's and the lab's files were taken for closed to ghosts: a session that
# still has the old rules may send them. They are accepted and decide nothing.
OLD_NEEDS = ("engine", "lab")

# Words that may name an owner's matter, in the ask's own words too: the builder host's and the store's reserved
# words. They only ask for a reading.
OWNER_WORDS = RESERVED_WORDS
# Money in plainer words than the reserved ones: paying, buying, a refund or an invoice.
MONEY_WORDS = re.compile(r"(?i)\b(pay|buy|purchase|invoice|refund)\b")
# Sending as the owner, in their own words ("send it as me"): nobody but them may.
SEND_AS_WORDS = re.compile(r"(?i)\b(send(?:ing)? (?:it |this |that |them )?as (?:me|myself|him|her|them|the owner))\b")
# A price beside a word for taking it on ("subscribe to the plan, 75 dollars a month"). A price alone says nothing: caps and costs are work.
_PRICE = r"(?:[$€£]\s?\d[\d.,]*|\b\d[\d.,]*\s?(?:dollars|usd|euros?|eur)\b)"
_TAKE_ON = r"\b(?:subscribe|sign(?:ing)? up|upgrade|order|top up|book)\b"
PRICE_WORDS = re.compile(rf"(?i)({_TAKE_ON}[^.!?]{{0,120}}{_PRICE}|{_PRICE}[^.!?]{{0,120}}{_TAKE_ON})")
# Signing in somewhere as a person.
SIGN_IN_WORDS = re.compile(r"(?i)\b((?:sign(?:ing)?|log(?:ging)?)[ -]?in\b[^.!?]{0,60}\b(?:(?:the )?owner'?s?|my|his|her|their|personal) (?:own )?(?:[\w-]+ )?(?:account|log-?in|sign-?in|identity|password))\b")
SECRET_WORDS = re.compile(r"(?i)^(secrets?|credentials?|passwords?)$")
# Work only this computer can do, read in the ask's words when the Lead named no need.
LOCAL_WORDS = re.compile(
    r"(?i)\b(screenshots?|on this (?:computer|machine|workstation|desktop)|my (?:phone|pixel|watch|laptop|workstation|desktop|computer|machine)"
    r"|(?:the|this|his|her|their) workstation|workstation'?s? (?:config|setup|settings)|hyprland|waybar|dotfiles?|keyring|usb|bluetooth|hardware)\b")

# Who moves a card that waits for the fleet itself (agents sessions/waitwords.py MOVERS).
FLEET_MOVERS = ("queue", "ghost")

# `asked_by` when the owner typed the words themselves. Anything else is the program that passed the ask on.
OWNER_NAMES = ("owner", "the owner")

SAY = {"fleet": "Filed {ref} → fleet", "local": "Filed {ref} → builder here", "owner": "Filed {ref} → yours to decide"}


@dataclass
class Route:
    route: str                       # fleet, local or owner
    reason: str                      # one line: why this route
    notes: list = field(default_factory=list)   # what the Lead should know (a full fleet, a state unread, words to avoid)
    words: str = ""                  # the words that ask for a reading before anything starts, or ""


def fleet_state(flow, company):
    """(state, words) of a company's fleet from `flow`'s answer: `stuck` when no ghost started work on the last
    two days while cards wait for one (the store's movers `queue` and `ghost`; a card waiting for a builder, the
    reviewer or a person doesn't count), also when every slot is taken; `full` when every work slot is in use;
    `ok`, or `unknown` with why."""
    if not isinstance(flow, dict):
        return "unknown", "the fleet's flow was not read"
    queue = flow.get("ci_queue") if isinstance(flow.get("ci_queue"), dict) else {}
    slots = queue.get("slots") if isinstance(queue.get("slots"), dict) else {}
    days = ((flow.get("companies") or {}).get(company) or {}).get("days") or []
    started = [d.get("started") for d in days[-2:] if isinstance(d, dict)]
    waiting = sum(h.get("count") or 0 for h in flow.get("held") or []
                  if isinstance(h, dict) and h.get("company") == company and h.get("mover") in FLEET_MOVERS)
    if len(started) == 2 and all(s == 0 for s in started) and waiting:
        return "stuck", f"no ghost started work in two days while {waiting} cards wait"
    used, room = slots.get("in_use"), slots.get("capacity")
    if isinstance(used, int) and isinstance(room, int) and room > 0 and used >= room:
        return "full", f"every work slot is in use ({used} of {room})"
    if not days:
        return "unknown", "the flow had no days for this company"
    return "ok", "the fleet is taking work"


def route(needs=(), words="", repo=None, fleet=("unknown", "")):
    """Where an ask goes. `needs`: what the Lead says it needs (NEEDS); `words`: its title and why, read for acts only
    the owner may do (a price to take on, sending or signing in as a person), for words that need a reading first
    (`Route.words`) and for work only this computer can do; `repo`: the repository it changes, which the reason
    names and which never decides; `fleet`: fleet_state's answer."""
    old = [n for n in dict.fromkeys(needs or ()) if n in OLD_NEEDS]
    needs = [n for n in dict.fromkeys(needs or ()) if n in NEEDS]
    words = " ".join(str(words or "").split())         # "send it\nas me" reads as it is filed
    notes = [f"{' and '.join(old)}: no longer a need, and it decided nothing (ghosts change the engine's and the lab's files)"] if old else []
    owner = [n for n in needs if n in OWNER_NEEDS]
    if owner:
        return Route("owner", "; ".join(OWNER_NEEDS[n] for n in owner), notes=notes)
    acts = sorted({m.group(1).lower() for pattern in (PRICE_WORDS, SEND_AS_WORDS, SIGN_IN_WORDS) for m in pattern.finditer(words)})
    if acts:
        return Route("owner", f"its words are the owner's matters ({', '.join(acts)})", notes=notes)
    hits = sorted({m.group(1).lower() for pattern in (OWNER_WORDS, MONEY_WORDS) for m in pattern.finditer(words)})
    # Secrets kept on this computer are a builder's to use, not the owner's to give; the builder host still
    # refuses a card that speaks of them, so the ticket says it without those words.
    if hits and "local_secret" in needs and all(SECRET_WORDS.match(h) for h in hits):
        notes.append(f"the builder host refuses a card whose words say {', '.join(hits)}: word the ticket without them")
        hits = []
    named = ", ".join(hits)
    if named:
        notes.append(f"its words say {named}: if the work itself does what they name, ask again with the need ({', '.join(OWNER_NEEDS)}); "
                     "if not, file it as it is")
    local = [n for n in needs if n in LOCAL_NEEDS]
    if local:
        return Route("local", "; ".join(LOCAL_NEEDS[n] for n in local), notes=notes, words=named)
    seen = LOCAL_WORDS.search(words or "")
    if seen:
        return Route("local", f"it needs this computer (\"{seen.group(1)}\")", notes=notes, words=named)
    state, why = fleet if isinstance(fleet, (tuple, list)) and len(fleet) == 2 else ("unknown", "")
    if state == "stuck":
        return Route("local", f"the fleet is stuck: {why}", notes=notes, words=named)
    if state == "full":
        notes.append(f"{why}: the ticket waits in line, and a ghost takes it when one is free")
    if state == "unknown":
        notes.append(f"the fleet's state is unknown ({why or 'not read'}): the fleet by default")
    return Route("fleet", f"it is work{f' in {repo}' if repo else ''} that a ghost can do", notes=notes, words=named)


ROUTE_LINE = {
    "fleet": "Route: the fleet (the lab's ghosts), because {reason}.",
    "local": "Route: a builder on the owner's computer, because {reason}. It needs a builder, not a ghost.",
    "owner": ("Route: the owner decides, because {reason}. Who can start it: Not yet: it follows the owner's answer."),
}

# On the ticket when a word asks for a reading (`Route.words`): the fleet's lead reads it with the ticket.
READ_LINE = ("Read before it starts: its words say {words}. If the work itself does what that names, it is the owner's; if the word only stands "
             "there, it is ordinary work.")


def key_of(company, title, date, repo=None):
    """The ticket's idempotency key: the same ask (company, repository and title) on the same day is filed once."""
    digest = hashlib.sha256(f"{company}\n{repo or ''}\n{' '.join(title.split()).casefold()}".encode()).hexdigest()[:12]
    return f"ask/{date}/{digest}"


def asked_line(asked, asked_by, date):
    """Whose words the ticket quotes, said as it is: the owner's only when the Lead says the owner typed them."""
    # The words go on the ticket as they were written, less anything that looks like a secret (a pasted token or password).
    said, who = redact(" ".join(str(asked or "").split())), redact(" ".join(str(asked_by or "").split()))
    if who.casefold() in OWNER_NAMES:
        return f"Asked by the owner on {date}, in the owner's words: \"{said}\""
    if who:
        return f"Passed on by {who} on {date}, not typed by the owner: \"{said}\""
    return f"Asked on {date} (the Lead didn't say who wrote this): \"{said}\""


def plan(r, company, title, why, done_when, asked, date, repo=None, size=None, tracked=None, labels=True, asked_by=None):
    """The tool calls that file the ask's ticket and start its work, in order, each {tool, arguments}; `{ref}`
    in a later step's arguments is the filed ticket's ref. With `tracked` (a ref the ask already has), nothing
    is filed. `labels: False` for a file_ticket that takes none (a person's delegation: the lead labels it);
    the repository is said in the text either way ("Repository: …", which the lead's grooming reads first).
    `asked_by`: who wrote `asked` (asked_line)."""
    line = ROUTE_LINE[r.route].format(reason=r.reason) + (f" {READ_LINE.format(words=r.words)}" if r.words else "")
    full_why = (f"{why.strip()}\n\n{asked_line(asked, asked_by, date)}\n\n{line}"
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
            if r.route == "fleet" and not r.words:
                args["accept"] = True          # the Lead filed it as work to do: VECTOR's yes goes with the filing, and no lead reads it first
        steps.append({"tool": "file_ticket", "arguments": args})
    if r.route == "local" and r.words:
        r.notes.append("no builder is started for it yet: read it first, and start one on the ticket if the work itself does none of that")
    elif r.route == "local":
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
        steps.append({"tool": "start_builder", "arguments": args})
    return steps, line
