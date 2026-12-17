"""Remove a test module's temp folder when the run exits, however late something still writes there.

The TV tests start threads and a stand-in yt-dlp that can write into the folder while it is being
removed: one `rmtree` then stops at "directory not empty" and leaves the folder in /tmp
(tools/ci/tmpguard.py caught it, now and then)."""
import atexit
import os
import shutil
import time


def remove(path, tries=40, wait=0.05):
    for _ in range(tries):
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.lexists(path):
            return True
        time.sleep(wait)
    return False


def at_exit(path):
    atexit.register(remove, path)
    return path
