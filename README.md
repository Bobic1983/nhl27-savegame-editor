# NHL 27 Savegame Editor

A Windows editor for **NHL 27 Franchise Mode** save files. Change players, rosters, contracts,
created teams and a few league-wide settings, then load the edited save in the game.

> [!WARNING]
> **Use at your own risk.** This is a hobby project, not an official tool. A broken save can crash
> the game or ruin a franchise. Always keep a copy of your original save.

> [!NOTE]
> Not affiliated with Electronic Arts, the NHL, the NHLPA or Sony Interactive Entertainment.
> No game files are included in this repository.

![Player view](screenshots/players.png)

## Which saves work

- **NHL 27 on PC** – saves from the PC version ([nhl27-pc-rc3-plus](https://github.com/Bobic1983/nhl27-pc-rc3-plus),
  based on Matus Riedl's work). This is where the editor is tested.
- **NHL 27 on PS5** – works too, but only if you can copy save files off and back onto your console.
  That needs extra tools and a modified console and is not covered here.

Only Franchise Mode saves are supported. The interface is available in **English and German**. It starts in
the language of your Windows; the button at the top switches it.

## What you can edit

| Area | Examples |
|---|---|
| Players | name, jersey number, nationality, birthday, birthplace, height, weight, shooting hand, all ratings, potential, contract and salary, portrait, injuries, season stats |
| Teams | move players between NHL team and farm team, budget and arena facilities, staff, team strategies, name, city, nickname, commentator name and crest of **created** teams |
| League | salary limit for all players, rookie fix (faces, nations, birthplaces), injury list, draft order |

Changes are collected first and only written when you press **Save**.
Fields whose effect is not yet confirmed in the game are locked or marked in the editor.

![Team view](screenshots/team.png)

## Team strategies

All strategy pages of the game in one view: team strategy, every forward line, defense pair, power play and
penalty kill unit. Save your settings as named tactics and switch between them with one click.
Strategies can be changed for **your own franchise team**; the game keeps them no matter which coach you have.

![Team strategies](screenshots/strategies.png)

## Believable rookies

The game fills every draft class with generated players: no face, no birthplace, and sometimes a nation that
does not fit the name at all. **Make rookies believable** fixes that in one go:

- gives the best prospects a portrait the game ships but nobody in your save uses (same nation where possible),
- corrects clearly wrong nations and fills in a real birthplace from that country,
- optionally also gives a face to the draft prospects that came with the game but have no picture.

You see a preview first, can reroll it, and nothing is written until you save.

![Rookies](screenshots/rookies.png)

## Draft order

After the draft lottery you can reorder the picks of a round, for example the worst team first without a
lottery. Pick numbers stay; only the teams on them swap. The new order is shown in the game; the draft itself
has not been fully tested yet.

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

![Roster view](screenshots/roster.png)

## Installation

**Easy way:** download the ZIP from [Releases](../../releases), unpack it and double-click
`NHL Editor.bat`. Python is included, nothing else to install.

**From source:** install [Python 3.12](https://www.python.org/) or newer, then run

```
pip install pillow
pythonw editor\nhl_editor.py
```

## Portraits, crests and game database (optional)

The editor works without them, but then you see no player photos or team crests, and the
draft order and team strategy pages are not available.
These files come from the game itself and are therefore not part of this repository.

We do not provide these files. If you want them, extract them from **your own copy of the game** with the
usual community tools for NHL 27 and place them like this inside the editor folder:

- `portraits/png/<portrait id>.png` – player portraits
- `teamlogos/png/t<logo no.>.png` – team crests
- `diagnostics/nhl27-datenbank/nhl_game.db` and `nhl_game-meta.xml` – the game database (needed for draft order and strategies)

## Credits

- **Matus Riedl** for making NHL 27 playable on PC ([Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff)).
- Save format research, editor and testing: Bobic1983, with a lot of help from AI assistants
  (Claude, Codex). Features were tried in the game wherever possible; risky fields stay locked.

## License

[MIT](LICENSE)
