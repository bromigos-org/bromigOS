//! Launcher tests with a temporary HOME and a local executable. The package installs
//! /usr/bin/ghost as an executable entry point (packaging/bromigos-ghost/PKGBUILD,
//! package()). The stub checks the process boundary by recording cwd and argv.
//! Kernel checks below exercise failures before the entry point can run.

use std::fs;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};
use std::sync::Mutex;

use serde_json::Value;

/// Held while a script is written and while a child is spawned (ETXTBSY, as in cli.rs).
static FORK: Mutex<()> = Mutex::new(());

fn output(mut c: Command) -> Output {
    let child = {
        let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
        c.stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap()
    };
    child.wait_with_output().unwrap()
}

struct Sandbox {
    dir: tempfile::TempDir,
}

impl Sandbox {
    fn new() -> Sandbox {
        let s = Sandbox {
            dir: tempfile::tempdir().unwrap(),
        };
        for d in ["home", "run", "bin", "lib", "project"] {
            fs::create_dir(s.p(d)).unwrap();
        }
        s
    }
    fn p(&self, rel: &str) -> PathBuf {
        self.dir.path().join(rel)
    }
    /// The stub ghost: writes its working directory and each argument, one a line.
    fn stub_ghost(&self) {
        let p = self.p("bin/ghost");
        let log = self.p("ghost.log");
        let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
        fs::write(
            &p,
            format!(
                "#!/bin/sh\npwd > '{}'\nfor a in \"$@\"; do echo \"$a\" >> '{}'; done\nexit 7\n",
                log.display(),
                log.display()
            ),
        )
        .unwrap();
        fs::set_permissions(&p, fs::Permissions::from_mode(0o755)).unwrap();
    }
    fn cmd(&self, cwd: &Path, args: &[&str]) -> Command {
        let mut c = Command::new(env!("CARGO_BIN_EXE_bromigos"));
        c.args(args)
            .current_dir(cwd)
            .env_clear()
            .env("HOME", self.p("home"))
            .env("BROMIGOS_FS_ROOT", self.p("home"))
            .env("XDG_RUNTIME_DIR", self.p("run"))
            .env("BROMIGOS_LIB_BIN", self.p("lib"))
            .env("BROMIGOS_NO_PREVIEWS", "1")
            .env("BROMIGOS_GHOST_HARNESS", self.p("no-such-ghost"))
            .env("PATH", self.p("bin"));
        c
    }
    /// No log: ghost never started. Any other read error fails the test.
    fn log(&self) -> Vec<String> {
        match fs::read_to_string(self.p("ghost.log")) {
            Ok(s) => s.lines().map(str::to_owned).collect(),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Vec::new(),
            Err(e) => panic!("reading ghost.log: {e}"),
        }
    }
}

fn stdout(o: &Output) -> String {
    String::from_utf8_lossy(&o.stdout).into_owned()
}

fn stderr(o: &Output) -> String {
    String::from_utf8_lossy(&o.stderr).into_owned()
}

#[test]
fn code_is_listed_as_a_builtin() {
    let s = Sandbox::new();
    let o = output(s.cmd(&s.p("home"), &["commands", "--json"]));
    assert!(o.status.success(), "{}", stderr(&o));
    let v: Value = serde_json::from_str(&stdout(&o)).unwrap();
    let code = v["builtins"]
        .as_array()
        .unwrap()
        .iter()
        .find(|b| b["name"] == "code")
        .expect("code among the built-ins");
    assert!(
        code["summary"].as_str().unwrap_or("").contains("ghost"),
        "{code}"
    );
}

#[test]
fn code_listed_in_bromigos_help() {
    let s = Sandbox::new();
    let o = output(s.cmd(&s.p("home"), &["--help"]));
    assert!(o.status.success(), "{}", stderr(&o));
    let out = stdout(&o);
    let line = out
        .lines()
        .find(|l| l.trim_start().starts_with("code "))
        .unwrap_or_else(|| panic!("no `code` line in bromigos --help:\n{out}"));
    assert!(line.contains("ghost, the coding agent"), "{line}");
}

#[test]
fn code_help_describes_it() {
    let s = Sandbox::new();
    s.stub_ghost();
    let o = output(s.cmd(&s.p("home"), &["code", "--help"]));
    assert!(o.status.success(), "{}", stderr(&o));
    let out = stdout(&o);
    assert!(out.contains("ghost, the coding agent"), "{out}");
    assert!(out.contains("current directory"), "{out}");
    // --help is bromigos's own: ghost doesn't start
    assert!(s.log().is_empty(), "{:?}", s.log());
}

#[test]
fn code_starts_ghost_in_the_current_folder() {
    let s = Sandbox::new();
    s.stub_ghost();
    let project = s.p("project");
    let o = output(s.cmd(&project, &["code"]));
    // ghost's exit code is bromigos's: it was exec'd, not run and forgotten
    assert_eq!(o.status.code(), Some(7), "{}", stderr(&o));
    let log = s.log();
    assert_eq!(
        log.first().map(PathBuf::from),
        Some(project.canonicalize().unwrap())
    );
    assert_eq!(log.len(), 1, "no arguments of its own: {log:?}");
}

#[test]
fn code_hands_its_arguments_to_ghost() {
    let s = Sandbox::new();
    s.stub_ghost();
    let project = s.p("project");
    let o = output(s.cmd(&project, &["code", "run", "--auto", "fix the tests"]));
    assert_eq!(o.status.code(), Some(7), "{}", stderr(&o));
    assert_eq!(s.log()[1..], ["run", "--auto", "fix the tests"]);
    // after `--`, even --help is ghost's
    fs::remove_file(s.p("ghost.log")).unwrap();
    let o = output(s.cmd(&project, &["code", "--", "--help"]));
    assert_eq!(o.status.code(), Some(7), "{}", stderr(&o));
    assert_eq!(s.log()[1..], ["--help"]);
}

#[test]
fn code_finds_ghost_where_its_package_puts_it() {
    // not on PATH: the package's own place (/usr/lib/ghost-shift/harness/bin/ghost.mjs,
    // here the sandbox's stand-in for it)
    let s = Sandbox::new();
    s.stub_ghost();
    let harness = s.p("harness.mjs");
    fs::rename(s.p("bin/ghost"), &harness).unwrap();
    let project = s.p("project");
    let mut c = s.cmd(&project, &["code"]);
    c.env("BROMIGOS_GHOST_HARNESS", &harness);
    let o = output(c);
    assert_eq!(o.status.code(), Some(7), "{}", stderr(&o));
    assert_eq!(
        s.log().first().map(PathBuf::from),
        Some(project.canonicalize().unwrap())
    );
}

#[test]
fn code_without_ghost_says_how_to_install_it() {
    let s = Sandbox::new();
    // nothing on PATH, nothing where the package would put it
    let o = output(s.cmd(&s.p("project"), &["code"]));
    assert_eq!(o.status.code(), Some(127));
    let err = stderr(&o);
    assert!(err.contains("isn't installed"), "{err}");
    assert!(err.contains("bromigos-ghost"), "{err}");
}

/// A `ghost` in its own folder ahead of `bin/` on PATH: a script whose `#!` names
/// `interp`. Returns that folder.
fn broken_ghost_first(s: &Sandbox, interp: &Path) -> PathBuf {
    let first = s.p("first");
    fs::create_dir(&first).unwrap();
    let ghost = first.join("ghost");
    let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
    fs::write(&ghost, format!("#!{}\nexit 9\n", interp.display())).unwrap();
    fs::set_permissions(&ghost, fs::Permissions::from_mode(0o755)).unwrap();
    first
}

/// `bromigos code run` with `first` ahead of the working stub on PATH.
fn code_run_with_first(s: &Sandbox, first: PathBuf) -> Output {
    let mut c = s.cmd(&s.p("project"), &["code", "run"]);
    let path = std::env::join_paths([first, s.p("bin")]).unwrap();
    c.env("PATH", path);
    output(c)
}

fn started_the_stub(s: &Sandbox, o: &Output) {
    assert_eq!(o.status.code(), Some(7), "{}", stderr(o));
    assert_eq!(
        s.log().first().map(PathBuf::from),
        Some(s.p("project").canonicalize().unwrap())
    );
    assert_eq!(s.log()[1..], ["run"]);
}

fn assert_ghost_exec_error(first: &Path, expected: std::io::ErrorKind) {
    let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
    let err = Command::new(first.join("ghost")).spawn().unwrap_err();
    assert_eq!(err.kind(), expected);
}

#[test]
fn code_skips_a_ghost_it_may_not_run() {
    // The first `ghost` is a script whose interpreter has no execute bit at all, so
    // the kernel refuses it (EACCES) to every user, root included; bromigos goes on to
    // the working one after it.
    let s = Sandbox::new();
    s.stub_ghost();
    let interp = s.p("lib/interp");
    {
        let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
        fs::write(&interp, "").unwrap();
        fs::set_permissions(&interp, fs::Permissions::from_mode(0o644)).unwrap();
    }
    let first = broken_ghost_first(&s, &interp);
    assert_ghost_exec_error(&first, std::io::ErrorKind::PermissionDenied);
    let o = code_run_with_first(&s, first);
    started_the_stub(&s, &o);
}

#[test]
fn code_skips_a_ghost_whose_interpreter_is_missing() {
    // Executable, but its `#!` names a file that isn't there: exec says ENOENT. A shell
    // goes on along PATH; so does bromigos.
    let s = Sandbox::new();
    s.stub_ghost();
    let first = broken_ghost_first(&s, &s.p("lib/no-such-interp"));
    assert_ghost_exec_error(&first, std::io::ErrorKind::NotFound);
    let o = code_run_with_first(&s, first);
    started_the_stub(&s, &o);
}

#[test]
fn code_with_only_a_broken_ghost_fails() {
    // Nothing after the broken one: bromigos says which it tried and exits 127.
    let s = Sandbox::new();
    let first = broken_ghost_first(&s, &s.p("lib/no-such-interp"));
    let o = code_run_with_first(&s, first);
    assert_eq!(o.status.code(), Some(127), "{}", stderr(&o));
    assert!(stderr(&o).contains("first/ghost"), "{}", stderr(&o));
    assert!(s.log().is_empty());
}
