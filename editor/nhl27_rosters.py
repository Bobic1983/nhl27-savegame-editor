"""Staged moves inside an NHL organisation, using live native roster rows."""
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
from nhl27_team_records import farm_link, set_bits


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
    )
}


def roster_tables(doc):
    if doc.team_frame is None:
        raise ValueError('Der Save enthält keine bearbeitbare Kaderdatenbank.')
    if not hasattr(doc, '_native_roster_tables'):
        doc._native_roster_tables = tables(doc.inner[doc.team_frame].decoded, {'YQgr','MuLx'})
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


def system(doc, team):
    if team not in doc.team_records:
        raise ValueError('Unbekannte Mannschaft.')
    if not hasattr(doc,'_roster_system_links'):
        native = SimpleNamespace(team_records=doc.team_records, players=doc.players,
                                 team_league=doc.team_league,
                                 team_ids=lambda o:(raw_team(doc,o),raw_owner(doc,o)))
        doc._roster_system_links = {r.id:farm_link(native,r.id)[0]
                                    for r in doc.team_records.values() if r.league==0}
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


@dataclass
class MovePlan:
    player_values: dict
    database: bytes


def plan_moves(doc):
    moves = {o:v for (o,k),v in doc.pending.items() if o>=0 and k=='roster_team'}
    original_db = doc.inner[doc.team_frame].decoded
    if not moves:
        return MovePlan({},original_db)
    db = roster_tables(doc)
    t = db['YQgr']
    native = live_rows(doc)
    working = {pid:[i,bytearray(row)] for pid,(i,row) in native.items()}
    free = t.free_indices()
    count,deleted = t.row_count,t.deleted_count
    changed_teams = set()
    result = {}
    moving_ids = {struct.unpack_from('<H',doc.stream,o+0x8C)[0] for o in moves}
    used_numbers = {}
    for pid,(i,row) in native.items():
        if pid not in moving_ids:
            team = t.fields['dXSB'].read_int(row)
            used_numbers.setdefault(team,set()).add(t.fields['sVRt'].read_int(row))
    for offset,destination in sorted(moves.items()):
        if offset not in doc.players or type(destination) is not int:
            raise ValueError('Ungültiger Kaderwechsel.')
        parent,farm = system(doc,destination)
        current,owner = raw_team(doc,offset),raw_owner(doc,offset)
        if owner not in (-1,parent) or (current not in (parent,farm) and owner!=parent):
            raise ValueError('Der Spieler gehört nicht zu diesem NHL-/Farmteam-System.')
        pid = struct.unpack_from('<H',doc.stream,offset+0x8C)[0]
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
            if free:
                index = free.pop(0)
                deleted -= 1
            elif count < t.capacity:
                index = count
                count += 1
            else:
                raise ValueError('Die native Kaderliste hat keinen freien Eintrag mehr.')
        used = used_numbers.setdefault(destination,set())
        choices = [old_number,doc.original(offset,'jersey'),*range(1,99)]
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
        term = doc.pending.get((offset,'term'),values.get('term',doc.original(offset,'term')))
        if term<=0:
            raise ValueError('Für diesen Kaderwechsel wird ein laufender Vertrag benötigt.')
        salary = doc.pending.get((offset,'salary'),doc.original(offset,'salary'))
        if salary<=0:
            raise ValueError('Für diesen Kaderwechsel wird ein gültiges Gehalt benötigt.')
        # Payroll totals (fPnG, finance+0x34) follow from nhl27_payroll.plan_payroll.
        result[offset] = values
    for team in changed_teams:
        members = [(pid,pair) for pid,pair in working.items() if t.fields['dXSB'].read_int(pair[1])==team]
        if len(members)>40:
            raise ValueError(f'{doc.team_name(team)}: höchstens 40 gespeicherte Kaderplätze.')
        members.sort(key=lambda item:(item[0] in moving_ids,
                                      t.fields['toWX'].read_int(item[1][1]),item[0]))
        for slot,(pid,pair) in enumerate(members):
            f = t.fields['toWX']
            pair[1][:] = set_bits(pair[1],f.bit,f.width,team*40+slot)
    data = bytearray(original_db)
    for index,row in working.values():
        at = t.offset+t.row_start+index*t.row_size
        data[at:at+t.row_size] = row
    struct.pack_into('<HHH',data,t.offset+22,count,deleted,free[0] if free else 65535)
    # 26.11.2026: Ohne neue Kopf-CRC stürzte Probe G1 beim Laden ab (codex-gatineau-status trug denselben Fehler).
    update_header_crc(data,t.offset)
    checked = tables(bytes(data),{'YQgr'})['YQgr']
    checked.free_indices()
    ids = [checked.fields['XSWT'].read_int(checked.row(i)) for i in checked.active_indices()]
    if len(ids)!=len(set(ids)):
        raise ValueError('Ein Spieler würde mehrfach im Kader registriert.')
    return MovePlan(result,bytes(data))


def apply_plan(doc, streams, plan):
    before = doc.inner[doc.team_frame].decoded
    target = streams.setdefault(doc.team_frame,bytearray(before))
    for i,(a,b) in enumerate(zip(before,plan.database)):
        if a!=b:
            if target[i] not in (a,b):
                raise ValueError('Widersprüchliche Änderungen in der Kaderdatenbank.')
            target[i] = b
