"""Settings › Network › Lab's private network (settings/pages/network.py, names_view): what the row
says for each answer of `bromigos lab network names --json`, and when it offers the one-action Fix.
No window, no real `bromigos`."""
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(DESKTOP, "settings"), os.path.join(DESKTOP, "lib")]

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # noqa: F401
    HAVE_GTK = True
except (ImportError, ValueError):
    HAVE_GTK = False


def page_module():
    spec = importlib.util.spec_from_file_location("network_page", os.path.join(DESKTOP, "settings", "pages", "network.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def f(id, status, detail="", fix=""):
    return {"id": id, "check": "names", "title": id, "status": status, "detail": detail, "fix": fix}


OK = {"ok": True, "findings": [f("names.resolver", "ok"), f("names.accept", "ok"), f("names.self", "ok"),
                               f("names.peer.builder", "ok")]}


@unittest.skipUnless(HAVE_GTK, "GTK 4 and libadwaita's Python bindings aren't installed")
class NamesView(unittest.TestCase):
    def setUp(self):
        self.m = page_module()

    def test_resolving_offers_no_fix(self):
        v = self.m.names_view(OK)
        self.assertFalse(v["fix"])
        self.assertIn("2 machines checked", v["subtitle"])
        self.assertIn("never your router's", v["hint"])

    def test_the_router_answering_offers_the_one_action(self):
        doc = {"ok": False, "findings": [
            f("names.resolver", "fail", "systemd-resolved isn't running", "Repair it: bromigos lab network names --fix"),
            f("names.self", "fail", "desk.net.example answers 192.0.2.1: your router, not the machine")]}
        v = self.m.names_view(doc)
        self.assertTrue(v["fix"])
        self.assertIn("systemd-resolved isn't running", v["subtitle"])
        self.assertIn("asks for your password once", v["hint"])
        self.assertEqual(self.m.NAMES_FIX[:2], ["pkexec", "/usr/lib/bromigos/bin/bromigos-lab"],
                         "one password prompt, for the whole repair")

    def test_fragile_offers_fix_too(self):
        doc = {"ok": True, "findings": [f("names.resolver", "warn", "/etc/resolv.conf is a plain file"),
                                        f("names.self", "ok")]}
        v = self.m.names_view(doc)
        self.assertTrue(v["fix"])
        self.assertIn("fragile", v["subtitle"])

    def test_not_on_a_lab_network_hides_the_group(self):
        self.assertIsNone(self.m.names_view({"ok": True, "findings": [f("names.network", "skip")]}))

    def test_no_answer_says_so(self):
        v = self.m.names_view(None, "bromigos: unknown command lab")
        self.assertIn("Not checked: bromigos: unknown command lab", v["subtitle"])
        self.assertFalse(v["fix"])


if __name__ == "__main__":
    unittest.main()
