# Available Fantasy Crux illustrations

The full illustration library (958 Vivid Inked Adventure Comic images, with their indexes, prompts and editable player maps) now lives in the private repository [karask/fc-images-1](https://github.com/karask/fc-images-1). It moved there on 2027-01-01 to keep this repository small. Folder and file names are unchanged, so catalogue numbers still match.

This folder keeps only:

- The 57 images that the A4 Player's Handbook build uses. `player-handbook/a4/build/art.py` finds them by number as `available-images/*/originals/NNN-*.png`.
- GM-only art and notes (`originals/gm/`, `maps/*-gm.svg`, `cast-gm.md`, `adventure-art-plan.md`), until PR #22 moves them to the private GM material repository.

To use another library image in a build, copy it from fc-images-1 into the same folder here, for example `fc-images-1/301-400-scenery/originals/342-....png` to `available-images/301-400-scenery/originals/`.
