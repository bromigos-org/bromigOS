"""pytest: every homelab test in a home of its own, never the developer's (isolated_home.py), and a
test that leaves a temp entry behind fails (tmpguard.py, which sets the run's temp folder first)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tmpguard import no_temp_left_behind  # noqa: E402,F401
import isolated_home  # noqa: E402,F401

pytest_plugins = ["noskips"] if os.environ.get("BROMIGOS_NO_SKIPS") == "1" else []
