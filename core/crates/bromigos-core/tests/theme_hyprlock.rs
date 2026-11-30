//! The lock screen's colours: `hyprlock.conf.tpl` renders the nine hyprlang variables for
//! every repository theme, and the Wick's are the literals `desktop/hypr/hyprlock.conf` had.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

const VARIABLES: [&str; 9] = [
    "void", "panel", "phosphor", "soft", "dim", "amber", "danger", "glow", "faint",
];

/// The share dir is the repository (as with BROMIGOS_SHARE_DIR=<checkout>).
fn locations(home: &Path) -> Locations {
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let m: HashMap<&str, PathBuf> = [
        ("HOME", home.join("home")),
        ("XDG_RUNTIME_DIR", home.join("run")),
        ("BROMIGOS_SHARE_DIR", repo),
    ]
    .into_iter()
    .collect();
    Locations::new(&Paths::from_lookup(|k| m.get(k).cloned()))
}

/// The `$name = value` lines of a rendered hyprlock.conf.
fn variables(text: &str) -> HashMap<String, String> {
    text.lines()
        .filter_map(|l| l.strip_prefix('$')?.split_once(" = "))
        .map(|(k, v)| (k.to_owned(), v.to_owned()))
        .collect()
}

/// `rgb(rrggbb)` or `rgba(rrggbbaa)`, lowercase hex.
fn is_hyprlang_colour(v: &str) -> bool {
    let hex = |s: &str, n: usize| {
        s.len() == n
            && s.bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    };
    match (v.strip_prefix("rgb("), v.strip_prefix("rgba(")) {
        (Some(r), _) => r.strip_suffix(')').is_some_and(|h| hex(h, 6)),
        (_, Some(r)) => r.strip_suffix(')').is_some_and(|h| hex(h, 8)),
        _ => false,
    }
}

fn render(loc: &Locations, name: &str) -> HashMap<String, String> {
    let t = theme::load(loc, name).unwrap();
    let out: HashMap<String, String> = theme::render(&t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    let text = out.get("hyprlock.conf").expect("no hyprlock.conf rendered");
    variables(text)
}

#[test]
fn every_repository_theme_defines_the_lock_screens_colours() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    for name in names {
        let vars = render(&loc, &name);
        for v in VARIABLES {
            let value = vars.get(v).unwrap_or_else(|| panic!("{name}: no ${v}"));
            assert!(is_hyprlang_colour(value), "{name}: ${v} = {value}");
        }
    }
}

#[test]
fn wick_keeps_the_lock_screens_colours() {
    let dir = tempfile::tempdir().unwrap();
    let vars = render(&locations(dir.path()), "wick");
    let want = [
        ("void", "rgb(000500)"),
        ("panel", "rgba(001300ee)"),
        ("phosphor", "rgb(39ff14)"),
        ("soft", "rgb(9cff8a)"),
        ("dim", "rgb(159b09)"),
        ("amber", "rgb(d4af37)"),
        ("danger", "rgb(ff766f)"),
        ("glow", "rgba(39ff1455)"),
        ("faint", "rgba(159b0999)"),
    ];
    for (k, v) in want {
        assert_eq!(vars.get(k).map(String::as_str), Some(v), "${k}");
    }
}
