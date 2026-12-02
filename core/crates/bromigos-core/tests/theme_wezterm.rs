//! WezTerm's colours: `wezterm.toml.tpl` renders, for every repository world, a WezTerm
//! colour scheme file named "bromigos". Its foreground, background, `ansi` and `brights`
//! come from the world's `[terminal]` table; the cursor and selection from the top-level
//! `primary` and `background` roles, as kitty's do. The end-to-end run (`theme set` in a
//! throwaway HOME, and the `apps` hook) is in the bromigos crate's `theme_wezterm_cli`.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations, Theme};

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

/// `#rrggbb`, as WezTerm's scheme files take it.
fn is_hex(v: &str) -> bool {
    v.len() == 7 && v.starts_with('#') && v[1..].bytes().all(|b| b.is_ascii_hexdigit())
}

fn render(loc: &Locations, t: &Theme) -> toml::Table {
    let out: HashMap<String, String> = theme::render(t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    let text = out
        .get("wezterm.toml")
        .unwrap_or_else(|| panic!("{}: no wezterm.toml rendered", t.name));
    toml::from_str(text)
        .unwrap_or_else(|e| panic!("{}: wezterm.toml isn't TOML: {e}\n{text}", t.name))
}

#[test]
fn every_repository_world_renders_a_wezterm_scheme_from_its_palette() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    for name in names {
        let t = theme::load(&loc, &name).unwrap();
        let doc = render(&loc, &t);
        assert_eq!(doc["metadata"]["name"].as_str(), Some("bromigos"), "{name}");
        let colors = doc["colors"]
            .as_table()
            .unwrap_or_else(|| panic!("{name}: no [colors]"));
        let term = &t.colors.tables["terminal"];
        let role = |r: &str| t.colors.get(r).unwrap().to_owned();
        let want = [
            ("foreground", term["foreground"].clone()),
            ("background", term["background"].clone()),
            ("cursor_bg", role("primary")),
            ("cursor_border", role("primary")),
            ("cursor_fg", role("background")),
            ("selection_bg", role("primary")),
            ("selection_fg", role("background")),
        ];
        for (key, v) in want {
            let got = colors
                .get(key)
                .and_then(|v| v.as_str())
                .unwrap_or_else(|| panic!("{name}: no colors.{key}"));
            assert!(is_hex(got), "{name}: colors.{key} = {got}");
            assert_eq!(got, v, "{name}: colors.{key}");
        }
        for (key, from) in [("ansi", 0), ("brights", 8)] {
            let list = colors[key]
                .as_array()
                .unwrap_or_else(|| panic!("{name}: colors.{key} isn't a list"));
            assert_eq!(list.len(), 8, "{name}: colors.{key}");
            for (i, v) in list.iter().enumerate() {
                let v = v.as_str().unwrap();
                assert!(is_hex(v), "{name}: colors.{key}[{i}] = {v}");
                assert_eq!(
                    v,
                    term[&format!("color{}", from + i)],
                    "{name}: colors.{key}[{i}]"
                );
            }
        }
    }
}
