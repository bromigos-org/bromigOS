//! The app bundle's lazygit settings (`apps/lazygit/config.yml`), which
//! `bromigos apps setup` copies to `~/.config/lazygit/config.yml` once. lazygit migrates a
//! config that uses an old key name: it prints "must be migrated" and rewrites the file
//! on first start. The shipped copy must use no such key, so the person's file stays as
//! it was seeded.
//!
//! `migrations` below is a stand-in for lazygit's migrations: the key paths lazygit
//! v0.68.0, the version Arch Linux ships, migrates (`pkg/config/app_config.go`,
//! `computeMigratedConfig`). `apps_lazygit/`, beside this file, holds files real lazygit
//! v0.68.0 was given and `verdicts.txt`, what it did with each; the stand-in must agree
//! with every verdict. `lazygit_itself_keeps_the_shipped_file` runs a real lazygit
//! (`$LAZYGIT`, else `lazygit` on PATH) only when asked for with `--ignored`.

use std::path::{Path, PathBuf};
use std::process::Command;

fn repo() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..")
}

fn shipped() -> String {
    std::fs::read_to_string(repo().join("apps/lazygit/config.yml")).unwrap()
}

/// Key paths lazygit v0.68.0 renames, moves or rewrites whatever their value
/// (`computeMigratedConfig`: `pathsToReplace`, `pathsToMove`, `migrateBranchColors`,
/// `migratePaging`, `migratePagersToDiffRenderers`, `migrateSkipHookPrefix`,
/// `migrateAllBranchesLogCmd`, `changeElementToSequence` on git.commitPrefix,
/// `changeCommitPrefixesMap`).
const MIGRATED: [&str; 18] = [
    "gui.skipUnstageLineWarning",
    "keybinding.universal.executeCustomCommand",
    "keybinding.universal.cyclePagers",
    "keybinding.universal.cyclePagersReverse",
    "gui.windowSize",
    "gui.wrapLinesInStagingView",
    "gui.useHunkModeInStagingView",
    "keybinding.files.openMergeTool",
    "keybinding.worktrees.viewWorktreeOptions",
    "gui.authorColors",
    "gui.branchColorPatterns",
    "gui.branchColors",
    "git.paging",
    "git.pagers",
    "git.skipHookPrefix",
    "git.allBranchesLogCmd",
    "git.commitPrefix",
    "git.commitPrefixes",
];

/// Keys in a custom command lazygit v0.68.0 folds into `output`
/// (`changeCustomCommandStreamAndOutputToOutputEnum`).
const CUSTOM_COMMAND_KEYS: [&str; 3] = ["subprocess", "stream", "showOutput"];

/// What would make lazygit migrate `text`, read as block YAML: one finding per line.
/// Also a keybinding set to null (`changeNullKeybindingsToDisabled`) and
/// `git.log.order: default` (`migrateDefaultLogOrder`). Stricter than lazygit in one way:
/// it names these keys whatever their value's shape.
fn migrations(text: &str) -> Vec<String> {
    let lines: Vec<(usize, &str)> = text
        .lines()
        .map(|l| l.split(" #").next().unwrap().trim_end())
        .filter(|l| !l.trim().is_empty() && !l.trim_start().starts_with('#'))
        .map(|l| (l.len() - l.trim_start().len(), l.trim_start()))
        .collect();
    let mut stack: Vec<(usize, String)> = Vec::new();
    let mut found = Vec::new();
    for (i, &(indent, line)) in lines.iter().enumerate() {
        // a "- " list item opens a level of its own, two columns in
        let (indent, line) = match line.strip_prefix("- ") {
            Some(rest) => {
                while stack.last().is_some_and(|(d, _)| *d >= indent) {
                    stack.pop();
                }
                stack.push((indent, "[]".into()));
                (indent + 2, rest.trim_start())
            }
            None => (indent, line),
        };
        let Some((key, value)) = line.split_once(':') else {
            continue;
        };
        let key = key.trim().trim_matches('"').trim_matches('\'');
        let value = value.trim();
        while stack.last().is_some_and(|(d, _)| *d >= indent) {
            stack.pop();
        }
        let parents: Vec<&str> = stack.iter().map(|(_, k)| k.as_str()).collect();
        let path = parents
            .iter()
            .copied()
            .chain([key])
            .collect::<Vec<_>>()
            .join(".");
        let has_children = lines.get(i + 1).is_some_and(|(d, _)| *d > indent);
        if MIGRATED.contains(&path.as_str()) {
            found.push(path.clone());
        }
        if parents.first() == Some(&"customCommands") && CUSTOM_COMMAND_KEYS.contains(&key) {
            found.push(path.clone());
        }
        if path.starts_with("keybinding.")
            && !has_children
            && (value.is_empty() || value == "null" || value == "~")
        {
            found.push(format!("{path} is null"));
        }
        if path == "git.log.order" && value.trim_matches('"').trim_matches('\'') == "default" {
            found.push(format!("{path}: default"));
        }
        stack.push((indent, key.to_owned()));
    }
    found
}

#[test]
fn the_shipped_lazygit_settings_use_no_key_lazygit_migrates() {
    let found = migrations(&shipped());
    assert!(
        found.is_empty(),
        "lazygit would rewrite the seeded config.yml on first start: {found:?}"
    );
}

fn recorded_dir() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/apps_lazygit")
}

/// The recorded files and what lazygit did with each: (name, text, verdict).
fn recorded() -> Vec<(String, String, String)> {
    let dir = recorded_dir();
    let rec: Vec<_> = std::fs::read_to_string(dir.join("verdicts.txt"))
        .unwrap()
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
    for want in ["migrated", "kept"] {
        assert!(rec.iter().any(|r| r.2 == want), "no {want} file recorded");
    }
    rec
}

#[test]
fn the_stand_in_agrees_with_lazygits_recorded_verdicts() {
    let rec = recorded();
    assert!(
        rec.iter()
            .any(|(name, _, v)| name == "shipped-before" && v == "migrated"),
        "the old shipped file is recorded as migrated"
    );
    for (name, text, verdict) in rec {
        let found = migrations(&text);
        match verdict.as_str() {
            "migrated" => assert!(
                !found.is_empty(),
                "{name}: lazygit migrated it, we found nothing"
            ),
            "kept" => assert!(
                found.is_empty(),
                "{name}: lazygit kept it, we found {found:?}"
            ),
            v => panic!("{name}: unknown verdict {v}"),
        }
    }
}

// ------------------------------------------------------------------ lazygit itself

/// `$LAZYGIT`, else `lazygit` on PATH, made absolute.
fn find_lazygit() -> Option<PathBuf> {
    let found = match std::env::var_os("LAZYGIT") {
        Some(p) => PathBuf::from(p),
        None => std::env::split_paths(&std::env::var_os("PATH")?)
            .map(|d| d.join("lazygit"))
            .find(|p| p.is_file())?,
    };
    Some(std::fs::canonicalize(&found).unwrap())
}

/// What a real lazygit does with `text` as the user's config.yml, in a throwaway HOME,
/// with no terminal: "migrated" when it says so and rewrites the file, "kept" when it gets
/// as far as opening /dev/tty with the file untouched. Runs it in a session of its own
/// (`setsid`), output to files, killed after 30 seconds.
fn lazygit_says(lazygit: &Path, text: &str) -> String {
    use std::os::unix::process::CommandExt;
    let home = tempfile::tempdir().unwrap();
    let home = home.path();
    let cfg = home.join(".config/lazygit/config.yml");
    std::fs::create_dir_all(cfg.parent().unwrap()).unwrap();
    std::fs::write(&cfg, text).unwrap();
    let repo = home.join("repo");
    std::fs::create_dir_all(&repo).unwrap();
    let path = std::env::var_os("PATH").unwrap_or_default();
    assert!(
        Command::new("git")
            .args(["init", "-q"])
            .current_dir(&repo)
            .env_clear()
            .env("HOME", home)
            .env("PATH", &path)
            .status()
            .unwrap()
            .success()
    );
    let out = home.join("out");
    let mut lg = Command::new(lazygit);
    lg.current_dir(&repo)
        .env_clear()
        .env("HOME", home)
        .env("PATH", &path)
        .stdin(std::process::Stdio::null())
        .stdout(std::fs::File::create(&out).unwrap())
        .stderr(std::fs::File::create(home.join("err")).unwrap());
    // SAFETY: setsid is async-signal-safe and touches nothing in the parent.
    unsafe {
        lg.pre_exec(|| {
            if libc::setsid() == -1 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    let mut child = lg.spawn().unwrap();
    let start = std::time::Instant::now();
    while child.try_wait().unwrap().is_none() {
        if start.elapsed() > std::time::Duration::from_secs(30) {
            unsafe { libc::kill(-(child.id() as libc::pid_t), libc::SIGKILL) };
            let _ = child.wait();
            panic!("lazygit was still running after 30s");
        }
        std::thread::sleep(std::time::Duration::from_millis(20));
    }
    let said = format!(
        "{}{}",
        std::fs::read_to_string(&out).unwrap(),
        std::fs::read_to_string(home.join("err")).unwrap()
    );
    let after = std::fs::read_to_string(&cfg).unwrap();
    if said.contains("must be migrated") {
        assert_ne!(
            after, text,
            "lazygit said it migrated but kept the file: {said}"
        );
        "migrated".into()
    } else if said.contains("/dev/tty") {
        assert_eq!(
            after, text,
            "lazygit changed the file without a word: {said}"
        );
        "kept".into()
    } else {
        panic!("lazygit said neither: {said}")
    }
}

/// Runs only when asked for, and then needs a real lazygit:
/// `LAZYGIT=<path> cargo test -p bromigos --test apps_lazygit -- --ignored`.
#[test]
#[ignore = "runs real lazygit: LAZYGIT=<path> cargo test -p bromigos --test apps_lazygit -- --ignored"]
fn lazygit_itself_keeps_the_shipped_file() {
    let lazygit = find_lazygit().expect("no lazygit: set LAZYGIT or put it on PATH");
    assert_eq!(lazygit_says(&lazygit, &shipped()), "kept");
}

#[test]
#[ignore = "runs real lazygit: LAZYGIT=<path> cargo test -p bromigos --test apps_lazygit -- --ignored"]
fn lazygit_itself_gives_every_recorded_verdict() {
    let lazygit = find_lazygit().expect("no lazygit: set LAZYGIT or put it on PATH");
    for (name, text, verdict) in recorded() {
        assert_eq!(lazygit_says(&lazygit, &text), verdict, "{name}");
    }
}
