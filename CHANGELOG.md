# Changelog

All notable changes to the NHL 27 Savegame Editor. The format follows [Keep a Changelog](https://keepachangelog.com/),
versions follow [Semantic Versioning](https://semver.org/). Dates are release dates on GitHub.

See also: [README](README.md) · [Project status](PROJECT_STATUS.md)

## [Unreleased]

## [1.5.0] – 2027-01-01

### Added
- **More portraits:** new tab under League. Installs the portrait pack (1,525 invented faces for generated players, separate download) into
  your game; the rookies page then gives the faces out to match the nation. The original files are kept, one click brings them back.
  Confirmed in the game with an unpacked game folder and Faceoff.
- **Your own pictures:** install PNG or JPG files as new portraits, in the same tab or directly for one player (Appearance → Portrait →
  Own picture). The editor brings them to the right size. No picture of the game is replaced. Confirmed in the game.

## [1.4.0] – 2027-01-01

### Added
- **Trades:** new tab between Staff and League. Pick two clubs, put players, signing rights and draft picks of both sides into the offer and
  carry it out in one go. Filter by position, unsigned players or draft picks; farm team players can be traded too. Swapping players,
  signing rights, draft picks and farm team players is confirmed in the game for the franchise (also past deadline day).
  In Be a Pro swapping players is confirmed too, signing rights and draft picks not yet.
- **Captain and alternates:** right-click a player in the roster of a team (NHL or farm team) to give or remove the C and the A.
  One captain and two alternates per team, shown in colour behind the name. Confirmed in the game.
- **Injuries:** add and edit injuries of skaters and goalies: type, days out, return date and severity, also long-term injuries.
  Goalies have their own list of injuries, as in the game. Names and usual severity follow the tables of the game. Confirmed in the game,
  also with 200 days (the game itself gives at most 100).
- **Records:** new tab under League with all records of the NHL (top five) and of every team: career, season, rookie season and single
  game. Change holder, value and date, or remove an entry. Career records of the league and career and
  single game records of a team are confirmed in the game, season and rookie records not yet.
- **Wrong career records:** after some games the game enters the career numbers of another player, for example 1,623 goalie games for a
  skater. The editor marks these entries and replaces them all with one click. The bug is in the game itself, so without a patch
  it can happen again.
- **Be a Pro saves** can be opened (folders `BeAPro…`), for skaters and goalies. The editor recognises a goalie by itself and shows the
  attributes, traits, X-Factors and purchases of goalies.
- **Page "Pro"** for your own player, built like the menus of the game:
  - *Pro attributes:* type a value or the experience points, one follows the other, and the overall is worked out. The game derives the
    attributes from the points, so the editor changes the points. Each player type has its own curve. Confirmed in the game.
  - *Traits:* all trait trees with cost and effect. Double-click buys a trait together with the ones it needs, or takes it back. Confirmed in the game.
  - *X-Factor:* choose and upgrade X-Factors up to Elite, with price and requirements of each level. Confirmed in the game.
  - *Activities* and *likability:* brand, management, teammates, health and the two training bars. Confirmed in the game.
  - *Purchases:* all purchases with price, duration and effect, switch them on or off. Confirmed in the game; what happens on the day they
    run out is not. The editor only switches the purchase on, it takes no money and adds no points.
  - Money, trait points, X-Factor points and energy: type the number. Confirmed in the game.
  - Season stats and career are shown. Season stats can be changed, but this is not yet confirmed in the game.
- **Rosters in Be a Pro:** page "Teams" with the roster, farm team and signing rights of every club, move players up and down. Your own pro
  can be sent to the farm team too. The game keeps these moves until training camp and then sorts the rosters itself; its menus only show
  the one of your own pro. After every move or trade the editor fills the lines of both teams again, because the game does not do it in this
  mode. Confirmed in the game: a trade during the season, and the own pro playing for the farm team.
- **Put it into the game:** when the save was opened straight from the save folder of the PC port, **Save** asks one question:
  put it straight into the game, or only into a folder. Load the save again in the game afterwards. The save in the game must still be the
  one you opened, otherwise nothing is replaced. The previous save stays in `original/`. For console saves nothing changes.
- **Players without any face:** the game ships about 190 players whose portrait is switched on although there is no picture for it, many of
  them draft prospects. The new button "Missing pictures: gray silhouette" under League → Rookies switches these portraits off in the whole
  league, faces of a portrait mod stay. The game should then show the gray silhouette, not yet confirmed in the game.
- **Packed game folders** (`ampr_zstd.index` and `ampr_zstd-….pak`): the editor reads pictures straight from them. Until now it said that this
  was not a game folder. Confirmed by a user with a real packed folder.
- **Colour of the window:** blue for a franchise, brown for Be a Pro, like the menus of the game. The editor changes it by itself.

### Changed
- Teams: the tab "Budget and facilities" is now the last one.
- New silhouettes for players and coaches where no picture is available.
- The right-click menu of the rosters has the look of the editor.
- The list on the left keeps its width, a wider window is for the page beside it. At the first start the list no longer takes two thirds of
  the window, which cut off tabs and fields.

### Fixed
- **Rookie fix:** when all generated players were done, no draft class could be chosen any more, although prospects without a picture were
  left. These classes are now in the list, with the number of missing pictures. Faces of a portrait mod are never replaced.
- **Draft order, team strategies and NHL salary rules work without the game's database.** Until now these pages only worked for people who had
  extracted it themselves. The few field names and number ranges the editor needs now come with it.
- **In-game date:** read from the day of the last salary calculation, so it is known in every save, also in a new franchise, and no longer needs
  the game's database. Ages, injuries and trades use it.
- The crest of the Anaheim Ducks was missing, and undrafted players had a wrong draft team.

## [1.3.1] – 2026-12-28

### Fixed
- **"Unknown INDEX section metadata; file growth cancelled."** The game sometimes stores a save in two parts. For these saves the editor
  refused to make the file bigger, so only a few changes fitted. The 16 extra bytes that caused this are now understood (addresses of
  the running game: next and previous part), and such saves may grow like all others. Confirmed in the game with one save: loaded,
  simulated for almost three months with trades on deadline day, saved. Anything the editor does not recognise is still refused.
- In these cases saving no longer searches for minutes for an encoding of exactly the same size before the file may grow.
- Team lists and filters: every team is listed once, with the name from your save. Empty All-Star teams and old names
  (Utah Hockey Club, a second St. Louis) are gone.

## [1.3.0] – 2026-12-27

### Added
- **Page "Staff": all coaches of the league**, with and without a contract, with search, filters and sorting. Coaches without a
  contract can be edited before you hire them in the game. Their edited values, the hiring and the 3D head behind the bench are
  confirmed in the game.
- **Free scouts:** the same page also lists the scouts you can hire, with all 14 scouting skills as sortable columns. For viewing
  only. Names and values are confirmed in the game.
- **Style of coaches** (balanced, offensive, defensive, physical, teacher): shown, filtered and editable, separate from the
  training focus. Confirmed in the game. The focus "veterans" only exists with the style "teacher", so the editor changes both.
- **♪ behind commentary names:** the list has 16,309 names, but only about 2,000 are recorded. ♪ = recorded for all four voice
  levels of the commentator, (♪) = only for some of them. Read from the sound files of the game, not checked by listening to every name.
- **Check for updates:** the button with the version number at the top looks for a newer release and opens its page. At the start the
  editor does this by itself, at most once a day; untick "at start" to switch it off. It only asks GitHub for the number of the
  newest version, sends nothing about you or your saves, and never downloads or installs anything.

### Changed
- `LESEN.txt` in the output folder is written in the language of the editor.
- The question before a save file has to grow says what was tested in the game.
- New order of the tabs on the page "League".

### Fixed
- Training focus: some coaches were shown with "?". The table is complete now.

## [1.2.0] – 2026-12-26

### Added
- **Pictures straight from your game.** Portraits, crests, heads and X-Factor icons are read from your own copy of NHL 27.
  Nothing has to be extracted any more. With a save of the PC version the editor finds the game by itself, otherwise pick
  its `eboot.bin` once: button next to "Open file …", or a click on the hint below the silhouettes. A mod folder set in the PC port is taken into account. The game is only read, never changed.
- **X-Factors** (player page): all three slots with their levels, separate lists for skaters and goalies. Confirmed in the game.
- **Appearance** (player page): 3D head, hair, hair colour, eyes, eyebrows and beard, chosen from pictures. 667 made-up
  heads (men and women) and 1,127 heads of real players. Heads, hair, eyebrows and beards are confirmed in the game.
- **Coaches:** portrait and 3D head. Confirmed in the game.
- **Logo of created teams:** a click on the crest opens the 1,087 logos of the game. Logos with fixed colours keep them, all
  others take over the present logo colours of the team. Confirmed in the game in the menus, on the jersey and on the ice.
- **Page "Changed":** every change with old and new value, each one can be taken back on its own, with undo.

### Changed
- **Inputs count at once.** The "Stage changes" buttons are gone. An input that does not fit yet stays where it is, with the
  reason next to it. Nothing is written until you press Save.
- Stats, facilities and similar tables are edited in place with a double click instead of an extra window.
- Coaches and scouts have their own tabs: list on top, card of the person below.

### Fixed
- Scout table: the column for the assigned region showed the name of the scout.
- Small windows: the footer and buttons were cut off.
- English interface: some texts were still shown in German, for example the notes in the rookie preview and a few player types.

## [1.1.6] – 2026-12-23

### Added
- **Commentary name of a player** (player page, basic data): the name the commentator uses, chosen from the game's
  complete list of 16,309 names. Click the field and type the first letters to jump to a name. The field is confirmed
  in the game; whether every single name in the list is actually spoken has not been checked.
- **Training focus of coaches** (staff page): defense, forwards, generalist, goalies or veterans. Confirmed in the game.
- Ages follow the in-game date of the save instead of the PC date. This needs the optional game database; without it
  the PC date is used as before.

### Fixed
- **Player stats were missing after finished playoffs.** The game stores every playoff round as its own line; the editor
  only knew the first round and then showed no stats at all. The stats page now lists the rounds, the career page adds
  them up per season and team.
- **Rookies with an unlikely origin were not all found.** The nation check now covers the whole draft class by default
  (before: the best 100). For nations without a name list of their own (for example Denmark, Poland, Switzerland) the game
  uses English names; such players become Canadian or American. In rare cases this also changes a fitting Swiss name.
  Players who already got a portrait but no birthplace are picked up again and keep the portrait.

## [1.1.5] – 2026-12-21

### Fixed
- **Edited attributes of drafted talents no longer fall back in the pre-season.** By the pre-season the game sets each
  shown attribute to its second development limit. Talents that come with the game kept their database values there,
  so edits to them were lost. The editor now writes the typed value into that limit (the first limit still moves by the
  difference). The planned development of an edited attribute for the running season is dropped. Confirmed in the game.
- **Coaches were missing in off-season saves.** Vacant coaching posts shrink the coach table (for example 230 instead
  of 260 rows); the editor now finds it with any number of rows.

### Added
- **The window remembers its layout.** Size, position, maximised state and the dividers on the player and team
  pages are saved in `editor/settings.json` when the editor closes and restored on the next start. A window on a
  monitor that is no longer connected is moved back onto the desktop.

## [1.1.4] – 2026-12-19

### Fixed
- **Edited attributes no longer fall back at the season changeover.** The game keeps two development limits per
  attribute and clamps the rating between them at the end of the season. The editor moved only the first one; it now
  moves both by the same difference, for skaters (both attribute groups) and goalies (own layout). Confirmed in the
  game: a skater set to 99 and a goalie set to 69 keep their ratings over the changeover and after reloading.
- Goalie **Poise** is written to the goalie's active rating. Before, the editor only changed one of its limits,
  so the edit had no effect in the game.
- Team payroll check: the allowance for players assigned elsewhere now follows the save's own minimum salary
  instead of a fixed amount (a save with a raised minimum salary was rejected before).

### Added
- Attributes page: **− / +** next to every attribute (step 1) and next to every block name (whole block), limits 0–99.

## [1.1.3] – 2026-12-18

### Added
- League page, new tab **Salary rules** (NHL): salary floor, maximum player salary, minimum salary per player,
  rookie maximum salary, salary cap on/off. All confirmed in the game. The floor, minimum and rookie maximum are
  best set after the season changeover (5 June); the maximum player salary takes effect from the next changeover
  and grows with the cap. The cap amount itself is not editable.
- Salary rules can be saved in pending-change files and applied again.
- Player stats: **playoff lines** of the franchise are shown (skaters and goalies). Goalie playoff lines are display only.
- Nationalities: 25 more country codes named (checked against the flag in the game). Codes 120–126 crash the game and
  are never offered.
- Saves with **10 inner streams** are accepted (seen in a longer-running franchise); frame roles are detected by content.
- When an overall rating is edited, the editor also writes the second copy the game shows in its player screens
  (as the game's own in-game editor does), and the skater's attributes in the player growth table. Not yet confirmed
  in the game, see Known issues in [PROJECT_STATUS.md](PROJECT_STATUS.md#known-issues).
- `PROJECT_STATUS.md`, `CHANGELOG.md`, `docs/TECHNICAL.md`, `AGENTS.md` and `THIRD_PARTY_NOTICES.md`.

### Changed
- Start texts such as "No file opened yet" are now translated in the English interface.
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

[Unreleased]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.5.0...HEAD
[1.5.0]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.6...v1.2.0
[1.1.6]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.5...v1.1.6
[1.1.5]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.4...v1.1.5
[1.1.4]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.3...v1.1.4
[1.1.3]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.2...v1.1.3
[1.1.2]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/Bobic1983/nhl27-savegame-editor/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/Bobic1983/nhl27-savegame-editor/releases/tag/v1.0.0
