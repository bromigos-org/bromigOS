"""`bromigos connect claude`: a subscription into the Claude pool every company shares, against the
stand-in receiver (fake_command.py) and a stand-in `claude setup-token` (no browser, no account).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_claude.py
"""
import contextlib
import io

from test_connect import CONNECT
from test_ghosts import Base, G  # noqa: F401

import bromigos_claude_connect as CC

TOKEN = "sk-ant-oat01-" + "Ab3_-x" * 15 + "Zq9w"
# What `claude setup-token` prints, roughly: colour, the token wrapped over two lines with the
# terminal's indent, a blank line, then how to use it.
PRINTED = ("\x1b[32m✓\x1b[0m Long-lived authentication token created successfully!\r\n\r\n"
           "Your OAuth token (valid for 1 year):\r\n\r\n" + TOKEN[:60] + "\r\n" + TOKEN[60:] + "\r\n\r\n"
           "Store this token securely. You won't be able to see it again.\r\n")


def setup_printing(text, chunk=7, status=0):
    """A stand-in `claude setup-token`: its output in small pieces through the shield."""
    shown = []

    def run(shield):
        data = text.encode()
        for i in range(0, len(data), chunk):
            shown.append(shield.feed(data[i:i + chunk]))
        return status
    return run, shown


class Shield(Base):
    def test_nothing_of_the_token_reaches_the_terminal(self):
        for chunk in (1, 3, 7, 50, 1000):
            run, shown = setup_printing(PRINTED, chunk)
            shield = CC.Shield()
            run(shield)
            seen = b"".join(shown).decode()
            self.assertIn("Your OAuth token", seen)
            self.assertIn("[the token: not shown]", seen)
            for piece in (TOKEN[:12], TOKEN[20:40], TOKEN[60:], "sk-a", "Store this token"):
                self.assertNotIn(piece, seen, (chunk, piece))
            self.assertEqual(shield.token(), TOKEN, chunk)

    def test_the_token_is_cut_at_a_blank_line_or_a_stranger(self):
        self.assertEqual(CC.token_in("x " + TOKEN + "\n\nStore it"), TOKEN)
        self.assertEqual(CC.token_in(TOKEN + " is yours"), TOKEN)
        self.assertEqual(CC.token_in("no token here"), "")
        self.assertEqual(CC.clean("\x1b[1m" + TOKEN[:5] + "\r\n  " + TOKEN[5:] + "\n"), TOKEN, "add_account.py's clean")


class ConnectClaude(Base):
    def run_claude(self, *argv, setup=None, check=None):
        out, err = io.StringIO(), io.StringIO()
        run, _shown = setup_printing(PRINTED)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.claude(list(argv), setup=setup or run, check=check or (lambda token: (token == TOKEN, "")))
        return code, out.getvalue(), err.getvalue()

    def test_the_next_free_number_for_every_company(self):
        code, out, err = self.run_claude("--label", "company address")
        self.assertEqual((code, err), (0, ""), out)
        [sent] = self.store.command.claude
        self.assertEqual(sent, {"number": 3, "token": TOKEN, "rotate": False, "surface": "cli", "label": "company address"})
        self.assertNotIn(TOKEN[13:], out + err, "never printed")
        self.assertIn(f"Stored Claude account 3 ({len(TOKEN)} characters, ending ••••Zq9w; it signed in)", out)
        self.assertIn("Every company's broker", out)

    def test_rotate_and_a_label_alone(self):
        self.assertEqual(self.run_claude("--rotate", "2")[0], 0)
        self.assertEqual(self.store.command.claude[-1]["number"], 2)
        self.assertIs(self.store.command.claude[-1]["rotate"], True)
        code, _out, _err = self.run_claude("--number", "1", "--label", "personal")
        self.assertEqual(code, 0)
        self.assertEqual(self.store.command.claude[-1], {"number": 1, "label": "personal", "surface": "cli"})

    def test_refusals_store_nothing(self):
        for argv in (("--company", "example-co"), ("--rotate", "9"), ("--number", "9", "--label", "x"), ("--number", "1"),
                     ("--rotate", "1", "--number", "1"), ("--label", "<b>"), ("--rotate", "x"), ("--token", TOKEN)):
            code, _out, err = self.run_claude(*argv)
            self.assertNotEqual(code, 0, argv)
            self.assertNotIn(TOKEN, err)
        code, _out, err = self.run_claude(check=lambda token: (False, f"401 for {token}".replace(token, "<token>")))
        self.assertEqual(code, G.DENIED)
        self.assertIn("did not sign in", err)
        run, _ = setup_printing("Sign-in cancelled.\r\n", status=1)
        self.assertEqual(self.run_claude(setup=run)[0], G.DENIED)
        run, _ = setup_printing("sk-ant-oat01-short\r\n")
        self.assertEqual(self.run_claude(setup=run)[0], G.DENIED)
        self.assertEqual(self.store.command.claude, [])

    def test_a_receiver_older_than_the_pool(self):
        self.store.command.no_claude_route = True
        code, _out, err = self.run_claude()
        self.assertEqual(code, G.DENIED)
        self.assertIn("older than this bromigos", err)
