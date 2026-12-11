//! niri's border and focus-ring colours: `niri.kdl.tpl` renders, for every repository
//! theme, a `layout` block whose `focus-ring` and `border` set only `active-color`,
//! `inactive-color` and `urgent-color`, each a `#rrggbb` colour of the theme's palette.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

/// The names the template sets in each block. niri's config (niri-config, `FocusRing` and
/// `Border`, documented at https://yalter.github.io/niri/Configuration:-Layout.html, read
/// 2026-12-11) takes these as colour strings; anything else there would be a width or an
/// on/off switch, which stay the user's.
const NAMES: [&str; 3] = ["active-color", "inactive-color", "urgent-color"];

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

/// The `block.name` -> colour pairs of a rendered niri.kdl, after checking its shape: a
/// single `layout { }` holding `focus-ring { }` and `border { }`, each line in them a
/// `name "value"`, and no name twice. Comments (`//`) and blank lines are skipped.
fn parse(name: &str, text: &str) -> HashMap<String, String> {
    let mut path: Vec<String> = Vec::new();
    let mut out = HashMap::new();
    let mut layouts = 0;
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with("//") {
            continue;
        }
        if line == "}" {
            assert!(path.pop().is_some(), "{name}: a stray }}");
            continue;
        }
        if let Some(block) = line.strip_suffix(" {") {
            match (path.len(), block) {
                (0, "layout") => layouts += 1,
                (1, "focus-ring" | "border") => {}
                _ => panic!("{name}: block {block:?} inside {path:?}"),
            }
            path.push(block.to_owned());
            continue;
        }
        assert_eq!(
            path.len(),
            2,
            "{name}: {line:?} outside focus-ring or border"
        );
        let (k, v) = line
            .split_once(' ')
            .unwrap_or_else(|| panic!("{name}: not name \"value\": {line:?}"));
        let v = v
            .strip_prefix('"')
            .and_then(|v| v.strip_suffix('"'))
            .unwrap_or_else(|| panic!("{name}: {k}'s value isn't a string: {v:?}"));
        assert!(
            out.insert(format!("{}.{k}", path[1]), v.to_owned())
                .is_none(),
            "{name}: {}.{k} twice",
            path[1]
        );
    }
    assert!(path.is_empty(), "{name}: unclosed {path:?}");
    assert_eq!(layouts, 1, "{name}: layout blocks");
    out
}

fn is_colour(v: &str) -> bool {
    v.len() == 7 && v.starts_with('#') && v[1..].bytes().all(|b| b.is_ascii_hexdigit())
}

fn niri(loc: &Locations, name: &str) -> HashMap<String, String> {
    let t = theme::load(loc, name).unwrap();
    let out: HashMap<String, String> = theme::render(&t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    parse(name, out.get("niri.kdl").expect("no niri.kdl rendered"))
}

#[test]
fn every_repository_theme_writes_niri_border_and_focus_ring_colours() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    let mut want: Vec<String> = ["focus-ring", "border"]
        .iter()
        .flat_map(|b| NAMES.iter().map(move |n| format!("{b}.{n}")))
        .collect();
    want.sort_unstable();
    for name in names {
        let c = niri(&loc, &name);
        let mut keys: Vec<String> = c.keys().cloned().collect();
        keys.sort_unstable();
        assert_eq!(keys, want, "{name}: the names");
        for (k, v) in &c {
            assert!(is_colour(v), "{name}: {k} {v:?}");
        }
    }
}

#[test]
fn wick_paints_niri_from_its_border_roles() {
    let dir = tempfile::tempdir().unwrap();
    let c = niri(&locations(dir.path()), "wick");
    // themes/wick/colors.toml: primary (active borders), selection (inactive borders),
    // warn (urgent)
    for block in ["focus-ring", "border"] {
        let get = |n: &str| c.get(&format!("{block}.{n}")).map(String::as_str);
        assert_eq!(get("active-color"), Some("#39ff14"), "{block}");
        assert_eq!(get("inactive-color"), Some("#003b00"), "{block}");
        assert_eq!(get("urgent-color"), Some("#d4af37"), "{block}");
    }
}

#[test]
fn each_world_paints_niri_from_its_own_palette() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    // each world's own colors.toml, read by hand: primary (active), selection (inactive),
    // warn (urgent)
    for (world, active, inactive, urgent) in [
        ("mire", "#b8e05a", "#1c2d27", "#e8a040"),
        ("tidewell", "#3fd8e8", "#12283a", "#f0b850"),
        ("rime", "#9fe3ff", "#14263a", "#ffd27a"),
    ] {
        let c = niri(&loc, world);
        for block in ["focus-ring", "border"] {
            let get = |n: &str| c.get(&format!("{block}.{n}")).map(String::as_str);
            assert_eq!(get("active-color"), Some(active), "{world} {block}");
            assert_eq!(get("inactive-color"), Some(inactive), "{world} {block}");
            assert_eq!(get("urgent-color"), Some(urgent), "{world} {block}");
        }
    }
    // and every repository theme, against its own loaded palette
    for name in theme::names(&loc) {
        let t = theme::load(&loc, &name).unwrap();
        let c = niri(&loc, &name);
        for block in ["focus-ring", "border"] {
            for (n, role) in [
                ("active-color", "primary"),
                ("inactive-color", "selection"),
                ("urgent-color", "warn"),
            ] {
                assert_eq!(
                    c.get(&format!("{block}.{n}")).map(String::as_str),
                    t.colors.get(role),
                    "{name}: {block}.{n} is not its {role}"
                );
            }
        }
    }
}

#[test]
fn the_parser_refuses_what_niri_would_not_read_as_colours() {
    let ok = "layout {\n    border {\n        active-color \"#000000\"\n    }\n}\n";
    assert_eq!(parse("t", ok)["border.active-color"], "#000000");
    for bad in [
        "border {\n}\n",
        "layout {\n    shadow {\n    }\n}\n",
        "layout {\n    border {\n        active-color #000000\n    }\n}\n",
        "layout {\n    border {\n        width \"4\"\n        width \"4\"\n    }\n}\n",
        "layout {\n    border {\n",
    ] {
        assert!(
            std::panic::catch_unwind(|| parse("t", bad)).is_err(),
            "accepted {bad:?}"
        );
    }
}
