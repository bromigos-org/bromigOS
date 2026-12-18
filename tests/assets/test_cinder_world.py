"""Cinder's live layer, from the repository's own test folders: the tests themselves are
live/tests/test_cinder_world.py (Cinder's world.toml binds each element of its design to a
real signal; a signal actor's `levels` steps a 0..1 reading). Loaded here so the checks that
run tests/ run them too.

    PYTHONPATH=lib python3 -m unittest discover -s tests/assets
"""
import importlib.util
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for p in (os.path.join(REPO, "lib"), os.path.join(REPO, "live")):
    if p not in sys.path:
        sys.path.insert(0, p)
_spec = importlib.util.spec_from_file_location(
    "live_test_cinder_world", os.path.join(REPO, "live", "tests", "test_cinder_world.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

Levels = _mod.Levels
Cinder = _mod.Cinder
