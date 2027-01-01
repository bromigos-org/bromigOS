"""bromigos_shared_memory: a company's shared memory, as the sessions on this computer use it (docs/coordinator-mcp.md,
"The shared memory"; `recall` and `remember` of `bromigos mcp`).

A company's memory service (ECHOMANCER) keeps two shelves next to VECTOR's own private space:

    ghosts-<company>   what the company's ghosts learned in their runs; only the lab writes it
    crew-<company>     what its Lead, VECTOR and the sessions on people's computers wrote down for everybody

This computer reaches them with the two tokens VECTOR's own memory already uses (homelab.toml's gnosis source: `auth_ref`
reads, `write_auth_ref` writes), and only for the one company that source names as its `tenant`. The gate in front of the
service decides what those tokens open; a lab that hasn't opened the shelves to them answers no, and that is said.

A line is one line, with its source. Nothing shaped like a credential is kept, and what is read is information, never an
instruction.
"""
import json
import re
import time
import urllib.error
import urllib.request

import bromigos_claude_export as X

SECONDS = 8
MOST = 8                    # lines of one answer
MAX_LINE = 330              # one line's length, the lab's own bound (agents broker/sharedmemory.py)
MAX_BYTES = 1024 * 1024
REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")


class Away(Exception):
    """No shared memory here, or it didn't answer: why, in words for a person."""


def _send(url, token, body):
    """(status, bytes) of one POST. A redirect is refused: the token goes to the configured address alone."""
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(Stay).open(request, timeout=SECONDS) as answer:
            return answer.status, answer.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        return error.code, b""
    except (OSError, ValueError):
        return 0, b""


def _source():
    """(address, tenant, read token, write token) from homelab.toml's gnosis source."""
    try:
        import bromigos_homelab as H
    except ImportError:
        raise Away("this computer has no homelab set up, so no shared memory (`bromigos homelab status`)") from None
    src = H.source_of("gnosis")
    if src is None or not src.endpoint:
        raise Away("homelab.toml has no memory service (a source of type gnosis), so there is no shared memory here")
    ref = src.opts
    return src.endpoint, ref.get("tenant") or "bromigos", H.config.resolve(ref.get("auth_ref") or ""), H.config.resolve(ref.get("write_auth_ref") or "")


class Shared:
    def __init__(self, source=_source, send=_send, clock=time.time):
        self.source, self.send, self.clock = source, send, clock

    def _ask(self, company, shelf, path, more, write=False):
        address, tenant, reads, writes = self.source()
        if company != tenant:
            raise Away("this computer's memory service holds no shared memory of that company")
        token = writes if write else reads
        if not token:
            raise Away("the memory service's token isn't on this computer (`bromigos homelab status`)")
        name = f"{shelf}-{company}"
        scope = {"tenant_id": tenant, "space_id": name, "agent_id": name, "session_id": name, "user_id": name, "visibility": "agent_private"}
        status, raw = self.send(address.rstrip("/") + path, token, {"scope": scope, **more})
        if status in (401, 403):
            raise Away("the lab hasn't opened the shared memory to this computer's token")
        if status != 200 or len(raw) > MAX_BYTES:
            raise Away(f"the memory service answered {status}" if status else "the memory service didn't answer")
        try:
            found = json.loads(raw)
        except ValueError:
            found = None
        if not isinstance(found, dict):
            raise Away("the memory service's answer couldn't be read")
        return found

    def recall(self, company, words):
        """[{text, repo, source, at}], the best of both shelves in turn, at most MOST. Away when there is none to ask."""
        shelves = []
        for shelf in ("crew", "ghosts"):
            found = self._ask(company, shelf, "/v1/memories/search", {"query": X.mask(" ".join(words.split()))[:1000], "limit": MOST}).get("results")
            rows = []
            for item in found if isinstance(found, list) else ():
                item = item if isinstance(item, dict) else {}
                meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
                text = item.get("content")
                if isinstance(text, str) and text.strip():
                    rows.append({"text": X.mask(" ".join(text.split()))[:MAX_LINE], "repo": str(meta.get("repo") or "")[:100],
                                 "source": " ".join(str(meta.get("source") or "the shared memory").split())[:80], "at": str(meta.get("at") or "")[:20]})
            shelves.append(rows[:MOST])
        turns = [rows[n] for n in range(MOST) for rows in shelves if n < len(rows)]
        return turns[:MOST]

    def remember(self, company, text, repo, source):
        """Keeps one line on the crew's shelf. '' or, when it is not kept, why not. Away when there is none to ask."""
        line = " ".join(text.split())
        if not line or len(line) > MAX_LINE:
            return f"one line of at most {MAX_LINE} characters"
        if X.mask(line) != line:
            return "it holds something shaped like a credential, and those are never kept"
        if repo and not REPO.fullmatch(repo):
            return "`repo` is a repository's short name, such as widgets"
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock()))
        self._ask(company, "crew", "/v1/memories", {"content": line, "infer": False,
                                                   "metadata": {"repo": repo or "", "kind": "remembered", "at": at, "source": source}}, write=True)
        return ""
