#!/usr/bin/env python3
"""A package's Python commands against its PKGBUILD's depends and optdepends.

    packaging/check-python-imports.py bromigos-core

`bromigos update` installs a package's depends and nothing else, so a command that imports a
module only an optdepends brings fails on a machine that never installed it (bromigos-core
0.1.8: `bromigos-mcp serve` said "needs python-mcp" on the owner's desktop).

Each Python command the package installs (every `"$_root"/bin/...` its PKGBUILD names) is
followed through the lib/ modules it imports. Every module it, or they, import that isn't the
standard library or lib/ must be in MODULES (which Arch package brings it), and that package in
depends. A module may stay optional only when OPTIONAL below names it for the package with the
reason; then each of its imports must be guarded (inside a function, or a try that catches
ImportError) so the command can say what to install, and its package must be in optdepends
(unless it is another bromigOS package). lib/ modules no command of the package imports are
other packages' business: they are checked with the packages whose commands import them.

Runs in .github/workflows/package-imports.yml. Needs only Python and bash."""
import ast
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# module -> the Arch package that brings it (extra/, or ours). A new import adds its line here.
MODULES = {
    "anyio": "python-anyio",
    "async_upnp_client": "python-async-upnp-client",
    "cairo": "python-cairo",
    "cryptography": "python-cryptography",
    "gi": "python-gobject",
    "mcp": "python-mcp",
    "numpy": "python-numpy",
    "PIL": "python-pillow",
    "psutil": "python-psutil",
    "pyatv": "python-pyatv",
    "pychromecast": "python-pychromecast",
    "pydantic": "python-pydantic",
    "qrcode": "python-qrcode",
    "rich": "python-rich",
    "textual": "python-textual",
    "uvicorn": "uvicorn",
    "websockets": "python-websockets",
    # ours: what another bromigOS package installs into /usr/lib/bromigos/lib
    "bromigos_homelab": "bromigos-lab",
    "privacy_guard": "bromigos-core",       # tools/release and tools/privacy, beside bromigos_outgoing
    "private_words": "bromigos-core",
    "bromigos_driftglass": "bromigos-desktop",
    "holo": "bromigos-desktop",
    "bromigos_cli": "bromigos-desktop",
}

# package -> {module: why a command may run without it}. Only these may be optdepends for a
# command's imports; everything else a command imports is a depends.
OPTIONAL = {
    "bromigos-core": {
        # the account and login commands draw a QR code when they can, the link otherwise
        "qrcode": "bromigos login / account: the sign-in page as a QR code, the link without it",
        "PIL": "bromigos qr: themed QR codes",
        "numpy": "bromigos qr: themed QR codes",
        "gi": "the keyring (libsecret), emblem PNGs: each command says what to install",
        "cairo": "emblem PNGs (bromigos emblem build)",
        "rich": "the welcome console's colours",
        "textual": "the welcome console's screens",
        "pychromecast": "casting to a Chromecast",
        "async_upnp_client": "casting to a DLNA renderer",
        "pyatv": "casting to an Apple TV",
        "psutil": "the YouTube helper's process check",
        "cryptography": "lab jobs: signed results",
        "websockets": "lab jobs: ComfyUI's live progress",
        "bromigos_homelab": "the lab's parts, on a machine with bromigos-lab",
        "bromigos_driftglass": "the desktop's glass, on a machine with bromigos-desktop",
        "holo": "the holograms, on a machine with bromigos-desktop",
        "bromigos_cli": "the TV remote, on a machine with bromigos-desktop",
    },
}

STD = set(sys.stdlib_module_names) | {"__future__"}


def pkgbuild_arrays(pkg):
    """depends and optdepends (names only, as bash reads the PKGBUILD), and the PKGBUILD's text."""
    d = os.path.join(ROOT, "packaging", pkg)
    text = open(os.path.join(d, "PKGBUILD"), encoding="utf-8").read()
    out = {}
    for name in ("depends", "optdepends"):
        got = subprocess.run(["bash", "-c", f'source ./PKGBUILD >/dev/null; printf "%s\\n" "${{{name}[@]}}"'],
                             cwd=d, env={"PATH": os.environ.get("PATH", "/usr/bin"), "startdir": d},
                             capture_output=True, text=True, check=True).stdout
        out[name] = {re.split(r"[<>=:]", line, maxsplit=1)[0].strip() for line in got.splitlines() if line.strip()}
    return out, text


def expand(path):
    m = re.search(r"\{([^}]*)\}", path)
    if not m:
        return sorted(glob.glob(os.path.join(ROOT, path)))
    return [p for alt in m.group(1).split(",") for p in expand(path[:m.start()] + alt + path[m.end():])]


def is_python(path):
    if path.endswith(".py"):
        return True
    try:
        with open(path, encoding="utf-8") as f:
            first = f.readline()
    except (OSError, UnicodeDecodeError):
        return False
    return first.startswith("#!") and "python" in first


def installed(text):
    files = set()
    for m in re.finditer(r'"\$_root"/((?:bin|lib)/[^\s"\\;)]+)', text):
        files |= {p for p in expand(m.group(1)) if os.path.isfile(p) and is_python(p)}
    return sorted(files)


LOCAL = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, "lib", "*.py"))}


def imports(path):
    """[(top-level module name, guarded)] for every import in the file."""
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    found = []

    def catches_import_error(handler):
        if handler.type is None:
            return True
        names = {n.id for n in ast.walk(handler.type) if isinstance(n, ast.Name)}
        return bool(names & {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"})

    def walk(node, guarded):
        for child in ast.iter_child_nodes(node):
            g = guarded
            if isinstance(node, ast.Try) and child in node.body and any(catches_import_error(h) for h in node.handlers):
                g = True
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                g = True
            if isinstance(child, ast.Import):
                found.extend((a.name.split(".")[0], g) for a in child.names)
            elif isinstance(child, ast.ImportFrom) and child.module and not child.level:
                found.append((child.module.split(".")[0], g))
            walk(child, g)

    walk(tree, False)
    return found


def check(pkg):
    arrays, text = pkgbuild_arrays(pkg)
    depends, optdepends = arrays["depends"], arrays["optdepends"]
    optional = OPTIONAL.get(pkg, {})
    commands = [f for f in installed(text) if os.path.relpath(f, ROOT).startswith("bin/")]
    problems = []
    if commands and "python" not in depends:
        problems.append("its commands are Python: python must be in depends")
    lib_files = {os.path.basename(f)[:-3]: f for f in glob.glob(os.path.join(ROOT, "lib", "*.py"))}
    cache, reached = {}, set()
    for cmd in commands:
        seen, todo = set(), [cmd]
        while todo:
            f = todo.pop()
            if f in seen:
                continue
            seen.add(f)
            if f not in cache:
                cache[f] = imports(f)
            for mod, guarded in cache[f]:
                if mod in LOCAL:
                    todo.append(lib_files[mod])
                    continue
                if mod in STD:
                    continue
                where = os.path.relpath(cmd, ROOT) + (f" (through {os.path.relpath(f, ROOT)})" if f != cmd else "")
                if mod not in MODULES:
                    problems.append(f"{where} imports {mod}: add it to MODULES with the Arch package that brings it")
                    continue
                need = MODULES[mod]
                if need == pkg or need in depends:
                    continue
                if mod not in optional:
                    problems.append(f"{where} imports {mod}: {need} must be in depends "
                                    f"(or in OPTIONAL['{pkg}'] with why the command runs without it)")
                elif not guarded:
                    problems.append(f"{where} imports {mod} unguarded: {need} is optional, so the import "
                                    "must sit in a function or a try that catches ImportError")
                elif not need.startswith("bromigos-") and need not in optdepends:
                    problems.append(f"{where} imports {mod}: {need} is optional, so it must be in optdepends")
        reached |= seen
    return sorted(set(problems)), len(commands), len(reached)


def main(argv):
    if not argv:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    bad = 0
    for pkg in argv:
        problems, n, reached = check(pkg)
        for p in problems:
            print(f"{pkg}: {p}", file=sys.stderr)
        if problems:
            bad += 1
        else:
            print(f"{pkg}: every import of its {n} Python commands ({reached} files with the lib/ modules they import) "
                  "is in depends, or optional and guarded")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
