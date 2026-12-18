# Changelog

All notable changes to the NHL 27 Savegame Editor. The format follows [Keep a Changelog](https://keepachangelog.com/),
versions follow [Semantic Versioning](https://semver.org/). Dates are release dates on GitHub.

See also: [README](README.md) · [Project status](PROJECT_STATUS.md)

## [Unreleased]

No changes to the editor itself: documentation and release packaging only.

### Added
- `PROJECT_STATUS.md`, `CHANGELOG.md`, `docs/TECHNICAL.md`, `AGENTS.md` and `THIRD_PARTY_NOTICES.md`.

### Changed
- Release ZIP: Pillow's license text is now included as `tools/portrait-python/PIL-LICENSE.txt`.
- README: system requirements, contents of the output folder, how to restore a save, known limitations,
  support, clearer statement of independence from EA SPORTS, links to the new documents.

## [1.1.2] – 2026-12-08

### Fixed
- Franchises with a **standard NHL team** (no created team in the save) could not be opened
  ("frame not unique"). The editor now also recognises the core data block by its arena/finance table.

### Changed
- Team strategies are editable for **the team the user controls**, whichever team that is. The controlled team is
  read from the league state table of the save.

### Compatibility
- Opens franchises without a created team (tested with a New York Rangers franchise: open, edit, save, read back).
  Writing strategies for a standard NHL team is not yet confirmed in the game.

## [1.1.1] – 2026-12-08

### Changed
- Team strategies are editable for the **user's own franchise team** (before: created teams). Strategies of other
  created teams (for example a created farm team) are now shown read-only.

### Fixed
- Remaining untranslated texts in the English interface.

## [1.1.0] – 2026-12-08

### Added
- **English interface.** The editor starts in the language of Windows; a button at the top switches between
  English and German (after a restart). Command line: `--language de|en`.

### Compatibility
- Saving is identical in both languages: the same change made in English and in German produces byte-identical
  `DATA` and `INDEX` files.

## [1.0.0] – 2026-12-08

First public version (German interface).

### Added
- Opens NHL 27 Franchise Mode saves (`DATA` + `INDEX`) from the PC version and from PS5.
- Players: names, jersey number, nationality, birthday, birthplace, height, weight, shooting hand, all ratings,
  potential and its accuracy, contract and salary, portrait, injuries (heal), season stats; career stats as display.
- Teams: moves between NHL team and farm team, budget and arena facilities, coaches and scouts, team strategies
  with saved tactics, name/city/nickname/commentator name/crest of created teams.
- League: salary limit for all players or one team, rookie fix (portraits, nations, birthplaces), injury list,
  draft order after the lottery.
- Pending changes can be saved to a file and applied again.
- Safe export: new output folder, copy of the original pair, independent re-decoding and checksum checks,
  `verification.json` report.

[Unreleased]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.2...HEAD
[1.1.2]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/Bobic1983/nhl27-savegame-editor/releases/tag/v1.0.0
