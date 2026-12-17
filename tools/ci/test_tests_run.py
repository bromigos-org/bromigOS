"""tools/ci/tests_run.py, on a small repository of each test's own: what counts as run, and what breaks the rule.

    python3 -m unittest tools/ci/test_tests_run.py
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tests_run as T  # noqa: E402

BOTH = """
    on:
      pull_request:
      push:
        branches: ["merge-queue/**"]
"""
PULLS = """
    on:
      pull_request:
      push:
        branches: [main]
"""
TEST = "import unittest\n"


class Rule(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.write("tools/ci/tests-not-in-ci.txt", "# none\n")

    def write(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def workflow(self, name, run, on=BOTH, job=""):
        steps = textwrap.indent(textwrap.dedent(run).strip(), " " * 10)
        self.write(f".github/workflows/{name}.yml", textwrap.dedent(on) + f"jobs:\n  one:\n    runs-on: x\n{job}    steps:\n      - run: |\n{steps}\n")

    def said(self):
        return T.wrong(T.Tree(self.root))[0]

    def test_a_folder_run_in_both_is_fine_and_a_file_beside_it_is_not(self):
        self.write("tests/a/test_one.py", TEST)
        self.write("tests/a/below/test_not_a_package.py", TEST)
        self.workflow("a", """su builder -c "cd '$GITHUB_WORKSPACE' && PYTHONPATH=lib python tools/ci/tmpguard.py --no-skips discover -s tests/a -v" """)
        self.assertEqual(self.said(), ["tests/a/below/test_not_a_package.py: not run on a pull request or in the merge queue, nor by any workflow"])

    def test_a_list_of_names_misses_a_new_file(self):
        for name in ("one", "two"):
            self.write(f"tests/a/test_{name}.py", TEST)
        self.workflow("a", "python tools/ci/tmpguard.py --no-skips discover -s tests/a -p 'test_one.py'")
        self.assertEqual(self.said(), ["tests/a/test_two.py: not run on a pull request or in the merge queue, nor by any workflow"])

    def test_not_in_the_merge_queue(self):
        self.write("tests/a/test_one.py", TEST)
        self.workflow("a", "python tools/ci/tmpguard.py --no-skips discover -s tests/a", on=PULLS)
        self.assertEqual(self.said(), ["tests/a/test_one.py: not run in the merge queue (it runs in a.yml)"])

    def test_a_package_build_the_queue_does_not_do_is_not_enough(self):
        self.write("tests/a/test_one.py", TEST)
        self.write("packaging/core/PKGBUILD", 'check() {\n  PYTHONPATH="$_root/lib" python -m unittest discover -s "$_root/tests/a"\n}\n')
        self.assertIn("tests/a/test_one.py: not run on a pull request or in the merge queue, nor by any workflow", self.said())
        self.workflow("packages", "BROMIGOS_NO_SKIPS=1 packaging/check.sh '${{ matrix.package }}'", job="    strategy: {matrix: {package: [core]}}\n")
        self.assertEqual(self.said(), [])

    def test_a_name_that_is_only_mentioned_runs_nothing(self):
        self.write("test/vm/thing-test.sh", "#!/bin/bash\n")
        self.workflow("a", """
            # test/vm/thing-test.sh
            shellcheck test/vm/thing-test.sh
            bash -n test/vm/thing-test.sh
            echo test/vm/thing-test.sh
            cat test/vm/thing-test.sh
        """)
        self.assertEqual(len(self.said()), 1)
        self.workflow("a", "bash test/vm/thing-test.sh --quick")
        self.assertEqual(self.said(), [])

    def test_a_script_is_followed(self):
        self.write("tests/a/test_one.py", TEST)
        self.write("tools/all.sh", "#!/bin/bash\nfor d in tests/a tests/b; do python3 tools/ci/tmpguard.py --no-skips discover -s $d; done\n"
                                   "for d in tests/a; do\n  python3 tools/ci/tmpguard.py --no-skips discover -s \"$d\"\ndone\n")
        self.workflow("a", "tools/all.sh")
        self.assertEqual(self.said(), [])

    def test_a_suite_without_the_skip_rule(self):
        self.write("tests/a/test_one.py", TEST)
        for command in ("python3 -m unittest discover -s tests/a", "python tools/ci/tmpguard.py discover -s tests/a", "python3 -m unittest -v tests/a/test_one.py",
                        "python3 tests/a/test_one.py"):
            with self.subTest(command=command):
                self.workflow("a", command)
                (said,) = self.said()
                self.assertIn("a.yml runs `", said)
                self.assertIn("a skipped test would look like a passed one", said)

    def test_an_exception_is_named_with_its_reason_and_goes_when_it_is_not_needed(self):
        self.write("tests/a/test_one.py", TEST)
        self.write("tools/ci/tests-not-in-ci.txt", "tests/a/test_one.py: needs a real lab\n")
        self.assertEqual(self.said(), [])
        self.workflow("a", "python tools/ci/tmpguard.py --no-skips discover -s tests/a")
        self.assertEqual(self.said(), [f"tests/a/test_one.py: runs on both now. Take its line out of {T.EXCEPTIONS}"])
        self.write("tools/ci/tests-not-in-ci.txt", "tests/a/test_gone.py: needs a real lab\n")
        self.assertIn("tests/a/test_gone.py: no such test file or workflow", self.said()[0])
        self.write("tools/ci/tests-not-in-ci.txt", "tests/a/test_one.py\n")
        with self.assertRaises(SystemExit):
            self.said()

    def test_a_job_that_the_queue_leaves_out(self):
        self.write("tests/a/test_one.py", TEST)
        self.workflow("a", "python tools/ci/tmpguard.py --no-skips discover -s tests/a", job="    if: github.event_name == 'pull_request'\n")
        self.assertEqual(self.said(), ["tests/a/test_one.py: not run in the merge queue (it runs in a.yml)"])

    def test_rust_and_playwright(self):
        self.write("core/Cargo.toml", "[workspace]\n")
        self.write("core/crates/x/src/lib.rs", "#[test]\nfn a() {}\n")
        self.write("other/src/lib.rs", "#[test]\nfn a() {}\n")
        self.write("web/tests/a.spec.ts", "")
        self.workflow("a", "cd core && cargo test --locked")
        self.workflow("b", "npx playwright test", job="    defaults: {run: {working-directory: web}}\n")
        self.assertEqual(self.said(), ["other/src/lib.rs: not run on a pull request or in the merge queue, nor by any workflow"])

    def test_the_command_fails_and_says_what_to_do(self):
        self.write("tests/a/test_one.py", TEST)
        self.assertEqual(T.main([], self.root), 1)
        self.write("tools/ci/tests-not-in-ci.txt", "tests/a/test_one.py: needs a real lab\n")
        self.assertEqual(T.main([], self.root), 0)


if __name__ == "__main__":
    unittest.main()
