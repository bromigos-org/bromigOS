"""Pages in the browser with nothing from the browser in the terminal, for the lab's commands:
bromigos-core's lib/bromigos_browser.py (docs there). The lab console without bromigos-core keeps
its own copy as browser.py (packaging/install-lab.sh); a source checkout reads lib/."""
import os
import sys

try:                                  # the lab console's own copy (packaging/install-lab.sh)
    from .browser import launch, open_url, quiet_env  # noqa: F401
except ImportError:                   # bromigos-core's, or a source checkout's lib/
    _lib = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "lib"))
    for _d in (_lib, "/usr/lib/bromigos/lib"):
        if os.path.exists(os.path.join(_d, "bromigos_browser.py")) and _d not in sys.path:
            sys.path.append(_d)
    from bromigos_browser import launch, open_url, quiet_env  # noqa: F401
