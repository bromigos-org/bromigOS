"""The board's overview read must leave company mail alone."""
import io
import json
from pathlib import Path
import unittest
from urllib.error import HTTPError
from urllib.parse import urlsplit

from bromigos_homelab import overview, shift


class OverviewWithoutMail(unittest.TestCase):
    def test_follower_does_not_request_mail(self):
        fixture = Path(__file__).parent / "fixtures/shift/overview.json"
        command = json.loads(fixture.read_text())["command"]
        paths = []

        def open_request(request, *, timeout):
            path = urlsplit(request.full_url).path
            paths.append(path)
            if request.get_method() == "GET" and path == "/v1/svc/command":
                return io.BytesIO(json.dumps(command).encode())
            # StoreSource._get and _across treat a 404 as an unavailable optional route.
            raise HTTPError(request.full_url, 404, "Not found", {}, None)

        source = shift.StoreSource("https://store.example", token="local reader", opener=open_request)
        result = overview.read(source, ["example-co"])
        self.assertTrue(result["command"]["companies"])
        self.assertNotIn("/v1/svc/mail", paths)
        self.assertNotIn("mail", overview.merge([{"got": result}]))
