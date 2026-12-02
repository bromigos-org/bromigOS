//! starship's template: every repository world renders a starship config that is valid
//! TOML, picks the `bromigos` palette, fills that palette from the world's colours, and
//! styles its modules with those colours only.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};
use toml::{Table, Value};

/// Locations with the repository as the share dir (as with BROMIGOS_SHARE_DIR=<checkout>).
fn repo_loc() -> (tempfile::TempDir, Locations) {
    let dir = tempfile::tempdir().unwrap();
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let m: HashMap<&str, PathBuf> = [
        ("HOME", dir.path().join("home")),
        ("XDG_RUNTIME_DIR", dir.path().join("run")),
        ("BROMIGOS_SHARE_DIR", repo),
    ]
    .into_iter()
    .collect();
    let loc = Locations::new(&Paths::from_lookup(|k| m.get(k).cloned()));
    (dir, loc)
}

/// The rendered starship.toml of one world, parsed.
fn starship(loc: &Locations, name: &str) -> (theme::Theme, Table) {
    let t = theme::load(loc, name).unwrap();
    let out: HashMap<String, String> = theme::render(&t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    let text = out
        .get("starship.toml")
        .unwrap_or_else(|| panic!("{name}: no starship.toml rendered"));
    let v = text
        .parse::<Table>()
        .unwrap_or_else(|e| panic!("{name}: starship.toml isn't valid TOML: {e}\n{text}"));
    (t, v)
}

fn is_hex(s: &str) -> bool {
    s.len() == 7 && s.starts_with('#') && s[1..].chars().all(|c| c.is_ascii_hexdigit())
}

/// The words a starship style string may hold besides a colour (starship 1.27.0,
/// src/config.rs:357-388, parse_style_string). Any other word is looked up as a colour.
const STYLE_WORDS: &[&str] = &[
    "bold",
    "italic",
    "underline",
    "dimmed",
    "inverted",
    "blink",
    "hidden",
    "strikethrough",
    "prev_fg",
    "prev_bg",
    "none",
];

/// Every colour a style names, from a plain style ("bold primary") or a format string's
/// `[text](style)` groups.
fn style_colours(s: &str) -> Vec<String> {
    let styles: Vec<&str> = if s.contains("](") {
        s.split("](")
            .skip(1)
            .map(|rest| rest.split(')').next().unwrap())
            .collect()
    } else {
        vec![s]
    };
    styles
        .iter()
        .flat_map(|st| st.split_whitespace())
        .filter(|w| !STYLE_WORDS.contains(w))
        .map(|w| {
            w.trim_start_matches("fg:")
                .trim_start_matches("bg:")
                .to_owned()
        })
        .collect()
}

#[test]
fn every_world_renders_a_starship_config_in_its_own_colours() {
    let (_dir, loc) = repo_loc();
    let names = theme::names(&loc);
    assert!(names.len() > 1, "the repository's worlds weren't found");
    for name in names {
        let (t, v) = starship(&loc, &name);
        let role = |r: &str| Value::String(t.colors.get(r).unwrap().to_owned());
        assert_eq!(v["palette"].as_str(), Some("bromigos"), "{name}: palette");
        let palette = v["palettes"]["bromigos"].as_table().unwrap();
        for (slot, r) in [
            ("primary", "primary"),
            ("soft", "soft"),
            ("dim", "dim"),
            ("text", "text"),
            ("muted", "muted"),
            ("warn", "warn"),
            ("danger", "danger"),
            ("accent", "cyan"),
        ] {
            assert_eq!(palette.get(slot), Some(&role(r)), "{name}: palette {slot}");
        }
        for (k, c) in palette {
            assert!(is_hex(c.as_str().unwrap()), "{name}: palette {k} = {c}");
        }
        // every style in every module names a colour of the palette, so nothing is left
        // in starship's own colours and no name is one starship can't resolve
        let mut styles = 0;
        for (module, section) in &v {
            let Some(section) = section.as_table() else {
                continue;
            };
            if module == "palettes" {
                continue;
            }
            for (key, val) in section {
                if !(key.contains("style") || key.ends_with("_symbol")) {
                    continue;
                }
                let s = val.as_str().unwrap();
                let colours = style_colours(s);
                assert!(!colours.is_empty(), "{name}: {module}.{key} = {s:?}");
                for c in colours {
                    assert!(
                        palette.contains_key(&c),
                        "{name}: {module}.{key} names {c:?}, not in the palette"
                    );
                }
                styles += 1;
            }
        }
        assert!(styles > 10, "{name}: only {styles} styles");
        assert_eq!(
            v["character"]["success_symbol"].as_str(),
            Some("[❯](bold primary)")
        );
        assert_eq!(
            v["character"]["error_symbol"].as_str(),
            Some("[❯](bold danger)")
        );
        assert_eq!(v["directory"]["style"].as_str(), Some("bold primary"));
    }
}

#[test]
fn wick_renders_its_phosphor_green_into_starship() {
    let (_dir, loc) = repo_loc();
    let (_, v) = starship(&loc, "wick");
    let palette = &v["palettes"]["bromigos"];
    assert_eq!(palette["primary"].as_str(), Some("#39ff14"));
    assert_eq!(palette["dim"].as_str(), Some("#159b09"));
    assert_eq!(palette["danger"].as_str(), Some("#ff766f"));
    assert_eq!(palette["accent"].as_str(), Some("#3fe0c5"));
}
