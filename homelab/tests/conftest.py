"""pytest: every homelab test in a home of its own, never the developer's (isolated_home.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import isolated_home  # noqa: E402,F401
