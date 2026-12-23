"""Fetch the model weights the server needs into one folder (about 6.5 GB).

    python download_models.py ~/fittingroom-models
"""
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

out = Path(sys.argv[1] if len(sys.argv) > 1 else "models").expanduser()
out.mkdir(parents=True, exist_ok=True)

# Every download is pinned to the version FittingRoom was tested with: some of these files are pickles,
# which can run code when loaded, so a changed upload must not be picked up unnoticed.

# Try-on: CatVTON attention weights + its AutoMasker (DensePose, SCHP), on Stable Diffusion inpainting
snapshot_download("zhengchong/CatVTON", revision="2969fcf85fe62f2036605716f0b56f0b81d01d79", local_dir=out / "catvton",
                  allow_patterns=["mix-48k-1024/*", "DensePose/*", "SCHP/*"])
snapshot_download("booksforcharlie/stable-diffusion-inpainting", revision="d260cf3646fe94c6d5d70820b77512f836d7cce2", local_dir=out / "sd-inpaint",
                  allow_patterns=["unet/config.json", "unet/diffusion_pytorch_model.bin", "scheduler/*", "model_index.json"])
snapshot_download("stabilityai/sd-vae-ft-mse", revision="31f26fdeee1355a5c34592e401dd41e45d25a493",
                  local_dir=out / "sd-vae-ft-mse", allow_patterns=["*.json", "*.safetensors"])
# Naming clothes and suggesting outfits: Qwen3.5 9B with its vision projector, for llama.cpp
for f in ("Qwen3.5-9B-Q4_K_M.gguf", "mmproj-Qwen3.5-9B-BF16.gguf"):
    hf_hub_download("lmstudio-community/Qwen3.5-9B-GGUF", f, revision="1379f25c6b505a3fc737bd7818cb09389cf807c1", local_dir=out)
q = out / "qwen.gguf"
if not q.exists():
    q.symlink_to("Qwen3.5-9B-Q4_K_M.gguf")

# The inpainting UNet is only published as a pickle: convert it once to safetensors.
unet = out / "sd-inpaint" / "unet"
if (unet / "diffusion_pytorch_model.bin").exists() and not (unet / "diffusion_pytorch_model.safetensors").exists():
    import torch
    from safetensors.torch import save_file
    sd = torch.load(unet / "diffusion_pytorch_model.bin", map_location="cpu", weights_only=True)
    save_file({k: v.contiguous() for k, v in sd.items()}, unet / "diffusion_pytorch_model.safetensors")
    (unet / "diffusion_pytorch_model.bin").unlink()
print("Models are in", out)
