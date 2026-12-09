"""`bromigos mail`: the founder's own say over what the lab's mail keeper sends (the engine's
docs/mail.md, "Sending").

The lab's mail keeper reads and sorts a company's connected mailboxes and drafts replies and
follow-ups in their own threads. Whether anything is sent is the founder's switch, per mailbox,
and only the founder's own sign-in sets it (the lab's connections receiver):

  drafts   the keeper drafts and never sends (the default)
  ask      each send waits as an ask: you tap Send in BRODEC or Lab, or `bromigos mail send`
  auto     sends by itself under the rules you list (follow_ups, known_contacts), at most
           per_day a day; anything else waits as an ask

Asks are read from, and answered on, the lab's session store (owners only, an interactive
sign-in); the lab's broker sends what you answered Send to, only if the mailbox's switch still
allows it. Nothing here shows an address or a word of a mail: ids, counts and a Gmail link.
"""
import re

import bromigos_ghosts as G

MODES = ("drafts", "ask", "auto")
RULES = ("follow_ups", "known_contacts")
MAX_PER_DAY = 200
CONNECTION = re.compile(r"[a-z][a-z0-9-]{0,30}")
ASK_ID = re.compile(r"k[0-9a-f]{16}")
DRAFT_ID = re.compile(r"r-?[0-9]{1,25}|[0-9a-f]{8,32}")
MODE_WORDS = {"drafts": "drafts only: the keeper drafts and never sends",
              "ask": "ask: each send waits for your Send",
              "auto": "auto: sends by itself under your rules; anything else waits for your Send"}


def switch_body(company, connection, mode, rules=(), per_day=None):
    """The receiver's body for one mailbox's send switch, checked here first."""
    if not G._SLUG.fullmatch(company or ""):
        raise G.Bad("name the company by its short name, as `bromigos connect` lists it: --company example-co")
    if connection and connection != "default" and not CONNECTION.fullmatch(connection):
        raise G.Bad("--connection is a Google account's name, as `bromigos connect google --connection` gave it (nick, sales-desk)")
    if mode not in MODES:
        raise G.Bad("the switch is drafts, ask or auto")
    rules = list(dict.fromkeys(rules))
    if mode == "auto":
        if not rules or any(r not in RULES for r in rules):
            raise G.Bad(f"auto sends only under rules you list: --rule {' and/or --rule '.join(RULES)}")
        if per_day is not None and not 1 <= per_day <= MAX_PER_DAY:
            raise G.Bad(f"--per-day takes a number from 1 to {MAX_PER_DAY}")
    elif rules or per_day is not None:
        raise G.Bad("--rule and --per-day go with auto only")
    body = {"company": company, "switch": "send", "mode": mode, "surface": "cli"}
    if connection and connection != "default":
        body["connection"] = connection
    if mode == "auto":
        body["auto"] = rules
        if per_day is not None:
            body["per_day"] = per_day
    return body


def set_switch(store, body):
    try:
        return store.send("POST", "/v1/connect/mail/switch", body)
    except G.NotFound as e:
        b = getattr(e, "body", None) or {}
        err = b.get("error") if isinstance(b, dict) else None
        if isinstance(err, dict) and err.get("code") in ("unknown_company", "unknown_connection"):
            raise
        raise G.NotFound("your lab's receiver doesn't take the mail switch yet (it is older than this bromigos).")


def row_of(connection):
    """The company's connections row that reports this mailbox."""
    return "mail" if not connection or connection == "default" else f"mail.{connection}"


def asks(store, company):
    """The asks of the last 14 days, newest first, as the store answers them."""
    try:
        return store.get(f"/v1/t/{G.q(company)}/mail/asks", cached=False)
    except G.NotFound:
        raise G.NotFound(f"no company {company} that you own, or your lab's store keeps no mail asks yet.")


def answer(store, company, ref, choice):
    """Send (or Not now) one ask, by its ask id or its draft's id."""
    if choice not in ("send", "not_now"):
        raise G.Bad("the answer is send or not now")
    if ASK_ID.fullmatch(ref or ""):
        which = {"ask_id": ref}
    elif DRAFT_ID.fullmatch(ref or ""):
        which = {"draft": ref}
    else:
        raise G.Bad("name the draft by its id (r-…) or the ask's (k…), as `bromigos mail sends` lists them")
    try:
        return store.send("POST", f"/v1/t/{G.q(company)}/mail/send", dict(which, choice=choice))
    except G.Denied as e:
        if e.status == 403 and e.reason == "scope_missing":
            raise G.Denied("your sign-in can't send yet. Run `bromigos login` again: it asks for ghosts:answer.")
        if e.status == 403:
            raise G.Denied("only an owner of the company sends what the mail keeper drafted.")
        raise


def render_asks(doc, company):
    rows = [a for a in doc.get("asks") or [] if isinstance(a, dict)]
    waiting = [a for a in rows if a.get("can_send")]
    out = [f"{company}: {len(waiting)} send{'s' if len(waiting) != 1 else ''} waiting for you" if waiting else f"{company}: nothing waits for your Send."]
    for a in rows:
        kind = "follow-up" if a.get("kind") == "follow_up" else "reply"
        n = a.get("recipients")
        who = f"{n} recipient{'s' if n != 1 else ''}" if isinstance(n, int) else "recipients unknown"
        if a.get("sent"):
            state = "sent"
        elif a.get("answer"):
            ans = a["answer"]
            state = f"{'Send' if ans.get('choice') == 'send' else 'Not now'}: {G.clean(ans.get('result'), 20)}"
            if ans.get("result") == "refused" and ans.get("why"):
                state += f" ({G.clean(ans.get('why'), 120)})"
        else:
            state = "waiting"
        out.append(G.cut(f"  {G.clean(a.get('draft'), 30):<16} {kind:<9} {who:<14} {G.clean(a.get('account'), 31):<10} {state}", G.WIDTH))
        if a.get("can_send"):
            out.append(f"    read it in Gmail: {G.clean(a.get('link'), 120)}")
            if a.get("why"):
                out.append(f"    why asked: {G.clean(a.get('why'), 160)}")
    if waiting:
        out += G.wrap(f"Send one: bromigos mail send DRAFT --company {company}; keep it as a draft: add --not-now.", "")
    return "\n".join(out)
