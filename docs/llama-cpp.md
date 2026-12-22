# llama.cpp: local models on this computer

bromigOS can serve local models with [llama.cpp](https://github.com/ggml-org/llama.cpp)'s
`llama-server`, managed end to end: setup installs it, starts it, points VECTOR at it, and
`bromigos lab models` loads and unloads its models. Ollama stays the other choice. The
lab's shared models stay on vLLM ([lab-models.md](lab-models.md)).

## Where setup picks it

`bromigos setup vector` reads the machine (`bromigos hw`'s detection; `crate::llamacpp`)
and puts the better local server first:

| This machine | Pick | Installed |
|---|---|---|
| No GPU a model can use (a VM's display, a server's BMC, an NVIDIA card too old for CUDA) | llama.cpp on the CPU | `llama-cpp` |
| AMD (amdgpu) or Intel (Gen8 or newer) graphics | llama.cpp through Vulkan | `llama-cpp`, `ggml-vulkan` |
| One NVIDIA card (Turing or newer), a hybrid laptop's included | llama.cpp with CUDA | `llama-cpp`, `ggml-cuda` |
| Two or more NVIDIA cards | Ollama, which spreads one model over them | `ollama` |

A GPU held for a virtual machine (VFIO) doesn't count. Which cards llama.cpp can use, and
through which plugin, is part of the hardware detection (`crate::hw::compute`): CUDA for
NVIDIA Turing or newer, Vulkan for amdgpu and Intel Gen8 or newer, none for the rest.
Unattended:
`bromigos setup vector --vector llamacpp [--model NAME]`.

## What setup does

For the `llamacpp` answer, setup:

1. installs what is missing with `sudo pacman -S --needed` (it asks, unless the run is
   unattended). These are Arch's own packages. `llama-cpp` has `llama-server`; ggml's GPU
   support is a plugin that llama-server loads when it is installed (`ggml-vulkan`,
   `ggml-cuda`; `ggml-hip` works too, by hand);
2. turns on the packaged user unit, `systemctl --user enable --now llama-server.service`.
   Arch's unit is sandboxed and listens on `127.0.0.1:8080`. Its settings, as
   `LLAMA_ARG_*` variables, go in `~/.config/llama/server/environment.conf`;
3. adds a `llamacpp` source named `this-computer` (`http://127.0.0.1:8080`) to
   `~/.config/bromigos/homelab.toml`, unless one already points there;
4. sets VECTOR's `[llm] base_url` to `http://localhost:8080/v1`, with the model you named.

Started with no model, `llama-server` is a router: the GGUF models in its cache, each
loaded on request and unloaded with no restart.

## Models

- **Get one** into llama.cpp's cache, the one the router reads:
  `llama-cli -hf ggml-org/gemma-3-4b-it-GGUF -n 1 -p hi` downloads it and answers once.
- **See them**: `bromigos lab models` lists each with its state (loaded, unloaded, loading,
  sleeping, downloading).
- **Load or unload**: `bromigos lab models load NAME`, `bromigos lab models unload NAME`.
  A request for a model that isn't loaded loads it first.
- **VECTOR's model**: the name you gave setup (`--model`), or `bromigos setup vector` again.

The lab model catalog ([lab-models.md](lab-models.md)) says which models fit which GPU.

## Check and fix

- `systemctl --user status llama-server` and `journalctl --user -u llama-server`.
- `curl -s localhost:8080/models` lists the router's models.
- A GPU that isn't used: its plugin missing (`pacman -Q ggml-vulkan` or `ggml-cuda`). The
  start log names the backends it loaded.
- Another server on port 8080: set `LLAMA_ARG_PORT` in the environment file, then
  `bromigos setup vector` with that URL as an OpenAI-compatible server.
