"""`bromigos about text`, the report Settings › About's "Copy system info" puts on the
clipboard: every field a bug report starts with (the bromigOS version, the active world, the
kernel, the CPU, the memory, the GPU), read through the stand-ins (fixtures/bin, fixtures/
builtins/theme.py for the theme in force)."""
import json
import os

from cmdtest import CmdTest


class AboutReportTest(CmdTest):
    def theme(self, name, set_=True):
        with open(os.path.join(self.fx, "theme.json"), "w") as f:
            json.dump({"name": name, "set": set_}, f)

    def report(self):
        text = self.cmd("about", "text")["text"]
        return {line.split(" ", 1)[0]: line for line in text.splitlines()}

    def test_the_report_has_every_field(self):
        self.theme("mire")
        lines = self.report()
        self.assertEqual(lines["bromigOS"], "bromigOS 0.1.0 (edge)")
        self.assertEqual(lines["world"], "world mire")
        self.assertEqual(lines["kernel"], f"kernel {os.uname().release} {os.uname().machine}")
        self.assertRegex(lines["CPU"], r"^CPU .+ \(\d+ threads\)$")
        self.assertRegex(lines["memory"], r"^memory \d+\.\d GiB$")
        self.assertEqual(lines["GPU"], "GPU Navi 32 [Radeon RX 7800 XT] (amdgpu)")

    def test_the_den_and_a_colour_theme_say_what_they_are(self):
        self.theme("wick", set_=False)             # never set: the default, the Wick
        self.assertEqual(self.report()["world"], "world wick (the den)")
        self.theme("nord")
        self.assertEqual(self.report()["world"], "world nord (a colour theme, the den behind it)")

    def test_a_name_the_cli_would_not_read_counts_as_the_default(self):
        self.theme("../mire")                      # theme::valid_name refuses it
        self.assertEqual(self.report()["world"], "world wick (the den)")

    def test_no_theme_answer_still_makes_the_report(self):
        with open(os.path.join(self.fx, "theme.json"), "w") as f:
            f.write("not json")                    # the stand-in fails, as a broken CLI would
        lines = self.report()
        self.assertEqual(lines["world"], "world ?")
        self.assertIn("kernel", lines)

    def test_status_names_the_world(self):
        self.theme("tidewell")
        d = self.cmd("about")
        self.assertEqual(d["world"], {"name": "tidewell", "kind": "world"})
