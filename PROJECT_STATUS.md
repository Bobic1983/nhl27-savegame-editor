# Project status – NHL 27 Savegame Editor

See also: [README](README.md) · [Changelog](CHANGELOG.md) · [Technical documentation](docs/TECHNICAL.md) · [Agent guide](AGENTS.md)

## Last Updated

2026-12-09

## Project Overview

A Windows desktop editor for NHL 27 Franchise Mode saves (`DATA` + `INDEX`). It edits players, rosters,
contracts, staff, facilities, strategies, created teams and a few league-wide settings, and writes a verified copy
of the save into a new folder. Independent fan project, not affiliated with EA SPORTS or the NHL.

## Development Status

**Published / in development.** Public since 2026-12-08. The code in this repository is the same as the code
in the maintainer's working copy (checked 2026-12-09). Features are added on request of the maintainer and
released only after local checks; game confirmation follows by playing.

## Current Version

**1.1.2** (2026-12-08), [release](https://github.com/Bobic1983/nhl27-savegame-editor/releases/tag/v1.1.2) with
Windows ZIP (Python 3.12.10 and Pillow 13.0.0 bundled). Unreleased: documentation only.

## Technical Architecture

- Python 3.12, Tkinter GUI, Pillow for images; no other dependencies.
- Own LZ4 decoder and exact-size encoder; own DB08 table parser with CRC-32/MPEG-2 header and data checksums.
- Staged editing → independent rebuild and re-decode of the whole save → output into a new folder with the
  original pair and a `verification.json` report.
- Display language layer: German internally, English translated at display time.

Details: [docs/TECHNICAL.md](docs/TECHNICAL.md).

## Project Structure

```
NHL Editor.bat           start script (bundled runtime, else pyw/pythonw)
editor/                  application code and data files (see docs/TECHNICAL.md, module map)
tools/nhl_db_schema.py   DB08 table parsing and CRC handling
portraits/catalog.csv    portrait ids + hashes (no images); portraits/png/ is empty, filled by the user
teamlogos/png/           empty, filled by the user
diagnostics/nhl27-datenbank/  empty, optional game database supplied by the user
saves/exporte/           default output location for exports
screenshots/             README images
docs/TECHNICAL.md        technical documentation
```

## Savegame Format Compatibility

| Item | Status |
|---|---|
| Game | NHL 27, Franchise Mode only |
| Platform | PC version: tested regularly. PS5: same format, used in earlier tests; needs a way to copy saves |
| Container | slot folder with `DATA` + `INDEX`, outer LZ4 frame with nested LZ4 streams |
| Layouts | 8 and 11 inner streams (both known layouts). Others are refused |
| Franchise types | with a created team; with a standard NHL team since 1.1.2 |
| Slot | an edited save must go back into the slot it came from |
| Other versions/modes | NHL 25 code exists as legacy foundation, not offered in the interface. Roster files and other modes: not supported |

## Implemented Features

Players (bio, body data, ratings, potential, contract, portrait, injuries, season stats, career display),
roster moves NHL ↔ farm team, facilities and budget, coaches and scouts, team strategies with named tactics,
created-team identity (name, city, nickname, commentator name, crest), salary limit (league or one team) with
payroll totals, rookie fix, injury list, draft order after the lottery, saving/reapplying pending changes,
English/German interface. Which of these are confirmed in the game: [docs/TECHNICAL.md §7](docs/TECHNICAL.md#7-editable-data).

## Module Status

| Module | Status |
|---|---|
| Core load/export (`nhl27_profile`, `nhl_lz4*`, `tools/nhl_db_schema`) | stable, game-confirmed |
| Player fields and ratings (`nhl27_fields`, `nhl27_forms`, `nhl27_ratings`) | stable, game-confirmed |
| Rosters (`nhl27_rosters`) | game-confirmed (load, simulate, draft) |
| Payroll / salary limit (`nhl27_payroll`, `nhl27_league_ui`) | maximum-salary mode game-confirmed; percentage mode removed |
| Facilities (`nhl27_arena`) | game-confirmed; team-store level locked |
| Staff (`nhl27_staff*`) | game-confirmed |
| Strategies (`nhl27_strategy*`) | game-confirmed for a created team; standard team pending |
| Draft order (`nhl27_draft*`) | display in game confirmed; full draft pending |
| Rookies (`nhl27_rookies*`) | load and portraits confirmed |
| Stats (`nhl27_stats*`) | injuries/healing confirmed; season stat edits not confirmed |
| Pending-change files (`nhl27_pending`) | locally tested |
| Language (`nhl27_i18n`, `nhl27_lang_en`) | released 1.1.0; some layout and number-format gaps |
| NHL 25 modules | legacy, not maintained, not in the interface |

## Recent Changes

- 1.1.2 – franchises with a standard NHL team open; strategies follow the controlled team.
- 1.1.1 – strategies for the user's own franchise team; translation fixes.
- 1.1.0 – English interface.
- 1.0.0 – first public version.

Full list: [CHANGELOG.md](CHANGELOG.md).

## Known Issues

- Strategy changes for a standard NHL team are not yet confirmed in the game.
- Season stat edits are not confirmed in the game; goalie games/wins/losses/OTL are locked.
- Team-store facility level is locked (every edited level crashed the game while simulating).
- Draft order: complete draft after a reorder not yet tested.
- English interface: German number format, some buttons cut off.
- A nationality code without a known name is shown as its number (seen: code 80).
- Ages use the PC date; the game date in the save is not mapped.
- Export can stop when a save has no free space and its INDEX carries span metadata of unknown meaning.
- The game must be restarted between loading different saves, otherwise it carries over data from the previous one.
- Release ZIPs up to 1.1.2 do not include Pillow's license text (see [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md)).

## Open Tasks

- Game test: strategy change for a standard NHL team.
- Season-end statistics.
- Remaining deviations of the calculated overall rating for some older records.
- Name for nationality code 80.
- Include Pillow's license text in the next release ZIP.
- Salary cap: the league's cap value is not stored in the save; open how to influence it.

## Paused Tasks

- **DATA growth with occupied INDEX span metadata:** a test switch exists; the lock stays until tests on PC and
  console are complete.
- **Percentage salary reduction:** removed after game crashes; only the maximum-salary mode remains.
- **Team-store level:** locked; a test of a complete row change as the game does it is pending.
- **Creation-zone crests** of created teams and the **investment value** of facilities: not mapped in the save.

## Planned Features

None beyond the open tasks above. New features are decided by the maintainer.

## Dependencies

| Dependency | Version | Note |
|---|---|---|
| Python | 3.12+ (3.12.10 bundled) | with Tkinter |
| Pillow | ≥ 10 (13.0.0 bundled) | `requirements.txt` |

## Build & Test Status

- Release ZIP built from the maintainer's workspace (repository content + trimmed Python runtime + Pillow).
  v1.1.2 ZIP: 27.5 MB, SHA-256 `e72cb2a3a76b30760f59bf263de438dfe39f7a7adceb338abbc6c954dedaf140`,
  checked 2026-12-09: no game files inside.
- Automated tests (private, need real saves): last full run 2026-12-08, 177 tests, one error caused by a moved
  fixture, passing after it was restored. Details: [docs/TECHNICAL.md §8](docs/TECHNICAL.md#8-tests).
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

## Next Steps

1. Game test of a strategy change for a standard NHL team.
2. Next release: include Pillow's license text in the ZIP.
3. Continue with the open tasks in the order chosen by the maintainer.
