//! Which cards llama.cpp can run a model on, against whole machines made of files: the
//! same sysfs and pci.ids `bromigos hw` reads, through [`detect`].

use super::*;
use crate::hw::tests::{Mem, gpu};
use crate::hw::{PCI_IDS, detect};

const IDS: &str = "\
1002  Advanced Micro Devices, Inc. [AMD/ATI]
\t744c  Navi 31 [Radeon RX 7900 XT/7900 XTX/7900 GRE/7900M]
10de  NVIDIA Corporation
\t1004  GK110 [GeForce GTX 780]
\t1b80  GP104 [GeForce GTX 1080]
\t2f04  GB205 [GeForce RTX 5070]
1af4  Red Hat, Inc.
\t1050  Virtio 1.0 GPU
8086  Intel Corporation
\t0166  3rd Gen Core processor Graphics Controller
\t56a0  DG2 [Arc A770]
";

fn machine() -> Mem {
    Mem::default()
        .with(PCI_IDS, IDS)
        .with("/sys/class/dmi/id/chassis_type", "3\n")
        .with("/proc/cpuinfo", "vendor_id\t: AuthenticAMD\nflags\t: fpu\n")
}

fn one(id: &str, driver: &str) -> Detection {
    detect(&gpu(
        machine(),
        "0000:01:00.0",
        id,
        Some(driver),
        true,
        Some(("card0", &["DP-1"])),
    ))
}

fn slots(d: &Detection) -> Vec<(String, Ggml)> {
    llamacpp_gpus(d)
        .into_iter()
        .map(|(g, p)| (g.slot.clone(), p))
        .collect()
}

#[test]
fn supported_nvidia_turing_or_newer_runs_on_cuda() {
    let d = one("10de:2f04", "nvidia");
    assert_eq!(d.gpus[0].stack, Stack::NvidiaOpen);
    assert_eq!(llamacpp_gpu(&d.gpus[0]), Some(Ggml::Cuda));
    assert_eq!(slots(&d), vec![("0000:01:00.0".into(), Ggml::Cuda)]);
    assert_eq!(Ggml::Cuda.package(), "ggml-cuda");
}

#[test]
fn supported_amd_and_intel_run_on_vulkan() {
    for (id, driver) in [("1002:744c", "amdgpu"), ("8086:56a0", "xe")] {
        let d = one(id, driver);
        assert_eq!(llamacpp_gpu(&d.gpus[0]), Some(Ggml::Vulkan), "{id}");
    }
    assert_eq!(Ggml::Vulkan.package(), "ggml-vulkan");
}

#[test]
fn supported_cards_side_by_side_are_each_listed_in_slot_order() {
    let m = gpu(
        machine(),
        "0000:00:02.0",
        "8086:56a0",
        Some("i915"),
        true,
        Some(("card0", &["eDP-1"])),
    );
    let m = gpu(
        m,
        "0000:01:00.0",
        "10de:2f04",
        Some("nvidia"),
        false,
        Some(("card1", &[])),
    );
    assert_eq!(
        slots(&detect(&m)),
        vec![
            ("0000:00:02.0".into(), Ggml::Vulkan),
            ("0000:01:00.0".into(), Ggml::Cuda),
        ]
    );
}

#[test]
fn unsupported_cards_give_llama_cpp_no_gpu() {
    for (id, driver, stack) in [
        // Kepler and Pascal: no current CUDA driver packaged, nouveau here
        ("10de:1004", "nouveau", Stack::Nvidia470xx),
        ("10de:1b80", "nouveau", Stack::Nvidia580xx),
        // Ivy Bridge (Gen7): crocus, no Vulkan llama.cpp can use
        ("8086:0166", "i915", Stack::IntelCrocus),
        // a virtual machine's display
        ("1af4:1050", "virtio-pci", Stack::Virtual),
    ] {
        let d = one(id, driver);
        assert_eq!(d.gpus.len(), 1, "{id}");
        assert_eq!(d.gpus[0].stack, stack, "{id}");
        assert_eq!(llamacpp_gpu(&d.gpus[0]), None, "{id}");
        assert!(llamacpp_gpus(&d).is_empty(), "{id}");
    }
}

#[test]
fn unsupported_when_held_for_a_virtual_machine() {
    // bound to vfio-pci, or only reserved for it with driver_override
    let bound = one("10de:2f04", "vfio-pci");
    assert_eq!(llamacpp_gpu(&bound.gpus[0]), None);
    let reserved = detect(
        &gpu(
            machine(),
            "0000:01:00.0",
            "1002:744c",
            Some("amdgpu"),
            true,
            Some(("card0", &[])),
        )
        .with(
            "/sys/bus/pci/devices/0000:01:00.0/driver_override",
            "vfio-pci\n",
        ),
    );
    assert_eq!(
        reserved.gpus[0].driver_override.as_deref(),
        Some("vfio-pci")
    );
    assert!(llamacpp_gpus(&reserved).is_empty());
}

#[test]
fn no_gpu_at_all_gives_llama_cpp_none() {
    let d = detect(&machine());
    assert!(d.gpus.is_empty());
    assert!(llamacpp_gpus(&d).is_empty());
}
