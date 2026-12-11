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


# `bromigos mail triage`: what the keeper did in each mailbox, and what needs you, from the store's
# own view of the mailbox page (GET /v1/t/{t}/mail, owners only; the engine's docs/sessions.md,
# "The mailbox"). Ids, codes, counts and links only: the store never holds an address, a subject
# or a body, so nothing here can print one.
MADE_OPS = ("label_create", "filter_create", "label_add")
OP_WORDS = {"label_create": "made a label", "filter_create": "made a filter", "label_add": "labelled",
            "label_remove": "took a label off", "label_delete": "took a label back", "filter_delete": "took a filter back",
            "archive": "archived", "unarchive": "put back in the inbox", "mark_read": "marked read", "mark_unread": "marked unread",
            "star": "starred", "unstar": "unstarred", "draft_create": "drafted a reply", "draft_delete": "deleted a draft",
            "trash": "moved to Trash", "untrash": "took out of Trash"}


def view(store, company):
    """The mailbox page's view (owners only)."""
    try:
        return store.get(f"/v1/t/{G.q(company)}/mail", cached=False)
    except G.NotFound:
        raise G.NotFound(f"no company {company} that you own, or your lab's store is older than this command "
                         "(it has no mailbox view yet; the lab takes it with its next store update).")
    except G.Denied as e:
        if e.status == 403:
            raise G.Denied("the mailbox is the owners': only an owner of the company sees what the mail keeper did.")
        raise


def triage_items(doc):
    """Every line of the triage, in priority order: (rank, group, item). 0 needs you (sends, then
    filter proposals), 1 labels and filters made for you, 2 the other acts, 3 each mailbox's
    last pass. Within a group, newest first, as the store answers."""
    items = []
    for a in doc.get("asks") or []:
        if isinstance(a, dict) and a.get("can_send"):
            items.append((0, "needs you", {**a, "kind": "send", "ask_kind": a.get("kind")}))
    for p in doc.get("proposals") or []:
        if isinstance(p, dict) and p.get("can_decide"):
            items.append((0, "needs you", {**p, "kind": "proposal"}))
    for a in doc.get("acts") or []:
        if isinstance(a, dict):
            items.append((1 if a.get("op") in MADE_OPS else 2, "done for you" if a.get("op") in MADE_OPS else "other", {**a, "kind": "act"}))
    for b in doc.get("mailboxes") or []:
        if isinstance(b, dict):
            items.append((3, "mailbox", {**b, "kind": "mailbox"}))
    return sorted(items, key=lambda t: t[0])


def _act_line(a):
    did = OP_WORDS.get(a.get("op"), G.clean(a.get("op"), 30))
    if a.get("dry_run"):
        did = f"would have: {did} (dry run)"
    if a.get("undo") == "done":
        undo = "undone"
    elif a.get("undo"):
        undo = f"undo {G.clean(a.get('undo'), 20)}"
    elif a.get("can_undo"):
        undo = "can be undone"
    else:
        undo = ""
    head = f"  {G.clean(a.get('act_id'), 20):<18} {G.clean(a.get('account'), 31):<10} {did}"
    return G.cut(head + (f"  [{undo}]" if undo else ""), G.WIDTH), a.get("why")


def render_triage(doc, company):
    items = triage_items(doc)
    needs = [i for r, _g, i in items if r == 0]
    made = [i for r, _g, i in items if r == 1]
    other = [i for r, _g, i in items if r == 2]
    boxes = [i for r, _g, i in items if r == 3]
    if not boxes and not made and not other and not needs:
        return (f"{company}: the mail keeper hasn't worked a mailbox yet. Connect one with "
                f"`bromigos connect google --company {company} --mail`, then the lab switches the keeper on.")
    out = [f"{company}: {len(needs)} thing{'s' if len(needs) != 1 else ''} need{'s' if len(needs) == 1 else ''} you" if needs
           else f"{company}: nothing needs you."]
    if needs:
        out.append("Needs you")
        for i in needs:
            if i["kind"] == "send":
                what = "a follow-up to send" if i.get("ask_kind") == "follow_up" else "a reply to send"
                out.append(G.cut(f"  {G.clean(i.get('draft'), 30):<18} {G.clean(i.get('account'), 31):<10} {what}", G.WIDTH))
                out.append(f"    send it: bromigos mail send {G.clean(i.get('draft'), 30)} --company {company}")
                if i.get("link"):
                    out.append(f"    read it in Gmail: {G.clean(i.get('link'), 120)}")
            else:
                label = G.clean(i.get("label"), 60)
                archive = ", and archive" if i.get("archive") else ""
                n = i.get("cases")
                cases = f" ({n} case{'s' if n != 1 else ''})" if isinstance(n, int) else ""
                out.append(G.cut(f"  {G.clean(i.get('proposal_id'), 20):<18} {G.clean(i.get('account'), 31):<10} make this a filter?", G.WIDTH))
                out.append(f"    label {label}{archive}{cases}")
                if i.get("why"):
                    out.append(f"    why: {G.clean(i.get('why'), 160)}")
        if any(i["kind"] == "proposal" for i in needs):
            out.append("  Answer a filter in BRODEC or Lab (the mailbox page).")
    if made:
        out.append("Done for you: labels and filters")
        for a in made:
            line, why = _act_line(a)
            out.append(line)
            if why:
                out.append(f"    why: {G.clean(why, 160)}")
    if other:
        out.append("Done for you: the rest")
        for a in other:
            line, why = _act_line(a)
            out.append(line)
            if why:
                out.append(f"    why: {G.clean(why, 160)}")
    if boxes:
        out.append("Mailboxes")
        for b in boxes:
            nums = ", ".join(f"{b.get(k)} {w}" for k, w in (("seen", "seen"), ("acted", "acted on"), ("would", "would act on"),
                                                              ("needs_you", "need you")) if isinstance(b.get(k), int))
            dry = " (dry run: nothing changed in Gmail)" if b.get("dry_run") else ""
            out.append(G.cut(f"  {G.clean(b.get('account'), 31):<10} last pass {G.clean(b.get('at'), 30)}", G.WIDTH))
            out.append(f"    {nums or 'no counts'}")
            if dry:
                out.append(f"    {dry.strip()}")
    n = doc.get("corrected_7d")
    if isinstance(n, int) and n:
        out.append(f"You corrected the keeper {n} time{'s' if n != 1 else ''} in Gmail this week; it keeps to that.")
    if any(a.get("can_undo") for a in made + other):
        out += G.wrap("Undo an act on the mailbox page in BRODEC or Lab.", "")
    return "\n".join(out)
