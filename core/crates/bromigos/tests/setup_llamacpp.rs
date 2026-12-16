//! `bromigos setup vector --vector llamacpp` end to end on CPU-only machines (bromigOS
//! #587): the machine is files under a sandbox's root (BROMIGOS_FS_ROOT), as `bromigos hw`
//! reads them; pacman, sudo and systemctl are scripts that record what they were asked.
//! Nothing here installs or starts anything on the machine running the tests.

use std::fs;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::sync::Mutex;

use serde_json::Value;

/// Held while a script is written and while a child is spawned (ETXTBSY, as in cli.rs).
static FORK: Mutex<()> = Mutex::new(());

struct Sandbox {
    dir: tempfile::TempDir,
}

impl Sandbox {
    fn new() -> Sandbox {
        let s = Sandbox {
            dir: tempfile::tempdir().unwrap(),
        };
        for d in ["home", "run", "bin", "lib", "sync", "proc"] {
            fs::create_dir(s.p(d)).unwrap();
        }
        let calls = s.p("calls");
        // pacman -Q: nothing installed (pacman_has asks it, one package at a time)
        s.script("pacman", "#!/bin/sh\nexit 1\n");
        // sudo and systemctl record their arguments and succeed, running nothing
        s.script(
            "sudo",
            &format!("#!/bin/sh\necho \"sudo $*\" >> '{}'\n", calls.display()),
        );
        s.script(
            "systemctl",
            &format!(
                "#!/bin/sh\necho \"systemctl $*\" >> '{}'\n",
                calls.display()
            ),
        );
        s
    }
    fn p(&self, rel: &str) -> PathBuf {
        self.dir.path().join(rel)
    }
    fn script(&self, name: &str, body: &str) {
        let p = self.p("bin").join(name);
        let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
        fs::write(&p, body).unwrap();
        fs::set_permissions(&p, fs::Permissions::from_mode(0o755)).unwrap();
    }
    /// A file under the machine's root.
    fn put(&self, rel: &str, text: &str) {
        let p = self.p("home").join(rel);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(p, text).unwrap();
    }
    /// A PCI display device bound to `driver`, with its DRM card.
    fn gpu(&self, slot: &str, id: &str, driver: &str, card: &str) {
        let ue = format!("DRIVER={driver}\nPCI_CLASS=30000\nPCI_ID={id}\nPCI_SLOT_NAME={slot}\n");
        self.put(&format!("sys/bus/pci/devices/{slot}/uevent"), &ue);
        self.put(&format!("sys/class/drm/{card}/device/uevent"), &ue);
    }
    fn setup_vector(&self) -> Output {
        let mut c = Command::new(env!("CARGO_BIN_EXE_bromigos"));
        c.args(["setup", "vector", "--vector", "llamacpp", "--json"])
            .env_clear()
            .env("HOME", self.p("home"))
            .env("BROMIGOS_FS_ROOT", self.p("home"))
            .env("BROMIGOS_PACMAN_SYNC", self.p("sync"))
            .env("XDG_RUNTIME_DIR", self.p("run"))
            .env("BROMIGOS_LIB_BIN", self.p("lib"))
            .env("BROMIGOS_SHARE_DIR", self.p("share"))
            .env("BROMIGOS_NO_PREVIEWS", "1")
            .env("BROMIGOS_PROC", self.p("proc"))
            .env("PATH", self.p("bin"));
        let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
        let child = c
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::piped())
            .spawn()
            .unwrap();
        drop(_g);
        child.wait_with_output().unwrap()
    }
    fn calls(&self) -> Vec<String> {
        fs::read_to_string(self.p("calls"))
            .unwrap_or_default()
            .lines()
            .map(String::from)
            .collect()
    }
}

fn read(p: &Path) -> String {
    fs::read_to_string(p).unwrap_or_else(|e| panic!("{}: {e}", p.display()))
}

/// Sets up llama.cpp on the sandbox's machine and checks it was set up for the CPU alone.
fn sets_up_llama_cpp_on_the_cpu(s: &Sandbox, what: &str) {
    let o = s.setup_vector();
    let out = String::from_utf8_lossy(&o.stdout);
    let err = String::from_utf8_lossy(&o.stderr);
    assert!(o.status.success(), "{what}: {out} {err}");
    let doc: Value = serde_json::from_str(&out).unwrap_or_else(|e| panic!("{what}: {e}: {out}"));
    let v = &doc["setup"][0];
    assert_eq!(v["section"], "vector", "{what}: {doc}");
    assert_eq!(v["ok"], true, "{what}: {doc}");
    let detail = v["detail"].as_str().unwrap_or_default();
    assert!(
        detail.starts_with(
            "llamacpp (http://localhost:8080/v1); no GPU it can use: llama.cpp on the CPU"
        ),
        "{what}: {detail}"
    );

    // llama.cpp alone: no GPU plugin (ggml-vulkan, ggml-cuda), unattended so no prompt
    assert_eq!(
        s.calls(),
        [
            "sudo pacman -S --needed --noconfirm llama-cpp",
            "systemctl --user enable --now llama-server.service",
        ],
        "{what}"
    );
    let home = s.p("home");
    let homelab = read(&home.join(".config/bromigos/homelab.toml"));
    assert!(
        homelab.contains("type = \"llamacpp\"") && homelab.contains("http://127.0.0.1:8080"),
        "{what}: {homelab}"
    );
    let vector = read(&home.join(".config/bromigos/vector/vector.toml"));
    assert!(
        vector.contains("base_url = \"http://localhost:8080/v1\""),
        "{what}: {vector}"
    );
}

#[test]
fn a_machine_with_no_gpu_gets_llama_cpp_on_the_cpu() {
    let s = Sandbox::new();
    sets_up_llama_cpp_on_the_cpu(&s, "no GPU");
}

#[test]
fn a_server_with_only_its_bmc_display_gets_llama_cpp_on_the_cpu() {
    let s = Sandbox::new();
    // an ASPEED AST2500/2600, the usual server BMC: a display, nothing a model runs on
    s.gpu("0000:03:00.0", "1A03:2000", "ast", "card0");
    sets_up_llama_cpp_on_the_cpu(&s, "BMC");
}

#[test]
fn amd_graphics_get_the_vulkan_plugin_too() {
    // the contrast: the same setup on a machine with a GPU llama.cpp can use adds its plugin,
    // so the CPU-only tests above are not passing for want of reading the machine
    let s = Sandbox::new();
    s.gpu("0000:03:00.0", "1002:744C", "amdgpu", "card0");
    let o = s.setup_vector();
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    assert_eq!(
        s.calls()[0],
        "sudo pacman -S --needed --noconfirm llama-cpp ggml-vulkan"
    );
}
