"""One company to a session (docs/coordinator-mcp.md, "One company to a session"): whose a folder is, that the tools stay in it,
and that only a person at a terminal opens another one.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_own_company.py
"""
import json
import os
import pty
import subprocess
import sys
import unittest
import unittest.mock

import fake_seat as F
import test_coordinator_mcp as C
import test_refusals as R
import bromigos_mcp as T
import bromigos_own_company as W


class Home(C.Base):
    """Every folder here is under the test's own home."""

    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.env = {"HOME": str(self.root)}

    def folder(self, *parts):
        path = self.root.joinpath(*parts)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def config(self, text):
        (self.folder(".config", "ghost-shift") / "ghost.json").write_text(text if isinstance(text, str) else json.dumps(text))


class Folders(Home):
    def test_whose_a_folder_is(self):
        work, inner, mine, other = self.folder("work"), self.folder("work", "third", "shop"), self.folder("mine"), self.folder("workshop")
        self.assertIsNone(W.company_of(work, self.env), "no ghost.json")
        self.config({"companyFolders": {"~/work": "example-co", str(self.root / "work" / "third"): "third-co", "~/mine": "personal", "~/bad": "Not A Name"},
                     "repositories": {"shop": {"from": "x", "company": "example-co"}, "tool": {"from": "y"}}})
        self.assertEqual([W.company_of(f, self.env) for f in (work, inner, mine, other)], ["example-co", "third-co", None, None], "the longest that holds it, whole names only")
        os.symlink(inner, self.root / "link")
        self.assertEqual(W.company_of(self.root / "link", self.env), "third-co")
        # A job's copy of a repository, and one that names no company.
        copies = (".local", "share", "ghost-shift", "repositories")
        self.assertEqual([W.company_of(self.folder(*copies, name, "at", "0123"), self.env) for name in ("shop", "tool", "gone")], ["example-co", None, None])
        self.assertEqual(W.company_of(other, {**self.env, "GHOST_COMPANY": "example-co"}), "example-co")
        self.config({"company": "example-co", "companyFolders": {"~/mine": "personal"}})
        self.assertEqual([W.company_of(f, self.env) for f in (other, mine)], ["example-co", None])
        # Two entries for one real folder: a server knows only where it really is, so neither is taken, and nor is the default.
        for first, last in (("~/work", "~/way"), ("~/way", "~/work")):
            if not (self.root / "way").is_symlink():
                os.symlink(work, self.root / "way")
            names = {"~/work": "example-co", "~/way": "other-co"}
            self.config({"company": "third-co", "companyFolders": {first: names[first], last: names[last]}})
            for f in (work, self.root / "way"):
                self.assertRaisesRegex(W.Unreadable, "names example-co and other-co for one folder", W.company_of, f, self.env)
            self.config({"companyFolders": {first: "example-co", last: "example-co", "~/work/third": "third-co"}})
            self.assertEqual([W.company_of(f, self.env) for f in (work, self.root / "way", inner)], ["example-co", "example-co", "third-co"])
        # What is no map of folders to companies' short names counts for nothing, and no company is guessed from it. (ghost takes a number
        # for a name; no company has one.) "/" holds no folder but itself, as in ghost.
        for folders in (["~/work"], {"~/work": "Example-Co"}, {"~/work": 1}, {"/": "example-co"}):
            self.config({"companyFolders": folders})
            self.assertIsNone(W.company_of(work, self.env), folders)
        self.config("{")
        self.assertRaises(W.Unreadable, W.company_of, work, self.env)

    def test_a_jobs_worktree_is_its_repositorys(self):
        shop, job = self.folder("work", "shop"), self.folder(".local", "state", "ghost-shift", "worktrees") / "job1"
        self.config({"companyFolders": {"~/work": "example-co"}})
        git = ["git", "-C", str(shop), "-c", "user.name=T", "-c", "user.email=t@example.com"]
        for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", str(job)]):
            subprocess.run([*git, *args], check=True, capture_output=True)
        (job / "src").mkdir()
        self.assertEqual([W.company_of(f, self.env) for f in (job, job / "src")], ["example-co", "example-co"])
        # One whose repository doesn't name it, is gone or can't be read is said, never passed over for the default company.
        self.config({"companyFolders": {"~/work": "example-co"}, "company": "other-co"})
        false = self.folder(".local", "state", "ghost-shift", "worktrees", "job2")
        (false / ".git").write_text((job / ".git").read_text())
        self.assertRaisesRegex(W.Unreadable, "doesn't name it", W.company_of, false, self.env)
        back = shop / ".git" / "worktrees" / "job1" / "gitdir"
        kept = back.read_text()
        back.unlink()
        self.assertRaisesRegex(W.Unreadable, "FileNotFoundError", W.company_of, job, self.env)
        back.write_text(kept)
        self.assertEqual(W.company_of(job, self.env), "example-co")
        (false / ".git").write_bytes(b"gitdir: \xff\xfe")
        self.assertRaises(W.Unreadable, W.company_of, false, self.env)
        (false / ".git").unlink()
        os.symlink(".git", false / ".git")
        self.assertRaises(W.Unreadable, W.company_of, false, self.env)
        (false / ".git").unlink()
        # None at all, or a repository of its own there: no default company for these either.
        (false / "src").mkdir()
        for f in (false, false / "src"):
            self.assertRaisesRegex(W.Unreadable, "no .git file says of which repository", W.company_of, f, self.env)
        (false / ".git").mkdir()
        self.assertRaisesRegex(W.Unreadable, "no .git file says of which repository", W.company_of, false, self.env)
        (false / ".git").rmdir()
        for text in ("", "gitdir: ", "gitdir: ../shop/.git/worktrees", f"gitdir: {shop}/.git/modules/sub", "what is this"):
            (false / ".git").write_text(text)
            for f in (false, self.folder(".local", "state", "ghost-shift", "worktrees", "job2", "src")):
                self.assertRaisesRegex(W.Unreadable, "in a form known here", W.company_of, f, self.env)
        # A submodule in a worktree has such a file too: the worktree around it says whose it is.
        (job / "sub").mkdir()
        (job / "sub" / ".git").write_text(f"gitdir: {shop}/.git/worktrees/job1/modules/sub\n")
        self.assertEqual(W.company_of(job / "sub", self.env), "example-co")

    def worktree(self, shop, job, *more):
        git = ["git", "-C", str(shop), *more, "-c", "user.name=T", "-c", "user.email=t@example.com"]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", str(job)]):
            subprocess.run([*git, *args], check=True, capture_output=True)

    def test_a_folder_that_borrows_a_worktrees_git_file_is_not_that_worktree(self):
        """A link to a genuine worktree's .git file reads like it: the repository it names names the other folder."""
        trees = self.folder(".local", "state", "ghost-shift", "worktrees")
        self.worktree(self.folder("work", "shop"), trees / "job1")
        self.config({"companyFolders": {"~/work": "example-co"}, "company": "other-co"})
        false = self.folder(".local", "state", "ghost-shift", "worktrees", "job2", "src").parent
        for target in (trees / "job1" / ".git", "../job1/.git", self.root / "work" / "shop" / ".git"):
            os.symlink(target, false / ".git")
            for f in (false, false / "src"):
                self.assertRaisesRegex(W.Unreadable, "is a link and no file of its own", W.company_of, f, self.env)
            (false / ".git").unlink()
        os.link(trees / "job1" / ".git", false / ".git")
        self.assertRaisesRegex(W.Unreadable, "doesn't name it", W.company_of, false, self.env)
        self.assertEqual(W.company_of(trees / "job1", self.env), "example-co", "the genuine one")
        # A folder whose .git is a link to the repository's: the worktree is that repository's, not this folder's.
        alias, kept = self.folder("alias"), (trees / "job1" / ".git").read_text()
        os.symlink(self.root / "work" / "shop" / ".git", alias / ".git")
        (trees / "job1" / ".git").write_text(kept.replace(str(self.root / "work" / "shop"), str(alias)))
        self.assertRaisesRegex(W.Unreadable, "belongs to another one", W.company_of, trees / "job1", self.env)

    def test_a_git_folder_that_is_a_link_gives_a_worktree_to_nobody(self):
        """Also when it leads to a repository further down in the same folder, which may be another company's."""
        job, outer, inner = self.folder(".local", "state", "ghost-shift", "worktrees") / "job1", self.folder("work", "outer"), self.folder("work", "outer", "vendor", "inner")
        self.worktree(inner, job)
        self.config({"companyFolders": {"~/work": "example-co", "~/work/outer/vendor": "third-co"}, "company": "other-co"})
        self.assertEqual(W.company_of(job, self.env), "third-co", "the repository's own")
        kept, git = (job / ".git").read_text(), inner / ".git"

        def refused():
            self.assertRaisesRegex(W.Unreadable, "is a link or belongs to another one", W.company_of, job, self.env)
        (job / ".git").write_text(kept.replace(str(git), str(outer / ".git")))
        os.symlink("vendor/inner/.git", outer / ".git")
        refused()
        (outer / ".git").unlink()
        for part in ("worktrees", os.path.join("worktrees", "job1")):        # the same by a link within the outer one's own git folder
            at = outer / ".git" / part
            at.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(git / part, at)
            refused()
            at.unlink()
        # And one that lies right, but says that it shares another repository's files.
        (job / ".git").write_text(kept)
        (git / "worktrees" / "job1" / "commondir").write_text(f"{outer}/.git\n")
        refused()
        (git / "worktrees" / "job1" / "commondir").unlink()
        self.assertRaisesRegex(W.Unreadable, "couldn't be read", W.company_of, job, self.env)

    def test_a_worktrees_folder_is_its_repositorys_whatever_the_checkout_has_there_now(self):
        shop, theirs, job = self.folder("work", "shop"), self.folder("theirs", "part"), self.folder(".local", "state", "ghost-shift", "worktrees") / "job1"
        for part in ("part", "named"):
            (self.folder("work", "shop", part) / "a.txt").write_text("x")
        self.worktree(shop, job)
        folders = {"~/work": "example-co", "~/theirs": "other-co"}
        self.config({"companyFolders": folders})
        for part in ("part", "named"):          # the checkout moves on, and has links into another company's folder there
            (shop / part / "a.txt").unlink()
            (shop / part).rmdir()
            os.symlink(theirs, shop / part)
        self.assertEqual([W.company_of(f, self.env) for f in (job, job / "part", shop / "part")], ["example-co", "example-co", "other-co"])
        (shop / "part").unlink()
        self.assertEqual(W.company_of(job / "part", self.env), "example-co", "gone from the checkout")
        # An entry for a folder of the repository holds in its worktree by that name, and a link in the worktree leads where it leads.
        self.config({"companyFolders": {**folders, "~/work/shop/named": "third-co"}})
        self.assertEqual([W.company_of(job / part, self.env) for part in ("named", "part")], ["third-co", "example-co"])
        os.symlink(theirs, job / "out")
        self.config({"companyFolders": folders})
        self.assertEqual(W.company_of(job / "out", self.env), "other-co")

    def test_a_worktree_whose_paths_git_wrote_from_where_they_stand(self):
        shop, job = self.folder("work", "shop"), self.folder(".local", "state", "ghost-shift", "worktrees") / "job1"
        self.worktree(shop, job)
        own = shop / ".git" / "worktrees" / "job1"
        (job / ".git").write_text(f"gitdir: {os.path.relpath(own, job)}\n")
        (own / "gitdir").write_text(f"{os.path.relpath(job / '.git', own)}\n")
        self.config({"companyFolders": {"~/work": "example-co"}, "company": "other-co"})
        self.assertEqual(W.company_of(job, self.env), "example-co")

    def test_a_worktree_of_ghosts_own_copy_is_that_repositorys(self):
        """Where the person has no checkout of it, ghost makes a job's worktree from the copy's mirror.git."""
        copy, trees = self.folder(".local", "share", "ghost-shift", "repositories", "shop"), self.folder(".local", "state", "ghost-shift", "worktrees")
        seed = self.folder("seed")
        git = ["git", "-c", "user.name=T", "-c", "user.email=t@example.com"]
        for args in (["-C", str(seed), "init", "-q"], ["-C", str(seed), "commit", "-q", "--allow-empty", "-m", "x"], ["clone", "-q", "--bare", str(seed), str(copy / "mirror.git")],
                     ["--git-dir", str(copy / "mirror.git"), "worktree", "add", "-q", "--detach", str(trees / "job")]):
            subprocess.run([*git, *args], check=True, capture_output=True)
        for company in ("example-co", "third-co"):
            self.config({"company": "other-co", "repositories": {"shop": {"from": "x", "company": company}}})
            self.assertEqual(W.company_of(trees / "job", self.env), company, "not the default one")


class Wall(Home):
    def tools(self, token="seat-token", sleep=lambda s: None, own="example-co"):
        made = super().tools(token, sleep)
        made.own, made.opened = own, lambda: W.opened(self.env)
        return made

    def test_with_no_company_named_each_tool_reads_its_own(self):
        for tool, args in (("read", {"tool": "tickets"}), ("read", {"tool": "needs_you"}), ("read", {"tool": "usage"}), ("read", {"tool": "evaluation"}), ("search", {"q": "importer"}), ("flow", {})):
            self.store_state.requests.clear()
            failed, got = self.call(tool, args)
            self.assertFalse(failed, got)
            # Each question the store was asked names this company, in its path or as `companies`, and no other.
            named = [q.get("companies") or (p.split("/")[3] if p.startswith("/v1/t/") else None) for _m, p, q in self.asked()]
            self.assertTrue(named, args)
            self.assertEqual(set(named), {"example-co"}, (args, self.asked()))

    def test_every_tool_that_names_a_company_refuses_another_before_anything_is_asked(self):
        for door in ("read", "act", None):
            for tool, args in R.ARGS.items():
                key = "company" if "company" in args or "company" in T.TOOLS[tool][2]["properties"] else "companies"
                if key not in T.TOOLS[tool][2]["properties"] or door == "read" and not T.only_reads(tool):
                    continue
                other = {**args, key: " Other-Co" if key == "company" else ["example-co", "other-co"]}
                failed, got = self.call(door, {"tool": tool, "arguments": other}) if door else self.call(tool, other)
                self.assertTrue(failed, (door, tool))
                self.assertEqual(got["failure"], "another_company", (door, tool, got))
                self.assertIn("this session belongs to example-co", got["error"])
                self.assertIn("bromigos mcp open", got["error"])
        self.assertTrue(self.call("search", {"q": "importer", "companies": ["other-co"]})[0])
        for given in ("x; rm -rf ~", "$(id)", "`id`", "other-co\nand more"):        # never in a command somebody may copy
            failed, got = self.call("pages", {"company": given})
            self.assertTrue(failed)
            self.assertNotIn("bromigos mcp open", got["error"])
        self.assertEqual(self.asked(), [])
        lines = [json.loads(line) for line in (self.root / "state" / T.AUDIT_FILE).read_text().splitlines()]
        self.assertIn("tell_lead", {line["tool"] for line in lines}, "a write that was stopped is kept, as any refused one")

    def test_what_a_person_opened_is_open_until_it_lapses(self):
        self.assertEqual(W.opened(self.env), {})
        until = W.open_for_a_while("other-co", self.env)
        self.assertIsNone(self.tools()._another({"company": "other-co"}))
        self.assertIsNotNone(self.tools()._another({"companies": ["other-co", "third-co"]}))
        self.assertEqual(self.tools()._companies(None), ["example-co"], "and it is still read only where it is named")
        with unittest.mock.patch.object(T.Tools, "_get", lambda *_a: {"sub": "s", "tenants": [{"slug": s, "role": "member"} for s in ("example-co", "other-co", "third-co")]}):
            self.assertEqual([[c["company"] for c in self.tools(own=own).call("read", {"tool": "seat"})[1]["answer"]["companies"]] for own in ("example-co", None)],
                             [["example-co"], ["example-co", "other-co", "third-co"]])
        self.assertEqual(W.opened(self.env, lambda: until + 1), {})
        path = self.root / ".local" / "state" / W.OPEN_FILE
        path.write_text(json.dumps({"other-co": until + 10 * W.OPEN_S}))
        self.assertEqual(W.opened(self.env), {}, "no longer than the command gives")
        # Damaged, it opens nothing and is said; the command writes it anew.
        for text in ("[", "[]"):
            path.write_text(text)
            self.assertRaises(W.Unreadable, W.opened, self.env)
            self.assertIn("so none counts as open", self.tools()._another({"company": "other-co"})["error"])
            self.assertIsNone(self.tools()._another({"company": "example-co"}), "its own stays open")
        W.open_for_a_while("other-co", self.env)
        self.assertEqual(list(W.opened(self.env)), ["other-co"])

    def test_companies_is_a_list_or_nothing_is_read(self):
        # One name that isn't in a list may be taken for a list of one, but never past the wall.
        # An empty one that is no list names nothing, and isn't "all" for that.
        both = ("example-co", None)
        for given, owns in (({"other-co": 1}, both), (7, both), ("other-co", ("example-co",)), ({}, both), ("", both), (0, both), (False, both)):
            for own in owns:
                for tool, args in (("flow", {}), ("search", {"q": "importer"}), ("tickets", {}), ("read", {"tool": "tickets"})):
                    whole = {**args, "arguments": {"companies": given}} if tool == "read" else {**args, "companies": given}
                    self.assertTrue(self.tools(own=own).call(tool, whole)[0], (tool, given, own))
        self.assertEqual(self.asked(), [])
        self.assertEqual([self.tools(own=None).call("tickets", {"companies": given})[0] for given in (None, [])], [False, False], "neither names any")

    def test_where_no_company_is_known_each_call_names_one(self):
        tools = self.tools(own=None)
        tools.must_name = True
        for tool, args in (("flow", {}), ("search", {"q": "importer"}), ("tickets", {}), ("needs_you", {}), ("read", {"tool": "usage"}), ("act", {"tool": "evaluation"}), ("tickets", {"companies": []})):
            failed, got = tools.call(tool, args)
            self.assertTrue(failed, tool)
            self.assertIn("name one", got["error"], tool)
        self.assertEqual(self.asked(), [])
        self.assertFalse(tools.call("tickets", {"companies": ["example-co"]})[0])
        # `seat` says which there are, so that one can be named, and reads nothing of any (docs/coordinator-mcp.md).
        self.store_state.requests.clear()
        failed, got = tools.call("read", {"tool": "seat"})
        self.assertFalse(failed, got)
        self.assertTrue(got["answer"]["companies"])
        self.assertEqual({key for one in got["answer"]["companies"] for key in one}, {"company", "role"})
        self.assertEqual(self.asked(), [("GET", "/v1/me", {})])

    def test_a_pull_request_of_another_company_is_not_told_of(self):
        entry = lambda n, title: {"number": n, "title": title, "author": "them", "url": f"https://git.example/{n}", "place": 1}  # noqa: E731
        self.store_state.members = ["example-co", "other-co"]
        self.store_state.line_of = ("other-co", {**F.LINE, "repos": [{"repo": "other-org/secret", "entries": [entry(8, "Their plan")], "events": []}]})
        for own in ("example-co", None):
            got = json.dumps(self.tools(own=own).call("change", {"company": "example-co", "pr": "other-org/secret#8"})[1])
            self.assertNotIn("Their plan", got)
            self.assertNotIn("git.example", got)
        self.assertIn(("GET", "/v1/line", {"companies": "example-co"}), self.asked())
        # The other way round: the other company's own line has its own, and nothing of this one's.
        theirs = self.tools(own="other-co")
        self.assertIn("Their plan", json.dumps(theirs.call("change", {"company": "other-co", "pr": "other-org/secret#8"})[1]))
        self.store_state.line_of = None
        with unittest.mock.patch.object(F, "LINE", F.line([entry(35, "Our plan")])):
            self.assertIn("Our plan", json.dumps(self.call("change", {"company": "example-co", "pr": "example-co/widgets#35"})[1]))
            self.assertNotIn("Our plan", json.dumps(theirs.call("change", {"company": "other-co", "pr": "example-co/widgets#35"})[1]))

    def test_a_private_space_is_not_opened_that_way(self):
        got = self.tools().call("act", {"tool": "pages", "arguments": {"company": "personal"}})[1]
        self.assertIn("private space", got["error"])
        self.assertNotIn("bromigos mcp open", got["error"])

    def test_a_task_of_another_company_is_not_shown(self):
        tools = self.tools()
        ours, theirs = (tools.tasks.new("run_job", company, "started")["task_id"] for company in ("example-co", "other-co"))
        self.assertFalse(tools.call("task", {"task_id": ours})[0])
        self.assertFalse(tools.call("task", {"task_id": theirs})[0], "this server began it")
        tools.tasks.begun.clear()
        for opened in (False, True):
            if opened:
                W.open_for_a_while("other-co", self.env)
                self.assertIsNone(tools._another({"company": "other-co"}))
            self.assertEqual(tools.call("task", {"task_id": theirs})[1]["failure"], "another_company", "an id alone names no company, opened or not")
            self.assertFalse(tools.call("task", {"task_id": ours})[0])
        # In a folder nothing names: only what this server began itself.
        lost = self.tools(own=None)
        lost.must_name = True
        begun = lost.tasks.new("run_job", "example-co", "started")["task_id"]
        self.assertFalse(lost.call("task", {"task_id": begun})[0])
        for task in (ours, theirs):
            self.assertIn("wasn't begun in this session", lost.call("task", {"task_id": task})[1]["error"])

    def test_without_it_nothing_changes(self):
        self.assertIsNone(T.Tools(lambda: None).own)
        self.assertIsNone(self.tools(own=None)._another({"company": "other-co"}))


class Command(Home):
    BIN = [sys.executable, str(C.REPO / "bin" / "bromigos-mcp"), "open"]

    def test_only_a_person_at_a_terminal_opens_one(self):
        env = {**os.environ, "HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "s")}
        p = subprocess.run([*self.BIN, "other-co"], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("nothing was opened", p.stderr)
        self.assertEqual(W.opened(env), {})
        ours, theirs = pty.openpty()
        for name, code in (("other-co", 0), ("personal", 2), ("Not a name", 2)):
            self.assertEqual(subprocess.run([*self.BIN, name], env=env, stdin=theirs, stdout=theirs, stderr=subprocess.PIPE).returncode, code, name)
        self.assertIn(b"other-co is open", os.read(ours, 4096))
        self.assertEqual(list(W.opened(env)), ["other-co"])

    @unittest.skipUnless(C.HAVE_MCP, "python-mcp isn't installed")
    def test_another_companys_task_is_neither_read_nor_ended_by_its_id(self):
        env, work = C.OverStdio.env(self), self.folder("work")
        (self.folder("cfg", "ghost-shift") / "ghost.json").write_text(json.dumps({"companyFolders": {str(work): "example-co"}}))
        board = T.Tasks(str(self.root / "state" / "bromigos" / "mcp-tasks"))
        ids = [board.new("run_job", company, "asked")["task_id"] for company in ("example-co", "other-co")]
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientInfo": {"name": "t", "version": "1"},
                "io.modelcontextprotocol/clientCapabilities": {"extensions": {T.TASKS_EXTENSION: {}}}}
        def said(folder, *tasks):
            got, p = [], subprocess.Popen([*self.BIN[:2], "serve", "--folder-company"], cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            try:
                for n, (method, task) in enumerate([(m, t) for t in tasks for m in ("tasks/get", "tasks/cancel")], 1):
                    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": {"taskId": task, "_meta": meta}}) + "\n")
                    p.stdin.flush()
                    got.append(json.loads(p.stdout.readline()))
            finally:
                p.stdin.close()
                p.wait(timeout=30)
                p.stdout.close()
            return got
        for r in said(self.folder("elsewhere"), ids[1]):
            self.assertIn("wasn't begun in this session", r["error"]["message"])
        got = said(work, *ids)
        self.assertEqual([r["result"]["status"] for r in got[:2]], ["working", "cancelled"])
        W.open_for_a_while("other-co", env)
        for r in [*got[2:], *said(work, ids[1])]:
            self.assertIn("that task is of other-co", r["error"]["message"], "opened or not")
        self.assertEqual(board.get(ids[1])["status"], "working", "and it goes on")

    @unittest.skipUnless(C.HAVE_MCP, "python-mcp isn't installed")
    def test_the_server_ghost_starts_in_a_folder_is_that_companys(self):
        env, work = C.OverStdio.env(self), self.folder("work")
        (self.folder("cfg", "ghost-shift") / "ghost.json").write_text(json.dumps({"companyFolders": {str(work): "example-co"}}))

        def said(folder, option=("--folder-company",)):
            asks = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "read", "arguments": {"tool": "pages", "arguments": {"company": "other-co"}}}}]
            p = subprocess.Popen([sys.executable, str(C.REPO / "bin" / "bromigos-mcp"), "serve", *option], cwd=folder, env=env, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            answers = {}
            try:
                for ask in asks:
                    p.stdin.write(json.dumps(ask) + "\n")
                    p.stdin.flush()
                    if "id" in ask:
                        answers[ask["id"]] = json.loads(p.stdout.readline() or "null")
            finally:
                p.stdin.close()
                p.wait(timeout=30)
                err = p.stderr.read()
                p.stdout.close()
                p.stderr.close()
            return answers, p.returncode, err
        answers = said(work)[0]
        self.assertIn("This session belongs to example-co", answers[1]["result"]["instructions"])
        self.assertEqual(answers[2]["result"]["structuredContent"]["failure"], "another_company")
        for folder, option in ((self.folder("elsewhere"), ("--folder-company",)), (work, ())):
            answers = said(folder, option)[0]
            self.assertNotIn("This session belongs", answers[1]["result"]["instructions"])
            self.assertEqual("name the company in each call" in answers[1]["result"]["instructions"], bool(option), "VECTOR's own stays as it was")
            self.assertNotEqual(answers[2]["result"]["structuredContent"].get("failure"), "another_company")
        (self.root / "cfg" / "ghost-shift" / "ghost.json").write_text("{")
        bad = subprocess.run([sys.executable, str(C.REPO / "bin" / "bromigos-mcp"), "serve", "--folder-company"], cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("isn't known", bad.stderr)


if __name__ == "__main__":
    unittest.main()
