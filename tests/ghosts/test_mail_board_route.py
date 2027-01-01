"""The Mail tab's link opens the all-companies Mail view."""
import json
from pathlib import Path
import subprocess
import unittest

REPO = Path(__file__).resolve().parents[2]


class MailBoardRoute(unittest.TestCase):
    def test_mail_tab_link_opens_mail(self):
        result = subprocess.run(
            ["node", "--input-type=module", "--eval", """
                import { href, parse } from "./board/web/lib/routes.ts";
                const link = href("room", "mail");
                const { place, tab, id } = parse(link);
                console.log(JSON.stringify({ link, place, tab, id }));
            """],
            cwd=REPO, capture_output=True, text=True, check=True,
        )
        self.assertEqual(
            json.loads(result.stdout),
            {"link": "#room/mail", "place": "room", "tab": "mail", "id": None},
        )
