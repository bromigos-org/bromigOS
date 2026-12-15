"""`bromigos context`: a person's instructions, Agent Skills and a company's pages out as one Agent
Plugin folder (or zip), and back in: skills into ~/.agents/skills, the instructions as the OpenCode
AGENTS.md when there is none, the pages as the company's Dossiers through the stand-in store.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_context.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import pathlib
import zipfile

import fake
from test_ghosts import REPO, Base, G  # noqa: F401

import bromigos_context as C


def load_cli():
    loader = importlib.machinery.SourceFileLoader("context_cli", str(REPO / "bin" / "bromigos-context"))
    spec = importlib.util.spec_from_loader("context_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


CLI = load_cli()
KEY = "sk-ant-" + "k" * 30


def skill(name, description=None, body="Steps.\n"):
    return f"---\nname: {name}\ndescription: {description or f'Does {name}. Use it when {name} comes up.'}\n---\n\n{body}"


class ContextTest(Base):
    def setUp(self):
        super().setUp()
        self.home = self.root / "home"
        self.config = self.root / "config"

    def put(self, path, text):
        path = pathlib.Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CLI.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_export_is_an_agent_plugin_with_instructions_skills_and_pages(self):
        self.put(self.home / ".codex" / "AGENTS.md", f"Be brief. My key is {KEY}.\n")
        self.put(self.home / ".agents" / "skills" / "pdf-tools" / "SKILL.md", skill("pdf-tools"))
        self.put(self.home / ".agents" / "skills" / "pdf-tools" / "scripts" / "run.sh", "echo hi\n")
        self.put(self.root / "claude" / "skills" / "pdf-tools" / "SKILL.md", skill("pdf-tools", "An older copy."))
        self.put(self.root / "claude" / "skills" / "notes" / "SKILL.md", skill("notes"))
        self.put(self.root / "claude" / "skills" / "Bad_Name" / "SKILL.md", skill("Bad_Name"))
        self.put(self.home / ".agents" / "skills" / "leaky" / "SKILL.md", skill("leaky", body=f"export TOKEN={KEY}\n"))
        out = self.root / "bundle"
        code, stdout, stderr = self.cli("export", "--out", str(out), "--company", fake.COMPANY)
        self.assertEqual(code, 1, stderr)            # two skills were left out, and named
        manifest = json.loads((out / "plugin.json").read_text())
        self.assertEqual(manifest["$schema"], C.SCHEMA)
        self.assertEqual(manifest["name"], "my-context")
        ext = manifest["extensions"]["org.bromigos"]
        self.assertEqual(ext["format"], C.FORMAT)
        self.assertEqual(ext["skills"], ["notes", "pdf-tools"])
        self.assertEqual(ext["instructions"], {"file": "AGENTS.md", "from": "codex"})
        agents = (out / "AGENTS.md").read_text()
        self.assertIn("Be brief.", agents)
        self.assertNotIn(KEY, agents)
        self.assertIn("Steps.", (out / "skills" / "pdf-tools" / "SKILL.md").read_text())
        self.assertNotIn("older copy", (out / "skills" / "pdf-tools" / "SKILL.md").read_text())
        self.assertTrue((out / "skills" / "pdf-tools" / "scripts" / "run.sh").is_file())
        self.assertFalse((out / "skills" / "Bad_Name").exists())
        self.assertFalse((out / "skills" / "leaky").exists())
        self.assertIn("Left out Bad_Name: its name", stdout)
        self.assertIn("Left out leaky: it has something shaped like a secret", stdout)
        self.assertEqual([p["title"] for p in ext["pages"]], ["Money"])   # the other one's store has no live doc
        self.assertIn("left out the page 'Weekly notes'", stderr)
        money = next(p for p in ext["pages"] if p["title"] == "Money")
        text = (out / money["file"]).read_text()
        self.assertTrue(text.startswith("# Money\n\nRevenue, costs and margins"))
        self.assertIn("- [x] Price the studio plan", text)
        self.assertIn("Every number is in cents.", text)

    def test_export_as_a_zip_keeps_the_folder_at_its_top_and_refuses_an_existing_target(self):
        self.put(self.home / ".agents" / "skills" / "notes" / "SKILL.md", skill("notes"))
        target = self.root / "ctx.zip"
        code, _, stderr = self.cli("export", "--out", str(target))
        self.assertEqual(code, 0, stderr)
        names = zipfile.ZipFile(target).namelist()
        self.assertIn("my-context/plugin.json", names)
        self.assertIn("my-context/skills/notes/SKILL.md", names)
        code, _, stderr = self.cli("export", "--out", str(target))
        self.assertEqual(code, G.BAD)
        self.assertIn("is there already", stderr)

    def test_import_checks_first_then_brings_skills_instructions_and_pages_in(self):
        self.put(self.home / ".agents" / "skills" / "notes" / "SKILL.md", skill("notes"))
        self.put(self.home / ".codex" / "AGENTS.md", "Be brief.\n")
        bundle = self.root / "ctx.zip"
        self.assertEqual(self.cli("export", "--out", str(bundle), "--company", fake.COMPANY)[0], 0)
        # A new computer: nothing of theirs yet.
        for path in (self.home / ".agents", self.home / ".codex"):
            import shutil
            shutil.rmtree(path)
        code, stdout, stderr = self.cli("import", str(bundle), "--check", "--company", fake.COMPANY)
        self.assertEqual(code, 0, stderr)
        self.assertIn("Would bring in my-context", stdout)
        self.assertFalse((self.home / ".agents" / "skills" / "notes").exists())
        self.assertEqual([p for p in self.store.posts if p[1].endswith("/pages")], [])
        code, stdout, stderr = self.cli("import", str(bundle), "--company", fake.COMPANY, "--claude", "--json")
        self.assertEqual(code, 0, stderr)
        doc = json.loads(stdout)
        self.assertEqual(doc["skills"]["added"], ["notes"])
        self.assertTrue((self.home / ".agents" / "skills" / "notes" / "SKILL.md").is_file())
        self.assertTrue((self.root / "claude" / "skills" / "notes" / "SKILL.md").is_file())
        self.assertEqual((self.config / "opencode" / "AGENTS.md").read_text(), "Be brief.\n")
        posts = [p for p in self.store.posts if p[1].endswith(f"/v1/t/{fake.COMPANY}/pages")]
        self.assertEqual(len(posts), len(doc["pages"]))
        self.assertTrue(posts)
        self.assertEqual(posts[0][2]["widgets"][0]["kind"], "note")
        self.assertTrue(posts[0][2]["key"].startswith("context-"))
        # Again: the skill and the instructions are kept as they are.
        code, stdout, _ = self.cli("import", str(bundle))
        self.assertIn("1 kept as you had them (--force replaces them)", stdout)
        self.assertIn("you have your own at", stdout)
        self.assertIn("add --company NAME", stdout)

    def test_import_takes_another_vendors_plugin_and_refuses_what_is_not_one(self):
        plugin = self.root / "their-plugin"
        self.put(plugin / "plugin.json", json.dumps({"$schema": C.SCHEMA, "name": "their-plugin"}))
        self.put(plugin / "skills" / "deploy" / "SKILL.md", skill("deploy"))
        self.put(plugin / "skills" / "Nope" / "SKILL.md", skill("Nope"))
        code, stdout, _ = self.cli("import", str(plugin))
        self.assertEqual(code, 1)
        self.assertTrue((self.home / ".agents" / "skills" / "deploy" / "SKILL.md").is_file())
        self.assertIn("Left out Nope", stdout)
        self.put(self.root / "plain" / "readme.md", "hi")
        code, _, stderr = self.cli("import", str(self.root / "plain"))
        self.assertEqual(code, G.BAD)
        self.assertIn("no plugin.json", stderr)
        evil = self.root / "evil.zip"
        with zipfile.ZipFile(evil, "w") as z:
            z.writestr("plugin.json", json.dumps({"$schema": C.SCHEMA, "name": "x"}))
            z.writestr("../outside.txt", "no")
        code, _, stderr = self.cli("import", str(evil))
        self.assertEqual(code, G.BAD)
        self.assertIn("outside its folder", stderr)
        wrong = self.put(self.root / "wrong" / "plugin.json", json.dumps({"$schema": "https://example.com/x", "name": "x"}))
        code, _, stderr = self.cli("import", str(wrong.parent))
        self.assertIn("not an Agent Plugins", stderr)

    def test_skill_rules(self):
        self.assertIsNone(C.skill_problem(skill("ok-one"), "ok-one"))
        self.assertIn("not its folder's name", C.skill_problem(skill("a"), "b"))
        self.assertIn("no description", C.skill_problem("---\nname: a\n---\n", "a"))
        self.assertIn("no frontmatter", C.skill_problem("just words", "a"))
        self.assertIn("over 1024", C.skill_problem(skill("a", "d" * 1025), "a"))
