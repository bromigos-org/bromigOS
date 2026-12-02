//! The foot terminal's colours: `foot.ini.tpl` renders a `[cursor]` and a `[colors]`
//! section for every repository theme, in foot's `rrggbb` format and with only the names
//! foot knows, and its palette is the one the Ghostty theme gets.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

/// The `[colors]` names the template sets, besides `regular0`-`7` and `bright0`-`7`. Every
/// world's rendered file passed the real foot 1.16.2's `foot --check-config --config
/// <file>`; that foot refuses an unknown name ("not valid option") and a colour with a
/// `#` ("not a valid color value").
const NAMES: [&str; 4] = [
    "foreground",
    "background",
    "selection-foreground",
    "selection-background",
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

/// The `section.name` -> value pairs of a rendered foot.ini, after checking that every
/// line is a section, a `name=value`, a comment or blank, and that no key comes twice.
fn parse(name: &str, text: &str) -> HashMap<String, String> {
    let mut section: Option<String> = None;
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
        let s = section
            .as_deref()
            .unwrap_or_else(|| panic!("{name}: {line:?} outside a section"));
        let (k, v) = line
            .split_once('=')
            .unwrap_or_else(|| panic!("{name}: not key=value: {line:?}"));
        assert!(
            out.insert(format!("{s}.{k}"), v.to_owned()).is_none(),
            "{name}: {s}.{k} twice"
        );
    }
    out
}

/// foot's colour: six hex digits, rrggbb, no `#`.
fn is_foot_colour(v: &str) -> bool {
    v.len() == 6 && v.bytes().all(|b| b.is_ascii_hexdigit())
}

fn rendered(loc: &Locations, name: &str) -> HashMap<String, String> {
    let t = theme::load(loc, name).unwrap();
    theme::render(&t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect()
}

fn foot(loc: &Locations, name: &str) -> HashMap<String, String> {
    let out = rendered(loc, name);
    parse(name, out.get("foot.ini").expect("no foot.ini rendered"))
}

/// The keys every foot.ini must have, and no others.
fn want_keys() -> Vec<String> {
    let mut want: Vec<String> = NAMES.iter().map(|n| format!("colors.{n}")).collect();
    for i in 0..8 {
        want.push(format!("colors.regular{i}"));
        want.push(format!("colors.bright{i}"));
    }
    want.push("cursor.color".to_owned());
    want.sort_unstable();
    want
}

#[test]
fn every_repository_theme_writes_a_valid_foot_theme() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    for name in names {
        let c = foot(&loc, &name);
        let mut keys: Vec<String> = c.keys().cloned().collect();
        keys.sort_unstable();
        assert_eq!(keys, want_keys(), "{name}: the names");
        for (k, v) in &c {
            if k == "cursor.color" {
                // foot's cursor colour is two colours: the text under it, then the cursor
                let parts: Vec<&str> = v.split(' ').collect();
                assert_eq!(parts.len(), 2, "{name}: {k}={v}");
                assert!(parts.iter().all(|p| is_foot_colour(p)), "{name}: {k}={v}");
            } else {
                assert!(is_foot_colour(v), "{name}: {k}={v}");
            }
        }
    }
}

#[test]
fn foot_has_the_same_palette_as_ghostty() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    for name in theme::names(&loc) {
        let out = rendered(&loc, &name);
        let f = parse(&name, &out["foot.ini"]);
        let mut ghostty = HashMap::new();
        for line in out["ghostty.theme"].lines() {
            if let Some((k, v)) = line.split_once(" = ") {
                ghostty.insert(k.to_owned(), v.trim_start_matches('#').to_owned());
            }
        }
        assert_eq!(f["colors.foreground"], ghostty["foreground"], "{name}");
        assert_eq!(f["colors.background"], ghostty["background"], "{name}");
        for i in 0..16 {
            let line = out["ghostty.theme"]
                .lines()
                .find(|l| l.starts_with(&format!("palette = {i}=")))
                .unwrap_or_else(|| panic!("{name}: no palette {i} in ghostty.theme"));
            let want = line.rsplit('=').next().unwrap().trim_start_matches('#');
            let key = if i < 8 {
                format!("colors.regular{i}")
            } else {
                format!("colors.bright{}", i - 8)
            };
            assert_eq!(f[&key], want, "{name}: {key}");
        }
    }
}

#[test]
fn wick_paints_foot_from_its_terminal_table() {
    let dir = tempfile::tempdir().unwrap();
    let c = foot(&locations(dir.path()), "wick");
    let want = [
        ("cursor.color", "000500 39ff14"),
        ("colors.foreground", "c4f5bb"),
        ("colors.background", "000500"),
        ("colors.selection-foreground", "000500"),
        ("colors.selection-background", "39ff14"),
        ("colors.regular1", "ff766f"),
        ("colors.regular2", "39ff14"),
        ("colors.bright0", "4e6b4e"),
        ("colors.bright7", "e6f5e6"),
    ];
    for (k, v) in want {
        assert_eq!(c.get(k).map(String::as_str), Some(v), "{k}");
    }
}

#[test]
fn each_world_paints_foot_from_its_own_palette() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let wick = foot(&loc, "wick");
    for world in ["mire", "tidewell", "rime"] {
        let c = foot(&loc, world);
        assert_ne!(c, wick, "{world}: the Wick's foot colours");
    }
}
