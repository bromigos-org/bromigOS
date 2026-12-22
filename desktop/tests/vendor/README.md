# Vendored parser source for the lock screen's tests

This folder holds the hyprlang parser's own source, so `../test_hyprlock_config.py` can
check the fallback lock screen's config on the real parser on a machine without hyprlang
installed. The tests use the system's hyprlang first, when `pkg-config` finds it. Nothing
here is built into a package or shipped.

| Folder | What it is | Licence | Taken from |
|---|---|---|---|
| `hyprlang-0.6.8/` | hyprlang 0.6.8: `include/`, `src/`, `LICENSE` and `COPYRIGHT`, unchanged | LGPL-3.0-only | Debian's `hyprlang_0.6.8.orig.tar.gz`, sha256 `d10a0778b646e04d83e8b90cc0f764fb96958c01a15c3c0678d95a40fc647ed5` |
| `hyprutils-0.14.4/` | The three hyprutils string files hyprlang includes (`String`, `VarList`, `ConstVarList`, header and source) and `LICENSE`, unchanged | BSD-3-Clause | Debian's `hyprutils_0.14.4.orig.tar.gz`, sha256 `e0cb440b5d3cb0389bbd226dd9b0d5d9ac3d961d953196f763f1d3952cef08da` |

Both tarballs come from `https://deb.debian.org/debian/pool/main/h/`. They were read on
2026-12-22.

The test builds these files and `../hyprlock_check.cpp` into one program with C++23. It
tries `g++`, `c++` and `clang++` in that order. A clang without a `<print>` header in its
default library is tried again with `-stdlib=libc++`.

To move to a newer hyprlang, replace both folders from the new release's source. Then
check that `tests/test_hyprlock_config.py` still passes.
