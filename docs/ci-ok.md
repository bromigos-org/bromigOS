# CI ok

`CI ok` is the one check that says a change is tested. It runs on every pull request and every merge queue commit (`.github/workflows/ci-ok.yml`, `tools/ci/ci_ok.py`).

Most workflows here run only when the files they test change. So a workflow that GitHub never started looks the same as one that wasn't needed. `CI ok` reads the workflow files and the files the change touches, works out by GitHub's own rules which workflows had to start, and waits for each one.

It passes only when every one of them ran and succeeded. It fails, and names the workflow, when one:

- never started within 10 minutes;
- is switched off in GitHub's Actions settings;
- failed, or was cancelled or skipped;
- can't be read, so nobody can tell whether it had to run.

After you re-run a failed workflow, re-run `CI ok` too. To see what a change would start:

```
python3 tools/ci/ci_ok.py --list pull_request main lib/bromigos_mcp.py
```
