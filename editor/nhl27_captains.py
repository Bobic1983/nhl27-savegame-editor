"""Captain (C) and assistants (A) of a team (30.12.2026, user request: right click in the roster, NHL and farm team).

Field 'captain' (mCcl, 2 bits) of the roster rows YQgr: 0 = none, 1 = C, 2 = A. During a season every NHL and farm team has
one C and two A; never a goalie (five saves). A new franchise also has teams with three A and no C, in the summer some are
missing. A change is staged for the whole team, doc.pending[-team-1, 'captains'] = ((role, record), ...), so a team can never
end up with two captains, whatever is reset. The office belongs to the club: who is moved loses it (nhl27_rosters).
"""
import struct

from nhl27_rosters import live_rows, roster_tables      # puts tools/ on sys.path
from nhl27_team_records import set_bits
from nhl_db_schema import tables

KEY = 'captains'
CAPTAIN, ASSISTANT = 1, 2
NAMES = {CAPTAIN: 'Kapitän (C)', ASSISTANT: 'Assistent (A)'}
MARKS = {CAPTAIN: 'C', ASSISTANT: 'A'}
GOALIE = 4


def is_key(record, key):
    return record < 0 and key == KEY


def pending_key(team):
    return -team-1, KEY


def _player_id(doc, offset):
    return struct.unpack_from('<H', doc.stream, offset+0x8C)[0]


def _native(doc):
    """(offices of the save {team: {record: role}}, teams with an office in an ambiguous row)."""
    if not hasattr(doc, '_captain_rows'):
        table = roster_tables(doc)['YQgr']
        club, person, office = (table.fields[name] for name in ('dXSB', 'XSWT', 'mCcl'))
        records = {}
        for offset in doc.players:
            records.setdefault(_player_id(doc, offset), []).append(offset)
        single, offices, unclear = live_rows(doc, strict=False), {}, set()
        for index in table.active_indices():
            row = table.row(index)
            role, team, pid = office.read_int(row), club.read_int(row), person.read_int(row)
            if not role:
                continue
            if role not in NAMES or pid not in single or len(records.get(pid, ())) != 1:
                unclear.add(team)
            else:
                offices.setdefault(team, {})[records[pid][0]] = role
        doc._captain_rows = offices, unclear
    return doc._captain_rows


def _sorted(roles):
    return tuple(sorted((role, offset) for offset, role in roles.items()))


def stored(doc, team):
    """Offices in the loaded save as ((role, record), ...)."""
    return _sorted(_native(doc)[0].get(team, {}))


def base(doc, team):
    """What is left of them after the staged roster moves."""
    return tuple((role, offset) for role, offset in stored(doc, team) if (offset, 'roster_team') not in doc.pending)


def current(doc, team):
    return doc.pending.get(pending_key(team), base(doc, team))


def role(doc, offset):
    """Office of a player with all staged changes, 0 = none."""
    team = doc.registered_team(offset)
    return 0 if team is None else {o: r for r, o in current(doc, team)}.get(offset, 0)


def settle(doc, pending):
    """After a roster move: who left the team has no office there; a change that is no change any more goes away."""
    for record, key in [k for k in pending if is_key(*k)]:
        team = -record-1
        left = tuple((r, o) for r, o in pending[record, key] if doc.registered_team(o) == team)
        if left == base(doc, team):
            del pending[record, key]
        elif left != pending[record, key]:
            pending[record, key] = left


def check(doc, team, roles):
    count = {kind: sum(role == kind for role, _ in roles) for kind in NAMES}
    if len({offset for _, offset in roles}) != len(roles) or sum(count.values()) != len(roles):
        raise ValueError('Ungültige Angaben zu Kapitän und Assistenten.')
    # Three A without a C exist in new franchises of the game; such a team may stay as it is.
    three = not count[CAPTAIN] and count[ASSISTANT] == 3 == sum(r == ASSISTANT for r, _ in stored(doc, team))
    if count[CAPTAIN] > 1 or count[ASSISTANT] > 2 and not three:
        raise ValueError(f'{doc.team_name(team)}: höchstens ein Kapitän (C) und zwei Assistenten (A).')
    for _, offset in roles:
        if offset not in doc.players or doc.registered_team(offset) != team:
            raise ValueError('Kapitän und Assistenten müssen im Kader dieses Teams stehen.')
        if doc.position(offset) == GOALIE:
            raise ValueError('Torhüter tragen im Spiel weder C noch A.')


def stage(doc, team, roles):
    """roles: ((role, record), ...) = all offices of the team from now on."""
    if team in _native(doc)[1]:
        raise ValueError('Ein Amtsträger dieses Teams steht nicht eindeutig in der Kaderliste des Spielstands.')
    roles = tuple(sorted(roles))
    check(doc, team, roles)
    doc._set_pending({**doc.pending, pending_key(team): roles})


def reset(doc, team):
    doc._set_pending({key: value for key, value in doc.pending.items() if key != pending_key(team)})


def choices(doc, offset):
    """[(menu text, role, offices of the whole team)] for a player. Who takes over an office gives his own one in return,
    so a team that is complete stays complete."""
    team = doc.registered_team(offset)
    if team is None or team in _native(doc)[1] or doc.position(offset) == GOALIE:
        return []
    now = {o: r for r, o in current(doc, team)}
    mine = now.pop(offset, 0)
    name = lambda o: doc.player(o).full_name
    captains, assistants = (sorted((o for o, r in now.items() if r == kind), key=lambda o: name(o).casefold())
                            for kind in (CAPTAIN, ASSISTANT))
    result = []

    def offer(kind, other=None):
        roles, text = {**now, offset: kind}, NAMES[kind]
        if other is not None and mine:
            roles[other] = mine
            text += f', {name(other)} wird {NAMES[mine]}'
        elif other is not None:
            del roles[other]
            text += f' statt {name(other)}'
        result.append((text, kind, _sorted(roles)))
    if mine != CAPTAIN:
        for other in captains or ([None] if mine or len(assistants) < 3 else assistants):
            offer(CAPTAIN, other)
    if mine != ASSISTANT:
        for other in assistants if len(assistants) >= 2 else [None]:
            offer(ASSISTANT, other)
    if mine:
        result.append((f'{NAMES[mine]} entfernen', 0, _sorted(now)))
    return result


def text(doc, roles):
    parts = [f'{MARKS[kind]} '+', '.join(sorted(doc.player(o).full_name for r, o in roles if r == kind))
             for kind in NAMES if any(r == kind for r, _ in roles)]
    return ' · '.join(parts) or 'keine'


def apply(doc, streams):
    """Write the staged offices into the roster rows (after the roster moves; the table CRC follows in build())."""
    wanted = {-record-1: {_player_id(doc, o): r for r, o in roles}
              for (record, key), roles in doc.pending.items() if is_key(record, key)}
    if not wanted:
        return
    target = streams[doc.team_frame] = bytearray(streams.get(doc.team_frame, doc.inner[doc.team_frame].decoded))
    table = tables(bytes(target), {'YQgr'})['YQgr']
    club, person, office = (table.fields[name] for name in ('dXSB', 'XSWT', 'mCcl'))
    written = {team: {} for team in wanted}
    for index in table.active_indices():
        row = table.row(index)
        team, pid = club.read_int(row), person.read_int(row)
        if team not in wanted:
            continue
        kind = wanted[team].get(pid, 0)
        if kind:
            if pid in written[team]:
                raise ValueError('Ein Spieler steht mehrfach in der Kaderliste.')
            written[team][pid] = kind
        if office.read_int(row) != kind:
            at = table.offset+table.row_start+index*table.row_size
            target[at:at+table.row_size] = set_bits(row, office.bit, office.width, kind)
    if written != wanted:
        raise ValueError('Kapitän oder Assistent steht nicht im Kader des Teams.')
