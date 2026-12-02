"""Render the lab's session capability panel using the shift demo."""
import unittest
from pathlib import Path

from bromigos_homelab import shift as S

FIXTURE = Path(__file__).parent / "fixtures/shift/example-co.json"
WORDS = "Stop ends the run now. The work goes to checks and review. Restart the ticket manually."


class LabStopWords(unittest.IsolatedAsyncioTestCase):
    async def test_capability_panel_follows_the_stop_capability(self):
        try:
            from textual.app import App
            from textual.widgets import Static
        except ImportError as exc:
            self.skipTest(f"Textual is required ({exc})")
        from bromigos_homelab.shifttab import ShiftPane

        source = S.FixtureSource(FIXTURE)
        tenant = "example-co"
        session = source.session(tenant, source.resolve(tenant, "GS-226"))
        pane = ShiftPane(lambda: source)

        class Lab(App):
            def compose(self):
                yield pane

        async with Lab().run_test(size=(150, 46)) as pilot:
            pane.current = session
            pane.events = source.events(tenant, session["session_id"])["events"]
            panel = pane.query_one("#shift-caps", Static)
            pane._render_session()
            await pilot.pause()
            self.assertIn(WORDS, str(panel.render()))
            self.assertIn("agent-ready", str(panel.render()))

            for state, address in (("unavailable", session["capabilities"]["control"]["open"]),
                                   ("available", None)):
                with self.subTest(state=state):
                    session["capabilities"]["control"].update(state=state, open=address)
                    pane._render_session()
                    await pilot.pause()
                    self.assertNotIn(WORDS, str(panel.render()))
