//! fastfetch's template: every repository world renders a fastfetch config that is valid
//! JSON (after its `//` comment lines) and takes its colours from the world's palette.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};
use serde_json::Value;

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

/// The rendered fastfetch.jsonc of one world, parsed. fastfetch reads JSONC; the template
/// only has whole-line `//` comments, so dropping those leaves plain JSON.
fn fastfetch(loc: &Locations, name: &str) -> (theme::Theme, Value) {
    let t = theme::load(loc, name).unwrap();
    let out: HashMap<String, String> = theme::render(&t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    let text = out
        .get("fastfetch.jsonc")
        .unwrap_or_else(|| panic!("{name}: no fastfetch.jsonc rendered"));
    let json: String = text
        .lines()
        .filter(|l| !l.trim_start().starts_with("//"))
        .collect::<Vec<_>>()
        .join("\n");
    let v = serde_json::from_str(&json)
        .unwrap_or_else(|e| panic!("{name}: fastfetch.jsonc isn't valid JSON: {e}\n{json}"));
    (t, v)
}

fn is_hex(s: &str) -> bool {
    s.len() == 7 && s.starts_with('#') && s[1..].chars().all(|c| c.is_ascii_hexdigit())
}

#[test]
fn every_world_renders_a_fastfetch_config_in_its_own_colours() {
    let (_dir, loc) = repo_loc();
    let names = theme::names(&loc);
    assert!(names.len() > 1, "the repository's worlds weren't found");
    for name in names {
        let (t, v) = fastfetch(&loc, &name);
        let role = |r: &str| t.colors.get(r).unwrap().to_owned();
        let color = &v["display"]["color"];
        assert_eq!(color["keys"], role("primary"), "{name}: keys");
        assert_eq!(color["title"], role("primary"), "{name}: title");
        assert_eq!(color["output"], role("text"), "{name}: output");
        assert_eq!(color["separator"], role("dim"), "{name}: separator");
        let percent = &v["display"]["percent"]["color"];
        assert_eq!(percent["green"], role("primary"), "{name}: percent green");
        assert_eq!(percent["yellow"], role("warn"), "{name}: percent yellow");
        assert_eq!(percent["red"], role("danger"), "{name}: percent red");
        let logo = &v["logo"]["color"];
        for (slot, r) in [
            ("1", "primary"),
            ("2", "soft"),
            ("3", "dim"),
            ("4", "cyan"),
            ("5", "warn"),
            ("6", "text"),
        ] {
            assert_eq!(logo[slot], role(r), "{name}: logo colour {slot}");
        }
        let bar = &v["display"]["bar"]["color"];
        assert_eq!(bar["elapsed"], role("primary"), "{name}: bar elapsed");
        assert_eq!(bar["total"], role("dim"), "{name}: bar total");
        assert_eq!(bar["border"], role("dim"), "{name}: bar border");
        // every colour is a #rrggbb that fastfetch takes as an RGB colour
        for section in [&v["display"]["color"], percent, bar, logo] {
            for (k, c) in section.as_object().unwrap() {
                assert!(is_hex(c.as_str().unwrap()), "{name}: {k} = {c}");
            }
        }
        // a whole config: fastfetch shows nothing when "modules" is missing
        let modules = v["modules"].as_array().unwrap();
        assert!(modules.iter().any(|m| m == "os"), "{name}: no modules");
    }
}

#[test]
fn wick_renders_its_phosphor_green_into_fastfetch() {
    let (_dir, loc) = repo_loc();
    let (_, v) = fastfetch(&loc, "wick");
    assert_eq!(v["display"]["color"]["keys"], "#39ff14");
    assert_eq!(v["display"]["color"]["output"], "#c4f5bb");
    assert_eq!(v["display"]["color"]["separator"], "#159b09");
    assert_eq!(v["display"]["percent"]["color"]["red"], "#ff766f");
}
