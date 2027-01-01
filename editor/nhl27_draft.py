"""Draft order after the draft lottery: DB08 table JbDs "leaguedraftpick" (one row per pick).

Mapping 05.12.2026 (user saves BeAGM3 before / BeAGM1 after the lottery of the 2027 draft):
- Before the lottery pickoverall is a placeholder (round 1: = original team id). The lottery writes the real
  order of every round of the coming draft (only pickoverall changes, 0-based over all rounds).
- The game also notes the winners of the two drawings in leaguegamemodesvars (keys 6/7); the editor leaves them.
- Probe L1 (picks of Tampa Bay and Quebec swapped in round 1) game-confirmed: Quebec shown on pick 1, "NHL lebt".
  Whether the draft itself follows was not seen yet.
The editor only reorders picks inside one round of the coming draft and only after the lottery: the shown pick
numbers of a round stay the same set, only the teams on them change.

Trades (01.01.2027, 31 picks traded by the game in BeAGM9 between 22.09.2027 and 01.03.2028): only "owner" changes, nothing else in the row.
Be a Pro has the same table. GAME-CONFIRMED when written by the editor in a franchise (01.01.2027, two picks), not in Be a Pro.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

TOOLS = str(Path(__file__).resolve().parents[1]/'tools')
if TOOLS not in sys.path:
    sys.path.append(TOOLS)
from nhl_db_schema import tables  # noqa: E402
import nhl27_schema as schema  # noqa: E402

TABLE = 'JbDs'
FIELDS = ('year', 'round', 'origteamid', 'owner', 'pickoverall', 'playerindex')
# Pending keys: (DRAFT_BASE - row, 'draft.pickoverall').
DRAFT_BASE = -4_000_000


@dataclass(frozen=True)
class Pick:
    row: int
    year: int
    round: int
    orig: int
    owner: int
    overall: int
    player: int


@dataclass
class DraftPicks:
    frame: int
    table: object
    picks: dict          # row -> Pick
    overall_field: object
    low: int             # rangelow of pickoverall (0)
    owner_field: tuple   # (field, rangelow) of owner

    @property
    def year(self):
        """The coming draft (smallest stored year)."""
        return min((p.year for p in self.picks.values()), default=None)

    def round_picks(self, year, rnd):
        return sorted((p for p in self.picks.values() if p.year == year and p.round == rnd), key=lambda p: p.overall)

    def rounds(self, year):
        return sorted({p.round for p in self.picks.values() if p.year == year})

    def lottery_done(self, year=None):
        """Round 1 still in placeholder order (pick = original team id) means: no lottery yet."""
        year = self.year if year is None else year
        first = self.round_picks(year, 1)
        return bool(first) and any(p.overall != p.orig for p in first)


def standings_order(draft, year):
    """Rows of round 1 in the order of the standings (worst team first), i.e. the draft without the lottery.

    The lottery only reorders round 1; rounds 2-7 keep the standings order (user saves 05.12.2026: all later rounds
    identical, round 1 differs only on the first nine picks). None when the later rounds disagree."""
    first = draft.round_picks(year, 1)
    later = [[p.orig for p in draft.round_picks(year, rnd)] for rnd in draft.rounds(year) if rnd > 1]
    if not first or not later or any(order != later[0] for order in later):
        return None
    position = {orig: i for i, orig in enumerate(later[0])}
    if set(position) != {p.orig for p in first}:
        return None
    return [p.row for p in sorted(first, key=lambda p: position[p.orig])]


def read_picks(inner):
    """Locate JbDs once; None when it is missing, doubled or a field is unknown."""
    meta = schema.editor_meta()[TABLE]
    found = []
    for index, frame in enumerate(inner):
        if frame.decoded[:4] != b'DB\0\x08':
            continue
        table = tables(frame.decoded, {TABLE}).get(TABLE)
        if table:
            found.append((index, table))
    if len(found) != 1:
        return None
    index, table = found[0]
    fields = {}
    for name in FIELDS:
        try:
            fm = meta.by_name(name)
        except KeyError:
            return None
        field = table.fields.get(fm.short)
        if field is None or field.kind != 3:
            return None
        fields[name] = (field, fm.low)
    picks = {}
    for row in table.active_indices():
        data = table.row(row)
        values = {n: f.read_int(data)+low for n, (f, low) in fields.items()}
        picks[row] = Pick(row, values['year'], values['round'], values['origteamid'], values['owner'],
                          values['pickoverall'], values['playerindex'])
    field, low = fields['pickoverall']
    return DraftPicks(index, table, picks, field, low, fields['owner'])


def draft_key(row):
    return DRAFT_BASE - row


def is_draft_key(offset, key):
    return offset <= DRAFT_BASE and key.startswith('draft.')


def parse_draft_key(offset):
    return DRAFT_BASE - offset


def season(year):
    return 1900 + year


def write_overall(stream, draft, row, value):
    write_field(stream, draft.table, row, draft.overall_field, draft.low, value)


def write_owner(stream, draft, row, team):
    write_field(stream, draft.table, row, *draft.owner_field, team)


def write_field(stream, table, row, field, low, value):
    raw = value - low
    if not 0 <= raw < (1 << field.width):
        raise ValueError('Der Wert passt nicht in das Feld des Picks.')
    start = table.offset+table.row_start+row*table.row_size
    data = int.from_bytes(stream[start:start+table.row_size], 'little')
    mask = ((1 << field.width)-1) << field.bit
    data = (data & ~mask) | (raw << field.bit)
    stream[start:start+table.row_size] = data.to_bytes(table.row_size, 'little')


def check_round(draft, values):
    """values: row -> new pickoverall for all staged picks. Every touched round must keep its set of numbers."""
    touched = {(draft.picks[row].year, draft.picks[row].round) for row in values}
    for year, rnd in touched:
        picks = draft.round_picks(year, rnd)
        new = sorted(values.get(p.row, p.overall) for p in picks)
        if new != sorted(p.overall for p in picks):
            raise ValueError(f'Draft {season(year)} Runde {rnd}: Picknummern doppelt oder fehlend.')
