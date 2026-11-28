# Tool Assembly Viewer

A 3D viewer for the shop's Fusion tool assemblies: each cutter in its holder, with part numbers, stickout and an exploded view. Works on phones and shop PCs.

Live site: https://jdotsimot.github.io/fusion-tool-libraries/

This `gh-pages` branch holds only the site. The Fusion library exports stay on `main`.

## Updating the tool data

The viewer reads `tools-data.json`, which is built from the Fusion library exports on this repo's `main` branch.

```
git clone https://github.com/jdotsimot/fusion-tool-libraries libs
python3 build_data.py libs tools-data.json
# then commit tools-data.json to gh-pages
```

`overrides.json` holds fixes applied on top of the Fusion libraries (for example the Ø.625 carbide drill's overall length) until they are fixed in Fusion itself.

You can also open any Fusion library `.json` straight from the page with **Open a Fusion library (.json)**; it stays on that computer and is not uploaded.
