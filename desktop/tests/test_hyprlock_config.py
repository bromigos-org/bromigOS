"""The fallback lock screen's config (desktop/hypr/hyprlock.conf) follows the world.

It keeps the Wick's colours as its defaults, then sources the world's, rendered by
`bromigos theme set` to ~/.local/state/bromigos/theme/current/hyprlock.conf. Each check
parses the file with HOME in a temporary folder, once with a rendered file there (Mire's,
made from theme/templates/hyprlock.conf.tpl) and once without one:

  - with it, the world's colours win: what read the Wick's $phosphor reads Mire's;
  - without it, the Wick's colours stand and the file still loads, with no error.

Two parsers do it. A small model of hyprlang's rules (variables, categories,
`# hyprlang noerror`) and of hyprlock's `source` always runs. The real hyprlang, the library
hyprlock parses with, runs when the machine has it (pkg-config `hyprlang` and a C++23
compiler): a few lines of C++ are built against it and parse the file. hyprlang has no
`source` of its own (hyprlock registers it), so those lines register hyprlock's handler, as
hyprlock has it. Without hyprlang, that check says so and skips. Nothing here runs hyprlock
or touches a desktop.

    PYTHONPATH=lib python -m unittest discover -s tests
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
sys.path.insert(0, os.path.join(DESKTOP, "lib"))

CONF = os.path.join(DESKTOP, "hypr", "hyprlock.conf")
TEMPLATE = os.path.join(REPO, "theme", "templates", "hyprlock.conf.tpl")
RENDERED = os.path.join(".local", "state", "bromigos", "theme", "current", "hyprlock.conf")

# The Wick's values, as the file has them (and as the Wick's render of the template has
# them: core/crates/bromigos-core/tests/theme_hyprlock.rs).
WICK = {
    "phosphor": "rgb(39ff14)",
    "panel": "rgba(001300ee)",
    "glow": "rgba(39ff1455)",
    "faint": "rgba(159b0999)",
}


def render_template(theme, name):
    """theme/templates/hyprlock.conf.tpl for a repository theme, as `bromigos theme set`
    writes it. The template only uses `{{ role | strip }}`, `{{ theme }}` and
    `{{ meta.name }}`; anything else fails here rather than render wrong."""
    import bromigos_themecards as TC
    colours = TC.theme_colors(theme)
    with open(TEMPLATE) as f:
        text = f.read()

    def strip(m):
        value = colours[m.group(1)]
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", value), (m.group(1), value)
        return value[1:].lower()

    text = re.sub(r"\{\{\s*(\w+)\s*\|\s*strip\s*\}\}", strip, text)
    text = re.sub(r"\{\{\s*theme\s*\}\}", theme, text)
    text = re.sub(r"\{\{\s*meta\.name\s*\}\}", name, text)
    assert "{{" not in text and "{%" not in text, "the template uses more than this test renders"
    return text, colours


# ---- a model of hyprlang's rules, as far as this file uses them -------------------------

def _strip_comment(line):
    """hyprlang: '#' starts a comment, '##' is a literal '#'."""
    out, i = [], 0
    while i < len(line):
        if line[i] == "#":
            if line[i + 1:i + 2] == "#":
                out.append("#")
                i += 2
                continue
            break
        out.append(line[i])
        i += 1
    return "".join(out).strip()


def _expand(value, variables):
    for name in sorted(variables, key=len, reverse=True):   # $phosphor before $p
        value = value.replace("$" + name, variables[name])
    return value


def model_parse(path, home):
    """(widgets, errors, variables): widgets is a list of (category, {key: value}) with
    variables expanded, in file order."""
    widgets, errors, variables = [], [], {}
    state = {"noerror": False}

    def parse(p):
        stack = []
        with open(p) as f:
            for n, raw in enumerate(f, 1):
                line = raw.strip()
                m = re.fullmatch(r"#\s*hyprlang\s+noerror\s+(true|false)", line)
                if m:
                    state["noerror"] = m.group(1) == "true"
                    continue
                line = _strip_comment(raw)
                if not line:
                    continue
                if line.endswith("{"):
                    cat = line[:-1].strip()
                    stack.append(cat)
                    if len(stack) == 1:
                        widgets.append((cat, {}))
                    continue
                if line == "}":
                    if not stack:
                        errors.append(f"{p}:{n}: '}}' with no category")
                    else:
                        stack.pop()
                    continue
                if "=" not in line:
                    errors.append(f"{p}:{n}: not key = value: {line}")
                    continue
                key, value = (s.strip() for s in line.split("=", 1))
                if key.startswith("$"):
                    variables[key[1:]] = _expand(value, variables)
                    continue
                value = _expand(value, variables)
                if key == "source" and not stack:
                    target = value.replace("~", home, 1) if value.startswith("~") else value
                    found = sorted(glob.glob(target))
                    if not found:
                        if not state["noerror"]:
                            errors.append(f"{p}:{n}: source= found no match: {value}")
                        continue
                    for t in found:
                        parse(t)
                    continue
                if stack:
                    widgets[-1][1][key] = value
        if stack:
            errors.append(f"{p}: category {stack[-1]} not closed")

    parse(path)
    return widgets, errors, variables


# hyprlock's plain categories; every other one is a widget (a special category in hyprlang)
SETTINGS = ("general", "animations")


# ---- the real hyprlang, when this machine has it -----------------------------------------

HARNESS = r"""
// Parses a hyprlock config with the real hyprlang. Every key is registered as a string, so
// what comes out is the value after hyprlang's own variable expansion.
// argv: config, then "category:key" for each key the file uses.
//
// hyprlang has no `source` of its own: hyprlock registers a handler for it
// (CConfigManager::handleSource in hyprlock's src/config/ConfigManager.cpp). This is that
// handler, as hyprlock has it: glob the path (GLOB_TILDE, relative to the file being read),
// "found no match" is an error, each match is parsed into the same config. Whether that
// error stops the load is hyprlang's call (`# hyprlang noerror`), as it is in hyprlock.
#include <hyprlang.hpp>
#include <any>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <glob.h>
#include <set>
#include <string>

static Hyprlang::CParseResult accept(const char*, const char*) { return {}; }

static Hyprlang::CConfig* g_config = nullptr;
static std::string        g_current;   // the file being read, for relative paths

static std::string absolutePath(const std::string& raw, const std::string& dir) {
    if (raw.empty() || raw[0] == '/' || raw[0] == '~')
        return raw;
    return (std::filesystem::path(dir) / raw).string();
}

static Hyprlang::CParseResult handleSource(const char*, const char* v) {
    Hyprlang::CParseResult result;
    const std::string      raw = v;
    if (raw.length() < 2) {
        result.setError(("source path " + raw + " bogus!").c_str());
        return result;
    }
    const auto dir = std::filesystem::path(g_current).parent_path().string();
    glob_t     g;
    std::memset(&g, 0, sizeof(g));
    if (int r = glob(absolutePath(raw, dir).c_str(), GLOB_TILDE, nullptr, &g); r != 0) {
        globfree(&g);
        result.setError(r == GLOB_NOMATCH ? "source= globbing error: found no match"
                                          : "source= globbing error");
        return result;
    }
    for (size_t i = 0; i < g.gl_pathc; i++) {
        const auto path = absolutePath(g.gl_pathv[i], dir);
        if (path.empty() || path == g_current || !std::filesystem::is_regular_file(path))
            continue;
        const auto back = g_current;
        g_current       = path;
        const auto r    = g_config->parseFile(path.c_str());
        g_current       = back;
        if (r.error) {
            result.setError(r.getError());
            break;
        }
    }
    globfree(&g);
    return result;
}

int main(int argc, char** argv) {
    Hyprlang::SConfigOptions opts;
    opts.throwAllErrors = true;
    Hyprlang::CConfig config(argv[1], opts);
    g_config  = &config;
    g_current = argv[1];
    std::set<std::string> cats;
    for (int i = 2; i < argc; i++) {
        std::string a = argv[i];
        auto colon = a.find(':');
        std::string cat = a.substr(0, colon), key = a.substr(colon + 1);
        if (cat == "general" || cat == "animations") {
            config.addConfigValue(a.c_str(), Hyprlang::STRING{""});
            continue;
        }
        if (cats.insert(cat).second) {
            Hyprlang::SSpecialCategoryOptions o;
            o.key = nullptr;
            o.anonymousKeyBased = true;
            config.addSpecialCategory(cat.c_str(), o);
        }
        config.addSpecialConfigValue(cat.c_str(), key.c_str(), Hyprlang::STRING{""});
    }
    config.registerHandler(&accept, "bezier", {false});
    config.registerHandler(&accept, "animation", {false});
    config.registerHandler(&handleSource, "source", {false});
    config.commence();
    try {
        const auto result = config.parse();
        if (result.error)
            std::printf("ERROR\t%s\n", result.getError());
    } catch (const char* e) {   // throwAllErrors, as hyprlock sets it
        std::printf("ERROR\t%s\n", e);
    } catch (const std::exception& e) {
        std::printf("ERROR\t%s\n", e.what());
    } catch (...) {
        std::printf("ERROR\tparse threw\n");
    }
    for (int i = 2; i < argc; i++) {
        std::string a = argv[i];
        auto colon = a.find(':');
        std::string cat = a.substr(0, colon), key = a.substr(colon + 1);
        if (cat == "general" || cat == "animations")
            continue;
        const auto ids = config.listKeysForSpecialCategory(cat.c_str());
        for (size_t n = 0; n < ids.size(); n++) {
            auto v = config.getSpecialConfigValue(cat.c_str(), key.c_str(), ids[n].c_str());
            std::printf("VALUE\t%s\t%s\t%zu\t%s\n", cat.c_str(), key.c_str(), n,
                        std::any_cast<Hyprlang::STRING>(v));
        }
    }
    return 0;
}
"""


def _cxx23():
    """A C++ compiler that builds C++23 (hyprlang's headers need it), or None."""
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "t.cpp")
        with open(src, "w") as f:
            f.write("#include <expected>\nint main() { std::expected<int, int> e = 1; return *e - 1; }\n")
        for cxx in filter(None, [os.environ.get("CXX"), "g++", "clang++"]):
            if not shutil.which(cxx):
                continue
            r = subprocess.run([cxx, "-std=c++23", src, "-o", os.path.join(d, "t")],
                               capture_output=True)
            if r.returncode == 0:
                return cxx
    return None


_HARNESS_BIN = {}


def real_hyprlang():
    """The built harness, or (None, why it can't run here)."""
    if "bin" in _HARNESS_BIN:
        return _HARNESS_BIN["bin"], _HARNESS_BIN["why"]
    binary, why = None, None
    if not shutil.which("pkg-config"):
        why = "no pkg-config, so no way to find hyprlang"
    elif subprocess.run(["pkg-config", "--exists", "hyprlang"]).returncode != 0:
        why = "hyprlang isn't installed (pkg-config hyprlang)"
    else:
        cxx = _cxx23()
        if not cxx:
            why = "no C++ compiler that builds C++23 (g++ or clang++, or $CXX)"
        else:
            d = tempfile.mkdtemp(prefix="hyprlang-harness-")
            src, out = os.path.join(d, "harness.cpp"), os.path.join(d, "harness")
            with open(src, "w") as f:
                f.write(HARNESS)
            flags = subprocess.run(["pkg-config", "--cflags", "--libs", "hyprlang"],
                                   capture_output=True, text=True, check=True).stdout.split()
            r = subprocess.run([cxx, "-std=c++23", src, "-o", out, *flags],
                               capture_output=True, text=True)
            if r.returncode != 0:
                # hyprlang and a compiler are here: a harness that won't build is a failure
                raise AssertionError("the hyprlang harness didn't build:\n" + r.stderr)
            binary = out
    _HARNESS_BIN.update(bin=binary, why=why)
    return binary, why


def real_parse(binary, home, conf=CONF):
    """(widgets as [(category, {key: value})], errors) from the real hyprlang."""
    widgets, _, _ = model_parse(conf, home)
    keys = sorted({f"{cat}:{k}" for cat, kv in widgets if cat not in SETTINGS for k in kv})
    keys += ["general:hide_cursor", "general:ignore_empty_input", "animations:enabled"]
    env = dict(os.environ, HOME=home)
    r = subprocess.run([binary, conf, *sorted(set(keys))], capture_output=True, text=True,
                       env=env, timeout=30)
    if r.returncode != 0:
        raise AssertionError(f"the harness failed ({r.returncode}):\n{r.stdout}{r.stderr}")
    errors, by = [], {}
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if parts[0] == "ERROR":
            errors.append(parts[1])
        elif parts[0] == "VALUE":
            _, cat, key, n, value = parts
            by.setdefault((cat, int(n)), {})[key] = value
    return [(cat, by[(cat, n)]) for cat, n in sorted(by)], errors


# ---- the checks ----------------------------------------------------------------------

def colours(widgets):
    """{category: [each widget's colour keys]}, in file order."""
    out = {}
    for cat, kv in widgets:
        out.setdefault(cat, []).append({k: v for k, v in kv.items() if k.endswith("color")})
    return out


class Checks:
    """What both parsers must show. A subclass gives parse(home, conf) -> (widgets, errors)."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="hyprlock-home-")
        self.addCleanup(shutil.rmtree, self.home)

    def with_world(self):
        text, c = render_template("mire", "Mire")
        path = os.path.join(self.home, RENDERED)
        os.makedirs(os.path.dirname(path))
        with open(path, "w") as f:
            f.write(text)
        return c

    def clock(self, widgets):
        return [kv for cat, kv in widgets if cat == "label" and "date +\"%H:%M\"" in kv["text"]][0]

    def sign_off(self, widgets):
        return [kv for cat, kv in widgets if cat == "label" and "STILL LIT." in kv["text"]][0]

    def field(self, widgets):
        return [kv for cat, kv in widgets if cat == "input-field"][0]

    def test_without_a_world_file_the_wicks_colours_stand_and_it_loads(self):
        widgets, errors = self.parse(self.home)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(c for c, _ in widgets if c not in SETTINGS),
                         sorted(["background", "image", "label", "label", "label",
                                 "input-field", "label"]))
        clock = self.clock(widgets)
        self.assertEqual(clock["color"], WICK["phosphor"])
        self.assertEqual(clock["shadow_color"], WICK["glow"])
        self.assertEqual(self.sign_off(widgets)["color"], WICK["faint"])
        self.assertEqual(self.field(widgets)["outer_color"], WICK["phosphor"])
        self.assertEqual(self.field(widgets)["inner_color"], WICK["panel"])
        for cat, each in colours(widgets).items():
            for kv in each:
                for k, v in kv.items():
                    self.assertNotIn("$", v, f"{cat} {k}: a variable left unresolved")

    def test_without_the_noerror_guard_a_missing_world_file_is_an_error(self):
        """The guard is what keeps the fallback loading: take it out, and the same missing
        file is an error. (So `source` really runs, and the passing check above isn't a
        parser that ignores it.)"""
        with open(CONF) as f:
            text = f.read()
        guard = re.compile(r"^# hyprlang noerror (true|false)\n", re.M)
        self.assertEqual(len(guard.findall(text)), 2)
        unguarded = os.path.join(self.home, "unguarded.conf")
        with open(unguarded, "w") as f:
            f.write(guard.sub("", text))
        _, errors = self.parse(self.home, unguarded)
        self.assertTrue(any("found no match" in e for e in errors), errors)

    def test_with_a_world_file_the_worlds_colours_win(self):
        c = self.with_world()
        primary, dim = c["primary"][1:].lower(), c["dim"][1:].lower()
        self.assertNotEqual(f"rgb({primary})", WICK["phosphor"], "pick a world unlike the Wick")
        widgets, errors = self.parse(self.home)
        self.assertEqual(errors, [])
        clock = self.clock(widgets)
        self.assertEqual(clock["color"], f"rgb({primary})")
        self.assertEqual(clock["shadow_color"], f"rgba({primary}55)")
        self.assertEqual(self.sign_off(widgets)["color"], f"rgba({dim}99)")
        field = self.field(widgets)
        self.assertEqual(field["outer_color"], f"rgb({primary})")
        self.assertEqual(field["inner_color"], f"rgba({c['panel'][1:].lower()}ee)")
        self.assertEqual(field["fail_color"], f"rgb({c['danger'][1:].lower()})")
        for cat, each in colours(widgets).items():
            for kv in each:
                for k, v in kv.items():
                    self.assertNotIn("$", v, f"{cat} {k}: a variable left unresolved")
                    self.assertNotIn(v, (WICK["phosphor"], WICK["glow"], WICK["faint"]),
                                     f"{cat} {k} kept the Wick's colour")


class ModelTest(Checks, unittest.TestCase):
    """The checks, on the model of hyprlang's rules."""

    def parse(self, home, conf=CONF):
        widgets, errors, _ = model_parse(conf, home)
        return widgets, errors

    def test_every_widget_colour_is_a_variable(self):
        """No literal colour is left for a world to miss (the template sets every one)."""
        with open(CONF) as f:
            for n, raw in enumerate(f, 1):
                line = _strip_comment(raw)
                m = re.fullmatch(r"(\w*color)\s*=\s*(.*)", line)
                if m:
                    self.assertTrue(m.group(2).startswith("$"), f"line {n}: {line}")

    def test_the_template_sets_every_variable_the_file_defaults(self):
        """A world's file overrides all the Wick's colours, not some (the font isn't one)."""
        _, _, defaults = model_parse(CONF, self.home)
        text, _ = render_template("wick", "Wick")
        rendered = set(re.findall(r"^\$(\w+) = ", text, re.M))
        self.assertEqual(set(defaults) - {"font"}, rendered)

    def test_the_wicks_render_is_the_files_defaults(self):
        """Wick in, Wick out: a theme set to the Wick changes nothing on the lock screen."""
        _, _, defaults = model_parse(CONF, self.home)
        text, _ = render_template("wick", "Wick")
        for name, value in re.findall(r"^\$(\w+) = (.*)$", text, re.M):
            self.assertEqual(defaults[name], value, f"${name}")


class RealHyprlangTest(Checks, unittest.TestCase):
    """The checks, on the real hyprlang (skips, saying why, where it isn't installed)."""

    def setUp(self):
        binary, why = real_hyprlang()
        if not binary:
            self.skipTest("the real hyprlang can't run here: " + why)
        self.binary = binary
        super().setUp()

    def parse(self, home, conf=CONF):
        return real_parse(self.binary, home, conf)


if __name__ == "__main__":
    unittest.main()
