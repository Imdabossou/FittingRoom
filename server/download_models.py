"""Fetch the model weights the server needs into one folder (about 6.5 GB).

    python download_models.py ~/fittingroom-models
"""
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

out = Path(sys.argv[1] if len(sys.argv) > 1 else "models").expanduser()
out.mkdir(parents=True, exist_ok=True)

# Try-on: CatVTON attention weights + its AutoMasker (DensePose, SCHP), on Stable Diffusion inpainting
snapshot_download("zhengchong/CatVTON", local_dir=out / "catvton",
                  allow_patterns=["mix-48k-1024/*", "DensePose/*", "SCHP/*"])
snapshot_download("booksforcharlie/stable-diffusion-inpainting", local_dir=out / "sd-inpaint",
                  allow_patterns=["unet/config.json", "unet/diffusion_pytorch_model.bin", "scheduler/*", "model_index.json"])
snapshot_download("stabilityai/sd-vae-ft-mse", local_dir=out / "sd-vae-ft-mse", allow_patterns=["*.json", "*.safetensors"])
# Naming clothes and suggesting outfits: Qwen3.5 9B with its vision projector, for llama.cpp
hf_hub_download("lmstudio-community/Qwen3.5-9B-GGUF", "Qwen3.5-9B-Q4_K_M.gguf", local_dir=out)
hf_hub_download("lmstudio-community/Qwen3.5-9B-GGUF", "mmproj-Qwen3.5-9B-BF16.gguf", local_dir=out)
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
