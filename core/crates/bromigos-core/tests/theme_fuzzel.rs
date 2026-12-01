//! The fuzzel launcher's colours: `fuzzel.ini.tpl` renders a `[colors]` section for every
//! repository theme, in fuzzel's `rrggbbaa` format and with only the colour names fuzzel
//! knows, and the Wick's are the rofi launcher's colours.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

/// The `[colors]` names the template sets. Each one was loaded by the real fuzzel 1.9.2
/// (`fuzzel --config=<file>`) with no config error; that fuzzel refuses `prompt`,
/// `placeholder`, `input` and `counter` ("not a valid option"), and stops on them.
const NAMES: [&str; 7] = [
    "background",
    "text",
    "match",
    "selection",
    "selection-text",
    "selection-match",
    "border",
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

/// The `name=value` lines of a rendered fuzzel.ini's `[colors]` section, after checking
/// that every other line is a comment or blank and that no key comes twice.
fn colors(name: &str, text: &str) -> HashMap<String, String> {
    let mut section = None;
    let mut out = HashMap::new();
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Some(s) = line.strip_prefix('[') {
            section = Some(s.strip_suffix(']').expect("an unclosed section").to_owned());
            continue;
        }
        assert_eq!(
            section.as_deref(),
            Some("colors"),
            "{name}: {line:?} outside [colors]"
        );
        let (k, v) = line
            .split_once('=')
            .unwrap_or_else(|| panic!("{name}: not key=value: {line:?}"));
        assert!(
            out.insert(k.to_owned(), v.to_owned()).is_none(),
            "{name}: {k} twice"
        );
    }
    out
}

/// fuzzel's colour: eight hex digits, rrggbbaa, no `#`.
fn is_fuzzel_colour(v: &str) -> bool {
    v.len() == 8 && v.bytes().all(|b| b.is_ascii_hexdigit())
}

fn render(loc: &Locations, name: &str) -> HashMap<String, String> {
    let t = theme::load(loc, name).unwrap();
    let out: HashMap<String, String> = theme::render(&t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    let text = out.get("fuzzel.ini").expect("no fuzzel.ini rendered");
    colors(name, text)
}

#[test]
fn every_repository_theme_writes_a_valid_fuzzel_theme() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    for name in names {
        let c = render(&loc, &name);
        let mut keys: Vec<&str> = c.keys().map(String::as_str).collect();
        keys.sort_unstable();
        let mut want = NAMES.to_vec();
        want.sort_unstable();
        assert_eq!(keys, want, "{name}: the [colors] names");
        for (k, v) in &c {
            assert!(is_fuzzel_colour(v), "{name}: {k}={v}");
        }
    }
}

#[test]
fn wick_paints_fuzzel_like_the_launcher() {
    let dir = tempfile::tempdir().unwrap();
    let c = render(&locations(dir.path()), "wick");
    let want = [
        ("background", "001300ff"),
        ("text", "9cff8aff"),
        ("match", "39ff14ff"),
        ("selection", "003b00ff"),
        ("selection-text", "9cff8aff"),
        ("selection-match", "39ff14ff"),
        ("border", "159b09ff"),
    ];
    for (k, v) in want {
        assert_eq!(c.get(k).map(String::as_str), Some(v), "{k}");
    }
}

#[test]
fn each_world_paints_fuzzel_from_its_own_palette() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let wick = render(&loc, "wick");
    for world in ["mire", "tidewell", "rime"] {
        let c = render(&loc, world);
        assert_ne!(c, wick, "{world}: the Wick's fuzzel colours");
    }
}
