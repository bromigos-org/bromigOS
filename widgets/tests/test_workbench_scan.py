"""WORKBENCH's scan (lib/bromigos_projects.py): recent repositories first, then the folders
you visit most, neither listed twice; home is never one of them. In a process of its own:
demo.py, which other tests load, replaces the panel's scan with made-up data."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

WIDGETS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = """
import json, panels as P
P.WorkbenchPanel._loop = lambda self: None
p = P.WorkbenchPanel()
p._scan()
print(json.dumps([[(x["name"], x["where"]) for x in p.projects], [(x["name"], x["where"], x["score"]) for x in p.folders]]))
"""


class Scan(unittest.TestCase):
    def test_projects_by_last_activity_then_folders(self):
        home = tempfile.mkdtemp(prefix="wb-")
        self.addCleanup(shutil.rmtree, home, True)
        for name, age in (("old-chart", 9), ("tide-tables", 1)):
            g = os.path.join(home, "Repos", name, ".git")
            os.makedirs(g)
            open(os.path.join(g, "HEAD"), "w").close()
            os.utime(os.path.join(g, "HEAD"), (time.time() - age * 3600,) * 2)
        os.makedirs(os.path.join(home, "Music"))
        os.makedirs(os.path.join(home, "bin"))
        zoxide = os.path.join(home, "bin", "zoxide")
        with open(zoxide, "w") as f:
            f.write(f"#!/bin/sh\necho '40.0 {home}'\necho '20.5 {home}/Repos/tide-tables'\necho '9.5 {home}/Music'\necho '3.0 {home}/gone'\n")
        os.chmod(zoxide, 0o755)
        env = dict(os.environ, HOME=home, PATH=os.path.join(home, "bin") + ":" + os.environ["PATH"])
        r = subprocess.run([sys.executable, "-c", SCAN], cwd=WIDGETS, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        projects, folders = json.loads(r.stdout)
        self.assertEqual(projects, [["tide-tables", "~/Repos"], ["old-chart", "~/Repos"]])
        self.assertEqual(folders, [["Music", "~", 9.5]])


if __name__ == "__main__":
    unittest.main()
