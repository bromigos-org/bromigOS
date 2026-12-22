//! Which graphics cards llama.cpp can run a model on, and through which of ggml's GPU
//! plugins (docs/llama-cpp.md, "Where setup picks it"). This is detection only: it reads
//! what [`super::detect`] found and changes nothing. `crate::llamacpp` decides what setup
//! installs from it.
//!
//! - **CUDA** (`ggml-cuda`): an NVIDIA card on NVIDIA's current driver (Turing or newer,
//!   [`Stack::NvidiaOpen`]).
//! - **Vulkan** (`ggml-vulkan`): AMD on amdgpu, Intel Gen8 or newer (Mesa's RADV and ANV).
//! - **None**: older NVIDIA cards (no packaged CUDA driver), AMD/ATI on radeon and Intel
//!   before Gen8 (no Vulkan llama.cpp can use), a virtual machine's display, anything else,
//!   and any card held for a virtual machine (VFIO). llama.cpp runs on the CPU there.

use serde::Serialize;

use super::{Detection, Gpu, Stack, is_vfio};

/// ggml's GPU plugin for a card.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum Ggml {
    Cuda,
    Vulkan,
}

impl Ggml {
    /// The package that carries the plugin.
    pub fn package(self) -> &'static str {
        match self {
            Ggml::Cuda => "ggml-cuda",
            Ggml::Vulkan => "ggml-vulkan",
        }
    }
}

/// A card bound to VFIO, or reserved for it: a virtual machine's, not this system's.
fn held_for_vm(g: &Gpu) -> bool {
    g.driver.as_deref().is_some_and(is_vfio) || g.driver_override.as_deref().is_some_and(is_vfio)
}

/// The plugin llama.cpp would run a model on this card with; None when it can't use it.
pub fn llamacpp_gpu(g: &Gpu) -> Option<Ggml> {
    if held_for_vm(g) {
        return None;
    }
    match g.stack {
        Stack::NvidiaOpen => Some(Ggml::Cuda),
        Stack::Amdgpu | Stack::Intel => Some(Ggml::Vulkan),
        Stack::Nvidia580xx
        | Stack::Nvidia470xx
        | Stack::NvidiaOld
        | Stack::Radeon
        | Stack::IntelCrocus
        | Stack::IntelI915
        | Stack::Virtual
        | Stack::Other => None,
    }
}

/// Every card on this machine llama.cpp can use, with its plugin, in detection order.
/// Empty: no GPU, or none it can use (the CPU then).
pub fn llamacpp_gpus(d: &Detection) -> Vec<(&Gpu, Ggml)> {
    d.gpus
        .iter()
        .filter_map(|g| llamacpp_gpu(g).map(|p| (g, p)))
        .collect()
}

#[cfg(test)]
mod tests;
