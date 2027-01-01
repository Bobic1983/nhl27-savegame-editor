"""Records of the league and of the clubs (30.12.2026, user request "Rekordeditor").

Two lists in the save, same row, each behind a header (u32 bytes behind it, u16 rows, u16 0, u32 0):
  league  20 categories x 5 places
  club    24 categories x teams (32, with a created team 33); one holder each
Row, 0x5C bytes: category, place or team, first name (40), last name (42), player number (i32, -1 = nobody of this save),
day (u16, 0 = 01.01.1900 = none), value (u16). The rows are in no order. Checked in 32 saves; categories against the game's own
table of records (tools/export_records.py). GAME-CONFIRMED when written by the editor: career records of the league (probe RE2,
26.12.2026), career and single game records of a club, also after 13 more games (probe RK3, 30.12.2026). Season and rookie: not tested.

The game itself writes wrong career records of the league: after a match it compares several players with the career values of the
first one (diagnostics/REKORDE-2026-12-26.md). wrong() finds these entries, clean() replaces them.

A change is staged per place, doc.pending[RECORD_BASE-code, 'records'] = (Row, ...): all five rows of a league category, which stay
sorted by value, or the one row of a club record.
"""
import csv
import struct
from collections import namedtuple
from functools import lru_cache
from pathlib import Path

import nhl27_stats as T

SIZE, HEADER = 0x5C, struct.Struct('<IHHI')
FIRST, LAST, NUMBERS = slice(2, 0x2A), slice(0x2A, 0x54), struct.Struct('<iHH')
RECORD_BASE = -6_000_000
KEY = 'records'
LEAGUE, CLUB = 'league', 'club'
PLACES = 5
NOBODY = -1
LONGEST_NAME = 39           # bytes, the field of 40 ends with a zero
HIGHEST = 4095              # the game's own table of records has 12 bits for the value
STOCK_PATH = Path(__file__).with_name('nhl27_records.csv')
STOCK_COLUMNS = ('list', 'category', 'team', 'rank', 'first', 'last', 'game_id', 'value', 'day')
CAREER, SEASON, ROOKIE, GAME = 'Karriere', 'Saison', 'Rookie-Saison', 'Ein Spiel'
CATEGORIES = {
    LEAGUE: ((CAREER, 'Saisons mit 100 Punkten'), (CAREER, 'Saisons mit 50 Toren'), (CAREER, 'Vorlagen'), (CAREER, 'Spiele (Feldspieler)'),
             (CAREER, 'Spiele (Torhüter)'), (CAREER, 'Tore'), (CAREER, 'Punkte'), (CAREER, 'Shutouts'), (CAREER, 'Siege'),
             (SEASON, 'Vorlagen'), (SEASON, 'Spiele (Torhüter)'), (SEASON, 'Tore'), (SEASON, 'Punkte'), (SEASON, 'Shutouts'), (SEASON, 'Siege'),
             (ROOKIE, 'Vorlagen'), (ROOKIE, 'Tore'), (ROOKIE, 'Punkte'), (ROOKIE, 'Shutouts'), (ROOKIE, 'Siege')),
    CLUB: ((CAREER, 'Vorlagen'), (CAREER, 'Spiele'), (CAREER, 'Tore'), (CAREER, 'Strafminuten'), (CAREER, 'Punkte'), (CAREER, 'Spielzeiten'),
           (CAREER, 'Shutouts'), (CAREER, 'Siege'), (SEASON, 'Vorlagen'), (SEASON, 'Spiele'), (SEASON, 'Tore'), (SEASON, 'Strafminuten'),
           (SEASON, 'Punkte'), (SEASON, 'Shutouts'), (SEASON, 'Siege'), (ROOKIE, 'Vorlagen'), (ROOKIE, 'Tore'), (ROOKIE, 'Punkte'),
           (ROOKIE, 'Shutouts'), (ROOKIE, 'Siege'), (GAME, 'Vorlagen'), (GAME, 'Tore'), (GAME, 'Punkte'), (GAME, 'Paraden')),
}
# League categories that can be checked against the player's own career (field of his statistics).
EXACT = {2: 'assists', 3: 'gp', 4: 'gp', 5: 'goals', 6: 'points'}
GOALIE_ONLY = {4, 7, 8}
AT_MOST_GAMES = {7, 8}      # the game counts wins after a shootout in a way of its own, so they are only compared with the games

Row = namedtuple('Row', 'first last number value day')
Place = namedtuple('Place', 'list category team', defaults=(-1,))
Own = namedtuple('Own', 'values exact goalie')
EMPTY = Row('', '', NOBODY, 0, 0)


def name(row):
    return f'{row.first} {row.last}'.strip()


def is_career(place):
    return CATEGORIES[place.list][place.category][0] == CAREER


def is_confirmed(place):
    """Changes of this kind were seen in the game, see above."""
    kind = CATEGORIES[place.list][place.category][0]
    return kind == CAREER or (place.list == CLUB and kind == GAME)


def title(place):
    return ' · '.join(CATEGORIES[place.list][place.category])


def pending_key(place):
    return RECORD_BASE-(place.category*100+place.team+1+(10_000 if place.list == CLUB else 0)), KEY


def is_key(record, key):
    return key == KEY and record <= RECORD_BASE


def parse_key(record):
    code = RECORD_BASE-record
    kind, code = (CLUB, code-10_000) if code >= 10_000 else (LEAGUE, code)
    return Place(kind, code//100, code % 100-1)


# ---------------------------------------------------------------- the two lists in the save
class Lists:
    def __init__(self, frame, at, rows):
        self.frame = frame      # number of the stream
        self.at = at            # {Place: [position of the row]}
        self.rows = rows        # {Place: (Row, ...)}
        self.teams = sorted({place.team for place in rows if place.list == CLUB})


def _tables(data, count):
    """Positions of the first row of every table with this many rows."""
    mark, at = HEADER.pack(count*SIZE+8, count, 0, 0), 0
    while (at := data.find(mark, at)) >= 0:
        if at+HEADER.size+count*SIZE <= len(data):
            yield at+HEADER.size
        at += 1


def _row(data, at):
    first, last = (data[at+part.start:at+part.stop].split(b'\0')[0].decode('utf-8') for part in (FIRST, LAST))
    number, day, value = NUMBERS.unpack_from(data, at+LAST.stop)
    return Row(first, last, number, value, day)


def read_lists(inner):
    """Lists, or None unless both are found exactly once and complete."""
    found = {LEAGUE: [], CLUB: []}
    for frame, stream in enumerate(inner):
        data = bytes(stream.decoded)
        if data[:4] == b'DB\0\x08':
            continue
        for kind, seconds in ((LEAGUE, PLACES), *((CLUB, teams) for teams in range(30, 41))):
            categories = len(CATEGORIES[kind])
            for start in _tables(data, categories*seconds):
                keys = {(data[p], data[p+1]): p for p in range(start, start+categories*seconds*SIZE, SIZE)}
                if keys.keys() == {(c, s) for c in range(categories) for s in range(seconds)}:
                    found[kind].append((frame, keys, data))
    if any(len(hits) != 1 for hits in found.values()) or found[LEAGUE][0][0] != found[CLUB][0][0]:
        return None
    frame, data = found[LEAGUE][0][0], found[LEAGUE][0][2]
    at = {Place(LEAGUE, c): [found[LEAGUE][0][1][c, rank] for rank in range(PLACES)] for c in range(len(CATEGORIES[LEAGUE]))}
    at |= {Place(CLUB, *key): [p] for key, p in sorted(found[CLUB][0][1].items())}
    try:
        return Lists(frame, at, {place: tuple(_row(data, p) for p in rows) for place, rows in at.items()})
    except UnicodeDecodeError:
        return None


def lists(doc):
    if not hasattr(doc, '_record_lists'):
        doc._record_lists = read_lists(doc.inner)
    return doc._record_lists


def stored(doc, place):
    return lists(doc).rows[place]


def current(doc, place):
    return doc.pending.get(pending_key(place), stored(doc, place))


def apply(doc, streams):
    staged = {parse_key(record): rows for (record, key), rows in doc.pending.items() if is_key(record, key)}
    if not staged:
        return
    here = lists(doc)
    frame = streams.setdefault(here.frame, bytearray(doc.inner[here.frame].decoded))
    if not isinstance(frame, bytearray):
        frame = streams[here.frame] = bytearray(frame)
    for place, rows in staged.items():
        check(doc, place, rows)
        for at, row, old in zip(here.at[place], rows, here.rows[place]):
            if row != old:
                frame[at+FIRST.start:at+FIRST.stop] = row.first.encode('utf-8').ljust(FIRST.stop-FIRST.start, b'\0')
                frame[at+LAST.start:at+LAST.stop] = row.last.encode('utf-8').ljust(LAST.stop-LAST.start, b'\0')
                NUMBERS.pack_into(frame, at+LAST.stop, row.number, row.day, row.value)


# ---------------------------------------------------------------- players of the save
def player_numbers(doc):
    """{player number: record} of all players with a number of their own."""
    if not hasattr(doc, '_record_numbers'):
        numbers = {}
        for offset in doc.players:
            numbers.setdefault(struct.unpack_from('<H', doc.stream, offset+0x8C)[0], []).append(offset)
        doc._record_numbers = {number: offsets[0] for number, offsets in numbers.items() if len(offsets) == 1}
    return doc._record_numbers


def number_of(doc, offset):
    number = struct.unpack_from('<H', doc.stream, offset+0x8C)[0]
    return number if player_numbers(doc).get(number) == offset else None


def names_of(doc, offset):
    """Name in the save and name typed in the editor."""
    return doc.players[offset].full_name, doc.player(offset).full_name


def holder(doc, row):
    """Record of the player who holds this entry. None: not in this save, or the game has given his number to somebody else."""
    offset = player_numbers(doc).get(row.number)
    return offset if offset is not None and name(row) in names_of(doc, offset) else None


def person(doc, offset):
    """(first name, last name, number) as a record stores them."""
    number = number_of(doc, offset)
    if number is None:
        raise ValueError('Dieser Spieler hat im Spielstand keine eindeutige Nummer.')
    player = doc.player(offset)
    return player.first_name, player.last_name, number


def own_career(doc, offset, staged=None):
    """Own('gp', 'goals', 'assists', 'points' of the NHL regular seasons, staged changes included; exact; goalie).

    Seasons before the franchise come from the game database. exact is False when that is missing or incomplete, which shows in the
    games: the player record has their sum. Goals are in the record as well."""
    if not hasattr(doc, '_record_stats'):
        doc._record_stats = T.PlayerStats(doc)
    staged, goalie = T.staged_lines(doc) if staged is None else staged, doc.stream[offset+0x1AC] == 4
    total, before = (dict.fromkeys(('gp', 'goals', 'assists', 'points'), 0) for _ in range(2))
    for line in doc._record_stats.lines(offset):
        if line.game_type == 0 and line.league == 0:
            for key in total:
                old = line.values.get(key) or 0
                before[key] += old
                total[key] += staged.get((line.goalie, line.index), {}).get(key, old)
    for _, league, _, values in T.stock_career(struct.unpack_from('<i', doc.stream, offset+0x74)[0], 'season', goalie):
        if league == 0:
            for key in total:
                before[key] += values.get(key) or 0
                total[key] += values.get(key) or 0
    games = struct.unpack_from('<H', doc.stream, offset+T.CAREER_GAMES)[0]
    exact = games == before['gp'] and not doc._record_stats.error
    total['gp'] += games-before['gp']
    if not goalie:
        total['goals'] += struct.unpack_from('<H', doc.stream, offset+T.CAREER_GOALS)[0]-before['goals']
    return Own(total, exact, goalie)


def limit(doc, place, row):
    """(highest value this active player can really have, whether it is his exact value), or None when that is not known."""
    if place.list != LEAGUE or place.category not in {*EXACT, *AT_MOST_GAMES}:
        return None
    offset = holder(doc, row)
    if offset is None:
        return None
    own = own_career(doc, offset)
    if place.category in GOALIE_ONLY and not own.goalie:
        return 0, False
    if place.category in AT_MOST_GAMES:
        return own.values['gp'], False
    key = EXACT[place.category]
    if own.exact or key in ('gp', 'goals'):
        return own.values[key], True
    return own.values['gp']*3, False        # nobody ever came near three assists or points per game


def wrong(doc, place, row):
    """limit() when the entry is higher than the player can have, else None."""
    most = limit(doc, place, row)
    return most if most is not None and row.value > most[0] else None


def wrong_entries(doc):
    """[(place, rank, row)] of the wrong career records of the league as the lists stand now."""
    if lists(doc) is None:
        return []
    return [(place, rank, row) for place in map(lambda c: Place(LEAGUE, c), sorted({*EXACT, *AT_MOST_GAMES}))
            for rank, row in enumerate(current(doc, place)) if wrong(doc, place, row)]


# ---------------------------------------------------------------- changing
def check(doc, place, rows):
    here = lists(doc)
    if here is None or place not in here.rows:
        raise ValueError('In diesem Save wurden die Rekordlisten nicht eindeutig gefunden.')
    if len(rows) != len(here.rows[place]):
        raise ValueError('Die Liste passt nicht zu diesem Rekord.')
    for row, old in zip(rows, here.rows[place]):
        if row in here.rows[place]:
            continue
        if any(type(v) is not int for v in row[2:]) or any(type(v) is not str or '\0' in v for v in row[:2]):
            raise ValueError('Ungültiger Rekordeintrag.')
        if row.value == 0 and not name(row) and row.number == NOBODY and place.list == CLUB:
            continue
        if not name(row):
            raise ValueError('Bitte einen Namen eingeben.')
        if any(len(part.encode('utf-8')) > LONGEST_NAME for part in row[:2]):
            raise ValueError(f'Vor- und Nachname dürfen je höchstens {LONGEST_NAME} Zeichen haben (Umlaute zählen doppelt).')
        if not 1 <= row.value <= HIGHEST:
            raise ValueError(f'Der Wert muss zwischen 1 und {HIGHEST} liegen.')
        if not 0 <= row.day <= 0xFFFF:
            raise ValueError('Dieses Datum lässt sich nicht speichern.')
        if row.number != NOBODY and row.number not in player_numbers(doc) and row.number != old.number:
            raise ValueError('Diesen Spieler gibt es im Spielstand nicht.')
    if place.list == LEAGUE:
        if [row.value for row in rows] != sorted((row.value for row in rows), reverse=True) and rows != here.rows[place]:
            raise ValueError('Die Liste muss nach dem Wert sortiert sein.')
        if is_career(place):
            people = [name(row).casefold() for row in rows]
            twice = next((row for row in rows if people.count(name(row).casefold()) > 1), None)
            if twice and rows != here.rows[place]:
                raise ValueError(f'{name(twice)} steht in dieser Liste schon.')


def staged(doc, place, rows, pending):
    """pending with this list; the stored one is no change."""
    rows = tuple(rows)
    check(doc, place, rows)
    key = pending_key(place)
    if rows == stored(doc, place):
        pending.pop(key, None)
    else:
        pending[key] = rows
    return pending


def stage(doc, place, rows):
    doc._set_pending(staged(doc, place, rows, dict(doc.pending)))


def by_value(rows):
    return sorted(rows, key=lambda row: -row.value)     # stable: equal values keep their order


def edit(doc, place, rank, **values):
    """Change one entry; the league list sorts itself. Returns the place the entry has afterwards."""
    rows = list(current(doc, place))
    row = rows[rank] = rows[rank]._replace(**values)
    if place.list == LEAGUE:
        rows = by_value(rows)
    stage(doc, place, rows)
    return rows.index(row)


@lru_cache(maxsize=1)
def stock():
    """{Place: [(Row without player number, number of the player in the game database), ...]}: records at the start of a franchise."""
    result = {}
    with STOCK_PATH.open(encoding='utf-8', newline='') as source:
        for line in csv.DictReader(source, delimiter=';'):
            result.setdefault(Place(line['list'], int(line['category']), int(line['team'])), []).append(
                (Row(line['first'], line['last'], NOBODY, int(line['value']), int(line['day'])), int(line['game_id'])))
    return result


def substitutes(doc, place, rows):
    """Entries that could follow rows, best first: the records of the start and, where it can be worked out, the players of the save."""
    ids = {}
    for offset in doc.players:
        ids.setdefault(struct.unpack_from('<i', doc.stream, offset+0x74)[0], offset)
    taken, result = {name(row).casefold() for row in rows}, []
    key = EXACT.get(place.category) if place.list == LEAGUE else None
    active = set()
    if key:
        today = T.date_to_day(doc.game_date) if doc.game_date else 0
        lowest = min((row.value for row, _ in stock().get(place, ())), default=0)
        lines = T.staged_lines(doc)
        for offset in player_numbers(doc).values():
            if (doc.stream[offset+0x1AC] == 4) != (place.category in GOALIE_ONLY):
                continue
            own = own_career(doc, offset, lines)
            if own.exact or key in ('gp', 'goals'):
                active.add(offset)
                if own.values[key] >= lowest:
                    first, last, number = person(doc, offset)
                    result.append(Row(first, last, number, min(own.values[key], HIGHEST), today))
    for row, game_id in stock().get(place, ()):
        offset = ids.get(game_id)
        same = offset is not None and name(row) in names_of(doc, offset) and number_of(doc, offset) is not None
        if same and offset in active:
            continue            # counted with his own career above
        result.append(row._replace(number=number_of(doc, offset)) if same else row)
    if is_career(place) and place.list == LEAGUE:
        return by_value(row for row in result if name(row).casefold() not in taken)
    known = {(name(row), row.value) for row in rows}
    return by_value(row for row in result if (name(row), row.value) not in known)


def without(doc, place, ranks):
    """The list without these entries; the next best ones follow."""
    rows = list(current(doc, place))
    gone = [rows[rank] for rank in ranks]
    left = [row for rank, row in enumerate(rows) if rank not in ranks]
    # Nobody comes back with the value just removed, but with his own value he may.
    offers = [row for row in substitutes(doc, place, left) if (name(row), row.value) not in {(name(g), g.value) for g in gone}]
    if place.list == CLUB:
        if offers:
            return offers[:1]
        if place.team not in _stock_teams():
            return [EMPTY._replace(day=rows[0].day)]        # a created team starts without records
        raise ValueError('Für diesen Rekord ist kein früherer Halter bekannt. Trage stattdessen einen anderen ein.')
    if len(offers) < len(gone):
        raise ValueError('Für diese Liste ist kein Nachrücker bekannt. Trage stattdessen einen anderen Halter ein.')
    return by_value(left+offers[:len(gone)])


@lru_cache(maxsize=1)
def _stock_teams():
    return {place.team for place in stock() if place.list == CLUB}


def remove(doc, place, rank):
    stage(doc, place, without(doc, place, [rank]))


def clean(doc):
    """Replace all wrong career records of the league at once. Returns the removed entries."""
    entries = wrong_entries(doc)
    pending = dict(doc.pending)
    for place in dict.fromkeys(place for place, _, _ in entries):
        ranks = [rank for where, rank, _ in entries if where == place]
        staged(doc, place, without(doc, place, ranks), pending)
    doc._set_pending(pending)
    return entries


def reset(doc, place):
    pending = dict(doc.pending)
    pending.pop(pending_key(place), None)
    doc._set_pending(pending)


# ---------------------------------------------------------------- texts
def day_text(place, day):
    """Date the way the list shows it: careers of the past have none, seasons of the past only have a year."""
    when = T.day_to_date(day)
    if when is None:
        return ''
    if when.month == when.day == 1 and CATEGORIES[place.list][place.category][0] in (SEASON, ROOKIE):
        return str(when.year)
    return when.strftime('%d.%m.%Y')


def row_text(place, row):
    if row.value == 0:
        return 'Kein Eintrag'
    when = day_text(place, row.day)
    return f'{name(row)} {row.value}'+(f' ({when})' if when else '')


def changed_text(place, rows, other):
    """The entries of rows that are not in other, for the lists of changes."""
    return ' | '.join((f'{rank+1}. ' if place.list == LEAGUE else '')+row_text(place, row)
                      for rank, row in enumerate(rows) if row not in other)
