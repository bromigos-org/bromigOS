//! The starship prompt's colours: `starship.toml.tpl` renders, for every repository theme,
//! a TOML config whose palette `bromigos` holds the theme's colours and whose styles name
//! only that palette's colours. The Wick's palette has the Wick's values.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations};

/// The words a starship style string may hold besides colours: starship 1.27.0's
/// `src/config.rs`, `parse_style_string` (lines 357-400). It lowercases each word before
/// it looks a colour up in the palette, so a palette name must be lowercase to be found.
const STYLE_WORDS: [&str; 11] = [
    "underline",
    "bold",
    "italic",
    "dimmed",
    "inverted",
    "blink",
    "hidden",
    "strikethrough",
    "prev_fg",
    "prev_bg",
    "none",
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

/// The theme and its rendered starship.toml, parsed.
fn render(loc: &Locations, name: &str) -> (theme::Theme, toml::Table) {
    let t = theme::load(loc, name).unwrap();
    let out: HashMap<String, String> = theme::render(&t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    let text = out.get("starship.toml").expect("no starship.toml rendered");
    let doc: toml::Table = text
        .parse()
        .unwrap_or_else(|e| panic!("{name}: starship.toml isn't TOML: {e}\n{text}"));
    (t, doc)
}

fn is_hex_colour(v: &str) -> bool {
    v.strip_prefix('#').is_some_and(|h| {
        h.len() == 6
            && h.bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    })
}

/// Every style string in a module table: the `style*` keys, and the `(...)` part of
/// format strings such as `[❯](bold primary)`.
fn styles(doc: &toml::Table) -> Vec<(String, String)> {
    let mut found = Vec::new();
    for (module, value) in doc {
        let Some(table) = value.as_table() else {
            continue;
        };
        if module == "palettes" {
            continue;
        }
        for (key, v) in table {
            let Some(s) = v.as_str() else { continue };
            if key.contains("style") {
                found.push((format!("{module}.{key}"), s.to_owned()));
            } else {
                let mut rest = s;
                while let Some(i) = rest.find("](") {
                    let after = &rest[i + 2..];
                    let end = after.find(')').expect("an unclosed style");
                    found.push((format!("{module}.{key}"), after[..end].to_owned()));
                    rest = &after[end..];
                }
            }
        }
    }
    found
}

#[test]
fn every_repository_theme_renders_a_starship_palette() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    for name in names {
        let (t, doc) = render(&loc, &name);
        assert_eq!(
            doc.get("palette").and_then(|v| v.as_str()),
            Some("bromigos"),
            "{name}: palette"
        );
        let palette = doc["palettes"]["bromigos"]
            .as_table()
            .unwrap_or_else(|| panic!("{name}: no [palettes.bromigos]"));
        assert_eq!(palette.len(), t.colors.palette.len(), "{name}: palette size");
        for (colour, value) in &t.colors.palette {
            let got = palette.get(colour).and_then(|v| v.as_str());
            assert_eq!(got, Some(value.as_str()), "{name}: {colour}");
            assert!(is_hex_colour(value), "{name}: {colour} = {value}");
            assert_eq!(colour, &colour.to_lowercase(), "{name}: starship can't reach {colour}");
        }
        let found = styles(&doc);
        assert!(found.len() > 5, "{name}: too few styles: {found:?}");
        for (at, style) in found {
            for word in style.split_whitespace() {
                let colour = word
                    .strip_prefix("fg:")
                    .or_else(|| word.strip_prefix("bg:"))
                    .unwrap_or(word);
                assert_eq!(
                    colour,
                    colour.to_lowercase(),
                    "{name}: {at}: starship lowercases {colour}"
                );
                assert!(
                    STYLE_WORDS.contains(&colour) || palette.contains_key(colour),
                    "{name}: {at} = {style:?}: {colour} is in neither the palette nor starship's words"
                );
            }
        }
    }
}

#[test]
fn wick_paints_the_prompt_in_phosphor() {
    let dir = tempfile::tempdir().unwrap();
    let (_, doc) = render(&locations(dir.path()), "wick");
    let palette = doc["palettes"]["bromigos"].as_table().unwrap();
    for (k, v) in [
        ("background", "#000500"),
        ("primary", "#39ff14"),
        ("danger", "#ff766f"),
        ("warn", "#d4af37"),
        ("cyan", "#3fe0c5"),
    ] {
        assert_eq!(palette.get(k).and_then(|x| x.as_str()), Some(v), "{k}");
    }
    assert_eq!(
        doc["character"]["success_symbol"].as_str(),
        Some("[❯](bold primary)")
    );
    assert_eq!(doc["directory"]["style"].as_str(), Some("bold primary"));
}
