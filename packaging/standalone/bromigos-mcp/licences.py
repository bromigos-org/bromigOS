"""THIRD_PARTY_LICENCES.txt for the standalone build: the licence files of every Python package in this
environment but the build tools, and Python's own. Usage: licences.py OUT"""
import importlib.metadata as metadata
import pathlib
import sys

BUILD_ONLY = {"pyinstaller-hooks-contrib", "altgraph", "macholib", "setuptools", "packaging", "pefile", "pip", "wheel"}
out = []
for dist in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
    name = dist.metadata["Name"]
    if name.lower() in BUILD_ONLY:
        continue
    texts = [f for f in dist.files or [] if ".dist-info" in str(f) and f.name.upper().startswith(("LICEN", "COPYING", "NOTICE", "AUTHORS"))]
    said = dist.metadata.get("License-Expression") or dist.metadata.get("License") or "see its project"
    out.append(f"{'=' * 78}\n{name} {dist.version}: {said.splitlines()[0]}\n{'=' * 78}\n")
    out += [pathlib.Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace").rstrip() + "\n" for f in texts]
python = next((p for p in (pathlib.Path(sys.base_prefix) / "lib" / f"python3.{sys.version_info.minor}" / "LICENSE.txt",
                           pathlib.Path(sys.base_prefix) / "LICENSE") if p.is_file()), None)
out.append(f"{'=' * 78}\nPython {sys.version.split()[0]}: PSF-2.0\n{'=' * 78}\n" + (python.read_text(encoding="utf-8") if python else ""))
pathlib.Path(sys.argv[1]).write_text("\n".join(out), encoding="utf-8")
