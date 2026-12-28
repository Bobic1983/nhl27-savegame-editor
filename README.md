# NHL 27 Franchise Savegame Editor

A Windows editor for **NHL 27 Franchise Mode** saves. Change players, rosters, contracts, coaches,
created teams and a few league-wide settings, then load the edited franchise in the game.

**Current version:** [1.3.1](../../releases/latest) · [Changelog](CHANGELOG.md) · [Project status](PROJECT_STATUS.md) ·
[Technical documentation](docs/TECHNICAL.md)

> [!WARNING]
> **Use at your own risk.** This is a hobby project, not an official tool. A broken save can crash
> the game or ruin a franchise. Always keep a copy of your original save.

> [!NOTE]
> This is an independent fan project. It is not made, endorsed or supported by Electronic Arts, EA SPORTS,
> the NHL, the NHLPA or Sony Interactive Entertainment. All trademarks belong to their owners.
> No game files are included in this repository or in the download.

![Player view](screenshots/players.png)

## In short

1. **Open file …** → choose the `DATA` file of your franchise ([where are my saves?](#where-are-my-saves)).
2. Make your changes and press **Save**. The editor writes a **new folder**; your own save is not touched.
3. Copy the new `DATA` **and** `INDEX` into your save folder yourself, replacing the old ones, and restart the game.

You replace the files by hand on purpose, purely for safety: nothing happens to your franchise until you decide it, and
the original files are always kept. Step by step: [How saving works](#how-saving-works--please-read).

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
| Players | name, jersey number, nationality, birthday, birthplace, height, weight, shooting hand, all ratings, X-Factors, potential, contract and salary, portrait, 3D head, hair, eyes, eyebrows and beard, commentary name, injuries, season stats |
| Teams | move players between NHL team and farm team, budget and arena facilities, coaches (names, skills, training focus, style, portrait and 3D head), scouts, team strategies, name, city, nickname, commentator name and logo of **created** teams |
| Staff | all coaches of the league, also those without a contract, in one list; free scouts with all their skills (viewing only) |
| League | salary limit for all players or one team, NHL salary rules (floor, maximum, minimum, rookie maximum, cap on/off), rookie fix (faces, nations, birthplaces), injury list, draft order |

An input counts as soon as you type or click it, but nothing is written until you press **Save**. The page
**Changed** lists every change with its old and new value; each one can be taken back there. You can also save the
list of changes to a file and apply it again to another copy of the same save.
Fields whose effect is not yet confirmed in the game are locked or marked in the editor.

The screenshots on this page were taken without a game, so they show silhouettes and numbers instead of pictures from the game.

![X-Factors](screenshots/xfactors.png)

![Coaches](screenshots/coaches.png)

![Team view](screenshots/team.png)

## Team strategies

All strategy pages of the game in one view: team strategy, every forward line, defense pair, power play and
penalty kill unit. Save your settings as named tactics and switch between them with one click.
Strategies can be changed for **the team you control** in your franchise; the game keeps them no matter which
coach you have. Needs the optional [game database](#game-database-optional).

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
has not been fully tested yet. Needs the optional [game database](#game-database-optional).

![Draft order](screenshots/league.png)

## Where are my saves?

| Version | Folder |
|---|---|
| [nhl27-pc-rc3-plus](https://github.com/Bobic1983/nhl27-pc-rc3-plus) | `_SaveData\PPSA34063\` in the folder with `Play-NHL27.cmd` |
| [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff) | `_SaveData\PPSA34063\` in the folder with `Faceoff.exe` |

Every franchise has its own folder there: `BeAGM0` is franchise no. 1 in the game, `BeAGM1` is no. 2 and so on. Inside are the
two files you need, `DATA` and `INDEX`.

- `BeAGM12`, `BeAGM13` and `BeAGM14` are automatic backups of the game. It overwrites them again and again, so do not edit those.
- `Profile0` and `RosterCustom…` are not franchises and cannot be opened.
- `PPSA34063` is the ID of the game and may be different for another edition.

## How saving works – please read

A save consists of **two files that belong together: `DATA` and `INDEX`**. They are in a folder named
after the save slot, for example `BeAGM1`.

1. Copy the slot folder somewhere safe (backup).
2. In the editor: **Open file** → choose the `DATA` file.
3. Make your changes, then press **Save** and choose a name for the output folder. The editor **never overwrites your save**.
   It creates a new folder with a new `DATA` + `INDEX` and puts a copy of your original files next to them.
4. Close the game. Copy the new `DATA` **and** `INDEX` back into **the same slot folder they came from** and replace the old
   files. This step is done by hand for safety only, so that no click in the editor can damage your franchise.

> [!IMPORTANT]
> **Stay in the same slot.** A save edited from `BeAGM1` must go back into `BeAGM1`.
> Moved into another slot, the game will not load it. Always copy both files together.

5. Start the game again before loading the edited save. Without a restart the game may keep
   data from the save you loaded before.

If a save is too full or has an unknown layout, the editor stops with a message and writes nothing.

### What the output folder contains

| File | Meaning |
|---|---|
| `DATA`, `INDEX` | the edited save – copy both into the slot folder |
| `original/DATA`, `original/INDEX` | an untouched copy of the files you opened |
| `verification.json` | what was changed and which checks passed (checksums, SHA-256 of all files) |
| `LESEN.txt` | short reminder: same slot, both files together |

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

## Updates

The button with the version number at the top looks for a newer version and opens its page on GitHub. At the start the editor
does this by itself, at most once a day. Untick **at start** next to the button to switch that off.

- The editor only asks GitHub for the number of the newest version. It sends nothing about you, your PC or your saves. As with
  every web page, GitHub sees your IP address. This is the only thing the editor does on the internet.
- It never downloads or installs anything by itself.
- **With Faceoff:** Faceoff gets new versions of the editor by itself, see its Mods tab.
- **With the ZIP:** unpack the new version into a new folder. To keep your language and window settings, copy
  `editor/settings.json` from the old folder to the new one.

## Pictures from your game

The download contains **no pictures**. The editor shows portraits, crests, heads and X-Factor icons straight from
**your own copy of NHL 27**. It only reads there and never changes the game.

- **PC version:** open a save from the port's `_SaveData` folder. The editor then finds the game by itself (the port
  notes the game folder in `game_path.txt` on its first start).
- **Otherwise:** press **Select eboot.bin …** next to **Open file …** (or click the hint below a silhouette) and pick the file `eboot.bin` of your game. The folders `Data` and
  `Patch` must be next to it.

The first time, the editor looks up where each picture is. This takes up to a minute and is repeated only after a game
update. The list of places is kept in the folder `kopfbilder`; the pictures themselves are not copied. If the PC port
uses a mod folder (`KYTY_MOD_DIR`), its pictures are shown instead of the original ones.

Without the game everything can still be edited; you then see silhouettes, numbers and names instead of pictures. Portraits you
exported yourself (`portraits/png/<portrait id>.png`, or any folder chosen with the same button) and crests
(`teamlogos/png/t<logo no.>.png`) still work.

## Game database (optional)

Draft order, team strategies and ages by game date need the game's database. It comes from the game and is **not part of
this repository or the download**. If you want these pages, extract it from **your own copy of the game** and place both
files in the editor folder: `diagnostics/nhl27-datenbank/nhl_game.db` and `nhl_game-meta.xml`.

`portraits/catalog.csv` in this repository only lists portrait IDs and file hashes, no images.

## Known limitations

- Tested on the PC version of NHL 27. PS5 saves use the same format but are not tested regularly.
- Reading pictures was tested with one version of the game (01.003.001). If another version stores them differently, the
  editor says so and shows numbers instead.
- The game changes X-Factors by itself too, mainly between two seasons.
- Contract years of coaches and the eye colour of players are not yet checked in the game.
- Season stats can be edited, but this is **not yet confirmed in the game**. Career stats are display only.
  Goalie games, wins and losses are locked.
- The **team store level** cannot be changed: every edited level made the game crash while simulating.
- Strategy changes for a **standard NHL team** (not a created team) are not yet confirmed in the game.
- After reordering draft picks, the order is shown in the game; a complete draft has not been tested yet.
- In the English interface numbers still use German formatting (`3.190`), and a few buttons may be cut off.
- Ages follow the in-game date only with the optional game database; without it your PC's date is used.
- Only about 2,000 of the 16,309 commentary names are recorded in the game; the list marks them with ♪.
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
