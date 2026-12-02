//! Asks yazi's own config loader which flavors it accepts. For every `[[case]]` in the
//! file given, and every rendered flavor given after it as `<world>=<path>`, put the
//! flavor where yazi looks for one, load the theme the way yazi does when it starts (its
//! dark preset, then the flavor theme.toml names, then theme.toml), and note "ok" or
//! "error". Prints the file again, as TOML: each case's `yazi` filled in, and a
//! `[rendered]` table with the worlds, yazi's verdict on all of them, and the SHA-256 of
//! the template they came from. record.sh runs it.

use sha2::{Digest, Sha256};

fn main() {
    let mut args = std::env::args().skip(1);
    let path = args
        .next()
        .expect("usage: yazi-probe <yazi_loader.toml> [<world>=<flavor>...]");
    let mut doc: toml::Table = toml::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();

    let cfg = std::env::temp_dir().join(format!("yazi-probe-{}", std::process::id()));
    let flavor = cfg.join("flavors/bromigos.yazi");
    std::fs::create_dir_all(&flavor).unwrap();
    std::fs::write(cfg.join("theme.toml"), "[flavor]\ndark = \"bromigos\"\n").unwrap();
    // yazi-fs's Xdg::config_dir reads YAZI_CONFIG_HOME first; nothing else runs yet
    unsafe { std::env::set_var("YAZI_CONFIG_HOME", &cfg) };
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

    let (mut worlds, mut all) = (Vec::new(), "ok");
    for arg in args {
        let (world, file) = arg.split_once('=').expect("<world>=<flavor>");
        if load(world, &std::fs::read_to_string(file).unwrap()) != "ok" {
            all = "error";
        }
        worlds.push(toml::Value::from(world));
    }
    if !worlds.is_empty() {
        let manifest = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let tpl = std::fs::read(manifest.join("../../theme/templates/yazi.toml.tpl")).unwrap();
        let mut r = toml::Table::new();
        let sha: String = Sha256::digest(&tpl)
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect();
        r.insert("template_sha256".into(), sha.into());
        r.insert("worlds".into(), worlds.into());
        r.insert("yazi".into(), all.into());
        doc.insert("rendered".into(), r.into());
    }
    let _ = std::fs::remove_dir_all(&cfg);
    print!("{}", toml::to_string(&doc).unwrap());
}
