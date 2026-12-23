# Contributing to FittingRoom

Thanks for helping! A few things to know first.

- **Bugs and ideas:** open an issue. Say whether it's the server or the app, your GPU, and your phone model. Don't attach photos of real people unless you have their permission.
- **Branches:** open pull requests against `development`. `main` only gets tested releases.
- **Checks:** the Android test, lint and release build, and `python -m unittest discover -s server/tests`, must pass. CI runs both. See [BUILDING.md](BUILDING.md).
- **Stays private:** photos and clothes stay on the user's own server. No cloud models, analytics or third-party requests, and the app must keep pinning the server's certificate.
- **Licences:** FittingRoom's own code is AGPL-3.0-or-later. Some files in `server/engine/` and the model weights have their own licences (see [NOTICE.md](NOTICE.md)); new third-party code or models need an entry there, and must allow redistribution.
- **Security issues:** please report them privately, see [SECURITY.md](SECURITY.md).
