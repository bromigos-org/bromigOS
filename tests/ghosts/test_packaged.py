"""Every command in bin/ reaches a package.

`bromigos <name>` runs `bromigos-<name>` from /usr/lib/bromigos/bin, and a package installs
each one by name (packaging/*/PKGBUILD). A command merged without its install line passes
every other test and is missing on every computer that updates: `bromigos company` was, on
2 December 2026. So: each script in bin/ that declares itself a command (its
`# bromigos:summary=` line) is named by an install line of some PKGBUILD. The desktop's commands
(desktop/bin) are bromigos-desktop's: each is named by one of its install lines, or by its
`_settings_cmds` list, which it installs one by one.

    python -m unittest discover -s tests/ghosts -p test_packaged.py
"""
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
INSTALL = re.compile(r'"\$_root"/bin/(bromigos-[A-Za-z0-9-]*(?:\{[A-Za-z0-9,-]+\})?)')


def commands() -> list[str]:
    out = []
    for path in sorted((REPO / "bin").glob("bromigos-*")):
        if not path.is_file():
            continue
        head = path.read_bytes()[:4096].decode("utf-8", "replace")
        if "# bromigos:summary=" in head:
            out.append(path.name)
    return out


def desktop_commands() -> list[str]:
    out = []
    for path in sorted((REPO / "desktop" / "bin").glob("bromigos-*")):
        if path.is_file() and "# bromigos:summary=" in path.read_bytes()[:4096].decode("utf-8", "replace"):
            out.append(path.name)
    return out


def desktop_installed() -> set[str]:
    """What bromigos-desktop's package() installs from desktop/bin (it runs from desktop/)."""
    text = (REPO / "packaging" / "bromigos-desktop" / "PKGBUILD").read_text(encoding="utf-8")
    names = set(re.findall(r'(?<![\w"/$])bin/(bromigos-[A-Za-z0-9-]+)', text))
    listed = re.search(r"^_settings_cmds=\(([^)]*)\)", text, re.M)
    names.update("bromigos-" + c for c in (listed.group(1).split() if listed else []))
    return names


def installed() -> set[str]:
    names: set[str] = set()
    for pkgbuild in sorted((REPO / "packaging").glob("*/PKGBUILD")):
        for found in INSTALL.findall(pkgbuild.read_text(encoding="utf-8")):
            braces = re.fullmatch(r"(.*)\{(.+)\}", found)
            if braces:
                names.update(braces.group(1) + part for part in braces.group(2).split(","))
            else:
                names.add(found)
    return names


class Packaged(unittest.TestCase):
    def test_there_are_commands_and_install_lines_to_compare(self):
        self.assertGreater(len(commands()), 10)
        self.assertIn("bromigos-connect", installed())
        self.assertIn("bromigos-login", installed(), "a brace list (bromigos-{login,logout,whoami}) is read too")

    def test_every_command_in_bin_is_installed_by_a_package(self):
        missing = [name for name in commands() if name not in installed()]
        self.assertEqual(missing, [], "bin/ commands no PKGBUILD installs (add an install line beside its neighbours): " + ", ".join(missing))

    def test_every_desktop_command_is_installed_by_bromigos_desktop(self):
        self.assertIn("bromigos-shift", desktop_commands())
        self.assertIn("bromigos-shift", desktop_installed(), "_settings_cmds is read too")
        self.assertIn("bromigos-keys", desktop_installed())
        missing = [name for name in desktop_commands() if name not in desktop_installed()]
        self.assertEqual(missing, [], "desktop/bin commands bromigos-desktop doesn't install (add it to its install lines "
                                      "or _settings_cmds): " + ", ".join(missing))


if __name__ == "__main__":
    unittest.main()
