"""Staged moves of players, using live native roster rows: inside an NHL organisation, or to another one (transfer, 01.01.2027).

Transfer: what the game itself writes was read from 42 trades in saves of the user (BeAGM9, 22.09.2027 to 01.03.2028), all alike: date at 0xDC
(joined the organisation), 0xDE (last roster move) and 0x11C (last trade), new owner, former owner at 0x1B0 and 0x1B6, 0x177 = 1, 0x17A = 0
(both not understood), once more the date at 0xE8 and the kind of the last roster move at 0x183 (1 trade, 2 signed, 4 sent down, 5 called up, 7 waivers; 4 as well for
those who go to a farm team). Players of the NHL roster went to the NHL roster, those of the farm team to the farm team. GAME-CONFIRMED
when written by the editor (01.01.2027, 16 players of two NHL rosters, simulated past the deadline day; two of farm teams in a second save).
The game clears 0x11C and 0x1B6 of a traded player some time later, its own trades included.

Be a Pro (four trades of summer 2026 in saves of the user): there the game only writes the new owner, 0x11C, 0x177 = 1 and the former owner at
0x1B6; the other dates, 0x183 and 0x1B0 stay empty. 0x17A went both ways, so it is left alone. The clubs of the own player stand in his
career part as well (nhl27_career.CLUBS). GAME-CONFIRMED when written by the editor (01.01.2027).

Be a Pro, up and down (01.01.2027, read from hundreds of moves of the game in saves of the user): the team, the day at 0x124 and the kind at
0x177 (1 trade, 2 signed, 4 sent down, 5 called up, 6 first contract). Juniors and national teams give a player further roster rows, which
stay as they are. A talent who comes up keeps them too and gets a new row with the same number and role. Kept by the game when written by
the editor, and the own player played for the farm team (01.01.2027). The lines: nhl27_lines.

Talents a club only has the rights of, and signed ones who still play elsewhere (01.01.2027, 14 trades of the game in two franchises, one in Be a
Pro): the same fields, but the player keeps his team and has no roster row, only the owner changes ('roster_owner'). GAME-CONFIRMED when written by
the editor in a franchise (01.01.2027), not in Be a Pro. Draft picks: nhl27_draft.
"""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

TOOLS = str(Path(__file__).resolve().parents[1]/'tools')
if TOOLS not in sys.path:
    sys.path.append(TOOLS)
from nhl_db_schema import tables, update_header_crc
from nhl25_editor_core import Field
from nhl27_team_records import club_records, farm_link, set_bits
from nhl27_stats import date_to_day
from nhl27_lines import refill


class MovementField(Field):
    def read(self, stream, start):
        return int.from_bytes(stream[start+self.offset:start+self.offset+self.size], 'little',
                              signed=self.key in ('roster_team','roster_owner'))


MOVEMENT_FIELDS = {
    f.key:f for f in (
        MovementField('roster_team','Kaderzuordnung',0x11A,2,maximum=511,group='Kader'),
        MovementField('roster_owner','Pro-Team',0x1AF,maximum=127,group='Kader'),
        MovementField('roster_number','Trikotnummer im Kader',0x176,maximum=99,group='Kader'),
        MovementField('contract_status','Vertragsstatus',0x14D,group='Kader'),
        MovementField('needs_entry_level_contract','Einstiegsvertrag noch benötigt',0x14F,maximum=1,group='Kader'),
        MovementField('trade_joined','Beim Verein seit',0xDC,2,maximum=65535,group='Kader'),
        MovementField('trade_moved','Letzte Kaderbewegung',0xDE,2,maximum=65535,group='Kader'),
        MovementField('trade_day','Letzter Transfer',0x11C,2,maximum=65535,group='Kader'),
        MovementField('trade_e8','Datum E8',0xE8,2,maximum=65535,group='Kader'),
        MovementField('trade_177','Transfermerkmal 177',0x177,group='Kader'),
        MovementField('trade_124','Letzte Kaderbewegung (Be a Pro)',0x124,2,maximum=65535,group='Kader'),
        MovementField('trade_17a','Transfermerkmal 17A',0x17A,group='Kader'),
        MovementField('trade_kind','Art der Kaderbewegung',0x183,group='Kader'),
        MovementField('trade_from','Voriger Verein',0x1B0,group='Kader'),
        MovementField('trade_from_last','Voriger Verein (letzter Transfer)',0x1B6,group='Kader'),
    )
}
TRADE_KEYS = tuple(key for key in MOVEMENT_FIELDS if key.startswith('trade_'))


def moving(pending):
    """Whether a player changes his team or his owner."""
    return any(key in ('roster_team','roster_owner') for offset,key in pending)


def roster_tables(doc):
    if doc.roster_frame is None:
        raise ValueError('Der Save enthält keine bearbeitbare Kaderdatenbank.')
    if not hasattr(doc, '_native_roster_tables'):
        doc._native_roster_tables = tables(doc.inner[doc.roster_frame].decoded, {'YQgr','MuLx'})
    result = doc._native_roster_tables
    if 'YQgr' not in result:
        raise ValueError('Die native Kaderliste fehlt.')
    return result


def live_rows(doc, strict=True):
    """{player index: (row, bytes)} of valid YQgr rows.

    In-season saves can hold two valid rows for one player (BeAGM7 13.11.2026: 3 players, different teams;
    meaning not assigned). strict (roster moves) rejects that; strict=False (display only) leaves those
    players out instead."""
    t = roster_tables(doc)['YQgr']
    result, ambiguous = {}, set()
    for i in t.active_indices():
        row = t.row(i)
        pid = t.fields['XSWT'].read_int(row)
        if pid in result or pid in ambiguous:
            if strict:
                raise ValueError(f'Mehrere gültige Kaderzeilen für Spielerindex {pid}. '
                                 'Kaderwechsel in diesem Save nicht möglich.')
            result.pop(pid, None)
            ambiguous.add(pid)
            continue
        result[pid] = (i,row)
    return result


def single_rows(doc):
    """live_rows without the players who have several rows, read once."""
    if not hasattr(doc,'_registered_rows'):
        doc._registered_rows = live_rows(doc,strict=False)
    return doc._registered_rows


def club_rows(doc):
    """{player index: (row, bytes)} a move works on: in Be a Pro the row of the NHL or farm team the player is with, in a franchise his only one."""
    if not doc.be_a_pro:
        return live_rows(doc)
    if not hasattr(doc,'_club_rows'):
        t = roster_tables(doc)['YQgr']
        teams = {struct.unpack_from('<H',doc.stream,o+0x8C)[0]:raw_team(doc,o) for o in doc.players}
        rows = ((i,t.row(i)) for i in t.active_indices())
        doc._club_rows = {pid:(i,row) for i,row in rows if doc.team_league(t.fields['dXSB'].read_int(row)) in (0,1)
                          and teams.get(pid:=t.fields['XSWT'].read_int(row))==t.fields['dXSB'].read_int(row)}
    return doc._club_rows


def squads(doc):
    """{team: {player index}} of all roster rows, in Be a Pro with the junior clubs and national teams."""
    if not hasattr(doc,'_squads'):
        t = roster_tables(doc)['YQgr']
        doc._squads = {}
        for i in t.active_indices():
            row = t.row(i)
            doc._squads.setdefault(t.fields['dXSB'].read_int(row),set()).add(t.fields['XSWT'].read_int(row))
    return doc._squads


def system(doc, team):
    if team not in club_records(doc):
        raise ValueError('Unbekannte Mannschaft.')
    if not hasattr(doc,'_roster_system_links'):
        native = SimpleNamespace(team_records=club_records(doc), players=doc.players,
                                 team_league=doc.team_league,
                                 team_ids=lambda o:(raw_team(doc,o),raw_owner(doc,o)))
        doc._roster_system_links = {r.id:farm_link(native,r.id)[0]
                                    for r in club_records(doc).values() if r.league==0}
    links = doc._roster_system_links
    if doc.team_league(team) == 0:
        farm = links.get(team)
        if farm is not None:
            return team,farm
    elif doc.team_league(team) == 1:
        parents = [parent for parent,farm in links.items() if farm==team]
        if len(parents)==1:
            return parents[0],team
    raise ValueError('NHL- und Farmteam sind für diese Mannschaft nicht eindeutig zugeordnet.')


def raw_team(doc, offset):
    return struct.unpack_from('<h',doc.stream,offset+0x11A)[0]


def raw_owner(doc, offset):
    return struct.unpack_from('<b',doc.stream,offset+0x1AF)[0]


def tradeable(doc, offset):
    """Under contract and on the roster of a club or its farm team, so he can go to any other club."""
    owner = raw_owner(doc,offset)
    if owner<0 or doc.stream[offset+0x14D]!=0 or doc.game_date is None:
        return False
    try:
        if raw_team(doc,offset) not in system(doc,owner):
            return False
        if doc.be_a_pro:
            # Juniors and national teams give a player a second row; what a trade does to it is unknown.
            pid = struct.unpack_from('<H',doc.stream,offset+0x8C)[0]
            return (pid in single_rows(doc) and pid in club_rows(doc)
                    and (doc.career is None or offset!=doc.career.player or doc.career.clubs==system(doc,owner)[::-1]))
        return True
    except ValueError:
        return False


def rights_only(doc, offset):
    """Belongs to a club, but plays elsewhere (juniors, other leagues), with or without a contract: a trade only changes the owner."""
    if (doc.stream[offset+0x14D] not in (0,1) or doc.team_league(raw_team(doc,offset)) in (0,1) or doc.game_date is None
            or doc.own_player(offset)):     # the career part of the own player would not follow
        return False
    try:
        return raw_owner(doc,offset)>=0 and bool(system(doc,raw_owner(doc,offset)))
    except ValueError:
        return False


def rights_values(doc, offset, club):
    if not rights_only(doc,offset) or club not in club_records(doc) or doc.team_league(club)!=0 or not system(doc,club):
        raise ValueError('Die Rechte an diesem Spieler lassen sich nicht transferieren.')
    day,owner = date_to_day(doc.game_date),raw_owner(doc,offset)
    if doc.be_a_pro:
        return dict(roster_owner=club,trade_day=day,trade_177=1,trade_from_last=owner)
    values = dict(roster_owner=club,trade_joined=day,trade_moved=day,trade_e8=day,trade_day=day,trade_177=1,trade_17a=0,trade_kind=1,
                  trade_from=owner,trade_from_last=owner)
    return values if doc.stream[offset+0x14D] else {**values,'roster_number':0}


def transfer_targets(doc, offset):
    """[team] a player can be traded to, by name: NHL rosters, or farm teams for a player of a farm team."""
    if not tradeable(doc,offset):
        return []
    team,owner = doc.team_ids(offset)
    farm = team!=owner
    result = []
    for club in club_records(doc).values():
        if club.league==0 and club.id!=owner:
            try:
                result.append(system(doc,club.id)[farm])
            except ValueError:
                pass
    return sorted(result,key=lambda team:doc.team_name(team).casefold())


@dataclass
class MovePlan:
    player_values: dict
    database: bytes


def plan_moves(doc):
    moves = {o:v for (o,k),v in doc.pending.items() if o>=0 and k=='roster_team'}
    rights = {o:v for (o,k),v in doc.pending.items() if o>=0 and k=='roster_owner'}
    original_db = doc.inner[doc.roster_frame].decoded
    result = {offset:rights_values(doc,offset,club) for offset,club in rights.items()}
    if not moves:
        return MovePlan(result,original_db)
    db = roster_tables(doc)
    t = db['YQgr']
    native = club_rows(doc)
    working = {pid:[i,bytearray(row)] for pid,(i,row) in native.items()}
    known = {i for i,row in native.values()}
    for i in t.active_indices():
        if i not in known:                      # Be a Pro: rows of juniors and national teams, they keep their places
            working[-i-1] = [i,bytearray(t.row(i))]
    others = {t.fields['XSWT'].read_int(row):row for key,(i,row) in working.items() if key<0}
    registered = Counter(t.fields['XSWT'].read_int(row) for i,row in working.values())
    free = t.free_indices()
    count,deleted = t.row_count,t.deleted_count
    changed_teams = set()
    moving_ids = {struct.unpack_from('<H',doc.stream,o+0x8C)[0] for o in moves}
    used_numbers = {}
    for pid,(i,row) in working.items():
        if pid not in moving_ids:
            team = t.fields['dXSB'].read_int(row)
            used_numbers.setdefault(team,set()).add(t.fields['sVRt'].read_int(row))
    for offset,destination in sorted(moves.items()):
        if offset not in doc.players or type(destination) is not int:
            raise ValueError('Ungültiger Kaderwechsel.')
        parent,farm = system(doc,destination)
        current,owner = raw_team(doc,offset),rights.get(offset,raw_owner(doc,offset))
        trade = owner!=parent and tradeable(doc,offset)
        if not trade and (owner not in (-1,parent) or (current not in (parent,farm) and owner!=parent)):
            raise ValueError('Der Spieler gehört nicht zu diesem NHL-/Farmteam-System.')
        pid = struct.unpack_from('<H',doc.stream,offset+0x8C)[0]
        if trade and pid not in native:
            raise ValueError('Der Spieler steht in keinem Kader und kann deshalb nicht transferiert werden.')
        if pid in native:
            index,old_row = native[pid]
            old_team = t.fields['dXSB'].read_int(old_row)
            changed_teams.add(old_team)
            role = t.fields['QgFs'].read_int(old_row)
            old_number = t.fields['sVRt'].read_int(old_row)
        else:
            old_team = None
            role = 1 if doc.position(offset)==4 else 4 if doc.position(offset)==3 else 9
            old_number = doc.stream[offset+0x176] or doc.original(offset,'jersey')
            if pid in others:
                role = t.fields['QgFs'].read_int(others[pid])
                old_number = t.fields['sVRt'].read_int(others[pid])
            registered[pid] += 1
            if free:
                index = free.pop(0)
                deleted -= 1
            elif count < t.capacity:
                index = count
                count += 1
            else:
                raise ValueError('Die native Kaderliste hat keinen freien Eintrag mehr.')
        used = used_numbers.setdefault(destination,set())
        # A free number near the old one; how the game chooses is not known (20 of 30 rebuilt trades got the same one).
        choices = [old_number,*(range(old_number+1,99) if trade else ()),doc.original(offset,'jersey'),*range(1,99)]
        number = next((n for n in choices if 1<=n<=98 and n not in used),None)
        if number is None:
            raise ValueError('Keine freie Trikotnummer im Zielkader.')
        used.add(number)
        # A new club must not inherit the old club's line/captain assignments.
        row = bytes(t.row_size)
        for name,value in {'dXSB':destination,'XSWT':pid,'QgFs':role,'sVRt':number}.items():
            f = t.fields[name]
            row = set_bits(row,f.bit,f.width,value)
        working[pid] = [index,bytearray(row)]
        changed_teams.add(destination)
        values = {'roster_team':destination,'roster_number':number}
        status = doc.stream[offset+0x14D]
        if status not in (0,1,255):
            raise ValueError('Diesen Vertragsstatus bitte zuerst im Spiel abschließen, bevor der Kader geändert wird.')
        activating = status!=0 or owner==-1
        if activating:
            values.update(roster_owner=parent,contract_status=0,needs_entry_level_contract=0)
            values['term'] = doc.pending.get((offset,'term'),doc.original(offset,'term')) or 3
            values['contract_type'] = doc.pending.get((offset,'contract_type'),1)
        if trade and doc.be_a_pro:
            values.update(roster_owner=parent,trade_day=date_to_day(doc.game_date),trade_177=1,trade_from_last=owner)
        elif trade:
            day = date_to_day(doc.game_date)
            values.update(roster_owner=parent,trade_joined=day,trade_moved=day,trade_e8=day,trade_day=day,trade_177=1,trade_17a=0,
                          trade_kind=1 if destination==parent else 4,trade_from=owner,trade_from_last=owner)
        elif doc.be_a_pro and doc.game_date is not None:
            values.update(trade_124=date_to_day(doc.game_date),trade_177=6 if activating else 5 if destination==parent else 4)
        term = doc.pending.get((offset,'term'),values.get('term',doc.original(offset,'term')))
        if term<=0:
            raise ValueError('Für diesen Kaderwechsel wird ein laufender Vertrag benötigt.')
        salary = doc.pending.get((offset,'salary'),doc.original(offset,'salary'))
        if salary<=0:
            raise ValueError('Für diesen Kaderwechsel wird ein gültiges Gehalt benötigt.')
        # Payroll totals (fPnG, finance+0x34) follow from nhl27_payroll.plan_payroll.
        result[offset] = {**result.get(offset,{}),**values}
    for team in changed_teams:
        members = [(pid,pair) for pid,pair in working.items() if t.fields['dXSB'].read_int(pair[1])==team]
        if len(members)>40:
            raise ValueError(f'{doc.team_name(team)}: höchstens 40 gespeicherte Kaderplätze.')
        members.sort(key=lambda item:(item[0] in moving_ids,
                                      t.fields['toWX'].read_int(item[1][1]),item[0]))
        for slot,(pid,pair) in enumerate(members):
            f = t.fields['toWX']
            pair[1][:] = set_bits(pair[1],f.bit,f.width,team*40+slot)
    if doc.be_a_pro:        # a franchise sets its lines itself, Be a Pro does not
        refill(doc,t,{pid:row for pid,(i,row) in native.items()},{pid:pair[1] for pid,pair in working.items() if pid>=0},changed_teams)
    data = bytearray(original_db)
    for index,row in working.values():
        at = t.offset+t.row_start+index*t.row_size
        data[at:at+t.row_size] = row
    struct.pack_into('<HHH',data,t.offset+22,count,deleted,free[0] if free else 65535)
    # 26.11.2026: Ohne neue Kopf-CRC stürzte Probe G1 beim Laden ab (codex-gatineau-status trug denselben Fehler).
    update_header_crc(data,t.offset)
    checked = tables(bytes(data),{'YQgr'})['YQgr']
    checked.free_indices()
    if Counter(checked.fields['XSWT'].read_int(checked.row(i)) for i in checked.active_indices())!=registered:
        raise ValueError('Ein Spieler würde mehrfach im Kader registriert.')
    return MovePlan(result,bytes(data))


def apply_plan(doc, streams, plan):
    before = doc.inner[doc.roster_frame].decoded
    target = streams.setdefault(doc.roster_frame,bytearray(before))
    for i,(a,b) in enumerate(zip(before,plan.database)):
        if a!=b:
            if target[i] not in (a,b):
                raise ValueError('Widersprüchliche Änderungen in der Kaderdatenbank.')
            target[i] = b
