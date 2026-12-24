"""`bromigos lab testflight-key` (labtestflightkey.py) with a throwaway key, against a stand-in
App Store Connect and a stand-in GitHub CLI. The signature is openssl's own, checked by openssl."""
import base64
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest

from bromigos_homelab import labtestflightkey as T

ISSUER = "12345678-abcd-4bcd-8bcd-1234567890ab"
APP = "org.example.app"


class Stand(T.World):
    def __init__(self, **with_):
        self.status, self.found, self.there, self.refuses, self.missing = 200, [APP], "", "", ""
        self.tokens, self.gh = [], []
        self.__dict__.update(with_)

    def run(self, args, data=b""):
        if args[0] == "openssl":
            return super().run(args, data)
        self.gh.append((args, data))
        if self.refuses and self.refuses in args:
            return 1, b"", "HTTP 403"
        return 0, self.there.encode(), ""

    def apps(self, bundle, token):
        self.tokens.append(token)
        return self.status, {"data": [{"attributes": {"bundleId": b}} for b in self.found]}

    def ask(self, prompt):
        return f" {ISSUER.upper()} "

    def which(self, tool):
        return None if tool == self.missing else tool


class TestFlightKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.file = os.path.join(cls.tmp.name, "AuthKey_ABCDE12345.p8")
        cls.key("P-256", cls.file)
        with open(cls.file, "rb") as f:
            cls.content = f.read()

    @classmethod
    def key(cls, curve, path):
        subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", f"ec_paramgen_curve:{curve}", "-out", path],
                       check=True, capture_output=True)

    def go(self, *extra, file=None, world=None, **environ):
        world, out = world or Stand(), io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code = T.testflight_key([file or self.file, "--repo", "someone/app", "--app", APP, *extra], world, environ, lambda: 1000)
            except T.Stop as stop:
                code = stop.code
                print(stop.words)
        said = out.getvalue()
        for hidden in (ISSUER, "ABCDE12345", base64.b64encode(self.content).decode(), self.content.decode().splitlines()[1]):
            self.assertNotIn(hidden, said)
        return code, said, world

    def sets(self, world):
        return {args[3]: data for args, data in world.gh if args[2] == "set"}

    def test_without_apply_it_only_checks(self):
        code, said, world = self.go()
        self.assertEqual((code, self.sets(world)), (T.OK, {}))
        self.assertIn("--apply", said)

    def test_apply_puts_the_three_values_on_standard_input(self):
        code, _, world = self.go("--apply")
        self.assertEqual(code, T.OK)
        self.assertEqual(self.sets(world), {
            "APP_STORE_CONNECT_KEY_ID": b"ABCDE12345", "APP_STORE_CONNECT_ISSUER_ID": ISSUER.encode(),
            "APP_STORE_CONNECT_API_KEY_BASE64": base64.b64encode(self.content)})
        for args, _ in world.gh:
            self.assertEqual(args[args.index("--repo") + 1], "someone/app")
            self.assertFalse({ISSUER, "ABCDE12345"} & set(args))

    def test_the_token_is_one_apple_can_check(self):
        for _ in range(20):                      # a number in a signature is now and then a byte shorter
            head, body, signature = self.go()[2].tokens[0].split(".")
            read = [json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))) for p in (head, body)]
            self.assertEqual(read, [{"alg": "ES256", "kid": "ABCDE12345", "typ": "JWT"},
                                    {"iss": ISSUER, "iat": 1000, "exp": 1300, "aud": "appstoreconnect-v1"}])
            both = base64.urlsafe_b64decode(signature + "==")
            self.assertEqual(len(both), 64)
            asn1 = "asn1=SEQUENCE:s\n[s]\nr=INTEGER:0x%s\ns=INTEGER:0x%s\n" % (both[:32].hex(), both[32:].hex())
            here = lambda name: os.path.join(self.tmp.name, name)
            with open(here("conf"), "w") as f:
                f.write(asn1)
            subprocess.run(["openssl", "asn1parse", "-genconf", here("conf"), "-noout", "-out", here("sig")], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", self.file, "-pubout", "-out", here("pub")], check=True, capture_output=True)
            subprocess.run(["openssl", "dgst", "-sha256", "-verify", here("pub"), "-signature", here("sig")],
                           input=f"{head}.{body}".encode(), check=True, capture_output=True)

    def test_a_key_apple_refuses_or_an_app_that_is_not_there_changes_nothing(self):
        for world, word in ((Stand(status=401), "doesn't take this key"), (Stand(status=0), "not reached"), (Stand(status=500), "HTTP 500"),
                            (Stand(found=[]), "make the app's record"), (Stand(found=[APP + ".watch"]), "make the app's record")):
            code, said, world = self.go("--apply", world=world)
            self.assertEqual((code, world.gh), (T.FAILED, []))
            self.assertIn(word, said)

    def test_a_file_that_is_no_such_key(self):
        other, sealed = os.path.join(self.tmp.name, "AuthKey_AAAAA11111.p8"), os.path.join(self.tmp.name, "AuthKey_BBBBB22222.p8")
        self.key("P-384", other)
        with open(sealed, "w") as f:
            f.write("-----BEGIN ENCRYPTED PRIVATE KEY-----\n")
        for file in (other, sealed, os.path.join(self.tmp.name, "AuthKey_CCCCC33333.p8")):
            code, _, world = self.go("--apply", file=file)
            self.assertEqual((code, world.tokens, world.gh), (T.BAD, [], []))

    def test_another_file_name_needs_the_keys_id(self):
        plain = os.path.join(self.tmp.name, "key.p8")
        with open(plain, "wb") as f:
            f.write(self.content)
        self.assertEqual(self.go(file=plain)[0], T.BAD)
        self.assertEqual(self.go("--key-id", "ABCDE12345", file=plain)[0], T.OK)

    def test_the_issuer_id_has_its_shape(self):
        self.assertEqual(self.go(APP_STORE_CONNECT_ISSUER_ID=ISSUER)[0], T.OK)
        code, _, world = self.go(APP_STORE_CONNECT_ISSUER_ID="someone")
        self.assertEqual((code, world.tokens), (T.BAD, []))

    def test_it_says_what_it_replaces(self):
        self.assertIn("replaced: APP_STORE_CONNECT_KEY_ID", self.go(world=Stand(there="OTHER\nAPP_STORE_CONNECT_KEY_ID\n"))[1])

    def test_github_refusing(self):
        code, _, world = self.go("--apply", world=Stand(refuses="list"))
        self.assertEqual((code, self.sets(world)), (T.MISSING, {}))
        code, said, _ = self.go("--apply", world=Stand(refuses="APP_STORE_CONNECT_ISSUER_ID"))
        self.assertEqual(code, T.FAILED)
        self.assertIn("Set before it: APP_STORE_CONNECT_KEY_ID.", said)

    def test_a_missing_tool_and_bad_options(self):
        for tool in ("openssl", "gh"):
            self.assertEqual(self.go(world=Stand(missing=tool))[0], T.MISSING)
        for argv in ([], ["f"], ["f", "--repo", "x"], ["f", "--repo", "a/b"], ["f", "--repo", "a/b", "--app", "one"], ["f", "g"], ["--what"]):
            with self.assertRaises(T.Stop) as stop:
                T.options(argv)
            self.assertEqual(stop.exception.code, T.BAD)


if __name__ == "__main__":
    unittest.main()
