"""`bromigos assets` (lib/bromigos_assets.py; docs/asset-library.md): the index's lines,
what a sync sends and never deletes, and the key that is never shown.

A stand-in object storage on a local port checks each request's signature
with the same AWS Signature Version 4 steps, keeps objects in memory and has
no delete at all; Vault is a stand-in opener.

Run: PYTHONPATH=lib python -m unittest discover -s tests/assets
"""
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import bromigos_assets as A

ACCESS, SECRET = "bromigos-assets-sync", "s" * 64


def png(w, h):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x06\x00\x00\x00" + b"\0" * 8


def jpeg(w, h):
    return b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0" + b"\0" * 9 + b"\xff\xc0" + struct.pack(">HBHH", 17, 8, h, w) + b"\0" * 12


def webp_vp8x(w, h):
    body = b"VP8X" + struct.pack("<I", 10) + b"\0\0\0\0" + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body


class Store:
    """In-memory objects; every request must carry a valid signature."""

    def __init__(self):
        self.objects, self.requests, self.lock = {}, [], threading.Lock()

    def handler(self):
        store = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _check(self, body):
                url = f"http://{self.headers['Host']}{self.path}"
                when = datetime.strptime(self.headers["x-amz-date"], "%Y%m%dT%H%M%SZ")
                payload = self.headers["x-amz-content-sha256"]
                signed = self.headers["Authorization"].split("SignedHeaders=")[1].split(",")[0].split(";")
                extra = {n: self.headers[n] for n in signed if n not in ("host", "x-amz-date", "x-amz-content-sha256")}
                want = A.sigv4_headers(self.command, url, "us-east-1", ACCESS, SECRET, payload, when, extra)["authorization"]
                ok = want == self.headers["Authorization"] and (body is None or hashlib.sha256(body).hexdigest() == payload)
                with store.lock:
                    store.requests.append((self.command, urllib.parse.unquote(self.path)))
                if not ok:
                    self.send_response(403)
                    self.end_headers()
                    self.wfile.write(b"<Error><Code>SignatureDoesNotMatch</Code></Error>")
                return ok

            def do_GET(self):
                if not self._check(None):
                    return
                key = urllib.parse.unquote(self.path)
                if key not in store.objects:
                    self.send_response(404)
                    self.end_headers()
                    self.wfile.write(b"<Error><Code>NoSuchKey</Code></Error>")
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(store.objects[key][0])

            def do_PUT(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if not self._check(body):
                    return
                store.objects[urllib.parse.unquote(self.path)] = (body, self.headers["Content-Type"])
                self.send_response(200)
                self.end_headers()

        return Handler


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        pics = self.root / "Pictures" / "bromigos"
        (pics / "brodec-store-assets-v2").mkdir(parents=True)
        (pics / "mascot").mkdir()
        (pics / ".cache").mkdir()
        (pics / "brodec-store-assets-v2" / "icon 512.png").write_bytes(png(512, 512))
        (pics / "mascot" / "static.jpg").write_bytes(jpeg(640, 480))
        (pics / "mascot" / "loop.webp").write_bytes(webp_vp8x(300, 200))
        (pics / "mascot" / "emblem.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 48"></svg>')
        (pics / "notes.md").write_text("# notes\n")
        (pics / ".cache" / "x.png").write_bytes(png(1, 1))
        (pics / ".env").write_text("NOT=sent\n")
        (pics / "api-token.txt").write_text("not sent\n")
        os.symlink(pics / "notes.md", pics / "link.md")
        self.pics = pics
        self.config = self.root / "assets.toml"
        self.store = Store()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.store.handler())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.endpoint = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.head = (f'endpoint = "{self.endpoint}"\nvault_addr = "https://vault.lab.example"\n'
                     f'vault_path = "lab/assets/sync"\n')
        self.write_config()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def write_config(self, extra=""):
        self.config.write_text(f'{self.head}\n[[source]]\ncompany = "bromigos"\nname = "pictures"\n'
                               f'path = "{self.pics}"\n{extra}')

    def settings(self):
        return A.load_settings(self.config)

    def bucket(self, secret=SECRET):
        return A.Bucket(self.settings(), ACCESS, secret)

    def index(self):
        raw = self.store.objects["/bromigos-assets/bromigos/index.jsonl"][0]
        return {e["key"]: e for e in map(json.loads, raw.decode().splitlines())}


class IndexTest(Fixture):
    def test_each_file_has_its_line_and_keys_links_and_hidden_files_are_left_out(self):
        entries = {e["path"]: e for e in A.read_source(self.settings().sources[0])}
        self.assertEqual(sorted(entries), ["brodec-store-assets-v2/icon 512.png", "mascot/emblem.svg", "mascot/loop.webp",
                                           "mascot/static.jpg", "notes.md"])
        icon = entries["brodec-store-assets-v2/icon 512.png"]
        self.assertEqual(icon["key"], "bromigos/pictures/brodec-store-assets-v2/icon 512.png")
        self.assertEqual((icon["kind"], icon["width"], icon["height"], icon["company"], icon["source"], icon["public"]),
                         ("image", 512, 512, "bromigos", "pictures", False))
        self.assertEqual(icon["sha256"], hashlib.sha256(png(512, 512)).hexdigest())
        self.assertEqual(icon["tags"], ["bromigos", "pictures", "brodec-store-assets-v2", "brodec", "store", "assets"])
        self.assertEqual((entries["mascot/static.jpg"]["width"], entries["mascot/static.jpg"]["height"]), (640, 480))
        self.assertEqual((entries["mascot/loop.webp"]["width"], entries["mascot/loop.webp"]["height"]), (300, 200))
        self.assertEqual((entries["mascot/emblem.svg"]["kind"], entries["mascot/emblem.svg"]["width"]), ("vector", 96))
        self.assertEqual((entries["notes.md"]["kind"], entries["notes.md"]["width"]), ("document", None))

    def test_a_tracked_source_reads_only_what_git_tracks(self):
        repo = self.root / "site"
        (repo / "public").mkdir(parents=True)
        (repo / "public" / "logo.png").write_bytes(png(64, 32))
        (repo / "public" / "built.png").write_bytes(png(1, 1))
        run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
        run("init", "-q")
        run("add", "public/logo.png")
        self.config.write_text(f'{self.head}\n[[source]]\ncompany = "bromigos"\nname = "website"\n'
                               f'path = "{repo / "public"}"\npublic = true\ntracked = true\n')
        entries = A.read_source(self.settings().sources[0])
        self.assertEqual([(e["key"], e["public"]) for e in entries], [("bromigos/website/logo.png", True)])

    def test_loose_settings_are_refused_in_plain_words(self):
        for text, words in (("[[source]]\ncompany = \"Bromigos\"\nname = \"x\"\npath = \"/\"\n", "company must be"),
                            ("[[source]]\ncompany = \"b\"\nname = \"x\"\n", "path is missing"),
                            ("colour = 1\n", "unknown setting colour"),
                            ("[[source]]\ncompany = \"b\"\nname = \"x\"\npath = \"/\"\nshare = true\n", "unknown field share"),
                            ("endpoint = \"x\"\nvault_addr = \"v\"\nvault_path = \"p\"\n", "no [[source]]"),
                            ("[[source]]\ncompany = \"b\"\nname = \"x\"\npath = \"/\"\n", "endpoint is missing")):
            whole = text if words in ("endpoint is missing", "no [[source]]") else self.head + text
            self.config.write_text(whole)
            with self.assertRaises(A.AssetsError) as caught:
                self.settings()
            self.assertIn(words, str(caught.exception))


class SyncTest(Fixture):
    def test_the_first_sync_sends_every_file_and_the_index_then_nothing_twice(self):
        plans = A.sync(self.settings(), self.bucket(), say=lambda _l: None)
        self.assertEqual((len(plans[0].send), plans[0].same), (5, 0))
        self.assertEqual(self.store.objects["/bromigos-assets/bromigos/pictures/mascot/static.jpg"], (jpeg(640, 480), "image/jpeg"))
        index = self.index()
        self.assertEqual(len(index), 5)
        for entry in index.values():
            self.assertEqual(list(entry), list(A.INDEX_FIELDS))
            self.assertTrue(entry["present"])
            self.assertIsNotNone(entry["synced"])
        puts = sum(1 for m, _ in self.store.requests if m == "PUT")
        again = A.sync(self.settings(), self.bucket(), say=lambda _l: None)
        self.assertEqual((len(again[0].send), again[0].same), (0, 5))
        self.assertEqual(sum(1 for m, _ in self.store.requests if m == "PUT"), puts + 1, "only the index again")

    def test_a_changed_file_is_sent_again_and_a_gone_one_is_kept_and_marked(self):
        A.sync(self.settings(), self.bucket(), say=lambda _l: None)
        (self.pics / "notes.md").write_text("# notes, changed\n")
        (self.pics / "mascot" / "loop.webp").unlink()
        plan = A.sync(self.settings(), self.bucket(), say=lambda _l: None)[0]
        self.assertEqual([e["path"] for _, e in plan.send], ["notes.md"])
        self.assertEqual(plan.gone, 1)
        index = self.index()
        self.assertFalse(index["bromigos/pictures/mascot/loop.webp"]["present"])
        self.assertIn("/bromigos-assets/bromigos/pictures/mascot/loop.webp", self.store.objects, "never deleted")
        self.assertEqual(self.store.objects["/bromigos-assets/bromigos/pictures/notes.md"][0], b"# notes, changed\n")

    def test_another_sources_lines_are_kept_as_they_are(self):
        A.sync(self.settings(), self.bucket(), say=lambda _l: None)
        other = self.root / "brodec-assets"
        other.mkdir()
        (other / "app.png").write_bytes(png(8, 8))
        self.config.write_text(f'{self.head}\n[[source]]\ncompany = "bromigos"\nname = "brodec"\npath = "{other}"\n')
        plan = A.sync(self.settings(), self.bucket(), say=lambda _l: None)[0]
        self.assertEqual(plan.gone, 0, "pictures was not read this time, so its files are not gone")
        index = self.index()
        self.assertEqual(len(index), 6)
        self.assertTrue(all(e["present"] for e in index.values()))

    def test_check_sends_nothing(self):
        plan = A.sync(self.settings(), self.bucket(), check=True, say=lambda _l: None)[0]
        self.assertEqual(len(plan.send), 5)
        self.assertEqual([m for m, _ in self.store.requests], ["GET"])
        self.assertEqual(self.store.objects, {})

    def test_a_refused_signature_is_said_and_nothing_is_written(self):
        with self.assertRaises(A.AssetsError) as caught:
            A.sync(self.settings(), self.bucket(secret="wrong"), say=lambda _l: None)
        self.assertIn("403 SignatureDoesNotMatch", str(caught.exception))
        self.assertEqual(self.store.objects, {})

    def test_the_bucket_has_no_way_to_delete(self):
        self.assertFalse([name for name in dir(A.Bucket) if "delete" in name.lower() or "remove" in name.lower()])
        source = Path(A.__file__).read_text()
        self.assertNotIn('"DELETE"', source)


class KeyTest(Fixture):
    def opener(self, status=200, data=None):
        seen = {}

        def open_(request, timeout):
            seen["url"], seen["token"] = request.full_url, request.get_header("X-vault-token")
            if status != 200:
                raise urllib.error.HTTPError(request.full_url, status, "no", {}, io.BytesIO(b"{}"))
            return io.BytesIO(json.dumps({"data": {"data": data or {"s3_access_key": ACCESS, "s3_secret_key": SECRET}}}).encode())

        return open_, seen

    def test_the_key_comes_from_its_vault_path_with_the_builders_token_in_a_builders_session(self):
        home = self.root / "home"
        (home / ".config" / "bromigos").mkdir(parents=True)
        (home / ".config" / "bromigos" / "builders.vault-token").write_text("builders\n")
        (home / ".vault-token").write_text("owners\n")
        open_, seen = self.opener()
        env = {"HOME": str(home), "BROMIGOS_BUILDER": "1"}
        with unittest.mock.patch.dict(os.environ, env), unittest.mock.patch.dict(os.environ, {"VAULT_TOKEN": ""}):
            os.environ.pop("VAULT_TOKEN")
            self.assertEqual(A.sync_key(self.settings(), open_), (ACCESS, SECRET))
        self.assertEqual(seen["token"], "builders")
        self.assertEqual(seen["url"], "https://vault.lab.example/v1/secret/data/lab/assets/sync")

    def test_a_missing_key_names_the_owners_script(self):
        open_, _ = self.opener(status=403)
        with unittest.mock.patch.dict(os.environ, {"VAULT_TOKEN": "t"}):
            with self.assertRaises(A.AssetsError) as caught:
                A.sync_key(self.settings(), open_)
        self.assertIn("lab/assets/sync", str(caught.exception))

    def test_the_command_never_prints_the_secret(self):
        open_, _ = self.opener()
        out, err = io.StringIO(), io.StringIO()
        real = A.sync_key
        with unittest.mock.patch.object(A, "sync_key", lambda s: real(s, open_)), unittest.mock.patch.dict(os.environ, {"VAULT_TOKEN": "t"}):
            with redirect_stdout(out), redirect_stderr(err):
                code = A.main(["sync", "--config", str(self.config)])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("bromigos: sent 5", out.getvalue())
        self.assertNotIn(SECRET, out.getvalue() + err.getvalue())

    def test_bad_options_exit_2(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(A.main(["sync", "--force"]), 2)
            self.assertEqual(A.main(["delete"]), 2)
            self.assertEqual(A.main(["index", "--check"]), 2)


class FakeLabStore:
    """The lab's session store as `bromigos assets icon` calls it (bromigos_ghosts.Store.send)."""

    def __init__(self, refuse=None):
        self.sent, self.refuse = [], refuse

    def send(self, method, path, body, params=None):
        if self.refuse:
            raise self.refuse
        self.sent.append((method, path, body))
        return {"schema": 1, "status": "removed" if body.get("remove") else "set", "etag": "0123456789abcdef"}


class IconTest(KeyTest):
    def run_icon(self, *args, store=None):
        open_, _ = self.opener()
        store = store or FakeLabStore()
        out, err = io.StringIO(), io.StringIO()
        words = [a for a in args if not a.startswith("--")]
        with unittest.mock.patch.dict(os.environ, {"VAULT_TOKEN": "t"}), redirect_stdout(out), redirect_stderr(err):
            try:
                code = A.icon_command(words[0], words[1] if len(words) > 1 else None, self.config, "--json" in args, store, open_)
            except A.AssetsError as error:
                code, _ = 1, err.write(str(error))
        return code, out.getvalue(), err.getvalue(), store

    def test_a_mark_from_the_library_becomes_the_companys_icon(self):
        mark = png(512, 512)
        self.store.objects["/bromigos-assets/bromigos/pictures/logo/mark 512.png"] = (mark, "image/png")
        code, out, err, store = self.run_icon("bromigos", "pictures/logo/mark 512.png", "--json")
        self.assertEqual(code, 0, err)
        (method, path, body), = store.sent
        self.assertEqual((method, path, body["content_type"]), ("POST", "/v1/t/bromigos/icon", "image/png"))
        import base64
        self.assertEqual(base64.b64decode(body["data"]), mark)
        self.assertEqual(json.loads(out)["status"], "set")
        self.assertNotIn(SECRET, out + err)
        self.assertEqual(self.run_icon("bromigos", "bromigos/pictures/logo/mark 512.png")[0], 0, "the company's own prefix is fine")

    def test_letters_takes_it_off(self):
        code, out, _, store = self.run_icon("bromigos")
        self.assertEqual((code, store.sent[0][2]), (0, {"remove": True}))
        self.assertIn("letter", out)

    def test_only_an_image_the_store_takes(self):
        self.store.objects["/bromigos-assets/bromigos/pictures/big.png"] = (png(1, 1) + b"0" * (300 * 1024), "image/png")
        self.store.objects["/bromigos-assets/bromigos/pictures/fake.jpg"] = (png(1, 1), "image/jpeg")
        for path, words in (("pictures/emblem.svg", "PNG, WebP or JPEG"), ("pictures/big.png", "at most 256 KiB"),
                            ("pictures/fake.jpg", "isn't a JPEG"), ("pictures/none.png", "has no bromigos/pictures/none.png"),
                            ("../nolgia/logo.png", "path in the company's library")):
            code, _, err, store = self.run_icon("bromigos", path)
            self.assertEqual((code, store.sent), (1, []), path)
            self.assertIn(words, err, path)

    def test_the_stores_refusals_in_plain_words(self):
        import bromigos_ghosts as G
        self.store.objects["/bromigos-assets/bromigos/pictures/m.webp"] = (webp_vp8x(64, 64), "image/webp")
        for refusal, words in ((G.Denied("no", 403, {"error": {"code": "scope_missing"}}), "bromigos login"),
                               (G.Denied("no", 403, {"error": {"code": "forbidden"}}), "only an owner"),
                               (G.NotFound("no", 404), "no company")):
            code, _, err, _ = self.run_icon("bromigos", "pictures/m.webp", store=FakeLabStore(refusal))
            self.assertEqual(code, 1)
            self.assertIn(words, err)

    def test_bad_icon_options_exit_2(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(A.main(["icon"]), 2)
            self.assertEqual(A.main(["icon", "bromigos"]), 2)
            self.assertEqual(A.main(["icon", "bromigos", "a.png", "--letters"]), 2)
            self.assertEqual(A.main(["icon", "Not A Company", "a.png"]), 2)


if __name__ == "__main__":
    unittest.main()
