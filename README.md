# <img src="docs/icon.png" width="36" align="top" alt=""> FittingRoom

**Try on your own clothes, on a photo of yourself, from your phone.**

Photograph your clothes, then see yourself wearing any combination. Everything runs on your own computer, so your photos never go to anyone else's server.

<p>
  <img src="docs/screenshots/dress.png" width="180" alt="A striped top and jeans tried on over a photo, with the clothes rails below">
  <img src="docs/screenshots/closet.png" width="180" alt="The closet: six cut-out clothes, each named with its colours">
  <img src="docs/screenshots/looks.png" width="180" alt="Saved looks in the dark theme">
  <img src="docs/screenshots/suggest.png" width="180" alt="Outfit suggestions for work in cold weather, in the dark theme">
</p>

> **Early access (0.x).** It works, but it's a first version. See the [known gaps](docs/guide.md#known-gaps).

## Features

- **Build your closet**: lay a piece of clothing flat, snap it, and it's cut out and named for you ("Grey striped cardigan")
- **Dress up**: pick a top, bottoms or a dress and see yourself wearing them
- **Outfit ideas**: choose the occasion and the weather, and it suggests outfits, favouring things you wear less
- **Save your looks** and keep track of what you wore
- **Private by design**: runs on your own GPU, with no cloud services
- **Matches your phone's colours** and light or dark theme

## Install

FittingRoom needs two things:

1. **A server on your own computer** with a GPU with 8 GB of video memory or more. It does the try-on and naming.
2. **The Android app** (Android 10 or newer), from [Releases](../../releases).

The [setup guide](docs/guide.md) walks through both, with tips for good photos.

## Licence

FittingRoom's own code is under the [GNU AGPL v3 or later](LICENSE). Some parts and the AI models keep their own licences, listed in [NOTICE.md](NOTICE.md). In particular, CatVTON is for **non-commercial use only**.

Want to build it yourself? See [BUILDING.md](BUILDING.md).
