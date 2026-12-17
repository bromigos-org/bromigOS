//! lazygit's colours (`theme/templates/lazygit.yml.tpl`), end to end in a throwaway HOME:
//! `bromigos theme set <world> --no-reload` writes `current/lazygit.yml` for every world in
//! the repository, in the shape lazygit reads, with the world's own colours; and the `apps`
//! theme-set hook links it to `~/.config/lazygit/bromigos.yml` without touching a user's file.
//!
//! The shape is lazygit's own (v0.66.3, `docs/Config.md`, "theme:"; `pkg/theme/style.go`,
//! `GetTextStyle`): each `gui.theme` key is a list of strings, a colour is `#rrggbb`, and an
//! unquoted `#` would start a YAML comment, so a colour must be quoted.

use std::collections::{BTreeSet, HashMap};
use std::io;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;

/// The `gui.theme` keys lazygit 0.66.3 reads (its docs/Config.md); any other is ignored by
/// lazygit, so one here would be a colour that never shows.
const LAZYGIT_THEME_KEYS: [&str; 13] = [
    "activeBorderColor",
    "inactiveBorderColor",
    "searchingActiveBorderColor",
    "optionsTextColor",
    "selectedLineFgColor",
    "selectedLineBgColor",
    "inactiveViewSelectedLineBgColor",
    "cherryPickedCommitFgColor",
    "cherryPickedCommitBgColor",
    "markedBaseCommitFgColor",
    "markedBaseCommitBgColor",
    "unstagedChangesColor",
    "defaultFgColor",
];

/// Which palette colour each key takes: the template's contract.
const ROLES: [(&str, &str); 12] = [
    ("activeBorderColor", "primary"),
    ("inactiveBorderColor", "dim"),
    ("searchingActiveBorderColor", "warn"),
    ("optionsTextColor", "cyan"),
    ("selectedLineBgColor", "selection"),
    ("inactiveViewSelectedLineBgColor", "panel"),
    ("cherryPickedCommitFgColor", "background"),
    ("cherryPickedCommitBgColor", "cyan"),
    ("markedBaseCommitFgColor", "background"),
    ("markedBaseCommitBgColor", "warn"),
    ("unstagedChangesColor", "danger"),
    ("defaultFgColor", "text"),
];

fn repo() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..")
}

fn run(home: &Path, args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_bromigos"))
        .args(args)
        .env_clear()
        .env("HOME", home)
        .env("XDG_RUNTIME_DIR", home.join("run"))
        .env("BROMIGOS_SHARE_DIR", repo())
        .env("BROMIGOS_LIB_BIN", home.join("lib"))
        .env("PATH", home.join("bin"))
        .output()
        .unwrap()
}

fn set(home: &Path, world: &str) {
    let o = run(home, &["theme", "set", world, "--no-reload"]);
    assert!(
        o.status.success(),
        "{world}: {}",
        String::from_utf8_lossy(&o.stderr)
    );
}

fn current(home: &Path) -> PathBuf {
    home.join(".local/state/bromigos/theme/current")
}

fn worlds() -> Vec<String> {
    let mut names: Vec<String> = std::fs::read_dir(repo().join("themes"))
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.path().join("colors.toml").is_file())
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .collect();
    names.sort();
    names
}

fn is_hex(v: &str) -> bool {
    v.len() == 7
        && v.starts_with('#')
        && v[1..]
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// Reads the rendered file the way lazygit's YAML loader would see it, strictly: comments,
/// then `gui:`, `  theme:`, and one `    key: [item, ...]` flow list per key. Returns each
/// key's items with a colour's quotes taken off. Panics on anything else.
fn parse(world: &str, text: &str) -> HashMap<String, Vec<String>> {
    let mut lines = text
        .lines()
        .filter(|l| !l.trim().is_empty() && !l.trim_start().starts_with('#'));
    assert_eq!(lines.next(), Some("gui:"), "{world}");
    assert_eq!(lines.next(), Some("  theme:"), "{world}");
    let mut out = HashMap::new();
    for line in lines {
        let rest = line
            .strip_prefix("    ")
            .filter(|r| !r.starts_with(' '))
            .unwrap_or_else(|| panic!("{world}: not a gui.theme key: {line:?}"));
        let (key, list) = rest
            .split_once(": ")
            .unwrap_or_else(|| panic!("{world}: {line:?}"));
        let items = list
            .strip_prefix('[')
            .and_then(|l| l.strip_suffix(']'))
            .unwrap_or_else(|| panic!("{world}: {key} is not a list: {list:?}"));
        let items: Vec<String> = items
            .split(", ")
            .map(|i| {
                if let Some(q) = i.strip_prefix('"').and_then(|q| q.strip_suffix('"')) {
                    assert!(is_hex(q), "{world}: {key}: {i} is not #rrggbb");
                    q.to_owned()
                } else {
                    // unquoted: only lazygit's attribute words, never a bare #colour
                    assert_eq!(i, "bold", "{world}: {key}: {i}");
                    i.to_owned()
                }
            })
            .collect();
        assert!(
            out.insert(key.to_owned(), items).is_none(),
            "{world}: {key} twice"
        );
    }
    out
}

#[test]
fn every_world_writes_a_lazygit_theme_from_its_palette() {
    let names = worlds();
    assert!(
        names.iter().any(|n| n == "wick") && names.len() > 1,
        "{names:?}"
    );
    let mut seen = BTreeSet::new();
    for world in &names {
        let d = tempfile::tempdir().unwrap();
        set(d.path(), world);
        let text = std::fs::read_to_string(current(d.path()).join("lazygit.yml"))
            .unwrap_or_else(|e| panic!("{world}: no lazygit.yml: {e}"));
        assert!(text.contains(&format!("theme \"{world}\"")), "{world}");
        let theme = parse(world, &text);
        for key in theme.keys() {
            assert!(
                LAZYGIT_THEME_KEYS.contains(&key.as_str()),
                "{world}: lazygit has no gui.theme.{key}"
            );
        }
        let palette: Value = serde_json::from_str(
            &std::fs::read_to_string(current(d.path()).join("palette.json")).unwrap(),
        )
        .unwrap();
        for (key, role) in ROLES {
            let want = palette["colors"][role]
                .as_str()
                .unwrap_or_else(|| panic!("{world}: no {role} in palette.json"));
            let got = theme
                .get(key)
                .unwrap_or_else(|| panic!("{world}: no {key}"));
            assert_eq!(got[0], want, "{world}: {key} should be {role}");
        }
        seen.insert(theme["activeBorderColor"][0].clone());
    }
    // the colours follow the world: not one fixed set
    assert!(seen.len() > 1, "{seen:?}");
}

#[test]
fn wick_keeps_its_phosphor_in_lazygit() {
    let d = tempfile::tempdir().unwrap();
    set(d.path(), "wick");
    let text = std::fs::read_to_string(current(d.path()).join("lazygit.yml")).unwrap();
    assert!(text.contains("    activeBorderColor: [\"#39ff14\", bold]\n"));
    assert!(text.contains("    selectedLineBgColor: [\"#003b00\"]\n"));
    assert!(text.contains("    unstagedChangesColor: [\"#ff766f\"]\n"));
}

// ------------------------------------------------------------------ the apps hook

fn bash() -> &'static str {
    ["/usr/bin/bash", "/bin/bash"]
        .into_iter()
        .find(|p| Path::new(p).exists())
        .expect("no bash")
}

/// A PATH holding only the tools the hook runs here (mkdir, ln, tr) and, when asked, a
/// presence-only `lazygit`: the hook only asks whether the command exists (`command -v`).
/// The sentinel does nothing lazygit does: run, it leaves a mark and fails, and `hook`
/// asserts there is no mark, so the hook can never come to rely on running it.
fn path_dir(home: &Path, lazygit: bool) -> PathBuf {
    let bin = home.join(if lazygit { "hookbin-lg" } else { "hookbin" });
    std::fs::create_dir_all(&bin).unwrap();
    for tool in ["mkdir", "ln", "tr"] {
        let real = ["/usr/bin", "/bin"]
            .iter()
            .map(|d| Path::new(d).join(tool))
            .find(|p| p.exists())
            .unwrap_or_else(|| panic!("no {tool}"));
        std::os::unix::fs::symlink(real, bin.join(tool)).unwrap();
    }
    if lazygit {
        let fake = bin.join("lazygit");
        let mark = home.join("lazygit-was-run");
        std::fs::write(
            &fake,
            format!("#!/bin/sh\n: > '{}'\nexit 1\n", mark.display()),
        )
        .unwrap();
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    }
    bin
}

fn hook(home: &Path, lazygit: bool) {
    let o = Command::new(bash())
        .arg(repo().join("desktop/hooks/theme-set.d/apps"))
        .env_clear()
        .env("HOME", home)
        .env("PATH", path_dir(home, lazygit))
        .output()
        .unwrap();
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    assert!(
        !home.join("lazygit-was-run").exists(),
        "the hook ran lazygit; it may only ask whether it is installed"
    );
}

#[test]
fn the_apps_hook_links_lazygits_theme_where_nothing_is_there() {
    let d = tempfile::tempdir().unwrap();
    let home = d.path();
    let link = home.join(".config/lazygit/bromigos.yml");

    // no lazygit: nothing is made
    set(home, "wick");
    hook(home, false);
    assert!(!link.exists() && !link.is_symlink());

    // lazygit: a link to the stable current/ path
    std::fs::remove_dir_all(home.join("hookbin")).unwrap();
    hook(home, true);
    assert_eq!(
        std::fs::read_link(&link).unwrap(),
        current(home).join("lazygit.yml")
    );
    assert!(
        std::fs::read_to_string(&link)
            .unwrap()
            .contains("\"#39ff14\"")
    );

    // the next world comes through the same link
    set(home, "tidewell");
    std::fs::remove_dir_all(home.join("hookbin-lg")).unwrap();
    hook(home, true);
    let text = std::fs::read_to_string(&link).unwrap();
    assert!(text.contains("theme \"tidewell\""), "{text}");
}

#[test]
fn the_apps_hook_never_replaces_the_users_own_file() {
    let d = tempfile::tempdir().unwrap();
    let home = d.path();
    let dir = home.join(".config/lazygit");
    std::fs::create_dir_all(&dir).unwrap();
    let mine = "gui:\n  theme:\n    activeBorderColor: [magenta]\n";
    std::fs::write(dir.join("bromigos.yml"), mine).unwrap();
    std::fs::write(dir.join("config.yml"), "gui:\n  showIcons: false\n").unwrap();
    set(home, "wick");
    hook(home, true);
    let kept = dir.join("bromigos.yml");
    assert!(!kept.is_symlink());
    assert_eq!(std::fs::read_to_string(kept).unwrap(), mine);
    assert_eq!(
        std::fs::read_to_string(dir.join("config.yml")).unwrap(),
        "gui:\n  showIcons: false\n"
    );
}

// ------------------------------------------------------------------ lazygit's own loader
//
// `parse` above is a stand-in for lazygit's loader. These tests tie it to the real one.
// `theme_lazygit/`, beside this file, holds the exact files lazygit v0.66.3 was asked about
// (every world's rendered lazygit.yml when it was recorded, and two broken ones), and
// `verdicts.txt`, what lazygit said about each. The stand-in must agree with every verdict.
// The files are kept as they were, so a later palette edit, a new world or a comment in the
// template doesn't stale the recording: the current renders are checked by `parse`, which
// these verdicts hold to lazygit's rules. `lazygit_itself_loads_every_world` runs a real
// lazygit (`$LAZYGIT`, else `lazygit` on PATH) only when asked for with `--ignored`, and
// fails when there is none: every current world must load and every recorded file must get
// its recorded verdict. With `BROMIGOS_RECORD_LAZYGIT_TO=<new dir>`,
// `BROMIGOS_RECORD_LAZYGIT=<which lazygit, how got>` and `BROMIGOS_RECORD_DATE=<yyyy-mm-dd>`
// it also writes the current files and verdicts to that new directory, for a person to put
// in place of `theme_lazygit/`. It never writes into `theme_lazygit/` itself.

fn recorded_dir() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/theme_lazygit")
}

fn create_recording_dir(dir: &Path, fixtures: &Path) -> io::Result<PathBuf> {
    let fixtures = std::fs::canonicalize(fixtures)?;
    let destination = match std::fs::canonicalize(dir) {
        Ok(path) => path,
        Err(err) if err.kind() == io::ErrorKind::NotFound => {
            // Only the final directory can be new. Resolve its parent before creating it.
            let (Some(parent), Some(name)) = (dir.parent(), dir.file_name()) else {
                return Err(err);
            };
            let parent = if parent.as_os_str().is_empty() {
                Path::new(".")
            } else {
                parent
            };
            parent.canonicalize()?.join(name)
        }
        Err(err) => return Err(err),
    };
    if destination.starts_with(fixtures) {
        return Err(io::Error::new(
            io::ErrorKind::PermissionDenied,
            "record somewhere new, outside theme_lazygit/",
        ));
    }
    std::fs::create_dir(&destination)?;
    Ok(destination)
}

#[test]
fn recording_destination_stays_outside_fixtures() {
    let temp = tempfile::tempdir().unwrap();
    let root = temp.path();
    let fixtures = root.join("theme_lazygit");
    std::fs::create_dir(&fixtures).unwrap();
    std::fs::create_dir(fixtures.join("nested")).unwrap();
    std::os::unix::fs::symlink(&fixtures, root.join("alias")).unwrap();

    for destination in [
        fixtures.join("new"),
        fixtures.join("nested/new"),
        root.join("alias/new"),
        fixtures.join("nested/../new"),
        fixtures.clone(),
    ] {
        let result = create_recording_dir(&destination, &fixtures);
        assert!(
            matches!(result, Err(ref err) if err.kind() == io::ErrorKind::PermissionDenied),
            "expected {} to be refused, got {result:?}",
            destination.display()
        );
    }
    assert!(!fixtures.join("new").exists());
    assert!(!fixtures.join("nested/new").exists());

    let sibling = root.join("theme_lazygit-new");
    let created = create_recording_dir(&sibling, &fixtures).unwrap();
    assert_eq!(created, sibling.canonicalize().unwrap());
    assert!(sibling.is_dir());
    assert!(create_recording_dir(&sibling, &fixtures).is_err());
}

/// Two broken versions of wick's file, each refused by lazygit 0.66.3 (see the recording):
/// a colour that isn't a list, and a list whose colour is unquoted (so `#` begins a comment).
fn broken(wick: &str) -> [(&'static str, String); 2] {
    let good = "    activeBorderColor: [\"#39ff14\", bold]\n";
    assert!(wick.contains(good), "{wick}");
    [
        (
            "broken-not-a-list",
            wick.replace(good, "    activeBorderColor: \"#39ff14\"\n"),
        ),
        (
            "broken-unquoted",
            wick.replace(good, "    activeBorderColor: [#39ff14, bold]\n"),
        ),
    ]
}

/// Each world's current rendered lazygit.yml, then the two broken ones. (name, text)
fn cases() -> Vec<(String, String)> {
    let mut out = Vec::new();
    let mut wick = None;
    for world in worlds() {
        let d = tempfile::tempdir().unwrap();
        set(d.path(), &world);
        let text = std::fs::read_to_string(current(d.path()).join("lazygit.yml")).unwrap();
        if world == "wick" {
            wick = Some(text.clone());
        }
        out.push((world, text));
    }
    for (name, text) in broken(&wick.expect("no wick")) {
        out.push((name.to_owned(), text));
    }
    out
}

/// The recorded files and lazygit's verdict on each: (name, text, verdict).
fn recorded() -> Vec<(String, String, String)> {
    let dir = recorded_dir();
    let path = dir.join("verdicts.txt");
    let rec: Vec<_> = std::fs::read_to_string(&path)
        .unwrap_or_else(|e| panic!("{}: {e}", path.display()))
        .lines()
        .filter(|l| !l.trim().is_empty() && !l.starts_with('#'))
        .map(|l| {
            let f: Vec<&str> = l.split_whitespace().collect();
            assert_eq!(f.len(), 2, "{l:?}");
            let file = dir.join(format!("{}.yml", f[0]));
            let text = std::fs::read_to_string(&file)
                .unwrap_or_else(|e| panic!("{}: {e}", file.display()));
            (f[0].to_owned(), text, f[1].to_owned())
        })
        .collect();
    // every file kept there has a verdict, and both kinds are there
    let files = std::fs::read_dir(&dir)
        .unwrap()
        .filter(|e| {
            e.as_ref()
                .unwrap()
                .path()
                .extension()
                .is_some_and(|x| x == "yml")
        })
        .count();
    assert_eq!(
        files,
        rec.len(),
        "a .yml in {} has no verdict",
        dir.display()
    );
    for want in ["loaded", "refused"] {
        assert!(rec.iter().any(|r| r.2 == want), "no {want} file recorded");
    }
    rec
}

#[test]
fn the_parser_agrees_with_lazygits_recorded_verdicts() {
    for (name, text, verdict) in recorded() {
        // the stand-in refuses exactly what lazygit refused
        let ours = std::panic::catch_unwind(|| parse(&name, &text)).is_ok();
        match verdict.as_str() {
            "loaded" => assert!(ours, "{name}: lazygit loaded it, our parser refused it"),
            "refused" => assert!(!ours, "{name}: lazygit refused it, our parser took it"),
            v => panic!("{name}: unknown verdict {v}"),
        }
    }
}

/// `$LAZYGIT`, else `lazygit` on PATH, made absolute: the tests run lazygit from inside a
/// throwaway repository, where `./bin/lazygit` or a relative PATH entry would miss it.
fn find_lazygit() -> Option<PathBuf> {
    let found = if let Some(p) = std::env::var_os("LAZYGIT") {
        PathBuf::from(p)
    } else {
        std::env::split_paths(&std::env::var_os("PATH")?)
            .map(|d| d.join("lazygit"))
            .find(|p| p.is_file())?
    };
    Some(
        std::fs::canonicalize(&found)
            .unwrap_or_else(|e| panic!("lazygit at {}: {e}", found.display())),
    )
}

/// The PATH lazygit runs with (it runs git), each entry made absolute for the same reason.
fn absolute_path_var() -> std::ffi::OsString {
    let here = std::env::current_dir().unwrap();
    let path = std::env::var_os("PATH").unwrap_or_default();
    std::env::join_paths(std::env::split_paths(&path).map(|d| here.join(d))).unwrap()
}

/// How long lazygit gets to load its config and stop at the terminal; far more than it needs.
const LAZYGIT_DEADLINE: std::time::Duration = std::time::Duration::from_secs(30);

/// Runs `cmd` in a new session of its own (`setsid`), so it has no controlling terminal and
/// can't open the one this test was started from. Its output goes to files, not pipes, so
/// nothing it leaves behind can hold the test up after it exits. If it outlives `deadline`,
/// its whole session is killed and the test fails with what it printed so far.
/// Returns (exit status, stdout and stderr together).
fn detached_with_deadline(
    cmd: &mut Command,
    deadline: std::time::Duration,
) -> (std::process::ExitStatus, String) {
    use std::os::unix::process::CommandExt;
    let out = tempfile::tempdir().unwrap();
    let (o, e) = (out.path().join("out"), out.path().join("err"));
    cmd.stdin(std::process::Stdio::null())
        .stdout(std::fs::File::create(&o).unwrap())
        .stderr(std::fs::File::create(&e).unwrap());
    // SAFETY: setsid is async-signal-safe and touches nothing in the parent.
    unsafe {
        cmd.pre_exec(|| {
            if libc::setsid() == -1 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    let mut child = cmd.spawn().unwrap();
    let start = std::time::Instant::now();
    let status = loop {
        if let Some(s) = child.try_wait().unwrap() {
            break Some(s);
        }
        if start.elapsed() > deadline {
            break None;
        }
        std::thread::sleep(std::time::Duration::from_millis(20));
    };
    let late = status.is_none();
    if late {
        // the whole session: lazygit and anything it started
        unsafe { libc::kill(-(child.id() as libc::pid_t), libc::SIGKILL) };
        let _ = child.kill();
    }
    let status = status.unwrap_or_else(|| child.wait().unwrap());
    let printed = format!(
        "{}{}",
        String::from_utf8_lossy(&std::fs::read(&o).unwrap()),
        String::from_utf8_lossy(&std::fs::read(&e).unwrap())
    );
    assert!(
        !late,
        "{cmd:?} was still running after {deadline:?} and was killed: {printed}"
    );
    (status, printed)
}

/// What a real lazygit says about one file, with no terminal. lazygit loads its config
/// before it opens /dev/tty, so a file it accepts gets as far as the terminal, and one it
/// refuses stops at the config with "couldn't be parsed" or "failed to parse YAML"
/// (lazygit 0.66.3, `pkg/config/app_config.go`, `loadUserConfig`).
fn lazygit_says(lazygit: &Path, home: &Path, text: &str) -> String {
    let cfg = home.join(".config/lazygit");
    std::fs::create_dir_all(&cfg).unwrap();
    std::fs::write(cfg.join("config.yml"), "gui:\n  showIcons: false\n").unwrap();
    std::fs::write(cfg.join("bromigos.yml"), text).unwrap();
    let repo = home.join("repo");
    std::fs::create_dir_all(&repo).unwrap();
    // like lazygit below: none of the caller's GIT_DIR, GIT_WORK_TREE or git config
    let git = Command::new("git")
        .args(["init", "-q"])
        .arg(&repo)
        .current_dir(&repo)
        .env_clear()
        .env("HOME", home)
        .env("PATH", absolute_path_var())
        .status()
        .unwrap();
    assert!(git.success());
    let mut lg = Command::new(lazygit);
    lg.current_dir(&repo)
        .env_clear()
        .env("HOME", home)
        .env("PATH", absolute_path_var())
        .env(
            "LG_CONFIG_FILE",
            format!(
                "{},{}",
                cfg.join("config.yml").display(),
                cfg.join("bromigos.yml").display()
            ),
        );
    let (_, all) = detached_with_deadline(&mut lg, LAZYGIT_DEADLINE);
    if all.contains("couldn't be parsed") || all.contains("failed to parse YAML") {
        "refused".into()
    } else if all.contains("/dev/tty") {
        "loaded".into()
    } else {
        panic!("lazygit said neither: {all}")
    }
}

/// Runs only when asked for, and then needs a real lazygit:
/// `LAZYGIT=<path> cargo test -p bromigos --test theme_lazygit -- --ignored lazygit_itself`.
/// The default run checks the current renders with `parse` and holds `parse` to the
/// recorded verdicts; this check asks lazygit itself.
#[test]
#[ignore = "runs real lazygit: LAZYGIT=<path> cargo test -p bromigos --test theme_lazygit -- --ignored lazygit_itself"]
fn lazygit_itself_loads_every_world() {
    let lazygit = find_lazygit().unwrap_or_else(|| {
        panic!("this check runs real lazygit, and there is none: set LAZYGIT=<path> or put lazygit on PATH")
    });
    let ask = |text: &str| lazygit_says(&lazygit, tempfile::tempdir().unwrap().path(), text);
    let mut said = Vec::new();
    for (name, text) in cases() {
        let verdict = ask(&text);
        let want = if name.starts_with("broken-") {
            "refused"
        } else {
            "loaded"
        };
        assert_eq!(verdict, want, "{name}");
        said.push((name, text, verdict));
    }
    // lazygit still says of each recorded file what it said then
    for (name, text, verdict) in recorded() {
        assert_eq!(
            ask(&text),
            verdict,
            "{name}: lazygit's verdict differs from theme_lazygit/"
        );
    }
    // A new recording goes to a directory of its own, never into theme_lazygit/: a person
    // looks at it and replaces theme_lazygit/ with it on purpose.
    if let Some(dir) = std::env::var_os("BROMIGOS_RECORD_LAZYGIT_TO") {
        let dir = PathBuf::from(dir);
        let which = std::env::var("BROMIGOS_RECORD_LAZYGIT").expect(
            "BROMIGOS_RECORD_LAZYGIT=<which lazygit, how got> goes with BROMIGOS_RECORD_LAZYGIT_TO",
        );
        let dir = create_recording_dir(&dir, &recorded_dir()).unwrap_or_else(|e| {
            panic!(
                "{}: {e} (the recording goes to a new directory)",
                dir.display()
            )
        });
        let (_, version) =
            detached_with_deadline(Command::new(&lazygit).arg("--version"), LAZYGIT_DEADLINE);
        let mut out = format!(
            "# What real lazygit said about each file beside this one: every world's rendered\n\
             # lazygit.yml when this was recorded, and two broken ones. Run with no terminal and\n\
             # LG_CONFIG_FILE=config.yml,<file> (see ../theme_lazygit.rs).\n\
             # loaded: it read the config and stopped only at opening /dev/tty.\n\
             # refused: it stopped at the config (\"couldn't be parsed\" / \"failed to parse YAML\").\n\
             # Recorded with lazygit {which}\n\
             # on {} (--version: {}).\n\
             # Record again into a new directory, then replace theme_lazygit/ with it:\n\
             #   LAZYGIT=<path> BROMIGOS_RECORD_LAZYGIT=<which> BROMIGOS_RECORD_DATE=<date> \\\n\
             #   BROMIGOS_RECORD_LAZYGIT_TO=<new dir> \\\n\
             #   cargo test -p bromigos --test theme_lazygit -- --ignored lazygit_itself\n\
             # name verdict\n",
            std::env::var("BROMIGOS_RECORD_DATE").unwrap_or_else(|_| "(date not given)".into()),
            version.trim()
        );
        for (name, text, verdict) in &said {
            std::fs::write(dir.join(format!("{name}.yml")), text).unwrap();
            out.push_str(&format!("{name} {verdict}\n"));
        }
        std::fs::write(dir.join("verdicts.txt"), out).unwrap();
    }
}
