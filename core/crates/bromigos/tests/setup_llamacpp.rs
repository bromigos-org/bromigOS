//! `bromigos setup vector --vector llamacpp` end to end on CPU-only machines (bromigOS
//! #587): the machine is files under a sandbox's root (BROMIGOS_FS_ROOT), as `bromigos hw`
//! reads them. The command stand-ins record setup's calls and model an authorized install
//! with a working user service manager (see Sandbox::new).
//! Nothing here installs or starts anything on the machine running the tests.

use std::fs;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::sync::Mutex;

use serde_json::Value;

/// Held while a script is written and while a child is spawned (ETXTBSY, as in cli.rs).
static FORK: Mutex<()> = Mutex::new(());

// Pacman 6.0.2, LC_ALL=C, 2026-12-16. The core.db and extra.db snapshots
// came from https://geo.mirror.pkgbuild.com/ (core/os/x86_64 and extra/os/x86_64).
// `pacman -S --needed --noconfirm --print --print-format '%r/%n %v' TARGET`
// exited 0 for each target below. These are the requested targets' output rows.
// On the same DBs, llama.cpp exited 1 with "error: target not found: llama.cpp".
// With an empty extra.db, llama-cpp exited 1 with "error: target not found: llama-cpp".
const SYNC_TARGETS: &str = "extra/llama-cpp 1.1.1-1\nextra/ggml-vulkan 1.2.0-3\nextra/ggml-cuda 1.2.0-3\nextra/ollama 0.40.22-2\n";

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
        let calls = s.p("calls").display().to_string();
        let installed = s.p("installed").display().to_string();
        let sync_targets = s.p("sync-targets").display().to_string();
        fs::write(s.p("installed"), "").unwrap();
        fs::write(s.p("sync-targets"), SYNC_TARGETS).unwrap();
        // pacman 6.0.2, checked 2026-12-16: `-Q llama-cpp` with an empty local database
        // and `-S --needed llama-cpp` as a regular user both exit 1 with the errors below.
        // `-Q llama.cpp` also exits 1 with "error: package 'llama.cpp' was not found".
        // llamacpp::pacman_has reads only the query's exit status.
        s.script(
            "pacman",
            &format!(
                r#"#!/bin/sh
case "$1" in
  -Q)
    [ "$#" -eq 2 ] || {{ echo "pacman stand-in: -Q takes one package here" >&2; exit 1; }}
    while read -r name version; do
      [ "$name" = "$2" ] && {{ echo "$name $version"; exit 0; }}
    done < '{installed}'
    echo "error: package '$2' was not found" >&2; exit 1 ;;
  -S*)
    echo "error: you cannot perform this operation unless you are root." >&2; exit 1 ;;
  *)
    echo "pacman stand-in: unsupported: $*" >&2; exit 1 ;;
esac
"#
            ),
        );
        // sudo 1.9.15p5 `--help` documents forwarding a command and its arguments.
        // Checked 2026-12-16 with sudo and pacman 6.0.2 against an empty sync database:
        // no target (`-S --needed`) and an unknown target (`-S --needed --print llama.cpp`)
        // both exit 1 with the errors below. Resolve targets from the scenario's recorded
        // sync rows before updating the installed database.
        s.script(
            "sudo",
            &format!(
                r#"#!/bin/sh
echo "sudo $*" >> '{calls}'
[ "$1" = pacman ] && [ "$2" = -S ] && [ "$3" = --needed ] || {{ echo "sudo stand-in: unsupported: $*" >&2; exit 1; }}
shift 3
[ "$1" = --noconfirm ] && shift
[ "$#" -gt 0 ] || {{ echo "error: no targets specified (use -h for help)" >&2; exit 1; }}
resolve() {{
  while read -r target version; do
    [ "${{target#*/}}" = "$1" ] && {{ echo "$version"; return 0; }}
  done < '{sync_targets}'
  echo "error: target not found: $1" >&2
  return 1
}}
for p; do resolve "$p" > /dev/null || exit 1; done
for p; do
  version=$(resolve "$p") || exit 1
  printf '%s %s\n' "$p" "$version" >> '{installed}'
done
"#
            ),
        );
        // systemctl 255 `--help` documents enable, --user and --now. Checked 2026-12-16:
        // `systemctl --user enable --now llama-server.service` exits 1 when the unit is
        // missing. The fixture supplies the unit only after llama-cpp is installed, as
        // described in docs/llama-cpp.md:27-33.
        s.script(
            "systemctl",
            &format!(
                r#"#!/bin/sh
echo "systemctl $*" >> '{calls}'
has() {{ while read -r name version; do [ "$name" = "$1" ] && return 0; done < '{installed}'; return 1; }}
[ "$#" -eq 4 ] && [ "$1" = --user ] && [ "$2" = enable ] && [ "$3" = --now ] || {{ echo "systemctl stand-in: unsupported: $*" >&2; exit 1; }}
if [ "$4" = llama-server.service ] && has llama-cpp; then
  echo "Created symlink '$HOME/.config/systemd/user/default.target.wants/llama-server.service' -> '/usr/lib/systemd/user/llama-server.service'." >&2
  exit 0
fi
echo "Failed to enable unit, unit $4 does not exist." >&2
exit 1
"#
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
    /// Runs one of the stand-ins directly, as setup would: its exit code and stderr.
    fn stub(&self, argv: &[&str]) -> (i32, String) {
        let _g = FORK.lock().unwrap_or_else(|e| e.into_inner());
        let o = Command::new(self.p("bin").join(argv[0]))
            .args(&argv[1..])
            .env_clear()
            .env("HOME", self.p("home"))
            .env("PATH", self.p("bin"))
            .output()
            .unwrap();
        (
            o.status.code().unwrap_or(-1),
            String::from_utf8_lossy(&o.stderr).into_owned(),
        )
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

#[test]
fn setup_stops_when_pacman_cannot_resolve_llama_cpp() {
    let s = Sandbox::new();
    fs::write(s.p("sync-targets"), "").unwrap();
    let o = s.setup_vector();
    assert_eq!(o.status.code(), Some(1), "{o:?}");
    let doc: Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(doc["setup"][0]["section"], "vector", "{doc}");
    assert_eq!(doc["setup"][0]["ok"], false, "{doc}");
    assert!(
        doc["setup"][0]["detail"]
            .as_str()
            .unwrap()
            .contains("`sudo pacman -S --needed --noconfirm llama-cpp` exited 1"),
        "{doc}"
    );
    assert_eq!(s.calls(), ["sudo pacman -S --needed --noconfirm llama-cpp"]);
    assert!(!s.p("home/.config/bromigos/homelab.toml").exists());
    assert!(!s.p("home/.config/bromigos/vector/vector.toml").exists());

    fs::write(s.p("sync-targets"), SYNC_TARGETS).unwrap();
    let (c, e) = s.stub(&["pacman", "-Q", "llama.cpp"]);
    assert_eq!(
        (c, e.trim()),
        (1, "error: package 'llama.cpp' was not found")
    );
    // before llama-cpp is installed: no package, no unit
    let (c, e) = s.stub(&["pacman", "-Q", "llama-cpp"]);
    assert_eq!(
        (c, e.trim()),
        (1, "error: package 'llama-cpp' was not found")
    );
    let (c, e) = s.stub(&[
        "systemctl",
        "--user",
        "enable",
        "--now",
        "llama-server.service",
    ]);
    assert_eq!(c, 1);
    assert_eq!(
        e.trim(),
        "Failed to enable unit, unit llama-server.service does not exist."
    );
    // pacman -S needs root; through sudo, an unknown package or none is refused
    assert_eq!(s.stub(&["pacman", "-S", "--needed", "llama-cpp"]).0, 1);
    let (c, e) = s.stub(&["sudo", "pacman", "-S", "--needed", "llama.cpp"]);
    assert_eq!((c, e.trim()), (1, "error: target not found: llama.cpp"));
    assert_eq!(
        s.stub(&["sudo", "pacman", "-S", "--needed", "--noconfirm"])
            .0,
        1
    );
    assert_eq!(s.stub(&["sudo", "true"]).0, 1);
    // The fixture supports only the user-manager enable-and-start invocation.
    assert_eq!(
        s.stub(&["systemctl", "enable", "--now", "llama-server.service"])
            .0,
        1
    );
    assert_eq!(
        s.stub(&["systemctl", "--user", "start", "llama-server.service"])
            .0,
        1
    );
    assert_eq!(
        s.stub(&["pacman", "-Q", "llama-cpp"]).0,
        1,
        "nothing installed yet"
    );
    // installed: the package is there and its unit starts; another unit still doesn't exist
    assert_eq!(
        s.stub(&["sudo", "pacman", "-S", "--needed", "llama-cpp"]).0,
        0
    );
    assert_eq!(s.stub(&["pacman", "-Q", "llama-cpp"]).0, 0);
    assert_eq!(
        s.stub(&[
            "systemctl",
            "--user",
            "enable",
            "--now",
            "llama-server.service"
        ])
        .0,
        0
    );
    assert_eq!(
        s.stub(&["systemctl", "--user", "enable", "--now", "ollama.service"])
            .0,
        1
    );
}
