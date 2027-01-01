"""Save staged edits to a file and stage them again on a loaded save (user request 29.11.2026).

Nothing is stored by record offset: players are found by player index (+0x8C) and must also match in name and
birthday, teams by team id and name, stat lines by player, season, type, league and team. Every value goes
through the normal staging rules. DATA and INDEX are never touched here.
"""
import hashlib
import json
import os
import struct
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import nhl27_captains as captains_mod
import nhl27_career as career_mod
import nhl27_stats as stats
import nhl27_staff as staff_mod
from nhl27_rosters import club_rows, single_rows
import nhl27_strategy as strategy_mod  # after nhl27_rosters (tools/ on sys.path)
import nhl27_draft as draft_mod
import nhl27_leaguerules as rules_mod
import nhl27_records as records_mod

FORMAT = 'NHL27-Editor vorgemerkte Änderungen'
VERSION = 1
IDENTITY = ('first_name', 'last_name', 'birth_day', 'birth_month', 'birth_year')
# Follow automatically from another staged value (position, commentator, head) and are never stored.
DERIVED = {'position_group', 'city_audio', 'logo2', 'head_texture'}
PICK_FIELDS = {'pickoverall': lambda pick: pick.overall, 'owner': lambda pick: pick.owner}
LINE_KEYS = {'goalie', 'year', 'game_type', 'league', 'team'}


@dataclass
class Unit:
    """Everything staged for one player, team or stat line; applied completely or not at all."""
    kind: str
    name: str
    before: dict
    values: dict
    target: object = None
    conflicts: list = field(default_factory=list)


@dataclass
class Plan:
    units: list = field(default_factory=list)      # applicable without any question
    conflicts: list = field(default_factory=list)  # the loaded save has a different starting value
    rejected: list = field(default_factory=list)   # (name, reason)
    already: list = field(default_factory=list)    # the loaded save already holds every value
    slot: str = ''


def player_id(doc, offset):
    return struct.unpack_from('<H', doc.stream, offset+0x8C)[0]


def line_identity(line):
    return dict(goalie=line.goalie, year=line.year, game_type=line.game_type, league=line.league, team=line.team)


def _person(doc, offset):
    return dict(player_id=player_id(doc, offset), name=doc.players[offset].full_name,
                identity={k: doc.original(offset, k) for k in IDENTITY})


def _flat(rows):
    return {f'{rank}.{field}': value for rank, row in enumerate(rows) for field, value in row._asdict().items()}


def _record_rows(values):
    return tuple(records_mod.Row(*(values[f'{rank}.{field}'] for field in records_mod.Row._fields))
                 for rank in range(len(values)//len(records_mod.Row._fields)))


def collect(doc):
    """JSON-ready description of everything staged in doc.pending."""
    units = {}
    for (offset, key), value in sorted(doc.pending.items()):
        if rules_mod.is_league_key(offset, key):
            rule = rules_mod.parse_league_key(key)
            unit = units.setdefault(('league',), dict(kind='league', name='Liga (NHL)', before={}, values={}))
            unit['before'][rule.name] = doc.league_rules.value(rule)
            unit['values'][rule.name] = value
            continue
        if draft_mod.is_draft_key(offset, key):
            pick = doc.draft.picks[draft_mod.parse_draft_key(offset)]
            unit = units.setdefault(('draft', pick.row), dict(
                kind='draft', name=f'Draft {draft_mod.season(pick.year)} Runde {pick.round} · {doc.team_name(pick.orig)}',
                pick=dict(year=pick.year, round=pick.round, orig=pick.orig), before={}, values={}))
            name = key.removeprefix('draft.')
            unit['before'][name] = PICK_FIELDS[name](pick)
            unit['values'][name] = value
            continue
        if strategy_mod.is_strategy_key(offset, key):
            team = strategy_mod.parse_strategy_key(offset)
            name = key.removeprefix('strategy.')
            unit = units.setdefault(('strategy', team), dict(
                kind='strategy', name=doc.team_records[team].name, team_id=team, before={}, values={}))
            unit['before'][name] = strategy_mod.original_value(doc.strategies, team, name)
            unit['values'][name] = value
            continue
        if staff_mod.is_staff_key(offset, key):
            kind, number = staff_mod.parse_staff_key(offset)
            name = key.removeprefix('staff.')
            person = doc.staff.people(kind)[number]
            unit = units.setdefault(('staff', kind, number), dict(
                kind='staff', staff_kind=kind, staff_id=number, name=person.name, before={}, values={}))
            unit['before'][name] = staff_mod.original_value(doc.staff, kind, number, name)
            unit['values'][name] = value
            continue
        if records_mod.is_key(offset, key):
            place = records_mod.parse_key(offset)
            owner = 'Liga (NHL)' if place.list == records_mod.LEAGUE else doc.team_name(place.team)
            units[('records', offset)] = dict(kind='records', name=f'Rekord · {records_mod.title(place)} · {owner}', record=place._asdict(),
                                              before=_flat(records_mod.stored(doc, place)), values=_flat(value))
            continue
        if captains_mod.is_key(offset, key):
            team = -offset-1
            old, new = ({o: r for r, o in roles} for roles in (captains_mod.stored(doc, team), value))
            people = {str(player_id(doc, o)): o for o in {**old, **new}}
            units[('captains', team)] = dict(
                kind='captains', name=doc.team_records[team].name, team_id=team, people=[_person(doc, o) for o in people.values()],
                before={pid: old.get(o, 0) for pid, o in people.items()},
                values={pid: new.get(o, 0) for pid, o in people.items()})
            continue
        if offset < 0:
            team = -offset-1
            name = key.removeprefix('team.')
            if name in DERIVED:
                continue
            unit = units.setdefault(('team', team), dict(
                kind='team', name=doc.team_records[team].name, team_id=team, before={}, values={}))
            unit['before'][name] = doc.original_team_values(team)[name]
            unit['values'][name] = value
            continue
        if key in DERIVED or key.startswith('active_') and doc.own_player(offset):      # the latter follow the experience points
            continue
        identity = _person(doc, offset)
        if career_mod.is_key(key):
            unit = units.setdefault(('career', offset), dict(kind='career', **identity, before={}, values={}))
            unit['before'][key], unit['values'][key] = career_mod.stored(doc, key), value
            continue
        parsed = stats.parse_stat_key(key)
        if parsed:
            goalie, index, name = parsed
            line = stats.find_line(doc, goalie, index)
            unit = units.setdefault(('stat', goalie, index), dict(
                kind='stat', **identity, line=line_identity(line), before={}, values={}))
            unit['before'][name] = line.values[name]
            unit['values'][name] = value
        else:
            unit = units.setdefault(('player', offset), dict(kind='player', **identity, before={}, values={}))
            unit['before'][key] = doc.original(offset, key)
            unit['values'][key] = value
    return dict(format=FORMAT, version=VERSION, slot=doc.slot_name,
                source_data_sha256=hashlib.sha256(doc.data).hexdigest(), units=list(units.values()))


def write(doc, path):
    """Write through a temporary sibling, so an existing file is never left half written."""
    content = collect(doc)
    if not content['units']:
        raise ValueError('Es ist nichts geändert.')
    path = Path(path)
    if path.suffix.lower() != '.json':
        # Also keeps DATA, INDEX and save ZIPs safe from being overwritten.
        raise ValueError('Bitte einen Dateinamen mit der Endung .json wählen.')
    temporary = path.with_name(path.name+'.neu')
    try:
        handle = temporary.open('x', encoding='utf-8')
    except FileExistsError:
        raise ValueError(f'{temporary.name} existiert bereits.') from None
    try:
        with handle:
            json.dump(content, handle, indent=1, ensure_ascii=False)
        if json.loads(temporary.read_text(encoding='utf-8')) != content:
            raise ValueError('Rückleseprüfung fehlgeschlagen.')
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return content


def _valid(raw):
    if not (isinstance(raw, dict) and raw.get('kind') in ('player', 'team', 'stat', 'staff', 'strategy', 'draft', 'league',
                                                               'captains', 'records', 'career')
            and isinstance(raw.get('name'), str)
            and isinstance(raw.get('before'), dict) and isinstance(raw.get('values'), dict)
            and raw['values'] and raw['before'].keys() == raw['values'].keys()
            and not DERIVED & raw['values'].keys()
            and all(type(v) in (int, str) for d in (raw['before'], raw['values']) for v in d.values())):
        return False
    if raw['kind'] in ('team', 'strategy'):
        return type(raw.get('team_id')) is int
    if raw['kind'] == 'captains':
        people = raw.get('people')
        return (type(raw.get('team_id')) is int and isinstance(people, list)
                and all(isinstance(p, dict) and type(p.get('player_id')) is int and isinstance(p.get('name'), str)
                        and isinstance(p.get('identity'), dict) and p['identity'].keys() == set(IDENTITY) for p in people)
                and sorted(str(p['player_id']) for p in people) == sorted(raw['values'])
                and all(v in (0, 1, 2) and type(v) is int for d in (raw['before'], raw['values']) for v in d.values()))
    if raw['kind'] == 'records':
        place = raw.get('record')
        if not (isinstance(place, dict) and place.keys() == set(records_mod.Place._fields) and place['list'] in records_mod.CATEGORIES
                and type(place['category']) is int and type(place['team']) is int):
            return False
        empty = _flat([records_mod.EMPTY]*(records_mod.PLACES if place['list'] == records_mod.LEAGUE else 1))
        return all(side.keys() == empty.keys() and all(type(side[key]) is type(value) for key, value in empty.items())
                   for side in (raw['before'], raw['values']))
    if raw['kind'] == 'league':
        return raw['values'].keys() <= rules_mod.WRITABLE.keys() and all(
            type(v) is int for d in (raw['before'], raw['values']) for v in d.values())
    if raw['kind'] == 'draft':
        pick = raw.get('pick')
        return (isinstance(pick, dict) and pick.keys() == {'year', 'round', 'orig'}
                and all(type(v) is int for v in pick.values()) and raw['values'].keys() <= PICK_FIELDS.keys())
    if raw['kind'] == 'staff':
        return raw.get('staff_kind') in ('coach', 'scout', 'free') and type(raw.get('staff_id')) is int
    if not (type(raw.get('player_id')) is int and isinstance(raw.get('identity'), dict)
            and raw['identity'].keys() == set(IDENTITY)):
        return False
    if raw['kind'] == 'player':
        return True
    if raw['kind'] == 'career':
        return all(career_mod.is_key(key) and type(v) is int for d in (raw['before'], raw['values']) for key, v in d.items())
    line = raw.get('line')
    return (isinstance(line, dict) and line.keys() == LINE_KEYS and type(line['goalie']) is bool
            and all(type(line[k]) is int for k in LINE_KEYS-{'goalie'}))


def _checked_units(content):
    if not isinstance(content, dict) or content.get('format') != FORMAT:
        raise ValueError('Das ist keine Datei mit gesicherten Änderungen.')
    if content.get('version') != VERSION or not isinstance(content.get('units'), list):
        raise ValueError('Unbekannte Version der Datei mit gesicherten Änderungen.')
    seen = set()
    for raw in content['units']:
        if not _valid(raw):
            raise ValueError('Die Datei ist beschädigt. Es wurde nichts geladen.')
        where = (raw['kind'], raw.get('team_id'), raw.get('player_id'), json.dumps(raw.get('line'), sort_keys=True),
                 raw.get('staff_kind'), raw.get('staff_id'), json.dumps(raw.get('pick'), sort_keys=True),
                 json.dumps(raw.get('record'), sort_keys=True))
        if where in seen:
            raise ValueError('Die Datei enthält denselben Eintrag mehrfach. Es wurde nichts geladen.')
        seen.add(where)
    return content['units']


def _find_player(doc, raw, by_id, staged):
    offsets = by_id.get(raw['player_id'], [])
    if len(offsets) != 1:
        raise ValueError('Spieler-ID in diesem Save nicht eindeutig vorhanden.')
    offset, = offsets
    # A rename or birthday from this file that was already exported still counts as the same person.
    changed = staged.get(raw['player_id'], {})
    for key in IDENTITY:
        stored = raw['identity'][key]
        if doc.original(offset, key) not in (stored, changed.get(key, stored)):
            raise ValueError(f'Unter dieser Spieler-ID steht ein anderer Spieler: {doc.players[offset].full_name}.')
    return offset


def _find_stat_line(doc, raw, offset):
    lines, error = stats.stat_table(doc)
    if error:
        raise ValueError('Statistikbereich in diesem Save nicht lesbar.')
    found = [line for line in lines if line.player == raw['player_id'] and line_identity(line) == raw['line']]
    if len(found) != 1 or stats.player_offset(doc, found[0]) != offset:
        raise ValueError('Statistikzeile in diesem Save nicht eindeutig vorhanden.')
    line, = found
    if stats.locked_reason(line):
        raise ValueError(stats.locked_reason(line))
    # Goalie games, wins, losses and OT losses stay locked, also through a file.
    editable = ({'shutouts', 'shots_against', 'goals_against', 'toi', 'assists'} if line.goalie
                else set(stats.SKATER_EDIT))
    if not raw['values'].keys() <= editable or any(type(v) is not int for v in raw['values'].values()):
        raise ValueError('Enthält gesperrte Statistikfelder.')
    return line


def _find_team(doc, raw):
    team = raw['team_id']
    if team not in doc.team_records:
        raise ValueError('Dieses Team gibt es im geladenen Save nicht.')
    values = {**doc.original_team_values(team), **raw['values']}
    if doc.team_records[team].name not in (raw['name'], f"{values['city']} {values['name']}"):
        raise ValueError('Unter dieser Team-ID steht ein anderes Team.')
    return team


def _find_staff(doc, raw):
    kind, number = raw['staff_kind'], raw['staff_id']
    group = doc.staff.people(kind)
    # A rename from this file that was already exported still counts as the same person.
    person = group.get(number)
    names = {raw['name']}
    if person is not None and ('first' in raw['values'] or 'last' in raw['values']):
        names.add(f"{raw['values'].get('first', person.first)} {raw['values'].get('last', person.last)}".strip())
    if person is None or person.name not in names:
        raise ValueError('Diesen Mitarbeiter gibt es im geladenen Save nicht (ID und Name müssen passen).')
    return kind, number


def _find_captains(doc, raw, by_id, staged):
    """(team, {player id as text: record}). Who holds an office in the loaded save but not in the file joins both sides."""
    team = _find_team(doc, {**raw, 'values': {}})
    people = {str(p['player_id']): _find_player(doc, p, by_id, staged) for p in raw['people']}
    for _, offset in captains_mod.stored(doc, team):
        pid = str(player_id(doc, offset))
        if pid not in people:
            people[pid] = offset
            raw['before'][pid] = raw['values'][pid] = 0
    return team, people


def _find_strategy_team(doc, raw):
    team = _find_team(doc, {**raw, 'values': {}})
    if not doc.strategy_editable(team):
        raise ValueError('Für dieses Team sind Strategien nicht bearbeitbar.')
    if not raw['values'].keys() <= strategy_mod.SETTINGS.keys() or any(
            type(v) is not int for v in raw['values'].values()):
        raise ValueError('Enthält unbekannte Strategiefelder.')
    return team


def _find_pick(doc, raw):
    if doc.draft is None:
        raise ValueError('In diesem Save wurde keine eindeutige Draft-Tabelle gefunden.')
    pick = raw['pick']
    rows = [p.row for p in doc.draft.picks.values()
            if (p.year, p.round, p.orig) == (pick['year'], pick['round'], pick['orig'])]
    if len(rows) != 1:
        raise ValueError('Diesen Pick gibt es im geladenen Save nicht eindeutig.')
    return rows[0]


def _find_records(doc, raw, staged):
    place = records_mod.Place(**raw['record'])
    if records_mod.lists(doc) is None or place not in records_mod.lists(doc).rows:
        raise ValueError('Diese Rekordliste gibt es im geladenen Save nicht.')
    known = records_mod.stored(doc, place)
    for row in _record_rows(raw['values']):
        if row.number == records_mod.NOBODY or any((row.number, records_mod.name(row)) == (r.number, records_mod.name(r)) for r in known):
            continue
        offset, new = records_mod.player_numbers(doc).get(row.number), staged.get(row.number, {})
        if offset is None:
            raise ValueError(f'{records_mod.name(row)}: Diesen Spieler gibt es im geladenen Save nicht.')
        player = doc.players[offset]
        renamed = f"{new.get('first_name', player.first_name)} {new.get('last_name', player.last_name)}"
        if records_mod.name(row) not in (player.full_name, renamed):
            raise ValueError(f'Unter dieser Spieler-ID steht ein anderer Spieler: {player.full_name}.')
    return place


def _find_career(doc, offset):
    if not career_mod.available(doc) or offset != doc.career.player:
        raise ValueError('Erfahrungspunkte gibt es nur für den eigenen Spieler eines Be-a-Pro-Spielstands.')
    return offset


def _find_league(doc):
    if doc.league_rules is None:
        raise ValueError('In diesem Save wurden die Ligaregeln (leaguestates) nicht eindeutig gefunden.')
    return 'league'


def _current(doc, unit, key):
    if unit.kind == 'captains':
        team, people = unit.target
        return {o: r for r, o in captains_mod.stored(doc, team)}.get(people[key], 0)
    if unit.kind == 'records':
        return _flat(records_mod.stored(doc, unit.target))[key]
    if unit.kind == 'career':
        return career_mod.stored(doc, key)
    if unit.kind == 'league':
        return doc.league_rules.value(rules_mod.WRITABLE[key])
    if unit.kind == 'draft':
        return PICK_FIELDS[key](doc.draft.picks[unit.target])
    if unit.kind == 'strategy':
        return strategy_mod.original_value(doc.strategies, unit.target, key)
    if unit.kind == 'staff':
        return staff_mod.original_value(doc.staff, *unit.target, key)
    if unit.kind == 'team':
        return doc.original_team_values(unit.target)[key]
    return unit.target.values[key] if unit.kind == 'stat' else doc.original(unit.target, key)


def _already_moved(doc, offset, destination):
    """Same rule as stage_roster_move: the team id alone is not enough, rights-only players carry it too."""
    row = (club_rows if doc.be_a_pro else single_rows)(doc).get(player_id(doc, offset))
    return (doc.original(offset, 'roster_team') == destination and doc.stream[offset+0x14D] != 1
            and row is not None and doc.roster_table().fields['dXSB'].read_int(row[1]) == destination)


def read(doc, path):
    """Compare a file with the loaded save; nothing is staged yet."""
    try:
        content = json.loads(Path(path).read_text(encoding='utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValueError('Die Datei ist nicht lesbar. Es wurde nichts geladen.') from None
    raws = _checked_units(content)
    plan = Plan(slot=str(content.get('slot', '')))
    by_id = {}
    for offset in doc.players:
        by_id.setdefault(player_id(doc, offset), []).append(offset)
    staged = {raw['player_id']: raw['values'] for raw in raws if raw['kind'] == 'player'}
    for raw in raws:
        unit = Unit(raw['kind'], raw['name'] + {'stat': ' (Statistik)', 'career': ' (Erfahrungspunkte)'}.get(raw['kind'], ''),
                    raw['before'], raw['values'])
        try:
            if unit.kind == 'team':
                unit.target = _find_team(doc, raw)
            elif unit.kind == 'strategy':
                unit.target = _find_strategy_team(doc, raw)
            elif unit.kind == 'captains':
                unit.target = _find_captains(doc, raw, by_id, staged)
            elif unit.kind == 'records':
                unit.target = _find_records(doc, raw, staged)
            elif unit.kind == 'draft':
                unit.target = _find_pick(doc, raw)
            elif unit.kind == 'league':
                unit.target = _find_league(doc)
            elif unit.kind == 'staff':
                unit.target = _find_staff(doc, raw)
            else:
                unit.target = _find_player(doc, raw, by_id, staged)
                if unit.kind == 'stat':
                    unit.target = _find_stat_line(doc, raw, unit.target)
                elif unit.kind == 'career':
                    unit.target = _find_career(doc, unit.target)
            current = {key: _current(doc, unit, key) for key in unit.values}
            move = unit.values.get('roster_team') if unit.kind == 'player' else None
            done = current == unit.values and (move is None or _already_moved(doc, unit.target, move))
        except KeyError as error:
            plan.rejected.append((unit.name, f'Unbekanntes Feld {error}.'))
            continue
        except ValueError as error:
            plan.rejected.append((unit.name, str(error)))
            continue
        if done:
            plan.already.append(unit)
            continue
        unit.conflicts = [key for key, value in current.items()
                          if value not in (unit.before[key], unit.values[key])]
        (plan.conflicts if unit.conflicts else plan.units).append(unit)
    return plan


def _stage_unit(doc, unit):
    if unit.kind == 'league':
        saved = dict(doc.pending)
        try:
            for name, value in unit.values.items():
                doc.stage_league_rule(rules_mod.WRITABLE[name], value)
        except ValueError:
            doc._set_pending(saved)
            raise
    elif unit.kind == 'captains':
        team, people = unit.target
        captains_mod.stage(doc, team, [(value, people[pid]) for pid, value in unit.values.items() if value])
    elif unit.kind == 'records':
        records_mod.stage(doc, unit.target, _record_rows(unit.values))
    elif unit.kind == 'career':
        career_mod.restore(doc, unit.values)
    elif unit.kind == 'draft':
        if 'pickoverall' in unit.values:
            doc.stage_draft_values({unit.target: unit.values['pickoverall']})
        if 'owner' in unit.values:
            doc.stage_pick_owners({unit.target: unit.values['owner']})
    elif unit.kind == 'strategy':
        doc.stage_strategy(unit.target, unit.values)
    elif unit.kind == 'staff':
        doc.stage_staff(*unit.target, unit.values)
    elif unit.kind == 'team':
        doc.stage_team(unit.target, unit.values)
    elif unit.kind == 'stat':
        line = unit.target
        values = {**line.values, **unit.values}
        if not line.goalie and values['points'] != values['goals']+values['assists']:
            raise ValueError('Punkte passen nicht zu Toren und Assists.')
        stats.check_line(line, doc.inner[stats.STATS_FRAME].decoded[line.at:line.at+line.size], values)
        pending = dict(doc.pending)
        offset = stats.player_offset(doc, line)
        for key, value in unit.values.items():
            if value != line.values[key]:
                pending[offset, stats.stat_key(line, key)] = value
        doc._set_pending(pending)
    else:
        fields = dict(unit.values)
        destination, owner = fields.pop('roster_team', None), fields.pop('roster_owner', None)
        if owner is not None:
            doc.stage_rights({unit.target: owner})
        if destination is not None:   # stage_roster_move drops a move that is already done
            doc.stage_roster_move(unit.target, destination)
        if fields:
            doc.stage(unit.target, fields)


def apply(doc, plan, with_conflicts=False):
    """Replace everything staged by the file's edits. Returns (staged units, [(name, reason)]).
    If no unit can be staged, the previously staged edits stay."""
    before = dict(doc.pending)
    waiting = plan.units + (plan.conflicts if with_conflicts else [])
    done, errors = [], []
    try:
        doc._set_pending({})
        # Roster moves can depend on each other: retry until a round brings no further progress.
        while waiting:
            failed, errors = [], []
            for unit in waiting:
                saved = dict(doc.pending)
                try:
                    _stage_unit(doc, unit)
                    done.append(unit)
                except (ValueError, KeyError, TypeError, struct.error) as error:
                    doc._set_pending(saved)
                    failed.append(unit)
                    errors.append((unit.name, str(error)))
            if len(failed) == len(waiting):
                break
            waiting = failed
        if not done:
            doc._set_pending(before)
    except Exception:
        doc._set_pending(before)
        raise
    return done, errors


def free_space(doc):
    """(bytes the stored save may grow inside the existing DATA, True when enlarging DATA is locked).

    Same limit and INDEX rule as NHL27Document.build."""
    from nhl27_profile import index_allows_growth       # that module imports this one's neighbours, so not at the top
    end = doc.main_record['spans'][-1][1]
    limit = min((a for r in doc.records for a, b in r['spans'] if a >= end), default=len(doc.data))
    return limit-end, not index_allows_growth(doc.records, doc.index)


def summary(plan):
    names = {'player': 'Spieler', 'team': 'Teams', 'stat': 'Statistikzeilen', 'staff': 'Mitarbeiter',
             'strategy': 'Teamstrategien', 'draft': 'Draft-Picks', 'league': 'Ligaregeln',
             'captains': 'Kapitäne', 'records': 'Rekorde', 'career': 'Pro-Werte'}
    count = Counter(unit.kind for unit in plan.units+plan.conflicts)
    return ', '.join(f'{number} {names[kind]}' for kind, number in count.items()) or 'nichts'
