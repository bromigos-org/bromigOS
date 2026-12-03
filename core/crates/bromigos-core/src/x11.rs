//! The X11 session, offered where Wayland suits this computer worse (docs/x11.md, "When
//! bromigOS offers it"): `bromigos session doctor` says why, `bromigos session fix` makes
//! it the login screen's choice, and the first run offers it.
//!
//! The login screen (SDDM) starts the session it remembers (its state file's `[Last]`
//! `Session`), else the theme's `defaultSession`; `fix` sets both, as root.

use std::fs;
use std::io;
use std::path::Path;
use std::time::{Duration, SystemTime};

use crate::hw::Detection;
use crate::paths::Paths;

/// The login screen's entry for the X11 session (bromigos-desktop).
pub const SESSION_FILE: &str = "/usr/share/xsessions/bromigos-x11.desktop";
/// Its name, as the login screen lists it.
pub const SESSION_NAME: &str = "bromigOS (X11)";
/// The Wayland session's entry and name (Hyprland's own).
pub const WAYLAND_FILE: &str = "/usr/share/wayland-sessions/hyprland.desktop";
pub const WAYLAND_NAME: &str = "Hyprland";
/// SDDM's state: the session it starts next (`[Last]` `Session`).
pub const SDDM_STATE: &str = "/var/lib/sddm/state.conf";
/// bromigOS's login theme's local settings (SDDM reads `theme.conf.user` over `theme.conf`).
pub const THEME_USER: &str = "/usr/share/sddm/themes/bromigos/theme.conf.user";
/// What the session needs (bromigos-desktop's optional dependencies for it).
pub const PACKAGES: &[&str] = &["i3-wm", "i3status", "xorg-server", "xwallpaper"];
/// A crash report this recent counts.
pub const RECENT: Duration = Duration::from_secs(2 * 24 * 3600);

/// Why the X11 session would serve this computer better, one plain line each (none: stay on
/// Wayland). `crashes`: Hyprland's crash reports of the last two days ([`recent_crashes`]).
pub fn reasons(d: &Detection, crashes: usize) -> Vec<String> {
    use crate::hw::graphics;
    let mut out = vec![];
    if d.nvidia.loaded {
        if d.nvidia.modeset == Some(false) {
            out.push(
                "NVIDIA's driver runs without kernel modesetting (nvidia_drm.modeset=0), which Hyprland needs"
                    .into(),
            );
        }
        let major = d
            .nvidia
            .version
            .as_deref()
            .and_then(|v| v.split('.').next())
            .and_then(|m| m.parse::<u32>().ok());
        if let Some(m) = major.filter(|m| *m < 535) {
            out.push(format!(
                "NVIDIA's driver {m} is older than 535, the first that runs Wayland well"
            ));
        }
    }
    if graphics::strongest(d, None).is_none() {
        out.push(match &d.machine.virt {
            Some(v) => format!(
                "a virtual machine ({v}) without 3D graphics: Hyprland draws in software, if at all"
            ),
            None => "no graphics card with a working driver: Hyprland needs one".into(),
        });
    }
    if crashes > 0 {
        out.push(format!(
            "Hyprland stopped with a crash report {} in the last two days",
            if crashes == 1 { "once".to_string() } else { format!("{crashes} times") }
        ));
    }
    out
}

/// Hyprland's crash reports of the last two days (`$XDG_CACHE_HOME/hyprland/hyprlandCrashReport*.txt`).
pub fn recent_crashes(paths: &Paths) -> usize {
    let dir = paths.cache_home.join("hyprland");
    let now = SystemTime::now();
    fs::read_dir(dir)
        .map(|rd| {
            rd.filter_map(|e| e.ok())
                .filter(|e| e.file_name().to_string_lossy().starts_with("hyprlandCrashReport"))
                .filter(|e| {
                    e.metadata()
                        .and_then(|m| m.modified())
                        .ok()
                        .and_then(|t| now.duration_since(t).ok())
                        .is_some_and(|age| age <= RECENT)
                })
                .count()
        })
        .unwrap_or(0)
}

/// The X11 session can start here: its entry and i3 are installed (under `root`).
pub fn installed(root: &Path) -> bool {
    root.join(SESSION_FILE.trim_start_matches('/')).exists() && root.join("usr/bin/i3").exists()
}

/// `key=value` in `[section]` of an INI text, every other line kept (the section and the
/// key are added when missing).
pub fn ini_set(text: &str, section: &str, key: &str, value: &str) -> String {
    let mut out: Vec<String> = vec![];
    let (mut in_section, mut seen_section, mut done) = (false, false, false);
    for line in text.lines() {
        let t = line.trim();
        if t.starts_with('[') && t.ends_with(']') {
            if in_section && !done {
                out.push(format!("{key}={value}"));
                done = true;
            }
            in_section = t == format!("[{section}]");
            seen_section |= in_section;
        } else if in_section && t.split('=').next().map(str::trim) == Some(key) {
            out.push(format!("{key}={value}"));
            done = true;
            continue;
        }
        out.push(line.to_string());
    }
    if !done {
        if !seen_section {
            if !out.is_empty() && !out.last().is_some_and(|l| l.is_empty()) {
                out.push(String::new());
            }
            out.push(format!("[{section}]"));
        }
        out.push(format!("{key}={value}"));
    }
    let mut s = out.join("\n");
    s.push('\n');
    s
}

/// Makes the X11 session (`x11`) or Hyprland the one the login screen starts next and by
/// default, under `root` (as root: `/`). Other settings in both files are kept.
pub fn make_default(root: &Path, x11: bool) -> io::Result<()> {
    let (file, name) = if x11 { (SESSION_FILE, SESSION_NAME) } else { (WAYLAND_FILE, WAYLAND_NAME) };
    for (path, section, key, value) in [
        (SDDM_STATE, "Last", "Session", file),
        (THEME_USER, "General", "defaultSession", name),
    ] {
        let p = root.join(path.trim_start_matches('/'));
        let old = fs::read_to_string(&p).unwrap_or_default();
        if let Some(d) = p.parent() {
            fs::create_dir_all(d)?;
        }
        let tmp = p.with_extension("tmp");
        fs::write(&tmp, ini_set(&old, section, key, value))?;
        fs::rename(&tmp, &p)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ini_set_keeps_every_other_line() {
        let state = "[Last]\nUser=rowan\nSession=/usr/share/wayland-sessions/hyprland.desktop\n";
        assert_eq!(
            ini_set(state, "Last", "Session", SESSION_FILE),
            format!("[Last]\nUser=rowan\nSession={SESSION_FILE}\n")
        );
        assert_eq!(ini_set("", "General", "defaultSession", SESSION_NAME), format!("[General]\ndefaultSession={SESSION_NAME}\n"));
        assert_eq!(
            ini_set("[Other]\na=1\n", "Last", "Session", "x"),
            "[Other]\na=1\n\n[Last]\nSession=x\n"
        );
        assert_eq!(ini_set("[Last]\nUser=r\n[Next]\nb=2\n", "Last", "Session", "x"), "[Last]\nUser=r\nSession=x\n[Next]\nb=2\n");
    }

    #[test]
    fn make_default_writes_the_state_and_the_theme_and_back() {
        let d = tempfile::tempdir().unwrap();
        let state = d.path().join(SDDM_STATE.trim_start_matches('/'));
        fs::create_dir_all(state.parent().unwrap()).unwrap();
        fs::write(&state, "[Last]\nUser=rowan\n").unwrap();
        make_default(d.path(), true).unwrap();
        assert_eq!(fs::read_to_string(&state).unwrap(), format!("[Last]\nUser=rowan\nSession={SESSION_FILE}\n"));
        let theme = d.path().join(THEME_USER.trim_start_matches('/'));
        assert_eq!(fs::read_to_string(&theme).unwrap(), "[General]\ndefaultSession=bromigOS (X11)\n");
        make_default(d.path(), false).unwrap();
        assert!(fs::read_to_string(&state).unwrap().contains("Session=/usr/share/wayland-sessions/hyprland.desktop"));
        assert_eq!(fs::read_to_string(&theme).unwrap(), "[General]\ndefaultSession=Hyprland\n");
    }

    #[test]
    fn crash_reports_count_when_recent() {
        let d = tempfile::tempdir().unwrap();
        let paths = Paths::from_lookup(|k| match k {
            "HOME" => Some(d.path().to_path_buf()),
            "XDG_CACHE_HOME" => Some(d.path().join("cache")),
            _ => None,
        });
        assert_eq!(recent_crashes(&paths), 0);
        let dir = d.path().join("cache/hyprland");
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join("hyprlandCrashReport4242.txt"), "x").unwrap();
        fs::write(dir.join("hyprland.log"), "x").unwrap();
        assert_eq!(recent_crashes(&paths), 1);
    }
}
