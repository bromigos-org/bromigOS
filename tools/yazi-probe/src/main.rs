//! Asks yazi's own config loader which flavors it accepts. For every `[[case]]` in the
//! file given, and every rendered flavor given after it as `<world>=<path>`, put the
//! flavor where yazi looks for one, load the theme the way yazi does when it starts (its
//! dark preset, then the flavor theme.toml names, then theme.toml), and note "ok" or
//! "error". Prints the file again, as TOML: each case's `yazi` filled in, and in
//! `[rendered.<world>]` the SHA-256 of that world's flavor and yazi's verdict on it.
//! record.sh runs it.

use sha2::{Digest, Sha256};

fn main() {
    let mut args = std::env::args().skip(1);
    let path = args
        .next()
        .expect("usage: yazi-probe <yazi_loader.toml> [<world>=<flavor>...]");
    let mut doc: toml::Table = toml::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();

    // a new folder only this user can open (mkdtemp), removed when `tmp` drops
    let tmp = tempfile::Builder::new()
        .prefix("yazi-probe-")
        .tempdir()
        .unwrap();
    let cfg = tmp.path();
    let flavor = cfg.join("flavors/bromigos.yazi");
    std::fs::create_dir_all(&flavor).unwrap();
    std::fs::write(cfg.join("theme.toml"), "[flavor]\ndark = \"bromigos\"\n").unwrap();
    // yazi-fs's Xdg::config_dir reads YAZI_CONFIG_HOME first; nothing else runs yet
    unsafe { std::env::set_var("YAZI_CONFIG_HOME", cfg) };
    let load = |name: &str, text: &str| {
        std::fs::write(flavor.join("flavor.toml"), text).unwrap();
        match yazi_config::build_flavor(false, true) {
            Ok(_) => "ok",
            Err(e) => {
                eprintln!("{name}: {}", e.to_string().lines().next().unwrap_or(""));
                "error"
            }
        }
    };

    for case in doc["case"].as_array_mut().unwrap() {
        let case = case.as_table_mut().unwrap();
        let verdict = load(
            case["name"].as_str().unwrap(),
            case["input"].as_str().unwrap(),
        );
        case.insert("yazi".into(), verdict.into());
    }

    let mut rendered = toml::Table::new();
    for arg in args {
        let (world, file) = arg.split_once('=').expect("<world>=<flavor>");
        let text = std::fs::read_to_string(file).unwrap();
        let sha: String = Sha256::digest(text.as_bytes())
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect();
        let mut r = toml::Table::new();
        r.insert("sha256".into(), sha.into());
        r.insert("yazi".into(), load(world, &text).into());
        rendered.insert(world.into(), r.into());
    }
    if !rendered.is_empty() {
        doc.insert("rendered".into(), rendered.into());
    }
    print!("{}", toml::to_string(&doc).unwrap());
}
