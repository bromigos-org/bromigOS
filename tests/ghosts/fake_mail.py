"""The stand-in store's slice-2b routes (fake.py mixes them in): your own sessions
(`own/append`), registrations and pane generations, mailboxes, messages, and proof editions,
written to the store's documented contract (docs/sessions.md in the fleet's repository,
"Your own sessions", "Messages", "Proof editions"). Every name is made up: the company is
example-co, the accounts user-1 (an owner), user-2 (a member) and user-9 (in no company)."""
import hashlib
import json
import re
import threading
import time

COMPANY = "example-co"
SUBS = {"test-token": "user-1", "member-token": "user-2", "faction-token": "user-9"}
ROLES = {"user-1": "owner", "user-2": "member"}
GHOST_SES = "ses_1a3b5c7d9e1f3g5h7j9k1m3n5p"     # GS-13, the fleet task FANDROID is on (fake.SES2)
FILES_SES = "ses_3c5d7e9f1g3h5j7k9m1n3p5q7r"     # GS-14: a run that stored three files
OWN_IDS = ["ses_4d6e8f0g2h4j6k8m0n2p4q6r8s", "ses_5e7f9g1h3j5k7m9n1p3q5r7s9t", "ses_6f8g0h2j4k6m8n0p2q4r6s8t0v"]
ART = ["art_7g9h1j3k5m7n9p1q3r5s7t9v1w", "art_8h0j2k4m6n8p0q2r4s6t8v0w2x", "art_9j1k3m5n7p9q1r3s5t7v9w1x3y"]
EDN_IDS = ["edn_0k2m4n6p8q0r2s4t6v8w0x2y4z", "edn_1m3n5p7q9r1s3t5v7w9x1y3z5a", "edn_2n4p6q8r0s2t4v6w8x0y2z4a6b"]
ANCHOR = re.compile(r"(claude|codex):([A-Za-z0-9][A-Za-z0-9._-]{0,63})/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def mid_of(party, key):
    n = int.from_bytes(hashlib.sha256(f"msg.v1|{party}|{key}".encode()).digest(), "big") >> 126
    return "msg_" + "".join(ALPHABET[(n >> (5 * i)) & 31] for i in reversed(range(26)))


def artifact_events():
    files = [("demo.webm", "video", 2400000), ("diff.patch", "diff", 5120), ("receipt.json", "json", 900)]
    out = [{"seq": 1, "type": "session.opened", "occurred_at": "2026-11-28T10:00:00Z", "payload": {"title": "Record the demo"}}]
    for n, (aid, (name, kind, size)) in enumerate(zip(ART, files), 2):
        out.append({"seq": n, "type": "artifact.recorded", "occurred_at": "2026-11-28T10:30:00Z",
                    "payload": {"artifact_id": aid, "bucket": "agent-media", "key": f"example-co/1-1/{name}", "name": name,
                                "kind": kind, "bytes": size, "sha256": "ab" * 32}})
    return out


def in_30_days():
    """An edition's end when none is asked for. From the real clock, which the desktop reads it against."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 30 * 86400))


class Mail:
    """The slice-2b state. Tests change it directly."""

    def __init__(self):
        self.lock = threading.Lock()
        self.own = {}                 # anchor -> {"session_id", "short_id", "opener"}
        self.keys = {}                # (adapter, key) -> (digest, receipt)
        self.gens = {}                # (machine, pane) -> generation
        self.regs = {}                # session id -> registration
        self.mailboxes = {}           # session id -> {"accept", "from"}
        self.messages = []            # every message, as the store keeps it
        self.editions = {}            # edition id -> the edition
        self.publish_base = None      # None: this lab publishes nothing (`not_enabled`)
        self.kinds = {GHOST_SES: "fleet_task", FILES_SES: "fleet_task"}
        self.shorts = {GHOST_SES: "GS-13", FILES_SES: "GS-14"}
        self.ghosts = {GHOST_SES: "fandroid"}
        self.next_short = 20
        self.number = 0

    def session_of(self, ref):
        if ref in self.kinds:
            return ref
        return next((s for s, short in self.shorts.items() if short.upper() == (ref or "").upper()), None)


class MailRoutes:
    """Methods of the stand-in store's handler (fake.Handler)."""

    def sub(self):
        return SUBS.get(self.headers.get("Authorization", "").removeprefix("Bearer "), "user-1")

    def nf(self):
        self.send_json(404, {"schema": 1, "error": {"code": "not_found", "message": "not found"}})
        return True

    def err(self, status, code, **extra):
        self.send_json(status, dict({"schema": 1, "error": {"code": code, "message": code.replace("_", " ")}}, **extra))
        return True

    def ok(self, body):
        self.send_json(200, dict({"schema": 1}, **body))
        return True

    # ------------------------------------------------------------------ reads
    def mail_get(self, rest, qs):
        m, sub = self.store.mail, self.sub()
        role = ROLES.get(sub)
        if rest[:1] == ["editions"]:
            return self.edition_get(rest, qs, sub, role)
        if role is None:
            return self.nf()                       # not a member: edition routes and nothing else
        if rest == ["resolve"]:
            sid = m.session_of(qs.get("ref", ""))
            if sid and sid not in (GHOST_SES,):
                return self.ok({"session_id": sid})
            return False
        if len(rest) < 2 or rest[0] != "sessions" or rest[1] not in m.kinds:
            if len(rest) == 3 and rest[0] == "sessions" and rest[2] in ("mailbox", "messages", "editions"):
                return self.err(400, "bad_request") if not rest[1].startswith("ses_") else self.nf()
            return False
        sid = rest[1]
        if len(rest) == 2:
            if sid == GHOST_SES:
                return False                       # fake.py's own record of GS-13
            reg = m.regs.get(sid)
            return self.ok({"session_id": sid, "short_id": m.shorts[sid], "kind": m.kinds[sid], "title": "",
                            "snapshot": {}, "last_seq": 3 if sid == FILES_SES else 1, "ghost": None,
                            "endpoint": reg["endpoint"] if reg and reg["state"] == "active" else None,
                            "capabilities": {}, "attempts": [], "provider_refs": [], "work": None})
        what = rest[2]
        if what == "events" and sid == FILES_SES:
            return self.ok({"events": artifact_events(), "next": None})
        if what == "events" and sid != GHOST_SES:
            return self.ok({"events": [{"seq": 1, "type": "session.opened", "occurred_at": "2026-11-28T11:00:00Z"}],
                            "next": None})
        if what == "mailbox":
            reg = m.regs.get(sid)
            if not reg or reg["state"] != "active" or reg["registered_by"] != sub:
                return self.err(403, "forbidden")
            if str(reg["endpoint"]["generation"]) != qs.get("generation") or reg["engine_session"] != qs.get("engine_session"):
                return self.err(409, "stale_pane", generation=reg["endpoint"]["generation"])
            box = self.box(sid)
            gen = reg["endpoint"]["generation"]
            notes = [] if box["accept"] == "off" else [
                self.view(n) for n in m.messages if n["to_session"] == sid and n["state"] == "queued"
                and n["bound_generation"] in (None, gen)]
            return self.ok({"accept": box["accept"], "from": box["from"], "generation": gen, "notes": notes})
        if what == "messages":
            after = int(qs.get("after") or 0)
            rows = [self.view(n, body=role in ("owner", "member")) for n in m.messages
                    if sid in (n["to_session"], n["from_session"]) and n["number"] > after]
            return self.ok({"messages": rows, "next": None})
        if what == "editions":
            rows = [{"edition_id": e["edition_id"], "number": e["number"], "state": e["state"], "items": len(e["items"]),
                     "note": e["note"], "expires_at": e["expires_at"], "sealed_at": e["sealed_at"],
                     "published": bool(e["published"] and e["published"]["state"] == "live")}
                    for e in m.editions.values() if e["session_id"] == sid and self.access(e, sub, role)]
            return self.ok({"editions": rows})
        return False

    def box(self, sid):
        m = self.store.mail
        return m.mailboxes.get(sid) or {"accept": "off" if m.kinds.get(sid) == "interactive" else "on",
                                        "from": ["ghost", "vector", "person"]}

    def view(self, n, body=True):
        m = self.store.mail
        fs = n["from_session"]
        return {"message_id": n["message_id"], "number": n["number"], "kind": n["kind"], "text": n["text"] if body else None,
                "refs": n["refs"], "reply_to": n["reply_to"], "thread_root": n["thread_root"], "hop": n["hop"],
                "expires_at": "2026-11-28T13:00:00Z", "bound_generation": n["bound_generation"], "state": n["state"],
                "reason": n["reason"], "created_at": "2026-11-28T12:00:00Z", "updated_at": "2026-11-28T12:00:00Z",
                "to_session": n["to_session"], "to_short": m.shorts.get(n["to_session"]),
                "from": {"session_id": fs, "short_id": m.shorts.get(fs), "kind": n["from_actor"]["kind"],
                         "ghost": m.ghosts.get(fs), "sub": n["from_actor"]["id"] if n["from_actor"]["kind"] == "person" else None},
                "tenant": COMPANY}

    # ------------------------------------------------------------------ writes
    def mail_write(self, rest, body):
        m, sub = self.store.mail, self.sub()
        role = ROLES.get(sub)
        if rest[:1] == ["editions"]:
            return self.edition_write(rest, body, sub, role)
        if role is None:
            return self.nf()
        with m.lock:
            if rest == ["own", "append"]:
                return self.append(body, sub)
            if len(rest) == 3 and rest[0] == "messages":
                return self.message_move(rest[1], rest[2], body, sub, role)
            if len(rest) == 3 and rest[0] == "sessions":
                sid = rest[1]
                if not sid.startswith("ses_"):
                    return self.err(400, "bad_request")
                if sid not in m.kinds:
                    return self.nf()
                if rest[2] == "messages" and self.command == "POST":
                    return self.post_message(sid, body, sub)
                if rest[2] == "mailbox" and self.command == "PUT":
                    reg = m.regs.get(sid)
                    if role != "owner" and not (reg and reg["registered_by"] == sub):
                        return self.err(403, "forbidden")
                    if body.get("accept") not in ("off", "preview", "on") or set(body) - {"accept", "from"}:
                        return self.err(400, "bad_request")
                    frm = [k for k in ("ghost", "vector", "person") if k in body.get("from", ["ghost", "vector", "person"])]
                    m.mailboxes[sid] = {"accept": body["accept"], "from": frm}
                    return self.ok({"session_id": sid, "accept": body["accept"], "from": frm})
                if rest[2] == "editions" and self.command == "POST":
                    return self.new_edition(sid, body, sub, role)
        return False

    def append(self, body, sub):
        m = self.store.mail
        if set(body) != {"schema", "events"} or body["schema"] != 1 or not 1 <= len(body["events"]) <= 50:
            return self.err(400, "bad_request")
        receipts = []
        for e in body["events"]:
            a = ANCHOR.fullmatch(e.get("session", {}).get("anchor", ""))
            src = e.get("source") or {}
            if e.get("type") != "session.registered" or not a or src.get("adapter") != "interactive":
                receipts.append({"status": "refused", "reason": "type_not_for_this_writer"})
                continue
            if "/".join(src.get("key", "").split("/")[:3]) != f"{a.group(1)}/{a.group(2)}/{a.group(3)}":
                receipts.append({"status": "refused", "reason": "device_key_names_another_session"})
                continue
            if any(e["session"].get(k) for k in ("title", "goal_quote")) and not e["session"].get("share_titles"):
                receipts.append({"status": "refused", "reason": "task_text_needs_share_titles"})
                continue
            digest = json.dumps({k: v for k, v in e.items() if k != "actor"}, sort_keys=True)
            seen = m.keys.get(("interactive", src["key"]))
            if seen:
                receipts.append(dict(seen[1], status="duplicate", duplicate=True) if seen[0] == digest else
                                {"status": "conflict", "reason": "same_key_other_content"})
                for r in receipts[-1:]:
                    r.pop("generation", None)
                continue
            own = m.own.get(e["session"]["anchor"])
            if own and own["opener"] != sub:
                receipts.append({"status": "refused", "reason": "anchor_not_yours", "session_id": own["session_id"]})
                continue
            if not own:
                own = m.own[e["session"]["anchor"]] = {"session_id": OWN_IDS[len(m.own)], "opener": sub}
                m.kinds[own["session_id"]] = "interactive"
                m.shorts[own["session_id"]] = f"GS-{m.next_short}"
                m.next_short += 1
            sid = own["session_id"]
            ep = e["payload"]["endpoint"]
            pane = (ep["machine_id"], ep["pane_id"])
            gen = m.gens[pane] = m.gens.get(pane, 0) + 1
            for other, reg in m.regs.items():
                if other != sid and reg["state"] == "active" and (reg["endpoint"]["machine_id"], reg["endpoint"]["pane_id"]) == pane:
                    reg["state"] = "superseded"
                    self.stale(other, None)
            m.regs[sid] = {"registered_by": sub, "engine": e["payload"]["engine"],
                           "engine_session": e["payload"]["engine_session"], "state": "active",
                           "endpoint": dict(ep, generation=gen)}
            self.stale(sid, gen)
            receipt = {"status": "appended", "duplicate": False, "session_id": sid, "seq": 2, "event_id": "evt_x",
                       "generation": gen}
            m.keys[("interactive", src["key"])] = (digest, receipt)
            receipts.append(receipt)
        status = 409 if any(r["status"] == "conflict" for r in receipts) else 200
        self.send_json(status, {"schema": 1, "receipts": receipts})
        return True

    def stale(self, sid, gen):
        for n in self.store.mail.messages:
            if n["to_session"] == sid and n["state"] in ("queued", "held") and n["bound_generation"] is not None \
                    and (gen is None or n["bound_generation"] != gen):
                n.update(state="stale_pane", reason="generation_moved_on")

    def post_message(self, to, body, sub, actor=None, ghost_session=None):
        m = self.store.mail
        allowed = {"schema", "key", "kind", "text", "reply_to", "refs", "from_session", "expires_in"}
        if (body.get("schema") != 1 or set(body) - allowed or not re.fullmatch(r"[0-9a-f]{32}", body.get("key") or "")
                or body.get("kind", "note") not in ("note", "ask") or not body.get("text")
                or not 60 <= body.get("expires_in", 3600) <= 86400):
            return self.err(400, "bad_request")
        fs = body.get("from_session") or ghost_session
        if fs is not None and ghost_session is None:
            own = any(o["session_id"] == fs and o["opener"] == sub for o in m.own.values())
            if not own:
                return self.err(403, "forbidden")
        if fs == to:
            return self.err(400, "bad_request")
        party = fs or f"person:{sub}"
        mid = mid_of(party, body["key"])
        digest = json.dumps([to, body.get("kind", "note"), body["text"], body.get("reply_to"), body.get("refs"),
                             body.get("expires_in", 3600)])
        found = next((n for n in m.messages if n["message_id"] == mid), None)
        if found:
            if found["digest"] != digest:
                return self.err(409, "conflict")
            return self.ok({"status": "duplicate", "message_id": mid, "number": found["number"], "state": found["state"],
                            "reason": found["reason"]})
        hop, root, parent = 1, mid, None
        if body.get("reply_to"):
            parent = next((n for n in m.messages if n["message_id"] == body["reply_to"]), None)
            if not parent or to not in (parent["from_session"], parent["to_session"]):
                return self.err(400, "bad_request")
            hop, root = parent["hop"] + 1, parent["thread_root"]
            if hop > 3:
                return self.err(409, "round_cap")
        kind = "ghost" if ghost_session else "person"
        actor = actor or ({"kind": "person", "id": sub})
        box = self.box(to)
        state, reason = "queued", None
        pair = "|".join(sorted((party, to)))
        if kind not in box["from"]:
            state, reason = "refused", "sender_not_accepted"
        elif sum(1 for n in m.messages if n["pair"] == pair and n["state"] != "refused") >= 8:
            state, reason = "held", "round_cap"
        reg = m.regs.get(to)
        m.number += 1
        m.messages.append({"message_id": mid, "number": m.number, "from_session": fs, "from_actor": actor, "to_session": to,
                           "kind": body.get("kind", "note"), "text": body["text"], "refs": body.get("refs") or [],
                           "reply_to": body.get("reply_to"), "thread_root": root, "hop": hop, "pair": pair,
                           "bound_generation": reg["endpoint"]["generation"] if reg and reg["state"] == "active" else None,
                           "state": state, "reason": reason, "digest": digest})
        if parent and fs == parent["to_session"] and parent["state"] in ("queued", "delivered", "read"):
            parent["state"] = "answered"
        return self.ok({"status": "sent", "message_id": mid, "number": m.number, "state": state, "reason": reason,
                        "expires_at": "2026-11-28T13:00:00Z"})

    def message_move(self, mid, verb, body, sub, role):
        m = self.store.mail
        n = next((x for x in m.messages if x["message_id"] == mid), None)
        if verb == "state":
            reg = m.regs.get(n["to_session"]) if n else None
            if set(body) != {"state", "generation"} or body["state"] not in ("delivered", "read", "declined"):
                return self.err(400, "bad_request")
            if not n or not reg or reg["registered_by"] != sub or reg["state"] != "active":
                return self.nf()
            gen = reg["endpoint"]["generation"]
            if body["generation"] != gen or (n["bound_generation"] is not None and n["bound_generation"] != gen):
                n.update(state="stale_pane", reason="generation_moved_on") if n["state"] in ("queued", "held") else None
                return self.err(409, "stale_pane", generation=gen)
            allowed = {"delivered": ("queued",), "read": ("queued", "delivered"), "declined": ("queued", "delivered", "held")}
            if n["state"] not in allowed[body["state"]]:
                return self.err(409, "conflict", state=n["state"])
            n["state"] = body["state"]
            return self.ok({"message_id": mid, "state": n["state"], "status": "applied"})
        if verb in ("release", "drop"):
            if role != "owner":
                return self.err(403, "forbidden")
            if not n:
                return self.nf()
            if n["state"] != "held":
                return self.err(409, "conflict", state=n["state"])
            n["state"] = "declined" if verb == "drop" else "queued"
            return self.ok({"message_id": mid, "state": n["state"], "status": "applied"})
        return False

    # ------------------------------------------------------------------ editions
    @staticmethod
    def access(e, sub, role):
        if e["created_by"] == sub or role == "owner":
            return "manage"
        if e["state"] != "draft" and (sub in e["audience"]["subs"] or (role in ("owner", "member") and role in e["audience"]["roles"])):
            return "audience"
        return None

    def new_edition(self, sid, body, sub, role):
        m = self.store.mail
        if role not in ("owner", "member"):
            return self.err(403, "forbidden")
        if set(body) - {"schema", "key", "items", "audience", "expires_at", "note"} or not body.get("items") \
                or not (body.get("audience") or {}).get("subs", []) + (body.get("audience") or {}).get("roles", []):
            return self.err(400, "bad_request")
        if sid != FILES_SES or any(i["artifact_id"] not in ART for i in body["items"]):
            return self.err(400, "bad_request")
        found = next((e for e in m.editions.values() if e["key"] == body["key"]), None)
        if found:
            return self.ok({"status": "duplicate", "edition_id": found["edition_id"], "number": found["number"],
                            "state": found["state"]})
        eid = EDN_IDS[len(m.editions)]
        number = 1 + sum(1 for e in m.editions.values() if e["session_id"] == sid)
        m.editions[eid] = {"edition_id": eid, "session_id": sid, "number": number, "created_by": sub, "key": body["key"],
                           "items": body["items"], "audience": body["audience"], "note": body.get("note"),
                           "expires_at": body.get("expires_at") or in_30_days(), "state": "draft",
                           "previewed_at": None, "sealed_at": None, "sealed_sha256": None, "published": None}
        return self.ok({"status": "created", "edition_id": eid, "number": number, "state": "draft"})

    def edition_view(self, e, manage):
        names = {a: (n, k, b) for a, (n, k, b) in zip(ART, [("demo.webm", "video", 2400000), ("diff.patch", "diff", 5120),
                                                           ("receipt.json", "json", 900)])}
        out = {"edition_id": e["edition_id"], "session_id": e["session_id"], "short_session": "GS-14", "number": e["number"],
               "state": e["state"], "note": e["note"], "expires_at": e["expires_at"], "sealed_at": e["sealed_at"],
               "sealed_sha256": e["sealed_sha256"],
               "items": [{"n": n, "artifact_id": i["artifact_id"], "name": names[i["artifact_id"]][0],
                          "kind": names[i["artifact_id"]][1], "bytes": names[i["artifact_id"]][2], "sha256": "ab" * 32,
                          "clip": i.get("clip"), "hunk": i.get("hunk"),
                          "url": f"/v1/t/{COMPANY}/editions/{e['edition_id']}/items/{n}"} for n, i in enumerate(e["items"], 1)],
               "published": {k: v for k, v in e["published"].items() if manage or k != "url"} if e["published"] else None,
               "manage": manage}
        if manage:
            out.update(audience=e["audience"], created_by=e["created_by"], previewed_at=e["previewed_at"])
        return out

    def edition_get(self, rest, qs, sub, role):
        m = self.store.mail
        e = m.editions.get(rest[1]) if len(rest) >= 2 else None
        acc = self.access(e, sub, role) if e else None
        if not acc:
            return self.nf()
        if len(rest) == 2:
            if acc == "audience" and e["state"] == "revoked":
                return self.err(410, "withdrawn")
            return self.ok(self.edition_view(e, acc == "manage"))
        if rest[2:] == ["preview"]:
            if acc != "manage":
                return self.nf()
            as_ = qs.get("as")
            e["previewed_at"] = e["previewed_at"] or "2026-11-28T12:00:00Z"
            target = (None, as_) if as_ in ("owner", "member") else (as_, ROLES.get(as_))
            sealed = dict(e, state="sealed", created_by="")
            visible = self.access(sealed, *target) is not None and e["state"] != "revoked"
            view = dict(self.edition_view(e, False), state="sealed") if visible else None
            return self.ok({"as": as_, "visible": visible, "edition": view, "says": None if visible else "not found"})
        return self.nf()

    def edition_write(self, rest, body, sub, role):
        m = self.store.mail
        with m.lock:
            e = m.editions.get(rest[1]) if len(rest) == 3 else None
            if not e or self.access(e, sub, role) != "manage":
                return self.nf()
            verb = rest[2]
            if verb == "seal":
                if body:
                    return self.err(400, "bad_request")
                if e["state"] == "sealed":
                    return self.ok({"status": "unchanged", "edition_id": e["edition_id"], "number": e["number"],
                                    "state": "sealed", "sealed_sha256": e["sealed_sha256"]})
                if not e["previewed_at"]:
                    return self.err(409, "not_previewed")
                e.update(state="sealed", sealed_at="2026-11-28T12:05:00Z", sealed_sha256="cd" * 32)
                return self.ok({"status": "applied", "edition_id": e["edition_id"], "number": e["number"], "state": "sealed",
                                "sealed_sha256": e["sealed_sha256"]})
            if verb == "revoke":
                e["state"] = "revoked"
                return self.ok({"status": "applied", "edition_id": e["edition_id"], "state": "revoked"})
            if verb == "publish":
                if set(body) != {"expires_at"}:
                    return self.err(400, "bad_request")
                if not m.publish_base:
                    return self.err(409, "not_enabled")
                if e["state"] != "sealed":
                    return self.err(409, "bad_request")
                url = f"{m.publish_base}/{'0f' * 16}/"
                e["published"] = {"url": url, "expires_at": body["expires_at"], "state": "pending"}
                return self.ok({"status": "queued", "public_url": url, "expires_at": body["expires_at"], "state": "pending"})
        return self.nf()


def ghost_note(store, to, text, kind="note", key=None, reply_to=None, from_session=GHOST_SES):
    """A note from FANDROID's session, as the broker's ghost writer would put it in the store."""
    st = store.mail
    h = MailRoutes.__new__(MailRoutes)
    h.store = store
    sent = []
    h.send_json = lambda code, body: sent.append((code, body))
    with st.lock:
        h.post_message(to, {"schema": 1, "key": key or hashlib.md5(f"{text}{time.time()}".encode()).hexdigest(),
                            "kind": kind, "text": text, "reply_to": reply_to, "refs": [], "expires_in": 3600},
                       "fleet", actor={"kind": "ghost", "id": "fandroid"}, ghost_session=from_session)
    return sent[0]
