# AGENTS.md – guide for developers and coding agents

Read first: [PROJECT_STATUS.md](PROJECT_STATUS.md) (state, open tasks, decisions) and
[docs/TECHNICAL.md](docs/TECHNICAL.md) (format, modules, export pipeline).

## Ground rules

1. **Never write to a source save.** Exports go into a new folder; the original pair is copied alongside.
2. **`DATA` and `INDEX` are a pair.** Read, check, write and restore them together.
3. **Never weaken checks.** No skipping of CRCs, decoder comparisons or layout checks. If space is missing or
   metadata is unknown, stop cleanly and write nothing.
4. **Do not unlock fields on your own.** A field becomes writable only when its mapping is proven and the
   maintainer agrees. Current locks: team-store level (`LOCKED_LEVELS`), goalie games/wins/losses/OTL, commentator
   list for created teams, DATA growth with INDEX span metadata in an unknown pattern (`index_allows_growth`).
5. **No absolute offsets** for tables or frames; they move between saves. Locate by structure and ids.
6. **Update DB08 CRCs** (header and data) for every changed table; the export verifies all of them.
7. **Roster moves:** never set line/position bits.
8. **Game confirmation** only comes from loading the edited save in NHL 27. Local checks are not game
   confirmation and must never be reported as such.

## Repository hygiene

- Never commit game content: portraits, crests, audio, the game database, archives, or save files
  (`DATA`/`INDEX`). `.gitignore` covers the usual places; check `git status` before committing.
- Never commit personal data: local paths, user names, private save names, screenshots with private details.
- Do not link to sources of game files.
- Public documentation is in English. Internal UI strings stay German; add the English text to
  `editor/nhl27_lang_en.py`.
- Keep `README.md`, `PROJECT_STATUS.md` and `CHANGELOG.md` in sync. New changes go under `[Unreleased]`.
- Do not create releases, change versions, update dependencies or change repository visibility without the
  maintainer's request.

## Code layout

Application code is in `editor/`, entry point `editor/nhl_editor.py`, core in `editor/nhl27_profile.py`.
See the module map in [docs/TECHNICAL.md §3](docs/TECHNICAL.md#3-module-map).

## Running

```
pip install -r requirements.txt
python editor\nhl_editor.py            # add --language en|de to force a language
```

## Tests

The automated test suite needs real save files and is kept in the maintainer's private workspace. For any code
change:

1. run the full suite there,
2. export a real save and read it back independently (8 or 11 streams; all CRCs and terminal checks pass),
3. for new writable fields, build a game probe that changes one variable and wait for the maintainer's result.

## Releases

Built by the maintainer: copy the public files into this repository, commit, then build the Windows ZIP
(repository content + trimmed Python runtime + Pillow) and attach it to a GitHub release with tag `vX.Y.Z`.
Check the ZIP for game files and add the CHANGELOG entry before publishing.
