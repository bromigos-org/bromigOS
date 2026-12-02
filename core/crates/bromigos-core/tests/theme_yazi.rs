//! yazi's colours: `yazi.toml.tpl` renders, for every repository world, a yazi flavor
//! (`flavor.toml`) from the world's palette, and every key in it is one yazi reads.
//!
//! What yazi accepts is checked by `check` below, a validator written from yazi-config
//! 26.5.6's theme types: `src/theme/theme.rs` (the sections and their keys), `src/style.rs`
//! (a style's keys), `src/theme/filetype_rule.rs`, `src/selector.rs` and `src/theme/is.rs`
//! (a filetype rule), and `src/theme/custom_section.rs` (a section yazi doesn't know). The
//! validator is checked in turn against yazi's own loader: `yazi_loader.toml` holds cases
//! and the verdict yazi-config 26.5.6 gave on each, and in `[rendered.<world>]` its verdict
//! on every world's flavor, with the SHA-256 of that flavor's bytes.
//! `tools/yazi-probe/record.sh` records it. A changed template, palette or renderer, or a
//! world added or removed, needs a new recording. Where
//! the validator doesn't model a part of yazi's theme (`[icon]`, `[flavor]`, the symbol
//! keys), it refuses it: it may be stricter than yazi, never more lenient.
//!
//! The end-to-end run (`theme set` in a throwaway HOME, and the `apps` hook) is in the
//! bromigos crate's `theme_yazi_cli`.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use bromigos_core::paths::Paths;
use bromigos_core::theme::{self, Locations, Theme};
use toml::Value;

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

/// The style keys of each section yazi 26.5.6 reads (theme.rs). Every other key of these
/// sections is a symbol, a separator or a number, which the template leaves to yazi.
const SECTIONS: &[(&str, &str)] = &[
    ("app", "overall"),
    (
        "mgr",
        "cwd find_keyword find_position symlink_target marker_copied marker_cut \
        marker_marked marker_selected count_copied count_cut count_selected border_style",
    ),
    ("tabs", "active inactive"),
    (
        "mode",
        "normal_main normal_alt select_main select_alt unset_main unset_alt",
    ),
    ("indicator", "parent current preview"),
    (
        "status",
        "overall perm_sep perm_type perm_read perm_write perm_exec progress_label \
        progress_normal progress_error",
    ),
    ("which", "mask cand rest desc separator_style"),
    ("confirm", "border title body list btn_yes btn_no"),
    ("spot", "border title tbl_col tbl_cell"),
    ("notify", "title_info title_warn title_error"),
    ("pick", "border active inactive"),
    ("input", "border title value selected"),
    ("cmp", "border active inactive"),
    ("tasks", "border title hovered"),
    ("help", "on run desc hovered footer"),
];

/// Every key of those sections that isn't a style (theme.rs), refused here because the
/// validator doesn't model their types.
const NOT_STYLES: &str = "marker_symbol border_symbol syntect_theme sep_inner sep_outer \
    padding sep_left sep_right cols separator btn_labels icon_info icon_warn icon_error \
    icon_file icon_folder icon_command";

const MODIFIERS: &str = "bold dim italic underline blink blink_rapid reversed hidden crossed";

/// The names ratatui's `Color` takes, in the spelling yazi's presets use. ratatui takes
/// more spellings; refusing them only makes this stricter.
const COLOUR_NAMES: &str = "reset black red green yellow blue magenta cyan gray darkgray \
    lightred lightgreen lightyellow lightblue lightmagenta lightcyan white";

/// `filetype_rule.rs`'s `is`, in its kebab-case spelling (is.rs).
const IS: &str = "none hidden link orphan dummy block char fifo sock exec sticky";

/// Whether `word` is one of the space-separated words of `list`.
fn has(list: &str, word: &str) -> bool {
    list.split_whitespace().any(|w| w == word)
}

/// What the validator says of a flavor.toml.
#[derive(Debug, Default)]
struct Verdict {
    /// Why yazi would stop on it; empty when yazi loads it.
    errors: Vec<String>,
    /// Keys yazi loads but never reads: a typo, or an old name (`[manager]`).
    ignored: Vec<String>,
}

fn colour(v: &Value) -> Result<(), String> {
    let s = v.as_str().ok_or("a colour must be a string")?;
    let hex = s.len() == 7 && s.starts_with('#') && s[1..].bytes().all(|b| b.is_ascii_hexdigit());
    if hex || has(COLOUR_NAMES, s) {
        Ok(())
    } else {
        Err(format!("{s:?} isn't a colour"))
    }
}

/// A `Style` (style.rs): a table of `fg`, `bg` and boolean modifiers. Unknown keys are
/// ignored by serde, as yazi does; they go in `ignored`.
fn style(at: &str, v: &Value, out: &mut Verdict) {
    style_keys(at, v, &[], out)
}

fn style_keys(at: &str, v: &Value, also: &[&str], out: &mut Verdict) {
    let Some(t) = v.as_table() else {
        out.errors.push(format!("{at}: a style must be a table"));
        return;
    };
    for (k, v) in t {
        let r = match k.as_str() {
            "fg" | "bg" => colour(v),
            m if has(MODIFIERS, m) => v.as_bool().map(|_| ()).ok_or("not a boolean".into()),
            k if also.contains(&k) => Ok(()),
            _ => {
                out.ignored.push(format!("{at}.{k}"));
                Ok(())
            }
        };
        if let Err(e) = r {
            out.errors.push(format!("{at}.{k}: {e}"));
        }
    }
}

/// A glob yazi's `Pattern` can compile: refused when a `[` or `{` isn't closed.
fn pattern(v: &Value) -> Result<(), String> {
    let s = v.as_str().ok_or("a pattern must be a string")?;
    let (mut sq, mut br) = (0i32, 0i32);
    for c in s.chars() {
        match c {
            '[' => sq += 1,
            ']' if sq > 0 => sq -= 1,
            '{' => br += 1,
            '}' if br > 0 => br -= 1,
            _ => {}
        }
    }
    if s.is_empty() || sq != 0 || br != 0 {
        Err(format!("{s:?} isn't a pattern yazi compiles"))
    } else {
        Ok(())
    }
}

/// `[filetype] rules`: an array of rules, each a selector (`url` or `mime`, at least
/// one), an optional `is`, and a style.
fn filetype(t: &toml::Table, out: &mut Verdict) {
    for (k, v) in t {
        if k != "rules" {
            out.ignored.push(format!("filetype.{k}"));
            continue;
        }
        let Some(rules) = v.as_array() else {
            out.errors.push("filetype.rules must be an array".into());
            continue;
        };
        for (i, rule) in rules.iter().enumerate() {
            let at = format!("filetype.rules[{i}]");
            let Some(r) = rule.as_table() else {
                out.errors.push(format!("{at}: a rule must be a table"));
                continue;
            };
            if !r.contains_key("url") && !r.contains_key("mime") {
                out.errors.push(format!("{at}: needs url or mime"));
            }
            for k in ["url", "mime"] {
                if let Some(Err(e)) = r.get(k).map(pattern) {
                    out.errors.push(format!("{at}.{k}: {e}"));
                }
            }
            if let Some(is) = r.get("is")
                && !is.as_str().is_some_and(|s| has(IS, s))
            {
                out.errors
                    .push(format!("{at}.is: {is} isn't one yazi knows"));
            }
            style_keys(&at, rule, &["url", "mime", "is"], out);
        }
    }
}

/// A section yazi doesn't know (custom_section.rs): a table of styles or strings, kept for
/// plugins; a scalar or an array, skipped. Either way yazi itself never reads it.
fn custom(name: &str, v: &Value, out: &mut Verdict) {
    out.ignored.push(name.to_owned());
    for (k, v) in v.as_table().into_iter().flatten() {
        if !v.is_str() {
            let mut inner = Verdict::default();
            style(&format!("{name}.{k}"), v, &mut inner);
            out.errors.extend(inner.errors);
        }
    }
}

fn check(text: &str) -> Verdict {
    let mut out = Verdict::default();
    let doc: toml::Table = match toml::from_str(text) {
        Ok(d) => d,
        Err(e) => {
            out.errors.push(format!("not TOML: {e}"));
            return out;
        }
    };
    for (name, v) in &doc {
        if let Some((_, keys)) = SECTIONS.iter().find(|(s, _)| s == name) {
            let Some(t) = v.as_table() else {
                out.errors.push(format!("[{name}] must be a table"));
                continue;
            };
            for (k, v) in t {
                let at = format!("{name}.{k}");
                if has(keys, k) {
                    style(&at, v, &mut out);
                } else if has(NOT_STYLES, k) {
                    out.errors.push(format!("{at}: not modelled here"));
                } else {
                    out.ignored.push(at);
                }
            }
        } else if name == "filetype" {
            match v.as_table() {
                Some(t) => filetype(t, &mut out),
                None => out.errors.push("[filetype] must be a table".into()),
            }
        } else if name == "flavor" || name == "icon" {
            out.errors.push(format!("[{name}]: not modelled here"));
        } else {
            custom(name, v, &mut out);
        }
    }
    out
}

fn recording() -> toml::Table {
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/yazi_loader.toml");
    toml::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
}

fn loader_cases() -> Vec<(String, String, bool)> {
    recording()["case"]
        .as_array()
        .unwrap()
        .iter()
        .map(|c| {
            let ok = match c["yazi"].as_str() {
                Some("ok") => true,
                Some("error") => false,
                v => panic!("{}: yazi = {v:?}", c["name"]),
            };
            let s = |k: &str| c[k].as_str().unwrap().to_owned();
            (s("name"), s("input"), ok)
        })
        .collect()
}

#[test]
fn the_validator_agrees_with_yazis_loader_on_every_recorded_case() {
    let cases = loader_cases();
    assert!(cases.iter().any(|c| c.2) && cases.iter().any(|c| !c.2));
    for (name, input, yazi_ok) in cases {
        let v = check(&input);
        assert_eq!(
            v.errors.is_empty(),
            yazi_ok,
            "{name}: yazi ok = {yazi_ok}, {v:?}"
        );
    }
}

fn render(loc: &Locations, t: &Theme) -> String {
    let out: HashMap<String, String> = theme::render(t, &theme::templates(loc).unwrap())
        .unwrap()
        .into_iter()
        .collect();
    out.get("yazi.toml")
        .unwrap_or_else(|| panic!("{}: no yazi.toml rendered", t.name))
        .clone()
}

#[test]
fn yazi_loaded_every_world_exactly_as_it_renders_now() {
    use sha2::{Digest, Sha256};
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let rec = recording();
    let rendered = rec["rendered"].as_table().unwrap();
    let msg = "run tools/yazi-probe/record.sh";
    let mut recorded: Vec<&String> = rendered.keys().collect();
    let mut names = theme::names(&loc);
    recorded.sort();
    names.sort();
    assert_eq!(recorded, names.iter().collect::<Vec<_>>(), "{msg}");
    for name in names {
        let text = render(&loc, &theme::load(&loc, &name).unwrap());
        let sha: String = Sha256::digest(text.as_bytes())
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect();
        let r = &rendered[&name];
        assert_eq!(r["sha256"].as_str(), Some(sha.as_str()), "{name}: {msg}");
        assert_eq!(r["yazi"].as_str(), Some("ok"), "{name}: yazi refused it");
    }
}

#[test]
fn every_repository_world_renders_a_yazi_flavor_from_its_palette() {
    let dir = tempfile::tempdir().unwrap();
    let loc = locations(dir.path());
    let names = theme::names(&loc);
    assert!(
        names.len() > 1,
        "expected the repository's worlds, got {names:?}"
    );
    for name in names {
        let t = theme::load(&loc, &name).unwrap();
        let text = render(&loc, &t);
        let v = check(&text);
        assert!(
            v.errors.is_empty(),
            "{name}: yazi would refuse it: {:?}",
            v.errors
        );
        assert!(
            v.ignored.is_empty(),
            "{name}: keys yazi never reads: {:?}",
            v.ignored
        );

        let doc: toml::Table = toml::from_str(&text).unwrap();
        let role = |r: &str| t.colors.get(r).unwrap().to_owned();
        for (s, k, c, r) in [
            ("mode", "normal_main", "bg", "primary"),
            ("mode", "normal_main", "fg", "background"),
            ("mgr", "border_style", "fg", "dim"),
            ("mgr", "cwd", "fg", "cyan"),
            ("indicator", "current", "bg", "selection"),
            ("status", "overall", "bg", "panel"),
            ("notify", "title_error", "fg", "danger"),
        ] {
            let got = doc[s][k][c].as_str();
            assert_eq!(got, Some(role(r).as_str()), "{name}: {s}.{k}.{c}");
        }
        // the last rule, yazi's fallback for folders, takes the terminal's blue
        let rules = doc["filetype"]["rules"].as_array().unwrap();
        let last = rules.last().unwrap();
        assert_eq!(last["url"].as_str(), Some("*/"), "{name}");
        let blue = t.colors.tables["terminal"]["color4"].as_str();
        assert_eq!(last["fg"].as_str(), Some(blue), "{name}");
    }
}
