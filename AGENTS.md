# AGENTS.md

Self-hosted virtual try-on. `server/`: headless Python GPU server (CatVTON try-on, flat-lay cut-out, Qwen vision model through llama.cpp). `android/`: the Kotlin/Compose app, which is the real UI. Package `uk.jimtec.fittingroom`, minSdk 29, targetSdk 36, compileSdk 37.

## Commands

- App: `cd android && ./gradlew :app:testDebugUnitTest :app:lintRelease :app:assembleRelease` (what CI runs)
- Server tests (no GPU or models needed): `python -m unittest discover -s server/tests`
- Server run: `python fittingroom.py --data <dir> --models <dir>` (add `--web` for the test browser UI)
- Models: `python download_models.py <dir>` (about 6.5 GB)
- More in [BUILDING.md](BUILDING.md) and [docs/guide.md](docs/guide.md)

## Conventions

- Branches: work on `development`; `main` only gets tested releases.
- The phone app is the UI. The server stays headless; `--web` is only for quick tests.
- Masking for try-on must stay CatVTON's own AutoMasker (DensePose plus two human-parsing models).
- Nothing leaves the user's machines: no cloud models, analytics or third-party requests.
- The app pins the server's self-signed certificate on first use (`data/Pinning.kt`). Don't weaken it to trust other certificates.
- No host-specific values in the repo: the default port is 8720, and real hosts, ports and paths stay out.
- Material You colours, system font, light/dark; most-used controls near the bottom of the screen.
- Keep README.md short. Setup goes in `docs/guide.md`, developer detail in BUILDING.md.

## Traps

- Renders are cached by photo and item id (`looks.combo`). Ids must never be reused, and anything that changes how an item is worn must call `forget_renders`. Bump `RENDER` when masking or framing changes.
- Database changes must work on existing databases: see `stop_id_reuse` in `server/app.py` and its test.
- Only `JobError` messages reach the phone; other exceptions stay in the server log.
- The root `.gitignore` must anchor `/data/` and `/models/`. An unanchored `data/` silently drops the app's Kotlin `data` package from git.
- Keep `mipmap-anydpi-v26`. Renaming it to `mipmap-anydpi` breaks aapt, despite the lint warning.
- Status-bar icons need `SystemBarStyle.auto` per app theme, with a forced-light override on the black camera screen.
- CameraX uses a ViewPort and UseCaseGroup so the saved photo matches the on-screen view; the clothing outline relies on that.
- `adb shell input text` into the passcode field can add an extra character on the emulator.
- CatVTON-derived files in `server/engine/` are non-commercial only. The try-on engine has to be replaced before any commercial use.
- Screenshots must use royalty-free people and clothes. The current ones are SDXL-generated (see NOTICE.md), run through the app on a fresh `--data` folder.
- Not yet tested on a real phone or with real clothes.
