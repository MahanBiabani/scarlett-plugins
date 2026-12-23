# Scarlett Plugins

Verified plugins for [Scarlett](https://github.com/MahanBiabani/Scarlett).

## Install

Download a `.splugin` file from `dist/` and install it from Scarlett's settings.

## Submit

1. Fork this repository.
2. Add your plugin source to `plugins/<id>/` with `plugin.json` and `__init__.py`.
3. Run `python3 scripts/build.py --check`.
4. Open a pull request. Do not edit `dist/` or `index.json`.

Plugins run with full access to the user's computer. Every pull request is reviewed by a maintainer before merging.
