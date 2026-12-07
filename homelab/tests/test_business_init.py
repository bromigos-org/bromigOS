import json
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from bromigos_homelab.business import manifest as M
from bromigos_homelab.business.routing import Value

ROOT = Path(__file__).resolve().parents[1]


class CompanyInitTests(unittest.TestCase):
    def invoke(self, path: Path, document: dict[str, Value], *flags: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(ROOT / "bin/bromigos-business"), "init", str(path), "--json", *flags],
                              input=json.dumps(document), capture_output=True, text=True, timeout=10, check=False)

    def test_missing_identity_creates_only_nonrunnable_draft(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "company.yaml"
            result = self.invoke(target, {"id": "new-co", "name": "New Co"})
            self.assertEqual(result.returncode, 0, result.stderr)
            reply = json.loads(result.stdout)
            self.assertEqual(reply["status"], "draft")
            self.assertIn("github", reply["missing"])
            self.assertFalse(target.exists())
            draft = Path(reply["path"])
            self.assertEqual(json.loads(draft.read_text())["id"], "new-co")
            self.assertEqual(stat.S_IMODE(draft.stat().st_mode), 0o600)
            self.assertRaises(M.ManifestError, M.load, draft)

    def test_complete_company_is_valid_private_and_never_overwritten(self):
        doc = M.load(ROOT / "tests/fixtures/business/example-co.yaml")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "company.yaml"
            result = self.invoke(target, doc)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "ready")
            self.assertEqual(M.load(target), doc)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            before = target.read_bytes()
            doc["name"] = "Changed Co"
            result = self.invoke(target, doc, "--replace-draft")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(target.read_bytes(), before)

    def test_draft_requires_explicit_replacement_and_can_be_promoted(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "company.yaml"
            self.assertEqual(self.invoke(target, {"id": "new-co"}).returncode, 0)
            self.assertEqual(self.invoke(target, {"id": "new-co", "name": "New Co"}).returncode, 2)
            result = self.invoke(target, {"id": "new-co", "name": "New Co"}, "--replace-draft")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(json.loads(Path(str(target) + ".draft.json").read_text())["name"], "New Co")
            doc = M.load(ROOT / "tests/fixtures/business/example-co.yaml")
            result = self.invoke(target, doc, "--replace-draft")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(M.load(target)["name"], doc["name"])

    def test_invalid_inputs_and_destination_symlinks_write_nothing(self):
        cases = [{"id": "bad id"}, {"api_key": "must-not-save"}, {"policy": {"api_key": "must-not-save"}},
                 {"models": {"work_gpt": {"model": 42}}}]
        for doc in cases:
            with self.subTest(document=doc), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "company.yaml"
                self.assertEqual(self.invoke(target, doc).returncode, 1)
                self.assertEqual(list(Path(directory).iterdir()), [])
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "company.yaml"
            victim = Path(directory) / "victim"
            victim.write_text("untouched")
            Path(str(target) + ".draft.json").symlink_to(victim)
            self.assertEqual(self.invoke(target, {"id": "new-co"}, "--replace-draft").returncode, 2)
            self.assertEqual(victim.read_text(), "untouched")
