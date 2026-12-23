# NHL 27 Savegame Editor

A Windows editor for **NHL 27 Franchise Mode** save files. Change players, rosters, contracts,
created teams and a few league-wide settings, then load the edited save in the game.

**Current version:** [1.1.6](../../releases/latest) · [Changelog](CHANGELOG.md) · [Project status](PROJECT_STATUS.md) ·
[Technical documentation](docs/TECHNICAL.md)

> [!WARNING]
> **Use at your own risk.** This is a hobby project, not an official tool. A broken save can crash
> the game or ruin a franchise. Always keep a copy of your original save.

> [!NOTE]
> This is an independent fan project. It is not made, endorsed or supported by Electronic Arts, EA SPORTS,
> the NHL, the NHLPA or Sony Interactive Entertainment. All trademarks belong to their owners.
> No game files are included in this repository or in the download.

![Player view](screenshots/players.png)

## Which saves work

- **NHL 27 on PC** – saves from the PC version ([nhl27-pc-rc3-plus](https://github.com/Bobic1983/nhl27-pc-rc3-plus),
  based on Matus Riedl's work). This is where the editor is tested.
- **NHL 27 on PS5** – the save format is the same, but only if you can copy save files off and back onto your
  console. That needs extra tools and a modified console and is not covered here.

Only **Franchise Mode** saves are supported (a save slot folder such as `BeAGM1` with the two files `DATA` and
`INDEX`). Other game modes, roster files and other NHL versions are not supported. Saves with an unknown internal
layout are refused before anything is written. Details: [Savegame format compatibility](PROJECT_STATUS.md#savegame-format-compatibility).

The interface is available in **English and German**. It starts in the language of your Windows; the button at
the top switches it (takes effect after a restart).

## What you can edit

| Area | Examples |
|---|---|
| Players | name, jersey number, nationality, birthday, birthplace, height, weight, shooting hand, all ratings, potential, contract and salary, portrait, commentary name, injuries, season stats |
| Teams | move players between NHL team and farm team, budget and arena facilities, staff (coaches with training focus, scouts), team strategies, name, city, nickname, commentator name and crest of **created** teams |
| League | salary limit for all players or one team, NHL salary rules (floor, maximum, minimum, rookie maximum, cap on/off), rookie fix (faces, nations, birthplaces), injury list, draft order |

Changes are collected first and only written when you press **Save**. You can also save the list of pending
changes to a file and apply it again to another copy of the same save.
Fields whose effect is not yet confirmed in the game are locked or marked in the editor.

![Team view](screenshots/team.png)

## Team strategies

All strategy pages of the game in one view: team strategy, every forward line, defense pair, power play and
penalty kill unit. Save your settings as named tactics and switch between them with one click.
Strategies can be changed for **the team you control** in your franchise; the game keeps them no matter which
coach you have. Needs the optional game database (see below).

![Team strategies](screenshots/strategies.png)

## Believable rookies

The game fills every draft class with generated players: no face, no birthplace, and sometimes a nation that
does not fit the name at all. **Make rookies believable** fixes that in one go:

- gives the best prospects a portrait the game ships but nobody in your save uses (same nation where possible),
- corrects clearly wrong nations in the whole draft class (for example English names from Denmark or Poland) and
  fills in a real birthplace from that country,
- optionally also gives a face to the draft prospects that came with the game but have no picture.

You see a preview first, can reroll it, and nothing is written until you save.

![Rookies](screenshots/rookies.png)

## Draft order

After the draft lottery you can reorder the picks of a round, for example the worst team first without a
lottery. Pick numbers stay; only the teams on them swap. The new order is shown in the game; the draft itself
has not been fully tested yet. Needs the optional game database (see below).

![Draft order](screenshots/league.png)

## How saving works – please read

A save consists of **two files that belong together: `DATA` and `INDEX`**. They are in a folder named
after the save slot, for example `BeAGM1`.

1. Copy the slot folder somewhere safe (backup).
2. In the editor: **Open file** → choose the `DATA` file.
3. Make your changes, then press **Save**. The editor **never overwrites your save**. It creates
   a new folder with a new `DATA` + `INDEX` and puts a copy of your original files next to them.
4. Copy the new `DATA` **and** `INDEX` back into **the same slot folder they came from**.

> [!IMPORTANT]
> **Stay in the same slot.** A save edited from `BeAGM1` must go back into `BeAGM1`.
> Moved into another slot, the game will not load it. Always copy both files together.

5. Restart the game completely before loading the edited save. Without a restart the game may keep
   data from the save you loaded before.

If a save is too full or has an unknown layout, the editor stops with a message and writes nothing.

### What the output folder contains

| File | Meaning |
|---|---|
| `DATA`, `INDEX` | the edited save – copy both into the slot folder |
| `original/DATA`, `original/INDEX` | an untouched copy of the files you opened |
| `verification.json` | what was changed and which checks passed (checksums, SHA-256 of all files) |
| `LESEN.txt` | short reminder (German): same slot, both files together |

### Restoring a save

Something went wrong in the game? Copy `original/DATA` and `original/INDEX` from the output folder (or your own
backup) back into the slot folder, restart the game and load again. Always restore both files together.

![Roster view](screenshots/roster.png)

## Installation

### System requirements

- Windows 10 or 11, 64-bit
- About 70 MB of disk space for the unpacked download
- From source only: Python 3.12 or newer with Tkinter, and Pillow 10 or newer

**Easy way:** download the ZIP from [Releases](../../releases), unpack it and double-click
`NHL Editor.bat`. Python and Pillow are included, nothing else to install.

**From source:** install [Python 3.12](https://www.python.org/) or newer, then run

```
pip install -r requirements.txt
pythonw editor\nhl_editor.py
```

## Portraits, crests and game database (optional)

The editor itself is complete without them, but then you see no player photos or team crests, and the
draft order and team strategy pages are not available.
These files come from the game itself and are therefore **not part of this repository or the download**.

We do not provide these files. If you want them, extract them from **your own copy of the game** with the
usual community tools for NHL 27 and place them like this inside the editor folder:

- `portraits/png/<portrait id>.png` – player portraits
- `teamlogos/png/t<logo no.>.png` – team crests
- `diagnostics/nhl27-datenbank/nhl_game.db` and `nhl_game-meta.xml` – the game database (needed for draft order, strategies and ages by game date)

`portraits/catalog.csv` in this repository only lists portrait IDs and file hashes, no images.

## Known limitations

- Tested on the PC version of NHL 27. PS5 saves use the same format but are not tested regularly.
- Season stats can be edited, but this is **not yet confirmed in the game**. Career stats are display only.
  Goalie games, wins and losses are locked.
- The **team store level** cannot be changed: every edited level made the game crash while simulating.
- Strategy changes for a **standard NHL team** (not a created team) are not yet confirmed in the game.
- After reordering draft picks, the order is shown in the game; a complete draft has not been tested yet.
- In the English interface numbers still use German formatting (`3.190`), and a few buttons may be cut off.
- Ages follow the in-game date only with the optional game database; without it your PC's date is used.
- The commentary name list is complete, but not every name has been checked for being spoken in the game.
- A very full save may not have room for the changes. The editor then stops and writes nothing.

More: [Known issues](PROJECT_STATUS.md#known-issues).

## Support

Found a bug or have a question? Open an [issue](../../issues). Please never attach save files that contain
personal data, and say which editor version you used.

## Credits

- **Matus Riedl** for making NHL 27 playable on PC ([Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff)).
- Save format research, editor and testing: Bobic1983, with a lot of help from AI assistants
  (Claude, Codex). Features were tried in the game wherever possible; risky fields stay locked.
- The download bundles Python and Pillow, see [third-party notices](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE) for the editor's own code. Bundled third-party components keep their own licenses
([third-party notices](THIRD_PARTY_NOTICES.md)).
