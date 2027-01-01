# Third-party notices

The source code in this repository is released under the [MIT License](LICENSE).
It has two runtime dependencies (Pillow and, for packed game folders only, zstandard). The Windows download on the Releases page also bundles a Python runtime.

| Component | Version in the download | Where | License |
|---|---|---|---|
| Python (CPython, embeddable, trimmed) | 3.12.10 | `runtime/python/` | [PSF License](https://docs.python.org/3/license.html), license text included as `runtime/python/LICENSE.txt` |
| Tcl/Tk (part of the Python runtime) | 8.6 | `runtime/python/tcl/` | Tcl/Tk license, included as `runtime/python/tcl/tk8.6/license.terms` |
| Pillow | 13.0.0 | `tools/portrait-python/PIL/` | [MIT-CMU (HPND)](https://github.com/python-pillow/Pillow/blob/main/LICENSE), license text (including the libraries bundled in Pillow's binaries) included as `tools/portrait-python/PIL-LICENSE.txt` |
| python-zstandard (with the zstd library) | 0.26.0 | `tools/portrait-python/zstandard/` | [BSD-3-Clause](https://github.com/indygreg/python-zstandard/blob/main/LICENSE), license text included as `tools/portrait-python/zstandard-LICENSE.txt` |

> [!NOTE]
> Release ZIPs up to and including 1.1.2 do not contain Pillow's license text. It applies all the same and is
> linked above. From 1.1.3 on the download includes it as `tools/portrait-python/PIL-LICENSE.txt`.

## Algorithms and formats

- `editor/nhl_lz4.py` and `editor/nhl_lz4_exact.py` are independent implementations of the
  [LZ4 frame and block format](https://github.com/lz4/lz4/tree/dev/doc). No LZ4 library code is included.

- `editor/nhl27_archives.py` is our own reader for the archives of the game. The layout was worked out with the help of the
  public tool nhl27-ps5-extractor by lerrel129; none of its code is included.
- `editor/nhl27_packed.py` is our own reader for packed game folders, written after the description of the layout in the source of
  [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff).

## Game content

No content from NHL 27 or any other EA SPORTS game is included: no portraits, logos, crests, audio, game
database or game archives. The editor *displays* pictures from your own copy of the
game, if you have one, and does not copy them (see [README](README.md#pictures-from-your-game)).

The data files in `editor/` and `portraits/` contain only what the editor needs to read and write saves:
team, logo, head, commentator and player commentary name IDs with their display names, portrait IDs with the matching player name and birth
year, portrait file hashes, and rating formulas fitted from observed save values. They contain no images, sound
or game code.

NHL, the NHL Shield, team names and logos are trademarks of the National Hockey League and its teams.
EA SPORTS and NHL 27 are trademarks of Electronic Arts Inc. This project is not affiliated with any of them.
