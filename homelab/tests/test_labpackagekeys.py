"""`bromigos lab package-keys` (labpackagekeys.py) against a stand-in forge, a stand-in Cloudflare
tool and a stand-in Worker. Nothing reaches Cloudflare, and no token is ever shown."""
import base64
import contextlib
import io
import json
import os
import tempfile
import unittest

from bromigos_homelab import labpackagekeys as P

FORGE = "https://forge.example"
ACCOUNT, PARENT = "a" * 32, "b" * 32
DEPLOY, R2 = "deploy-token-never-shown", "r2-token-never-shown"
GIVEN = {"CLOUDFLARE_ACCOUNT_ID": ACCOUNT, "CLOUDFLARE_API_TOKEN": DEPLOY, "PKGS_PARENT_ACCESS_KEY_ID": PARENT, "PKGS_R2_API_TOKEN": R2,
         "PATH": "/usr/bin", "HOME": "/home/x", "CLOUDFLARE_API_KEY": "another-login"}
N = base64.urlsafe_b64encode(b"\xc1" * 256).decode().rstrip("=")
KEY = {"kid": "one:two", "kty": "RSA", "n": N, "e": "AQAB", "alg": "RS256", "use": "sig"}


class Stand:
    def __init__(self, **with_):
        self.issuer, self.keys, self.status, self.code, self.npx = f"{FORGE}/api/actions", [KEY], 401, 0, "/usr/bin/npx"
        self.said = "Deployed\n  https://pkgs-oidc.someone.workers.dev\n"
        self.fails, self.has, self.r2, self.tried = "", '[{"name": "CF_API_TOKEN", "type": "secret_text"}]', "", []
        self.ran, self.asked, self.answers = [], [], {}
        self.__dict__.update(with_)

    def get(self, url):
        if self.keys is None:
            raise OSError("away")
        return {"issuer": self.issuer} if url.endswith("/openid-configuration") else {"keys": self.keys}

    def refused(self, url):
        self.asked.append(url)
        return self.status

    def run(self, args, cwd, env, words=""):
        assert args[:3] == ["npx", "--yes", P.WRANGLER] and P.re.fullmatch(r"wrangler@\d+\.\d+\.\d+", args[2]), args
        self.ran.append((args[3:], env, words, sorted(os.listdir(cwd))))
        if self.fails and " ".join(args[3:]).startswith(self.fails):
            return 1, "no\n"
        return self.code, self.has if args[3:] == ["secret", "list"] else self.said

    def r2_gives(self, *given):
        self.tried.append(given)
        return self.r2

    def ask(self, prompt, hidden):
        self.asked.append((prompt, hidden))
        return self.answers.get(hidden, "")

    def which(self, tool):
        return self.npx


class PackageKeys(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = tmp.name
        os.makedirs(os.path.join(self.repo, P.FOLDER))
        for name in P.FILES:
            with open(os.path.join(self.repo, P.FOLDER, name), "w") as f:
                f.write('[vars]\nBUCKET = "the-bucket"\n' if name.endswith(".toml") else "")

    def call(self, *argv, world=None, environ=GIVEN, overlay=""):
        self.world, out, self.environ, self.fetched = world or Stand(), io.StringIO(), dict(environ), []

        def fetch(name, override, env, say):
            self.fetched.append(set(self.environ) & set(P.GIVEN))
            return override
        with contextlib.redirect_stdout(out):
            try:
                code = P.package_keys([*argv, "--bromigos", self.repo], world=self.world, environ=self.environ, overlay=lambda key: overlay, fetch=fetch)
            except P.Stop as stop:
                code = stop.code
                print(stop.words)
        text = out.getvalue()
        for value in (DEPLOY, R2):
            self.assertNotIn(value, text)
            self.assertFalse([args for args, *_ in self.world.ran if value in " ".join(args)], "a token on a command line")
        return code, text

    def settings(self):
        args = next(args for args, *_ in self.world.ran if args[0] == "deploy")
        return dict(args[i + 1].split(":", 1) for i, a in enumerate(args) if a == "--var")

    def test_without_apply_nothing_is_asked_or_run(self):
        code, text = self.call("--forge", FORGE)
        self.assertEqual((code, self.world.ran, self.world.asked), (P.OK, [], []))
        self.assertIn("--apply", text)

    def test_the_worker_its_forge_and_its_secret(self):
        code, text = self.call("--forge", FORGE + "/", "--apply")
        self.assertEqual(code, P.OK, text)
        (deploy, env, words, files), (secret, _, given, _) = self.world.ran
        self.assertEqual((deploy[0], "--keep-vars" in deploy, words, files), ("deploy", False, "", ["worker.js", "wrangler.toml"]))
        self.assertEqual(self.settings(), {"FORGE_ISSUER": f"{FORGE}/api/actions", "ACCOUNT_ID": ACCOUNT, "PARENT_ACCESS_KEY_ID": PARENT,
                                           "FORGE_KEYS": json.dumps({"keys": [{f: KEY[f] for f in ("kid", "kty", "n", "e")}]}, separators=(",", ":"))})
        self.assertEqual((secret, given), (["secret", "put", "CF_API_TOKEN"], R2))
        self.assertEqual((env["CLOUDFLARE_API_TOKEN"], env["npm_config_ignore_scripts"]), (DEPLOY, "true"))
        self.assertFalse({"CLOUDFLARE_API_KEY", "PKGS_R2_API_TOKEN"} & set(env), "another login, or the Worker's token")
        self.assertIn("https://pkgs-oidc.someone.workers.dev", text)

    def test_new_keys_keep_everything_else(self):
        code, text = self.call("--keys", "--apply", overlay=FORGE)
        (listed, *_), (deploy, *_) = self.world.ran
        self.assertEqual((code, listed, "--keep-vars" in deploy, set(self.settings())), (P.OK, ["secret", "list"], True, {"FORGE_ISSUER", "FORGE_KEYS"}))
        self.assertIn("not tried: a real job's token", text)

    def test_new_keys_need_a_worker_that_works(self):
        for world in (Stand(has="[]"), Stand(fails="secret list")):
            code, text = self.call("--keys", "--apply", overlay=FORGE, world=world)
            self.assertEqual((code, len(world.ran)), (P.FAILED, 1))
            self.assertIn("Nothing was changed", text)

    def test_a_token_r2_refuses_changes_nothing(self):
        code, text = self.call("--no-forge", "--apply", world=Stand(r2="HTTP 403"))
        self.assertEqual((code, self.world.ran, self.world.tried), (P.FAILED, [], [(ACCOUNT, "the-bucket", PARENT, R2)]))
        self.assertIn("(HTTP 403): nothing was changed", text)

    def test_no_other_program_inherits_what_was_given(self):
        for argv in (("--no-forge",), ("--no-forge", "--apply")):
            self.call(*argv)
            self.assertEqual(self.fetched, [set()], argv)

    def test_a_failure_says_what_changed(self):
        for fails, words in (("deploy", "Whether the Worker changed isn't known"), ("secret put", "already there with the new settings")):
            code, text = self.call("--no-forge", "--apply", world=Stand(fails=fails))
            self.assertEqual((code, self.world.ran[-1][0][0], self.world.asked), (P.FAILED, fails.split()[0], []))
            self.assertIn(words, text)

    def test_no_forge(self):
        self.assertEqual(self.call("--apply")[0], P.MISSING, "which jobs is never guessed")
        self.assertEqual(self.call("--no-forge", "--apply", overlay=FORGE)[0], P.OK)
        self.assertEqual(set(self.settings()), {"ACCOUNT_ID", "PARENT_ACCESS_KEY_ID"})

    def test_a_forge_that_cannot_be_right_changes_nothing(self):
        for what, world in {"away": Stand(keys=None), "no key": Stand(keys=[]), "another kind": Stand(keys=[{"kty": "EC", "kid": "x"}]),
                            "half a key": Stand(keys=[{"kty": "RSA", "kid": "x"}]), "a short one": Stand(keys=[{**KEY, "n": "abc"}]),
                            "no number": Stand(keys=[{**KEY, "n": "*" * 400}]), "no exponent": Stand(keys=[{**KEY, "e": ""}]),
                            "for encryption": Stand(keys=[{**KEY, "use": "enc"}]), "another way to sign": Stand(keys=[{**KEY, "alg": "PS256"}]), "another address": Stand(issuer="https://else.example/api/actions")}.items():
            self.assertEqual((self.call("--forge", FORGE, "--apply", world=world)[0], world.ran), (P.MISSING, []), what)

    def test_only_a_keys_public_half_goes_there(self):
        self.call("--forge", FORGE, "--apply", world=Stand(keys=[{**KEY, "d": "private"}]))
        self.assertNotIn("private", self.settings()["FORGE_KEYS"])

    def test_what_is_asked_for_is_checked_before_anything_changes(self):
        bare = {"PATH": "/usr/bin"}
        code, _ = self.call("--no-forge", "--apply", environ=bare, world=Stand(answers={False: ACCOUNT, True: DEPLOY}))      # the same answer twice
        self.assertEqual((code, [h for p, h in self.world.asked[:4]]), (P.OK, [False, True, False, True]))
        for wrong in ({"CLOUDFLARE_ACCOUNT_ID": "x"}, {"PKGS_PARENT_ACCESS_KEY_ID": R2}, {"CLOUDFLARE_API_TOKEN": "a b"}, {"PKGS_R2_API_TOKEN": ""}):
            self.assertEqual((self.call("--no-forge", "--apply", environ={**GIVEN, **wrong})[0], self.world.ran), (P.MISSING, []), wrong)

    def test_a_failure_is_said_without_a_token(self):
        code, text = self.call("--no-forge", "--apply", world=Stand(code=1, said=f"bad token {DEPLOY}\n"))
        self.assertEqual((code, len(self.world.ran)), (P.FAILED, 1))
        self.assertIn("bad token (hidden)", text)
        for status in (0, 200, 500):
            self.assertEqual(self.call("--no-forge", "--apply", world=Stand(status=status))[0], P.FAILED, status)
        self.assertEqual(self.call("--no-forge", "--apply", world=Stand(said="Deployed"))[0], P.FAILED)

    def test_bad_options(self):
        for argv in (["--nonsense"], ["--forge"], ["--forge", "http://forge.example"], ["--forge", FORGE + "/x"], ["--keys", "--no-forge"], ["--no-forge", "--forge", FORGE]):
            self.assertEqual(self.call(*argv)[0], P.BAD, argv)
        self.assertEqual(self.call("--no-forge", world=Stand(npx=None))[0], P.MISSING)


if __name__ == "__main__":
    unittest.main()
