"""`bromigos connect admin` and `bromigos connect token`: a company's own tools' client or token,
read hidden, handed to the lab's receiver, then the lab's own report waited for, against the
stand-in store (fake_command.py). No value is ever printed or put in an argument.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_tools.py
"""
import contextlib
import io
import itertools
from unittest import mock

from test_connect import CONNECT
from test_ghosts import Base, G  # noqa: F401

SECRET = "s3cr3t-value-0000wxyz"
TOKEN = "pat_example_token_000abcd"


class Pipe(io.StringIO):
    def isatty(self):
        return False


class Tty(io.StringIO):
    def isatty(self):
        return True


class ConnectTools(Base):
    def run_connect(self, *argv, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", stdin or Pipe("")):
            code = CONNECT.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_admin_client_from_a_pipe_then_the_lab_reports_it(self):
        code, out, err = self.run_connect("admin", "--company", "example-co", stdin=Pipe(f"admin-client\n{SECRET}\n"))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.store.command.tools[("example-co", "admin")], {"client_id": "admin-client", "client_secret": SECRET})
        self.assertIn("client_secret ending ••••wxyz", out)
        self.assertIn("Connected: the lab reports the admin system of example-co connected", out)
        self.assertNotIn(SECRET, out + err)

    def test_a_token_asked_without_showing_it(self):
        asked = []

        def hidden(prompt):
            asked.append(prompt)
            return TOKEN + "\n"
        with mock.patch("getpass.getpass", hidden):
            code, out, err = self.run_connect("token", "--company", "example-co", "--name", "studio", "--project", "drafts-1", stdin=Tty(""))
        self.assertEqual(code, 0, err)
        self.assertEqual(asked, ["Token (not shown): "])
        self.assertEqual(self.store.command.tools[("example-co", "tool.studio")], {"token": TOKEN, "project_id": "drafts-1"})
        self.assertIn("the studio connection of example-co connected", out)
        self.assertNotIn(TOKEN, out + err)

    def test_a_wrapped_paste_is_one_value(self):
        code, _out, _err = self.run_connect("token", "--company", "example-co", "--name", "studio", "--no-wait",
                                            stdin=Pipe("pat_example_\n   token_000abcd\n"))
        self.assertEqual(code, 0)
        self.assertEqual(self.store.command.tools[("example-co", "tool.studio")], {"token": "pat_example_"})
        # a pipe gives one line a value; the hidden prompt takes the whole paste
        with mock.patch("getpass.getpass", lambda p: "pat_example_\r\n   token_000abcd"):
            self.run_connect("token", "--company", "example-co", "--name", "studio", "--no-wait", stdin=Tty(""))
        self.assertEqual(self.store.command.tools[("example-co", "tool.studio")], {"token": TOKEN})

    def test_the_lab_refuses_it(self):
        self.store.command.tool_report = "refused"
        code, _out, err = self.run_connect("admin", "--company", "example-co", "--name", "funnel", stdin=Pipe(f"funnel-client\n{SECRET}\n"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("refused: invalid_client", err)

    def test_the_lab_never_reports_it(self):
        self.store.command.tool_report = None
        clock = itertools.count(G.now(), 60)
        with mock.patch.object(G, "now", lambda: next(clock)):
            code, _out, err = self.run_connect("token", "--company", "example-co", "--name", "studio", stdin=Pipe(TOKEN + "\n"))
        self.assertEqual(code, 5)
        self.assertIn("bromigos lab doctor", err)

    def test_refusals(self):
        code, _out, err = self.run_connect("token", "--company", "example-co", "--name", "social", stdin=Pipe(TOKEN + "\n"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("funnel, studio", err)
        self.assertEqual(self.run_connect("token", "--company", "example-co", stdin=Pipe(TOKEN))[0], G.BAD)          # a token needs a name
        self.assertEqual(self.run_connect("token", "--company", "example-co", "--name", "studio", "--token", TOKEN)[0], G.BAD)
        self.assertEqual(self.run_connect("admin", "--company", "example-co", "--project", "x")[0], G.BAD)
        self.assertEqual(self.run_connect("token", "--company", "example-co", "--name", "studio", stdin=Pipe("short\n"))[0], G.BAD)
        self.assertEqual(self.run_connect("admin", "--company", "other-co", stdin=Pipe(f"x\n{SECRET}\n"))[0], G.DENIED)
        self.assertFalse(self.store.command.tools)
