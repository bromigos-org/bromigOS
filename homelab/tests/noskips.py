"""pytest: in CI (BROMIGOS_NO_SKIPS=1) a skipped homelab test fails the run, unless tools/ci/skips-allowed.txt names it
with a reason. The unittest suites have the same rule, and the list, in tools/ci/tmpguard.py (--no-skips)."""
import importlib.util
import os

REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SKIPPED = {}


def allowed():
    spec = importlib.util.spec_from_file_location("ci_tmpguard", os.path.join(REPO, "tools", "ci", "tmpguard.py"))
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    return guard.allowed_skips()


def note(report):
    if report.skipped and not hasattr(report, "wasxfail"):
        path, *names = report.nodeid.split("::")
        why = report.longrepr[2] if isinstance(report.longrepr, tuple) else str(report.longrepr)
        SKIPPED[f"homelab/{path}::{'.'.join(names)}"] = why.removeprefix("Skipped: ")


def pytest_runtest_logreport(report):
    note(report)


def pytest_collectreport(report):
    note(report)


def pytest_sessionfinish(session, exitstatus):
    if set(SKIPPED) - set(allowed()) and not exitstatus:
        session.exitstatus = 1


def pytest_terminal_summary(terminalreporter):
    named = allowed()
    for name, why in sorted(SKIPPED.items()):
        terminalreporter.write_line(f"noskips: SKIPPED {name}: {why}" + (f" (allowed: {named[name]})" if name in named else ""))
    refused = set(SKIPPED) - set(named)
    if refused:
        terminalreporter.write_line(f"noskips: FAILED: {len(refused)} skipped. Install what they need in this job, or name each in "
                                    "tools/ci/skips-allowed.txt with the reason")
