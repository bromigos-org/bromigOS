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
/// stand-in `lazygit`: the hook only asks whether the command exists, never runs it.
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
        std::fs::write(&fake, "#!/bin/sh\nexit 0\n").unwrap();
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
