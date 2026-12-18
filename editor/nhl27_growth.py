"""Player growth rows in the core frame (17.12.2026, probe O1/O2).

At the season changeover (05.06.) the game develops every skater from a third copy of his attributes and rewrites
the shown values from it; the base values (SKATER_BASE_OFFSETS) are neither read nor written there. Probe O1
(Reischeld all 99, shown + base + overall) fell back to "old values + growth" after the changeover.

Layout (BeAGM0 17.12., also Rangers/BeAGM2/BeAGM5 saves): rows of 180 bytes on one grid in the core frame, one row
per skater (2177-2512 rows, no duplicate ids, no goalies). Relative to a row anchor:
  +40..+64  the 25 skater attributes in alphabetical order of their English names (nhl27_ratings.SKATER_ATTRIBUTES)
  +65..+89  one value 0..4 per attribute (growth tier?), not written
  +147      uint16 player id (= player record +0x8C)
The head coach's name of the user team appears inside every row (Lawson/Eddie, Sullivan/Mike) and is ignored.
Name guess from the game's strings: PlayerProgressionPlayerGrowth. NOT game-confirmed (probe O2).
See diagnostics/INGAME-EDITOR-DIFF-2026-12-17.md.
"""
import struct

from nhl27_fields import FIELD_MAP
from nhl27_ratings import SKATER_ATTRIBUTES

ROW_SIZE = 180
ATTRIBUTES_AT = 40
PLAYER_ID_AT = 147
ATTRIBUTE_KEYS = [SKATER_ATTRIBUTES[name] for name in sorted(SKATER_ATTRIBUTES)]
GOALIE_POSITION = 4
MIN_ROWS = 100


def _shown(stream, offset):
    return bytes(stream[offset + FIELD_MAP[key].offset] for key in ATTRIBUTE_KEYS)


def _matches(core, anchor, shown):
    row = core[anchor + ATTRIBUTES_AT:anchor + ATTRIBUTES_AT + len(ATTRIBUTE_KEYS)]
    return sum(abs(a - b) <= 3 for a, b in zip(row, shown)) >= 22


def find_rows(core, stream, players):
    """{player record offset: row anchor} for every skater that has a growth row. Empty when the table is not
    recognised. A row counts only if its id names a skater and its attributes match his shown values within the
    game's small bonus (22 of 25 within +-3); all rows must sit on one 180-byte grid and every id appears once."""
    ids = {}
    for offset in players:
        if stream[offset + 0x1AC] != GOALIE_POSITION:
            ids[struct.unpack_from('<H', stream, offset + 0x8C)[0]] = offset
    shown = {}
    end = len(core) - ROW_SIZE
    grid = None
    for anchor in range(0, end):
        pid = struct.unpack_from('<H', core, anchor + PLAYER_ID_AT)[0]
        offset = ids.get(pid)
        if offset is None:
            continue
        shown.setdefault(offset, _shown(stream, offset))
        if _matches(core, anchor, shown[offset]):
            grid = anchor % ROW_SIZE
            break
    if grid is None:
        return {}
    rows = {}
    for anchor in range(grid, end, ROW_SIZE):
        pid = struct.unpack_from('<H', core, anchor + PLAYER_ID_AT)[0]
        offset = ids.get(pid)
        if offset is None:
            continue
        if offset not in shown:
            shown[offset] = _shown(stream, offset)
        if not _matches(core, anchor, shown[offset]):
            continue
        if offset in rows:
            return {}
        rows[offset] = anchor
    return rows if len(rows) >= MIN_ROWS else {}


def row_values(core, anchor):
    return {key: core[anchor + ATTRIBUTES_AT + i] for i, key in enumerate(ATTRIBUTE_KEYS)}


def shifts(doc, rows):
    """Growth-row changes for the staged skater attributes: row value += (new shown - stored shown), 0..99, so the
    row's own small difference to the shown value stays (same rule as the base values)."""
    core = doc.inner[doc.core_frame].decoded
    result = []
    for (offset, key), value in sorted(doc.effective_pending().items()):
        if offset < 0 or key not in ATTRIBUTE_KEYS or offset not in rows:
            continue
        delta = value - doc.original(offset, key)
        if not delta:
            continue
        at = rows[offset] + ATTRIBUTES_AT + ATTRIBUTE_KEYS.index(key)
        before = core[at]
        after = max(0, min(99, before + delta))
        if after != before:
            result.append(dict(offset=offset, key=key, core_offset=at, before=before, after=after))
    return result
