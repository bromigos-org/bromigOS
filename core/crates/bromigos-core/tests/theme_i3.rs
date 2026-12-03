//! The X11 session's colours (docs/x11.md): `i3.conf.tpl` renders, for every repository
//! theme at normal and high contrast, only `set $bromigos_<role> #rrggbb` variables, i3's
//! `client.<class>` colour lines, each with i3's five colours (border, background, text,
//! indicator, child border; `client.background` one), from the theme's own palette, and
//! the bar with its colours written out: i3 can't use a variable set in an included file
//! back in the file that includes it, so the session's config (desktop/x11/i3.conf) reads
//! none and has no bar of its own. With i3 installed, `i3 -C` checks the whole config.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::accessibility::{self, Settings};
use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

fn repo() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..")
}

fn locations(home: &Path) -> Locations {
    let m: HashMap<&str, PathBuf> = [
        ("HOME", home.join("home")),
        ("XDG_RUNTIME_DIR", home.join("run")),
        ("BROMIGOS_SHARE_DIR", repo()),
    ]
    .into_iter()
    .collect();
    Locations::new(&Paths::from_lookup(|k| m.get(k).cloned()))
}

fn is_colour(v: &str) -> bool {
    v.len() == 7 && v.starts_with('#') && v[1..].bytes().all(|b| b.is_ascii_hexdigit())
}

fn i3(loc: &Locations, name: &str, a11y: &Settings) -> String {
    let mut t = theme::load(loc, name).unwrap();
    if a11y.high_contrast() {
        t.colors = accessibility::high_contrast(&t.colors);
    }
    theme::render_with(&t, &theme::templates(loc).unwrap(), a11y)
        .unwrap()
        .into_iter()
        .find(|(o, _)| o == "i3.conf")
        .expect("no i3.conf rendered")
        .1
}

/// Checks every line and returns the variables it sets.
fn check(name: &str, text: &str) -> HashMap<String, String> {
    let mut vars = HashMap::new();
    let mut classes = vec![];
    let mut bar_colours = vec![];
    let mut depth = 0; // 1 in the bar, 2 in its colours
    let mut bars = 0;
    for line in text.lines().map(str::trim) {
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let words: Vec<&str> = line.split_whitespace().collect();
        match (depth, words[0]) {
            (0, "bar") => {
                assert_eq!(words, ["bar", "{"], "{name}: {line}");
                depth = 1;
                bars += 1;
            }
            (1, "colors") => {
                assert_eq!(words, ["colors", "{"], "{name}: {line}");
                depth = 2;
            }
            (1 | 2, "}") => depth -= 1,
            (1, "position" | "status_command" | "tray_output" | "font") => {}
            (2, "background" | "statusline" | "separator") => {
                assert_eq!(words.len(), 2, "{name}: {line}");
                assert!(is_colour(words[1]), "{name}: {line}");
                bar_colours.push(words[0]);
            }
            (2, w) if w.ends_with("_workspace") => {
                assert_eq!(words.len(), 4, "{name}: border, background, text: {line}");
                assert!(words[1..].iter().all(|w| is_colour(w)), "{name}: {line}");
                bar_colours.push(w);
            }
            (0, "set") => {
                assert_eq!(words.len(), 3, "{name}: {line}");
                assert!(words[1].starts_with("$bromigos_"), "{name}: {line}");
                assert!(is_colour(words[2]), "{name}: {line}");
                vars.insert(words[1].to_owned(), words[2].to_owned());
            }
            (0, "client.background") => {
                assert_eq!(words.len(), 2, "{name}: {line}");
                assert!(is_colour(words[1]), "{name}: {line}");
                classes.push(words[0]);
            }
            (0, c) if c.starts_with("client.") => {
                assert_eq!(words.len(), 6, "{name}: five colours: {line}");
                assert!(words[1..].iter().all(|w| is_colour(w)), "{name}: {line}");
                classes.push(c);
            }
            _ => panic!("{name}: only set and client lines, and the bar: {line}"),
        }
    }
    assert_eq!((depth, bars), (0, 1), "{name}: one bar, closed");
    bar_colours.sort();
    assert_eq!(
        bar_colours,
        [
            "active_workspace",
            "background",
            "focused_workspace",
            "inactive_workspace",
            "separator",
            "statusline",
            "urgent_workspace"
        ],
        "{name}"
    );
    classes.sort();
    assert_eq!(
        classes,
        [
            "client.background",
            "client.focused",
            "client.focused_inactive",
            "client.unfocused",
            "client.urgent"
        ],
        "{name}"
    );
    vars
}

#[test]
fn every_theme_renders_i3_colours_and_the_bar() {
    let d = tempfile::tempdir().unwrap();
    let loc = locations(d.path());
    // i3 can't read in the session's config a variable set in a file it includes (i3bar
    // got "$bromigos_panel" as a colour), and a second bar there would be a second bar
    let session = std::fs::read_to_string(repo().join("desktop/x11/i3.conf")).unwrap();
    let used: Vec<&str> = session
        .lines()
        .filter(|l| !l.trim_start().starts_with('#'))
        .flat_map(|l| l.split_whitespace())
        .filter(|w| w.starts_with("$bromigos_") || *w == "bar")
        .collect();
    assert!(used.is_empty(), "the session's config: {used:?}");
    let names = theme::names(&loc);
    assert!(names.len() > 1);
    let high = Settings {
        contrast: "high".into(),
        ..Settings::default()
    };
    for name in &names {
        for a11y in [&Settings::default(), &high] {
            check(name, &i3(&loc, name, a11y));
        }
    }
    let t = theme::load(&loc, "wick").unwrap();
    let primary = &t.colors.palette.iter().find(|(k, _)| k == "primary").unwrap().1;
    assert!(
        i3(&loc, "wick", &Settings::default()).contains(&format!("client.focused          {primary} ")),
        "the focused border is the theme's primary"
    );
}

/// With i3 installed (the desktop tests' CI image has it), the session's whole config,
/// with a theme's rendered colours where it includes them, is one i3 accepts (`i3 -C`).
#[test]
fn i3_itself_accepts_the_session_config() {
    let Some(i3_bin) = std::env::var_os("PATH").and_then(|p| {
        std::env::split_paths(&p)
            .map(|d| d.join("i3"))
            .find(|f| f.is_file())
    }) else {
        eprintln!("i3 is not installed here: skipped");
        return;
    };
    let d = tempfile::tempdir().unwrap();
    let loc = locations(d.path());
    for name in ["wick", "mire"] {
        let home = d.path().join(format!("home-{name}"));
        let current = home.join(".local/state/bromigos/theme/current");
        std::fs::create_dir_all(&current).unwrap();
        std::fs::create_dir_all(home.join(".config/bromigos")).unwrap();
        std::fs::write(home.join(".config/bromigos/i3.conf"), "").unwrap();
        std::fs::write(
            current.join("i3.conf"),
            i3(&loc, name, &Settings::default()),
        )
        .unwrap();
        let o = std::process::Command::new(&i3_bin)
            .args(["-C", "-c"])
            .arg(repo().join("desktop/x11/i3.conf"))
            .env_clear()
            .env("HOME", &home)
            .env("PATH", std::env::var_os("PATH").unwrap_or_default())
            .output()
            .unwrap();
        let said = format!(
            "{}{}",
            String::from_utf8_lossy(&o.stdout),
            String::from_utf8_lossy(&o.stderr)
        );
        assert!(o.status.success(), "{name}: {said}");
        assert!(!said.contains("ERROR"), "{name}: {said}");
    }
}
