# Project status – NHL 27 Savegame Editor

See also: [README](README.md) · [Changelog](CHANGELOG.md) · [Technical documentation](docs/TECHNICAL.md) · [Agent guide](AGENTS.md)

## Last Updated

2027-01-01

## Project Overview

A Windows desktop editor for NHL 27 Franchise Mode and Be a Pro saves (`DATA` + `INDEX`). It edits players, rosters, transfers,
contracts, staff, facilities, strategies, created teams, league-wide settings and the own pro of Be a Pro, and writes a verified copy
of the save into a new folder. Independent fan project, not affiliated with EA SPORTS or the NHL.

## Development Status

**Published / in development.** Public since 2026-12-08. The code in this repository is the same as the code
in the maintainer's working copy (checked 2027-01-01). Features are added on request of the maintainer and
released only after local checks; game confirmation follows by playing.

## Current Version

**1.5.0** (2027-01-01), [release](https://github.com/Bobic1983/nhl27-savegame-editor/releases/tag/v1.5.0) with
Windows ZIP (Python 3.12.10, Pillow 13.0.0 and zstandard 0.26.0 bundled, with their license texts).

## Technical Architecture

- Python 3.12, Tkinter GUI, Pillow for images, zstandard for packed game folders; no other dependencies.
- Own LZ4 decoder and exact-size encoder; own DB08 table parser with CRC-32/MPEG-2 header and data checksums.
- Own read-only reader for the game archives (pictures and lists of heads), no other tools or libraries needed.
- Staged editing → independent rebuild and re-decode of the whole save → output into a new folder with the
  original pair and a `verification.json` report.
- Display language layer: German internally, English translated at display time.

Details: [docs/TECHNICAL.md](docs/TECHNICAL.md).

## Project Structure

```
NHL Editor.bat           start script (bundled runtime, else pyw/pythonw)
editor/                  application code and data files (see docs/TECHNICAL.md, module map)
tools/nhl_db_schema.py   DB08 table parsing and CRC handling
portraits/catalog.csv    portrait ids + hashes (no images); portraits/png/ is empty, optional own pictures
teamlogos/png/           empty, optional own pictures
kopfbilder/              created by the editor: where each picture is in the game (no images, not in the repository)
diagnostics/nhl27-datenbank/  empty, optional game database supplied by the user (career stats before the franchise only)
saves/exporte/           default output location for exports
screenshots/             README images
docs/TECHNICAL.md        technical documentation
```

## Savegame Format Compatibility

| Item | Status |
|---|---|
| Game | NHL 27, Franchise Mode and Be a Pro |
| Platform | PC version: tested regularly. PS5: same format, used in earlier tests; needs a way to copy saves |
| Container | slot folder with `DATA` + `INDEX`, outer LZ4 frame with nested LZ4 streams |
| Layouts | 8, 10 and 11 inner streams (all known layouts). Others are refused |
| Franchise types | with a created team; with a standard NHL team since 1.1.2 |
| Slot | an edited save must go back into the slot it came from |
| Other versions/modes | NHL 25 code exists as legacy foundation, not offered in the interface. Roster files and other modes: not supported |

## Implemented Features

Players (bio, body data, ratings, X-Factors, potential, contract, portrait, 3D head and looks, commentary name, injuries, season stats, career display),
roster moves NHL ↔ farm team, facilities and budget, coaches (with style, portrait and 3D head) and scouts, page with all coaches and free scouts, team strategies with named tactics,
created-team identity (name, city, nickname, commentator name, logo), pictures from the game folder, list of all changes with undo, salary limit (league or one team) with
payroll totals, NHL salary rules (floor, maximum, minimum, rookie maximum, cap on/off), rookie fix, injury list, draft order after the lottery, saving/reapplying pending changes,
transfers of players, signing rights and draft picks, captain and alternates, adding injuries, records, Be a Pro (own pro and rosters), putting the save into the PC version,
English/German interface, check for a newer release. Which of these are confirmed in the game: [docs/TECHNICAL.md §7](docs/TECHNICAL.md#7-editable-data).

## Module Status

| Module | Status |
|---|---|
| Core load/export (`nhl27_profile`, `nhl_lz4*`, `tools/nhl_db_schema`) | stable, game-confirmed |
| Player fields and ratings (`nhl27_fields`, `nhl27_forms`, `nhl27_ratings`) | stable, game-confirmed; first limit moved, second limit set to the typed value (1.1.5) |
| Rosters (`nhl27_rosters`) | game-confirmed (load, simulate, draft) |
| Payroll / salary limit (`nhl27_payroll`, `nhl27_league_ui`) | maximum-salary mode game-confirmed; percentage mode removed |
| Salary rules (`nhl27_leaguerules`, `nhl27_rules_ui`) | game-confirmed; cap amount not editable |
| Growth table (`nhl27_growth`) | written with attribute edits; not game-confirmed |
| Facilities (`nhl27_arena`) | game-confirmed; team-store level locked |
| Staff (`nhl27_staff*`, `nhl27_coach_ui`, `nhl27_personnel_ui`) | game-confirmed, including training focus, style, portrait and 3D head; coaches without a contract: all values on their card and hiring them; contract years not checked yet |
| Free scouts (`nhl27_scouts`, `nhl27_free_scouts_ui`) | names and values game-confirmed, viewing only |
| X-Factors (`nhl27_xfactor*`) | game-confirmed (shown, kept over saving and reloading) |
| Appearance (`nhl27_head*`) | head, hair, eyebrows and beard game-confirmed; eye colour written the same way, not checked separately |
| Logos of created teams (`nhl27_logos`) | game-confirmed: fixed colours and team colours, in menus, on jersey and ice |
| Pictures from the game (`nhl27_gamefiles`, `nhl27_archives`) | all 22,064 pictures of game version 01.003.001 read; other versions not tested |
| Added portraits (`nhl27_portraits*`, `nhl27_bc3`) | portrait pack and own pictures game-confirmed in an unpacked game folder with Faceoff v0.70.2; packed game folders only tested locally |
| Changes page (`nhl27_changes*`, `nhl27_cells`) | locally tested |
| Commentary names (`nhl27_commentary`) | field game-confirmed; recorded names marked from the game's sound files, not checked by listening |
| Update check (`nhl27_update`) | reads the version number of the newest release, nothing else; can be switched off |
| Game date (`nhl27_gamedate`) | day of the last salary calculation or newest event of the save, at most a few days early; works without the game database since 1.4.0 |
| Strategies (`nhl27_strategy*`) | game-confirmed for a created team; standard team pending |
| Draft order (`nhl27_draft*`) | display in game confirmed; full draft pending |
| Rookies (`nhl27_rookies*`) | load and portraits confirmed; rule for borrowed English names (1.1.6) not yet |
| Stats (`nhl27_stats*`) | injuries/healing confirmed; season stat edits not confirmed; playoff lines (one per round) display only |
| Transfers (`nhl27_transfer_ui`, `nhl27_rosters`, `nhl27_draft`) | franchise: players, signing rights, draft picks and farm team players game-confirmed; Be a Pro: players game-confirmed, rights and picks not yet |
| Be a Pro (`nhl27_career`, `nhl27_pro_ui`) | attributes, traits, X-Factors, activities, likeability, purchases, money and points game-confirmed, skater and goalie; roster moves kept by the game but not shown there; season stats and the end of a purchase not yet |
| Captains and injuries | game-confirmed |
| Records (`nhl27_records*`) | career records and single game records of a team game-confirmed; season and rookie records not yet |
| Put into the game (`nhl27_install`) | used on the PC version; asks first, default answer No |
| Pending-change files (`nhl27_pending`) | locally tested |
| Language (`nhl27_i18n`, `nhl27_lang_en`) | released 1.1.0; some layout and number-format gaps |
| NHL 25 modules | legacy, not maintained, not in the interface |

## Recent Changes

- 1.5.0 – portrait pack and own pictures can be installed into the game.
- 1.4.0 – Be a Pro, transfers, captain and alternates, injuries, records, putting the save into the PC version.
- 1.3.1 – saves stored in two parts may grow, no more minutes of searching before that, clean team lists.
- 1.3.0 – page with all coaches and free scouts, style of coaches, recorded commentary names marked, check for updates.
- 1.2.0 – pictures from the own game, X-Factors, appearance, coach portraits and heads, logos of created teams, inputs count at once.
- 1.1.6 – commentary names, training focus of coaches, stats after finished playoffs, rookie origins for the whole class.
- 1.1.4 – edited attributes keep their values over the season changeover (skaters and goalies), goalie Poise fixed, −/+ buttons.
- 1.1.5 – edited attributes of drafted talents hold over the pre-season, coaches in off-season saves, window layout remembered.
- 1.1.3 – NHL salary rules, playoff stats, more nationalities, 10-stream saves, Pillow license in the download.
- 1.1.2 – franchises with a standard NHL team open; strategies follow the controlled team.
- 1.1.1 – strategies for the user's own franchise team; translation fixes.
- 1.1.0 – English interface.
- 1.0.0 – first public version.

Full list: [CHANGELOG.md](CHANGELOG.md).

## Known Issues

- Strategy changes for a standard NHL team are not yet confirmed in the game.
- Be a Pro: transfers, moving players up and down, changed season stats and the end of a purchase are not confirmed in the game.
- The stats list of the game shows save percentage and goals-against average of only one club for goalies with two clubs in one season (bug of the game).
- Season stat edits are not confirmed in the game; goalie games/wins/losses/OTL are locked.
- Team-store facility level is locked (every edited level crashed the game while simulating).
- Draft order: complete draft after a reorder not yet tested.
- English interface: German number format, some buttons cut off.
- A nationality code without a known name is shown as its number (seen: code 80).
- Export can stop when a save has no free space and its INDEX carries span metadata in an unknown pattern (none seen so far).
- The game must be restarted between loading different saves, otherwise it carries over data from the previous one.
- Release ZIPs up to 1.1.2 do not include Pillow's license text (included from 1.1.3, see [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md)).

## Open Tasks

- Game test: transfers and roster moves in Be a Pro.
- Game test: strategy change for a standard NHL team.
- Season-end statistics.
- Remaining deviations of the calculated overall rating for some older records.
- Name for nationality code 80.
- Salary cap amount: stored in the save, but changing it crashes the game on the changeover day; not editable.

## Paused Tasks

- **Percentage salary reduction:** removed after game crashes; only the maximum-salary mode remains.
- **Team-store level:** locked; a test of a complete row change as the game does it is pending.
- **Investment value** of facilities: not mapped in the save.

## Planned Features

None beyond the open tasks above. New features are decided by the maintainer.

## Dependencies

| Dependency | Version | Note |
|---|---|---|
| Python | 3.12+ (3.12.10 bundled) | with Tkinter |
| Pillow | ≥ 10 (13.0.0 bundled) | `requirements.txt` |
| zstandard | ≥ 0.22 (0.26.0 bundled) | `requirements.txt`, packed game folders only |

## Build & Test Status

- Release ZIP built from the maintainer's workspace (repository content + trimmed Python runtime + Pillow and its
  license). The SHA-256 of each ZIP is listed in its release notes; each ZIP is checked for game files before upload.
- Automated tests (private, need real saves): last full run 2027-01-01, 443 tests, all passed. Details: [docs/TECHNICAL.md §8](docs/TECHNICAL.md#8-tests).
- No CI in this repository.

## Development Decisions

- Copy-only export into a new folder, original pair saved alongside.
- `DATA` and `INDEX` are always handled as a pair.
- Checksums and decoder checks are never weakened; on doubt the export stops and writes nothing.
- A field becomes writable only after its mapping is proven; locks are lifted only on the maintainer's decision.
- No absolute table offsets; everything is located by structure and ids.
- Every changed DB08 table gets a new data CRC (missing CRC updates caused "save failed" and crashes).
- Roster moves never set line/position bits; the game assigns lines itself.
- Commentator names of created teams are limited to a list; the city audio follows automatically.
- Overall ratings are calculated from fitted formulas; the game lines up players by attributes.
- English interface is display-only, so both languages write identical saves.
- No game files (portraits, crests, database, archives) are published or linked.
- The editor reports updates but does not install them: Faceoff installs the editor itself, and two programs must not replace the same files.
- Going online is limited to the version number of the newest release.

## Next Steps

1. Game test of a strategy change for a standard NHL team.
2. Continue with the open tasks in the order chosen by the maintainer.
