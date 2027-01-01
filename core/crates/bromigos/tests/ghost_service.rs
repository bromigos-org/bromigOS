//! ghost.service from login (docs/ghosts.md, "A ghost from login"): bromigos-ghost ships the
//! user unit, and migrations/20261226120000-ghost-service.sh turns it on. Here the shipped
//! migration runs through the `bromigos` binary's own migration runner (migrate.rs
//! `run_pending`), the same one both paths use:
//! - a fresh install: `bromigos install`, step 4 (install.rs, "the user's configs: the
//!   migrations"), in a home where no migration has run yet;
//! - `bromigos update` on an existing install, whose earlier migrations are done.
//!
//! Both are driven here as `bromigos update --no-packages` (install's preflight needs sudo and
//! pacman); what differs between them is the state the migrations find, and that is set up.
//!
//! `systemctl` is a stand-in on PATH (the same as tests/ghost-setup/test_ghost_service.py's,
//! where it is held to the real one's answers). It hands what it can to the real systemctl,
//! against this test's home and with no bus it could reach: every call when there is no user
//! session, and `enable` always (without `--now`: starting needs a running user manager). So
//! it is systemd itself that links the unit for the next login, or refuses one it can't find.
//! It finds units only in the home's config folder and the test's own unit folder, never in
//! this machine's, where a ghost.service may be installed.
//! systemd 255 said, on 2026-12-26, with no user manager and a throwaway HOME:
//!     $ systemctl --user daemon-reload
//!     Failed to connect to bus: No such file or directory          (exit 1)
//!     $ systemctl --user enable ghost.service
//!     Created symlink ~/.config/systemd/user/default.target.wants/ghost.service -> ...  (exit 0)
//! Nothing reaches a real user's systemd. These tests need systemd installed (bromigos-core's
//! checkdepends): without systemctl they fail and say so.

use std::fs;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

const ID: &str = "20261226120000-ghost-service";

const STANDIN_SYSTEMCTL: &str = r#"#!/bin/sh
printf '%s\n' "$*" >> "$STANDIN_LOG"
[ "$1" = --user ] || { echo "stand-in: only systemctl --user is served" >&2; exit 1; }
case "$HOME" in "$STANDIN_TMP"/*) ;; *) echo "stand-in: HOME isn't the test's" >&2; exit 1 ;; esac
real() {
    env -u DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR="$STANDIN_TMP/no-runtime-dir" \
        SYSTEMD_UNIT_PATH="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user:$STANDIN_UNITS" \
        "$REAL_SYSTEMCTL" "$@"
}
# no user session: the real systemctl answers every call itself
[ -n "${STANDIN_NO_BUS:-}" ] && { real "$@"; exit $?; }
shift
case "$1" in
    # a running user manager reloads and exits 0 (systemctl(1)); an argument after it is
    # refused first, as systemd 255 does: "Too many arguments."
    daemon-reload)
        [ $# -eq 1 ] || { echo "Too many arguments." >&2; exit 1; }
        exit 0 ;;
    # the real enable, which makes the same link with or without a manager; --now's start
    # needs a running manager, so it is left out
    enable)
        shift
        [ "$1" = --now ] && shift
        real --user enable "$@"; exit $? ;;
    *) echo "Unknown command verb '$1'." >&2; exit 1 ;;
esac
"#;

fn repo() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../..")
}

/// The real systemctl. systemd is in bromigos-core's checkdepends: without it nothing here
/// would be checked, so the tests fail and say why.
fn real_systemctl() -> PathBuf {
    ["/usr/bin/systemctl", "/bin/systemctl"]
        .iter()
        .map(PathBuf::from)
        .find(|p| p.is_file())
        .expect("these tests need systemd installed: no systemctl in /usr/bin or /bin")
}

struct Machine {
    dir: tempfile::TempDir,
    systemctl: PathBuf,
}

impl Machine {
    /// bromigos-core's migrations folder holding the shipped ghost migration, bromigos-ghost's
    /// unit installed in the stand-in's unit folder, and a home with nothing done yet.
    fn new() -> Machine {
        let m = Machine {
            dir: tempfile::tempdir().unwrap(),
            systemctl: real_systemctl(),
        };
        for d in [
            "home",
            "run",
            "bin",
            "lib",
            "sync",
            "pacman",
            "share/migrations",
        ] {
            fs::create_dir_all(m.p(d)).unwrap();
        }
        fs::copy(
            repo().join(format!("migrations/{ID}.sh")),
            m.p(&format!("share/migrations/{ID}.sh")),
        )
        .unwrap();
        let units = m.p("root/usr/lib/systemd/user");
        fs::create_dir_all(&units).unwrap();
        fs::copy(
            repo().join("packaging/bromigos-ghost/ghost.service"),
            units.join("ghost.service"),
        )
        .unwrap();
        // systemd's own default.target, which the unit's [Install] names; the stand-in finds
        // units only in the home's config and this folder, never the machine's own
        fs::copy(
            "/usr/lib/systemd/user/default.target",
            units.join("default.target"),
        )
        .expect("these tests need systemd installed: no /usr/lib/systemd/user/default.target");
        let standin = m.p("bin/systemctl");
        fs::write(&standin, STANDIN_SYSTEMCTL).unwrap();
        fs::set_permissions(&standin, fs::Permissions::from_mode(0o755)).unwrap();
        m
    }

    fn p(&self, rel: &str) -> PathBuf {
        self.dir.path().join(rel)
    }

    /// Where the user manager looks at login for what default.target wants.
    fn wants(&self) -> PathBuf {
        self.p("home/.config/systemd/user/default.target.wants/ghost.service")
    }

    fn unit(&self) -> PathBuf {
        self.p("root/usr/lib/systemd/user/ghost.service")
    }

    fn done(&self, id: &str) -> PathBuf {
        self.p(&format!("home/.local/state/bromigos/migrations/{id}"))
    }

    fn calls(&self) -> Vec<String> {
        fs::read_to_string(self.p("systemctl.log"))
            .unwrap_or_default()
            .lines()
            .map(str::to_owned)
            .collect()
    }

    /// `bromigos update --no-packages --json`: the migrations, then the rest of an update.
    fn update(&self, no_bus: bool) -> serde_json::Value {
        let mut c = Command::new(env!("CARGO_BIN_EXE_bromigos"));
        c.args(["update", "--no-packages", "--json"])
            .env_clear()
            .env("HOME", self.p("home"))
            .env("BROMIGOS_FS_ROOT", self.p("home"))
            .env("BROMIGOS_PACMAN_SYNC", self.p("sync"))
            .env("BROMIGOS_PACMAN_LOCAL", self.p("pacman"))
            .env("XDG_RUNTIME_DIR", self.p("run"))
            .env("BROMIGOS_LIB_BIN", self.p("lib"))
            .env("BROMIGOS_SHARE_DIR", self.p("share"))
            .env("BROMIGOS_NO_PREVIEWS", "1")
            .env("BROMIGOS_PROC", self.p("proc"))
            // bash and coreutils from /usr/bin; systemctl is the stand-in, found first
            .env("PATH", format!("{}:/usr/bin:/bin", self.p("bin").display()))
            .env("STANDIN_LOG", self.p("systemctl.log"))
            .env("STANDIN_TMP", self.dir.path())
            .env("STANDIN_UNITS", self.p("root/usr/lib/systemd/user"))
            .env("REAL_SYSTEMCTL", &self.systemctl)
            .env("BROMIGOS_GHOST_UNIT", self.unit())
            .stdin(Stdio::null());
        if no_bus {
            c.env("STANDIN_NO_BUS", "1");
        }
        let o: Output = c.output().unwrap();
        assert!(
            o.status.success(),
            "{}{}",
            String::from_utf8_lossy(&o.stdout),
            String::from_utf8_lossy(&o.stderr)
        );
        serde_json::from_slice(&o.stdout).unwrap()
    }
}

fn outcomes(report: &serde_json::Value) -> Vec<(String, String)> {
    report["report"]["migrations"]
        .as_array()
        .unwrap()
        .iter()
        .map(|m| {
            (
                m["id"].as_str().unwrap().to_owned(),
                m["outcome"].as_str().unwrap().to_owned(),
            )
        })
        .collect()
}

fn link(p: &Path) -> Option<PathBuf> {
    fs::read_link(p).ok()
}

#[test]
fn a_fresh_install_turns_ghost_on_from_login() {
    let m = Machine::new();
    // nothing done yet: the ghost migration is pending, as on a new install
    let r = m.update(false);
    assert_eq!(outcomes(&r), vec![(ID.to_owned(), "done".to_owned())]);
    assert_eq!(
        m.calls(),
        vec!["--user daemon-reload", "--user enable --now ghost.service"]
    );
    assert_eq!(link(&m.wants()), Some(m.unit()));
    assert!(m.done(ID).is_file());
}

#[test]
fn a_fresh_install_before_the_first_login_links_it_for_that_login() {
    let m = Machine::new();
    // e.g. an install from the live medium, in a chroot with no user manager running
    let first = m.update(true);
    assert_eq!(outcomes(&first), vec![(ID.to_owned(), "done".to_owned())]);
    // systemd refused the reload, then linked the unit itself, with no manager
    assert_eq!(
        m.calls(),
        vec!["--user daemon-reload", "--user enable ghost.service"]
    );
    let tail = first["report"]["migrations"][0]["tail"].as_str().unwrap();
    assert!(tail.contains("Failed to connect to"), "{tail}");
    assert!(tail.contains("starts at your next login"), "{tail}");
    // what the user manager reads at the first login: default.target wants ghost.service
    assert_eq!(link(&m.wants()), Some(m.unit()));
    assert!(m.done(ID).is_file());
    // and the next update has nothing left to do
    assert!(outcomes(&m.update(false)).is_empty());
}

#[test]
fn bromigos_update_turns_it_on_for_an_existing_install_and_a_later_off_stays_off() {
    let m = Machine::new();
    // an existing install: an earlier migration done before bromigos-ghost shipped the unit
    let older = "20261009233000-lab-models-timer";
    fs::create_dir_all(m.done(older).parent().unwrap()).unwrap();
    fs::write(m.done(older), "2026-10-10T00:00:00+00:00\n").unwrap();
    let r = m.update(false);
    assert_eq!(outcomes(&r), vec![(ID.to_owned(), "done".to_owned())]);
    assert_eq!(link(&m.wants()), Some(m.unit()));

    // the person turns it off (`systemctl --user disable`): the next update leaves it off
    fs::remove_file(m.wants()).unwrap();
    let again = m.update(false);
    assert!(outcomes(&again).is_empty());
    assert!(m.wants().symlink_metadata().is_err());
    assert_eq!(m.calls().len(), 2, "{:?}", m.calls());
}

#[test]
fn an_update_before_bromigos_ghost_has_the_unit_waits_and_the_next_one_turns_it_on() {
    let m = Machine::new();
    // an older bromigos-ghost: no unit in systemd's path, and none where the migration looks
    let unit = fs::read(m.unit()).unwrap();
    fs::remove_file(m.unit()).unwrap();
    let r = m.update(false);
    assert_eq!(outcomes(&r), vec![(ID.to_owned(), "deferred".to_owned())]);
    assert!(m.calls().is_empty());
    assert!(!m.done(ID).exists());

    // bromigos-ghost updated: the next update turns it on
    fs::write(m.unit(), unit).unwrap();
    let next = m.update(false);
    assert_eq!(outcomes(&next), vec![(ID.to_owned(), "done".to_owned())]);
    assert_eq!(link(&m.wants()), Some(m.unit()));
    assert!(m.done(ID).is_file());
}
