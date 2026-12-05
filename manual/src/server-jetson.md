# bromigOS Server on Jetson TX2

The experimental Jetson profile runs bromigOS Server on an existing NVIDIA JetPack
installation. It provides `bromigos server` status, a runtime check and one supervised
GPU container for your vision application. NVIDIA's kernel, bootloader, CUDA libraries
and camera drivers stay in place.

This profile targets **Jetson TX2, ARM64, JetPack 4.6.6 / L4T 32.7.6, Ubuntu 18.04**.
Other Jetson generations and releases are refused. It is a first port, pending testing
on a physical TX2. The desktop and Field Kit USB images are for x86-64 computers; do not
flash them onto a Jetson.

## Install

Start with a working [JetPack 4.6.6 installation](https://developer.nvidia.com/jetpack-sdk-466).
Check that SSH and your camera work before adding bromigOS. JetPack 4 is NVIDIA's final
TX2 software series. This profile does not upgrade or extend support for that platform.

Download the experimental [ARM64 package and SHA256SUMS](https://github.com/bromigos-org/bromigOS/releases/tag/jetson-v0.1.0-preview2).
The release also includes this guide as `INSTALL.md` and the source commit in `BUILD.txt`.
Put the downloaded files in one folder. Check the package before installing:

```bash
sha256sum --check --ignore-missing SHA256SUMS
sudo apt install ./bromigos-server_0.1.0-jetson2_arm64.deb
bromigos server status
sudo bromigos server doctor --json
```

To build it yourself, use a reviewed bromigOS checkout on a Linux computer with Bash and
`dpkg-deb`. No compilation or GPU is needed:

```bash
bash server/jetson/build-deb.sh 0.1.0~jetson2 ./jetson-package
```

Copy `jetson-package/bromigos-server_0.1.0-jetson2_arm64.deb` to the TX2. From that folder
on the TX2, install it:

```bash
sudo apt install ./bromigos-server_0.1.0-jetson2_arm64.deb
bromigos server status
sudo bromigos server doctor --json
```

The installer checks the board and vendor release before unpacking. It does not install
drivers, change SSH or firewall settings, repartition disks or start a workload. The
package is a standalone download; it is not in a Debian package repository.

## Run your vision application

Use JetPack's NVIDIA Docker runtime. The Docker client must support `--pull=never`
(Docker 20.10 or newer). Use a Linux ARM64 image built and tested against L4T 32.7.6.
Label your image `com.bromigos.jetson.l4t=32.7.6` when building it. This label records your
compatibility claim; it does not test the model or GPU.

Pull that image explicitly, then put its immutable repository digest in
`/etc/bromigos/jetson-workload.json`. Replace `<repository>` and `<64-character-digest>`:

```json
{
  "image": "<repository>@sha256:<64-character-digest>",
  "command": [],
  "memory_mib": 2048,
  "cpus": 2
}
```

An empty `command` uses the image's default command. Otherwise it is an array of literal
arguments, such as `["python3", "detect.py"]`. No shell evaluates them. Keep camera
credentials in files under `/var/lib/bromigos/jetson/workload`, owned by root and readable
only by their intended user. The container sees that directory at `/work`. Do not put
credentials in command arguments or images.

The image's own `USER` setting is honoured. For a non-root image, create the workload
directory with ownership for that numeric user before starting it. Otherwise the first
start creates a root-owned directory with mode `0700`.

```bash
sudo bromigos server workload start
bromigos server status --json
sudo bromigos server workload logs
sudo bromigos server workload stop
```

Start checks the image and enables the service at boot. Stop disables it too. The service
restarts a failed workload, at most three starts within five minutes. After fixing a
repeated failure, run `sudo systemctl reset-failed bromigos-server-workload` before
starting it again. Stop and start the workload to apply a changed configuration.

The container gets NVIDIA GPU access, up to the configured CPU and memory limits, and
outbound networking through Docker. It opens no host ports and has no Docker socket or
host filesystem mounts beyond `/work`. Images are never pulled during service startup.
The memory range is 256–3072 MiB; CPU allocation is 1–4 cores. GPU use itself is not
partitioned by those limits.

An IP camera's RTSP stream can be reached through that outbound network. Camera control,
stream reconnection, inference and result storage belong to your application. No model
or Wyze firmware is bundled. Measure sustained frame rate, latency, memory and heat on
the actual board before increasing workload size.

## What this profile includes

`doctor` checks the vendor platform and Docker's registered NVIDIA runtime. It does not
claim successful CUDA execution; the JSON report keeps `gpu_execution_verified` false.
Run your application or a compatible CUDA sample to establish that separately.

The Arch Server edition's roles, snapshot updates, automatic rollback, Field Kit, lab
dashboard and desktop are not available in this initial Jetson profile. Use JetPack's
maintenance tools for the operating system. Update bromigOS Server by installing a new
reviewed `.deb`; your workload configuration remains a Debian configuration file.

Remove the package with `sudo apt remove bromigos-server`. This stops and disables its
service. Workload data and Docker images stay on the device. `sudo apt purge
bromigos-server` also removes the packaged configuration, but retains workload data.
