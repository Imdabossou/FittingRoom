# Third-party code and models

## Code in this repository

| Files | From | Licence |
|---|---|---|
| `server/engine/catvton.py`, `server/engine/attn_processor.py` | [CatVTON](https://github.com/Zheng-Chong/CatVTON) pipeline, trimmed | CC BY-NC-SA 4.0 |
| `server/engine/automask/__init__.py` (masking rules) | CatVTON's AutoMasker | CC BY-NC-SA 4.0 |
| `server/engine/automask/schp/` | [Self-Correction Human Parsing](https://github.com/GoGoDuck912/Self-Correction-Human-Parsing) | MIT |

CC BY-NC-SA 4.0 forbids commercial use and is not compatible with the AGPL. These files are kept
separate and keep their own licence; the rest of the repository is AGPL-3.0-or-later. Before
FittingRoom is published or used commercially, the try-on engine must be replaced with one under a
compatible licence (for example [Leffa](https://github.com/franciszzj/Leffa), MIT).

## Libraries installed at set-up

detectron2 and DensePose (Apache 2.0), PyTorch (BSD), diffusers, transformers and accelerate
(Apache 2.0), FastAPI (MIT), OpenCV (Apache 2.0), llama.cpp (MIT). The Android app uses AndroidX,
Jetpack Compose and CameraX (Apache 2.0), OkHttp (Apache 2.0), Coil (Apache 2.0) and
kotlinx.serialization (Apache 2.0).

## Model weights (downloaded, not in this repository)

| Model | Licence |
|---|---|
| CatVTON attention weights, `zhengchong/CatVTON` | CC BY-NC-SA 4.0 (non-commercial) |
| Stable Diffusion 1.5 inpainting | CreativeML Open RAIL-M |
| `stabilityai/sd-vae-ft-mse` | MIT |
| DensePose R_50_FPN_s1x (Facebook model zoo) | Apache 2.0 |
| SCHP LIP and ATR checkpoints | MIT |
| Qwen3.5 9B (GGUF build by lmstudio-community) | Apache 2.0 |

## Screenshots

The people and clothes in `docs/screenshots/` are not real: they were generated locally with
Stable Diffusion XL (CreativeML Open RAIL++-M), then put through FittingRoom itself. They are not
photos of anyone, and contain no stock or shop images.
