# ghost keeps a session host running from login (docs/ghosts.md): bromigos-ghost ships
# ghost.service, `ghost serve` in the home folder, restarted when it fails. This turns it on
# once per user, for new and existing installs alike. Someone who turns it off afterwards
# (systemctl --user disable --now ghost.service) keeps it off: a migration never runs again.
set -u
unit=/usr/lib/systemd/user/ghost.service
[ -f "${BROMIGOS_GHOST_UNIT:-$unit}" ] || {   # tests: a stand-in path
    echo "bromigos-ghost doesn't ship ghost.service yet (not installed, or older)"
    exit 75
}
if said=$(systemctl --user daemon-reload 2>&1); then
    # a running user manager: turn it on and start it now
    if said=$(systemctl --user enable --now ghost.service 2>&1); then
        echo "enabled ghost.service: ghost serve runs from login (systemctl --user status ghost)"
    else
        echo "couldn't enable ghost.service now ($said); the next update tries again"
        exit 75
    fi
else
    # no user manager running (an install before the first login, a chroot): systemctl
    # enables a unit without one, as a link in ~/.config/systemd/user/default.target.wants,
    # and the user manager starts it at the next login
    echo "no user systemd running ($said)"
    if said=$(systemctl --user enable ghost.service 2>&1); then
        echo "enabled ghost.service: ghost serve starts at your next login (systemctl --user status ghost)"
    else
        echo "couldn't enable ghost.service ($said); the next update tries again"
        exit 75
    fi
fi
