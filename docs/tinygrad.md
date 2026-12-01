# tinygrad: where it could help bromigOS

tinygrad is a small machine-learning library in Python, made by the tiny corp. It runs
models on NVIDIA, AMD and Apple graphics cards and on the processor. This page is a short
study of whether bromigOS should use it. It answers yes or no for each use we looked at.

**Nothing here is built.** bromigOS doesn't ship or run tinygrad today. This page records
a study from 2026-12-01, so the next person doesn't have to start again.

## The answer

| Use | Answer | In one line |
|---|---|---|
| Small models on the desktop, such as VECTOR's brain | No | llama.cpp and Ollama already do it, with far more models |
| AMD cards without ROCm | No | llama.cpp on Vulkan already needs no ROCm |
| A small install | No, for now | Its package is small, but no smaller install was measured |
| Supporting a tinybox | No special support | The lab already handles Linux boxes with GPUs; a real tinybox wasn't tried |

VECTOR is the desktop's AI assistant, with a voice. The lab is your homelab, as
`bromigos lab` sees it ([lab.md](lab.md)). ROCm is AMD's own compute stack, its answer
to NVIDIA's CUDA.

Look again if one of these changes:

- a model bromigOS wants runs on tinygrad and not on llama.cpp, Ollama, vLLM or MLX;
- llama.cpp's Vulkan backend stops working well on AMD cards;
- someone asks for a tinybox in their lab and it doesn't fit the steps below.

## What was checked

The facts about tinygrad come from its release 0.14.0, the newest on PyPI on 2026-12-01.
The wheel was downloaded and its code read. Its project page on GitHub and the tiny
corp's website couldn't be reached from the machine that did the study. So anything taken
from them is marked **Unverified**.

On that machine, tinygrad ran a 512 by 512 matrix product on the processor:

- `import tinygrad` took 0.17 seconds;
- the first run took 1.3 seconds, most of it compiling;
- the same product again took 0.09 seconds.

It wasn't run on a graphics card, and no language model was run. The study machine had
no graphics card and couldn't download model weights.

## Each use

### Small models on the desktop

VECTOR's brain runs a local model through Ollama or llama.cpp when the GPU has room
([PLAN.md](PLAN.md#vector-without-a-homelab)). The model catalogue recommends a model only
when bromigOS drives its runtime
([lab-models.md](lab-models.md#only-what-bromigos-runs)).

tinygrad 0.14.0 has its own chat program, `python -m tinygrad.llm`. Its `--serve` option
starts a server that speaks the OpenAI API, as llama.cpp's does. It reads GGUF files,
the format llama.cpp uses. But it's much narrower:

- It knows a few model families: Llama, Qwen3 and Qwen3.5, GLM-4 MoE and Kimi Linear.
  Its built-in list is Llama 3.1 and 3.2, Qwen3 and Qwen3.5.
- It reads only some of GGUF's ways of packing weights.
- Its server answers one request at a time. llama.cpp and Ollama serve several.

It can also read ONNX files, through `tinygrad.nn.onnx`. VECTOR hears with NVIDIA's
Parakeet model as an ONNX file ([ASSETS.md](ASSETS.md)). Unverified: whether tinygrad
runs that file, and how fast, wasn't tested.

**Answer: no.** It would be a second runtime for fewer models. The catalogue would mark
most models `needs support` on it.

### AMD cards without ROCm

This is where tinygrad is most interesting. Its AMD backend talks to the Linux kernel's
`amdgpu` driver directly, through `/dev/kfd`. It doesn't need ROCm's runtime. To compile
its programs it uses one of these, the first that works:

- ROCm's compiler library, `comgr`, if it's installed;
- the system's LLVM library;
- `hipcc`, part of ROCm.

Unverified: Mesa's AMD drivers are built on LLVM, so the library is likely there already,
but whether Arch Linux's `mesa` package pulls in LLVM's library wasn't checked. The study
machine runs Ubuntu.

So on an AMD card it can run with no ROCm at all. It also has a driver of its own, which
unbinds the card from the kernel's driver. That's for machines that do nothing else, not a
desktop.

But bromigOS already runs language models on AMD cards without ROCm:

- The `bromigos-lab` package names `llama-cpp` and `ggml-vulkan`, "llama.cpp on AMD and
  Intel graphics (Vulkan)", as optional dependencies
  ([its PKGBUILD](../packaging/bromigos-lab/PKGBUILD)).
- The Vulkan driver for AMD cards, `vulkan-radeon`, is in the packages bromigOS installs
  for every AMD card from GCN on ([hardware.md](hardware.md#gpus)).
- No bromigOS package depends on ROCm. A search of `packaging/` for "rocm" finds nothing.

The programs the lab runs that would want ROCm on AMD are PyTorch programs, such as
ComfyUI ([activity.md](activity.md#which-comfyuis)). bromigOS doesn't package them, so how
they get ROCm is up to the lab. tinygrad can't run them. It has a PyTorch-like
interface, not PyTorch.

**Answer: no.** For language models, Vulkan already avoids ROCm. For everything else,
tinygrad would mean rewriting the program.

### A small install

The tinygrad 0.14.0 wheel is 2.7 MB, and 17 MB unpacked. It needs Python 3.11 or newer
and no other Python package. To run on the processor it calls `clang` to compile. To run
on a graphics card it needs that card's kernel driver and one compiler library, such as
LLVM.

For language models bromigOS uses llama.cpp. The desktop installer doesn't ask for it:
its package list
([archinstall.json](../iso/profile/airootfs/usr/local/share/bromigos-iso/archinstall.json))
doesn't name `llama-cpp` or a `ggml-` package, and no bromigOS PKGBUILD depends on them.
bromigos-lab names `llama-cpp`, with `ggml-vulkan` or `ggml-cuda`, only as optional
dependencies ([bromigos-lab's PKGBUILD](../packaging/bromigos-lab/PKGBUILD)). For a GGUF
file both can read, the weights cost the same on either. tinygrad reads fewer of GGUF's
ways of packing weights, so some files work only with llama.cpp.

Unverified: whether a full tinygrad install is smaller than that. Nobody measured the two
side by side, with Python, `clang` or LLVM and a graphics card's compiler library on
tinygrad's side. On a desktop most of those are likely there already; on a small medium,
such as Field Kit, the rescue USB stick ([fieldkit.md](fieldkit.md)), they might not be.

Some models overlap. The model catalogue
([models.toml](../homelab/share/lab/models.toml)) has Qwen3.5 models, such as Qwen3.5-4B
and Qwen3.5-9B, as GGUF files for llama.cpp, and Qwen3.5 is in tinygrad's built-in list.
Unverified: whether tinygrad runs those files, at the catalogue's packing, wasn't tested.

**Answer: no, for now.** Nobody measured a size gain, so there's no reason yet to add a
second runtime for the models both could run.

### Supporting a tinybox

A tinybox is the tiny corp's ready-made deep-learning computer: one box with several
graphics cards. Unverified: there are AMD and NVIDIA models, and they ship with Ubuntu.
tinygrad itself only knows one thing about it: on a
tinybox it keeps its downloads on the box's RAID array.

To the lab, a tinybox is a Linux machine with GPUs:

- `bromigos lab provision` already sets up a Linux box running Ubuntu over SSH
  ([lab-provision.md](lab-provision.md#targets-and-presets)).
- The model planner already plans for several consumer cards in one machine, such as
  `4x24` ([lab-models.md](lab-models.md#setups)).
- The GPUs card reads a lab's GPUs from a `gpus` source, from DCGM (NVIDIA's monitoring
  service) or from the media server ([lab.md](lab.md)). Unverified: whether that covers a
  tinybox with AMD cards wasn't checked.

**Answer: no special support.** The steps above already cover a Linux box with several
GPUs, so there's nothing tinybox-specific to add. Unverified: nobody has run them on a
real tinybox. If someone does, fix whatever doesn't fit then.

## Its licence

tinygrad is under the MIT licence, copyright the tiny corp. That's the same licence as
half of bromigOS's own `MIT OR Apache-2.0`. Nothing in it would stop bromigOS packaging or
using it.

## What it can't do

- It can't run PyTorch programs, such as ComfyUI.
- It runs fewer language models than llama.cpp, Ollama, vLLM or MLX.
- It has no Vulkan backend of its own. On Intel graphics it would need OpenCL, or its
  WebGPU backend, which needs Google's Dawn library.
- Its programs compile the first time they run, so the first answer is slow.
- It changes fast. Release 0.14.0 refuses settings that older releases accepted, such as
  `CPU=1`.
