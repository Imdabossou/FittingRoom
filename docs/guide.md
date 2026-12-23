# Setting up FittingRoom

FittingRoom has two parts: a server on your own computer that does the work on its GPU, and the Android app you use day to day.

## 1. The server

Needs a GPU with 8 GB of memory or more (tested on an AMD Radeon RX 7600M XT with ROCm), Python 3.12,
`openssl` and [llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server` on the `PATH`.

```sh
cd server
python3.12 -m venv .venv && . .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/rocm7.2 torch==2.14.1 torchvision==0.29.1   # NVIDIA: whl/cu130
pip install -r requirements.txt
pip install setuptools wheel ninja                 # needed to build detectron2 below
FORCE_CUDA=0 pip install --no-build-isolation "git+https://github.com/facebookresearch/detectron2.git"
pip install --no-build-isolation "git+https://github.com/facebookresearch/detectron2.git#subdirectory=projects/DensePose"
python download_models.py ~/fittingroom-models          # about 6.5 GB
python fittingroom.py --data ~/fittingroom-data --models ~/fittingroom-models
```

It prints its address, a passcode and a certificate fingerprint. `--port` changes the port (default
8720); `--web` also serves a simple browser UI for testing. On a computer with more than one GPU,
choose the right one with `HIP_VISIBLE_DEVICES` (AMD) or `CUDA_VISIBLE_DEVICES` (NVIDIA), and the GPU
llama.cpp uses with `--llm-device` (one of the names `llama-server --list-devices` prints).

## 2. The app

Install the APK from [Releases](../../../releases) on Android 10 or newer. Open it, enter the server's address and passcode, check the fingerprint matches, and sign in.

## Tips for good results

- **Your photo**: full length, facing the camera, arms a little away from your sides, fitted clothes,
  a plain wall. A phone propped at waist height with the 10-second timer works well.
- **Clothes**: flat and smoothed out, sleeves to the sides, on a plain background that contrasts with
  them (dark things on a light sheet, light things on a dark one), photographed from straight above.

## Privacy

The app talks only to your server, over HTTPS. The server makes its own certificate; the app shows its
fingerprint when you first connect and from then on trusts that certificate and nothing else. The
server is protected by a passcode. To choose your own, or to sign out every phone (say, one you lost),
change `passcode.txt` in the data folder and restart the server. Photos, clothes and looks are stored on the server only; deleting a
photo deletes every look made from it. No model is called over the internet.

## Known gaps

- Fit is not real: try-on shows how a garment looks on you, not whether your size fits.
- Text and numbers on clothes can come out garbled. A sleeveless top over a longer undershirt, with the
  arms held tight to the body, can leave ghostly arms; "New version" sometimes helps.
- Shoes and accessories are catalogued but can't be tried on.
- Jackets go over the top you have on in the photo; layering one garment over another you are trying on
  is not supported yet.
- Only reachable on your home network. Remote access needs a VPN to your home, for now.
- Tested on an emulator and against sample photos only, not yet on a real phone with real clothes.
