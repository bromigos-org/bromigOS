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
| A small install | No, for now | tinygrad is small, but nothing bromigOS runs needs it |
| VECTOR's hearing and voice | No | They already work, and nobody has tried them on tinygrad |
| Supporting a tinybox | No special support | A tinybox is a Linux box with GPUs, which the lab already handles |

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

**Answer: no.** It would be a second runtime for fewer models. The catalogue would mark
most models `needs support` on it.

### AMD cards without ROCm

This is where tinygrad is most interesting. Its AMD backend talks to the Linux kernel's
`amdgpu` driver directly, through `/dev/kfd`. It doesn't need ROCm's runtime. To compile
its programs it uses one of these, the first that works:

- ROCm's compiler library, `comgr`, if it's installed;
- the system's LLVM library, which Mesa already brings;
- `hipcc`, part of ROCm.

So on an AMD card it can run with no ROCm at all. It also has a driver of its own, which
unbinds the card from the kernel's driver. That's for machines that do nothing else, not a
desktop.

But bromigOS already runs language models on AMD cards without ROCm. The `bromigos-lab`
package names `llama-cpp` with `ggml-vulkan`, llama.cpp's Vulkan backend for AMD and
Intel graphics. Vulkan comes with Mesa, which every AMD desktop already has
([hardware.md](hardware.md)).

The things bromigOS runs on AMD that do need ROCm are PyTorch programs: ComfyUI and the
voice service. tinygrad can't run them. It has a PyTorch-like interface, not PyTorch.

**Answer: no.** For language models, Vulkan already avoids ROCm. For everything else,
tinygrad would mean rewriting the program.

### A small install

The tinygrad 0.14.0 wheel is 2.7 MB, and 17 MB unpacked. It needs Python 3.11 or newer
and no other Python package. To run on the processor it calls `clang` to compile. To run
on a graphics card it needs that card's kernel driver and one compiler library, such as
LLVM.

PyTorch with ROCm or CUDA is gigabytes. (Unverified: the exact size on Arch Linux wasn't
measured.) So tinygrad would be the smallest way to put a model on a machine, such as
Field Kit, the rescue USB stick ([fieldkit.md](fieldkit.md)).

**Answer: no, for now.** Small only matters for something we'd run on it, and nothing
bromigOS runs today has a tinygrad version.

### VECTOR's hearing and voice

VECTOR hears with NVIDIA's Parakeet model, as an ONNX file, and with Whisper. He speaks
with Kokoro or Qwen3-TTS ([ASSETS.md](ASSETS.md)). tinygrad can read ONNX files: it has
`tinygrad.nn.onnx`. Whether it runs Parakeet's int8 file, and how fast, wasn't tested.

**Answer: no.** VECTOR's hearing works today, and lives in his own repository. Changing
its runtime would need a measured gain first.

### Supporting a tinybox

A tinybox is the tiny corp's ready-made deep-learning computer: one box with several
graphics cards. Unverified: there are AMD and NVIDIA models, they ship with Ubuntu, and
they cost many thousands of dollars. tinygrad itself only knows one thing about it: on a
tinybox it keeps its downloads on the box's RAID array.

To the lab, a tinybox is a Linux machine with GPUs:

- `bromigos lab provision` already sets up a Linux box running Ubuntu over SSH
  ([lab-provision.md](lab-provision.md#targets-and-presets)).
- The model planner already plans for several consumer cards in one machine, such as
  `4x24` ([lab-models.md](lab-models.md#setups)).
- The GPUs card reads a lab's GPUs from a `gpus` source, from DCGM (NVIDIA's monitoring
  service) or from the media server ([lab.md](lab.md)). Unverified: whether that covers a
  tinybox with AMD cards wasn't checked.

**Answer: no special support.** It's an expensive box few users will own. If one turns
up, treat it as a Linux box with GPUs, and fix whatever doesn't fit then.

## Its licence

tinygrad is under the MIT licence, copyright the tiny corp. That's the same licence as
half of bromigOS's own `MIT OR Apache-2.0`. Nothing in it would stop bromigOS packaging or
using it.

## What it can't do

- It can't run PyTorch programs, such as ComfyUI or the voice service.
- It runs fewer language models than llama.cpp, Ollama, vLLM or MLX.
- It has no Vulkan backend of its own. On Intel graphics it would need OpenCL, or its
  WebGPU backend, which needs Google's Dawn library.
- Its programs compile the first time they run, so the first answer is slow.
- It changes fast. Release 0.14.0 refuses settings that older releases accepted, such as
  `CPU=1`.
