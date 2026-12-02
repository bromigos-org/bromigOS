//! WezTerm's colours (theme/templates/wezterm.toml.tpl), end to end in a throwaway HOME
//! with the repository as the share dir: `bromigos theme set <world> --no-reload` writes
//! a WezTerm colour scheme from the world's palette, and the `apps` theme-set hook links
//! it where WezTerm looks for schemes. Always `--no-reload`: a test must never signal the
//! real desktop.

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

fn repo() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..")
}

fn set(home: &Path, world: &str) -> PathBuf {
    let o: Output = Command::new(env!("CARGO_BIN_EXE_bromigos"))
        .args(["theme", "set", world, "--no-reload"])
        .env_clear()
        .env("HOME", home)
        .env("XDG_RUNTIME_DIR", home.join("run"))
        .env("BROMIGOS_SHARE_DIR", repo())
        .env("BROMIGOS_LIB_BIN", home.join("lib"))
        .env("PATH", home.join("bin"))
        .output()
        .unwrap();
    assert!(
        o.status.success(),
        "{world}: {}",
        String::from_utf8_lossy(&o.stderr)
    );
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
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    names
}

/// `#rrggbb`, as WezTerm's scheme files take it.
fn is_hex(v: &str) -> bool {
    v.len() == 7 && v.starts_with('#') && v[1..].bytes().all(|b| b.is_ascii_hexdigit())
}

/// The `name value` lines of the rendered kitty.conf: the terminal palette the desktop's
/// own terminal already uses, so WezTerm's must be the same.
fn kitty(current: &Path) -> std::collections::HashMap<String, String> {
    std::fs::read_to_string(current.join("kitty.conf"))
        .unwrap()
        .lines()
        .filter_map(|l| {
            let mut w = l.split_whitespace();
            Some((w.next()?.to_owned(), w.next()?.to_owned()))
        })
        .collect()
}

#[test]
fn every_world_writes_a_wezterm_scheme_from_its_palette() {
    let d = tempfile::tempdir().unwrap();
    for world in worlds() {
        let current = set(d.path(), &world);
        let text = std::fs::read_to_string(current.join("wezterm.toml"))
            .unwrap_or_else(|e| panic!("{world}: no wezterm.toml: {e}"));
        let doc: toml::Table = toml::from_str(&text)
            .unwrap_or_else(|e| panic!("{world}: wezterm.toml isn't TOML: {e}\n{text}"));
        assert_eq!(
            doc["metadata"]["name"].as_str(),
            Some("bromigos"),
            "{world}"
        );
        let colors = doc["colors"]
            .as_table()
            .unwrap_or_else(|| panic!("{world}: no [colors]"));
        let k = kitty(&current);
        let s = |key: &str| {
            let v = colors
                .get(key)
                .and_then(|v| v.as_str())
                .unwrap_or_else(|| panic!("{world}: no colors.{key}"));
            assert!(is_hex(v), "{world}: colors.{key} = {v}");
            v.to_owned()
        };
        assert_eq!(s("foreground"), k["foreground"], "{world}");
        assert_eq!(s("background"), k["background"], "{world}");
        assert_eq!(s("cursor_bg"), k["cursor"], "{world}");
        assert_eq!(s("cursor_border"), k["cursor"], "{world}");
        assert_eq!(s("cursor_fg"), k["cursor_text_color"], "{world}");
        assert_eq!(s("selection_bg"), k["selection_background"], "{world}");
        assert_eq!(s("selection_fg"), k["selection_foreground"], "{world}");
        for (key, from) in [("ansi", 0), ("brights", 8)] {
            let list = colors[key]
                .as_array()
                .unwrap_or_else(|| panic!("{world}: colors.{key} isn't a list"));
            assert_eq!(list.len(), 8, "{world}: colors.{key}");
            for (i, v) in list.iter().enumerate() {
                let v = v.as_str().unwrap();
                assert!(is_hex(v), "{world}: colors.{key}[{i}] = {v}");
                assert_eq!(
                    v,
                    k[&format!("color{}", from + i)],
                    "{world}: colors.{key}[{i}]"
                );
            }
        }
    }
}

#[test]
fn wick_writes_the_wezterm_colours_the_desktop_has() {
    let d = tempfile::tempdir().unwrap();
    let text = std::fs::read_to_string(set(d.path(), "wick").join("wezterm.toml")).unwrap();
    let doc: toml::Table = toml::from_str(&text).unwrap();
    let colors = doc["colors"].as_table().unwrap();
    assert_eq!(colors["background"].as_str(), Some("#000500"));
    assert_eq!(colors["cursor_bg"].as_str(), Some("#39ff14"));
    // color11, the bright yellow: gold, as in kitty, Ghostty and Alacritty
    assert_eq!(colors["brights"][3].as_str(), Some("#f0d36a"));
}

fn hook(home: &Path, current: &Path, with_wezterm: bool) {
    // a PATH of only the tools the hook uses, so a WezTerm, tmux or browser installed on
    // the machine running the test is never seen
    let bin = home.join("hookbin");
    std::fs::create_dir_all(&bin).unwrap();
    for tool in ["bash", "mkdir", "ln", "tr", "readlink"] {
        let link = bin.join(tool);
        if link.symlink_metadata().is_err() {
            let real = ["/usr/bin", "/bin"]
                .iter()
                .map(|d| Path::new(d).join(tool))
                .find(|p| p.exists())
                .unwrap_or_else(|| panic!("no {tool}"));
            std::os::unix::fs::symlink(real, link).unwrap();
        }
    }
    let wezterm = bin.join("wezterm");
    if with_wezterm {
        // the hook only asks whether WezTerm is installed (`command -v`); it never runs it
        std::fs::write(&wezterm, "#!/bin/sh\nexit 1\n").unwrap();
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&wezterm, std::fs::Permissions::from_mode(0o755)).unwrap();
    } else {
        let _ = std::fs::remove_file(&wezterm);
    }
    let o = Command::new(bin.join("bash"))
        .arg(repo().join("desktop/hooks/theme-set.d/apps"))
        .arg("wick")
        .env_clear()
        .env("HOME", home)
        .env("BROMIGOS_THEME_DIR", current)
        .env("PATH", &bin)
        .output()
        .unwrap();
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
}

#[test]
fn the_apps_hook_links_the_scheme_where_wezterm_reads_it() {
    let d = tempfile::tempdir().unwrap();
    let home = d.path();
    let current = set(home, "wick");
    let target = home.join(".config/wezterm/colors/bromigos.toml");

    // no WezTerm installed: nothing is made
    hook(home, &current, false);
    assert!(!target.exists() && target.symlink_metadata().is_err());

    hook(home, &current, true);
    assert_eq!(
        std::fs::read_link(&target).unwrap(),
        current.join("wezterm.toml")
    );
    // it follows the world: the link names current/, which the next `theme set` swaps
    set(home, "tidewell");
    let text = std::fs::read_to_string(&target).unwrap();
    assert!(text.contains("theme \"tidewell\""), "{text}");
}

#[test]
fn the_apps_hook_keeps_a_users_own_scheme() {
    let d = tempfile::tempdir().unwrap();
    let home = d.path();
    let current = set(home, "wick");
    let target = home.join(".config/wezterm/colors/bromigos.toml");
    std::fs::create_dir_all(target.parent().unwrap()).unwrap();
    std::fs::write(&target, "# mine\n").unwrap();
    hook(home, &current, true);
    assert!(target.symlink_metadata().unwrap().file_type().is_file());
    assert_eq!(std::fs::read_to_string(&target).unwrap(), "# mine\n");
}
