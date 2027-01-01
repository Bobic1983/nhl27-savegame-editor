# Technical documentation

How the NHL 27 Franchise Savegame Editor reads, changes and writes Franchise Mode saves.
For users: [README](../README.md). Current state and open work: [PROJECT_STATUS](../PROJECT_STATUS.md).
For developers and coding agents: [AGENTS](../AGENTS.md).

## 1. Overview

- Desktop application in **Python 3.12 + Tkinter**, Windows. Only third-party package: **Pillow** (pictures).
- Entry point: `editor/nhl_editor.py`. Started by `NHL Editor.bat` (bundled runtime first, then `pyw`/`pythonw`).
- An input counts at once, but all edits are only **staged** in memory. Nothing touches a file until the user presses **Save**, and even then the
  source files are never written: the export always goes into a **new folder**.
- Internal UI texts are German. The English interface translates texts only at display time (`nhl27_i18n.py`);
  the code keeps working with the German values, so both languages produce byte-identical saves.

## 2. Save format (as far as the editor uses it)

A Franchise Mode slot (for example `BeAGM1`) or Be a Pro slot (for example `BeAPro1`) holds two files that always belong together:

| File | Role |
|---|---|
| `INDEX` | Table of logical records. Each record has a name, a logical size and a list of physical spans (`offset`, `end`, plus two addresses of the running game: next and previous span of the same record, zero for a record in one span) inside `DATA`. |
| `DATA` | Container. The franchise record is a small header, an **outer LZ4 frame** (from byte 17) and a 4-byte trailer. |

Inside the decoded outer frame are further LZ4 frames, the **inner streams**. The editor supports the two
known layouts with **8, 10 or 11 inner streams**; any other layout is refused. Relevant content:

| Content | Where |
|---|---|
| Player records (ratings, bio, contract, portrait …) | one inner stream of fixed-size records, field positions in `nhl27_fields.py` |
| Teams, rosters, staff, finances, stats, strategies, draft picks | DB08 databases (`DB\0\x08` magic) in other inner streams, made of named tables |
| Facilities and budget | 340-byte rows, matched by the stored team id |

DB08 tables have a **header CRC** and a **data CRC** (CRC-32/MPEG-2). Table and column names come
from a small list that is part of the editor (`nhl27_schema.csv`, since 1.4.0), so no file of the game is needed; only the career
stats before the franchise come from the game's own database.

Table positions move between saves. The editor never relies on absolute offsets; it finds frames, tables and rows
by structure, identifiers and team/player ids.

All LZ4 handling is our own code (`nhl_lz4.py` reading, `nhl_lz4_exact.py` exact-size block encoding).
Exports keep the game's native block split (every block except the last is 64 KiB).

## 3. Module map

| Module | Responsibility |
|---|---|
| `nhl_editor.py` | Main window, file dialogs, player list and player tabs, settings, language switch, starts the export |
| `nhl27_profile.py` | **Core.** Loads a save (INDEX records, outer/inner frames, frame roles), holds staged changes, builds and verifies the export, writes the output folder |
| `nhl_lz4.py` | LZ4 frame decoder and frame patcher (same size / balanced size), terminal-rule checks |
| `nhl_lz4_exact.py` | LZ4 block encoder that hits an exact encoded size, fallback for a changed 64-KiB block |
| `nhl27_fields.py` | Player record fields (offset, size, encoding, allowed values), version-specific |
| `nhl27_forms.py` | Player forms in the game's attribute grouping and order |
| `nhl27_ratings.py`, `nhl27_relevance.py`, `ratings_fitted.json`, `ratings_models.json` | Overall rating from fitted formulas, attribute colour hints |
| `nhl27_generator.py` | Generates role-based ratings that hit a target overall |
| `nhl27_filters.py` | Player list filters (follow staged values) |
| `nhl27_team_records.py`, `nhl27_teams.py`, `teams.json`, `nhl27_teamnames.csv` | Team identities, names, commentator and crest ids, organisation membership |
| `nhl27_team_ui.py` | Team page: identity of created teams, roster, farm team, facilities |
| `nhl27_rosters.py` | Moves between NHL team and farm team using the game's own roster rows |
| `nhl27_transfer_ui.py` | Page "Transfers": offers of two clubs with players, signing rights and draft picks, carried out in one step |
| `nhl27_captains.py` | Captain and alternates of a team |
| `nhl27_records.py`, `nhl27_records_ui.py`, `nhl27_records.csv` | Records of the league and the clubs, finds wrong career records |
| `nhl27_career.py`, `nhl27_pro_ui.py`, `nhl27_traits*.csv`, `nhl27_perks*.csv`, `nhl27_xfactor_rules*.csv` | Be a Pro: own pro (skater and goalie) with attributes, experience points, traits, X-Factors, activities, purchases |
| `nhl27_install.py` | Puts a saved pair into the save folder of the PC version after the user agreed |
| `nhl27_menu.py` | Right-click menu in the look of the editor |
| `nhl27_arena.py` | Facilities and budget; `LOCKED_LEVELS` holds the locked team-store level |
| `nhl27_payroll.py` | Team payroll totals (stored twice per team) kept in sync with salary changes; league-wide and per-team salary limit |
| `nhl27_changes.py`, `nhl27_changes_ui.py`, `nhl27_cells.py` | Page "Changed": all staged changes with old/new value, take back and undo; editing in table cells |
| `nhl27_archives.py` | Read-only reader for the game archives (`.toc` directories, bundles, `.cas` files) |
| `nhl27_lines.py` | Be a Pro: fills the lines, the dressed players and the captains of both teams after a roster move |
| `nhl27_packed.py` | Packed game folders (`ampr_zstd.index`): files are used like those on the disk |
| `nhl27_gamefiles.py` | Finds the game folder and a mod folder, builds the list of picture places, decodes the textures |
| `nhl27_heads.py`, `nhl27_heads.json`, `nhl27_head_ui.py` | Heads, hair, eyes, eyebrows, beards: numbers, rules and the page "Appearance" |
| `nhl27_placeholder.py` | Own silhouettes for missing portraits, logos and coach pictures, with the hint that leads to `eboot.bin` |
| `nhl27_coach_ui.py` | Choosing portrait and 3D head of a coach |
| `nhl27_xfactors.py`, `nhl27_xfactor_ui.py` | X-Factors: names, levels, rules and page |
| `nhl27_logos.py`, `nhl27_logos.json` | Logos for created teams: number in the save, number of the picture, colour zones |
| `nhl27_league_ui.py` | League page: salary limit with preview |
| `nhl27_leaguerules.py`, `nhl27_rules_ui.py` | NHL salary rules (table `leaguestates`): floor, maximum, minimum, rookie maximum, cap on/off |
| `nhl27_growth.py` | Player growth rows in the core frame, written with attribute edits |
| `nhl27_staff.py`, `nhl27_staff_ui.py` | Coaches and scouts (salary, skills, training focus, style, scout grade) |
| `nhl27_personnel_ui.py` | Page "Staff": all coaches, with and without a contract |
| `nhl27_scouts.py`, `nhl27_scouts.json`, `nhl27_free_scouts_ui.py` | Free scouts: name and skills calculated the way the game does it, viewing only |
| `nhl27_strategy.py`, `nhl27_strategy_ui.py` | Team strategies (table `leagueteamstrategies`), named tactics, controlled-team detection |
| `nhl27_draft.py`, `nhl27_draft_ui.py` | Draft order after the lottery (table `leaguedraftpick`) |
| `nhl27_rookies.py`, `nhl27_rookie_ui.py`, `nhl27_rookie_portraits.json` | "Make rookies believable": portraits, nations, birthplaces for generated draft prospects |
| `nhl27_stats.py`, `nhl27_stats_ui.py` | Season stats (editable), playoff stats (one line per round, game types 4–7) and career stats (display), injuries and healing |
| `nhl27_commentary.py`, `nhl27_commentary_names.csv` | Commentary names of players (id and name), type-ahead in the selection field |
| `nhl27_gamedate.py` | In-game date: day of the last salary calculation, or a newer transaction or league message |
| `nhl27_pending.py` | Saves staged changes to a file and applies them again (matched by ids and names, never by offset) |
| `nhl27_schema.py`, `nhl27_schema.csv` | Field names and number ranges of the six tables the editor reads by name; can also read the game's metadata file |
| `nhl27_update.py` | Version number of the editor, check for a newer release (the only network access) |
| `nhl27_i18n.py`, `nhl27_lang_en.py` | Display language German/English |
| `nhl27_theme.py` | Dark look in the style of the game's menus |
| `nhl25_*.py`, `compare_nhl25_player.py`, `probe_nhl25_field_1ca.py` | Legacy NHL 25 code the editor grew from. Not reachable from the NHL 27 interface; kept because the main window still builds on it |
| `tools/nhl_db_schema.py` | DB08 table parsing and header/data CRC check and update |

## 4. Reading a save

1. Read `DATA` and `INDEX` as a pair; parse the INDEX records and their spans.
2. Join the spans of the franchise record and decode the outer LZ4 frame.
3. Find all inner frames; refuse anything other than 8 or 11 streams.
4. Assign frame roles (player frame, core frame, …) by structure. Since 1.1.2 the core frame is also recognised by
   its arena/finance table, so franchises without a created team open.
5. Parse player records, teams, DB08 tables. The controlled team is read from the league state table.

The source files are hashed when opened and checked again before the export (`check_source`); if they changed on
disk, the export stops.

## 5. Writing a save (export)

`NHL27Document.build()` and `export()` in `nhl27_profile.py`:

1. Apply all staged changes to copies of the decoded streams (players, teams, staff, rosters, payroll totals,
   stats, strategies, draft).
2. Recalculate the **data CRC of every changed DB08 table**. Outdated data CRCs already present in the source are
   repaired as well and listed in the report.
3. Re-encode each changed inner stream in place (same size, or balanced size).
4. Re-encode the outer frame. If it no longer fits:
   1. repack unchanged outer blocks more tightly within the verified free space of the slot,
   2. **grow `DATA`**: insert space after the franchise record and shift every later span in `INDEX`.
      This step asks the user first. The two addresses of each span are kept as they are; the game ignores old values.
   3. If the addresses do not follow the known pattern (`index_allows_growth`), growth is refused. Then only an exact
      same-size encoding is tried, which can take minutes.
5. Build the new `INDEX` (logical size and span ends only).

### Verification before anything is written

The new pair is decoded again **independently** and compared:

- same number and names of INDEX records; all other records byte-identical with unchanged spans,
- outer frame decodes exactly to the intended payload; same number of inner streams at the same positions,
- every inner stream equals the intended content (unchanged streams byte-identical),
- every DB08 **header CRC and data CRC** is correct,
- LZ4 terminal rules and the game's block layout are respected for the outer and every inner frame,
- logical header/trailer unchanged, no byte outside the franchise record changed.

Any failure raises an error and **nothing is written**.

### Output folder

`export(folder)` requires a folder that does not exist yet. It writes, each with exclusive create and read-back
comparison:

```
<new folder>/
  DATA, INDEX            edited pair
  original/DATA, INDEX   untouched copy of the source pair
  verification.json      changes, payroll totals, SHA-256 of source and output, checks performed,
                         encoding methods, frame roles, growth, "in_game_test": "pending"
  LESEN.txt              reminder (German): same slot, replace both files together
```

If writing fails half-way, the files created so far are removed again.

## 5a. Pictures from the game

`nhl27_archives.py` reads the PS5 archives of NHL 27 without any other tool. A `.toc` file (big endian, in `Patch` with a
signature block of 0x22C bytes) lists bundles with their names (packed with a prefix code) and loose files. A bundle lists its
files as place and size in a `.cas` file; its first file is a manifest with the names. The files consist of blocks. All
pictures and lists the editor uses are stored uncompressed (zlib is handled as well, any other kind is refused).

`nhl27_gamefiles.py` looks for the game in this order: folder chosen before, `game_path.txt` next to the `_SaveData` folder of
the opened save, a folder next to `_SaveData` with the same title id. A process of its own collects where each picture is
(`kopfbilder/`, no images) and tests samples; pictures are then read one by one when they are shown. Textures are BC3 with a
PS5 tiling; a layout that was never checked is refused instead of guessed.

## 6. Safety rules built into the editor

- **Copy-only:** source files are never opened for writing.
- **Pair:** `DATA` and `INDEX` are always read, checked and written together.
- **Locked fields:** a field is only writable once its meaning is proven. Fields that crashed the game or are ignored by it
  stay locked (team-store level; goalie games/wins/losses, which the game does not take over). Commentator names of created teams are limited to a known list.
- **No weakening of checks:** unknown layouts, unknown INDEX metadata or missing space end the export with a message.
- **Network:** one request to GitHub for the number of the newest release (`nhl27_update.py`), at most once a day or when the button is
  pressed. Nothing is sent, downloaded or installed.
- **Roster moves** only touch the documented fields; line/position bits are never set (the game assigns lines itself).

## 7. Editable data

| Area | Fields | Confirmed in the game |
|---|---|---|
| Player bio | first/last name, jersey number, nationality, birthday, birthplace, height, weight, shooting hand | birthplace, height/weight/hand confirmed; nationality codes checked against the flag in the game |
| Player ratings | all attributes, potential, potential accuracy, base values, shown overall, growth row | yes, including season changeover (since 1.1.4) and pre-season (since 1.1.5) |
| Contract | salary, years, status | salary yes; league-wide max salary yes |
| Portrait | portrait id and enabled flag | yes |
| Appearance | 3D head, hair, hair colour, eyes, eyebrows, beard | head, hair, eyebrows, beard yes; eye colour not checked separately |
| X-Factors | three slots with level | yes, also after saving and reloading |
| Commentary name | name id from the game's list, recorded names marked | field yes; the marks come from the sound files, not from listening |
| Injuries | heal, add and change (type, days, return date, severity) for skaters and goalies | yes |
| Captains | C and A of a roster, NHL and farm team | yes |
| Records | league and team records: holder, value, date | career records and single game records of a team yes; season and rookie records **not yet** |
| Transfers | players, signing rights, draft picks, farm team players between two clubs | franchise yes; Be a Pro **not yet** |
| Be a Pro | attributes and experience points, traits, X-Factors, activities, likeability, purchases, money, points, energy | yes, skater and goalie; season stats and the end of a purchase **not yet** |
| Season stats | skater and goalie season lines (goalie games, wins, losses, OTL locked); playoff lines display only | **no** |
| Career stats | display only | – |
| Rosters | NHL team ↔ farm team, player rights | yes (load, simulate, draft) |
| Facilities | budget, condition, levels (not team store) | yes |
| Staff | coach names, age, contract years, overall grade, salary, skills, training focus, style, portrait and 3D head, scout salary and grade | yes, except contract years (not checked yet) |
| Created teams | name, city, nickname, commentator name, logo | yes for tested names; logos in menus, on jersey and ice |
| Strategies | all strategy pages, named tactics | yes for a created team; **not yet** for a standard NHL team |
| Draft order | pick order of a round after the lottery | order shown in the game; full draft not yet tested |
| Rookies | portrait, nation, birthplace of generated prospects | load and portraits confirmed |
| Salary limit | all players or one team, with payroll totals | yes |
| Salary rules | NHL floor, maximum player salary, minimum salary, rookie maximum, cap on/off | yes |

"Confirmed in the game" means the maintainer loaded an edited save in NHL 27 and checked the result there.
Local checks (decoding, checksums, re-import) are not counted as game confirmation.

## 8. Tests

### Automated

- 59 `unittest` modules (443 tests) live in the maintainer's private workspace, not in this repository,
  because most of them need real save files that are not published.
- They cover: frame layouts (8/10/11 streams), salary rules, growth table, LZ4 repacking and export space, CRC repair, roster moves, payroll,
  staff, strategies, draft, rookies, stats, pending-change files, overall calculation, filters, crests, portraits, X-Factors, appearance, transfers, records, captains, Be a Pro, the archive reader,
  startup layout, the English interface (byte-identical saves in both languages) and franchises with a standard team.
- Last full run (2027-01-01, before release 1.4.0): 443 tests, all passed.

### Manual

1. Real export of a test save, then independent read-back (stream count 8 or 11; terminal checks 161 or 175 on the
   reference layouts).
2. Game test in NHL 27 (PC version): restart the game, load the edited save in its original slot, check the changed
   values, simulate a few days, check that the league keeps running (news, trades, contract talks, construction).
3. Each test changes **one variable** where possible, so a failure can be attributed.
