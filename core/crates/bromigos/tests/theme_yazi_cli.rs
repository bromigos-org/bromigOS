//! yazi's colours (theme/templates/yazi.toml.tpl), end to end in a throwaway HOME with
//! the repository as the share dir: `bromigos theme set <world> --no-reload` writes a yazi
//! flavor from the world's palette, and the `apps` theme-set hook links it where yazi
//! looks for the flavor "bromigos". Always `--no-reload`: a test must never signal the real
//! desktop. Each flavor written must be one yazi's own loader accepted, as recorded in
//! bromigos-core's yazi_loader.toml, which `theme_yazi` also checks.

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

/// yazi's verdict on each world's flavor and the flavor's SHA-256, as bromigos-core's
/// `theme_yazi` checks them: `[rendered]` in its yazi_loader.toml (`wick = "ok <hex>"`).
fn recorded() -> toml::Table {
    let path = repo().join("core/crates/bromigos-core/tests/yazi_loader.toml");
    let doc: toml::Table = toml::from_str(&std::fs::read_to_string(path).unwrap()).unwrap();
    doc["rendered"].as_table().unwrap().clone()
}

#[test]
fn every_world_writes_its_yazi_flavor() {
    let d = tempfile::tempdir().unwrap();
    let rec = recorded();
    let mut worlds: Vec<String> = std::fs::read_dir(repo().join("themes"))
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.path().join("colors.toml").is_file())
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .collect();
    worlds.sort();
    assert!(worlds.len() > 1, "only {worlds:?}");
    for world in worlds {
        let current = set(d.path(), &world);
        let text = std::fs::read_to_string(current.join("yazi.toml"))
            .unwrap_or_else(|e| panic!("{world}: no yazi.toml: {e}"));
        assert!(text.contains(&format!("theme \"{world}\"")), "{world}");
        use sha2::{Digest, Sha256};
        let sha: String = Sha256::digest(text.as_bytes())
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect();
        let want = format!("ok {sha}");
        let got = rec[&world].as_str();
        assert_eq!(got, Some(want.as_str()), "{world}: yazi's verdict");
    }
}

/// Runs the `apps` hook with a PATH of one folder holding links to only the tools it
/// uses, so nothing installed on the machine (a real yazi, tmux, a browser) is ever seen.
/// With `with_yazi`, a stand-in yazi is there too: the hook only asks whether yazi is
/// installed (`command -v`), so the stand-in fails, and leaves a mark, if it's ever run.
/// `env` adds variables to the hook's otherwise empty environment.
fn hook(home: &Path, current: &Path, with_yazi: bool, env: &[(&str, PathBuf)]) {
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
    let yazi = bin.join("yazi");
    if with_yazi {
        let mark = home.join("yazi-ran");
        std::fs::write(
            &yazi,
            format!("#!/bin/sh\n: > '{}'\nexit 1\n", mark.display()),
        )
        .unwrap();
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&yazi, std::fs::Permissions::from_mode(0o755)).unwrap();
    } else {
        let _ = std::fs::remove_file(&yazi);
    }
    let o = Command::new(bin.join("bash"))
        .arg(repo().join("desktop/hooks/theme-set.d/apps"))
        .arg("wick")
        .env_clear()
        .env("HOME", home)
        .env("BROMIGOS_THEME_DIR", current)
        .env("PATH", &bin)
        .envs(env.iter().cloned())
        .current_dir(home)
        .output()
        .unwrap();
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    assert!(!home.join("yazi-ran").exists(), "the hook ran yazi");
}

#[test]
fn the_apps_hook_links_the_flavor_where_yazi_reads_it() {
    let d = tempfile::tempdir().unwrap();
    let home = d.path();
    let current = set(home, "wick");
    let target = home.join(".config/yazi/flavors/bromigos.yazi/flavor.toml");

    // no yazi installed: nothing is made
    hook(home, &current, false, &[]);
    assert!(target.symlink_metadata().is_err());
    assert!(!home.join(".config/yazi").exists());

    hook(home, &current, true, &[]);
    assert_eq!(
        std::fs::read_link(&target).unwrap(),
        current.join("yazi.toml")
    );
    // it follows the world: the link names current/, which the next `theme set` swaps
    set(home, "tidewell");
    let text = std::fs::read_to_string(&target).unwrap();
    assert!(text.contains("theme \"tidewell\""), "{text}");
}

#[test]
fn the_apps_hook_keeps_a_users_own_flavor() {
    let d = tempfile::tempdir().unwrap();
    let home = d.path();
    let current = set(home, "wick");
    let target = home.join(".config/yazi/flavors/bromigos.yazi/flavor.toml");
    std::fs::create_dir_all(target.parent().unwrap()).unwrap();
    std::fs::write(&target, "# mine\n").unwrap();
    hook(home, &current, true, &[]);
    assert!(target.symlink_metadata().unwrap().file_type().is_file());
    assert_eq!(std::fs::read_to_string(&target).unwrap(), "# mine\n");
}

/// yazi reads its config from YAZI_CONFIG_HOME, else $XDG_CONFIG_HOME/yazi, else
/// ~/.config/yazi, each only when absolute (yazi-fs 26.5.6, src/xdg.rs, load_config_dir).
#[test]
fn the_apps_hook_follows_yazis_config_folder() {
    let flavor = "flavors/bromigos.yazi/flavor.toml";
    let all = ["yazi-own", "xdg/yazi", ".config/yazi", "relative/yazi"];
    for (yazi_home, xdg, want) in [
        (Some("yazi-own"), None, "yazi-own"),
        (None, Some("xdg"), "xdg/yazi"),
        (Some("yazi-own"), Some("xdg"), "yazi-own"),
        (Some("relative/yazi"), None, ".config/yazi"),
    ] {
        let d = tempfile::tempdir().unwrap();
        let home = d.path();
        let current = set(home, "wick");
        // a relative value stays relative, which yazi ignores; the hook runs in `home`
        let path = |v: &str| match v.starts_with("relative") {
            true => PathBuf::from(v),
            false => home.join(v),
        };
        let mut env = Vec::new();
        env.extend(yazi_home.map(|v| ("YAZI_CONFIG_HOME", path(v))));
        env.extend(xdg.map(|v| ("XDG_CONFIG_HOME", path(v))));
        hook(home, &current, true, &env);
        let link = std::fs::read_link(home.join(want).join(flavor)).ok();
        assert_eq!(link, Some(current.join("yazi.toml")), "{env:?}");
        for other in all.iter().filter(|o| **o != want) {
            let made = home.join(other).join(flavor).symlink_metadata().is_ok();
            assert!(!made, "{env:?}: {other}");
        }
    }
}
