"""The other doctors in `bromigos doctor`'s one list: each asked with its own command, stood in here. All four
together, each one failing or slow without hiding the others, and a computer that has none of them."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "lib")]
import bromigos_doctor as D  # noqa: E402
import bromigos_doctor_sources as S  # noqa: E402
from fake_computer import NOW, Computer  # noqa: E402
from test_doctor import FIELDS  # noqa: E402

LAB = {"configured": True, "findings": [
    {"id": "tls.grafana.example", "check": "tls", "title": "TLS certificate of grafana.example", "status": "fail",
     "detail": "expired 2026-10-21", "fix": "Renew it, then reload the service.", "source": "grafana"},
    {"id": "disk.box", "check": "disk", "title": "box's root disk", "status": "ok", "detail": "40% used", "fix": ""},
    {"id": "backups.media", "check": "backups", "title": "Backups (media)", "status": "skip", "detail": "didn't answer", "fix": ""}]}
GHOST = {"rows": [{"address": "builder", "unavailable": False}, {"address": "painter", "unavailable": True}],
         "roles": [{"role": "deep", "spent": {"resets_at": "2026-11-02T00:00:00Z"}}, {"role": "fast"}]}
FLEET = {"company": "example-co", "last_run": {"at": "2026-10-30T09:20:00Z", "result": "filed", "words": "a new digest",
         "digest_url": "https://git.example/shift/7", "findings": [
             {"id": "lanes:big", "check": "lanes", "status": "warn", "what": "Work waits 31 minutes for a runner", "where": "the big lane",
              "since": NOW - 7200_000, "confidence": "sure", "detail": "3 runs wait.", "fix": {"say": "Its ticket: EX-12", "commands": []},
              "safe_to_automate": True, "proof": {"look": "the wait is under 10 minutes", "helped": None}}]}}
COMMANDS = {"bromigos-lab": ("lab", LAB), "ghost": ("ghost", GHOST), "bromigos-shift": ("fleet", FLEET)}


class Sources(unittest.TestCase):
    def setUp(self):
        self.pc = Computer()
        self.addCleanup(self.pc.close)
        for quick in (mock.patch.object(D, "SETTLE_S", 0), mock.patch.object(D, "lab_names", lambda env: [])):
            quick.start()
            self.addCleanup(quick.stop)

    def connect(self, *which):
        """Install and set up these parts, each with its stand-in command and a healthy or broken answer."""
        for name in which:
            source, doc = COMMANDS[name]
            self.says(name, json.dumps(doc))
            if source == "ghost":
                self.config("ghost-shift/ghost.json", "{}")
            if source == "fleet":
                self.config("bromigos/ghosts.toml", 'url = "https://store.example"\n')

    def says(self, name, text, code=0, beside="", first=""):
        self.pc.write(f"{name}.out", text)
        self.pc.write(f"{name}.err", beside)
        p = self.pc.bin / name
        p.write_text(f'#!/bin/sh\necho "{name} $*" >> "$FAKE/log"\n{first}\ncat "$FAKE/{name}.err" >&2\ncat "$FAKE/{name}.out"\nexit {code}\n')
        p.chmod(0o755)

    def config(self, rel, text):
        p = self.pc.home / ".config" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def ask(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = D.main(list(args), env=self.pc.env())
        return code, out.getvalue()

    def doc(self, *args):
        code, out = self.ask("--json", *args)
        doc = json.loads(out)
        for f in doc["findings"]:
            self.assertEqual(set(f), FIELDS)
        return code, doc

    def states(self, doc):
        return {s["source"]: s["state"] for s in doc["sources"]}


class OneList(Sources):
    def test_four_sources_in_one_list(self):
        self.connect(*COMMANDS)
        self.pc.disk_space(98)
        code, doc = self.doc()
        self.assertEqual((code, set(self.states(doc).values())), (1, {"read"}))
        wrong = [(f["source"], f["status"], f["id"]) for f in doc["findings"] if f["status"] != "ok"]
        self.assertEqual(wrong, [("computer", "fail", "disk./"), ("lab", "fail", "lab.tls.grafana.example"),
                                 ("ghost", "warn", "ghost.models.jobs"), ("ghost", "warn", "ghost.models.spent.deep"),
                                 ("fleet", "warn", "fleet.lanes:big"), ("lab", "unknown", "lab.backups.media")])
        self.assertEqual(doc["summary"], {"fail": 2, "warn": 3, "unknown": 1, "ok": 9})
        _, text = self.ask()
        for words in ("PROBLEM  The system drive is 98% full", "PROBLEM  The lab: TLS certificate of grafana.example",
                      "LOOK     Ghost: 1 job has no model to run on: painter", "LOOK     The ghosts' shift: Work waits 31 minutes for a runner",
                      "Where: example-co: the big lane. Since: 2 h ago. Confidence: sure.", "ok       The lab: 1 thing is fine"):
            self.assertIn(words, text)
        self.assertTrue(text.endswith("5 to look at, 1 that can't be told.\n"), text)

    def test_what_a_source_doesnt_say_stays_unknown(self):
        self.connect("bromigos-lab")
        f = next(f for f in self.doc()[1]["findings"] if f["id"] == "lab.tls.grafana.example")
        self.assertEqual((f["since"], f["confidence"], f["safe_to_automate"], f["proof"]["helped"]), (None, "unknown", False, None))

    def test_each_is_asked_with_its_own_command_and_only_to_look(self):
        self.connect(*COMMANDS)
        self.ask("--fix")
        self.assertEqual(sorted(x for x in self.pc.log() if x.split()[0] in COMMANDS),
                         ["bromigos-lab doctor --json", "bromigos-shift doctor --json", "ghost doctor --models --json"])

    def test_fix_never_runs_what_a_source_says(self):
        """The fleet's finding above says it is safe to automate; only this computer's own can be."""
        doc = json.loads(json.dumps(FLEET))
        doc["last_run"]["findings"][0]["fix"]["commands"] = ["touch $FAKE/ran", "systemctl --user restart pipewire.service"]
        self.connect("bromigos-shift")
        self.says("bromigos-shift", json.dumps(doc))
        _, out = self.doc("--fix")
        self.assertEqual((out["fixed"], [f["safe_to_automate"] for f in out["findings"] if f["source"] == "fleet"]), ([], [False]))
        self.assertFalse((self.pc.fake / "ran").exists())
        self.assertEqual([x for x in self.pc.log() if "restart" in x], [])

    def test_their_words_cant_steer_the_terminal(self):
        self.connect("bromigos-lab")
        self.says("bromigos-lab", json.dumps({"configured": True, "findings": [
            {"id": "x\x1b[2J", "check": "x", "title": "a\x1b]0;b\nPROBLEM  c", "status": "fail", "detail": "d\r" + "e" * 5000, "fix": "f"}]}))
        for args in ((), ("--json",)):
            _, out = self.ask(*args)
            self.assertNotIn("\x1b", out)
            self.assertNotIn("\\u001b", out)
            self.assertNotIn("e" * 500, out)
        self.assertNotIn("\nPROBLEM  c", self.ask()[1])

    def test_the_lab_networks_names_are_in_it_once(self):
        self.connect("bromigos-lab")
        name = {"id": "names.self", "check": "names", "title": "This computer's own name", "status": "fail", "detail": "", "fix": "Repair it."}
        self.says("bromigos-lab", json.dumps({"configured": True, "findings": [name]}))
        mine = D.finding("network.names.self", "fail", "This computer's own name", say="Repair it.", look="ok")
        with mock.patch.object(D, "lab_names", lambda env: [mine]):
            self.assertEqual([f["id"] for f in self.doc()[1]["findings"] if "names.self" in f["id"]], ["network.names.self"])
        self.assertEqual([f["id"] for f in self.doc()[1]["findings"] if "names.self" in f["id"]], ["lab.names.self"])

    def test_one_source_alone(self):
        self.connect(*COMMANDS)
        _, doc = self.doc("--source", "lab")
        self.assertEqual({f["source"] for f in doc["findings"]}, {"lab"})
        (self.pc.fake / "log").unlink()
        self.doc("--only", "disk")                            # a check of this computer's: nobody else is asked
        self.assertEqual([x for x in self.pc.log() if x.split()[0] in COMMANDS], [])
        self.doc("--source", "fleet", "--company", "example-co")
        self.assertIn("bromigos-shift doctor --json --company example-co", self.pc.log())
        for wrong in (["--company", "Example Co"], ["--source", "lab", "--fix"], ["--source", "lab", "--only", "disk"]):
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                self.ask(*wrong)
            self.assertEqual(e.exception.code, 2)


class NotReached(Sources):
    def test_each_that_fails_is_said_and_hides_nothing(self):
        """No answer, an answer in no form, one that is somebody else's form, and one that takes too long."""
        ways = {"it ends": dict(text="", code=4, beside="the store can't be read\n"), "no JSON": dict(text="<html>"),
                "a list": dict(text="[]"), "another form": dict(text='{"findings": 7, "rows": "x", "last_run": {"findings": [{"since": {}}]}}'),
                "too slow": dict(text="{}", first="sleep 5")}
        for broken in COMMANDS:
            source = COMMANDS[broken][0]
            for way, how in ways.items():
                if (way, source) == ("another form", "fleet"):
                    continue                                 # a finding without words is still one: below
                with self.subTest(source=source, way=way), mock.patch.dict(S.TIMEOUT, {source: 0.3 if way == "too slow" else 20}):
                    self.connect(*COMMANDS)
                    self.says(broken, **how)
                    _, doc = self.doc()
                    self.assertEqual({k for k, v in self.states(doc).items() if v != "read"}, {source})
                    self.assertEqual(self.states(doc)[source], "unavailable")
                    rows = [f for f in doc["findings"] if f["source"] == source]
                    self.assertEqual([(f["id"], f["status"]) for f in rows], [(f"{source}.source", "unknown")])
                    self.assertIn("can't be reached", rows[0]["what"])
                    self.assertEqual({f["source"] for f in doc["findings"]}, {"computer", "lab", "ghost", "fleet"})
        self.says("bromigos-shift", "", 4, "the store can't be read\n")
        self.assertIn("the store can't be read", self.ask()[1])

    def test_a_computer_with_none_of_them_shows_its_own_alone(self):
        code, doc = self.doc()
        self.assertEqual(self.states(doc), {"computer": "read", "lab": "not set up", "ghost": "not set up", "fleet": "not set up"})
        self.assertEqual(({f["source"] for f in doc["findings"]}, code), ({"computer"}, 0))
        self.assertTrue(self.ask()[1].endswith("Nothing to look at.\n"))

    def test_installed_but_not_set_up(self):
        """The programs are there, and nobody connected a lab, a model or a company."""
        self.connect(*COMMANDS)
        (self.pc.home / ".config/ghost-shift/ghost.json").unlink()
        self.config("bromigos/ghosts.toml", 'url = ""\n')
        self.says("bromigos-lab", json.dumps({"configured": False, "findings": [
            {"id": "targets.none", "check": "targets", "title": "AI targets", "status": "skip", "detail": "", "fix": ""}]}))
        _, doc = self.doc()
        self.assertEqual({f["source"] for f in doc["findings"]}, {"computer"})
        self.assertEqual([x for x in self.pc.log() if x.startswith(("ghost ", "bromigos-shift"))], [])


class EachSource(Sources):
    def found(self, source):
        return [f for f in self.doc("--source", source)[1]["findings"]]

    def test_ghosts_sessions(self):
        self.connect("ghost")
        healthy = json.dumps({"rows": [{"address": "builder", "unavailable": False}], "roles": []})
        self.says("ghost", healthy)
        self.assertEqual([f["status"] for f in self.found("ghost")], ["ok"])
        self.says("ghost", healthy, beside="Sessions to your account: 3 of 9 sessions not sent since 10:00.\n")
        f, = self.found("ghost")
        self.assertEqual((f["status"], f["detail"]), ("warn", "3 of 9 sessions not sent since 10:00."))
        self.says("ghost", healthy, beside="Sessions to your account: whether they get through can't be told (x).\n")
        self.assertEqual([f["status"] for f in self.found("ghost")], ["unknown"])

    def test_a_shift_that_doesnt_tell_its_findings(self):
        """What the store holds until the doctor's run puts them there: that it ran, and its digest."""
        self.connect("bromigos-shift")
        last = dict(FLEET["last_run"], findings=None)
        self.says("bromigos-shift", json.dumps({"company": "example-co", "last_run": last}))
        f, = self.found("fleet")
        self.assertEqual((f["id"], f["status"]), ("fleet.shift.findings", "unknown"))
        self.assertIn("https://git.example/shift/7", f["fix"]["say"])
        self.says("bromigos-shift", json.dumps({"company": "example-co", "last_run": None}))
        self.assertEqual([f["id"] for f in self.found("fleet")], ["fleet.shift.run"])
        self.says("bromigos-shift", json.dumps({"company": "example-co", "last_run": dict(last, findings=[])}))
        self.assertEqual([f["status"] for f in self.found("fleet")], ["ok"])

    def test_a_finding_with_fields_of_the_wrong_kind(self):
        self.connect("bromigos-shift")
        odd = {"id": None, "check": 7, "status": "great", "what": None, "since": "soon", "confidence": "very", "fix": "x", "proof": []}
        self.says("bromigos-shift", json.dumps({"company": "example-co", "last_run": dict(FLEET["last_run"], findings=[odd, "x", None])}))
        f, = self.found("fleet")
        self.assertEqual((f["status"], f["since"], f["confidence"]), ("unknown", None, "unknown"))


if __name__ == "__main__":
    unittest.main()
