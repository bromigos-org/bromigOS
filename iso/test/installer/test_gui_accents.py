"""Selected installer controls follow the edition's palette, not the GTK default."""
import unittest

from test_gui_style import G, look, prop, world


class CheckedControls(unittest.TestCase):
    def test_disk_radio_matches_the_desktop_switch(self):
        colors = world("rime")
        tokens = G.tokens(colors)
        css = look.installer_css(colors)
        self.assertEqual(prop(css, "checkbutton radio:checked", "background-color"), tokens["accent"])
        self.assertEqual(prop(css, "checkbutton radio:checked", "color"), tokens["onAccent"])

    def test_server_port_and_wake_use_the_worlds_colors(self):
        colors = world("rime")
        css = look.square_css(colors)
        self.assertEqual(prop(css, "checkbutton radio:checked", "background-color"), colors["primary"])
        self.assertEqual(prop(css, "checkbutton radio:checked", "color"), colors["void"])
        self.assertEqual(prop(css, "switch:checked", "background-color"), colors["primary"])
        self.assertEqual(prop(css, "switch:checked > slider", "background-color"), colors["void"])
