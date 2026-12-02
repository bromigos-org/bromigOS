//! The mako notifier's colours: `mako.ini.tpl` renders a whole mako config of colour
//! options only, for every repository theme, in mako's `#rrggbb` format, with only the
//! option names and sections mako knows, from the theme's own palette.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::accessibility::{self, Settings};
use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

/// The options the template may set. Every world's rendered file, at normal and high
/// contrast, got past the real mako 1.8.0's config parsing (`mako -c <file>` stopped only at
/// "Failed to connect to user bus"); that mako refuses a name it doesn't know ("Failed to
/// parse option") and a colour without the `#` the same way. Its `mako --help` lists these
/// as `--background-color`, `--text-color`, `--border-color`, `--progress-color` and
/// `--border-size`.
const OPTIONS: [&str; 5] = [
    "background-color",
    "text-color",
    "border-color",
    "progress-color",
    "border-size",
];

/// The sections: the top (no header) and mako's urgency criteria, whose values are low,
/// normal and critical.
const SECTIONS: [&str; 4] = ["", "urgency=low", "urgency=normal", "urgency=critical"];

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

/// The `section/name` -> value pairs of a rendered mako config (the top section is ""),
/// after checking that every line is a section header, a `name=value`, a comment or blank,
/// that each section and name is one mako knows, and that no name comes twice in a section.
fn parse(name: &str, text: &str) -> HashMap<String, String> {
    let mut section = String::new();
    let mut out = HashMap::new();
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Some(s) = line.strip_prefix('[') {
            section = s.strip_suffix(']').expect("an unclosed section").to_owned();
            assert!(
                SECTIONS.contains(&section.as_str()),
                "{name}: section [{section}]"
            );
            continue;
        }
        let (k, v) = line
            .split_once('=')
            .unwrap_or_else(|| panic!("{name}: not name=value: {line:?}"));
        assert!(
            OPTIONS.contains(&k),
            "{name}: an option mako 1.8 doesn't know: {k}"
        );
        assert!(
            out.insert(format!("{section}/{k}"), v.to_owned()).is_none(),
            "{name}: [{section}] {k} twice"
        );
    }
    out
}

/// mako's colour: `#rrggbb` (or `#rrggbbaa`; the template writes no alpha).
fn is_mako_colour(v: &str) -> bool {
    v.len() == 7 && v.starts_with('#') && v[1..].bytes().all(|b| b.is_ascii_hexdigit())
}

fn mako_with(loc: &Locations, name: &str, a11y: &Settings) -> HashMap<String, String> {
    let mut t = theme::load(loc, name).unwrap();
    if a11y.high_contrast() {
        t.colors = accessibility::high_contrast(&t.colors);
    }
    let out: HashMap<String, String> =
        theme::render_with(&t, &theme::templates(loc).unwrap(), a11y)
            .unwrap()
            .into_iter()
            .collect();
    parse(name, out.get("mako.ini").expect("no mako.ini rendered"))
}

fn mako(loc: &Locations, name: &str) -> HashMap<String, String> {
    mako_with(loc, name, &Settings::default())
}

fn high() -> Settings {
    Settings {
        contrast: "high".into(),
        ..Settings::default()
    }
}

#[test]
fn every_repository_theme_writes_a_valid_mako_config() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    for name in names {
        for a11y in [Settings::default(), high()] {
            let c = mako_with(&loc, &name, &a11y);
            for k in [
                "background-color",
                "text-color",
                "border-color",
                "progress-color",
            ] {
                assert!(c.contains_key(&format!("/{k}")), "{name}: no {k}");
            }
            for (k, v) in &c {
                if k.ends_with("/border-size") {
                    assert!(v.parse::<u32>().is_ok(), "{name}: {k}={v}");
                } else {
                    assert!(is_mako_colour(v), "{name}: {k}={v}");
                }
            }
        }
    }
}

#[test]
fn wick_paints_mako_from_its_palette() {
    let dir = tempfile::tempdir().unwrap();
    let c = mako(&locations(dir.path()), "wick");
    let want = [
        ("/text-color", "#c4f5bb"),
        ("/progress-color", "#39ff14"),
        ("urgency=critical/background-color", "#1a0503"),
        ("urgency=critical/text-color", "#ffd9d6"),
    ];
    for (k, v) in want {
        assert_eq!(c.get(k).map(String::as_str), Some(v), "{k}");
    }
    assert!(
        !c.contains_key("/border-size"),
        "a border size at normal contrast"
    );
}

#[test]
fn high_contrast_gives_mako_a_heavier_border() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let normal = mako(&loc, "wick");
    let c = mako_with(&loc, "wick", &high());
    assert_eq!(c.get("/border-size").map(String::as_str), Some("2"));
    assert_ne!(c["/border-color"], normal["/border-color"]);
}

#[test]
fn each_world_paints_mako_from_its_own_palette() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let wick = mako(&loc, "wick");
    for world in ["mire", "tidewell", "rime"] {
        let c = mako(&loc, world);
        assert_ne!(c, wick, "{world}: the Wick's mako colours");
    }
}
