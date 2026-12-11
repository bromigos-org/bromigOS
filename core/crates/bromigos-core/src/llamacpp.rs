//! llama.cpp as this machine's model server (BROMI-176; docs/llama-cpp.md).
//!
//! Arch's `llama-cpp` ships `llama-server` and a sandboxed user unit
//! (`llama-server.service`, 127.0.0.1:8080). With no model named, llama-server runs as a
//! router: the GGUF models in its cache, each loaded and unloaded on request with no
//! restart, which `bromigos lab models load|unload` drives (the lab's `llamacpp`
//! adapter). The GPU is a plugin of ggml's: `ggml-vulkan` (AMD, Intel), `ggml-cuda`
//! (NVIDIA), none for the CPU alone.
//!
//! `bromigos setup vector` picks it where it fits better than Ollama: no GPU, AMD or Intel
//! graphics (through Vulkan), or one NVIDIA card. Several NVIDIA cards keep Ollama, which
//! spreads one model over them.

use std::fs;
use std::path::PathBuf;

use crate::hw::{Detection, Stack};
use crate::install::Runner;
use crate::paths::Paths;

/// VECTOR's base URL for the local llama-server (the packaged unit's address).
pub const URL: &str = "http://localhost:8080/v1";
/// Where `bromigos lab models` reaches it (a homelab.toml source).
pub const ENDPOINT: &str = "http://127.0.0.1:8080";
pub const SOURCE_NAME: &str = "this-computer";
pub const UNIT: &str = "llama-server.service";
pub const SERVER: &str = "/usr/bin/llama-server";

/// What setup recommends for VECTOR's brain on this machine.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Fit {
    /// "llamacpp" or "ollama".
    pub backend: &'static str,
    /// ggml's GPU plugin to install with llama.cpp: ggml-vulkan, ggml-cuda, or none (CPU).
    pub ggml: Option<&'static str>,
    /// Why, in a few words, for the setup page.
    pub why: String,
}

impl Fit {
    /// The packages to install for it.
    pub fn packages(&self) -> Vec<&'static str> {
        match self.backend {
            "llamacpp" => std::iter::once("llama-cpp").chain(self.ggml).collect(),
            _ => vec!["ollama"],
        }
    }
}

/// The GPUs a model could run on: NVIDIA's own driver stack, amdgpu, Intel Gen8+; not one
/// held for a virtual machine (VFIO), not a VM's display or a server's BMC.
fn compute_gpus(d: &Detection) -> (usize, usize) {
    let held = |g: &crate::hw::Gpu| {
        g.driver.as_deref().is_some_and(crate::hw::is_vfio)
            || g.driver_override.as_deref().is_some_and(crate::hw::is_vfio)
    };
    let usable: Vec<_> = d.gpus.iter().filter(|g| !held(g)).collect();
    let nvidia = usable
        .iter()
        .filter(|g| g.stack == Stack::NvidiaOpen)
        .count();
    let mesa = usable
        .iter()
        .filter(|g| matches!(g.stack, Stack::Amdgpu | Stack::Intel))
        .count();
    (nvidia, mesa)
}

/// Where llama.cpp fits: one NVIDIA card (CUDA), AMD or Intel graphics (Vulkan), or no GPU
/// it can use (the CPU). Several NVIDIA cards: Ollama.
pub fn recommend(d: &Detection) -> Fit {
    let (nvidia, mesa) = compute_gpus(d);
    match (nvidia, mesa) {
        (n, _) if n >= 2 => Fit {
            backend: "ollama",
            ggml: None,
            why: format!("{n} NVIDIA cards: Ollama spreads a model over them"),
        },
        (1, _) => Fit {
            backend: "llamacpp",
            ggml: Some("ggml-cuda"),
            why: "one NVIDIA card: llama.cpp with CUDA".into(),
        },
        (0, m) if m > 0 => Fit {
            backend: "llamacpp",
            ggml: Some("ggml-vulkan"),
            why: "AMD or Intel graphics: llama.cpp through Vulkan".into(),
        },
        _ => Fit {
            backend: "llamacpp",
            ggml: None,
            why: "no GPU it can use: llama.cpp on the CPU".into(),
        },
    }
}

pub fn homelab_toml(paths: &Paths) -> PathBuf {
    paths.user_config_dir().join("homelab.toml")
}

/// homelab.toml with this computer's llama-server as a `llamacpp` source, so `bromigos lab
/// models` lists, loads and unloads its models. Kept as is when a source already points
/// there; the rest of the file (and its comments) is untouched.
pub fn homelab_with_source(existing: &str) -> Result<String, String> {
    let mut doc: toml_edit::DocumentMut =
        existing.parse().map_err(|e| format!("homelab.toml: {e}"))?;
    let local = |e: &str| {
        let e = e.trim_end_matches('/');
        e == ENDPOINT || e == "http://localhost:8080"
    };
    if let Some(sources) = doc.get("source").and_then(|s| s.as_array_of_tables()) {
        let taken = sources.iter().any(|t| {
            t.get("endpoint")
                .and_then(|e| e.as_str())
                .is_some_and(local)
                || t.get("name").and_then(|n| n.as_str()) == Some(SOURCE_NAME)
        });
        if taken {
            return Ok(doc.to_string());
        }
    } else if doc.contains_key("source") {
        return Err("homelab.toml: `source` isn't a list of [[source]] tables".into());
    }
    let mut t = toml_edit::Table::new();
    t["name"] = toml_edit::value(SOURCE_NAME);
    t["type"] = toml_edit::value("llamacpp");
    t["endpoint"] = toml_edit::value(ENDPOINT);
    if !doc.contains_key("source") {
        doc["source"] = toml_edit::Item::ArrayOfTables(toml_edit::ArrayOfTables::new());
    }
    doc["source"]
        .as_array_of_tables_mut()
        .expect("just made")
        .push(t);
    Ok(doc.to_string())
}

/// Sets this computer up to serve models with llama.cpp: installs llama-cpp and the GPU
/// plugin the machine needs (sudo pacman, which asks unless `interactive` is false),
/// starts the packaged user unit now and at login, and lists it in homelab.toml. Returns
/// what it did, in words; an error names the command that failed.
pub fn provision(
    paths: &Paths,
    fit: &Fit,
    interactive: bool,
    installed: &dyn Fn(&str) -> bool,
    runner: &mut dyn Runner,
) -> Result<String, String> {
    let mut done = vec![];
    let missing: Vec<String> = fit
        .packages()
        .into_iter()
        .filter(|p| !installed(p))
        .map(String::from)
        .collect();
    if !missing.is_empty() {
        let mut argv: Vec<String> = ["sudo", "pacman", "-S", "--needed"]
            .map(String::from)
            .to_vec();
        if !interactive {
            argv.push("--noconfirm".into());
        }
        argv.extend(missing.iter().cloned());
        let line = crate::install::shell_line(&argv);
        match runner.run(&argv, interactive) {
            Ok((0, _)) => done.push(format!("installed {}", missing.join(", "))),
            Ok((c, _)) => return Err(format!("`{line}` exited {c}")),
            Err(e) => return Err(format!("`{line}`: {e}")),
        }
    }
    let argv: Vec<String> = ["systemctl", "--user", "enable", "--now", UNIT]
        .map(String::from)
        .to_vec();
    match runner.run(&argv, false) {
        Ok((0, _)) => done.push(format!("{UNIT} on (now and at login)")),
        Ok((c, out)) => {
            return Err(format!(
                "`systemctl --user enable --now {UNIT}` exited {c}{}",
                if out.trim().is_empty() {
                    String::new()
                } else {
                    format!(": {}", out.trim())
                }
            ));
        }
        Err(e) => return Err(format!("systemctl: {e}")),
    }
    let p = homelab_toml(paths);
    let existing = fs::read_to_string(&p).unwrap_or_default();
    let text = homelab_with_source(&existing)?;
    if text != existing {
        if let Some(dir) = p.parent() {
            fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
        }
        fs::write(&p, &text).map_err(|e| format!("{}: {e}", p.display()))?;
        done.push(format!("`bromigos lab models` lists it ({})", p.display()));
    }
    Ok(done.join("; "))
}

/// Whether pacman has a package installed.
pub fn pacman_has(pkg: &str) -> bool {
    std::process::Command::new("pacman")
        .args(["-Q", pkg])
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .is_ok_and(|s| s.success())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::hw::{Gpu, Machine, NvidiaState};

    fn gpu(stack: Stack, driver: &str) -> Gpu {
        Gpu {
            slot: "0000:01:00.0".into(),
            id: "0000:0000".into(),
            vendor: String::new(),
            name: String::new(),
            stack,
            family: None,
            driver: Some(driver.into()),
            driver_override: None,
            boot_vga: true,
            card: None,
            connectors: vec![],
            connected_connectors: vec![],
            drm_ready: true,
            seat: "seat0".into(),
            panel: false,
            vram: None,
        }
    }

    fn machine(gpus: Vec<Gpu>) -> Detection {
        Detection {
            machine: Machine {
                chassis_type: None,
                kind: "desktop".into(),
                laptop: false,
                vendor: String::new(),
                product: String::new(),
                virt: None,
                batteries: vec![],
                lid: false,
                backlight: vec![],
                kbd_backlight: vec![],
                touchpads: vec![],
            },
            gpus,
            kernels: vec![],
            multilib: false,
            nvidia: NvidiaState::default(),
            initramfs_modules: vec![],
            initramfs_modules_from: vec![],
            hibernation: false,
            hybrid: None,
        }
    }

    #[test]
    fn picks_llama_cpp_where_it_fits() {
        let cpu = recommend(&machine(vec![gpu(Stack::Virtual, "virtio-pci")]));
        assert_eq!((cpu.backend, cpu.ggml), ("llamacpp", None));
        assert_eq!(cpu.packages(), vec!["llama-cpp"]);

        let amd = recommend(&machine(vec![gpu(Stack::Amdgpu, "amdgpu")]));
        assert_eq!((amd.backend, amd.ggml), ("llamacpp", Some("ggml-vulkan")));
        let intel = recommend(&machine(vec![gpu(Stack::Intel, "xe")]));
        assert_eq!(intel.packages(), vec!["llama-cpp", "ggml-vulkan"]);

        let one = recommend(&machine(vec![gpu(Stack::NvidiaOpen, "nvidia")]));
        assert_eq!(one.packages(), vec!["llama-cpp", "ggml-cuda"]);
        // a laptop's Intel iGPU beside its NVIDIA card: the NVIDIA card runs the model
        let hybrid = recommend(&machine(vec![
            gpu(Stack::Intel, "i915"),
            gpu(Stack::NvidiaOpen, "nvidia"),
        ]));
        assert_eq!(hybrid.ggml, Some("ggml-cuda"));
    }

    #[test]
    fn several_nvidia_cards_keep_ollama() {
        let two = recommend(&machine(vec![
            gpu(Stack::NvidiaOpen, "nvidia"),
            gpu(Stack::NvidiaOpen, "nvidia"),
        ]));
        assert_eq!(two.backend, "ollama");
        assert_eq!(two.packages(), vec!["ollama"]);
    }

    #[test]
    fn a_gpu_held_for_a_vm_or_too_old_doesnt_count() {
        let held = recommend(&machine(vec![
            gpu(Stack::Amdgpu, "amdgpu"),
            gpu(Stack::NvidiaOpen, "vfio-pci"),
        ]));
        assert_eq!(held.ggml, Some("ggml-vulkan"));
        let old = recommend(&machine(vec![gpu(Stack::Nvidia470xx, "nouveau")]));
        assert_eq!(old.ggml, None, "no packaged CUDA for it: the CPU");
    }

    #[test]
    fn homelab_gets_one_source_and_keeps_the_rest() {
        let before = "name = \"LAB\"\n# mine\n[[source]]\ntype = \"prometheus\"\nendpoint = \"http://p:9090\"\n";
        let after = homelab_with_source(before).unwrap();
        assert!(after.starts_with(before), "{after}");
        let doc: toml::Table = after.parse().unwrap();
        let sources = doc["source"].as_array().unwrap();
        assert_eq!(sources.len(), 2);
        assert_eq!(sources[1]["type"].as_str(), Some("llamacpp"));
        assert_eq!(sources[1]["endpoint"].as_str(), Some(ENDPOINT));
        assert_eq!(homelab_with_source(&after).unwrap(), after, "once");
        let empty = homelab_with_source("").unwrap();
        assert!(empty.contains("[[source]]") && empty.contains("this-computer"));
        let own = "[[source]]\nname = \"desk\"\ntype = \"llamacpp\"\nendpoint = \"http://localhost:8080/\"\n";
        assert_eq!(
            homelab_with_source(own).unwrap(),
            own,
            "a source of the user's own there"
        );
    }

    struct Rec(Vec<(Vec<String>, bool)>, i32);
    impl Runner for Rec {
        fn run(&mut self, argv: &[String], interactive: bool) -> std::io::Result<(i32, String)> {
            self.0.push((argv.to_vec(), interactive));
            Ok((if argv[0] == "sudo" { self.1 } else { 0 }, String::new()))
        }
    }

    fn paths(dir: &std::path::Path) -> Paths {
        let home = dir.to_path_buf();
        Paths::from_lookup(move |k| match k {
            "HOME" => Some(home.clone()),
            "XDG_RUNTIME_DIR" => Some(home.join("run")),
            "BROMIGOS_SHARE_DIR" => Some(home.join("share")),
            _ => None,
        })
    }

    #[test]
    fn provision_installs_what_is_missing_starts_the_unit_and_lists_it() {
        let dir = tempfile::tempdir().unwrap();
        let p = paths(dir.path());
        let fit = recommend(&machine(vec![gpu(Stack::Amdgpu, "amdgpu")]));
        let mut r = Rec(vec![], 0);
        let detail = provision(&p, &fit, false, &|pkg| pkg == "llama-cpp", &mut r).unwrap();
        assert_eq!(
            r.0[0].0,
            [
                "sudo",
                "pacman",
                "-S",
                "--needed",
                "--noconfirm",
                "ggml-vulkan"
            ]
        );
        assert_eq!(r.0[1].0, ["systemctl", "--user", "enable", "--now", UNIT]);
        assert!(detail.contains("installed ggml-vulkan"), "{detail}");
        let toml = fs::read_to_string(homelab_toml(&p)).unwrap();
        assert!(toml.contains("type = \"llamacpp\""));

        // all there: no pacman, the unit still started
        let mut r = Rec(vec![], 0);
        provision(&p, &fit, true, &|_| true, &mut r).unwrap();
        assert_eq!(r.0.len(), 1);
        assert_eq!(r.0[0].0[0], "systemctl");
    }

    #[test]
    fn a_failed_install_stops_before_the_unit() {
        let dir = tempfile::tempdir().unwrap();
        let p = paths(dir.path());
        let fit = recommend(&machine(vec![]));
        let mut r = Rec(vec![], 1);
        let e = provision(&p, &fit, true, &|_| false, &mut r).unwrap_err();
        assert!(
            e.contains("sudo pacman -S --needed llama-cpp") && e.contains("exited 1"),
            "{e}"
        );
        assert_eq!(r.0.len(), 1);
        assert!(r.0[0].1, "pacman asks at the terminal");
        assert!(!homelab_toml(&p).exists());
    }
}
