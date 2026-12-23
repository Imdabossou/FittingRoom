# Building FittingRoom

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

## Building the app

You need JDK 21 and the Android SDK with platform 37.

```sh
cd android
./gradlew assembleDebug                      # app/build/outputs/apk/debug/app-debug.apk
./gradlew :app:testDebugUnitTest :app:lintRelease :app:assembleRelease   # what CI runs
```

## The server

Setting up the server from source is in the [setup guide](docs/guide.md#1-the-server). `--web` also serves a simple browser UI for testing. Its tests fake the models, so they need no GPU or downloads, only `httpx` on top of `requirements.txt`:

```sh
python -m unittest discover -s server/tests     # what CI runs
```

## Licences of the parts

Some files in `server/engine/` come from other projects and keep their own licences, and the model weights have theirs: see [NOTICE.md](NOTICE.md). The CatVTON-derived code is non-commercial only.


