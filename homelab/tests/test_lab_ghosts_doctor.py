"""`bromigos lab doctor`'s ghosts checks (bromigos_homelab/ghostsdoctor.py): the names a sign-in
needs, and each company's "is everything on", with the resolver, the tailnet and the store
stood in for. Nothing here reads a real lab or a real sign-in.

    PYTHONPATH=lib:../lib python -m unittest discover -s tests -p test_lab_ghosts_doctor.py
"""
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

# bromigos_ghosts is bromigos-core's (the repository's lib/): the homelab package's CI runs with
# PYTHONPATH=lib (homelab/lib) alone
sys.path.append(str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import bromigos_ghosts as G  # noqa: E402
from bromigos_homelab import doctor, ghostsdoctor  # noqa: E402

NET = {"suffix": "tail.example", "self": "desk.tail.example", "interface": "tailscale0", "running": True, "magic_dns": True}


def by_id(findings):
    return {f["id"]: f for f in findings}


class GhostsDoctor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ghosts-doctor-")
        root = pathlib.Path(self.tmp.name)
        (root / "config" / "bromigos").mkdir(parents=True)
        self.config = root / "config" / "bromigos" / "ghosts.toml"
        self.env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(root / "config"), "XDG_CACHE_HOME": str(root / "cache")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def names(self, url, net, resolving, resolvectl=True):
        if url:
            self.config.write_text(f'url = "{url}"\n')
        which = (lambda n: "/usr/bin/" + n if (n != "resolvectl" or resolvectl) else None)
        with mock.patch.object(ghostsdoctor, "tailnet", lambda: net), \
                mock.patch.object(ghostsdoctor, "_resolves", lambda host: host in resolving), \
                mock.patch.object(ghostsdoctor.shutil, "which", which):
            return list(ghostsdoctor.names())

    def test_no_ghosts_config_is_no_check(self):
        self.assertEqual(self.names(None, NET, set()), [])

    def test_everything_resolves(self):
        f = by_id(self.names("https://sessions.tail.example", NET, {"desk.tail.example", "sessions.tail.example"}))
        self.assertEqual({x["status"] for x in f.values()}, {"ok"})
        self.assertIn("ghosts.names.store", f)
        self.assertIn("ghosts.names.tailnet", f)

    def test_tailnet_names_that_do_not_resolve_get_the_resolver_fix(self):
        f = by_id(self.names("https://sessions.tail.example", NET, set()))
        store, own = f["ghosts.names.store"], f["ghosts.names.tailnet"]
        self.assertEqual((store["status"], own["status"]), ("fail", "fail"))
        for x in (store, own):
            self.assertIn("sudo tailscale set --accept-dns=true", x["fix"])
            self.assertIn("sudo resolvectl dns tailscale0 100.100.100.100", x["fix"])
            self.assertIn("sudo resolvectl domain tailscale0 '~tail.example'", x["fix"])
            self.assertIn("#271", x["fix"])

    def test_without_resolvectl_only_the_tailnet_setting(self):
        f = by_id(self.names("https://sessions.tail.example", NET, set(), resolvectl=False))
        self.assertIn("--accept-dns=true", f["ghosts.names.store"]["fix"])
        self.assertNotIn("resolvectl", f["ghosts.names.store"]["fix"])

    def test_a_name_off_the_tailnet_says_where_it_comes_from(self):
        f = by_id(self.names("https://sessions.lab.example", None, set()))
        self.assertEqual(f["ghosts.names.store"]["status"], "fail")
        self.assertIn("ghosts.toml", f["ghosts.names.store"]["fix"])
        self.assertNotIn("ghosts.names.tailnet", f)

    def test_magic_dns_off(self):
        f = by_id(self.names("https://sessions.tail.example", dict(NET, magic_dns=False), {"sessions.tail.example", "desk.tail.example"}))
        self.assertEqual(f["ghosts.names.magicdns"]["status"], "warn")

    def status(self, doc=None, raises=None):
        self.config.write_text('url = "https://sessions.tail.example"\n')

        def view(store, slugs=None):
            if raises:
                raise raises
            return doc
        with mock.patch.object(G, "status_view", view):
            return list(ghostsdoctor.status())

    def test_each_gap_is_a_finding_with_its_fix(self):
        doc = {"companies": [
            {"company": "example-co", "name": "Example Co", "jobs": [], "not_connected": [], "gaps": [
                {"company": "example-co", "id": "signin.google", "severity": "fail", "words": "Google Workspace needs signing in again.",
                 "fix": "bromigos connect google --company example-co"},
                {"company": "example-co", "id": "feed", "severity": "warn", "words": "The lab hasn't reported.", "fix": ""}]},
            {"company": "other-co", "name": "Other Co", "jobs": [{"enabled": True}], "not_connected": [{"id": "github"}], "gaps": []}]}
        f = by_id(self.status(doc))
        g = f["ghosts.status.example-co.signin.google"]
        self.assertEqual((g["status"], g["fix"], g["check"]), ("fail", "bromigos connect google --company example-co", "ghosts"))
        self.assertIn("bromigos ghosts status --company example-co", f["ghosts.status.example-co.feed"]["fix"])
        self.assertEqual(f["ghosts.status.other-co"]["status"], "ok")

    def test_signed_out_is_skipped_unreachable_fails(self):
        f = by_id(self.status(raises=G.SignedOut("you're not signed in. Run `bromigos login` first.")))
        self.assertEqual(f["ghosts.status.signin"]["status"], "skip")
        f = by_id(self.status(raises=G.Unreachable("the store didn't answer")))
        self.assertEqual(f["ghosts.status.store"]["status"], "fail")

    def test_registered_with_the_doctor(self):
        self.assertIn("ghosts.names", doctor.CHECKS)
        self.assertIn("ghosts.status", doctor.CHECKS)


if __name__ == "__main__":
    unittest.main()
