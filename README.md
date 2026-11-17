<p align="center"><img src="docs/icon.png" alt="FittingRoom icon: a T-shirt on a hanger" width="112"></p>

# FittingRoom

Try on your own clothes, on a photo of yourself, from your phone. Everything runs on your own computer:
your photos never go to anyone else's server.

- **Closet**: lay a piece of clothing flat on a sheet or the floor, fit it inside the outline on the
  camera, and the server cuts it out and names it ("Grey striped cardigan", colours, season, warmth).
- **Dress**: pick a top, bottoms or a dress from the rails under a photo of you and see yourself
  wearing them. Each outfit's latest picture is kept, so going back to it is instant.
- **Suggest**: pick an occasion and the weather, and it proposes outfits from your closet, favouring
  things you wear less.
- **Looks**: save the outfits you like; mark what you wore.

> Early access (0.x). It works, but it is a first version: see [Known gaps](#known-gaps).

## How it works

Two parts:

| Part | What it is |
|---|---|
| `server/` | A Python server that does the work on your GPU: cutting clothes out of photos, virtual try-on, and naming clothes and suggesting outfits with a local vision-language model. No web UI by default. |
| `android/` | The Android app (Kotlin, Jetpack Compose) you use day to day. |

- **Try-on**: [CatVTON](https://arxiv.org/abs/2407.15886) on Stable Diffusion 1.5 inpainting, masked by
  CatVTON's own AutoMasker (DensePose body parts plus two human-parsing models). About 85 s per garment
  on an 8 GB laptop-class GPU; changing only the top reuses the finished bottoms.
- **Cutting out clothes**: a flat-lay photo is separated from its plain background using the camera
  outline as a hint (GrabCut seeded from a lighting-corrected background model), with checks that ask
  you to retake a photo when the item is too small, runs off the edge or blends into the background.
- **Naming and suggestions**: Qwen3.5 9B with vision, through llama.cpp. The try-on model and the
  language model take turns on the GPU, so 8 GB of video memory is enough for both.

## Privacy

The app talks only to your server, over HTTPS. The server makes its own certificate; the app shows its
fingerprint when you first connect and from then on trusts that certificate and nothing else. The
server is protected by a passcode. Photos, clothes and looks are stored on the server only; deleting a
photo deletes every look made from it. No model is called over the internet.

## Server

Needs a GPU with 8 GB of memory or more (tested on an AMD Radeon RX 7600M XT with ROCm), Python 3.12,
`openssl` and [llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server` on the `PATH`.

```sh
cd server
python3.12 -m venv .venv && . .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/rocm6.4 torch==2.9.1 torchvision==0.24.1   # or a CUDA build
pip install -r requirements.txt
FORCE_CUDA=0 pip install --no-build-isolation "git+https://github.com/facebookresearch/detectron2.git"
pip install --no-build-isolation "git+https://github.com/facebookresearch/detectron2.git#subdirectory=projects/DensePose"
python download_models.py ~/fittingroom-models          # about 6.5 GB
python fittingroom.py --data ~/fittingroom-data --models ~/fittingroom-models
```

It prints its address, a passcode and a certificate fingerprint. `--port` changes the port (default
8720); `--web` also serves a simple browser UI for testing. On a computer with more than one GPU,
choose the right one with `HIP_VISIBLE_DEVICES` (AMD) or `CUDA_VISIBLE_DEVICES` (NVIDIA), and the GPU
llama.cpp uses with `--llm-device` (one of the names `llama-server --list-devices` prints).

## Android app

Android 10 or newer. It follows your phone's colours (Material You) and light or dark mode, and the
controls you use most sit at the bottom of the screen.

```sh
cd android
./gradlew assembleDebug        # app/build/outputs/apk/debug/app-debug.apk
```

Open it, enter the server's address and passcode, check the fingerprint matches, and sign in.

Tips for good results:
- **Your photo**: full length, facing the camera, arms a little away from your sides, fitted clothes,
  a plain wall. A phone propped at waist height with the 10-second timer works well.
- **Clothes**: flat and smoothed out, sleeves to the sides, on a plain background that contrasts with
  them (dark things on a light sheet, light things on a dark one), photographed from straight above.

## Known gaps

- Fit is not real: try-on shows how a garment looks on you, not whether your size fits.
- Text and numbers on clothes can come out garbled. A sleeveless top over a longer undershirt, with the
  arms held tight to the body, can leave ghostly arms; "New version" sometimes helps.
- Shoes and accessories are catalogued but can't be tried on.
- Jackets go over the top you have on in the photo; layering one garment over another you are trying on
  is not supported yet.
- Only reachable on your home network. Remote access needs a VPN to your home, for now.
- Tested on an emulator and against sample photos only, not yet on a real phone with real clothes.

## Licence

FittingRoom's own code is under the [GNU AGPL v3 or later](LICENSE). Some files in `server/engine/`
come from other projects and keep their own licences, and the model weights have theirs: see
[NOTICE.md](NOTICE.md). In particular CatVTON is for **non-commercial use only**.
