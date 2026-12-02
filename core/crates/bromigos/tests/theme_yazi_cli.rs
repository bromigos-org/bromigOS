//! yazi's colours (theme/templates/yazi.toml.tpl), end to end in a throwaway HOME with
//! the repository as the share dir: `bromigos theme set <world> --no-reload` writes a yazi
//! flavor from the world's palette, and the `apps` theme-set hook links it where yazi
//! looks for the flavor "bromigos". Always `--no-reload`: a test must never signal the real
//! desktop. That the flavor is one yazi accepts is bromigos-core's `theme_yazi`, which
//! checks the same rendering against a validator and yazi's own loader.

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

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

/// What bromigos-core renders for a world, the text `theme_yazi` checks.
fn rendered(world: &str) -> String {
    let d = tempfile::tempdir().unwrap();
    let m: HashMap<&str, PathBuf> = [
        ("HOME", d.path().join("home")),
        ("XDG_RUNTIME_DIR", d.path().join("run")),
        ("BROMIGOS_SHARE_DIR", repo()),
    ]
    .into_iter()
    .collect();
    let loc = Locations::new(&Paths::from_lookup(|k| m.get(k).cloned()));
    let t = theme::load(&loc, world).unwrap();
    theme::render(&t, &theme::templates(&loc).unwrap())
        .unwrap()
        .into_iter()
        .find(|(name, _)| name == "yazi.toml")
        .unwrap()
        .1
}

#[test]
fn every_world_writes_its_yazi_flavor() {
    let d = tempfile::tempdir().unwrap();
    let mut worlds: Vec<String> = std::fs::read_dir(repo().join("themes"))
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.path().join("colors.toml").is_file())
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .collect();
    worlds.sort();
    assert!(
        worlds.len() > 1,
        "expected the repository's worlds, got {worlds:?}"
    );
    for world in worlds {
        let current = set(d.path(), &world);
        let text = std::fs::read_to_string(current.join("yazi.toml"))
            .unwrap_or_else(|e| panic!("{world}: no yazi.toml: {e}"));
        assert!(text.contains(&format!("theme \"{world}\"")), "{world}");
        assert_eq!(text, rendered(&world), "{world}");
    }
}

/// Runs the `apps` hook with a PATH of one folder holding links to only the tools it
/// uses, so nothing installed on the machine (a real yazi, tmux, a browser) is ever seen.
/// With `with_yazi`, a stand-in yazi is there too: the hook only asks whether yazi is
/// installed (`command -v`), so the stand-in fails, and leaves a mark, if it's ever run.
fn hook(home: &Path, current: &Path, with_yazi: bool) {
    hook_env(home, current, with_yazi, &[]);
}

/// The same, with extra environment variables for the hook.
fn hook_env(home: &Path, current: &Path, with_yazi: bool, env: &[(&str, &str)]) {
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
        .envs(env.iter().copied())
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
    hook(home, &current, false);
    assert!(target.symlink_metadata().is_err());
    assert!(!home.join(".config/yazi").exists());

    hook(home, &current, true);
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
    hook(home, &current, true);
    assert!(target.symlink_metadata().unwrap().file_type().is_file());
    assert_eq!(std::fs::read_to_string(&target).unwrap(), "# mine\n");
}

/// yazi reads its config from YAZI_CONFIG_HOME, else $XDG_CONFIG_HOME/yazi, else
/// ~/.config/yazi, each only when absolute (yazi-fs 26.5.6, src/xdg.rs, load_config_dir).
#[test]
fn the_apps_hook_follows_yazis_config_folder() {
    let flavor = "flavors/bromigos.yazi/flavor.toml";
    let cases: [(&[(&str, &str)], &str); 4] = [
        (&[("YAZI_CONFIG_HOME", "@/yazi-own")], "yazi-own"),
        (&[("XDG_CONFIG_HOME", "@/xdg")], "xdg/yazi"),
        (
            &[
                ("YAZI_CONFIG_HOME", "@/yazi-own"),
                ("XDG_CONFIG_HOME", "@/xdg"),
            ],
            "yazi-own",
        ),
        (&[("YAZI_CONFIG_HOME", "relative/yazi")], ".config/yazi"),
    ];
    for (env, want) in cases {
        let d = tempfile::tempdir().unwrap();
        let home = d.path();
        let current = set(home, "wick");
        let at = home.display().to_string();
        let env: Vec<(&str, String)> = env.iter().map(|(k, v)| (*k, v.replace('@', &at))).collect();
        let pairs: Vec<(&str, &str)> = env.iter().map(|(k, v)| (*k, v.as_str())).collect();
        hook_env(home, &current, true, &pairs);
        let target = home.join(want).join(flavor);
        assert_eq!(
            std::fs::read_link(&target).ok(),
            Some(current.join("yazi.toml")),
            "{env:?}"
        );
        for other in ["yazi-own", "xdg/yazi", ".config/yazi", "relative/yazi"] {
            if other != want {
                assert!(
                    home.join(other).join(flavor).symlink_metadata().is_err(),
                    "{env:?}: {other}"
                );
            }
        }
    }
}
