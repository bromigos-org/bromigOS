# pkgdb-edge

Two entries of the edge channel's pacman database (`bromigos.db` at
`https://pkgs.bromigos.org/bromigos/x86_64/`), as `repo-add` wrote them. Recorded on
2026-12-24. The `%SHA256SUM%` field is left out; nothing else is changed.

`test_versions_up.py` packs them into a database the way `repo-add` lays one out
(`<name>-<version>/desc` in a gzipped tar). It also writes entries for the versions bromigOS#842
reports, in the same layout: these files with only the version changed.
