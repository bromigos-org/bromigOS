# A whole Ubuntu with its own systemd, for the tests that install and start services (start.sh). What GitHub's machine
# brings and those tests use, nothing more. In a container of its own on a machine that is thrown away after the job.
FROM public.ecr.aws/docker/library/ubuntu:24.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
      systemd systemd-sysv dbus dbus-user-session sudo kmod procps python3 python3-pip python3-venv python3-yaml bubblewrap \
      podman crun netavark aardvark-dns nftables iptables uidmap curl git ca-certificates gnupg xvfb iproute2 jq unzip \
      rclone openssl acl file tmux >/dev/null
RUN useradd -m -s /bin/bash runner && echo 'runner ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/runner \
 && systemctl mask systemd-udevd.service systemd-udevd-kernel.socket systemd-udevd-control.socket getty.target console-getty.service >/dev/null 2>&1 \
 && printf '#!/bin/sh\n# a setting that only Ubuntu has is not there on this kernel, and nothing needs it then\nexec /usr/sbin/sysctl -e "$@"\n' > /usr/local/sbin/sysctl \
 && chmod 0755 /usr/local/sbin/sysctl
CMD ["/sbin/init"]
