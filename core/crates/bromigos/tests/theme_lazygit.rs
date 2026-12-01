//! lazygit's colours (`theme/templates/lazygit.yml.tpl`), end to end in a throwaway HOME:
//! `bromigos theme set <world> --no-reload` writes `current/lazygit.yml` for every world in
//! the repository, in the shape lazygit reads, with the world's own colours; and the `apps`
//! theme-set hook links it to `~/.config/lazygit/bromigos.yml` without touching a user's file.
//!
//! The shape is lazygit's own (v0.66.3, `docs/Config.md`, "theme:"; `pkg/theme/style.go`,
//! `GetTextStyle`): each `gui.theme` key is a list of strings, a colour is `#rrggbb`, and an
//! unquoted `#` would start a YAML comment, so a colour must be quoted.

use std::collections::{BTreeSet, HashMap};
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
// `theme_lazygit.recorded.txt`, beside this file, is what lazygit v0.66.3 itself said about
// every world's rendered file and about two broken ones. `lazygit_itself_loads_every_world`
// runs a real lazygit when there is one (`$LAZYGIT`, else `lazygit` on PATH) and checks it
// says the same; with `BROMIGOS_RECORD_LAZYGIT=<which lazygit, how got>` and
// `BROMIGOS_RECORD_DATE=<yyyy-mm-dd>` it writes the recording again.

const RECORDED: &str = "theme_lazygit.recorded.txt";

/// FNV-1a, 64 bits: a fixed, dependency-free fingerprint of a rendered file, so the
/// recording goes stale (and the test fails) the moment the template or a palette changes.
fn fingerprint(bytes: &[u8]) -> String {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for b in bytes {
        h ^= u64::from(*b);
        h = h.wrapping_mul(0x0100_0000_01b3);
    }
    format!("{h:016x}")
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

/// Every file lazygit is asked about: each world's rendered lazygit.yml, then the two
/// broken ones. (name, text)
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

/// The recording's lines that aren't comments: name -> (fingerprint, verdict).
fn recorded() -> HashMap<String, (String, String)> {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join(RECORDED);
    std::fs::read_to_string(&path)
        .unwrap_or_else(|e| panic!("{}: {e}", path.display()))
        .lines()
        .filter(|l| !l.trim().is_empty() && !l.starts_with('#'))
        .map(|l| {
            let f: Vec<&str> = l.split_whitespace().collect();
            assert_eq!(f.len(), 3, "{l:?}");
            (f[0].to_owned(), (f[1].to_owned(), f[2].to_owned()))
        })
        .collect()
}

#[test]
fn the_parser_agrees_with_lazygits_recorded_verdicts() {
    let rec = recorded();
    let cases = cases();
    assert_eq!(rec.len(), cases.len(), "recording: {:?}", rec.keys());
    for (name, text) in &cases {
        let (print, verdict) = rec
            .get(name)
            .unwrap_or_else(|| panic!("{name} isn't in {RECORDED}: record it again"));
        assert_eq!(
            print,
            &fingerprint(text.as_bytes()),
            "{name} changed since lazygit was asked about it: record {RECORDED} again"
        );
        // the stand-in refuses exactly what lazygit refused
        let ours = std::panic::catch_unwind(|| parse(name, text)).is_ok();
        match verdict.as_str() {
            "loaded" => assert!(ours, "{name}: lazygit loaded it, our parser refused it"),
            "refused" => assert!(!ours, "{name}: lazygit refused it, our parser took it"),
            v => panic!("{name}: unknown verdict {v}"),
        }
    }
}

fn find_lazygit() -> Option<PathBuf> {
    if let Some(p) = std::env::var_os("LAZYGIT") {
        return Some(PathBuf::from(p));
    }
    std::env::var_os("PATH").and_then(|path| {
        std::env::split_paths(&path)
            .map(|d| d.join("lazygit"))
            .find(|p| p.is_file())
    })
}

/// How long lazygit gets to load its config and stop at the terminal; far more than it needs.
const LAZYGIT_DEADLINE: std::time::Duration = std::time::Duration::from_secs(30);

/// What a real lazygit says about one file, with no terminal. lazygit loads its config
/// before it opens /dev/tty, so a file it accepts gets as far as the terminal, and one it
/// refuses stops at the config with "couldn't be parsed" or "failed to parse YAML"
/// (lazygit 0.66.3, `pkg/config/app_config.go`, `loadUserConfig`).
///
/// lazygit runs in a session of its own (`setsid`), so it has no controlling terminal and
/// can't open the one this test was started from, and it is killed after
/// `LAZYGIT_DEADLINE`, so a lazygit that waits on anything fails the test instead of hanging it.
/// Runs `cmd` in a new session with no controlling terminal, kills it if it outlives
/// `deadline`, and panics then, with what it printed so far left to the caller's message.
fn detached_with_deadline(cmd: &mut Command, deadline: std::time::Duration) -> Output {
    use std::os::unix::process::CommandExt;
    // SAFETY: setsid is async-signal-safe and touches nothing in the parent.
    unsafe {
        cmd.pre_exec(|| {
            if libc::setsid() == -1 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    let child = cmd.spawn().unwrap();
    let pid = child.id() as libc::pid_t;
    let (done, wait) = std::sync::mpsc::channel::<()>();
    let killer = std::thread::spawn(move || {
        let late = wait.recv_timeout(deadline).is_err();
        if late {
            // the whole session: lazygit and anything it started
            unsafe { libc::kill(-pid, libc::SIGKILL) };
        }
        late
    });
    let out = child.wait_with_output().unwrap();
    let _ = done.send(());
    let late = killer.join().unwrap();
    assert!(
        !late,
        "lazygit was still running after {deadline:?} and was killed: {}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    out
}

fn lazygit_says(lazygit: &Path, home: &Path, text: &str) -> String {
    let cfg = home.join(".config/lazygit");
    std::fs::create_dir_all(&cfg).unwrap();
    std::fs::write(cfg.join("config.yml"), "gui:\n  showIcons: false\n").unwrap();
    std::fs::write(cfg.join("bromigos.yml"), text).unwrap();
    let repo = home.join("repo");
    std::fs::create_dir_all(&repo).unwrap();
    let git = Command::new("git")
        .args(["init", "-q"])
        .current_dir(&repo)
        .status()
        .unwrap();
    assert!(git.success());
    let mut lg = Command::new(lazygit);
    lg.current_dir(&repo)
        .env_clear()
        .env("HOME", home)
        .env("PATH", std::env::var_os("PATH").unwrap_or_default())
        .env(
            "LG_CONFIG_FILE",
            format!(
                "{},{}",
                cfg.join("config.yml").display(),
                cfg.join("bromigos.yml").display()
            ),
        )
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());
    let o = detached_with_deadline(&mut lg, LAZYGIT_DEADLINE);
    let all = format!(
        "{}{}",
        String::from_utf8_lossy(&o.stdout),
        String::from_utf8_lossy(&o.stderr)
    );
    if all.contains("couldn't be parsed") || all.contains("failed to parse YAML") {
        "refused".into()
    } else if all.contains("/dev/tty") {
        "loaded".into()
    } else {
        panic!("lazygit said neither: {all}")
    }
}

#[test]
fn lazygit_itself_loads_every_world() {
    let Some(lazygit) = find_lazygit() else {
        eprintln!("no lazygit here (set LAZYGIT=<path>); {RECORDED} stands in for it");
        return;
    };
    let cases = cases();
    let mut said = Vec::new();
    for (name, text) in &cases {
        let d = tempfile::tempdir().unwrap();
        said.push((
            name,
            fingerprint(text.as_bytes()),
            lazygit_says(&lazygit, d.path(), text),
        ));
    }
    for (name, _, verdict) in &said {
        let want = if name.starts_with("broken-") {
            "refused"
        } else {
            "loaded"
        };
        assert_eq!(verdict, want, "{name}");
    }
    if let Ok(which) = std::env::var("BROMIGOS_RECORD_LAZYGIT") {
        let version = Command::new(&lazygit).arg("--version").output().unwrap();
        let mut out = format!(
            "# What real lazygit said about each world's rendered lazygit.yml and two broken ones,\n\
             # run with no terminal and LG_CONFIG_FILE=config.yml,<file> (see theme_lazygit.rs).\n\
             # loaded: it read the config and stopped only at opening /dev/tty.\n\
             # refused: it stopped at the config (\"couldn't be parsed\" / \"failed to parse YAML\").\n\
             # Recorded with lazygit {which}\n\
             # on {} (--version: {}).\n\
             # Record again: LAZYGIT=<path> BROMIGOS_RECORD_LAZYGIT=<which> BROMIGOS_RECORD_DATE=<date> \\\n\
             #   cargo test -p bromigos --test theme_lazygit lazygit_itself\n\
             # name fingerprint verdict\n",
            std::env::var("BROMIGOS_RECORD_DATE").unwrap_or_else(|_| "(date not given)".into()),
            String::from_utf8_lossy(&version.stdout).trim()
        );
        for (name, print, verdict) in &said {
            out.push_str(&format!("{name} {print} {verdict}\n"));
        }
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("tests")
            .join(RECORDED);
        std::fs::write(path, out).unwrap();
    } else {
        let rec = recorded();
        for (name, print, verdict) in &said {
            assert_eq!(
                rec.get(name.as_str()),
                Some(&(print.clone(), verdict.clone())),
                "{name}: lazygit's verdict differs from {RECORDED}"
            );
        }
    }
}
