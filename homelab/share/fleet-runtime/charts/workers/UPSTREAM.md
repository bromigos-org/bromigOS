# GitHub Actions Runner Controller

The archives in `charts/` are unmodified upstream Helm charts from
`oci://ghcr.io/actions/actions-runner-controller-charts`, version 0.14.2.
They include the controller's four custom resource definitions and the upstream
scale-set RBAC templates. `LICENSE-ARC` is the upstream Apache 2.0 license,
including the copyright notice, from tag `gha-runner-scale-set-0.14.2`.

| Archive | SHA256 |
| --- | --- |
| gha-runner-scale-set-controller-0.14.2.tgz | 222763b7edbe57eabe626cda09bb58040ed9c70471d32aab650c8e6825a3d8e7 |
| gha-runner-scale-set-0.14.2.tgz | 1a2d104e55486cad373a9c33f3cefd0b268cd567743e57ea5da8e1ddf75e0cc0 |

The OCI manifest digests are `sha256:3081ba15c41f0aa791058dedd2a7406fece24c9aeaa94956c268e5099427a452`
and `sha256:579e3a1bdf4032b3c3de3e9b0880a4a6d3c1989a67c06010f680c1cc49524d11`, respectively.

The wrapper deploys a controller scoped to one company's worker namespace and
three scale sets. The compiler supplies digest-pinned images and the required
`kata-qemu-runtime-rs` runtime class. The stock runner bootstraps the engine's
tools with sudo inside its virtual machine. It has no host socket or host mount.
A missing Kata runtime prevents runner pods from starting; there is no fallback.
The company imports its own runner App key through the local secret store.

The wrapper's own templates wall off the shell scale set: an egress proxy, network
policies and an in-shell check (`templates/`, `files/`; bromigOS docs/lab-provision.md,
"Ghost shell walls"). The upstream archives are unchanged.
