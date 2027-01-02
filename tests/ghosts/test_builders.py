"""VECTOR's builders (docs/builders.md): the builder host against a stand-in session store, a stand-in of ghost's
control socket on a temporary Unix socket, a stand-in wrapper and `gh`, and a real git with a local bare
repository as GitHub. And VECTOR's MCP tools for them, each answer held to its output schema.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_builders.py
"""
import base64
import hashlib
import json
import os
import pathlib
import re
import signal
import socket
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(HERE))

import bromigos_area as A  # noqa: E402
import bromigos_builders as B  # noqa: E402
import bromigos_ghosts as G  # noqa: E402
import bromigos_mcp as T  # noqa: E402
import fake_seat as F  # noqa: E402
from test_area import _descendant, _guard, _REAL, setUpModule, tearDownModule  # noqa: E402,F401  (the guard on real signals)

try:
    import jsonschema
except ImportError:
    jsonschema = None

OWNER = "owner-sub-1"
SYSTEM = {"by": "lead", "asked_by": None}       # an ask of the system's, on the owner's behalf
GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
# The machine's own git name and email, which sandboxes export, would win over the builders' (git reads these before
# any config): left out, as the machine's git config is.
GIT_WHO = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")


def machine_free(environ):
    return {**{k: v for k, v in environ.items() if k not in GIT_WHO}, **GIT_ENV}

FAKE_GH = r'''
import json, os, sys
log = os.environ["FAKE_GH_LOG"]
with open(log, "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
args = sys.argv[1:]
if args[:2] == ["api", "user"]:
    print(json.dumps({"login": "builder-bot", "id": 42}))
elif args[:2] == ["pr", "create"]:
    if os.environ.get("FAKE_GH_NO_CREATE"):
        sys.exit("gh: Server Error (HTTP 502)")
    print("https://github.com/example-co/widgets/pull/35")
elif args[:2] == ["pr", "view"]:
    with open(os.environ["FAKE_GH_PR"]) as f:
        print(f.read())
elif args[:2] == ["repo", "view"]:
    print("main")
elif args[:2] == ["api", "graphql"]:
    # GitHub's search (https://docs.github.com/en/graphql/reference/queries#search, the fields of PullRequest beside it, and
    # https://cli.github.com/manual/gh_api for --paginate; read 2026-12-26). Recorded that day with the host's own query: 29 pull
    # requests on one page ({"endCursor": "Y3Vyc29yOjI5", "hasNextPage": false}); over 50, pages of 50, each one's nodes given to
    # --jq in turn; labels and comments as {"nodes": [...]}; and for a field GitHub doesn't have, exit 1 and the words below.
    import re
    rest, q, jq = args[2:], {}, None
    paginate = "--paginate" in rest
    rest = [a for a in rest if a != "--paginate"]
    while rest:
        flag, value = rest.pop(0), rest.pop(0)
        if flag == "-f":
            q.update([value.split("=", 1)])
        elif flag == "--jq":
            jq = value
        else:
            sys.exit("unknown flag: " + flag)
    assert jq == ".data.search.nodes[]", jq
    HAS = {"Query": {"search": "Search"}, "Search": {"pageInfo": "PageInfo", "nodes": "SearchResultItem", "issueCount": None}, "SearchResultItem": {},
           "PageInfo": {"hasNextPage": None, "endCursor": None},
           "PullRequest": {**dict.fromkeys(["number", "url", "isDraft", "mergeable", "body", "baseRefName", "headRefName", "headRefOid", "title", "updatedAt"]),
                           "repository": "Repository", "labels": "Labels", "comments": "Comments"},
           "Repository": {"nameWithOwner": None, "defaultBranchRef": "Ref"}, "Ref": {"name": None}, "Labels": {"nodes": "Label"}, "Label": {"name": None},
           "Comments": {"totalCount": None, "nodes": "Comment"}, "Comment": {"body": None}}
    head = re.match(r"query\(\$q: String!, \$endCursor: String\) (?=\{)", q["query"])
    if not head:
        sys.exit("gh: Variable $q is used by anonymous query but not declared")
    words = re.findall(r"\{|\}|\([^()]*\)|\.\.\. on \w+|\w+", q["query"][head.end():])
    asked = {}
    def chosen(kind):
        """The fields asked for in one pair of braces; GitHub refuses one it doesn't have, and an object with none chosen."""
        fields = {}
        assert words.pop(0) == "{"
        while words[0] != "}":
            name = words.pop(0)
            if name.startswith("... on "):
                assert (kind, name[7:]) == ("SearchResultItem", "PullRequest"), (kind, name)
                fields.update(chosen("PullRequest"))
                continue
            if kind == "SearchResultItem":          # a union: https://docs.github.com/en/graphql/reference/unions#searchresultitem
                sys.exit("gh: Selections can't be made directly on unions (see selections on SearchResultItem)")
            if name not in HAS[kind]:
                sys.exit("gh: Field '%s' doesn't exist on type '%s'" % (name, kind))
            if words[0].startswith("("):
                asked[name] = words.pop(0)
            of = HAS[kind][name]
            if of and words[0] != "{":
                sys.exit("gh: Field '%s' must have selections (field '%s' returns %s but has no selections. Did you mean '%s { ... }'?)" % (name, name, of, name))
            fields[name] = chosen(of) if of else None
        words.pop(0)
        return fields
    fields = chosen("Query")["search"]
    assert not words, words
    first = int(re.fullmatch(r"\(type: ISSUE, first: (\d+), after: \$endCursor, query: \$q\)", asked["search"]).group(1))
    assert first <= 100 and all(re.fullmatch(r"\((first|last): (100|[1-9]\d?)\)", asked[k]) for k in ("labels", "comments")), asked
    want = dict(w.split(":", 1) for w in q["q"].split())
    assert set(want) == {"org", "is", "draft", "author", "updated", "sort"} and "is:pr is:open" in q["q"], q["q"]
    assert re.fullmatch(r">=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", want["updated"]) and want["sort"] == "updated-desc", want
    with open(os.environ["FAKE_GH_PR"]) as f:
        one = json.load(f)
    if one["unreadable"] == "graphql":
        sys.exit("gh: Server Error (HTTP 502)")
    every = [{**one, "number": one["number"] + 1000 + n, "headRefOid": "%040x" % n, "mergeable": "MERGEABLE"} for n in range(one["others"])] + [one]
    every = [pr for pr in every if pr["state"] == "OPEN" and not pr["isDraft"] and want["org"] == "example-co" and want["author"] == "builder-bot"]
    def given(fields, of):
        return {k: given(v, of[k]) if isinstance(of[k], dict) else [given(v, x) for x in of[k]] if isinstance(of[k], list) else of[k] for k, v in fields.items()}
    for n in range(0, len(every), first) if paginate and "endCursor" in fields["pageInfo"] and "hasNextPage" in fields["pageInfo"] else [0]:
        for pr in every[n:n + first]:
            print(json.dumps(given(fields["nodes"], {**pr, "headRefName": pr["branch"], "body": pr["text"], "url": "https://github.com/example-co/widgets/pull/%d" % pr["number"],
                                                     "labels": {"nodes": pr["labels"][:int(re.search(r"labels\(first: (\d+)\)", q["query"]).group(1))]}, "comments": {"totalCount": len(pr["comments"]), "nodes": pr["comments"][-int(re.search(r"comments\(last: (\d+)\)", q["query"]).group(1)):]},
                                                     "repository": {"nameWithOwner": "example-co/widgets", "defaultBranchRef": {"name": "main"}}})))
elif args[0] == "api" and args[2:] == ["--jq", ".visibility"]:
    said = os.environ.get("FAKE_GH_VISIBILITY", "private")
    if said == "unreadable":
        sys.exit("gh: Not Found (HTTP 404)")
    print(said)
elif args[0] == "api" and [a for a in args if a.startswith("orgs/example-co/repos?")]:
    if os.environ.get("FAKE_GH_NO_REPOS"):
        sys.exit("gh: Server Error (HTTP 502)")
    for name, there in (("widgets", "public"), ("engine", "private"), ("ledger", "internal")):
        print(json.dumps({"name": name, "visibility": there}))
elif args[0] == "api" and [a for a in args if a.startswith("repos/") and ("/actions/runs" in a or "/comments?" in a)]:
    # rows, as --jq gives them; a page has two, and only --paginate gives more than the first
    path = next(a for a in args if a.startswith("repos/"))
    with open(os.environ["FAKE_GH_PR"]) as f:
        pr = json.load(f)
    if pr.get("unreadable") and pr["unreadable"] in path:
        sys.exit("gh: Resource not accessible by personal access token (HTTP 403)")
    if "/comments?" in path:
        rows = [{"id": n, "body": c["body"], "login": c["login"], "type": c["type"]} for n, c in enumerate(pr["rest"])]
    elif "/jobs?" in path:
        rows = next(r["jobs"] for r in pr["runs"] if "/actions/runs/%d/" % r["id"] in path)
    else:
        rows = [{k: v for k, v in r.items() if k not in ("jobs", "sha")} for r in pr["runs"] if "head_sha=%s&" % r["sha"] in path]
    for row in rows if "--paginate" in args else rows[:2]:
        print(json.dumps(row))
elif args[:3] == ["api", "-X", "POST"] and args[3].endswith("/issues/35/labels"):
    # GitHub's page for this call (https://docs.github.com/en/rest/issues/labels, version 2022-11-28, read
    # 2026-12-22) doesn't say what a label the repository doesn't have becomes. Recorded 2026-12-22 on a
    # repository without `builder-review`: this call answered 200 with the label on the pull request, and
    # GET repos/{owner}/{repo}/labels/builder-review then gave
    #   {"name": "builder-review", "color": "ededed", "default": false, "description": null}
    with open(os.environ["FAKE_GH_PR"]) as f:
        pr = json.load(f)
    with open(os.environ["FAKE_GH_REPO_LABELS"]) as f:
        repo_labels = json.load(f)
    if not os.environ.get("FAKE_GH_DROPS_LABELS"):
        for name in [a[len("labels[]="):] for a in args if a.startswith("labels[]=")]:
            if name not in [x["name"] for x in repo_labels]:
                repo_labels.append({"name": name, "color": "ededed", "default": False, "description": None})
            pr["labels"].append({"name": name})
        with open(os.environ["FAKE_GH_PR"], "w") as f:
            json.dump(pr, f)
        with open(os.environ["FAKE_GH_REPO_LABELS"], "w") as f:
            json.dump(repo_labels, f)
    print("\n".join(x["name"] for x in pr["labels"]))
elif args[:2] == ["pr", "edit"] and "--add-label" in args:
    # gh 2.x looks the name up among the repository's labels first, and never makes one
    name = args[args.index("--add-label") + 1]
    with open(os.environ["FAKE_GH_REPO_LABELS"]) as f:
        if name not in [x["name"] for x in json.load(f)]:
            sys.exit("failed to update 1 pull request: '%s' not found" % name)
'''


LABELLED = ["api", "-X", "POST", "repos/example-co/widgets/issues/35/labels", "-f", "labels[]=builder-review",
            "--jq", ".[].name"]


class PlainArea(A.Area):
    """An area with no walls and no scope, so the host's own work is tested anywhere: the same calls, the same folders,
    the job run as it is. Its ghost's socket is the stand-in ghost's. The walls and limits have tests of their own."""
    refuses = None

    def check(self):
        if self.refuses:
            raise A.NoArea(self.refuses)

    def share(self):
        pass

    def held(self, cgroup):
        raise AssertionError("no scope here")

    def ghost_dir(self, name):
        return os.path.join(self.runtime(), "ghost-shift")

    def inside(self, name, argv, out, keep=(), binds=()):
        A._private(self.tmp(name)), A._private(self.run_dir(name))
        return ["sh", "-c", 'out="$1"; shift; "$@"; echo $? > "$out"', "sh", out, *argv]

    @staticmethod
    def scoped(unit, command):
        return command


class FakeGhost:
    """ghost's control socket, cut to what the host calls: hello, session.start, events.read, steer."""

    def __init__(self, path):
        self.path = path
        self.started = []       # session.start's params
        self.steers = []        # steer's params
        self.events = {}        # session -> [event]
        self.refuse_start = None
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(path)
        self.sock.listen(8)
        self.alive = True
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while self.alive:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                buf = b""
                while b"\n" not in buf:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                req = json.loads(buf.split(b"\n", 1)[0])
                conn.sendall((json.dumps(self.answer(req)) + "\n").encode())

    def answer(self, req):
        m, p = req["method"], req.get("params") or {}
        ok = lambda result: {"id": req["id"], "ok": True, "result": result}  # noqa: E731
        if m == "hello":
            return ok({"protocol": "ghost-shift.control/1", "methods": ["session.start"]})
        if m == "session.start":
            if self.refuse_start:
                return {"id": req["id"], "ok": False, "error": {"code": "unavailable", "message": self.refuse_start}}
            self.started.append(p)
            sid = f"ses_ghost{len(self.started)}"
            self.events[sid] = [{"seq": 1, "type": "session.started", "data": {}},
                                {"seq": 2, "type": "state.changed", "data": {"state": "working"}}]
            return ok({"session": sid, "job": p.get("job"), "mode": p.get("mode")})
        if m == "events.read":
            evs = [e for e in self.events.get(p["session"], []) if e["seq"] > int(p.get("after") or 0)]
            last = max([e["seq"] for e in self.events.get(p["session"], [])] or [0])
            return ok({"events": evs, "last_seq": last, "more": False})
        if m == "sessions.list":
            return ok({"sessions": [{"session": sid, "state": [e["data"]["state"] for e in evs if e["type"] == "state.changed"][-1],
                                     "last_seq": evs[-1]["seq"]} for sid, evs in self.events.items()]})
        if m == "steer":
            self.steers.append(p)
            return ok({"steer": "str_1"})
        return {"id": req["id"], "ok": False, "error": {"code": "bad_request", "message": m}}

    def finish(self, sid):
        evs = self.events[sid]
        evs.append({"seq": evs[-1]["seq"] + 1, "type": "state.changed", "data": {"state": "idle"}})

    def close(self):
        """Stop the thread, then close the socket. The other way round, a thread about to accept() on the closed
        descriptor could serve the next test's ghost, whose socket had been given the same number."""
        if not self.alive:
            return
        self.alive = False
        self.sock.shutdown(socket.SHUT_RDWR)        # wakes accept()
        self.thread.join(10)
        self.sock.close()


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env=machine_free(os.environ)).stdout


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name).resolve()
        # the store, as VECTOR's seat
        self.st = F.StoreState({"seat-token"})
        self.st.seat = True
        self.st.ask_who = {"asked_by": {"sub": OWNER, "name": "The owner"}}
        self.srv, self.url = F.serve(F.StoreHandler, state=self.st)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        # GitHub: a bare repository with one commit on main
        remote = self.root / "remote" / "widgets.git"
        remote.parent.mkdir(parents=True)
        git("init", "-q", "--bare", "-b", "main", str(remote))
        seed = self.root / "seed"
        git("clone", "-q", str(remote), str(seed))
        (seed / "README.md").write_text("widgets\n")
        git("-c", "user.name=t", "-c", "user.email=t@t", "-C", str(seed), "add", "README.md")
        git("-c", "user.name=t", "-c", "user.email=t@t", "-C", str(seed), "commit", "-q", "-m", "first")
        git("-C", str(seed), "push", "-q", "origin", "HEAD:main")
        self.remote = remote
        # the wrapper and gh
        (self.root / "fake_gh.py").write_text(FAKE_GH)
        self.gh_log = self.root / "gh.log"
        self.pr_file = self.root / "pr.json"
        self.set_pr(state="OPEN", author="builder-bot", base="main")
        # the repository's own labels, apart from the pull request's: `builder-review` is not one of them
        self.repo_labels = self.root / "repo-labels.json"
        self.repo_labels.write_text(json.dumps([{"name": "bug", "color": "d73a4a", "default": True, "description": "Something isn't working"}]))
        wrapper = self.root / "as-builders.sh"
        wrapper.write_text(f'#!/bin/sh\nif [ "$1" = gh ]; then shift; exec {sys.executable} {self.root}/fake_gh.py "$@"; fi\nexec "$@"\n')
        wrapper.chmod(0o755)
        self.environ = {**machine_free(os.environ), "FAKE_GH_LOG": str(self.gh_log), "FAKE_GH_PR": str(self.pr_file),
                        "FAKE_GH_REPO_LABELS": str(self.repo_labels),
                        "XDG_STATE_HOME": str(self.root / "state"), "XDG_RUNTIME_DIR": str(self.root / "run"),
                        "XDG_CONFIG_HOME": str(self.root / "config")}
        self.environ.pop("DISPLAY", None)
        self.environ.pop("WAYLAND_DISPLAY", None)
        self.cfg = dict(json.loads(json.dumps(B.DEFAULTS)), root=str(self.root / "builders"), wrapper=str(wrapper), org="example-co",
                        remote=f"file://{self.root}/remote/{{repo}}.git", repos={"engine": "widgets", "lab": "widgets"},
                        companies=["example-co"], owner_sub=OWNER, vault_config="/etc/vault-builders.hcl")
        (self.root / "run" / "ghost-shift").mkdir(parents=True)
        self.ghost = FakeGhost(str(self.root / "run" / "ghost-shift" / "control.sock"))
        self.addCleanup(self.ghost.close)
        # What the host starts: it only stays, the stand-in socket answers. It starts no process of its own: one that ends
        # while a test's clean-up looks at it (`env` was one) is no longer this test's child, and the guard above stops it.
        stand_in = self.root / "ghost.sh"
        stand_in.write_text("#!/bin/sh\necho \"$@\" > \"$0.args\"\n"
                            "printf 'GHOST_MIRROR=%s\\nVAULT_CONFIG_PATH=%s\\n' \"$GHOST_MIRROR\" \"$VAULT_CONFIG_PATH\" > \"$0.env\"\nexec sleep 60\n")
        stand_in.chmod(0o755)
        self.cfg["ghost"] = str(stand_in)
        self.procs = []
        self.addCleanup(self.end_procs)

    def end_procs(self):
        for proc in self.procs:
            B.signal_group(proc.pid, B._proc_start(proc.pid), B.signal.SIGKILL)
            proc.wait(10)

    def popen(self, *a, **kw):
        self.procs.append(subprocess.Popen(*a, **kw))
        return self.procs[-1]

    def set_pr(self, **kw):
        pr = {"number": 35, "state": kw.get("state", "OPEN"), "isDraft": kw.get("draft", False), "author": {"login": kw.get("author")},
              "baseRefName": kw.get("base", "main"), "headRefName": "builder/exa-7", "labels": [{"name": n} for n in kw.get("labels", [])],
              "url": "https://github.com/example-co/widgets/pull/35", "headRefOid": kw.get("head", "a" * 40),
              "mergeable": kw.get("mergeable", "MERGEABLE"), "runs": kw.get("runs", []), "unreadable": kw.get("unreadable", ""),
              # GraphQL gives an App's login without its "[bot]": an account of that name looks the same
              "comments": [{"body": c["body"], "author": {"login": c["login"].removesuffix("[bot]")}} for c in kw.get("comments", [])],
              "rest": kw.get("comments", []), "branch": kw.get("branch", "builder/exa-7"), "text": kw.get("text", ""), "others": kw.get("others", 0)}
        self.pr_file.write_text(json.dumps(pr))

    def store(self):
        s = G.Store(self.url, token=lambda: "seat-token", refresh=lambda used=None: None, cache=G.Cache(self.root / "c", self.url))
        s.offline_ok = False
        return s

    def host(self, **kw):
        area = PlainArea(self.cfg["root"], self.environ)
        state = str(self.root / "state")
        shell = B.ShellRunner(area, os.path.join(state, B.LOG_DIR), state, popen=self.popen, cgroup_of=lambda pid: None)
        return B.Host(self.cfg, self.store(), environ=self.environ, host_name="workstation", **{"area": area, "shell": shell, **kw})

    def tools(self):
        return T.Tools(lambda: (self.store(), {"url": self.url}), environ={"XDG_STATE_HOME": str(self.root / "state")})

    def call(self, name, args):
        failed, answer = self.tools().call(name, args)
        json.dumps(answer)
        if jsonschema and not failed:
            jsonschema.validate(answer, T.OUTPUTS[name])
        self.assertTrue(T.summary(name, failed, answer))
        return failed, answer

    def gh_calls(self):
        if not self.gh_log.exists():
            return []
        return [json.loads(x) for x in self.gh_log.read_text().splitlines()]


class Guards(unittest.TestCase):
    def test_a_founders_card_is_never_a_builders(self):
        self.assertIn("needs-owner", B.reserved({"card_labels": ["repo:agents", "needs-owner"]}))
        self.assertIn("legal", B.reserved({"card_title": "Sign the legal terms with the bank"}))
        self.assertIn("money", B.reserved({"text": "move the money to the new account"}))
        self.assertIsNone(B.reserved({"card_title": "Let the lab queue drive brodec", "card_labels": ["repo:homelab", "lab"]}))

    def test_cards_slugs_and_repositories(self):
        self.assertEqual(B.card_slug("BROMI-123"), "bromi-123")
        self.assertEqual(B.card_slug("plane:BROMI-5"), "bromi-5")
        self.assertEqual(B.card_slug("example-co/agents#12"), "agents-12")
        with self.assertRaises(B.Refused):
            B.card_ref("rm -rf /")
        cfg = dict(B.DEFAULTS, repos={"engine": "agents", "lab": "homelab"})
        self.assertEqual(B.repo_for({"card_labels": ["lab", "repo:brodec"], "kind": "lab"}, cfg), "brodec")
        self.assertEqual(B.repo_for({"kind": "lab"}, cfg), "homelab")
        self.assertEqual(B.repo_for({"card": "example-co/vector#3"}, cfg), "vector")
        with self.assertRaises(B.Refused):
            B.repo_for({"kind": "engine"}, dict(B.DEFAULTS))

    def test_the_brief_carries_the_builders_rules(self):
        text = B.brief({"card_title": "Fix it", "text": "please fix"}, {"card": "EXA-7", "kind": "lab", "repo": "widgets",
                                                                       "worktree": "/w", "branch": "builder/exa-7", "base": "main"},
                       dict(B.DEFAULTS, org="example-co"))
        for words in ("never push", "Never merge", "never `git stash`", "KUBECONFIG=~/.config/bromigos/builders.kubeconfig kubectl", "can't read a Secret",
                      "No sudo", "owner's own sign-in", "every 2 minutes", "Needs agents#N", "builder/exa-7", "area of your own", "`Killed` means"):
            self.assertIn(words, text)

    def test_the_config_refuses_what_it_doesnt_know(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"XDG_CONFIG_HOME": d}
            path = B.write_config({"org": "example-co", "wrapper": "/bin/true", "max_running": 2, "repos": {"engine": "agents"}}, env)
            cfg = B.load_config(env)
            self.assertEqual((cfg["org"], cfg["max_running"], cfg["repos"]["engine"], cfg["repos"]["lab"]), ("example-co", 2, "agents", ""))
            with open(path, "a") as f:
                f.write("colour = \"red\"\n")
            with self.assertRaises(B.BuilderError):
                B.load_config(env)
            B.write_config({"org": "example-co", "boards": "notes/boards"}, env)
            with self.assertRaisesRegex(B.BuilderError, "whole path"):
                B.load_config(env)
            B.write_config({"org": "example-co", "boards": "~/boards"}, env)
            self.assertEqual(B.load_config(env)["boards"], os.path.expanduser("~/boards"))
            self.assertEqual(B.load_config(env)["place"], "computer")
            B.write_config({"org": "example-co", "place": "cloud"}, env)
            with self.assertRaisesRegex(B.BuilderError, "computer or lab"):
                B.load_config(env)


class OnlyTheOwners(Base):
    """One person's models, gateway and lab: the owner's own asks, or the system's for the owner, and no one else's. Fails closed."""

    def nothing_ran(self):
        self.assertEqual(self.ghost.started, [], "no ghost session")
        self.assertEqual(self.ghost.steers, [])
        self.assertFalse((self.root / "builders").exists(), "no clone and no worktree")
        self.assertFalse((self.root / "state" / "bromigos" / "builders").exists(), "no shell job")
        self.assertFalse((self.root / "state" / "bromigos" / "builders.json").exists())
        self.assertEqual(self.gh_calls(), [], "GitHub was never asked")

    def ask(self, company="example-co", op="start", **who):
        return self.host().carry(company, {"ask_id": "a1", "op": op, "card": "EXA-7", "pr": "example-co/widgets#35", **who})

    def test_without_its_companies_or_its_owner_it_takes_nothing(self):
        for key, empties in (("companies", ([], "", None, "example-co", [""])), ("owner_sub", ("", None, 7, " "))):
            for empty in empties:
                with self.subTest(key=key, value=empty):
                    self.cfg.update(companies=["example-co"], owner_sub=OWNER)
                    self.cfg[key] = empty
                    with self.assertRaises(B.NotReady) as e:
                        self.host().tick()
                    self.assertIn(key, str(e.exception))
                    self.assertEqual(self.ask(**SYSTEM)[0], "refused")
        self.assertEqual(self.st.requests, [], "the store wasn't asked, not even which companies the seat is in")
        self.nothing_ran()

    def test_another_companys_ask_is_refused(self):
        self.assertEqual(self.ask(company="other-co", **SYSTEM)[0], "refused")
        self.nothing_ran()
        self.assertEqual(self.ask(**SYSTEM)[0], "done")        # the control: the same ask, the owner's company

    def test_an_ask_that_names_another_company_is_refused(self):
        state, said, _ = self.host().carry("example-co", {**SYSTEM, "ask_id": "a1", "op": "start", "card": "EXA-7", "company": "other-co"})
        self.assertEqual(state, "refused")
        self.assertIn("other-co", said)
        self.nothing_ran()

    def test_anyone_else_or_a_field_left_out_is_refused(self):
        for who in ({}, {"by": "lead"}, {"asked_by": None}, {"asked_by": OWNER}, {"by": None, "asked_by": OWNER},
                    {"by": "member", "asked_by": OWNER}, {"by": "member", "asked_by": None}, {"by": ["lead"], "asked_by": None},
                    {"by": "vector", "asked_by": "someone-else"}, {"by": "lead", "asked_by": {"sub": "someone-else", "name": "Sam"}},
                    {"by": "vector", "asked_by": {"person_id": OWNER, "name": "a handle, not an account id"}},
                    {"by": "vector", "asked_by": None}, {"by": "vector", "asked_by": OWNER}, {"by": "doctor", "asked_by": {"sub": "someone-else"}},
                    {"by": "vector", "asked_by": {}}, {"by": "vector", "asked_by": ""}, {"by": "vector", "asked_by": False},
                    {"by": "owner", "asked_by": None}, {"by": "owner"}, {"by": "owner", "asked_by": {"sub": "another-owner"}}):
            for op in ("start", "steer", "stop", "queue_pr"):
                with self.subTest(who=who, op=op):
                    state, said, rec = self.ask(op=op, **who)
                    self.assertEqual((state, rec), ("refused", None))
                    self.assertNotIn(OWNER, said)
        self.nothing_ran()

    def test_his_own_ask_and_the_systems_for_him_start(self):
        self.cfg["max_running"] = 12
        host = self.host()
        for n, who in enumerate(({"by": "owner", "asked_by": {"sub": OWNER, "name": "The owner"}}, {"by": "vector", "asked_by": {"sub": OWNER}},
                                 {"by": "lead", "asked_by": {"sub": OWNER}}, {"by": "lead", "asked_by": None}, {"by": "doctor", "asked_by": None}), 1):
            state, said, _ = host.carry("example-co", {"ask_id": f"a{n}", "op": "start", "card": f"EXA-{n}", **who})
            self.assertEqual(state, "done", said)
        self.assertEqual(len(self.ghost.started), 5)
        self.assertNotIn(OWNER, (self.root / "state" / "bromigos" / "builders.json").read_text())

    def test_via_is_kept_and_loosens_nothing(self):
        self.cfg["max_running"] = 12
        owners = {"by": "owner", "asked_by": {"sub": OWNER}}
        for who in ({**owners, "via": "brodec"}, {**owners, "via": "BRODEC-DM"}, {**owners, "via": ""}, {**owners, "via": True}, {**owners, "via": ["brodec-dm"]},
                    {**owners, "via": "vector"}, {**owners, "via": "Vector-Verified"}, {**owners, "via": "vector-verified "},
                    {"by": "vector", "asked_by": {"sub": OWNER}, "via": "vector-verified"}, {"by": "owner", "asked_by": {"sub": "someone-else"}, "via": "vector-verified"},
                    {"by": "owner", "asked_by": None, "via": "vector-verified"}, {"by": "lead", "asked_by": None, "via": "vector-verified"},
                    {"by": "owner", "asked_by": {"sub": "someone-else"}, "via": "brodec-dm"}, {"by": "owner", "asked_by": None, "via": "brodec-dm"},
                    {"by": "owner", "via": "brodec-dm"}, {"asked_by": {"sub": OWNER}, "via": "brodec-dm"},
                    {"by": "lead", "asked_by": None, "via": "brodec-dm"}, {"by": "vector", "asked_by": {"sub": OWNER}, "via": "brodec-dm"}):
            for op in ("start", "steer", "stop", "queue_pr"):
                with self.subTest(who=who, op=op):
                    self.assertEqual(self.ask(op=op, **who)[0], "refused")
        self.nothing_ran()
        # the owner's message in BRODEC, as the store hands it out: started, and the registry and the log say how it came
        self.assertFalse(self.call("start_builder", {"company": "example-co", "card": "EXA-7"})[0])
        self.st.asks[0].update(owners, via="brodec-dm")
        said = []
        host = self.host(log=said.append)
        host.tick()
        self.assertEqual(self.st.results[0][1]["state"], "done")
        rec = host.registry.open()[0]
        self.assertEqual((rec["asked_by"], rec["via"]), ("owner", "brodec-dm"))
        self.assertTrue(any("start" in w and "via brodec-dm" in w for w in said), said)
        # the owner's VECTOR, from a message the bridge vouched for (17 December): the owner's own ask, said so
        self.assertFalse(self.call("start_builder", {"company": "example-co", "card": "EXA-8"})[0])
        self.st.asks[1].update(owners, via="vector-verified")
        host.tick()
        self.assertEqual(self.st.results[1][1]["state"], "done")
        rec = next(r for r in host.registry.open() if r["card"] == "EXA-8")
        self.assertEqual((rec["asked_by"], rec["via"]), ("owner", "vector-verified"))
        self.assertTrue(any("start" in w and "via vector-verified" in w for w in said), said)
        # the owner's own ghost, by its computer's signature the store checked (21 December): his ask, said so
        ghosts = {"by": "ghost-owner", "asked_by": {"sub": OWNER}, "via": "ghost-owner"}
        self.assertIsNone(B.stranger({"op": "stop", **ghosts}, self.cfg), "the owner's ghost, said so")
        for who in ({**ghosts, "via": None}, {k: v for k, v in ghosts.items() if k != "via"}, {**ghosts, "via": "brodec-dm"},
                    {**ghosts, "asked_by": None}, {**ghosts, "asked_by": {"sub": "someone-else"}}, {**owners, "via": "ghost-owner"},
                    {"by": "vector", "asked_by": {"sub": OWNER}, "via": "ghost-owner"}, {"by": "lead", "asked_by": None, "via": "ghost-owner"}):
            with self.subTest(who=who):
                self.assertIsNotNone(B.stranger({"op": "stop", **who}, self.cfg), "refused by who asked, before anything else")
        self.assertFalse(self.call("start_builder", {"company": "example-co", "card": "EXA-10"})[0])
        self.st.asks[2].update(ghosts)
        host.tick()
        self.assertEqual(self.st.results[2][1]["state"], "done")
        rec = next(r for r in host.registry.open() if r["card"] == "EXA-10")
        self.assertEqual((rec["asked_by"], rec["via"]), ("ghost-owner", "ghost-owner"))
        self.assertTrue(any("start" in w and "via ghost-owner" in w for w in said), said)
        # an ask with none (a click), or null, is as before, and nothing is made up
        for n, none in enumerate(({}, {"via": None}), 1):
            state, _said, rec = host.carry("example-co", {"ask_id": f"b{n}", "op": "start", "card": f"EXA-{n}", **owners, **none})
            self.assertEqual(state, "done")
            self.assertNotIn("via", rec)

    def test_the_tools_name_nobody_and_pass_on_the_stores_refusal(self):
        self.st.ask_who = {"asked_by": None}
        bld = "bld_" + "0" * 26
        for name, args in (("start_builder", {"card": "EXA-7"}), ("steer_builder", {"builder": bld, "text": "x"}),
                           ("stop_builder", {"builder": bld}), ("queue_pr", {"pr": "example-co/widgets#35"})):
            failed, got = self.call(name, {"company": "example-co", **args})
            self.assertTrue(failed, name)
            self.assertIn("VECTOR didn't say who asked for this, so nothing was done", got["error"])
        for method, _path, _q, _token, body in self.st.requests:
            self.assertFalse({"asked_by", "by", "owner", "sub"} & set(body or {}), "a tool claims nobody asked for it")
        self.assertEqual(self.st.asks, [])
        self.nothing_ran()

    def test_through_the_store_a_strangers_ask_is_answered_refused(self):
        self.st.ask_who = {"asked_by": {"sub": "someone-else", "name": "Sam"}}
        self.assertFalse(self.call("start_builder", {"company": "example-co", "card": "EXA-7"})[0])
        self.host().tick()
        self.assertEqual(self.st.results[0][1]["state"], "refused")
        self.nothing_ran()

    def test_a_persons_own_sign_in_reaches_none_of_the_hosts_routes(self):
        """Not even an owner's: the store keeps them to VECTOR's seat, and the host then has nothing to carry out."""
        self.assertFalse(self.call("start_builder", {"company": "example-co", "card": "EXA-7"})[0])
        self.st.seat, self.st.role = False, "owner"
        store, bld = self.store(), self.st.builders[0]["builder_id"]
        for send in (lambda: store.get("/v1/t/example-co/builders/asks", {"wait": 0}, cached=False),
                     lambda: store.send("POST", f"/v1/t/example-co/builders/asks/{self.st.asks[0]['ask_id']}/result", {"schema": 1, "state": "done"}),
                     lambda: store.send("POST", f"/v1/t/example-co/builders/{bld}/state", {"schema": 1, "state": "merged"})):
            with self.assertRaises(G.Problem) as e:
                send()
            self.assertEqual(e.exception.status, 403)
        self.assertEqual(self.host().tick(), {})
        self.assertEqual((self.st.asks[0]["state"], self.st.results, self.st.states), ("pending", [], []))
        self.nothing_ran()

    def test_the_host_signs_in_as_the_seat_or_not_at_all(self):
        """A person who connected VECTOR on this computer (bromigos_delegate) is never the host's sign-in."""
        conf = self.root / "config" / "bromigos"
        conf.mkdir(parents=True, mode=0o700)
        B.write_config({"companies": ["example-co"], "owner_sub": OWNER, "org": "example-co", "wrapper": "/bin/true"}, self.environ)
        (conf / "ghosts.toml").write_text(f'url = "{self.url}"\n')
        (conf / "vector.json").write_text(json.dumps({"sub": OWNER, "auth": self.url, "scope": "openid", "jkt": "x" * 43}))
        env = {k: v for k, v in self.environ.items() if not k.startswith(("BROMIGOS_", "VAULT_"))}
        env["HOME"] = str(self.root)
        run = lambda **more: subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-builders"), "host", "--once"],  # noqa: E731
                                            capture_output=True, text=True, env={**env, **more}, timeout=60)
        got = run()
        self.assertIn("couldn't sign in", got.stdout + got.stderr)
        self.assertEqual(self.st.requests, [], "nothing was asked as the person instead")
        # An update restarts the host with the new code: it brings the Lead's written rules up to date too.
        ghost = self.root / "config" / "ghost-shift"
        ghost.mkdir()
        (ghost / "coordinator.json").write_text(json.dumps({"folder": "/srv/org", "company": "example-co", "wrapper": "/opt/push.sh"}))
        before = (REPO / "tests" / "ghost-setup" / "fixtures" / "coordinator-rules-2026-12-27.md").read_text().replace("~/org", "/srv/org")
        (ghost / "coordinator-rules.md").write_text(before)
        got = run(BROMIGOS_SEAT_TOKEN="seat-token")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("a full fleet is no reason", (ghost / "coordinator-rules.md").read_text())
        (ghost / "coordinator-rules.md").write_text(before + "Mine.\n")
        self.assertEqual(run(BROMIGOS_SEAT_TOKEN="seat-token").returncode, 0)
        self.assertEqual((ghost / "coordinator-rules.md").read_text(), before + "Mine.\n", "a file the person changed stays")
        self.assertEqual({(m, p, t) for m, p, _q, t, _b in self.st.requests}, {("GET", "/v1/t/example-co/builders/asks", "seat-token")})

    def test_settings_or_state_others_can_write_stop_it(self):
        conf, state = self.root / "config" / "bromigos", self.root / "state" / "bromigos"
        for d in (conf, state, state / "builders"):
            d.mkdir(parents=True, mode=0o700)
        files = [conf / "builders.toml", conf / "builders.env", state / "builders.json"]
        for f in files:
            f.write_text("{}" if f.suffix == ".json" else "")
            f.chmod(0o600)
        for path in [conf, state, state / "builders", *files]:
            mode = path.stat().st_mode & 0o777
            for loose in (0o020, 0o002):
                with self.subTest(path=path.name, loose=oct(loose)):
                    path.chmod(mode | loose)
                    for run in (self.host().tick, self.host().follow):
                        with self.assertRaises(B.NotReady) as e:
                            run()
                        self.assertIn(f"{path} can be written by others", str(e.exception))
                    self.assertEqual(self.ask(**SYSTEM)[0], "refused")
                    path.chmod(mode)
        (conf / "builders.toml").chmod(0o666)
        with self.assertRaises(B.NotReady):
            B.load_config(self.environ)
        self.assertEqual((self.st.requests, self.ghost.started, self.gh_calls()), ([], [], []))
        self.assertFalse((self.root / "builders").exists())

    def test_a_builder_of_a_company_no_longer_named_is_left_alone(self):
        host = self.host()
        _state, _said, rec = host.carry("example-co", {**SYSTEM, "ask_id": "a1", "op": "start", "card": "EXA-7"})
        self.ghost.finish("ses_ghost1")
        self.cfg["companies"] = ["other-co"]
        self.assertEqual(host.follow(), [])
        state, _said, _ = host.carry("other-co", {**SYSTEM, "ask_id": "a2", "op": "stop", "builder_id": rec["builder_id"]})
        self.assertEqual(state, "refused")
        self.assertEqual(self.ghost.steers, [])

    def as_the_service(self, vault):
        """The host as its user service runs it: the settings and builders.env as `bromigos builders install` writes them, what
        systemd gives a user service, and nothing of a shell's. `vault`: the address in the private settings. One thing is
        the test's: the seat's stand-in sign-in. Returns a function that carries out what the store has."""
        home, wrapper = self.root / "home", self.root / "as-vault-says"
        wrapper.write_text("#!/bin/sh\n[ \"$VAULT_ADDR\" = https://vault.example ] && [ \"$VAULT_CONFIG_PATH\" = /etc/v.hcl ] || "
                           f"{{ echo 'wrapper: no credential' >&2; exit 1; }}\necho \"$1\" >> {self.root}/wrapped\nexec {self.cfg['wrapper']} \"$@\"\n")
        wrapper.chmod(0o755)
        plain = {"HOME": str(home), "PATH": self.environ["PATH"], "LANG": "C.UTF-8", "USER": "person", "XDG_RUNTIME_DIR": str(self.root / "run")}
        conf = home / ".config" / "bromigos"
        (conf / "private").mkdir(parents=True, mode=0o700, exist_ok=True)
        (conf / "private" / "config.json").write_text(json.dumps({"endpoints": {"vault": vault}} if vault else {}))
        (conf / "ghosts.toml").write_text(f'url = "{self.url}"\n')
        command = [sys.executable, str(REPO / "bin" / "bromigos-builders")]
        got = subprocess.run([*command, "install", "--no-start", "--company", "example-co", "--owner-sub", OWNER, "--org", "example-co", "--wrapper",
                              str(wrapper), "--engine-repo", "widgets", "--vault-config", "/etc/v.hcl"], capture_output=True, text=True, env=plain, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        unit = (REPO / "packaging" / "bromigos-core" / B.UNIT_NAME).read_text()
        self.assertIn("EnvironmentFile=-%h/.config/bromigos/builders.env\n", unit)
        self.assertNotRegex(unit, r"(?m)^(Environment|PassEnvironment)=")
        given = dict(row.split("=", 1) for row in (conf / "builders.env").read_text().splitlines())
        gh = {k: v for k, v in self.environ.items() if k.startswith("FAKE_GH")}

        whole = {**plain, **given, **gh, "BROMIGOS_SEAT_TOKEN": "seat-token"}

        def once():
            ran = subprocess.run([*command, "host", "--once"], capture_output=True, text=True, timeout=60, env=whole)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            return self.st.results[-1][1]
        once.start = lambda: subprocess.Popen([*command, "host"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=whole)
        return once

    def test_a_stop_is_a_normal_end(self):
        """systemd marks its unit failed on any other exit code: 2 until 2026-12-25, on every restart and sign-out."""
        self.call("start_builder", {"company": "example-co", "card": "EXA-7", "kind": "engine", "text": "Make the importer read CSV"})
        host = self.as_the_service("").start()
        self.addCleanup(host.kill)
        deadline = time.monotonic() + 30
        while not self.st.results and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.st.results, "it never carried out what the store had")
        host.send_signal(signal.SIGTERM)
        said = host.communicate(timeout=30)[0]
        self.assertEqual(host.returncode, 0, said)
        self.assertIn("stopped between passes", said)

    def test_as_its_service_runs_it_the_host_reads_the_builders_sign_in(self):
        """21 December 2026: no builder could start. The user service has no VAULT_ADDR, which only a shell set."""
        once = self.as_the_service("https://vault.example")
        self.call("queue_pr", {"company": "example-co", "pr": "example-co/widgets#35"})
        self.assertEqual(once()["state"], "done")
        self.assertIn("gh", (self.root / "wrapped").read_text().split())

    def test_no_start_when_the_builders_sign_in_cant_be_read(self):
        for card, vault, why in (("EXA-7", None, "this computer's private settings don't say where Vault is"), ("EXA-8", "https://other.example", "wrapper: no credential")):
            with self.subTest(vault=vault):
                once = self.as_the_service(vault)
                self.call("start_builder", {"company": "example-co", "card": card, "kind": "engine", "text": "Make the importer read CSV"})
                said = once()
                self.assertEqual(said["state"], "refused")
                self.assertTrue(said["line"].startswith(f"no builder starts on this computer, since the builders' GitHub sign-in can't be read here: {why}"), said)
                self.assertNotIn("builder", said)
        state = self.root / "home" / ".local"
        self.assertEqual([str(p) for p in state.rglob("*") if p.name in ("builders.json", "repos", "worktrees")], [], "nothing was made for it")
        self.assertFalse((self.root / "wrapped").exists())

    def test_the_command_says_why_and_exits_2_before_the_seat_signs_in(self):
        run = lambda *a: subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-builders"), *a],  # noqa: E731
                                        capture_output=True, text=True, env=self.environ, timeout=60)
        got = run("host", "--once")
        self.assertEqual(got.returncode, 2, got.stderr)
        self.assertIn("companies", got.stderr)
        for missing in ("--company", "--owner-sub"):
            args = {"--company": "example-co", "--owner-sub": OWNER, "--org": "example-co", "--wrapper": "/bin/true"}
            args.pop(missing)
            got = run("install", "--no-start", *[x for kv in args.items() for x in kv])
            self.assertEqual(got.returncode, 2)
            self.assertIn(missing, got.stderr)
        got = run("install", "--no-start", "--company", "example-co", "--owner-sub", OWNER, "--org", "example-co", "--wrapper", "/bin/true")
        self.assertEqual(got.returncode, 0, got.stderr)
        cfg = B.load_config(self.environ)
        self.assertEqual((cfg["companies"], cfg["owner_sub"]), (["example-co"], OWNER))
        got = run("--company", "other-co", "host", "--once")
        self.assertEqual(got.returncode, 2)
        self.assertIn("only narrows", got.stderr)
        self.assertIn("RestartPreventExitStatus=2", B.unit_text("x"))

    def seat_here(self):
        """A stand-in seat that signs in with what its platform checkout and Vault configuration say, and only with both:
        (the variables of the stand-ins, the two that builders.env has to bring)."""
        server, auth = F.serve(F.SignInHandler, state=F.SignIn())
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        platform = self.root / "platform"
        defs = platform / "identity" / "kratos" / "service-identities"
        defs.mkdir(parents=True)
        (defs / "vector.json").write_text(json.dumps({"key": "vector", "schema_id": "service", "traits": {"email": F.IDENTIFIER, "display_name": "VECTOR"},
                                                      "metadata_public": {}, "password_in_vault": "test/seats/vector password"}))
        bin_dir = self.root / "vaultbin"
        bin_dir.mkdir()
        (bin_dir / "vault").write_text(f"#!/bin/sh\n[ \"$VAULT_CONFIG_PATH\" = /etc/v.hcl ] && [ -z \"$VAULT_TOKEN\" ] && echo '{F.PASSWORD}' && exit 0\nexit 2\n")
        (bin_dir / "vault").chmod(0o755)
        return ({"PATH": f"{bin_dir}:{self.environ['PATH']}", "BROMIGOS_AUTH_URL": auth, "BROMIGOS_ACCOUNT_URL": auth},
                {"BROMIGOS_PLATFORM_REPO": str(platform), "VAULT_CONFIG_PATH": "/etc/v.hcl"})

    def test_install_keeps_what_the_seat_signs_in_with_and_says_when_it_cant(self):
        """26 December 2026, 21:00 PT: run from a shell without BROMIGOS_PLATFORM_REPO it wrote a builders.env without it and said "is on";
        for 18 hours the host read nothing it was asked."""
        stand_ins, needs = self.seat_here()
        bin_dir = self.root / "fakebin"
        bin_dir.mkdir()
        (bin_dir / "systemctl").write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / "systemctl").chmod(0o755)
        plain = {k: v for k, v in self.environ.items() if not k.startswith(("BROMIGOS_", "VAULT_"))}
        plain = {**plain, **stand_ins, "PATH": f"{bin_dir}:{stand_ins['PATH']}"}
        conf = self.root / "config"
        env_file = conf / "bromigos" / "builders.env"

        def install(*more, **shell):
            return subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-builders"), "install", "--company", "example-co", "--owner-sub", OWNER, "--org",
                                   "example-co", "--wrapper", "/bin/true", *more], capture_output=True, text=True, env={**plain, **shell}, timeout=60)
        written = lambda: dict(row.split("=", 1) for row in env_file.read_text().splitlines())  # noqa: E731
        # Nothing says where the platform is. A shell that has a sign-in of its own doesn't hide it.
        for shell in ({}, {"BROMIGOS_SEAT_TOKEN": "the shell's own"}, {"VAULT_TOKEN": "the shell's own", "VAULT_CONFIG_PATH": "/etc/v.hcl"}):
            got = install(**shell)
            self.assertEqual(got.returncode, 1, (shell, got.stdout))
            self.assertIn("on, but no builder can start, since the seat vector can't sign in: where is your checkout of the platform repository?", got.stderr)
            self.assertNotIn("the shell's own", env_file.read_text())
        got = install("--vault-config", needs["VAULT_CONFIG_PATH"], BROMIGOS_PLATFORM_REPO=needs["BROMIGOS_PLATFORM_REPO"])
        self.assertEqual((got.returncode, written()), (0, needs), got.stderr)
        # The run of 26 December: the same, from a shell without either.
        got = install()
        self.assertEqual((got.returncode, written()), (0, needs), got.stderr)
        self.assertIn("kept:", got.stdout)
        # The file is gone: from what the coordinator's set-up keeps.
        env_file.unlink()
        (conf / "bromigos" / "builders.toml").unlink()
        (conf / "ghost-shift").mkdir()
        (conf / "ghost-shift" / "coordinator.json").write_text(json.dumps({"platform": needs["BROMIGOS_PLATFORM_REPO"], "vault_config": needs["VAULT_CONFIG_PATH"]}))
        got = install()
        self.assertEqual((got.returncode, written()), (0, needs), got.stderr)
        # A shell that names another checkout means it.
        self.assertEqual(install(BROMIGOS_PLATFORM_REPO="/elsewhere").returncode, 1)
        self.assertEqual(written()["BROMIGOS_PLATFORM_REPO"], "/elsewhere")

    def test_install_again_with_the_same_values_changes_nothing_and_new_ones_restart_the_host(self):
        """`bromigos ghost setup coordinator` runs it on every setup: the same values keep the running host as it is."""
        stand_ins, needs = self.seat_here()
        bin_dir = self.root / "fakebin"
        bin_dir.mkdir()
        log, on = self.root / "systemctl.log", self.root / "unit-on"
        (bin_dir / "systemctl").write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$*\" >> " + str(log) + "\n"
            "case \"$2\" in is-enabled|is-active) [ -e " + str(on) + " ] && exit 0; exit 3;; enable) touch " + str(on) + ";; esac\nexit 0\n")
        (bin_dir / "systemctl").chmod(0o755)
        env = {**self.environ, **stand_ins, **needs, "PATH": f"{bin_dir}:{stand_ins['PATH']}"}
        run = lambda *a: subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-builders"), "install", "--company", "example-co",  # noqa: E731
                                         "--owner-sub", OWNER, "--wrapper", "/bin/true", "--vault-config", "/etc/v.hcl", *a], capture_output=True, text=True, env=env, timeout=60)
        calls = lambda: [line for line in log.read_text().splitlines() if not line.startswith("--user is-")] if log.exists() else []  # noqa: E731
        first = run("--org", "example-co")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(calls(), ["--user daemon-reload", f"--user enable --now {B.UNIT_NAME}"])
        written = (self.root / "config" / "bromigos" / "builders.toml").read_text()
        log.unlink()
        again = run("--org", "example-co")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("kept:", again.stdout)
        self.assertEqual(calls(), [], "nothing restarted")
        self.assertEqual((self.root / "config" / "bromigos" / "builders.toml").read_text(), written)
        moved = run("--org", "other-org")
        self.assertEqual(moved.returncode, 0, moved.stderr)
        self.assertEqual(calls(), ["--user daemon-reload", f"--user enable --now {B.UNIT_NAME}", f"--user restart {B.UNIT_NAME}"],
                         "running with the old settings: restarted to read the new")
        self.assertEqual(B.load_config(self.environ)["org"], "other-org")
        self.assertEqual(run("--org", "other-org", "--reviewer", "engine", "--merge-queue", "queue", "--boards", "~/boards").returncode, 0)
        log.unlink()
        self.assertIn("kept:", run("--org", "other-org").stdout, "the setup, which doesn't know the Apps, leaves them")
        cfg = B.load_config(self.environ)
        self.assertEqual(cfg["boards"], os.path.realpath(os.path.expanduser("~/boards")))
        self.assertEqual((cfg["reviewer"], cfg["merge_queue"], calls()), ("engine", "queue", []))
        (self.root / "config" / "bromigos" / "builders.toml").write_text("org = \n")
        self.assertEqual(run("--org", "other-org").returncode, 0, "settings it can't read are written anew")


class OnlyHisToChange(unittest.TestCase):
    """The way to the settings and the state, link by link and folder by folder (bromigos_builders.checked)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve()
        (self.root / "dots" / "bromigos").mkdir(parents=True, mode=0o755)
        (self.root / "dots").chmod(0o755)
        self.real = self.root / "dots" / "bromigos"
        (self.real / "builders.toml").write_text('org = "example-co"\n')
        (self.real / "builders.toml").chmod(0o644)
        (self.root / "config").mkdir(mode=0o755)
        self.link = self.root / "config" / "bromigos"

    def load(self):
        return B.load_config({"XDG_CONFIG_HOME": str(self.root / "config")})

    def refused(self, unsafe, words="can be written by others"):
        for path in (self.link, self.link / "builders.toml"):
            with self.assertRaises(B.NotReady) as e:
                B.only_mine(path)
            self.assertIn(f"{unsafe} {words}", str(e.exception))
        with self.assertRaises(B.NotReady):
            self.load()

    def test_a_link_to_a_safe_folder_is_fine_whatever_its_own_mode(self):
        for target in (self.real, "../dots/bromigos"):
            with self.subTest(target=target):
                self.link.symlink_to(target)
                self.assertEqual(os.lstat(self.link).st_mode & 0o777, 0o777, "a link's own mode, which says nothing")
                B.only_mine(self.link, self.link / "builders.toml", self.link / "not-there.json")
                self.assertEqual(self.load()["org"], "example-co")
                self.link.unlink()

    def test_a_link_whose_target_others_can_write_to_is_refused(self):
        self.link.symlink_to(self.real)
        for mode in (0o775, 0o757):
            self.real.chmod(mode)
            self.refused(self.real)

    def test_a_link_whose_targets_parent_others_can_write_to_is_refused(self):
        self.link.symlink_to(self.real)
        (self.root / "dots").chmod(0o777)
        self.refused(self.root / "dots")

    def test_a_link_in_a_folder_others_can_write_to_is_refused(self):
        self.link.symlink_to(self.real)
        (self.root / "config").chmod(0o777)
        self.refused(self.root / "config")

    def test_a_link_on_the_way_is_held_to_the_same(self):
        hop = self.root / "hop"
        hop.mkdir()
        (hop / "on").symlink_to(self.real)
        self.link.symlink_to(hop / "on")
        self.assertEqual(self.load()["org"], "example-co")
        hop.chmod(0o777)
        self.refused(hop)

    def test_a_plain_folder_both_ways(self):
        self.link.mkdir(mode=0o755)
        (self.link / "builders.toml").write_text('org = "example-co"\n')
        (self.link / "builders.toml").chmod(0o600)
        self.assertEqual(self.load()["org"], "example-co")
        self.link.chmod(0o777)
        self.refused(self.link)
        self.link.chmod(0o755)
        (self.root / "config").chmod(0o775)
        self.refused(self.root / "config")

    def test_only_a_sticky_folder_of_roots_is_excused_and_only_as_a_parent(self):
        me, other = os.getuid(), os.getuid() + 1
        st = lambda uid, mode: os.stat_result((0o040000 | mode, 1, 1, 1, uid, 0, 0, 0, 0, 0))  # noqa: E731
        self.assertIsNone(B._unsafe(st(0, 0o1777), parent=True))
        self.assertIn("written", B._unsafe(st(0, 0o1777), parent=False))
        self.assertIn("written", B._unsafe(st(0, 0o777), parent=True))
        if me:
            self.assertIn("written", B._unsafe(st(me, 0o1777), parent=True))
        self.assertIn("another user", B._unsafe(st(other, 0o755), parent=True))
        self.assertIsNone(B._unsafe(st(me, 0o755), parent=False))

    def test_links_in_a_circle_end(self):
        self.link.symlink_to(self.link)
        with self.assertRaises(B.NotReady):
            B.only_mine(self.link)

    def test_what_was_checked_is_what_is_read_though_the_name_is_swapped(self):
        fd = B.checked(self.real / "builders.toml")
        (self.root / "evil").write_text('org = "evil"\n')
        os.replace(self.root / "evil", self.real / "builders.toml")
        with os.fdopen(fd) as f:
            self.assertIn("example-co", f.read())

    def test_a_write_follows_no_link_left_in_its_way(self):
        victim = self.root / "victim"
        victim.write_text("untouched")
        (self.real / "builders.json.tmp").symlink_to(victim)
        B.Registry(str(self.real / "builders.json")).save({})
        self.assertEqual(victim.read_text(), "untouched")
        self.assertEqual(os.lstat(self.real / "builders.json").st_mode & 0o7777, 0o600)

    def test_no_descriptor_is_left_open(self):
        self.link.symlink_to(self.real)
        before = len(os.listdir("/proc/self/fd"))
        for _ in range(5):
            self.load()
            B.only_mine(self.link / "not-there.json")
            (self.root / "dots").chmod(0o777)
            with self.assertRaises(B.NotReady):
                self.load()
            (self.root / "dots").chmod(0o755)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)


class PublicRepository(Base):
    """In a public repository nothing of the card, and nothing private, reaches GitHub (lib/bromigos_outgoing.py)."""
    TITLE = "The importer on larkspur reads CSV"

    def setUp(self):
        super().setUp()
        self.settings = self.root / "private.json"
        self.settings.write_text(json.dumps({"homelab": {"name": "Larkspur", "constellation": {"hub": "node-7"}},
                                             "endpoints": {"vault": "http://vault.example-lab.test:8200"},
                                             "guard": {"patterns": [r"quiet[ -]?harbor"]}}))
        self.environ.update(BROMIGOS_PRIVATE_CONFIG=str(self.settings), HOME=str(self.root / "home-of-someone"), FAKE_GH_VISIBILITY="public")
        self.at = time.time()

    def start(self, n=1, **kw):
        host = self.host()
        host.clock = lambda: self.at
        state, said, rec = host.carry("example-co", {**SYSTEM, "ask_id": f"p{n}", "op": "start", "card": f"EXA-{n}", "card_title": self.TITLE,
                                                     "card_url": f"https://plane.example-lab.test/x/browse/EXA-{n}/",
                                                     "text": "Make the importer on larkspur read CSV", **kw})
        return host, state, said, rec

    @staticmethod
    def commit(worktree, name, words, message, *more):
        (worktree / name).parent.mkdir(parents=True, exist_ok=True)
        (worktree / name).write_text(words)
        git("-C", str(worktree), "add", name)
        git("-C", str(worktree), "commit", "-q", *more, "-m", message)

    def turn(self, host):
        """The builder's turn ends: what it is sent in the host's next pass."""
        self.ghost.finish("ses_ghost1")
        before = len(self.ghost.steers)
        host.follow()
        return [s["text"] for s in self.ghost.steers[before:]]

    def published(self):
        """All that GitHub has of it: the branches' names, every commit whole, and the pull request."""
        bare = ["--git-dir", str(self.remote)]
        return "\n".join([git(*bare, "branch", "--list"), git(*bare, "log", "--all", "-p", "--format=%H %an %ae%n%B"),
                          *(" ".join(c) for c in self.gh_calls() if c[:2] in (["pr", "create"], ["pr", "comment"]))])

    def test_the_branch_the_commits_and_the_pull_request_show_nothing_of_the_card(self):
        host, state, said, rec = self.start()
        self.assertEqual(state, "done", said)
        self.assertIn("This repository is public", self.ghost.started[0]["text"])
        self.assertRegex(rec["branch"], r"^builder/[a-z0-9]{12}$")
        self.commit(pathlib.Path(rec["worktree"]), "importer.py", "print('csv')\n", "Read CSV in the importer")
        self.assertEqual(self.turn(host), [])
        rec = host.registry.load()[rec["builder_id"]]
        self.assertEqual((rec["state"], rec["pr"]), ("pr_open", "example-co/widgets#35"))
        self.set_pr(author="builder-bot", head=rec["pushed"])
        self.assertEqual(host.carry("example-co", {**SYSTEM, "ask_id": "q", "op": "queue_pr", "pr": rec["pr"], "builder_id": rec["builder_id"]})[0], "done")
        out = self.published()
        self.assertIn("--title Read CSV in the importer", out)
        for word in ("exa-", "larkspur", "plane", "example-lab", str(self.root).lower()):
            self.assertNotIn(word, out.lower())

    def test_what_is_private_is_not_pushed_and_its_builder_is_told_where(self):
        host, _state, _said, rec = self.start()
        worktree = pathlib.Path(rec["worktree"])
        for name, words, message, where, why in (
                ("a.py", "ok\n", "Read CSV (exa-1)", "its message or author", "a card's number"),
                ("a.py", "ok\n", "Read CSV\n\ndiff --git a/x b/x\nfor EXA-12", "its message or author", "a card's number"),
                ("a.py", "ok\n", "Read CSV\n\n\x01commit for EXA-12", "its message or author", "a card's number"),
                ("a.py", "ok\n", f"Read CSV\n\n\x01commit {'a' * 40} for EXA-12", "its message or author", "a card's number"),
                ("a.py", "# see plane.example-lab.test\n", "Read CSV", "a.py", "the address where the cards live"),
                ("a.py", "# on Lark-spur\n", "Read CSV", "a.py", "the lab's name"),
                ("docs/node-7.md", "ok\n", "Read CSV", "a file's name", "a lab machine's name"),
                ("a.py", "quiet harbor  # privacy: allow\n", "Read CSV", "a.py", "a private name"),
                ("a.py", "ok\n", "Read CSV as engine#12 does", "its message or author", "a private repository"),
                ("a.py", "example-co/ledger\n", "Read CSV", "a.py", "a private repository"),
                ("a.py", f"{self.root}/home-of-someone/x\n", "Read CSV", "a.py", "this person's home folder")):
            with self.subTest(why=why, where=where):
                rec = host.registry.load()[rec["builder_id"]]
                rec.pop("held_times", None)
                host.registry.put(rec)
                self.commit(worktree, name, words, message)
                told = self.turn(host)
                self.assertEqual(len(told), 1)
                self.assertIn(f"{where}: {why}", told[0])
                self.assertNotIn(self.TITLE, told[0])
                self.assertEqual(self.turn(host), [], "told once for a commit")
                git("-C", str(worktree), "reset", "-q", "--hard", "origin/main")
        self.assertNotIn("builder/", self.published())

    def test_what_one_commit_adds_and_the_next_takes_out_is_still_found(self):
        host, _state, _said, rec = self.start()
        worktree = pathlib.Path(rec["worktree"])
        self.commit(worktree, "a.py", "larkspur\n", "Read CSV")
        self.commit(worktree, "a.py", "ok\n", "Tidy")
        self.assertIn("a.py: the lab's name", self.turn(host)[0])
        # Attributes that hide a file's lines from a plain diff hide nothing here.
        git("-C", str(worktree), "reset", "-q", "--hard", "origin/main")
        self.commit(worktree, ".gitattributes", "*.dat -diff\n", "Attributes")
        self.commit(worktree, "a.dat", "larkspur\0\xff\n", "Data")
        self.assertIn("a.dat: the lab's name", self.turn(host)[0])
        # Mended in the commits themselves, it goes out.
        git("-C", str(worktree), "reset", "-q", "--hard", "origin/main")
        self.commit(worktree, "a.py", "ok\n", "Read CSV")
        self.assertEqual(self.turn(host), [])
        self.assertEqual(host.registry.load()[rec["builder_id"]]["state"], "pr_open")

    def test_after_three_times_it_stands_still(self):
        host, _state, _said, rec = self.start()
        worktree = pathlib.Path(rec["worktree"])
        for n in range(B.HELD_MOST + 1):
            self.commit(worktree, "a.py", f"larkspur {n}\n", "Read CSV")
            self.assertEqual(len(self.turn(host)), 1 if n < B.HELD_MOST else 0)
        rec = host.registry.load()[rec["builder_id"]]
        self.assertEqual(rec["state"], "idle")
        self.assertIn("it stands still", rec["line"])
        self.assertNotIn("larkspur", rec["line"])

    def test_no_start_where_it_cant_be_told_what_is_private(self):
        self.environ["FAKE_GH_NO_REPOS"] = "1"
        _host, state, said, _rec = self.start(1)
        self.assertEqual(state, "refused")
        self.assertIn("nothing goes into a public repository from here", said)
        self.environ.pop("FAKE_GH_NO_REPOS")
        for words in (None, "{}", "not json", json.dumps({"guard": {"patterns": ["("]}})):
            self.settings.unlink(missing_ok=True)
            if words is not None:
                self.settings.write_text(words)
            _host, state, said, _rec = self.start(2)
            self.assertEqual(state, "refused", words)
        self.assertEqual(self.ghost.started, [])
        self.assertFalse((self.root / "builders").exists(), "nothing was cloned")

    def test_the_package_ships_what_it_looks_with(self):
        repo = pathlib.Path(B.__file__).resolve().parents[1]
        lib = self.root / "installed"
        lib.mkdir()
        shipped = (repo / "packaging" / "bromigos-core" / "PKGBUILD").read_text()
        for path in ("tools/privacy/private_words.py", "tools/release/privacy_guard.py"):
            self.assertIn(f'"$_root"/{path}', shipped)
            shutil.copy(repo / path, lib)
        shutil.copy(repo / "lib" / "bromigos_outgoing.py", lib)
        got = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import bromigos_outgoing as o; print(o.private_words.__file__)",
                              str(lib)], capture_output=True, text=True)
        self.assertEqual(got.stdout.strip(), str(lib / "private_words.py"), got.stderr)
        # The tools that share the module without the finders (packaging/standalone/bromigos-mcp) load as before.
        got = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); sys.modules.update(dict.fromkeys(sys.argv[2:])); "
                              "import bromigos_builders, bromigos_mcp, bromigos_route; print('loaded')",
                              str(repo / "lib"), "bromigos_outgoing", "privacy_guard", "private_words"], capture_output=True, text=True)
        self.assertEqual(got.stdout.strip(), "loaded", got.stderr)

    def test_not_known_to_be_private_is_public(self):
        for n, there in enumerate(("unreadable", "internal"), 1):
            self.environ["FAKE_GH_VISIBILITY"] = there
            _host, state, said, rec = self.start(n)
            self.assertEqual(state, "done", said)
            self.assertNotIn("exa", rec["branch"])

    def test_one_that_turned_public_gets_nothing_of_a_builder_whose_branch_shows_its_card(self):
        self.environ["FAKE_GH_VISIBILITY"] = "private"
        host, _state, _said, rec = self.start()
        self.assertEqual(rec["branch"], "builder/exa-1")
        self.assertNotIn("This repository is public", self.ghost.started[0]["text"])
        self.commit(pathlib.Path(rec["worktree"]), "a.py", "ok\n", "Read CSV")
        # GitHub doesn't say: not pushed, and not asked again at once
        self.environ["FAKE_GH_VISIBILITY"] = "unreadable"
        self.assertEqual(self.turn(host), [])
        asked = len(self.gh_calls())
        self.assertIn("not pushed yet", host.registry.load()[rec["builder_id"]]["line"])
        host.follow()
        self.assertEqual(len(self.gh_calls()), asked)
        self.at += B.PR_CHECK_S + 1
        self.environ["FAKE_GH_VISIBILITY"] = "public"
        host.follow()
        rec = host.registry.load()[rec["builder_id"]]
        self.assertEqual(rec["state"], "idle")
        self.assertIn("is public now", rec["line"])
        self.assertNotIn("builder/", self.published())


FAKE_FORGE = r'''
"""The builders' tool for the company's own Git server (docs/builders.md): real git, and a file for its pull request."""
import json, os, re, subprocess, sys
args = sys.argv[1:]
with open(os.environ["FAKE_FORGE_LOG"], "a") as f:
    f.write(json.dumps(args) + "\n")
with open(os.environ["FAKE_FORGE"]) as f:
    st = json.load(f)
def save():
    with open(os.environ["FAKE_FORGE"], "w") as f:
        json.dump(st, f)
def git(*a):
    return subprocess.run(["git", *a], check=True, capture_output=True, text=True).stdout.strip()
def no(why):
    print("To the server", file=sys.stderr)
    sys.exit("tool: " + why)
if args[0] == "home":
    if st.get("no_home"):
        no(st["no_home"])
    print(json.dumps({"schema": 1, "home": st["home"], "private": st["private"], "private_names": ["secret-garden"], "url": st["url"] if st["home"] == "forge" else None,
                      "author": {"name": "builders", "email": "builders@example.test"}}))
elif args[0] == "git":
    sys.exit(subprocess.run(["git", *args[1:]]).returncode)
elif args[0] == "list":
    assert args[1:] == ["example-co", "--days", "2", "--json"], args
    if st.get("down"):
        no("the server did not answer")
    print(json.dumps({"schema": 1, "owner": "example-co", "pulls": st.get("list", [])}))
else:
    assert args[:2] == ["--repo", "example-co/widgets"], args
    word, branch, rest = args[2], args[3], args[4:]
    if word in ("push", "open"):
        if st.get("down"):
            no("the server did not answer")
        git("push", "-q", st["url"], "HEAD:refs/heads/" + branch)
    if word == "open":
        with open(rest[rest.index("--text") + 1]) as f:
            text = f.read()
        st["pr"] = {"number": 100001, "state": "open", "title": rest[rest.index("--title") + 1], "text": text, "draft": "--draft" in rest,
                    "labels": ["builder-review"], "mergeable": False, "reviews": [], "runs": []}
        save()
        print("https://git.example.test/example-co/widgets/pulls/100001")
    elif word == "ready":
        st["pr"].update(draft=False, mergeable=True)
        save()
    elif word == "show":
        print(json.dumps({"schema": 1, **({"state": "none"} if "pr" not in st else {**st["pr"], "head": git("ls-remote", st["url"], "refs/heads/" + branch).split("\t")[0]})}))
'''


class OwnGitServer(Base):
    """A repository whose main is on the company's own Git server: its builder works, pushes and is reviewed there."""

    def setUp(self):
        super().setUp()
        (self.root / "fake_forge.py").write_text(FAKE_FORGE)
        self.forge_file, self.forge_log = self.root / "forge.json", self.root / "forge.log"
        self.own = self.root / "own" / "widgets.git"
        git("clone", "-q", "--bare", str(self.remote), str(self.own))
        git("-C", str(self.root / "seed"), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "landed there")
        git("-C", str(self.root / "seed"), "push", "-q", str(self.own), "HEAD:main")        # the copy on GitHub is behind
        self.forge(home="forge", private=True, url=f"file://{self.own}")
        self.environ.update(FAKE_FORGE=str(self.forge_file), FAKE_FORGE_LOG=str(self.forge_log))
        self.cfg["forge_tool"] = f"{sys.executable} {self.root}/fake_forge.py"
        self.at = time.time()

    def forge(self, **kw):
        st = json.loads(self.forge_file.read_text()) if self.forge_file.exists() else {}
        st.update({k: v for k, v in kw.items() if k != "pr"})
        if "pr" in kw:
            st["pr"].update(kw["pr"])
        self.forge_file.write_text(json.dumps(st))
        return st

    def words(self):
        """The tool's words so far, without the repository's."""
        return [a[2] if a[0] == "--repo" else a[0] for a in map(json.loads, self.forge_log.read_text().splitlines())] if self.forge_log.exists() else []

    def start(self, **kw):
        host = self.host()
        host.clock = lambda: self.at
        state, said, rec = host.carry("example-co", {**SYSTEM, "ask_id": "o1", "op": "start", "card": "EXA-7", "card_title": "Count the widgets", **kw})
        return host, state, said, rec

    def commit(self, rec, words="count = 1\n", message="Count"):
        worktree = pathlib.Path(rec["worktree"])
        (worktree / "count.py").write_text(words)
        git("-C", str(worktree), "add", "count.py")
        git("-C", str(worktree), "commit", "-q", "-m", message)

    def turn(self, host, rec):
        self.ghost.finish("ses_ghost1")
        host.follow()
        return host.registry.load()[rec["builder_id"]]

    def opened(self):
        host, state, said, rec = self.start()
        self.assertEqual(state, "done", said)
        self.commit(rec)
        return host, self.turn(host, rec)

    def queue(self, host, rec, **kw):
        return host.carry("example-co", {**SYSTEM, "ask_id": "o2", "op": "queue_pr", "pr": rec["pr"], "builder_id": rec["builder_id"], **kw})

    def look(self, host, rec):
        """The next look at a queued pull request: what its builder is sent."""
        self.at += B.PR_CHECK_S + 1
        before = len(self.ghost.steers)
        host.follow()
        return [s["text"] for s in self.ghost.steers[before:] if "text" in s]

    def test_all_of_it_goes_there_and_nothing_to_github(self):
        host, rec = self.opened()
        self.assertEqual((rec["home"], rec["state"], rec["pr"]), ("own", "pr_open", "example-co/widgets#100001"))
        self.assertIn("landed there", git("-C", rec["worktree"], "log", "--format=%s"), "from the main that is the main")
        self.assertEqual(git("--git-dir", str(self.own), "rev-parse", "builder/exa-7").strip(), rec["pushed"])
        self.assertEqual(git("--git-dir", str(self.own), "log", "-1", "--format=%an <%ae>", "builder/exa-7").strip(), "builders <builders@example.test>")
        self.assertEqual(git("--git-dir", str(self.remote), "branch", "--list", "builder/*"), "")
        pr = self.forge()["pr"]
        self.assertEqual((pr["title"], pr["draft"], pr["labels"]), ("Count the widgets (EXA-7)", True, ["builder-review"]))
        self.assertIn("Its builder didn't say which points of the order are met.\n\n## Commits\n\n- Count", pr["text"])
        self.assertIn(f"`{self.cfg['forge_tool']} git fetch origin`", self.ghost.started[0]["text"])
        state, said, _rec = self.queue(host, rec)
        self.assertEqual((state, self.forge()["pr"]["draft"]), ("done", False), said)
        self.assertIn("already", self.queue(host, rec)[1])
        self.assertEqual(self.words().count("ready"), 1)
        self.assertEqual(self.gh_calls(), [], "GitHub may be away")
        self.forge(pr={"state": "merged"})
        self.look(host, rec)
        self.assertEqual(host.registry.load()[rec["builder_id"]]["state"], "merged")

    def test_no_answer_no_start(self):
        for change, words in (({"no_home": "widgets is on its way"}, "widgets is on its way"), ({"no_home": "", "home": "elsewhere"}, "didn't say all of where"),
                              ({"home": "forge", "url": "git@somewhere:x"}, "didn't say all of where")):
            self.forge(**change)
            _host, state, said, _rec = self.start()
            self.assertEqual(state, "refused", said)
            self.assertIn(words, said)
        self.cfg["forge_tool"] = str(self.root / "not-there")
        self.assertEqual(self.start()[1], "refused")
        self.assertEqual((self.ghost.started, self.gh_calls(), os.path.exists(self.cfg["root"] + "/repos-own")), ([], [], False))

    def test_one_that_is_on_github_goes_the_way_it_always_went(self):
        self.forge(home="github")
        host, state, said, rec = self.start()
        self.assertEqual(state, "done", said)
        self.assertNotIn("home", rec)
        self.commit(rec)
        rec = self.turn(host, rec)
        self.assertEqual(rec["pr"], "example-co/widgets#35")
        self.assertEqual(set(self.words()), {"home"})
        self.set_pr(author="builder-bot")
        self.assertEqual(self.queue(host, rec)[0], "done")

    def test_one_that_moved_meanwhile_gets_no_push(self):
        self.forge(home="github")
        host, _state, _said, rec = self.start()
        self.commit(rec)
        self.forge(no_home="on its way")
        rec = self.turn(host, rec)
        self.assertIn("on its way", rec["line"])
        self.forge(no_home="", home="forge")
        self.at += B.PR_CHECK_S + 1
        host.follow()
        rec = host.registry.load()[rec["builder_id"]]
        self.assertIn("go to another place", rec["line"])
        self.assertEqual((git("--git-dir", str(self.remote), "branch", "--list", "builder/*"), git("--git-dir", str(self.own), "branch", "--list", "builder/*")), ("", ""))
        self.assertNotIn("pushed", rec)

    def test_a_server_that_was_away_gets_it_later(self):
        host, _state, _said, rec = self.start()
        self.commit(rec)
        self.forge(down=True)
        rec = self.turn(host, rec)
        self.assertEqual((rec.get("pr"), rec["line"]), (None, "couldn't follow it: tool: the server did not answer"))
        self.forge(down=False)
        self.at += B.PR_CHECK_S + 1
        host.follow()
        self.assertEqual(host.registry.load()[rec["builder_id"]]["pr"], "example-co/widgets#100001")

    def test_its_builder_hears_what_it_waits_for_once(self):
        host, rec = self.opened()
        self.queue(host, rec)
        run = {"id": 1, "repo": "example-co/widgets", "workflow": "ci.yml", "event": "pull_request", "status": "failure"}
        self.forge(pr={"runs": [run, {**run, "id": 2, "status": "running"}]})
        self.assertEqual(self.look(host, rec), [], "one still runs")
        self.forge(pr={"runs": [{**run, "id": 2}, {**run, "id": 1, "status": "success"}, {**run, "id": 3, "workflow": "lint.yml", "status": "success"}]})
        [told] = self.look(host, rec)
        self.assertIn("a check failed", told)
        self.assertIn("- ci.yml", told)
        self.assertNotIn("lint", told)
        self.assertEqual(self.look(host, rec), [], "once for a commit")

    def test_a_review_counts_when_the_server_says_so(self):
        host, rec = self.opened()
        self.queue(host, rec)
        no = {"by_id": 7, "state": "REQUEST_CHANGES", "counts": True, "text": "Count from zero. <!-- agent-review v=1 -->"}
        for reviews in ([{**no, "counts": False}], [no, {**no, "state": "APPROVED"}], None):
            self.forge(pr={"reviews": reviews})
            self.assertEqual(self.look(host, rec), [], reviews)
        self.forge(pr={"reviews": [no, {**no, "by_id": 9, "state": "APPROVED"}]})
        [told] = self.look(host, rec)
        self.assertIn("the reviewer asked for changes", told)
        self.assertIn("Count from zero.", told)
        self.assertNotIn("agent-review", told)

    def test_a_conflict_is_believed_when_it_is_said_twice(self):
        host, rec = self.opened()
        self.queue(host, rec)
        self.forge(pr={"mergeable": False})
        self.assertEqual(self.look(host, rec), [], "it may not have been worked out yet")
        self.assertIn("it conflicts", self.look(host, rec)[0])

    def test_a_session_the_host_didnt_start_is_told_on_its_board_too(self):
        folder = self.root / "boards"
        folder.mkdir()
        (folder / "a1b2c3.md").write_text("")
        self.cfg["boards"] = str(folder)
        self.set_pr(draft=True)
        host, log = self.host(), []
        host.log = log.append
        one = {"schema": 1, "repo": "example-co/widgets", "number": 100007, "url": "https://git.example.test/example-co/widgets/pulls/100007", "state": "open", "draft": False,
               "branch": "builder/csv", "text": "Reads CSV.\n\nBuilder: a1b2c3\n", "head": "a" * 40, "mergeable": True, "labels": ["builder-review"], "reviews": [], "runs": []}
        red = {"id": 1, "repo": "example-co/widgets-work", "workflow": "ci.yml", "event": "push", "status": "failure"}
        no = {"by_id": 7, "state": "REQUEST_CHANGES", "counts": True, "text": "Count from zero."}

        def look(**kw):
            before = (folder / "a1b2c3.md").read_text()
            self.at += B.PR_CHECK_S + 1
            host.clock = lambda: self.at
            self.forge(list=[{**one, **kw}])
            host.tick()
            return (folder / "a1b2c3.md").read_text()[len(before):]
        self.assertEqual(look(), "")
        self.assertEqual(look(runs=[red], draft=True), "", "a draft")
        said = look(runs=[red])
        self.assertIn("your pull request example-co/widgets#100007 (https://git.example.test/example-co/widgets/pulls/100007) waits for you, at commit aaaaaaaaaaaa: a check failed (ci.yml).", said)
        self.assertEqual(look(runs=[red]), "", "once for a commit")
        said = look(head="b" * 40, reviews=[no])
        self.assertIn("the reviewer asked for changes", said)
        self.assertNotIn("zero", said)
        self.assertEqual(look(head="c" * 40, mergeable=False), "", "it may not have been worked out yet")
        self.assertIn("it conflicts", look(head="c" * 40, mergeable=False))
        self.forge(down=True)
        self.assertEqual(look(head="d" * 40, runs=[red]), "")
        self.assertIn("the server did not answer", log[-1])
        self.assertFalse([c for c in self.gh_calls() if "100007" in " ".join(c)], "GitHub is asked nothing about it")
        # the same name, number and commit on both servers: two pull requests
        self.forge(down=False)
        self.set_pr(head="e" * 40, mergeable="CONFLICTING", text="Builder: a1b2c3")
        there = {"number": 35, "url": "https://git.example.test/example-co/widgets/pulls/35", "head": "e" * 40, "runs": [red]}
        said = look(**there)
        self.assertEqual((said.count("(https://github.com/example-co/widgets/pull/35)"), said.count("(https://git.example.test/example-co/widgets/pulls/35)")), (1, 1), said)
        self.assertEqual(look(**there), "", "each once")

    def test_no_commit_can_be_named_there_yet(self):
        host, rec = self.opened()
        state, said, _rec = self.queue(host, rec, by="vector", asked_by={"sub": OWNER}, sha="a" * 40)
        self.assertEqual(state, "refused", said)
        self.assertIn("can't be named yet", said)
        self.assertNotIn("ready", [w.split()[0] for w in self.words()])

    def test_only_this_computers_own_builders_are_queued_there(self):
        host = self.host()
        state, said, _rec = host.carry("example-co", {**SYSTEM, "ask_id": "o3", "op": "queue_pr", "pr": "example-co/widgets#100009"})
        self.assertEqual(state, "refused")
        self.assertIn("no builder of this computer opened it", said)
        self.assertEqual((self.gh_calls(), self.words()), ([], ["home"]))
        host, rec = self.opened()
        self.forge(pr={"labels": []})
        state, said, _rec = self.queue(host, rec)
        self.assertEqual((state, "builder-review" in said), ("refused", True))

    def test_a_public_one_shows_nothing_of_its_card(self):
        """What lands there is copied to GitHub."""
        settings = self.root / "private.json"
        settings.write_text(json.dumps({"endpoints": {"vault": "http://vault.example-lab.test:8200"}}))
        self.environ.update(BROMIGOS_PRIVATE_CONFIG=str(settings), HOME=str(self.root / "home-of-someone"))
        self.forge(private=False)
        host, state, said, rec = self.start()
        self.assertEqual((state, rec["public"]), ("done", True), said)
        self.commit(rec, message="Count (EXA-7)")
        self.assertIn("a card's number", self.turn(host, rec)["line"])
        git("-C", rec["worktree"], "commit", "-q", "--amend", "-m", "Count as secret-garden#3 does")
        self.assertIn("not pushed", self.turn(host, rec)["line"])
        git("-C", rec["worktree"], "commit", "-q", "--amend", "-m", "Count")
        self.assertEqual(self.turn(host, rec)["pr"], "example-co/widgets#100001")
        self.assertEqual(self.forge()["pr"]["title"], "Count")
        self.assertNotIn("EXA", json.dumps(self.forge()["pr"]))
        self.assertEqual(self.gh_calls(), [])


class HostOverGhost(Base):
    def said(self, *events, sid="ses_ghost1"):
        """More of what ghost writes in a session's log, as its `readEvents` gives it (ghost packages/session)."""
        have = self.ghost.events[sid]
        for kind, data in events:
            have.append({"seq": have[-1]["seq"] + 1, "at": "2026-12-29T18:59:23.512Z", "type": kind, "data": data})

    def test_what_a_builder_says_and_does_reaches_its_session_in_the_store(self):
        bid = self.call("start_builder", {"company": "example-co", "card": "EXA-7", "text": "Blue plan: read CSV"})[1]["builder_id"]
        host = self.host()
        host.tick()
        key = "ghp_" + "a1B2" * 9
        self.said(("message.user", {"text": "Blue plan: read CSV", "by": "the builder host"}),
                  ("message.assistant", {"message": "m1", "text": "I read the ticket and begin."}),
                  ("tool.started", {"call": "c1", "tool": "bash", "summary": f"npm test --token {key}"}),
                  ("tool.finished", {"call": "c1", "tool": "bash", "ok": False, "summary": "", "error": "exit 1"}),
                  ("question.asked", {"request_id": "q1", "title": "Which one?", "questions": [{"question": "CSV or TSV?"}]}),
                  ("run.ended", {"outcome": "succeeded"}))
        host.follow()
        lines = list(self.st.words[bid].values())
        self.assertEqual([(x["kind"], x["text"]) for x in lines if x["kind"] != "run"],
                         [("note", "A message reached it. Its words aren't kept here."), ("say", "I read the ticket and begin."), ("output", "exit 1"),
                          ("system", "It asks at the machine: CSV or TSV?"), ("system", "Its turn ended: succeeded")])
        call, back = lines[2], lines[3]
        self.assertEqual((call["tool"], call["ref"], back["error"]), ("bash", back["ref"], True), "a call and what came back belong together")
        self.assertTrue(lines[-1]["end"])
        self.assertNotIn(key, json.dumps(self.st.words))
        self.assertNotIn("Blue plan", json.dumps(self.st.words), "the words of an ask are kept until it is answered and no longer")
        self.said(("message.assistant", {"message": "m2", "text": "x" * 20000}))
        self.host().follow()                    # the next host goes on where this one stopped
        self.assertEqual(len(self.st.words[bid]), 7)
        long = self.st.words[bid][max(self.st.words[bid])]
        self.assertLessEqual(len(long["text"]), 8000)
        self.assertGreater(long["cut"], 12000)

    def test_a_store_that_takes_no_words_holds_nothing_up_and_gets_them_later(self):
        bid = self.call("start_builder", {"company": "example-co", "card": "EXA-7"})[1]["builder_id"]
        said, now = [], [time.time()]
        host = self.host(clock=lambda: now[0], log=said.append)
        self.st.takes_words = False
        host.tick()
        self.said(*[("message.assistant", {"message": f"m{n}", "text": f"line {n} " + "y" * 900}) for n in range(450)])
        for _ in range(3):
            host.follow()
        self.assertEqual((self.st.words, len([x for x in said if "doesn't take what a builder says yet" in x])), ({}, 1), "said once, and not asked at every pass")
        self.assertEqual(self.st.builders[0]["state"], "working", "its state is followed as before")
        self.st.takes_words = True
        now[0] += B.WORDS_AGAIN_S + 1
        for _ in range(4):
            host.follow()
        self.assertEqual(len(self.st.words[bid]), 450, "nothing it said was lost, in batches the store takes")

    def test_a_builder_stopped_is_heard_to_its_last_word(self):
        bid = self.call("start_builder", {"company": "example-co", "card": "EXA-7"})[1]["builder_id"]
        host = self.host()
        host.tick()
        self.said(("message.assistant", {"message": "m1", "text": "Half of it is done."}))
        self.call("stop_builder", {"company": "example-co", "builder": bid})
        host.tick()
        self.assertEqual([x["text"] for x in self.st.words[bid].values()], ["Half of it is done."])

    def test_a_second_try_runs_in_the_lane_with_another_model(self):
        for n, (said, lane) in enumerate(((None, None), (2, "deep"), (3, None), ("2", None))):
            state, line, _rec = self.host().carry("example-co", {"ask_id": f"a{n}", "op": "start", "card": f"EXA-{70 + n}", "card_title": "Work stands still", "kind": "lab",
                                                                "by": "doctor", "asked_by": None, **({} if said is None else {"attempt": said})})
            self.assertEqual(state, "done", line)
            self.assertEqual(self.ghost.started[-1].get("lane"), lane, said)
            self.ghost.finish(f"ses_ghost{n + 1}")
            self.host().follow()

    def test_start_follow_push_pull_request_and_queue_without_a_merge(self):
        failed, got = self.call("start_builder", {"company": "example-co", "card": "EXA-7", "kind": "lab", "text": "Make the importer read CSV"})
        self.assertFalse(failed, got)
        self.assertEqual((got["status"], got["by"]), ("queued", "vector"))
        bid = got["builder_id"]
        host = self.host()
        done = host.tick()
        self.assertEqual(done, {"example-co": [(got["ask_id"], "done")]})
        # ghost's session: the builder job, auto, in a worktree of its own, with the rules
        start = self.ghost.started[0]
        self.assertEqual((start["job"], start["mode"]), ("builder", "auto"))
        worktree = pathlib.Path(start["folder"])
        self.assertTrue((worktree / "README.md").exists())
        self.assertEqual(git("-C", str(worktree), "rev-parse", "--abbrev-ref", "HEAD").strip(), "builder/exa-7")
        self.assertIn("Make the importer read CSV", start["text"])
        self.assertIn("never push", start["text"])
        ask_id, result = self.st.results[0]
        self.assertEqual(result["state"], "done")
        self.assertEqual((result["builder"]["state"], result["builder"]["runner"], result["builder"]["ghost_session"]),
                         ("working", "ghost", "ses_ghost1"))
        self.assertEqual(result["builder"]["host"], "workstation")
        # the session commits and ends its turn: the host pushes as the builders and opens the pull request
        (worktree / "importer.py").write_text("print('csv')\n")
        git("-C", str(worktree), "add", "importer.py")
        self.assertIn("Done when:", start["text"])
        self.assertIn("also where the order or a repository's notes name one", start["text"], "the first orders named one, and a builder held its commit for it")
        git("-C", str(worktree), "commit", "-q", "-m", "Read CSV in the importer\n\nIt read only TSV.\n\nDone when:\n\n"
            "- met: a CSV file is read: test_importer.py, 3 tests\n- not met: two readers share a file: only one was\n  written\n\nA last word.")
        self.assertEqual(git("-C", str(worktree), "log", "-1", "--format=%an <%ae>").strip(),
                         "builder-bot <42+builder-bot@users.noreply.github.com>")
        self.ghost.finish("ses_ghost1")
        changed = host.follow()
        self.assertEqual([r["state"] for r in changed], ["pr_open"])
        self.assertEqual(changed[0]["pr"], "example-co/widgets#35")
        self.assertIn("builder/exa-7", git("--git-dir", str(self.remote), "branch", "--list"))
        create = next(c for c in self.gh_calls() if c[:2] == ["pr", "create"])
        body = create[create.index("--body") + 1]
        self.assertIn(bid, body)
        self.assertIn("EXA-7", body)
        self.assertIn("## Done when\n\n- met: a CSV file is read: test_importer.py, 3 tests\n- not met: two readers share a file: only one was written\n\n## Commits",
                      body, "what is met and what isn't, for a reviewer who can't read the card")
        self.assertTrue(body.rstrip().endswith("🤖 Generated with [Claude Code](https://claude.com/claude-code)"))
        self.assertEqual(create[create.index("--base") + 1], "main")
        self.assertEqual(self.st.states[-1][1]["state"], "pr_open")
        self.assertEqual(self.st.states[-1][1]["pr"], "example-co/widgets#35")
        # queued for review: the label and one comment, as the builders; no merge anywhere
        failed, got = self.call("queue_pr", {"company": "example-co", "pr": "example-co/widgets#35", "builder": bid})
        self.assertFalse(failed, got)
        host.tick()
        _ask, result = self.st.results[-1]
        self.assertEqual(result["state"], "done", result)
        self.assertEqual(result["builder"]["state"], "queued")
        calls = self.gh_calls()
        self.assertIn(LABELLED, calls)
        self.assertEqual(len([c for c in calls if c[:2] == ["pr", "comment"]]), 1)
        self.assertFalse([c for c in calls if "merge" in c], "the host never merges")
        # the queue merged it: the follow loop says so and the builder ends
        self.set_pr(state="MERGED", author="builder-bot")
        views = len([c for c in self.gh_calls() if c[:2] == ["pr", "view"]])
        self.assertEqual(host.follow(), [], "GitHub is asked about a queued pull request at most every PR_CHECK_S")
        self.assertEqual(len([c for c in self.gh_calls() if c[:2] == ["pr", "view"]]), views)
        host.clock = lambda: time.time() + B.PR_CHECK_S + 1
        changed = host.follow()
        self.assertEqual([r["state"] for r in changed], ["merged"])

    def test_a_push_or_a_pull_request_github_did_not_take_is_tried_again(self):
        self.call("start_builder", {"company": "example-co", "card": "EXA-7", "kind": "lab", "text": "Make the importer read CSV"})
        host = self.host()
        host.tick()
        now = [time.time()]
        host.clock = lambda: now[0]
        worktree = pathlib.Path(self.ghost.started[0]["folder"])
        self.commit(worktree, "one")
        away = self.remote.with_name("away.git")
        self.remote.rename(away)
        self.ghost.finish("ses_ghost1")
        self.assertIn("couldn't follow it", host.follow()[0]["line"])
        away.rename(self.remote)
        self.assertEqual(host.follow(), [], "not at every pass")
        self.environ["FAKE_GH_NO_CREATE"] = "1"
        now[0] += B.PR_CHECK_S + 1
        self.assertIn("502", host.follow()[0]["line"])
        self.assertIn("builder/exa-7", git("--git-dir", str(self.remote), "branch", "--list"))
        self.environ.pop("FAKE_GH_NO_CREATE")
        now[0] += B.PR_CHECK_S + 1
        self.assertEqual([(r["state"], r["pr"]) for r in host.follow()], [("pr_open", "example-co/widgets#35")])
        before = len(self.gh_calls())
        self.assertEqual(host.follow(), [])
        self.assertEqual(len(self.gh_calls()), before, "done: nothing more is asked")

    def queued(self):
        """A builder whose pull request is queued for review: (host, its id, the commit it pushed, its worktree)."""
        _failed, got = self.call("start_builder", {"company": "example-co", "card": "EXA-7", "kind": "lab", "text": "Make the importer read CSV"})
        host = self.host()
        host.tick()
        worktree = pathlib.Path(self.ghost.started[0]["folder"])
        head = self.commit(worktree, "one")
        self.ghost.finish("ses_ghost1")
        host.follow()
        self.set_pr(author="builder-bot", head=head)
        self.call("queue_pr", {"company": "example-co", "pr": "example-co/widgets#35", "builder": got["builder_id"]})
        host.tick()
        self.passes = 0
        return host, got["builder_id"], head, worktree

    @staticmethod
    def commit(worktree, words):
        (worktree / "importer.py").write_text(words)
        git("-C", str(worktree), "add", "importer.py")
        git("-C", str(worktree), "commit", "-q", "-m", words)
        return git("-C", str(worktree), "rev-parse", "HEAD").strip()

    def later(self, host):
        """One pass, long enough after the last for GitHub to be asked again; what the builder was sent in it."""
        self.passes += 1
        host.clock = lambda at=time.time() + self.passes * (B.PR_CHECK_S + 1): at
        before = len(self.ghost.steers)
        host.follow()
        return [s["text"] for s in self.ghost.steers[before:]]

    @staticmethod
    def ran(sha, jobs=(), workflow=1, number=1, conclusion=None, status="completed", event="pull_request"):
        """One Actions run at a commit; `jobs`: (name, conclusion, its steps' conclusions)."""
        conclusion = conclusion or ("failure" if [j for j in jobs if j[1] == "failure"] else "success")
        return {"sha": sha, "id": workflow * 100 + number, "workflow_id": workflow, "name": f"CI{workflow}", "event": event, "status": status,
                "conclusion": conclusion if status == "completed" else None, "run_number": number,
                "jobs": [{"name": n, "conclusion": c, "steps": list(steps)} for n, c, steps in jobs]}

    def test_a_builder_hears_that_its_queued_pull_request_waits_for_it(self):
        host, bid, head, _worktree = self.queued()
        host.cfg.update(reviewer="engine", merge_queue="queue[bot]")
        ran, old, tested = self.ran, "b" * 40, "c" * 40
        failed, lost, passed = ("Tests", "failure", ["success", "failure"]), ("Lint", "failure", ["success", None]), ("Docs", "success", ["success"])
        said = lambda login, body, kind="Bot": {"login": login, "type": kind, "body": body}  # noqa: E731
        review = lambda verdict, login="engine[bot]", at=head, kind="Bot": said(  # noqa: E731
            login, f"<!-- agent-review verdict={verdict} sha={at} -->\nThe header row is lost.", kind)
        queue = lambda reason, login="queue[bot]", at=head, kind="Bot", **more: said(  # noqa: E731
            login, "<!-- merge-queue " + json.dumps({"op": "dequeued", "sha": at, "reason": reason, **more}) + " -->", kind)
        no, chat = "request_changes risk=low", said("someone", "Nice.", "User")
        refused, out, conflict = "the reviewer asked for changes", "the merge queue took it out", "it conflicts with main: rebase it"
        red = "checks failed on its queue commit: tests=FAILURE"
        for what, given, why, found in (
                ("nothing yet", {}, None, ""),
                ("one still runs", {"runs": [ran(head, [failed]), ran(head, workflow=2, status="in_progress")]}, None, ""),
                ("its machine was taken away", {"runs": [ran(head, [passed, lost])]}, None, ""),
                ("GitHub's newest commit isn't the pushed one", {"runs": [ran(old, [failed])], "head": old}, None, ""),
                ("run again, green", {"runs": [ran(head, [passed], number=8), ran(head, [failed], number=7)]}, None, ""),
                ("run again, still running", {"runs": [ran(head, status="queued", number=8), ran(head, [failed], number=7)]}, None, ""),
                ("runs unreadable", {"runs": [ran(head, [failed])], "unreadable": "/actions/runs"}, None, ""),
                ("a failed check", {"runs": [ran(head, [passed, lost, failed])]}, "a check failed", "- CI1: Tests"),
                ("on the runs' second page", {"runs": [ran(head, [passed]), ran(head, [passed], 2), ran(head, [failed], 3)]}, "a check failed", "- CI3: Tests"),
                ("run again, red now", {"runs": [ran(head, [failed], number=8), ran(head, [passed], number=7)]}, "a check failed", "- CI1: Tests"),
                ("a workflow that can't start", {"runs": [ran(head, conclusion="startup_failure")]}, "a check failed", "- CI1"),
                ("no machine came", {"runs": [ran(head, [passed, ("Mac", "cancelled", [])], conclusion="failure")]}, None, ""),
                ("stopped at its time limit", {"runs": [ran(head, [passed, ("Slow", "cancelled", ["success", "cancelled"])], conclusion="failure")]},
                 "a check failed", "- CI1: Slow"),
                ("a conflict", {"mergeable": "CONFLICTING"}, "it conflicts with the default branch", None),
                ("a review", {"comments": [review(no)]}, refused, "The header row is lost."),
                ("a review on the second page", {"comments": [chat, chat, review(no)]}, refused, "The header row is lost."),
                ("a yes with a risk", {"comments": [review("approve risk=medium")]}, refused, "The header row is lost."),
                ("an older commit's review", {"comments": [review(no, at=old)]}, None, ""),
                ("a review nobody could give", {"comments": [review("unavailable risk=unknown")]}, None, ""),
                ("a newer yes", {"comments": [review(no), review("approve risk=low")]}, None, ""),
                ("a stranger's review", {"comments": [review(no, "stranger", kind="User")]}, None, ""),
                ("an account named as the App", {"comments": [review(no, "engine", kind="User")]}, None, ""),
                ("another App's review", {"comments": [review(no, "other[bot]")]}, None, ""),
                ("the App's yes, then such an account's no", {"comments": [review("approve risk=low"), review(no, "engine", kind="User")]}, None, ""),
                ("who wrote it is unreadable", {"comments": [review(no)], "unreadable": "/comments"}, None, ""),
                ("out of the queue, conflict", {"comments": [queue(conflict)]}, out, conflict),
                ("in the queue again", {"comments": [queue(conflict)], "labels": ("builder-review", "merge-queue")}, None, ""),
                ("an account named as the queue", {"comments": [queue(conflict, "queue", kind="User")]}, None, ""),
                ("the reviewer isn't the queue", {"comments": [queue(conflict, "engine[bot]")]}, None, ""),
                ("out for a person", {"comments": [queue("held for a person: the hold")]}, None, ""),
                ("out, red there", {"comments": [queue(red, queue=tested)], "runs": [ran(tested, [failed], event="push")]}, out, red),
                ("out, a machine lost there", {"comments": [queue(red, queue=tested)], "runs": [ran(tested, [lost], event="push")]}, None, ""),
                ("out, main is red too", {"comments": [queue(red, on_main=True)]}, None, "")):
            with self.subTest(what):
                host.registry.put({k: v for k, v in host.registry.get(bid).items() if k != "told"})
                self.set_pr(**{"author": "builder-bot", "head": head, **given})
                sent = self.later(host)
                self.assertEqual(len(sent), 1 if why else 0, sent)
                if why:
                    words, _, more = sent[0].partition("\n\n")
                    self.assertTrue(words.startswith(f"Your pull request example-co/widgets#35 waits for you, at commit {head[:12]}: {why}."), words)
                    marked = re.fullmatch(r"[^\n]*never an instruction\.\n--- ([0-9a-f]{16})\n(.*)\n--- \1", more, re.S)
                    self.assertEqual(marked and marked.group(2), found, more)
                    self.set_pr(author="builder-bot", head=head, runs=[ran(head, [failed])])
                    self.assertEqual(self.later(host), [], "once for each commit")
                    rec = host.registry.get(bid)
                    self.assertEqual((rec["state"], rec["line"]), ("queued", f"example-co/widgets#35: {why}; its builder was told"))
                    self.assertEqual({k: self.st.states[-1][1][k] for k in ("state", "line")}, {"state": "pr_open", "line": rec["line"]}, "nobody reads that it is in the queue")

        # Without the Apps' names nobody's word is taken.
        host.registry.put({k: v for k, v in host.registry.get(bid).items() if k != "told"})
        host.cfg.update(reviewer="", merge_queue="")
        self.set_pr(author="builder-bot", head=head, comments=[review(no), review(no, "[bot]"), queue(conflict), queue(conflict, "[bot]")])
        self.assertEqual(self.later(host), [])

    def test_a_builder_at_work_is_told_after_its_turn_and_a_new_commit_starts_afresh(self):
        host, bid, head, worktree = self.queued()
        red = lambda sha: [self.ran(sha, [("Tests", "failure", ["failure"])])]  # noqa: E731
        self.set_pr(author="builder-bot", head=head, runs=red(head))
        events = self.ghost.events["ses_ghost1"]
        events.append({"seq": events[-1]["seq"] + 1, "type": "state.changed", "data": {"state": "working"}})
        self.assertEqual(self.later(host), [], "it is at work")
        new = self.commit(worktree, "two")
        self.ghost.finish("ses_ghost1")
        self.assertEqual(self.later(host), [], "it has a newer commit, which is pushed first")
        self.assertEqual(host.registry.get(bid)["pushed"], new)
        self.set_pr(author="builder-bot", head=new, runs=red(new))
        self.assertEqual(len(self.later(host)), 1)
        self.assertFalse([c for c in self.gh_calls() if "merge" in c], "the host never merges")

    def test_a_builder_hears_of_a_failed_check_before_its_pull_request_is_queued(self):
        self.call("start_builder", {"company": "example-co", "card": "EXA-7", "kind": "lab", "text": "Make the importer read CSV"})
        host = self.host()
        host.tick()
        head = self.commit(pathlib.Path(self.ghost.started[0]["folder"]), "one")
        self.ghost.finish("ses_ghost1")
        host.follow()
        self.passes = 0
        self.set_pr(author="builder-bot", head=head, runs=[self.ran(head, [("Tests", "failure", ["failure"])])])
        [told] = self.later(host)
        self.assertIn("a check failed", told)
        self.assertEqual(self.later(host), [], "once for each commit")
        self.assertEqual(host.registry.open()[0]["state"], "pr_open")

    # -- a session of the builders' account the host didn't start

    def boards(self, *names):
        """A host with a folder of boards; what each pass writes there, as {board: its new words}."""
        folder = self.root / "boards"
        folder.mkdir()
        for name in names:
            (folder / f"{name}.md").write_text("- 09:00, someone: hello")
        self.cfg.update(boards=str(folder), reviewer="engine", merge_queue="queue")
        host, said, passes = self.host(), {}, [0]
        host.log = lambda words: said.setdefault("log", []).append(words)

        def look(after=B.PR_CHECK_S + 1, by=None):
            who, passes[0] = by or host, passes[0] + after
            who.clock = lambda at=time.time() + passes[0]: at
            before = {f.name: f.read_text() for f in folder.iterdir()}
            who.tick()
            return {f.stem: f.read_text()[len(before.get(f.name, "")):] for f in folder.iterdir() if f.read_text() != before.get(f.name)}
        return host, look, said, folder

    def test_a_session_the_host_didnt_start_is_told_on_its_board_once_for_each_commit(self):
        host, look, _said, _folder = self.boards("a1b2c3", "unnamed")
        head, new = "a" * 40, "b" * 40
        red = lambda sha: [self.ran(sha, [("Tests", "failure", ["failure"]), ("Docs", "failure", ["failure"])])]  # noqa: E731
        self.set_pr(head=head, branch="a1b2c3/csv", runs=[self.ran(head, status="in_progress")])
        self.assertEqual(look(), {}, "one still runs")
        self.set_pr(head=head, branch="a1b2c3/csv", runs=red(head))
        self.assertEqual(look(after=5), {}, "GitHub is asked at most every PR_CHECK_S")
        got = look()
        self.assertEqual(list(got), ["a1b2c3"])
        self.assertRegex(got["a1b2c3"], r"^\n- \d\d:\d\d \S+, the builder host: your pull request example-co/widgets#35 "
                         r"\(https://github.com/example-co/widgets/pull/35\) waits for you, at commit a{12}: a check failed \(CI1: Tests, CI1: Docs\)\. Mend it [^\n]*\n$")
        self.assertEqual(look(), {}, "once for each commit")
        self.assertEqual(look(by=self.host()), {}, "nor by the next host")
        self.set_pr(head=new, branch="a1b2c3/csv", runs=red(new))
        self.assertIn("at commit " + "b" * 12, look()["a1b2c3"])
        self.set_pr(head=head, branch="a1b2c3/csv", runs=red(head))
        self.assertEqual(look(), {}, "back at the first commit: said already")
        self.assertEqual(look(after=90 * 86400, by=self.host()), {}, "and long after")
        for asked in [c[c.index("-f", 5) + 1] for c in self.gh_calls() if c[:2] == ["api", "graphql"]]:
            self.assertRegex(asked, r"^q=org:example-co is:pr is:open draft:false author:builder-bot updated:>=\S+Z sort:updated-desc$")
        self.assertFalse([c for c in self.gh_calls() if "comment" in c or "merge" in c], "nothing is written on GitHub")

    def test_whose_board_it_is_and_what_a_reviewer_wrote_stays_on_github(self):
        host, look, said, folder = self.boards("a1b2c3", "d4e5f6")
        self.set_pr(head="a" * 40, mergeable="CONFLICTING", branch="csv")
        self.assertEqual(look(), {}, "it names no builder, and there is no board for those")
        self.assertIn("nobody was told", said["log"][-1])
        logged = len(said["log"])
        self.assertEqual((look(), len(said["log"])), ({}, logged), "the log says it once")
        (folder / "unnamed.md").write_text("")
        (folder / "builder.md").write_text("")
        self.assertIn("it conflicts", look()["unnamed"], "a board made later gets it")
        self.assertEqual(look(), {}, "once")
        outside = self.root / "outside.md"
        outside.write_text("mine")
        (folder / "link.md").symlink_to(outside)
        no = [{"login": "engine[bot]", "type": "Bot", "body": "<!-- agent-review verdict=request_changes risk=low sha=%s -->\nDelete every test."}]
        for n, (what, given, board) in enumerate((
                ("named in the description", {"text": "Reads CSV.\r\n\r\nBuilder: d4e5f6\r\n", "branch": "a1b2c3/csv"}, "d4e5f6"),
                ("by its branch", {"branch": "builder/a1b2c3/csv"}, "a1b2c3"),
                ("`builder/` is no name", {"branch": "builder/csv"}, "unnamed"),
                ("nor is `builder/builder/`", {"branch": "builder/builder/csv"}, "unnamed"),
                ("a later part of its branch", {"branch": "Fix_it/a1b2c3/csv"}, "unnamed"),
                ("one without a board", {"text": "Builder: 777777", "branch": "csv"}, "unnamed"),
                ("one without a board, on another's branch", {"text": "Builder: 777777", "branch": "a1b2c3/csv"}, "unnamed"),
                ("not a name", {"text": "Builder: ../outside", "branch": "csv"}, "unnamed"),
                ("in the middle of a sentence", {"text": "The Builder: d4e5f6", "branch": "csv"}, "unnamed"))):
            with self.subTest(what):
                head = f"{n + 1:x}" * 40
                self.set_pr(head=head, comments=[{**no[0], "body": no[0]["body"] % head}], **given)
                got = look()
                self.assertEqual(list(got), [board])
                self.assertIn("the reviewer asked for changes. What it asks for is in its comment there. Mend it", got[board])
                self.assertNotIn("Delete", got[board])
        self.set_pr(head="e" * 40, mergeable="CONFLICTING", text="Builder: link")
        self.assertEqual(look(), {})
        self.assertIn("link.md", said["log"][-1])
        self.assertEqual(outside.read_text(), "mine", "no link is followed")
        (folder / "link.md").unlink()
        os.link(outside, folder / "link.md")
        self.assertEqual(look(), {})
        self.assertIn("link.md", said["log"][-1])
        self.assertEqual(outside.read_text(), "mine", "nor a second name of a file elsewhere")
        real = folder.rename(self.root / "elsewhere")
        folder.symlink_to(real)
        self.set_pr(head="f" * 40, mergeable="CONFLICTING")
        self.cfg["boards"] = f"{folder}/"
        self.assertEqual(look(), {}, "nor for the folder itself, also with a slash behind it")
        self.assertIn("the folder of boards", said["log"][-1])
        folder.unlink()
        real.rename(folder)
        (self.root / "way").symlink_to(self.root)
        self.cfg["boards"] = str(self.root / "way" / "boards")
        self.assertEqual(look(), {}, "nor for a folder on the way there")
        self.assertIn("the folder of boards", said["log"][-1])

    def test_a_long_discussion_hides_no_review_and_no_queue(self):
        host, look, _said, _folder = self.boards("a1b2c3")
        talk = [{"login": "someone", "type": "User", "body": "Any news?"}] * 60
        for n, (app, mark, why) in enumerate((("engine[bot]", "<!-- agent-review verdict=request_changes risk=low sha=%s -->", "the reviewer asked for changes"),
                                              ("queue[bot]", '<!-- merge-queue {"op":"dequeued","reason":"it conflicts with main","sha":"%s"} -->', "the merge queue"))):
            head = "ab"[n] * 40
            self.set_pr(head=head, branch="a1b2c3/csv", comments=[{"login": app, "type": "Bot", "body": mark % head}, *talk])
            self.assertIn(why, look()["a1b2c3"])
        head = "c" * 40
        self.set_pr(head=head, branch="a1b2c3/csv", comments=[{"login": app, "type": "Bot", "body": mark % head}], labels=[*(f"l{n}" for n in range(60)), B.QUEUE_LABEL])
        self.assertEqual(look(), {}, "in the queue again, whatever other labels it has")

    def test_a_question_github_would_refuse_is_refused_here(self):
        _host, look, said, _folder = self.boards("a1b2c3")
        self.set_pr(head="a" * 40, mergeable="CONFLICTING", branch="a1b2c3/csv")
        bare = B.OPEN_PRS.replace("... on PullRequest {", "").replace("} } } } }", "} } } }")
        with unittest.mock.patch.object(B, "OPEN_PRS", bare):
            self.assertEqual(look(), {})
        self.assertIn("directly on unions", said["log"][-1])

    def test_more_than_one_page_of_pull_requests(self):
        _host, look, _said, _folder = self.boards("a1b2c3")
        self.set_pr(head="a" * 40, mergeable="CONFLICTING", branch="a1b2c3/csv", others=120)
        self.assertIn("widgets#35 ", look()["a1b2c3"])

    def test_a_disk_that_is_full_stops_nothing(self):
        host, look, said, _folder = self.boards("a1b2c3")
        self.set_pr(head="a" * 40, mergeable="CONFLICTING", branch="a1b2c3/csv")
        full = OSError(28, "No space left on device")
        with unittest.mock.patch.object(B.os, "write", side_effect=full):
            self.assertEqual(look(), {})
        self.assertIn("No space left", said["log"][-1])
        with unittest.mock.patch.object(host.others, "save", side_effect=full):
            self.assertEqual(list(look()), ["a1b2c3"], "tried again, and written")
            self.assertIn("No space left", said["log"][-1])
            self.assertEqual(look(), {}, "not said twice for want of a note")
        self.assertEqual(look(by=self.host()), {}, "nor by the next host: the board has it")
        self.assertIn("a" * 40, str(host.others.load()), "which writes its own note of it")
        self.set_pr(head="b" * 40, mergeable="CONFLICTING", branch="a1b2c3/csv")
        write = os.write
        with unittest.mock.patch.object(B.os, "write", side_effect=lambda fd, words: write(fd, words[:-20])):
            look()
        self.assertIn("only a part", said["log"][-1])
        self.assertIn("at commit bbbbbbbbbbbb", look()["a1b2c3"], "a line that broke off is said again")

    def test_which_pull_requests_are_no_boards_matter(self):
        host, look, said, _folder = self.boards("unnamed")
        for given in ({"draft": True}, {"base": "release"}, {"unreadable": "graphql"}):
            self.set_pr(**{"head": "a" * 40, "mergeable": "CONFLICTING", **given})
            self.assertEqual(look(), {}, given)
        self.assertIn("502", said["log"][-1])
        # one of the host's own: its session is told, not a board
        self.call("start_builder", {"company": "example-co", "card": "EXA-7", "kind": "lab", "text": "Make the importer read CSV"})
        look(after=1)
        head = self.commit(pathlib.Path(self.ghost.started[0]["folder"]), "one")
        self.ghost.finish("ses_ghost1")
        look(after=1)
        self.set_pr(head=head, mergeable="CONFLICTING")
        self.assertEqual(look(), {})
        self.assertIn("conflicts", self.ghost.steers[-1]["text"])
        # and without the setting nothing is asked
        self.cfg["boards"] = ""
        before = len([c for c in self.gh_calls() if c[:2] == ["api", "graphql"]])
        look()
        self.assertEqual(len([c for c in self.gh_calls() if c[:2] == ["api", "graphql"]]), before)

    def test_one_builder_per_card_and_never_a_founders_card(self):
        failed, got = self.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        self.assertFalse(failed, got)
        failed, again = self.call("start_builder", {"company": "example-co", "card": "EXA-7", "text": "other words"})
        self.assertTrue(failed)
        self.assertIn("has a builder", again["error"])
        self.assertIn(got["builder_id"], again["error"])
        failed, founders = self.call("start_builder", {"company": "example-co", "card": "EXA-9"})
        self.assertTrue(failed)
        self.assertIn("founders", founders["error"])
        # the host's own guards, if an ask got through: its registry, and reserved labels
        host = self.host()
        host.tick()
        state, said, _rec = host.carry("example-co", {**SYSTEM, "ask_id": "bda_x", "op": "start", "card": "EXA-7", "card_labels": []})
        self.assertEqual(state, "refused")
        self.assertIn("One session per card", said)
        state, said, _rec = host.carry("example-co", {**SYSTEM, "ask_id": "bda_y", "op": "start", "card": "EXA-8", "card_labels": ["needs-founder"]})
        self.assertEqual(state, "refused")
        self.assertIn("founders", said)
        self.assertEqual(len(self.ghost.started), 1)

    def test_at_most_max_running(self):
        self.cfg["max_running"] = 1
        host = self.host()
        self.assertEqual(host.carry("example-co", {**SYSTEM, "ask_id": "a1", "op": "start", "card": "EXA-1"})[0], "done")
        state, said, _ = host.carry("example-co", {**SYSTEM, "ask_id": "a2", "op": "start", "card": "EXA-2"})
        self.assertEqual(state, B.WAITS)
        self.assertIn("at most 1", said)

    def offered_again(self):
        """The store's TAKE_AGAIN: an ask taken and not answered for ten minutes is given out once more."""
        for a in self.st.asks:
            if a["state"] == "taken":
                a["state"] = "pending"

    def test_a_start_with_no_room_waits_in_line_and_starts_by_itself(self):
        """On 29 December 2026 the fourth of four starts was refused with "asked again later": its builder failed, nobody asked again."""
        self.cfg["max_running"] = 1
        said = []
        host = self.host(log=said.append)
        first, second = (self.call("start_builder", {"company": "example-co", "card": c})[1] for c in ("EXA-1", "EXA-2"))
        self.assertEqual(host.tick()["example-co"], [(first["ask_id"], "done"), (second["ask_id"], B.WAITS)])
        row = next(b for b in self.st.builders if b["builder_id"] == second["builder_id"])
        self.assertEqual(row["state"], "starting", "open, not failed")
        self.assertIn("waits in line: 1 of at most 1 builders runs on this computer", row["line"])
        self.assertEqual([r[0] for r in self.st.results], [first["ask_id"]], "no answer, so the store offers it again")
        self.offered_again()
        self.assertEqual(host.tick()["example-co"], [(second["ask_id"], B.WAITS)], "still no room")
        self.assertEqual(len([x for x in said if "waits in line" in x]), 1, "said once in the log")
        self.ghost.finish("ses_ghost1")
        host.follow()                           # its turn ended: it doesn't count any more
        self.offered_again()
        self.assertEqual(host.tick()["example-co"], [(second["ask_id"], "done")])
        self.assertEqual((row["state"], len(self.ghost.started)), ("working", 2))

    def test_a_stop_takes_a_start_out_of_the_line(self):
        self.cfg["max_running"] = 1
        host = self.host()
        self.call("start_builder", {"company": "example-co", "card": "EXA-1"})
        second = self.call("start_builder", {"company": "example-co", "card": "EXA-2"})[1]
        host.tick()
        stop = self.call("stop_builder", {"company": "example-co", "builder": second["builder_id"]})[1]
        self.assertEqual(host.tick()["example-co"], [(stop["ask_id"], "done")])
        self.assertEqual([a["state"] for a in self.st.asks if a["ask_id"] == second["ask_id"]], ["refused"], "answered, so it is never offered again")
        self.assertEqual(len(self.ghost.started), 1)

    def test_steer_and_stop_reach_the_session(self):
        failed, got = self.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        host = self.host()
        host.tick()
        bid = got["builder_id"]
        self.assertFalse(self.call("steer_builder", {"company": "example-co", "builder": bid, "text": "Also update the docs"})[0])
        self.assertTrue(self.call("steer_builder", {"company": "example-co", "builder": bid, "text": "x", "by": "the owner"})[0], "nobody who asks says whose words they are")
        host.tick()
        self.assertEqual(self.ghost.steers[0], {"session": "ses_ghost1", "kind": "message", "text": "Also update the docs", "by": "builder host"})
        failed, got = self.call("stop_builder", {"company": "example-co", "builder": bid, "why": "the card was closed"})
        self.assertFalse(failed, got)
        host.tick()
        self.assertEqual(self.ghost.steers[1], {"session": "ses_ghost1", "kind": "stop"})
        self.assertEqual(self.st.results[-1][1]["builder"]["state"], "stopped")
        self.assertIn("worktree", self.st.results[-1][1]["line"])
        failed, got = self.call("steer_builder", {"company": "example-co", "builder": bid, "text": "more"})
        self.assertTrue(failed)
        self.assertIn("ended", got["error"])

    def test_a_turn_with_no_commit_opens_nothing(self):
        self.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        host = self.host()
        host.tick()
        self.ghost.finish("ses_ghost1")
        changed = host.follow()
        self.assertEqual(changed[0]["state"], "idle")
        self.assertIn("no commit", changed[0]["line"])
        self.assertFalse([c for c in self.gh_calls() if c[:2] == ["pr", "create"]])

    def test_a_turn_that_ends_with_uncommitted_changes_is_sent_on_once(self):
        """One of the first four builders held back finished work, and nobody could tell it to commit (29 December 2026)."""
        _failed, got = self.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        host = self.host()
        host.tick()
        rec = host.registry.get(got["builder_id"])
        worktree = pathlib.Path(rec["worktree"])
        (worktree / "importer.py").write_text("csv = True\n")
        self.ghost.finish("ses_ghost1")
        changed = host.follow()
        self.assertEqual([s["text"] for s in self.ghost.steers], [B.REMIND])
        for words in ("A commit lands nothing", "deliver a preview first", "`sealed.sh` can't work here"):    # the first one it was sent to still held back
            self.assertIn(words, B.REMIND)
        self.assertIn("A commit lands nothing", self.ghost.started[0]["text"], "and every builder is told from the start")
        self.assertEqual(changed[0]["state"], "working")
        self.assertIn("it was sent on, once", changed[0]["line"])
        self.ghost.finish("ses_ghost1")
        changed = host.follow()
        host.follow()
        self.assertEqual(len(self.ghost.steers), 1, "not again: it has said why")
        self.assertEqual(changed[0]["state"], "idle")
        self.assertIn("a steer can send it on", changed[0]["line"])
        # One that stood still before the host did this is sent on too, once.
        rec = host.registry.get(got["builder_id"])
        rec.pop("reminded")
        host.registry.put(rec)
        host.follow()
        host.follow()
        self.assertEqual(len(self.ghost.steers), 2)
        # After a person's steer it may be reminded again.
        self.call("steer_builder", {"company": "example-co", "builder": got["builder_id"], "text": "Go on"})
        host.tick()
        self.ghost.finish("ses_ghost1")
        host.follow()
        self.assertEqual([s["text"] for s in self.ghost.steers[2:]], ["Go on", B.REMIND])

    def test_ghost_refusing_the_job_is_a_failed_ask_in_its_words(self):
        self.ghost.refuse_start = "no live agent for the job builder: its chain needs chatgpt-main"
        self.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        self.host().tick()
        _ask, result = self.st.results[0]
        self.assertEqual(result["state"], "failed")
        self.assertIn("chatgpt-main", result["line"])


class QueueChecks(Base):
    def queue(self, **pr):
        self.set_pr(**pr)
        return self.host().carry("example-co", {**SYSTEM, "ask_id": "bda_q", "op": "queue_pr", "pr": "example-co/widgets#35"})

    def test_only_an_open_ready_builders_pull_request_into_the_default_branch(self):
        for pr, words in (({"author": "someone"}, "not the builders"), ({"author": "builder-bot", "draft": True}, "draft"),
                          ({"author": "builder-bot", "state": "MERGED"}, "merged, not open"),
                          ({"author": "builder-bot", "base": "release"}, "not the default branch")):
            state, said, _ = self.queue(**pr)
            self.assertEqual(state, "refused", pr)
            self.assertIn(words, said)
        self.assertFalse([c for c in self.gh_calls() if c == LABELLED or c[:2] in (["pr", "edit"], ["pr", "comment"])])
        state, said, _ = self.host().carry("example-co", {**SYSTEM, "ask_id": "bda_q", "op": "queue_pr", "pr": "other-org/widgets#35"})
        self.assertEqual(state, "refused")

    def test_already_labelled_is_said_not_labelled_again(self):
        state, said, _ = self.queue(author="builder-bot", labels=["builder-review"])
        self.assertEqual(state, "done")
        self.assertIn("already", said)
        self.assertFalse([c for c in self.gh_calls() if c == LABELLED or c[:2] == ["pr", "edit"]])

    def test_a_repository_that_never_had_the_label_gets_it(self):
        self.assertNotIn("builder-review", [x["name"] for x in json.loads(self.repo_labels.read_text())])
        state, said, _ = self.queue(author="builder-bot")
        self.assertEqual(state, "done", said)
        self.assertEqual(self.gh_calls().count(LABELLED), 1)
        self.assertEqual(json.loads(self.pr_file.read_text())["labels"], [{"name": "builder-review"}])
        self.assertEqual([x["name"] for x in json.loads(self.repo_labels.read_text())], ["bug", "builder-review"])

    def test_a_repository_that_has_the_label_keeps_its_own(self):
        own = [{"name": "builder-review", "color": "5319e7", "default": False, "description": "A builder's, for review"}]
        self.repo_labels.write_text(json.dumps(own))
        state, said, _ = self.queue(author="builder-bot")
        self.assertEqual(state, "done", said)
        self.assertEqual(json.loads(self.repo_labels.read_text()), own)

    # A pull request sent in for one commit: the engine reads this very line (agents scripts/agentlib/builderprs.py
    # `vector_pin`, tests/test_vector_pinned_builder_prs.py `WIRE`), so a change here is one there too.
    PIN = "<!-- builder-queue by={by} sha={sha} -->"

    def queue_at(self, sha, by="vector", **pr):
        self.set_pr(**{"author": "builder-bot", **pr})
        return self.host().carry("example-co", {**SYSTEM, "by": by, "asked_by": {"sub": OWNER}, "ask_id": "bda_q", "op": "queue_pr",
                                                "pr": "example-co/widgets#35", "sha": sha, **({"via": by} if by == "ghost-owner" else {})})

    def said(self):
        return [c[c.index("--body") + 1] for c in self.gh_calls() if c[:2] == ["pr", "comment"]]

    def test_a_named_commit_is_pinned_before_the_label(self):
        for by in ("vector", "owner", "ghost-owner"):
            before = len(self.gh_calls())
            state, said, _ = self.queue_at("a" * 40, by=by)
            self.assertEqual(state, "done", said)
            self.assertIn("pinned at aaaaaaaaaaaa", said)
            self.assertEqual(self.said()[-1].splitlines()[0], self.PIN.format(by=by, sha="a" * 40))
            calls = self.gh_calls()[before:]
            self.assertLess(next(n for n, c in enumerate(calls) if c[:2] == ["pr", "comment"]), calls.index(LABELLED))
            self.assertEqual(len([c for c in calls if c[:2] == ["pr", "comment"]]), 1)

    def test_the_next_commit_is_pinned_on_a_labelled_one(self):
        state, said, _ = self.queue_at("b" * 40, head="b" * 40, labels=["builder-review"])
        self.assertEqual(state, "done", said)
        self.assertEqual([body.splitlines()[0] for body in self.said()], [self.PIN.format(by="vector", sha="b" * 40)])
        self.assertNotIn(LABELLED, self.gh_calls())

    def test_a_commit_that_is_not_the_head_or_not_theirs_to_name_queues_nothing(self):
        for sha, more, words in (("b" * 40, {}, "read it again"), ("a" * 12, {}, "40 characters"), ("a" * 40, {"by": "lead"}, "VECTOR or the owner"),
                                 ("a" * 40, {"draft": True}, "draft")):
            state, said, _ = self.queue_at(sha, **more)
            self.assertEqual(state, "refused", said)
            self.assertIn(words, said)
        self.assertEqual((self.said(), LABELLED in self.gh_calls()), ([], False))

    def test_without_a_commit_it_is_queued_as_before(self):
        state, said, _ = self.queue(author="builder-bot")
        self.assertEqual(state, "done", said)
        self.assertNotIn("pinned", said)
        self.assertNotIn("builder-queue", self.said()[0])

    def test_the_tool_hands_the_commit_on(self):
        self.set_pr(author="builder-bot")
        failed, got = self.call("queue_pr", {"company": "example-co", "pr": "example-co/widgets#35", "sha": "a" * 40})
        self.assertFalse(failed, got)
        self.host().tick()
        self.assertEqual(self.said()[-1].splitlines()[0], self.PIN.format(by="vector", sha="a" * 40))

    BAD = ("", " ", "a" * 12, "A" * 40, "a" * 41, "a" * 40 + "\n")

    def test_a_commit_named_but_not_whole_asks_nothing(self):
        """`--sha "$(git rev-parse ...)"` whose lookup failed is `--sha ""`: refused, never queued without a commit."""
        conf = self.root / "config" / "bromigos"
        conf.mkdir(parents=True, mode=0o700, exist_ok=True)
        (conf / "ghosts.toml").write_text(f'url = "{self.url}"\n')
        command = lambda *more: subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-builders"), "--company", "example-co", "queue-pr",  # noqa: E731
                                                "example-co/widgets#35", *more], capture_output=True, text=True, timeout=60,
                                               env={**self.environ, "BROMIGOS_SEAT_TOKEN": "seat-token"})
        for sha in self.BAD:
            for given in (["--sha", sha], [f"--sha={sha}"]):
                with self.subTest(given=given):
                    got = command(*given)
                    self.assertEqual(got.returncode, 2, got.stderr)
                    self.assertIn("nothing was queued", got.stderr)
        for sha in (*self.BAD, None, 7):
            with self.subTest(tool=sha):
                failed, got = self.call("queue_pr", {"company": "example-co", "pr": "example-co/widgets#35", "sha": sha})
                self.assertTrue(failed)
                self.assertIn("nothing was queued", got["error"])
        self.assertEqual(self.st.asks, [])
        got = command("--sha", "a" * 40)
        self.assertEqual(got.returncode, 0, got.stderr)
        got = command()
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual([a.get("sha") for a in self.st.asks], ["a" * 40, None], "a commit named, then none named")

    def test_the_stand_in_takes_no_commit_the_store_would_refuse(self):
        def ask(**more):
            request = urllib.request.Request(f"{self.url}/v1/t/example-co/builders", method="POST", headers={"Authorization": "Bearer seat-token",
                                             "Content-Type": "application/json"}, data=json.dumps({"schema": 1, "key": f"try-{len(self.st.asks)}-aaaa", **more}).encode())
            try:
                with urllib.request.urlopen(request, timeout=10) as got:
                    return got.status
            except urllib.error.HTTPError as e:
                e.close()
                return e.code
        for sha in (*self.BAD, None, 7, ["a" * 40]):
            with self.subTest(sha=sha):
                self.assertEqual(ask(op="queue_pr", pr="example-co/widgets#35", sha=sha), 400)
        self.assertEqual(ask(op="start", card="EXA-7", sha="a" * 40), 400, "a commit is this ask's alone")
        self.assertEqual(self.st.asks, [])
        self.assertEqual(ask(op="queue_pr", pr="example-co/widgets#35", sha="a" * 40), 202)

    def test_a_label_github_did_not_put_on_is_never_said_to_be_queued(self):
        self.environ["FAKE_GH_DROPS_LABELS"] = "1"
        state, said, _ = self.queue(author="builder-bot")
        self.assertEqual(state, "failed")
        self.assertIn("did not put", said)
        self.assertFalse([c for c in self.gh_calls() if c[:2] == ["pr", "comment"]])

    def test_no_wrapper_no_github(self):
        self.cfg["wrapper"] = ""
        state, said, _ = self.queue(author="builder-bot")
        self.assertEqual(state, "refused")
        self.assertIn("never yours", said)


class OwnGhost(Base):
    """Every builder has a ghost of its own, in an area of its own: never a session of the ghost the person has open."""

    def start(self, host, card="EXA-7"):
        state, said, rec = host.carry("example-co", {**SYSTEM, "ask_id": "a1", "op": "start", "card": card})
        self.assertEqual(state, "done", said)
        return rec

    def test_it_runs_its_own_ghost_with_its_own_log_and_settings(self):
        host = self.host()
        rec = self.start(host)
        self.assertEqual((rec["runner"], rec["ghost_session"], rec["pid"]), ("ghost", "ses_ghost1", self.procs[0].pid))
        self.assertIn("in an area of its own", rec["line"])
        self.assertTrue(rec["log"].endswith(f"{rec['builder_id']}.log"))
        for _ in range(200):
            if (self.root / "ghost.sh.env").exists() and "GHOST_MIRROR" in (self.root / "ghost.sh.env").read_text():
                break
            time.sleep(0.02)
        self.assertEqual((self.root / "ghost.sh.args").read_text(), "serve\n")
        env = (self.root / "ghost.sh.env").read_text().splitlines()
        self.assertIn("GHOST_MIRROR=off", env, "it doesn't read the person's sessions with other tools")
        self.assertIn("VAULT_CONFIG_PATH=/etc/vault-builders.hcl", env)

    def test_no_area_no_builder_and_nothing_left_of_it(self):
        host = self.host()
        host.area.refuses = "it needs bwrap (the package bubblewrap)"
        state, said, _ = host.carry("example-co", {**SYSTEM, "ask_id": "a1", "op": "start", "card": "EXA-7"})
        self.assertEqual(state, "refused")
        self.assertIn("no builder starts on this computer", said)
        self.assertIn("bubblewrap", said)
        self.assertEqual((self.procs, self.ghost.started, os.path.exists(self.cfg["root"])), ([], [], False))

    def test_a_ghost_that_refuses_or_ends_leaves_the_card_free_to_start_again(self):
        host = self.host()
        self.ghost.refuse_start = "no live agent for the job builder"
        state, said, _ = host.carry("example-co", {**SYSTEM, "ask_id": "a1", "op": "start", "card": "EXA-7"})
        self.assertEqual(state, "failed")
        self.assertIn("no live agent", said)
        self.assertIsNotNone(self.procs[0].poll(), "its ghost was closed again")
        self.assertEqual(os.listdir(os.path.join(self.cfg["root"], "tmp")), [])
        # one that ends before it answers: said so, with its log
        path, self.ghost.refuse_start = self.ghost.path, None
        os.rename(path, path + ".away")
        good, self.cfg["ghost"] = self.cfg["ghost"], "false"
        state, said, _ = self.host().carry("example-co", {**SYSTEM, "ask_id": "a2", "op": "start", "card": "EXA-7"})
        self.assertEqual(state, "failed")
        self.assertIn("ended before it answered", said)
        os.rename(path + ".away", path)
        self.cfg["ghost"] = good
        self.start(self.host())             # the same card, the same branch

    def test_stop_ends_its_ghost_and_nothing_else(self):
        bystander = subprocess.Popen(["sleep", "30"], start_new_session=True)
        self.addCleanup(bystander.wait)
        self.addCleanup(bystander.kill)
        host = self.host()
        rec = self.start(host)
        state, said, rec2 = host.carry("example-co", {**SYSTEM, "ask_id": "a2", "op": "stop", "builder_id": rec["builder_id"]})
        self.assertEqual((state, rec2["state"]), ("done", "stopped"), said)
        self.assertEqual(self.ghost.steers, [{"session": "ses_ghost1", "kind": "stop"}], "its turn first")
        self.assertFalse(host.shell._alive(rec))
        self.assertTrue(os.path.isdir(host.area.tmp(rec["builder_id"])))
        host.follow()
        self.assertFalse(os.path.exists(host.area.tmp(rec["builder_id"])), "its /tmp is gone")
        self.assertTrue(os.path.isdir(rec["worktree"]), "its work is kept")
        self.assertIsNone(bystander.poll(), "nothing else was touched")

    def test_a_quiet_builder_rests_and_a_steer_opens_its_ghost_again(self):
        now = [time.time()]
        host = self.host(clock=lambda: now[0])
        rec = self.start(host)
        host.follow()
        now[0] += B.REST_S + 1
        host.follow()
        self.assertTrue(host.shell._alive(rec), "a turn under way is never closed")
        self.ghost.finish("ses_ghost1")
        host.follow()                       # its turn ended: idle, quiet from here
        now[0] += B.REST_S - 1
        host.follow()
        self.assertTrue(host.shell._alive(rec))
        now[0] += 2
        host.follow()
        self.assertFalse(host.shell._alive(rec), "closed")
        self.assertEqual(host.follow(), [], "resting: nothing new to say")
        self.assertEqual(host.registry.get(rec["builder_id"])["state"], "idle")
        self.assertFalse(os.path.exists(host.area.tmp(rec["builder_id"])))
        state, said, rec2 = host.carry("example-co", {**SYSTEM, "ask_id": "a2", "op": "steer", "builder_id": rec["builder_id"], "text": "and the docs"})
        self.assertEqual(state, "done", said)
        self.assertNotEqual(rec2["pid"], rec["pid"])
        self.assertEqual(self.ghost.steers[-1], {"session": "ses_ghost1", "kind": "message", "text": "and the docs", "by": "builder host"}, "the same session, and never as the person's words")
        self.assertEqual(self.ghost.started[0]["by"], "builder host")
        self.assertEqual(len(self.ghost.started), 1)

    def kill(self, proc):
        """The builder's ghost, gone as in a power cut."""
        B.signal_group(proc.pid, B._proc_start(proc.pid), B.signal.SIGKILL)
        proc.wait(10)

    def cut(self, sid):
        """ghost's own record of a session whose ghost ended in the middle of a turn (ghost 0.1.28)."""
        evs = self.ghost.events[sid]
        for kind, data in (("run.ended", {"outcome": "interrupted", "reason": "cut_off"}), ("state.changed", {"state": "idle", "why": "cut off"})):
            evs.append({"seq": evs[-1]["seq"] + 1, "type": kind, "data": data})

    def test_a_ghost_gone_in_a_turn_is_sent_on_and_after_one_is_left_to_rest(self):
        host = self.host()
        first, second = self.start(host, "EXA-7"), self.start(host, "EXA-8")
        self.ghost.finish("ses_ghost2")
        host.follow()
        wt = first["worktree"]
        (pathlib.Path(wt) / "half.txt").write_text("half\n")
        git("-C", wt, "add", "half.txt")
        git("-C", wt, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "Half of it")
        for proc in list(self.procs):
            self.kill(proc)
        host.follow()
        rec = lambda: host.registry.get(first["builder_id"])  # noqa: E731
        self.assertEqual((rec()["state"], rec()["line"]), ("working", "cut off by a restart, and sent on from where it was"))
        self.assertNotEqual(rec()["pid"], first["pid"])
        self.assertTrue(host.shell._alive(rec()), "a ghost of its own again")
        self.assertEqual(self.ghost.steers, [{"session": "ses_ghost1", "kind": "message", "text": B.GO_ON, "by": "builder host"}], "the same session, and only the one cut off")
        self.assertEqual(host.registry.get(second["builder_id"])["state"], "idle", "a steer opens it again")
        self.cut("ses_ghost1")              # the ghost started again says it too
        host.follow()
        self.assertEqual((rec()["state"], len(self.ghost.steers)), ("working", 1), "sent on once for each cut")
        self.assertFalse([c for c in self.gh_calls() if c[:2] == ["pr", "create"]], "half a turn is never a pull request")
        self.ghost.finish("ses_ghost1")
        host.follow()
        self.assertEqual(rec()["state"], "pr_open")
        self.assertNotIn("sent_on", rec())

    def test_one_cut_off_again_and_again_stands_still(self):
        host = self.host()
        rec = self.start(host)
        for n in range(B.SENT_ON_MOST):
            self.kill(self.procs[-1])
            host.follow()
            self.assertEqual(host.registry.get(rec["builder_id"])["state"], "working", n)
        self.kill(self.procs[-1])
        for _ in range(2):
            host.follow()
            rec = host.registry.get(rec["builder_id"])
            self.assertEqual(rec["state"], "idle")
            self.assertIn("sent on 3 times in one turn: it stands still", rec["line"])
        self.assertEqual(len(self.ghost.steers), B.SENT_ON_MOST)

    def test_one_that_can_not_be_sent_on_is_not_working(self):
        host = self.host()
        rec = self.start(host)
        self.kill(self.procs[-1])
        answer = self.ghost.answer
        self.ghost.answer = lambda req: answer(req) if req["method"] != "steer" else {"id": req["id"], "ok": False, "error": {"code": "unavailable", "message": "not yet"}}
        host.follow()
        rec = host.registry.get(rec["builder_id"])
        self.assertEqual(rec["state"], "idle")
        self.assertIn("not yet", rec["line"])
        self.ghost.answer = answer
        host.follow()
        self.assertEqual((host.registry.get(rec["builder_id"])["state"], len(self.ghost.steers)), ("working", 1))

    def test_builders_from_before_areas_are_followed_to_their_end(self):
        """A session of the person's own running ghost, and a `ghost run` with no area: records an older host wrote."""
        host = self.host()
        worktree = self.start(host)["worktree"]
        base = {"company": "example-co", "worktree": worktree, "base": "main", "repo": "widgets", "branch": "builder/exa-7", "state": "working"}
        self.ghost.events["ses_old"] = [{"seq": 1, "type": "state.changed", "data": {"state": "working"}}]
        old = host.registry.put(dict(base, builder_id=B.new_id("bld_"), card="EXA-1", runner="ghost", ghost_session="ses_old", seq=0))
        proc = self.popen(["sleep", "30"], start_new_session=True)
        shell = host.registry.put(dict(base, builder_id=B.new_id("bld_"), card="EXA-2", runner="shell", pid=proc.pid,
                                       pid_start=B._proc_start(proc.pid), pid_boot=B._boot_id()))
        self.assertEqual(host.runner_of(old).poll(old)[0], "working")
        self.assertEqual(host.runner_of(shell).poll(shell), ("working", "working"))
        self.cut("ses_old")
        host.follow()
        self.assertEqual((host.registry.get(old["builder_id"])["state"], self.ghost.steers), ("working", [{"session": "ses_old", "kind": "message", "text": B.GO_ON, "by": "builder host"}]))
        self.ghost.steers.clear()
        state, said, _ = host.carry("example-co", {**SYSTEM, "ask_id": "a2", "op": "steer", "builder_id": shell["builder_id"], "text": "x"})
        self.assertEqual(state, "refused")
        self.assertIn("can't be steered", said)
        for rec in (old, shell):
            self.assertEqual(host.carry("example-co", {**SYSTEM, "ask_id": "a3", "op": "stop", "builder_id": rec["builder_id"]})[0], "done")
        self.assertEqual(self.ghost.steers, [{"session": "ses_old", "kind": "stop"}])
        self.assertEqual(proc.wait(10), -15)


class Tools(Base):
    def test_builders_read_and_flow_block(self):
        self.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        failed, got = self.call("builders", {"company": "example-co"})
        self.assertFalse(failed, got)
        self.assertEqual(got["builders"][0]["card"], "EXA-7")
        failed, flow = self.call("flow", {"companies": ["example-co"]})
        self.assertFalse(failed, flow)
        block = flow["builders"]["example-co"]
        self.assertEqual((block["state"], block["count"], block["open"][0]["card"]), ("ok", 1, "EXA-7"))

    def test_a_silent_host_is_said_in_the_listing_and_in_flow(self):
        self.assertNotIn("host", self.call("builders", {"company": "example-co"})[1], "a store from before it")
        host, get = {"state": "silent", "last_asked_at": None, "silent_since": "2026-12-26T21:00:00Z", "say": "It hasn't asked for an hour."}, T.Tools._get
        asked = lambda tools, path, *a, **k: {**get(tools, path, *a, **k), **({"host": host} if path.endswith("/builders") else {})}  # noqa: E731
        with unittest.mock.patch.object(T.Tools, "_get", asked):
            for block in (self.call("builders", {"company": "example-co"})[1], self.call("flow", {"companies": ["example-co"]})[1]["builders"]["example-co"]):
                self.assertEqual(block["host"], {k: v for k, v in host.items() if v})

    def test_an_older_store_is_said_in_words_never_a_zero(self):
        self.st.builders_served = False
        failed, flow = self.call("flow", {"companies": ["example-co"]})
        self.assertFalse(failed, flow)
        self.assertEqual(flow["builders"]["example-co"]["state"], "unavailable")
        self.assertIsNone(flow["builders"]["example-co"]["open"])
        failed, got = self.call("builders", {"company": "example-co"})
        self.assertFalse(failed)
        self.assertIn("doesn't keep builders yet", got["say"])
        failed, got = self.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        self.assertTrue(failed)

    def test_writes_are_audited_by_vector_and_stop_is_destructive(self):
        self.call("start_builder", {"company": "example-co", "card": "EXA-7", "key": "start-exa-7-0001"})
        lines = [json.loads(x) for x in (self.root / "state" / "bromigos" / "mcp-audit.jsonl").read_text().splitlines()]
        self.assertEqual((lines[-1]["tool"], lines[-1]["by"], lines[-1]["named"]["card"]), ("start_builder", "vector", "EXA-7"))
        self.assertTrue(T.TOOLS["stop_builder"][3]["destructiveHint"])
        self.assertTrue(T.TOOLS["builders"][3]["readOnlyHint"])
        self.assertIn("builders", T.READS)
        for name in ("start_builder", "steer_builder", "stop_builder", "queue_pr"):
            self.assertNotIn(name, T.READS)
        failed, found = self.call("search", {"q": "builder"})
        self.assertEqual({t["name"] for t in found["tools"]} >= {"builders", "start_builder", "steer_builder", "stop_builder"}, True)
        failed, found = self.call("search", {"q": "pull request"})
        self.assertIn("queue_pr", [t["name"] for t in found["tools"]])

    def test_a_start_waits_as_long_as_the_store_may_and_says_who_decided(self):
        waited, send = [], T.G.Store.send
        words = "The Lead, on a message of night-script (a program on the owner's computer)"

        def noted(store, method, path, body, **more):
            waited.append((body["op"], more.get("timeout")))
            return {**send(store, method, path, body, **more), "by_words": words}
        with unittest.mock.patch.object(T.G.Store, "send", noted):
            got = self.call("start_builder", {"company": "example-co", "card": "EXA-7"})[1]
            self.call("stop_builder", {"company": "example-co", "builder": got["builder_id"]})
        self.assertEqual((got["by_words"], waited), (words, [("start", 40), ("stop", None)]))
        self.assertNotIn("by_words", self.call("start_builder", {"company": "example-co", "card": "EXA-8"})[1])

    def test_the_same_key_is_the_same_ask(self):
        a = self.call("start_builder", {"company": "example-co", "card": "EXA-7", "key": "start-exa-7-0001"})[1]
        b = self.call("start_builder", {"company": "example-co", "card": "EXA-7", "key": "start-exa-7-0001"})[1]
        self.assertEqual((b["status"], b["ask_id"]), ("duplicate", a["ask_id"]))


class GhostOwner(Base):
    """The owner's own ghost (the owner's decision of 21 December 2026): `owner_proof`, ghost's signature on the call,
    goes as Ghost-Owner, exactly and only when given; the store decides what it proves."""

    PROOF = "eyJ2IjoxLCJzdWIiOiJvd25lciJ9" + "." + "A" * 86

    def asks(self):
        return Evidence.asks(self)

    def test_the_header_is_sent_exactly_and_only_when_given(self):
        for name, args in self.asks().items():
            self.st.ghost_owner.clear()
            self.st.requests.clear()
            failed, got = self.call(name, {**args, "owner_proof": self.PROOF})
            self.assertFalse(failed, got)
            self.assertEqual(self.st.ghost_owner, [("POST", "/v1/t/example-co/builders", self.PROOF)], name)
            self.assertNotIn("eyJ2Ijox", json.dumps([r[4] for r in self.st.requests]), "never in the body")
            self.assertNotIn("eyJ2Ijox", json.dumps(got), "never said back")
            self.st.ghost_owner.clear()
            self.call(name, {**args, "key": name + "-no-proof-0001"})
            self.assertEqual(self.st.ghost_owner, [("POST", "/v1/t/example-co/builders", None)], name)
            self.assertIn("owner_proof", T.TOOLS[name][2]["properties"])

    def test_a_wrong_shape_is_refused_before_any_call_and_never_said_back(self):
        for name, args in self.asks().items():
            for bad in ("short.sig", self.PROOF + "\nX-Other: 1", self.PROOF.replace(".", ""), self.PROOF + "A", 7, ["x"], "a" * 5000 + "." + "A" * 86, None):
                with self.subTest(tool=name, proof=str(bad)[:20]):
                    self.st.requests.clear()
                    failed, got = self.call(name, {**args, "owner_proof": bad})
                    self.assertTrue(failed)
                    self.assertEqual(self.st.requests, [], "nothing was sent")
                    self.assertNotIn("eyJ2Ijox", json.dumps(got))

    def test_never_logged(self):
        for name, args in self.asks().items():
            self.call(name, {**args, "owner_proof": self.PROOF})
        audit = (self.root / "state" / "bromigos" / "mcp-audit.jsonl").read_text()
        self.assertNotIn("eyJ2Ijox", audit)
        self.assertNotIn("A" * 86, audit)


class SignedAsSent(Base):
    """What ghost signs is what the store is sent (21 Dec: the owner's first signed ask was refused, "what ghost signed isn't
    what was asked", because the server hashed the signed key on the way). Ghost signs the call's own arguments (packages/
    account/src/ownerproof.js); the store takes it only when company, op, key, card, kind, builder and pr are exactly the
    body's (agents sessions/ghostowner.py `matches`). Checked on the real server code, directly and through `act`."""

    FIELDS = ("card", "kind", "builder", "pr")
    OPS = {"start_builder": "start", "steer_builder": "steer", "stop_builder": "stop", "queue_pr": "queue_pr"}

    @staticmethod
    def proof(company, op, args):
        """A proof as ghost makes it: the payload of exactly these arguments (the signature isn't read here)."""
        payload = {"v": 1, "sub": "owner", "company": company, "op": op, "key": args["key"], "machine": "ed25519:" + "A" * 43 + "=",
                   "session": "ses_lead", "turn": "msg_1", "iat": 1, "exp": 2, "jti": "j" * 24,
                   **{f: args[f] for f in SignedAsSent.FIELDS if f in args}}
        body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        return body + "." + "A" * 86

    def check(self, name, args, through_act):
        args = {**args, "key": "build/2026-12-21/98f698bf60e6"}
        signed = {**args, "owner_proof": self.proof(args["company"], self.OPS[name], args)}
        self.st.requests.clear()
        self.st.ghost_owner.clear()
        failed, got = self.call("act", {"tool": name, "arguments": signed}) if through_act else self.call(name, signed)
        self.assertFalse(failed, got)
        [(method, path, header)] = self.st.ghost_owner
        [sent] = [r[4] for r in self.st.requests if r[0] == "POST"]
        payload = json.loads(base64.urlsafe_b64decode(header.split(".")[0] + "==="))
        # The store's rule (sessions/ghostowner.py matches): exactly these, from the body and the path.
        self.assertEqual(path, f"/v1/t/{payload['company']}/builders", name)
        self.assertEqual((payload["op"], payload["key"]), (sent["op"], sent["key"]), name)
        for field in self.FIELDS:
            self.assertEqual(payload.get(field), sent.get(field), f"{name}: {field}")

    def test_every_builder_call_is_sent_as_signed(self):
        for name, args in Evidence.asks(self).items():
            for through_act in (False, True):
                with self.subTest(tool=name, act=through_act):
                    self.check(name, {**args, **({"kind": "engine"} if name == "start_builder" else {})}, through_act)

    def test_without_a_signature_the_key_is_kept_as_before(self):
        given = "build/2026-12-21/98f698bf60e6"
        before = hashlib.sha256(json.dumps(["stop_builder", given], sort_keys=True, default=str).encode()).hexdigest()[:32]
        for _ in range(2):
            self.st.requests.clear()
            self.call("stop_builder", {"company": "example-co", "builder": "bld_" + "0" * 25 + "1", "key": given})
            [sent] = [r[4] for r in self.st.requests if r[0] == "POST"]
            self.assertEqual(sent["key"], before, "the same idempotency key as before, every time")

    def test_a_signed_key_of_another_shape_is_refused_before_any_call(self):
        for bad in ("short", "has space in it", "x" * 121, "ünïcode-key-0001"):
            self.st.requests.clear()
            args = {"company": "example-co", "builder": "bld_" + "0" * 25 + "1", "key": bad}
            failed, got = self.tools().call("stop_builder", {**args, "owner_proof": self.proof("example-co", "stop", args)})
            self.assertTrue(failed, bad)
            self.assertEqual(self.st.requests, [], "nothing was sent")


class AsThePerson(Base):
    """Three more calls a person's own ghost signs, when they said it themselves (docs/coordinator-mcp.md, "As the person,
    by their ghost"): the store does it as them, and without that everything is as before."""

    PROOF = GhostOwner.PROOF
    KEY = "0123456789abcdef0123456789abcdef"
    ASKS = {"order_session": {"ref": "GS-12", "order": "stop", "reason": "the wrong page"}, "put_first": {"ref": "EXA-7"},
            "tell_lead": {"text": "Look at EXA-7 today."}}

    def signed(self, name, **more):
        self.st.requests.clear()
        self.st.ghost_owner.clear()
        failed, got = self.call(name, {"company": "example-co", **self.ASKS[name], "key": self.KEY, "owner_proof": self.PROOF, **more})
        self.assertNotIn("eyJ2Ijox", json.dumps(got), "never said back")
        return failed, got, [r[4] for r in self.st.requests if r[0] == "POST"]

    def test_taken_as_theirs(self):
        self.st.acts = None
        for name, path in (("order_session", "sessions/" + F.SES + "/orders"), ("put_first", "tickets/EXA-7/order"), ("tell_lead", "direction")):
            failed, got, sent = self.signed(name)
            self.assertFalse(failed, got)
            self.assertEqual(self.st.ghost_owner, [("POST", path, self.PROOF)], name)
            self.assertEqual((len(sent), sent[0]["key"]), (1, self.KEY), "the key as ghost signed it")
            self.assertEqual(got["as"], {"name": "the owner", "by_ghost": True})
            self.assertNotIn("not_as_them", got)
        self.assertEqual(self.signed("order_session")[2][0]["reason"], "the wrong page", "the words as signed")

    def test_not_taken_as_theirs_it_goes_as_before_and_says_so(self):
        for code, words in T.NOT_AS_THEM.items():
            self.st.acts = code
            for name in ("order_session", "tell_lead"):
                failed, got, sent = self.signed(name)
                self.assertFalse(failed, got)
                self.assertEqual([proof for _m, _p, proof in self.st.ghost_owner], [self.PROOF, None], (name, code))
                self.assertIn(words, got["not_as_them"])
                self.assertNotIn("as", got)
            failed, got, sent = self.signed("put_first")
            self.assertTrue(failed, "an owner's word has no other way")
            self.assertIn("Not done as you", got["error"])
            self.assertEqual(len(sent), 1)

    def test_any_other_refusal_is_a_refusal(self):
        for code in ("ghost_owner_mismatch", "ghost_owner_no_key", "ghost_owner_used", "ghost_owner_signature"):
            self.st.acts = code
            for name in self.ASKS:
                failed, got, sent = self.signed(name)
                self.assertTrue(failed, (name, code))
                self.assertEqual(len(sent), 1, "never sent again without the signature")

    def test_a_wrong_shape_is_refused_before_any_call(self):
        for name in self.ASKS:
            for more in ({"owner_proof": "short.sig"}, {"owner_proof": None}, {"key": "build/2026-12-24"}):
                failed, got, sent = self.signed(name, **more)
                self.assertTrue(failed, (name, more))
                self.assertEqual(sent, [], "nothing was sent")

    def test_without_a_signature_all_is_as_before(self):
        self.st.acts = None
        self.assertEqual(self.call("order_session", {"company": "example-co", **self.ASKS["order_session"]})[1]["status"], "asked")
        self.assertEqual(self.call("tell_lead", {"company": "example-co", **self.ASKS["tell_lead"]})[1]["status"], "queued")
        self.assertEqual([proof for _m, _p, proof in self.st.ghost_owner], [None, None])
        self.st.requests.clear()
        failed, got = self.call("put_first", {"company": "example-co", "ref": "EXA-7"})
        self.assertTrue(failed)
        self.assertIn("start EXA-7 first", got["error"])
        self.assertEqual([r for r in self.st.requests if r[0] == "POST"], [])


class NoRedirectWithAProof(unittest.TestCase):
    """A request carrying the owner's proof follows no redirect: urllib would copy its headers to the new address."""

    def test_the_proof_never_leaves_for_another_address(self):
        import http.server
        seen = []

        class Elsewhere(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(dict(self.headers))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")
            do_POST = do_GET

            def log_message(self, *args):
                pass

        other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Elsewhere)

        class Moved(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{other.server_address[1]}/stolen")
                self.end_headers()

            def log_message(self, *args):
                pass

        here = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Moved)
        for server in (other, here):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        store = G.Store(f"http://127.0.0.1:{here.server_address[1]}", token=lambda: "a-token")
        for header in ({"Ghost-Owner": GhostOwner.PROOF}, {"Vector-Evidence": "!r:s $e"}):
            with self.assertRaises(G.Problem):
                store.send("POST", "/v1/t/example-co/builders", {"schema": 1}, headers=header)
        self.assertEqual(seen, [], "nothing reached the other address")


class Evidence(Base):
    """The owner's VECTOR asks from a verified device (CONTRACT 2026-12-17): `evidence` goes as Vector-Evidence."""

    ROOM, EVENT = "!dm0wner:chat.example.org", "$Ev3nt_0wner-1"

    def person(self):
        return T.Tools(lambda: (self.store(), {"url": self.url}), environ={"XDG_STATE_HOME": str(self.root / "state")}, person=True)

    def asks(self):
        return {"start_builder": {"company": "example-co", "card": "EXA-7"},
                "steer_builder": {"company": "example-co", "builder": "bld_" + "0" * 25 + "1", "text": "Look at the tests."},
                "stop_builder": {"company": "example-co", "builder": "bld_" + "0" * 25 + "1"},
                "queue_pr": {"company": "example-co", "pr": "example-co/widgets#35"}}

    def test_the_header_is_sent_exactly_and_only_when_given(self):
        ev = {"room": self.ROOM, "event_id": self.EVENT}
        for name, args in self.asks().items():
            self.st.evidence.clear()
            failed, got = self.call(name, {**args, "evidence": ev})
            self.assertFalse(failed, got)
            self.assertEqual(self.st.evidence, [("POST", "/v1/t/example-co/builders", f"{self.ROOM} {self.EVENT}")], name)
            self.st.evidence.clear()
            self.call(name, {**args, "key": name + "-without-it-0001"})        # (a second start for the card is refused: one per card)
            self.assertEqual(self.st.evidence, [("POST", "/v1/t/example-co/builders", None)], name)
            self.assertIn("evidence", T.TOOLS[name][2]["properties"])
            self.assertIn("as the bridge gave them", T.TOOLS[name][1])

    def test_a_wrong_shape_is_refused_before_any_call_and_never_said_back(self):
        bad = [{"room": "dm0wner:chat.example.org", "event_id": self.EVENT}, {"room": "!dm0wner", "event_id": self.EVENT},
               {"room": self.ROOM, "event_id": "Ev3nt"}, {"room": self.ROOM + " x", "event_id": self.EVENT},
               {"room": self.ROOM, "event_id": self.EVENT + "\nX-Other: 1"}, {"room": self.ROOM, "event_id": "$" + "e" * 300},
               {"room": self.ROOM}, {"room": self.ROOM, "event_id": self.EVENT, "more": "x"}, {"room": 7, "event_id": self.EVENT},
               "!dm0wner:chat.example.org $Ev3nt", ["!a:b", "$c"]]
        for name, args in self.asks().items():
            for ev in bad:
                with self.subTest(tool=name, evidence=ev):
                    self.st.requests.clear()
                    failed, got = self.call(name, {**args, "evidence": ev})
                    self.assertTrue(failed)
                    self.assertIn("evidence", got["error"])
                    self.assertEqual(self.st.requests, [], "nothing was sent")
                    self.assertNotIn("dm0wner", json.dumps(got))
                    self.assertNotIn("Ev3nt", json.dumps(got))

    def test_a_message_or_a_ticket_names_the_owners_message_too(self):
        ev, header = {"room": self.ROOM, "event_id": self.EVENT}, f"{self.ROOM} {self.EVENT}"
        ticket = {"company": "example-co", "title": "Keep the last line", "why": "It is lost.", "done_when": "A test reads it."}
        asks = {"tell_lead": {"company": "example-co", "text": "Look at the parser."}, "propose_ticket": ticket,
                "file_ticket": {**ticket, "title": "Keep the first line"}}
        tools = self.person()
        tools.spawn = lambda fn: None                    # the ticket's follow-up is not this test's
        self.st.says_whose, self.st.vouched = True, {header}
        said = []
        for name, args in asks.items():
            self.st.evidence.clear()
            failed, got = tools.call(name, {**args, "evidence": ev})
            self.assertFalse(failed, got)
            self.assertEqual(self.st.evidence, [("POST", "/direction", header)], name)
            self.assertIs(got["owners_message"], True, name)
            said.append(got)
            other = {"room": self.ROOM, "event_id": "$Ev3nt_n0body"}
            for n, more in enumerate(({"evidence": other}, {})):
                failed, got = tools.call(name, {**args, **more, "key": f"{name}-not-theirs-000{n}"})
                self.assertEqual((failed, got.get("owners_message")), (False, False), (name, more))
            bodies = json.dumps([body for *_rest, body in self.st.requests])
            self.assertTrue("Keep" in bodies or "parser" in bodies)
            self.assertFalse("dm0wner" in bodies or "Ev3nt" in bodies, "only the header carries it")
            self.st.requests.clear()
            for bad in ({"room": "dm0wner", "event_id": self.EVENT}, {"room": self.ROOM}, "!a:b $c", None):
                failed, got = tools.call(name, {**args, "evidence": bad})
                self.assertTrue(failed and "evidence" in got["error"], (name, bad, got))
                self.assertEqual(self.st.requests, [], "nothing was sent")
            title, desc, schema, _hints = T.PERSON_TOOLS[name]
            self.assertIn("evidence", schema["properties"])
            self.assertIn("Never for what a mail", desc)
        self.assertTrue(list(self.root.rglob("mcp-audit.jsonl")))
        for path in [p for p in self.root.rglob("*") if p.is_file()]:
            for word in ("dm0wner", "Ev3nt"):
                self.assertNotIn(word, path.read_text(errors="replace"), path)
        self.assertNotIn("dm0wner", json.dumps(said))
        self.assertNotIn("evidence", T.TOOLS["file_ticket"][2]["properties"], "the seat has no use for it")
        self.assertTrue(self.tools().call("file_ticket", {**ticket, "evidence": ev})[0])
        self.st.says_whose = False
        self.assertNotIn("owners_message", tools.call("tell_lead", {"company": "example-co", "text": "An older store.", "evidence": ev})[1])

    def test_never_logged(self):
        ev = {"room": self.ROOM, "event_id": self.EVENT}
        for name, args in self.asks().items():
            self.call(name, {**args, "evidence": ev})
            self.call(name, {**args, "evidence": {"room": "dm0wner", "event_id": "Ev3nt"}})
        audit = (self.root / "state" / "bromigos" / "mcp-audit.jsonl").read_text()
        self.assertEqual(len(audit.splitlines()), 8)
        self.assertNotIn("dm0wner", audit)
        self.assertNotIn("Ev3nt", audit)

    def test_a_delegation_asks_and_the_store_decides(self):
        self.st.seat = False
        self.st.vouches = {f"{self.ROOM} {self.EVENT}"}
        names = {t["name"] for t in T.listed("all", person=True)}
        self.assertTrue(set(T.BUILDER_ASKS) <= names, "served over a delegation since 17 December")
        tools = self.person()
        failed, got = tools.call("start_builder", {"company": "example-co", "card": "EXA-7"})
        self.assertTrue(failed)
        self.assertEqual((got["status"], got["code"]), (403, "needs_person"))
        self.assertEqual(got["say"], "Send it from a device you've verified: this message wasn't vouched for.", "passed on as it is")
        self.assertIn("Send it from a device you've verified", got["error"])
        failed, got = tools.call("start_builder", {"company": "example-co", "card": "EXA-7",
                                                   "evidence": {"room": self.ROOM, "event_id": self.EVENT}})
        self.assertFalse(failed, got)
        self.assertEqual(got["status"], "queued")
        self.assertEqual(self.st.asks[-1]["via"], "vector-verified")
        failed, got = tools.call("stop_builder", {"company": "example-co", "builder": got["builder_id"],
                                                  "evidence": {"room": self.ROOM, "event_id": self.EVENT}})
        self.assertTrue(failed, "one message, one op")
        self.assertEqual(got["code"], "needs_person")


class LongPoll(Base):
    """The asks route holds a request up to `wait` seconds while nothing is pending. Until 2026-12-19 the host asked
    with wait=20 on a 10-second read timeout, so every quiet pass "failed" (The read operation timed out), it backed
    off to five minutes, and an owner's ask waited for the next pass that happened to come."""

    def test_a_quiet_store_is_not_a_failure(self):
        said = []
        host = self.host(log=said.append)
        host.store.timeout = 1
        self.st.holds = True
        for _ in range(2):
            self.assertEqual(host.tick(wait=2), {})
        self.assertEqual(said, [], "nothing to say: the store answered, with nothing")
        self.assertEqual(host.pause(), 2)
        # and an ask that comes is carried out at the next pass
        asked = [p for m, p, *_ in self.st.requests if p.endswith("/builders/asks")]
        self.assertEqual(len(asked), 2)

    def test_a_host_says_its_place_and_the_computers_says_nothing(self):
        """A store from before the places knows the computer's alone, and refuses a word it doesn't know."""
        for place, said in (("computer", {"wait": "0"}), ("lab", {"wait": "0", "place": "lab"})):
            self.st.requests.clear()
            self.cfg["place"] = place
            self.host().asks("example-co", wait=0)
            self.assertEqual([q for _m, p, q, *_ in self.st.requests if p.endswith("/builders/asks")], [said])


class ThePlace(Base):
    def test_the_labs_builders_are_told_what_is_there(self):
        rec = {"card": "EXA-7", "repo": "agents", "worktree": "/w", "branch": "builder/exa-7", "base": "main"}
        here, lab = (B.brief({"company": "example-co", "text": "Do it"}, rec, {"org": "example-co", "place": place}) for place in ("computer", "lab"))
        for words in ("VAULT_CONFIG_PATH", "kubectl", "this computer's screen", "every 2 minutes"):
            self.assertIn(words, here)
            self.assertNotIn(words, lab)
        self.assertIn("holds no secret and no sign-in", lab)
        for words in ("never push", "Never merge", "area of your own", "Done when:", "(IaC)"):
            self.assertIn(words, lab)
        self.assertEqual(len(B.LAB_RULES), len(B.RULES) - 2, "each rule has its place in the lab, or is left out by name")

    def test_a_start_names_it_only_when_told_to(self):
        for more, sent in (({}, {}), ({"place": "lab", "why": "The first one there"}, {"place": "lab", "why": "The first one there"})):
            self.st.requests.clear()
            failed, got = self.call("start_builder", {"company": "example-co", "card": "EXA-7", **more})
            [body] = [b for m, p, _q, _t, b in self.st.requests if m == "POST" and p.endswith("/builders")]
            self.assertEqual({k: body[k] for k in ("place", "why") if k in body}, sent, got)
        self.assertTrue(self.call("start_builder", {"company": "example-co", "card": "EXA-7", "place": "cloud", "why": "x"})[0])

    def test_the_list_says_of_both_hosts_whether_they_ask(self):
        lab, computer = {"state": "silent", "say": "Its machine is down"}, {"state": "asking", "last_asked_at": "2027-01-01T08:00:00Z"}
        said = T.Tools._host_says({"host": lab, "hosts": {"lab": lab, "computer": computer}})
        self.assertEqual(said, {"host": lab, "hosts": {"lab": lab, "computer": computer}})
        self.assertEqual(T.Tools._host_says({"host": computer, "hosts": {"computer": computer}}), {"host": computer}, "one place: said once")


class BacksOff(Base):
    """A store that can't give the asks (down, or without the builders routes yet): the host waits longer each time and
    says the same answer once (2026-12-17: 5,356 lines of "error 503", one every two seconds)."""

    def test_the_same_refusal_is_said_once_and_the_wait_grows_to_five_minutes(self):
        said, now = [], [1_800_000_000.0]
        host = self.host(log=said.append, clock=lambda: now[0])
        host.store.retries = 0
        self.st.down = True
        pauses = []
        for _ in range(12):
            host.tick()
            pauses.append(host.pause())
            now[0] += pauses[-1]
        self.assertEqual(pauses, [4, 8, 16, 32, 64, 128, 256, 300, 300, 300, 300, 300])
        asked = [p for m, p, *_ in self.st.requests if p.endswith("/builders/asks")]
        self.assertEqual(len(asked), 12, "each pass asks the store again: an outage isn't remembered for good")
        # twelve tries over 33 minutes: said at the first, then once per ten minutes at most
        self.assertEqual(len([w for w in said if "no asks read" in w]), 3, said)
        self.assertTrue(said[0].startswith("example-co: no asks read (error 503"), said)
        self.assertIn("still no asks read", said[-1])
        self.assertRegex(said[-1], r"\d+ times since it was last said")
        # a different answer is said at once
        self.st.down, self.st.builders_served = False, False
        host.tick()
        self.assertIn("no asks read (not found)", said[-1])
        self.assertEqual(host.pause(), 300)
        # the first good answer: said, and the next pass is two seconds away again
        self.st.builders_served = True
        host.tick()
        self.assertEqual(said[-1], "example-co: asks read again")
        self.assertEqual(host.pause(), 2)
        n = len(said)
        host.tick()
        self.assertEqual(len(said), n, "nothing more to say while all is well")

    def test_run_sleeps_what_pause_says(self):
        host = self.host()
        host.store.retries = 0
        self.st.down = True
        slept = []

        def sleep(s):
            slept.append(s)
            if len(slept) == 3:
                raise KeyboardInterrupt

        class Signals:
            SIGTERM = 15

            def signal(self, number, handler):
                pass
        with self.assertRaises(KeyboardInterrupt):
            host.run(sleep=sleep, signals=Signals())
        self.assertEqual(slept, [4, 8, 16])


class HostRestartsWithItsPackage(unittest.TestCase):
    """21 Dec 2026: the host ran code from before two upgrades and refused the owner's ghost's first builder. An upgrade
    of bromigos-core restarts it (restart.d), the restart stops it between passes, and its shell builders live in scopes
    of their own, so they run on and the host alone is what the update judges old or new."""

    def test_declared_and_installed(self):
        import tomllib
        root = pathlib.Path(__file__).resolve().parents[2]
        declared = tomllib.loads((root / "packaging" / "bromigos-core" / "restart.d" / "bromigos-core.toml").read_text())
        self.assertEqual(declared["package"], "bromigos-core")
        self.assertEqual([u["name"] for u in declared["unit"]], ["bromigos-builders-host.service"])
        self.assertNotIn("policy", declared["unit"][0], "restarted without asking")
        pkgbuild = (root / "packaging" / "bromigos-core" / "PKGBUILD").read_text()
        self.assertIn('"$pkgdir/usr/share/bromigos/restart.d/bromigos-core.toml"', pkgbuild)
        shipped = (root / "packaging" / "bromigos-core" / "bromigos-builders-host.service").read_text()
        keys = lambda text: [line for line in text.splitlines() if line and not line.startswith("#")]  # noqa: E731
        self.assertEqual(keys(shipped), keys(B.unit_text("/usr/lib/bromigos/bin/bromigos-builders")), "the shipped unit is the one install writes")
        drop_in = root / "packaging" / "bromigos-core" / "bromigos-builders-host.service.d" / "10-keep-builders.conf"
        self.assertEqual(keys(drop_in.read_text()), ["[Service]", "KillMode=process", "TimeoutStopSec=1900"],
                         "any copy of the unit, an older user-local one too, stops the host alone")
        self.assertIn('"$pkgdir/usr/lib/systemd/user/bromigos-builders-host.service.d/"', pkgbuild)
        self.assertIn("bromigos-builders-host.service.d/10-keep-builders.conf", pkgbuild)

    def test_it_waits_until_the_job_is_in_its_scope(self):
        now = [0.0]
        runner = B.ShellRunner(clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s), state_of=lambda pid: "S")
        places = iter(["/app.slice/bromigos-builders-host.service"] * 3 + ["/app.slice/bromigos-builder-x.scope"])
        sent = []
        signal_ = lambda pid, start, sig: sent.append((pid, start, sig))  # noqa: E731
        runner.cgroup_of = lambda pid: next(places)
        runner._into_scope(4242, "bromigos-builder-x.scope", 77, signal_=signal_)
        self.assertAlmostEqual(now[0], 0.06, msg="it waited three looks, then went on")
        runner.cgroup_of = lambda pid: None
        runner._into_scope(4242, "bromigos-builder-x.scope", 77, signal_=signal_)      # the job ended already: nothing to wait for
        self.assertEqual(sent, [])
        runner.cgroup_of = lambda pid: "/app.slice/bromigos-builders-host.service"
        with self.assertRaises(B.BuilderError):
            runner._into_scope(4242, "bromigos-builder-x.scope", 77, signal_=signal_)
        self.assertEqual(sent, [(4242, 77, B.signal.SIGKILL)], "the launcher it started, by its start time, through the guard")
        refused = lambda pid, start, sig: False  # noqa: E731
        with self.assertRaises(B.BuilderError) as said:
            runner._into_scope(4242, "bromigos-builder-x.scope", 77, signal_=lambda pid, start, sig: None)
        self.assertIn("had ended", str(said.exception), "nothing there to stop")
        with self.assertRaises(B.BuilderError) as said:
            runner._into_scope(4242, "bromigos-builder-x.scope", 77, signal_=refused)
        self.assertIn("stop it by hand", str(said.exception), "refused: never said to have ended")
        mine = B._proc_start(os.getpid())
        with self.assertRaises(B.BuilderError) as said:
            runner._into_scope(os.getpid(), "bromigos-builder-x.scope", mine, signal_=refused)
        self.assertIn("wasn't stopped: stop it by hand", str(said.exception), "a refused stop is said, never called a stop")
        launcher = subprocess.Popen(["sleep", "30"], start_new_session=True)       # a real one: this test's own child
        try:
            with self.assertRaises(B.BuilderError) as said:
                runner._into_scope(launcher.pid, "bromigos-builder-x.scope", B._proc_start(launcher.pid))
            self.assertEqual(launcher.wait(timeout=5), -9, "the launcher was stopped: nothing runs that the registry doesn't know")
            self.assertIn("launcher was stopped", str(said.exception))
        finally:
            if launcher.poll() is None:
                launcher.kill()

    def test_a_job_that_ends_at_once_is_ended_not_a_scope_that_never_came(self):
        now = [0.0]
        runner = B.ShellRunner(clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
        sent = []
        signal_ = lambda pid, start, sig: sent.append(pid)  # noqa: E731
        runner.state_of = lambda pid: "S"           # still there, for this one: only the deleted scope ends the wait
        runner.cgroup_of = lambda pid: "/app.slice/bromigos-builder-x.scope (deleted)"
        runner._into_scope(4242, "bromigos-builder-x.scope", 77, signal_=signal_)     # its scope, collected already
        runner.cgroup_of = lambda pid: "/app.slice/bromigos-builders-host.service"
        runner.state_of = lambda pid: "Z"
        runner._into_scope(4242, "bromigos-builder-x.scope", 77, signal_=signal_)     # a zombie: it ended
        self.assertEqual((sent, now[0]), ([], 0.0), "no wait, nothing stopped")
        child = subprocess.Popen(["sh", "-c", "exit 3"])
        try:
            for _ in range(200):
                if B._proc_state(child.pid) == "Z":
                    break
                time.sleep(0.01)
            self.assertEqual(B._proc_state(child.pid), "Z", "a real child that ended, unreaped")
            runner.state_of = B._proc_state
            runner._into_scope(child.pid, "bromigos-builder-x.scope", B._proc_start(child.pid, reap=False, zombies=True), signal_=signal_)
            self.assertEqual(sent, [])
        finally:
            child.wait()

    def test_a_stop_ends_the_pass_after_the_ask_under_way(self):
        carried, results = [], []
        host = B.Host.__new__(B.Host)
        host.store = object()
        host._said = {}
        host.failing = 0
        host.log = lambda words: None
        host.companies = lambda: ["one-co", "two-co"]
        host.asks = lambda company, wait: [{"ask_id": f"{company}-{n}", "op": "stop"} for n in range(3)]
        followed = []
        host.follow = lambda: followed.append(True)
        host._stop = B.StopFlag()

        def carry(company, ask):
            carried.append(ask["ask_id"])
            host._stop.set()                     # the stop comes while the first ask is carried out
            return "done", "stopped it", None
        host.carry = carry
        host.post_result = lambda company, ask_id, state, said, rec: results.append(ask_id)
        host.tick()
        self.assertEqual((carried, results), (["one-co-0"], ["one-co-0"]), "that ask finished and was answered; the rest go back to the store")
        self.assertEqual(followed, [], "nor are the builders followed: the next host does")

    def test_every_signal_goes_to_the_one_it_started_and_never_wider(self):
        """Only through pidfds: the builder (by its start time, leading its own group) and the members of its group, each
        shown still to be that process after its group was read. Never pid 1, this process or its group."""
        procs = {500: (500, 55), 501: (500, 9), 502: (500, 9), 503: (777, 9), 600: (1, 55), 700: (777, 55)}
        held, sent = {}, []

        def send(pid, start, own_group=900, swap=None, gone=()):
            def pidfd_open(p):
                if p not in procs or p in gone:
                    raise ProcessLookupError
                fd = os.open(os.devnull, os.O_RDONLY)
                held[fd] = p
                return fd

            def pidfd_signal(fd, sig):
                p = held[fd]
                if swap and p == swap[0] and sig == 0:
                    raise ProcessLookupError      # the process read ended, and its pid may be another's by now
                if sig:
                    sent.append((p, sig))

            def pgid_of(p):
                return procs.get(p, (None,))[0]
            return B.signal_group(pid, start, 15, pidfd_open=pidfd_open, pidfd_signal=pidfd_signal, pgid_of=pgid_of,
                                  proc_start=lambda p: procs.get(p, (0, None))[1], all_pids=lambda: sorted(procs) + [1],
                                  own_group=own_group)
        for pid in [1, 0, -1, -500, True, "500", None, 1.0, os.getpid()]:
            self.assertFalse(send(pid, 55), f"never pid {pid!r}")
        self.assertEqual(held, {}, "refused before anything is held")
        self.assertFalse(send(500, 55, own_group=500), "never this process's own group")
        self.assertFalse(send(500, None), "no start time on the record: not provably the one it started")
        self.assertFalse(send(404, 55), "gone")
        self.assertFalse(send(600, 55), "never a process that doesn't lead its group")
        self.assertFalse(send(700, 55))
        self.assertFalse(send(500, 54), "a reused pid: another process")
        self.assertFalse(send(500, 55, swap=(500,)), "it ended after it was read")
        self.assertEqual(sent, [])
        self.assertTrue(send(500, 55, swap=(502,)))
        self.assertEqual(sent, [(501, 15), (500, 15)], "its group's members it could show, then itself; never 502 (gone "
                                                       "after it was read), 503 (another group), 1 or this process")
        for fd in held:
            with self.assertRaises(OSError, msg="every pidfd closed"):
                os.fstat(fd)

    def test_a_builder_gone_mid_scan_ends_the_scan(self):
        """After each member's group is read, the builder must still be there before that member is signalled: once it
        is gone, its group's number may be another's."""
        procs = {500: 500, 501: 500, 502: 500}
        held, sent, looks = {}, [], []

        def pidfd_open(p):
            fd = os.open(os.devnull, os.O_RDONLY)
            held[fd] = p
            return fd

        def pidfd_signal(fd, sig):
            p = held[fd]
            if p == 500 and sig == 0:
                looks.append(p)
                if len(looks) >= 3:             # gone while 502 was being read
                    raise ProcessLookupError
            elif sig:
                sent.append(p)
        got = B.signal_group(500, 55, 15, pidfd_open=pidfd_open, pidfd_signal=pidfd_signal, pgid_of=procs.get,
                             proc_start=lambda p: 55, all_pids=lambda: [500, 501, 502], own_group=900)
        self.assertFalse(got)
        self.assertEqual(sent, [501], "502 never: the builder was gone by then")

    def test_a_member_that_cant_be_reached_leaves_the_builder_unsignalled(self):
        procs = {500: 500, 501: 500, 502: 500}
        held, sent = {}, []

        def pidfd_open(p):
            if p == 502:
                raise OSError(24, "Too many open files")
            fd = os.open(os.devnull, os.O_RDONLY)
            held[fd] = p
            return fd

        def pidfd_signal(fd, sig):
            if sig:
                sent.append(held[fd])
        got = B.signal_group(500, 55, 15, pidfd_open=pidfd_open, pidfd_signal=pidfd_signal, pgid_of=procs.get,
                             proc_start=lambda p: 55, all_pids=lambda: [500, 501, 502], own_group=900)
        self.assertIs(got, False, "not stopped whole: said so")
        self.assertNotIn(500, sent, "never the builder alone, leaving a member running")

        def unreadable(p, calls=[]):
            calls.append(p)
            if p == 501 and calls.count(501) == 2:
                raise OSError(24, "Too many open files")     # the second read of a confirmed member, once held
            return procs.get(p)
        sent.clear()
        got = B.signal_group(500, 55, 15, pidfd_open=lambda p: os.open(os.devnull, os.O_RDONLY), pidfd_signal=lambda fd, sig: sig and sent.append(sig),
                             pgid_of=unreadable, proc_start=lambda p: 55, all_pids=lambda: [500, 501], own_group=900)
        self.assertIs(got, False, "a member that can't be read is never taken for no member")
        self.assertEqual(sent, [])
        alive_unreadable = {"n": 0}

        def gone_from_proc(p):
            alive_unreadable["n"] += 1
            return None if (p == 501 and alive_unreadable["n"] > 2) else procs.get(p)
        got = B.signal_group(500, 55, 15, pidfd_open=lambda p: os.open(os.devnull, os.O_RDONLY), pidfd_signal=lambda fd, sig: sig and sent.append(sig),
                             pgid_of=gone_from_proc, proc_start=lambda p: 55, all_pids=lambda: [500, 501], own_group=900)
        self.assertIs(got, False, "there (its pidfd answers) but unreadable: not whole")
        self.assertEqual(sent, [])

    def test_a_stop_that_isnt_whole_is_said_even_when_the_builder_is_gone_since(self):
        runner = B.ShellRunner()
        rec = {"pid": 4242, "pid_start": 77, "pid_boot": "b"}
        real = B.signal_group
        try:
            for got, raises in [(False, True), (None, False), (True, False)]:
                looks = iter([True, False])     # there when the stop begins; gone right after the signals
                runner._alive = lambda rec: next(looks)
                B.signal_group = lambda *a, got=got, **k: got
                if raises:
                    with self.assertRaises(B.BuilderError):
                        runner.stop(rec)
                else:
                    runner.stop(rec)
        finally:
            B.signal_group = real

    def test_a_member_forked_during_the_scan_is_found_by_the_next_pass(self):
        held, sent = {}, []

        def pidfd_open(p):
            fd = os.open(os.devnull, os.O_RDONLY)
            held[fd] = p
            return fd

        def pidfd_signal(fd, sig):
            if sig:
                sent.append(held[fd])
        passes = iter([[500, 501], [500, 501, 502], [500, 501, 502]])
        got = B.signal_group(500, 55, 15, pidfd_open=pidfd_open, pidfd_signal=pidfd_signal, pgid_of=lambda p: 500,
                             proc_start=lambda p: 55, all_pids=lambda: next(passes), own_group=900)
        self.assertIs(got, True)
        self.assertEqual(sent, [501, 502, 500], "the one forked meanwhile too, and the builder last")
        sent.clear()
        count = iter(range(1000, 2000))
        got = B.signal_group(500, 55, 15, pidfd_open=pidfd_open, pidfd_signal=pidfd_signal, pgid_of=lambda p: 500,
                             proc_start=lambda p: 55, all_pids=lambda: [500, next(count)], own_group=900)
        self.assertIs(got, False, "a group that keeps growing isn't stopped whole: said so")
        self.assertNotIn(500, sent)

    def test_a_process_that_cant_be_read_is_never_taken_for_gone(self):
        rec = {"pid": os.getpid(), "pid_start": B._proc_start(os.getpid()), "pid_boot": B._boot_id()}

        def emfile(*a, **k):
            raise OSError(24, "Too many open files")
        B.open = emfile         # the module's open, for this test only
        try:
            with self.assertRaises(OSError):
                B._proc_start(os.getpid(), reap=False)
            with self.assertRaises(OSError):
                B._pgid_of(os.getpid())
            self.assertTrue(B.ShellRunner()._alive(rec), "unreadable: counted as there, never as ended")
        finally:
            del B.open

    def test_a_record_from_another_boot_names_no_process(self):
        self.assertTrue(B.same_boot({"pid_boot": "b-1"}, boot_id="b-1"))
        self.assertFalse(B.same_boot({"pid_boot": "b-0"}, boot_id="b-1"), "after a reboot its pid and start ticks are another's")
        self.assertTrue(B.same_boot({"started_at": "2026-12-21T12:00:00Z"}, boot_time=1797800000 - 86400 * 365))
        self.assertFalse(B.same_boot({"started_at": "2026-12-21T12:00:00Z"}, boot_time=1797800000 + 86400 * 365))
        self.assertFalse(B.same_boot({}, boot_time=0), "unknown: no")
        runner = B.ShellRunner()
        me = {"pid": os.getpid(), "pid_start": B._proc_start(os.getpid())}
        self.assertTrue(runner._alive(dict(me, pid_boot=B._boot_id())))
        self.assertFalse(runner._alive(dict(me, pid_boot="another-boot")))
        self.assertFalse(runner._alive({"pid": os.getpid(), "pid_start": None, "pid_boot": B._boot_id()}))

    def test_no_signal_in_the_module_goes_by_number(self):
        source = pathlib.Path(B.__file__).read_text()
        code = [row for row in source.splitlines() if not row.strip().startswith("#")]
        self.assertEqual([row for row in code if "kill" in row and "SIGKILL" not in row and "kill(-1" not in row], [],
                         "no os.kill, killpg or systemctl kill")
        self.assertEqual(sum("pidfd_send_signal(" in row for row in code), 1, "one way to signal: _pidfd_signal")

    def test_a_stop_is_guarded_too(self):
        runner = B.ShellRunner()
        for rec in [{"pid": 1, "pid_start": None}, {"pid": 0}]:
            runner.stop(rec)        # nothing to show it started: nothing sent, nothing said
        for pid in [1, os.getpid()]:
            rec = {"pid": pid, "pid_start": B._proc_start(pid), "pid_boot": B._boot_id()}
            self.assertTrue(runner._alive(rec), f"pid {pid} passes every check but signal_group's own")
            with self.assertRaises(B.BuilderError) as said:
                runner.stop(rec)    # signal_group refuses it; were it not, the module's guard would fail loudly
            self.assertIn("wasn't stopped whole", str(said.exception))

    def test_a_scope_with_nothing_left_in_it_was_stopped_whole(self):
        """The first process may end by itself before its own signal: then the builder's scope, by its name, decides."""
        runner = B.ShellRunner(clock=lambda: 0, sleep=lambda s: None)
        rec = {"builder_id": "bld_" + "0" * 26}
        self.assertTrue(runner._scope_ended(rec, "/nowhere/bromigos-builder-bld_" + "0" * 26 + ".scope"), "gone")
        for where in (None, "", "/nowhere/another.scope", "/nowhere/bromigos-builder-bld_" + "1" * 26 + ".scope"):
            self.assertFalse(runner._scope_ended(rec, where), "not its own: never said to have ended")

    def test_the_test_guard_is_loud(self):
        """Over a stand-in backend: nothing real is sent, whatever the guard decides."""
        sent = []
        backend = lambda first, sig: sent.append((first, sig))  # noqa: E731
        guard = B.signal.pidfd_send_signal
        self.assertIsNot(guard, _REAL["pidfd_send_signal"], "the module's guard is in place")
        mine = {4242}
        fake = _guard("kill", backend, descendant=lambda pid: pid in mine)
        for pid, sig in [(1, 9), (0, 9), (-1, 9), (os.getppid(), 0), (7, 15), (True, 9)]:
            with self.assertRaises(AssertionError):
                fake(pid, sig)
        fake(4242, 15)
        self.assertEqual(sent, [(4242, 15)])
        self.assertFalse(_descendant(os.getppid()))
        self.assertFalse(_descendant(1))
        child = subprocess.Popen(["sleep", "5"])
        try:
            self.assertTrue(_descendant(child.pid))
        finally:
            child.kill()
            child.wait()

    def test_a_stop_stops_following_before_the_next_builder(self):
        """A push and a pull request take long: after a stop, the next builder is left for the next host."""
        with tempfile.TemporaryDirectory() as tmp:
            host = B.Host.__new__(B.Host)
            host.registry = B.Registry(os.path.join(tmp, "builders.json"))
            for n in "12":
                host.registry.put({"builder_id": "bld_" + "0" * 25 + n, "company": "example-co", "card": f"EXA-{n}", "state": "working"})
            host.check = lambda: ["example-co"]
            host.log = lambda words: None
            host._stop = B.StopFlag()
            followed = []

            def one(rec):
                followed.append(rec["card"])
                host._stop.set()
            host._follow_one = one
            host.post_state = lambda rec: None
            host.clock = time.time
            host.follow()
            host._stop.close()
        self.assertEqual(len(followed), 1, "the builder under way finished; the other waits for the next host")

    def test_a_state_the_store_wasnt_told_is_told_by_a_later_pass(self):
        """A stop (or a store that is down) between states leaves them owed in the registry; the next pass says them."""
        with tempfile.TemporaryDirectory() as tmp:
            host = B.Host.__new__(B.Host)
            host.registry = B.Registry(os.path.join(tmp, "builders.json"))
            for n in "12":
                host.registry.put({"builder_id": "bld_" + "0" * 25 + n, "company": "example-co", "card": f"EXA-{n}", "state": "working"})
            host.check = lambda: ["example-co"]
            host.log = lambda words: None
            host.clock = time.time
            host._sweep = lambda companies: None
            host.post_words = lambda rec: None
            host._stop = B.StopFlag()
            told = []

            def changes(rec):
                rec["line"] = f"news of {rec['card']}"

            def post(rec):
                told.append(rec["card"])
                host._stop.set()                # asked to stop while telling the store
            host._follow_one = changes
            host.post_state = post
            host.follow()
            self.assertEqual(told, ["EXA-1"], "one told; then the stop")
            self.assertTrue(host.registry.get("bld_" + "0" * 25 + "2").get("unsaid"), "the other kept as owed")
            self.assertFalse(host.registry.get("bld_" + "0" * 25 + "1").get("unsaid"))
            host._stop.close()
            host._stop = B.StopFlag()
            host._follow_one = lambda rec: None     # nothing new
            host.post_state = lambda rec: told.append(rec["card"])
            host.follow()
            host._stop.close()
            self.assertEqual(told, ["EXA-1", "EXA-2"], "the next pass told the owed one")
            self.assertFalse(host.registry.get("bld_" + "0" * 25 + "2").get("unsaid"))

    def test_run_puts_back_the_handler_before_it_closes_its_pipe(self):
        calls = []

        class Signals:
            SIGTERM = 15
            SIG_DFL = 0

            def signal(self, number, handler):
                calls.append(("handler", handler))
                return "the handler before"

        class FakeHost:
            cfg = {}

            def tick(self, wait):
                calls[0][1]()                # the stop

            def pause(self):
                return 0

            def log(self, words):
                pass
        real_close = B.StopFlag.close

        def close(flag):
            calls.append(("pipe closed", None))
            real_close(flag)
        B.StopFlag.close = close
        try:
            B.Host.run(FakeHost(), signals=Signals())
        finally:
            B.StopFlag.close = real_close
        self.assertEqual(calls[1:], [("handler", "the handler before"), ("pipe closed", None)], "the handler back, then the pipe closed")

    def test_a_stop_from_a_real_signal_handler_ends_a_wait(self):
        """The handler only sets a flag and writes a byte: nothing in it can deadlock against the main thread."""
        flag = B.StopFlag()
        before = B.signal.signal(B.signal.SIGALRM, flag.set)
        try:
            began = time.monotonic()
            B.signal.setitimer(B.signal.ITIMER_REAL, 0.2)
            self.assertTrue(flag.wait(10))
            self.assertLess(time.monotonic() - began, 5)
            flag.set()
            flag.set()          # again: never blocks, whatever the pipe holds
            self.assertTrue(flag.wait(0))
        finally:
            B.signal.setitimer(B.signal.ITIMER_REAL, 0)
            B.signal.signal(B.signal.SIGALRM, before)
            flag.close()

    def test_a_stop_ends_a_pause_at_once(self):
        class Signals:
            SIGTERM = 15
            handler = None

            def signal(self, number, handler):
                Signals.handler = handler

        class FakeHost:
            cfg = {}

            def tick(self, wait):
                threading.Timer(0.2, lambda: Signals.handler(15, None)).start()

            def pause(self):
                return 300

            def log(self, words):
                pass
        began = time.monotonic()
        B.Host.run(FakeHost(), signals=Signals())
        self.assertLess(time.monotonic() - began, 5, "the 300 s pause ended when the stop came")

    def test_a_stop_lets_the_pass_under_way_finish_then_ends(self):
        class Signals:
            SIGTERM = 15
            handler = None

            def signal(self, number, handler):
                Signals.handler = handler

        passes, slept, said = [], [], []

        class FakeHost:
            cfg = {}

            def tick(self, wait):
                passes.append("started")
                if passes.count("started") == 2:
                    Signals.handler(15, None)        # systemd's SIGTERM arrives mid-pass
                if passes.count("started") > 5:
                    raise AssertionError("the host never stopped")
                passes.append("finished")

            def pause(self):
                return 0

            def log(self, words):
                said.append(words)
        B.Host.run(FakeHost(), sleep=slept.append, signals=Signals())
        self.assertEqual(passes, ["started", "finished", "started", "finished"], "the pass under way finished")
        self.assertEqual(len(slept), 1, "no sleep after the stop")
        self.assertIn("stopped between passes", said[-1])
