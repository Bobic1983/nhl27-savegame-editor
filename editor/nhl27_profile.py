"""NHL27 franchise player editor with paired, verified copy-only export."""
from dataclasses import dataclass, replace
from collections import Counter
import hashlib
import json
import re
import struct
from pathlib import Path
import zipfile

from nhl_lz4 import decode_frame, decode_block, find_frames, patch_frame_decoded_same_size, Lz4Error, xxh32
from nhl_lz4_exact import patch_frame_balanced_size, encode_block_dense, remember_dense, _DENSE_CACHE
from probe_nhl25_field_1ca import validate_terminal_rules
from nhl27_fields import FIELD_MAP, FIELDS, BIRTH_DAY_OFFSET, BIRTH_MONTH_OFFSET, POSITIONS, POSITION_GROUP, SKATER_BASE_OFFSETS, SKATER_LIMIT2_OFFSETS, GOALIE_LIMITS, SHOWN_OVERALL_OFFSET, PRECISION_NAMES, potential_choices
from nhl27_ratings import GOALIE_FIELDS, GOALIE_ATTRIBUTES, SKATER_ATTRIBUTES, calculate as calculate_overall
from nhl27_teams import TEAMS,LEAGUES,save_team_names,team_filter_label
from nhl27_team_records import read_team_records,encode_text,name_header,set_bits,AUDIO_BIT,AUDIO_WIDTH,CITY_AUDIO_BIT,CITY_AUDIO_WIDTH,STRIDE,ART_BIT,RENDER_ART_BIT,ART_WIDTH,LOGO_BIT,LOGO2_BIT,LOGO_WIDTH
from nhl27_logos import LOGOS
from nhl27_gamefiles import images
from nhl27_i18n import tr
import nhl27_scouts as scouts_mod
import nhl27_staff as staff_mod
import nhl27_growth as growth_mod
import nhl27_heads as heads_mod
import nhl27_xfactors as xfactors_mod
from nhl27_arena import read_arenas, read_facilities, FACILITY_FIELDS, level_limits, LOCKED_LEVELS
from nhl27_rosters import MOVEMENT_FIELDS, plan_moves, apply_plan, system as roster_system, club_rows, moving, raw_owner, rights_only, single_rows, tradeable
import nhl27_captains as captains_mod
import nhl27_records as records_mod
import nhl27_strategy as strategy_mod  # after nhl27_rosters, which puts tools/ (nhl_db_schema) on sys.path
import nhl27_career as career_mod
import nhl27_draft as draft_mod
from nhl27_commentary import commentary_name_list, recorded_marks, sort_name
import nhl27_leaguerules as rules_mod
from nhl_db_schema import check_header_crcs, check_data_crcs, update_data_crcs
from nhl27_payroll import plan_payroll, apply_payroll, candidate_pending
from nhl27_stats import (parse_stat_key, find_line, line_name as stat_line_name, career_shifts, apply_stat_changes,
                         LABELS as STAT_LABELS)

PORTRAIT_FIELDS = {'portrait_id': ('Porträt-ID', 0x9C, 2, 65535),
                   'portrait_flag': ('Bild aktiviert', 0x15F, 1, 1)}


@dataclass(frozen=True)
class Player:
    offset: int
    city: str
    first_name: str
    last_name: str
    portrait_id: int
    portrait_flag: int

    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'


def padded_text(stream, offset, size, empty=False):
    raw = stream[offset:offset+size]
    text, separator, padding = raw.partition(b'\0')
    if len(raw) != size or not separator or any(padding) or (not empty and not text):
        return None
    try:
        value = text.decode('utf-8')
    except UnicodeDecodeError:
        return None
    return value if all(c.isprintable() for c in value) else None


def player_records(stream):
    records = {}
    for match in re.finditer(rb'[^\x00\r\n]{1,24}\x00', stream):
        p = match.start() - 0x28
        if p < 0 or p + 0x160 > len(stream):
            continue
        city = padded_text(stream, p, 40, empty=True)
        first = padded_text(stream, p+0x28, 25)
        last = padded_text(stream, p+0x41, 25)
        nickname = padded_text(stream, p+0x5A, 25, empty=True)
        if None in (city, first, last, nickname):
            continue
        if stream[p+0x15F] not in (0, 1):
            continue
        # Three adjoining identity/head keys independently bound this structure.
        keys = struct.unpack_from('<iii', stream, p+0x74)
        if any(not -1 <= value <= 10_000_000 for value in keys):
            continue
        records[p] = Player(p, city, first, last,
                            struct.unpack_from('<H', stream, p+0x9C)[0], stream[p+0x15F])
    return records


def frame_roles(frames, be_a_pro=False):
    """Identify editable payloads by content, retaining every physical frame."""
    candidates = {'players': [], 'core': [], 'teams': []}
    for i, frame in enumerate(frames):
        data = frame.decoded
        if len(data) >= 0x160 and player_records(data):
            candidates['players'].append(i)
        if save_team_names(data):
            candidates['core'].append(i)
        if data.startswith(b'DB\0\x08') and read_team_records(data, {}):
            candidates['teams'].append(i)
    if be_a_pro:                # its database has the teams, but the save has no franchise data that belongs to them
        candidates['core'], candidates['teams'] = [], []
    elif not candidates['core'] and len(candidates['teams']) == 1:
        # Franchises without a created team (stock team, user 08.12.2026) have no created-team name record;
        # the core payload is then recognised by its native arena/finance array instead.
        records = read_team_records(frames[candidates['teams'][0]].decoded, {})
        candidates['core'] = [i for i, frame in enumerate(frames)
                              if i != candidates['teams'][0] and read_arenas(frame.decoded, records)]
    if (len(candidates['players']) != 1 or
            any(len(indices) > 1 for indices in candidates.values()) or
            bool(candidates['core']) != bool(candidates['teams'])):
        raise ValueError('Spieler-, Franchise- oder Team-Frame nicht eindeutig erkannt.')
    # Player-only payloads are used by the paired-container regression fixtures.
    # Missing team payloads expose no team editing; they never get guessed indices.
    roles = {role: indices[0] if indices else None for role, indices in candidates.items()}
    assigned = [i for i in roles.values() if i is not None]
    if len(set(assigned)) != len(assigned):
        raise ValueError('Überlappende Rollen der inneren Frames.')
    return roles


def index_records(data, index):
    records = []
    ranges = []
    pos = 0
    while pos < len(index):
        if pos+48 > len(index):
            raise ValueError('INDEX ist unvollständig.')
        name = index[pos:pos+32].split(b'\0', 1)[0].decode('ascii')
        count, size = struct.unpack_from('<QQ', index, pos+32)
        if not 0 < count <= 32 or pos+48+count*32 > len(index):
            raise ValueError('Ungültige INDEX-Abschnitte.')
        spans = [struct.unpack_from('<QQ', index, pos+48+i*32) for i in range(count)]
        if any(not 0 <= a < b <= len(data) for a, b in spans):
            raise ValueError('INDEX verweist außerhalb von DATA.')
        logical = b''.join(data[a:b] for a, b in spans)
        if len(logical) != size or size < 16 or struct.unpack_from('<Q', logical)[0] != size-16:
            raise ValueError('INDEX und DATA passen nicht zusammen.')
        records.append({'name': name, 'data': logical, 'spans': spans, 'index_offset': pos})
        ranges.extend(spans)
        pos += 48+count*32
    end = 0
    for a, b in sorted(ranges):
        if a < end:
            raise ValueError('Überlappende INDEX-Abschnitte.')
        end = b
    return records


def index_allows_growth(records, index):
    """Whether sections may be moved and enlarged: the 16 extra bytes of each INDEX section are understood.

    They are two addresses of the running game, the next and the previous part of the same record: all zero for a
    record in one part, otherwise the first part has only a next and the last one only a previous (28.12.2026, 56 saves
    without exception). The game ignores the old values when it loads. Growth with them kept as they are is
    game-confirmed (probe Z2, 28.12.2026: loaded, simulated 12.12. to 01.03., saved by the game). Anything else stays locked.
    """
    for record in records:
        count = len(record['spans'])
        links = [struct.unpack_from('<QQ', index, record['index_offset']+48+i*32+16) for i in range(count)]
        if any(value % 16 for pair in links for value in pair):
            return False
        if any(map(any, links)) and any((bool(after), bool(before)) != (i < count-1, i > 0)
                                        for i, (after, before) in enumerate(links)):
            return False
    return True


def unpack(data, index):
    return [(r['name'], r['data']) for r in index_records(data, index)]


class ExportCancelled(ValueError):
    """The user declined an export step; nothing was written."""


def _worker_count():
    import os
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def _dense_many(chunks):
    """Yield encode_block_dense(chunk) for each chunk, in input order.

    Blocks are encoded in parallel worker processes when possible; the caller
    may stop early, which cancels the remaining work. Any problem with the
    process pool falls back to the sequential encoder (identical bytes).
    """
    chunks = [bytes(chunk) for chunk in chunks]
    pool = None
    missing = [chunk for chunk in chunks if chunk not in _DENSE_CACHE]
    futures = {}
    if len(missing) >= 2 and _worker_count() >= 2:
        try:
            from concurrent.futures import ProcessPoolExecutor
            pool = ProcessPoolExecutor(max_workers=min(len(missing), _worker_count()))
            for chunk in missing:
                if chunk not in futures:
                    futures[chunk] = pool.submit(encode_block_dense, chunk)
        except Exception:
            if pool is not None:
                pool.shutdown(wait=False, cancel_futures=True)
            pool = None
    try:
        for index, chunk in enumerate(chunks):
            if pool is not None and chunk in futures:
                try:
                    result = futures[chunk].result()
                    remember_dense(chunk, result)
                    yield result
                    continue
                except Exception:
                    pool.shutdown(wait=False, cancel_futures=True)
                    pool = None
            yield encode_block_dense(chunk)
    finally:
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)


def encode_outer(logical, frame, expected, max_size=None, progress=lambda message: None):
    """Keep decoded block boundaries, reclaiming compression space if needed.

    max_size requests compression into already allocated DATA space; the caller
    must still verify the returned size when no further savings are available.
    Only the outer encoding changes; decoded bytes and inner frames stay fixed.
    """
    if not frame.block_independent or frame.block_checksum or logical[21:23] != b'\x64\x40':
        raise ValueError('Nicht unterstützter äußerer LZ4-Modus.')
    pos = 24
    header = logical[17:pos]
    blocks = []
    decoded_offset = 0
    while True:
        size_word = struct.unpack_from('<I', logical, pos)[0]
        pos += 4
        if not size_word:
            break
        size = size_word & 0x7FFFFFFF
        stored = bool(size_word & 0x80000000)
        block = logical[pos:pos+size]
        old = block if stored else decode_block(block)
        wanted = expected[decoded_offset:decoded_offset+len(old)]
        changed = wanted != old
        if changed:
            dense = encode_block_dense(wanted)
            stored = len(dense) >= len(wanted)
            block = wanted if stored else dense
        blocks.append(dict(encoded=block, stored=stored, wanted=wanted, changed=changed))
        decoded_offset += len(old)
        pos += size
    if decoded_offset != len(expected):
        raise ValueError('Dekodierte äußere Länge verändert.')
    # The previous fallback required the exact original length, even when a
    # shorter legal record could fit. Unchanged blocks may have spare savings.
    total = 17+len(header)+4*len(blocks)+sum(len(b['encoded']) for b in blocks)+8+len(logical[frame.end:])
    if max_size is not None and total>max_size:
        # Dense encodings are computed in parallel batches but applied in the
        # original block order with the same early stop, so the output is
        # byte-identical to the former sequential loop.
        pending=[block for block in blocks if not block['changed']]
        for number,(block,dense) in enumerate(zip(pending,_dense_many([b['wanted'] for b in pending])),1):
            progress(f'Packreserve wird genutzt: noch {total-max_size} Byte erforderlich '
                     f'(Block {number} von {len(pending)}) …')
            stored=len(dense)>=len(block['wanted'])
            candidate=block['wanted'] if stored else dense
            saving=len(block['encoded'])-len(candidate)
            if saving>0:
                block.update(encoded=candidate,stored=stored)
                total-=saving
            if total<=max_size:break
    encoded=bytearray(header)
    for block in blocks:
        encoded+=struct.pack('<I',len(block['encoded']) | (0x80000000 if block['stored'] else 0))+block['encoded']
    encoded += b'\0'*4 + struct.pack('<I', xxh32(expected))
    changed = bytearray(logical[:17] + encoded + logical[frame.end:])
    struct.pack_into('<Q', changed, 0, len(changed)-16)
    return bytes(changed)


GAME_BLOCK_SIZE = 65536


def check_game_block_layout(frame, label):
    """The game expects every LZ4 block except the last to decode to exactly 64 KiB.

    Native and game-confirmed saves always have this layout. An export with a
    32-KiB first outer block (former "repartitioned" fallback) crashed on load
    (user, 07.11.2026, -15 % salary export).
    """
    sizes = frame.block_sizes
    if not sizes or any(size != GAME_BLOCK_SIZE for size in sizes[:-1]) or not 0 < sizes[-1] <= GAME_BLOCK_SIZE:
        raise ValueError(f'LZ4-Blockaufteilung im {label} weicht vom Spielformat ab '
                         '(alle Blöcke außer dem letzten müssen 64 KiB umfassen). Nichts geschrieben.')


# Play-by-play values the game itself writes for created teams (roster/franchise saves).
# Play-by-play values allowed on created teams. 2000/2331: the game's created-team list.
# 633 (Nordiques): game-confirmed on created Quebec (user, 08.11.2026, probes N1 and P1: logos, active
# league, past 15.09., commentator says Nordiques). The former P1 failure was a stuck game state.
CREATED_TEAM_AUDIO={2000:'Aces',2331:'Northern Stars',633:'Nordiques'}
# 27.11.2026: Nordiques also needs the city audio (audioid2) on 633, like the alumni team 310. Probe C2
# (name + city 633) game-confirmed: active league, commentator says "Quebec" and "Nordiques". The city
# field is never edited directly; it follows the commentator choice (633 -> 633, otherwise the original).
# 30.11.2026: a save already on city 633 gets the native city back when another name is chosen.
NORDIQUES_AUDIO=633
NATIVE_CITY_AUDIO={400:1265,483:1470}  # world id -> city audio before any 633 edit (Quebec, Gatineau; saves checked 30.11.2026)
# 08.11.2026 (user request): unlock the game's complete created-team name list
# (gamemodes/creation_zone_csv/teamnames.csv, extracted by tools/extract_team_audio_names.py,
# SHA-256 c2cd65aa...). These are the names the game itself offers for created teams; only
# 2000/2331/633 are game-confirmed so far. nameid -1 ($None) is skipped.
def _load_created_team_names(path=Path(__file__).resolve().parent/'nhl27_teamnames.csv'):
    import csv
    names={}
    try:
        with open(path,encoding='utf-8',newline='') as handle:
            for row in csv.DictReader(handle):
                number=int(row['nameid'])
                if 0<=number<1<<12 and row['namestring'] and not row['namestring'].startswith('$'):
                    names.setdefault(number,row['namestring'])
    except (OSError,KeyError,ValueError):
        return {}
    return names
for _number,_name in _load_created_team_names().items():
    CREATED_TEAM_AUDIO.setdefault(_number,_name)


class NHL27Document:
    read_only = False
    version = 'NHL 27'

    def __init__(self, source):
        self.source = Path(source).resolve()
        raw = self.source.read_bytes()
        self.source_file_hash = hashlib.sha256(raw).hexdigest()
        self.index_source = None
        if self.source.suffix.lower() == '.zip':
            with zipfile.ZipFile(self.source) as archive:
                candidates = [n for n in archive.namelist() if n.rsplit('/', 1)[-1] == 'DATA']
                if len(candidates) != 1:
                    raise ValueError('ZIP muss genau eine DATA enthalten.')
                name = candidates[0]
                prefix = name[:-4]
                self.data = archive.read(name)
                try:
                    index = archive.read(prefix+'INDEX')
                except KeyError:
                    raise ValueError('Im ZIP fehlt die zugehörige INDEX.') from None
        else:
            self.data = raw
            path = self.source.with_name('INDEX')
            if not path.is_file():
                raise ValueError('Für NHL 27 muss die zugehörige INDEX neben DATA liegen.')
            index = path.read_bytes()
            self.index_source = path
        self.index = index
        self.records = index_records(self.data, index)
        entries = [r for r in self.records if r['name'].startswith(('BeAGM', career_mod.PREFIX))]
        if len(entries) != 1:
            raise ValueError('Genau ein Franchise- oder Be-a-Pro-Spielstand erwartet.')
        self.be_a_pro = entries[0]['name'].startswith(career_mod.PREFIX)
        self.main_record = entries[0]
        self.slot_name = entries[0]['name']
        logical = self.logical = entries[0]['data']
        if logical[16] != 1:
            raise ValueError('Unbekannte Kompression im Franchise-Spielstand.')
        self.outer = decode_frame(logical, 17)
        if self.outer.end != len(logical)-4 or struct.unpack('<I', logical[-4:])[0] != len(self.outer.decoded):
            raise ValueError('Ungültige Framegrenzen oder dekodierte Länge.')
        self.inner = find_frames(self.outer.decoded)
        self.parts = career_mod.directory(self.outer.decoded) if self.be_a_pro else None
        if self.be_a_pro:
            career_mod.check_frames(self.parts, self.inner)
        elif len(self.inner) not in (8, 10, 11):
            raise ValueError('NHL-27-Profil erwartet acht oder elf gültige innere Frames.')
        self.frame_roles = frame_roles(self.inner, self.be_a_pro)
        self.player_frame = self.frame_roles['players']
        self.core_frame = self.frame_roles['core']
        self.team_frame = self.frame_roles['teams']
        self.roster_frame = (self.team_frame if not self.be_a_pro else
                             next((i for i,f in enumerate(self.inner) if f.decoded.startswith(b'DB\0\x08')),None))
        self.stream = self.inner[self.player_frame].decoded
        self.players = player_records(self.stream)
        if not self.players:
            raise ValueError('Keine unterstützten Spieler gefunden.')
        self.numbers_frame = next((i for i, frame in enumerate(self.inner) if self.be_a_pro and career_mod.NUMBERS in self.parts
                                   and frame.offset == self.parts[career_mod.NUMBERS].offset), None)
        self.career = (career_mod.read_career(self.outer.decoded, self.parts, self.stream, self.players,
                                              None if self.numbers_frame is None else self.inner[self.numbers_frame].decoded)
                       if self.be_a_pro else None)
        self.pending = {}
        self.team_names = {key:value['name'] for key,value in TEAMS.items()}
        self.franchise_teams = (save_team_names(self.inner[self.core_frame].decoded)
                                if self.core_frame is not None else {})
        self.team_names.update(self.franchise_teams)
        # Be a Pro numbers its clubs by their place in its own team list, from 32 on unlike our list (01.01.2027).
        self.clubs=(read_team_records(next((f.decoded for f in self.inner if f.decoded.startswith(b'DB\0\x08')),b''),{})
                    if self.be_a_pro else {})
        if self.clubs:
            self.team_names={key:club.name.replace(' - Mens Juniors',' U20') for key,club in self.clubs.items()}
        self.team_records=(read_team_records(self.inner[self.team_frame].decoded,self.franchise_teams)
                           if self.team_frame is not None else {})
        self.arenas=(read_arenas(self.inner[self.core_frame].decoded,self.team_records)
                     if self.core_frame is not None else {})

    @property
    def staff(self):
        # Coaches and scouts (core frame), read on first use; see nhl27_staff.
        if getattr(self,'_staff',None) is None:
            self._staff=(staff_mod.read_staff(self.inner[self.core_frame].decoded) if self.core_frame is not None
                         else staff_mod.Staff({},{}))
        return self._staff

    @property
    def free_scouts(self):
        # ({number: FreeScout}, reason if there are none); worked out like the game does, see nhl27_scouts.
        if getattr(self,'_free_scouts',None) is None:
            self._free_scouts=scouts_mod.read_free_scouts(self.inner,self.core_frame,self.staff)
        return self._free_scouts

    def staff_value(self,kind,number,field):
        key=staff_mod.staff_key(kind,number)
        return self.pending.get((key,'staff.'+field),staff_mod.original_value(self.staff,kind,number,field))

    def stage_staff(self,kind,number,values):
        """Stage coach/scout values as the game shows them. NOT game-confirmed (probes M1-M4)."""
        group=self.staff.people(kind)
        if number not in group:raise ValueError('Unbekannter Mitarbeiter.')
        fields=staff_mod.FIELDS_OF[kind]
        for field,value in values.items():
            if field not in fields:raise ValueError('Unbekanntes Mitarbeiterfeld.')
            staff_mod.check_value(kind,field,value)
            if kind=='scout':staff_mod.check_scout(group[number],field,value)
        if kind!='scout':
            values=staff_mod.complete_training(group[number],values,*(self.staff_value(kind,number,key) for key in staff_mod.TRAINING))
        key=staff_mod.staff_key(kind,number)
        pending=dict(self.pending)
        for field,value in values.items():
            if value==staff_mod.original_value(self.staff,kind,number,field):pending.pop((key,'staff.'+field),None)
            else:pending[key,'staff.'+field]=value
        self._set_pending(pending)

    def reset_staff(self,kind,number):
        key=staff_mod.staff_key(kind,number)
        self._set_pending({k:v for k,v in self.pending.items() if k[0]!=key})

    def staff_training(self,kind,number):
        """Staged ones of the values that are stored together (style and training focus)."""
        key=staff_mod.staff_key(kind,number)
        return {f:self.pending[key,'staff.'+f] for f in staff_mod.TRAINING if (key,'staff.'+f) in self.pending}

    def check_staff_training(self,kind,number):
        """ValueError if the staged style and training focus do not exist together in the game."""
        coach=self.staff.people(kind)[number]
        staff_mod.training_write(coach.special,coach.preset,*(self.staff_value(kind,number,key) for key in staff_mod.TRAINING))

    def apply_staff_changes(self,streams):
        for (offset,key),value in self.pending.items():
            if not staff_mod.is_staff_key(offset,key):continue
            kind,number=staff_mod.parse_staff_key(offset)
            core=streams.setdefault(self.core_frame,bytearray(self.inner[self.core_frame].decoded))
            field=key.removeprefix('staff.')
            if field in staff_mod.TRAINING:staff_mod.write_training(core,self.staff,kind,number,self.staff_training(kind,number))
            else:staff_mod.write_value(core,self.staff,kind,number,field,value)

    @property
    def strategies(self):
        # Team strategies (DB08 table JUfQ), read on first use; see nhl27_strategy.
        if not hasattr(self,'_strategies'):self._strategies=strategy_mod.read_strategies(self.inner)
        return self._strategies

    @property
    def user_team(self):
        """The franchise team the user controls (leaguegmlogic 98 = leaguestates 35; None if unreadable)."""
        if not hasattr(self,'_user_team'):
            self._user_team=strategy_mod.read_user_team(self.inner)
        return self._user_team

    def strategy_editable(self,team):
        """Only the user's franchise team (user 08.12.2026); before that: created teams. AI teams stay untouched."""
        return (self.strategies is not None and team in self.strategies.rows
                and team is not None and team==self.user_team)

    def strategy_value(self,team,field):
        return self.pending.get((strategy_mod.strategy_key(team),'strategy.'+field),
                                strategy_mod.original_value(self.strategies,team,field))

    def stage_strategy(self,team,values):
        """Stage team strategy values (game-confirmed mapping, probes ST1/ST3 05.12.2026)."""
        if not self.strategy_editable(team):raise ValueError('Strategien sind nur für das eigene Franchise-Team bearbeitbar.')
        for field,value in values.items():strategy_mod.check_value(field,value)
        key=strategy_mod.strategy_key(team);pending=dict(self.pending)
        for field,value in values.items():
            if value==strategy_mod.original_value(self.strategies,team,field):pending.pop((key,'strategy.'+field),None)
            else:pending[key,'strategy.'+field]=value
        self._set_pending(pending)

    def reset_strategy(self,team):
        key=strategy_mod.strategy_key(team)
        self._set_pending({k:v for k,v in self.pending.items() if k[0]!=key})

    def apply_strategy_changes(self,streams):
        for (offset,key),value in self.pending.items():
            if not strategy_mod.is_strategy_key(offset,key):continue
            frame=streams.setdefault(self.strategies.frame,bytearray(self.inner[self.strategies.frame].decoded))
            if not isinstance(frame,bytearray):frame=streams[self.strategies.frame]=bytearray(frame)
            strategy_mod.write_value(frame,self.strategies,strategy_mod.parse_strategy_key(offset),
                                     key.removeprefix('strategy.'),value)

    @property
    def draft(self):
        # Draft picks (DB08 table JbDs), read on first use; see nhl27_draft.
        if not hasattr(self,'_draft'):self._draft=draft_mod.read_picks(self.inner)
        return self._draft

    def draft_overall(self,row):
        return self.pending.get((draft_mod.draft_key(row),'draft.pickoverall'),self.draft.picks[row].overall)

    def draft_round_editable(self,year,rnd):
        """Coming draft only, after the lottery, and no pick of the round made yet."""
        draft=self.draft
        if draft is None or year!=draft.year or not draft.lottery_done(year):return False
        picks=draft.round_picks(year,rnd)
        return bool(picks) and all(p.player<0 for p in picks)

    def stage_draft_values(self,values):
        """Stage pickoverall values {row: overall}; a round must keep its set of pick numbers."""
        draft=self.draft
        if draft is None:raise ValueError('In diesem Save wurde keine eindeutige Draft-Tabelle gefunden.')
        for row,value in values.items():
            if row not in draft.picks:raise ValueError('Unbekannter Pick.')
            pick=draft.picks[row]
            if not self.draft_round_editable(pick.year,pick.round):
                raise ValueError('Die Draft-Reihenfolge ist nur nach der Lotterie und vor dem ersten Pick der Runde änderbar.')
            if type(value) is not int or value not in {p.overall for p in draft.round_picks(pick.year,pick.round)}:
                raise ValueError('Ungültige Picknummer für diese Runde.')
        pending=dict(self.pending)
        for row,value in values.items():
            key=(draft_mod.draft_key(row),'draft.pickoverall')
            if value==draft.picks[row].overall:pending.pop(key,None)
            else:pending[key]=value
        self._set_pending(pending)

    def stage_draft_order(self,year,rnd,rows):
        """New order of one round as a list of rows (first = first pick of the round)."""
        draft=self.draft
        if draft is None:raise ValueError('In diesem Save wurde keine eindeutige Draft-Tabelle gefunden.')
        picks=draft.round_picks(year,rnd)
        if sorted(rows)!=sorted(p.row for p in picks):raise ValueError('Die Liste passt nicht zu dieser Runde.')
        numbers=[p.overall for p in picks]
        self.stage_draft_values(dict(zip(rows,numbers)))

    def stage_draft_without_lottery(self):
        """Round 1 of the coming draft in standings order: the worst team picks first (user wish 05.12.2026)."""
        draft=self.draft
        rows=draft_mod.standings_order(draft,draft.year) if draft is not None else None
        if rows is None:raise ValueError('Die Tabellenreihenfolge lässt sich aus den späteren Runden nicht eindeutig ablesen.')
        self.stage_draft_order(draft.year,1,rows)

    def reset_draft(self):
        self._set_pending({k:v for k,v in self.pending.items() if k[1]!='draft.pickoverall'})

    def draft_values(self,field='pickoverall'):
        return {draft_mod.parse_draft_key(o):v for (o,k),v in self.pending.items() if k=='draft.'+field}

    def pick_owner(self,row):
        return self.pending.get((draft_mod.draft_key(row),'draft.owner'),self.draft.picks[row].owner)

    def stage_pick_owners(self,owners):
        """Traded draft picks {row: NHL club}."""
        if self.draft is None:raise ValueError('In diesem Save wurde keine eindeutige Draft-Tabelle gefunden.')
        pending=dict(self.pending)
        for row,team in owners.items():
            pick=self.draft.picks.get(row)
            if pick is None:raise ValueError('Unbekannter Pick.')
            if pick.player>=0:raise ValueError('Dieser Pick ist schon gezogen.')
            if type(team) is not int or self.team_league(team)!=0:raise ValueError('Ungültige Zielmannschaft.')
            self.roster_system(team)        # not the All-Star teams
            key=(draft_mod.draft_key(row),'draft.owner')
            if team==pick.owner:pending.pop(key,None)
            else:pending[key]=team
        self._set_pending(pending)

    def apply_draft_changes(self,streams):
        values,owners=self.draft_values(),self.draft_values('owner')
        if not values and not owners:return
        draft_mod.check_round(self.draft,values)
        frame=streams.setdefault(self.draft.frame,bytearray(self.inner[self.draft.frame].decoded))
        if not isinstance(frame,bytearray):frame=streams[self.draft.frame]=bytearray(frame)
        for row,value in values.items():draft_mod.write_overall(frame,self.draft,row,value)
        for row,team in owners.items():draft_mod.write_owner(frame,self.draft,row,team)

    @property
    def league_rules(self):
        # NHL salary rules (DB08 table IGRW), read on first use; see nhl27_leaguerules.
        if not hasattr(self,'_league_rules'):self._league_rules=rules_mod.read_rules(self.inner)
        return self._league_rules

    def league_value(self,rule):
        return self.pending.get(rules_mod.rule_key(rule),self.league_rules.value(rule))

    def league_effective(self):
        return {r.type:self.league_value(r) for r in rules_mod.WRITABLE.values()}

    def stage_league_rule(self,rule,value):
        """Salary floor (probe G1, game-confirmed) or salary cap on/off (mapping only, see nhl27_leaguerules)."""
        rules=self.league_rules
        if rules is None:raise ValueError('In diesem Save wurden die Ligaregeln (leaguestates) nicht eindeutig gefunden.')
        if rule not in rules_mod.WRITABLE.values():raise ValueError('Diese Ligaregel ist nicht änderbar.')
        rules_mod.check_value(rules,rule,value,self.league_effective())
        pending=dict(self.pending);key=rules_mod.rule_key(rule)
        if value==rules.value(rule):pending.pop(key,None)
        else:pending[key]=value
        self._set_pending(pending)

    def reset_league_rules(self):
        self._set_pending({k:v for k,v in self.pending.items() if not rules_mod.is_league_key(*k)})

    def apply_league_changes(self,streams):
        for (offset,key),value in self.pending.items():
            if not rules_mod.is_league_key(offset,key):continue
            rule=rules_mod.parse_league_key(key)
            rules_mod.check_value(self.league_rules,rule,value,self.league_effective())
            frame=streams.setdefault(self.league_rules.frame,bytearray(self.inner[self.league_rules.frame].decoded))
            if not isinstance(frame,bytearray):frame=streams[self.league_rules.frame]=bytearray(frame)
            rules_mod.write_value(frame,self.league_rules,rule,value)

    def changes(self):
        result=[]
        for (offset,key),value in sorted(self.effective_pending().items()):
            if rules_mod.is_league_key(offset,key):
                rule=rules_mod.parse_league_key(key)
                result.append(dict(kind='league',player='Liga (NHL)',record_offset=hex(self.league_rules.rows[rule.type]),
                    field=rule.name,label=rule.label,before=rules_mod.shown_text(rule,self.league_rules.value(rule)),
                    after=rules_mod.shown_text(rule,value)))
                continue
            if draft_mod.is_draft_key(offset,key):
                pick=self.draft.picks[draft_mod.parse_draft_key(offset)]
                if key=='draft.owner':
                    result.append(dict(kind='draft',player=f'Draft {draft_mod.season(pick.year)}',record_offset=hex(pick.row),field='owner',
                        label=f'Runde {pick.round} · Pick von {self.team_name(pick.orig)}',before=self.team_name(pick.owner),after=self.team_name(value)))
                    continue
                owner='' if pick.owner==pick.orig else f' (gehört {self.team_name(pick.owner)})'
                result.append(dict(kind='draft',player=f'Draft {draft_mod.season(pick.year)}',
                    record_offset=hex(pick.row),field='pickoverall',
                    label=f'Runde {pick.round} · Pick von {self.team_name(pick.orig)}{owner}',
                    before=f'Pick {pick.overall+1}',after=f'Pick {value+1}'))
                continue
            if strategy_mod.is_strategy_key(offset,key):
                team=strategy_mod.parse_strategy_key(offset);field=key.removeprefix('strategy.')
                result.append(dict(kind='strategy',team_id=team,player=self.team_name(team),
                    record_offset=hex(self.strategies.rows[team]),field=field,
                    label='Strategie · '+strategy_mod.LABELS[field],
                    before=strategy_mod.original_value(self.strategies,team,field),after=value))
                continue
            if staff_mod.is_staff_key(offset,key):
                kind,number=staff_mod.parse_staff_key(offset);field=key.removeprefix('staff.')
                person=self.staff.people(kind)[number]
                labels=staff_mod.FIELDS_OF[kind]
                result.append(dict(kind=kind,staff_id=number,player=person.name,
                    record_offset=hex(person.person if kind=='coach' else person.row),field=field,
                    label=staff_mod.KIND_LABELS[kind]+' · '+labels[field]+(
                        '' if field in staff_mod.LOOK_OFFSETS and kind=='coach' else ' (Spieltest offen)'),
                    before=staff_mod.original_value(self.staff,kind,number,field),after=value))
                continue
            if records_mod.is_key(offset,key):
                place=records_mod.parse_key(offset);old=records_mod.stored(self,place);club=place.list==records_mod.CLUB
                result.append(dict(kind='record',player=self.team_name(place.team) if club else 'Liga (NHL)',
                    record_offset=hex(records_mod.lists(self).at[place][0]),field=f'{place.list}.{place.category}',
                    label='Rekord · '+records_mod.title(place)+('' if records_mod.is_confirmed(place) else ' (Spieltest offen)'),
                    before=records_mod.changed_text(place,old,value),after=records_mod.changed_text(place,value,old)))
                continue
            if career_mod.is_key(key):
                name=key.split('.')[1]
                if key.startswith(career_mod.TRAIT):label,before,after='Merkmal '+name+(' (freigeschaltet)' if value else ' (abgewählt)'),1-value,value
                elif key.startswith(career_mod.PURSE):label,before,after=career_mod.PURSE_LABELS[name],self.career.purse[name],value
                elif key.startswith(career_mod.PERK):label,before,after='Kauf '+self.career.role.perks[int(name)].name,1-value,value
                elif key.startswith(career_mod.LIKING):
                    label,before,after='Sympathie · '+career_mod.LIKINGS[name],career_mod.liking_text(self.career.likings[name]),career_mod.liking_text(value)
                elif key.startswith(career_mod.TRAINING):label,before,after='Training · '+career_mod.PURSE_LABELS[name],self.career.training[name],value
                else:label,before,after='EXP · '+self.field_for(offset,'active_'+name).label,self.career.exp[name],value
                result.append(dict(kind='career',player=self.players[offset].full_name,record_offset=hex(offset),field=key,
                    label=label,before=before,after=after))
                continue
            if captains_mod.is_key(offset,key):
                team=-offset-1;table=self.roster_table()
                result.append(dict(kind='team',team_id=team,player=self.team_records[team].name,
                    record_offset=hex(table.offset),field=key,label='Kapitän und Assistenten',
                    before=captains_mod.text(self,captains_mod.stored(self,team)),after=captains_mod.text(self,value)))
                continue
            if offset<0:
                team=-offset-1;field=key.removeprefix('team.')
                result.append(dict(kind='team',team_id=team,player=self.team_records[team].name,
                    record_offset=hex(self.team_records[team].offset),field=field,
                    label=(FACILITY_FIELDS[field][1]+(' · Stufe/Sterne' if FACILITY_FIELDS[field][2]=='level' else ' · Zustand (%)')
                           if field in FACILITY_FIELDS else {'city':'Stadt','name':'Teamname','nickname':'Team-Spitzname','abbreviation':'Abkürzung','audio':'Play-by-Play (geprüfte Liste)','city_audio':'Play-by-Play · Stadt (folgt der Auswahl; Nordiques = 633)',
                           'crest_art':'Vereinswappen · Logo-Nr. (im Spiel bestätigt)','crest_render':'Vereinswappen · Darstellung (im Spiel bestätigt)',
                           'logo':'Teamlogo · Nr. (im Spiel bestätigt)','logo2':'Zweitlogo · Nr. (folgt dem Teamlogo)',
                           'arena_budget':'Arena-Restbudget ($; Anzeige im Spiel bestätigt)',
                           'concessions_condition':'Imbiss-Zustand (Spieltest offen)',
                           'concessions_level':'Imbiss-Stufe (Editor-Spieltest offen)'}[field]),
                    before=self.original_team_values(team)[field],after=value))
            elif parse_stat_key(key):
                goalie,index,field=parse_stat_key(key);line=find_line(self,goalie,index)
                result.append(dict(kind='stat',player=self.players[offset].full_name,record_offset=hex(offset),field=key,
                    label=f"{stat_line_name(self,line)} · {STAT_LABELS.get(field,field)}",
                    before=line.values[field],after=value))
            else:
                before=self.original(offset,key)
                result.append(dict(player=self.players[offset].full_name,record_offset=hex(offset),field=key,
                    label=self.field_for(offset,key).label,
                    before=self.team_name(before) if key in ('roster_team','roster_owner') else before,
                    after=self.team_name(value) if key in ('roster_team','roster_owner') else value))
        return result

    def base_shifts(self):
        """G1 (base value) moved by the same delta as each edited active attribute, so the game's own bonus stays and a
        recalculation (trade, …) does not undo the edit; G2 set to the typed value, because the game sets the shown
        value to G2 by the pre-season and clamps to [min(G1,G2), max(G1,G2)] at season end (21.12.2026).
        Skaters by key, goalies by active offset (GOALIE_LIMITS)."""
        result=[]
        for (offset,key),value in sorted(self.effective_pending().items()):
            if offset<0 or not key.startswith('active_'):
                continue
            if self.stream[offset+0x1AC]==4:
                limits=GOALIE_LIMITS.get(self.field_for(offset,key).offset)
            elif key in SKATER_BASE_OFFSETS:
                limits=(SKATER_BASE_OFFSETS[key],SKATER_LIMIT2_OFFSETS.get(key))
            else:
                limits=None
            if not limits:
                continue
            delta=value-self.original(offset,key)
            if key=='active_overall':
                # A stored overall can sit far below the attribute formula (Roy: 70 vs 78). Moving the base by
                # "typed overall - stored overall" would overshoot; use the formula change caused by the edits.
                new=self.values(offset);old={k:self.original(offset,k) for k in new}
                after_f=calculate_overall(self.position(offset),new['player_type'],new)[0]
                before_f=calculate_overall(self.position(offset),old['player_type'],old)[0]
                if after_f is not None and before_f is not None:
                    delta=after_f-before_f
            if not delta:
                continue
            base,limit=limits;before=self.stream[offset+base]
            after=max(0,min(99,before+delta))
            if key=='active_overall' and delta>0:
                # Never lift the overall base above the new shown overall (stale stored overall above the
                # formula, Sinivuori 24.11.: base 76 + formula gain 5 would give 81 while 77 is shown).
                after=max(before,min(after,value))
            if after!=before:
                result.append(dict(offset=offset,key=key,base_offset=base,before=before,after=after))
            if limit is not None:
                before2=self.stream[offset+limit]
                # G2 takes the typed value itself (user decision 21.12.2026): by the pre-season the game sets the
                # shown value to G2 (user save BeAGM9: 75/75 attributes of DuPont, Harper, Joseph = G2). Stock
                # talents edited after the database load kept DATABASE values in G2, so moving G2 by the delta
                # (19.12.2026) left Joseph far off. The planned development of an edited attribute is dropped.
                after2=max(0,min(99,value))
                if after2!=before2:
                    result.append(dict(offset=offset,key=key,base_offset=limit,before=before2,after=after2))
        return result

    def shown_overall_mirrors(self):
        """Copy each edited overall into the shown-overall byte +0x212, as the in-game editor does (17.12.2026)."""
        result=[]
        for (offset,key),value in sorted(self.effective_pending().items()):
            if offset<0 or key!='active_overall':
                continue
            before=self.stream[offset+SHOWN_OVERALL_OFFSET]
            if before!=value:
                result.append(dict(offset=offset,before=before,after=value))
        return result

    def growth_shifts(self):
        """Growth-row changes (core frame) for edited skater attributes; see nhl27_growth. Rows are found on first use."""
        pending=self.effective_pending()
        if self.core_frame is None or not any(offset>=0 and key in growth_mod.ATTRIBUTE_KEYS for offset,key in pending):
            return []
        if getattr(self,'_growth_rows',None) is None:
            self._growth_rows=growth_mod.find_rows(self.inner[self.core_frame].decoded,self.stream,self.players)
        return growth_mod.shifts(self,self._growth_rows)

    def roster_plan(self):
        snapshot=tuple(sorted(self.pending.items()))
        if getattr(self,'_move_snapshot',None)!=snapshot:
            plan=plan_moves(self)
            self._move_plan=plan;self._move_snapshot=snapshot
        return self._move_plan

    def effective_pending(self):
        result=dict(self.pending)
        if moving(self.pending):
            for offset,values in self.roster_plan().player_values.items():
                for key,value in values.items():
                    if key in ('roster_team','roster_owner') or value!=self.original(offset,key):result[offset,key]=value
        return result

    def payroll_plan(self):
        snapshot=tuple(sorted(self.pending.items()))
        if getattr(self,'_payroll_snapshot',None)!=snapshot:
            self._payroll_plan=plan_payroll(self);self._payroll_snapshot=snapshot
        return self._payroll_plan

    def _set_pending(self,pending):
        before=self.pending
        self.pending=pending
        try:
            if moving(pending):self.roster_plan()
            captains_mod.settle(self,pending)
            career_mod.settle(self,pending)
            self.payroll_plan()
        except Exception:
            self.pending=before;self._move_snapshot=None;self._payroll_snapshot=None
            raise

    def stage_salaries(self,changes):
        """Stage a league-wide salary change (list of nhl27_payroll.SalaryChange)."""
        for change in changes:
            if change.offset not in self.players:raise ValueError('Unbekannter Spieler.')
            if change.before!=self.original(change.offset,'salary'):
                raise ValueError('Die Vorschau passt nicht mehr zum geladenen Spielstand.')
            self.field_for(change.offset,'salary').encode(change.after)
        self._set_pending(candidate_pending(self,changes))

    def roster_system(self,team):
        return roster_system(self,team)

    def stage_roster_move(self,offset,destination):
        self.stage_roster_moves({offset:destination})

    def stage_roster_moves(self,moves):
        """{player: team}, all of them or none: two full rosters can only swap players at once."""
        old=dict(self.pending);candidate=dict(old)
        for offset,destination in moves.items():
            if offset not in self.players:raise ValueError('Unbekannter Spieler.')
            if type(destination) is not int:raise ValueError('Ungültige Zielmannschaft.')
            parent,farm=self.roster_system(destination)
            pid=struct.unpack_from('<H',self.stream,offset+0x8C)[0]
            row=club_rows(self).get(pid)
            original_team=struct.unpack_from('<h',self.stream,offset+0x11A)[0]
            original_owner=candidate.get((offset,'roster_owner'),raw_owner(self,offset))
            if not tradeable(self,offset) and (original_owner not in (-1,parent) or (original_team not in (parent,farm) and original_owner!=parent)):
                raise ValueError('Der Spieler gehört nicht zu diesem NHL-/Farmteam-System.')
            if (destination==original_team and self.stream[offset+0x14D]!=1 and row is not None
                    and self.roster_table().fields['dXSB'].read_int(row[1])==destination):
                candidate.pop((offset,'roster_team'),None)
            else:candidate[offset,'roster_team']=destination
        self.pending=candidate
        try:
            if moving(candidate):self.roster_plan()
            captains_mod.settle(self,candidate)
            self.payroll_plan()
        except Exception:
            self.pending=old;self._move_snapshot=None;self._payroll_snapshot=None
            raise

    def stage_rights(self,rights):
        """{player: NHL club} for those who are not with the club yet, see nhl27_rosters.rights_only."""
        pending=dict(self.pending)
        for offset,club in rights.items():
            if offset not in self.players or not rights_only(self,offset):
                raise ValueError('Die Rechte an diesem Spieler lassen sich nicht transferieren.')
            if club==raw_owner(self,offset):pending.pop((offset,'roster_owner'),None)
            else:pending[offset,'roster_owner']=club
        self._set_pending(pending)

    def stage_trade(self,moves,rights,picks):
        """Players {player: team}, rights {player: club} and draft picks {row: club} of one trade, all of them or nothing."""
        before=self.pending
        try:
            if picks:self.stage_pick_owners(picks)
            if rights:self.stage_rights(rights)
            if moves:self.stage_roster_moves(moves)
        except Exception:
            self.pending=before;self._move_snapshot=None;self._payroll_snapshot=None
            raise

    def roster_table(self):
        from nhl27_rosters import roster_tables
        return roster_tables(self)['YQgr']

    def registered_team(self,offset):
        if (offset,'roster_team') in self.pending:
            return self.roster_plan().player_values[offset]['roster_team']
        pid=struct.unpack_from('<H',self.stream,offset+0x8C)[0]
        found=(club_rows(self).get(pid) if self.be_a_pro else None) or single_rows(self).get(pid)
        return self.roster_table().fields['dXSB'].read_int(found[1]) if found else None

    def reset_roster_move(self,offset):
        pending=dict(self.pending);pending.pop((offset,'roster_team'),None)
        self._set_pending(pending)

    def original_team_values(self,team):
        r=self.team_records[team]
        values=dict(city=r.city,name=r.nickname,nickname=r.short_name,abbreviation=r.abbreviation,audio=r.audio,
                    crest_art=r.art,crest_render=r.render_art,city_audio=r.city_audio,logo=r.logo,logo2=r.logo2)
        if team in self.arenas:
            arena=self.arenas[team]
            values.update(arena_budget=arena.remaining,concessions_condition=arena.condition,
                          concessions_level=arena.level)
            stream=self.inner[self.core_frame].decoded
            values.update({key:stream[arena.base+info[3]] for key,info in FACILITY_FIELDS.items()})
        return values

    def team_values(self,team):
        return {key:self.pending.get((-team-1,'team.'+key),value)
                for key,value in self.original_team_values(team).items()}

    def stage_team(self,team,values):
        if team not in self.team_records:
            raise ValueError('Unbekanntes Team.')
        if not self.team_records[team].custom and any(key not in FACILITY_FIELDS and key!='arena_budget' for key in values):
            raise ValueError('Die Identitätsbearbeitung ist für die erstellten Teams freigegeben.')
        original=self.original_team_values(team);current=self.team_values(team);current.update(values)
        if any(key not in original for key in values):raise ValueError('Unbekanntes Teamfeld.')
        if 'city_audio' in values:raise ValueError('Die Stadt-Audio folgt automatisch der Kommentatorauswahl.')
        if 'logo2' in values:raise ValueError('Das Zweitlogo folgt automatisch dem Teamlogo.')
        for key in values:
            value=values[key]
            if key=='arena_budget' or key in FACILITY_FIELDS:
                info=FACILITY_FIELDS.get(key)
                minimum,maximum=level_limits(info[0]) if info and info[2]=='level' else (0,100) if info else (0,2_000_000_000)
                if type(value) is not int or not minimum<=value<=maximum:
                    # Preserve native absent/exceptional levels when unchanged.
                    if not (info and info[2]=='level' and type(value) is int and value==original[key]):
                        raise ValueError(f'{key}: ganze Zahl zwischen {minimum} und {maximum}.')
                if info and info[2]=='level' and info[0] in LOCKED_LEVELS and value!=original[key]:
                    raise ValueError(LOCKED_LEVELS[info[0]])
                if info:
                    facility=read_facilities(self.inner[self.core_frame].decoded,self.arenas[team])[info[0]]
                    if facility.busy and value!=original[key]:
                        raise ValueError(f'{facility.name}: Zustand und Stufe erst nach Abschluss des laufenden Auftrags ändern.')
            elif key=='audio':
                # oazN (12 bit). Created teams: the game's created-team name list (teamnames.csv, 627 ids)
                # plus the game-confirmed stock id 633 (Nordiques).
                allowed=set(CREATED_TEAM_AUDIO)|{original['audio']}
                if type(value) is not int or value not in allowed or not 0<=value<1<<AUDIO_WIDTH:
                    raise ValueError('Erstellte Teams: nur Kommentatoren aus der geprüften Liste '
                                     '(Teamnamenliste des Spiels und Nordiques).')
            elif key in ('crest_art','crest_render'):
                # Only logo numbers the game ships, or the stored originals.
                allowed=images().numbers('team')|{original[key]}
                if type(value) is not int or value not in allowed or not 0<=value<1<<ART_WIDTH:
                    raise ValueError('Vereinswappen: Dieses Logo gibt es im Spiel nicht.')
            elif key=='logo':
                # Only logos of the game's own list, or the stored original.
                if type(value) is not int or value not in LOGOS and value!=original[key]:
                    raise ValueError('Teamlogo: Dieses Logo gibt es im Spiel nicht.')
            else:
                encode_text(value,8 if key=='abbreviation' else 40,key)
                if key=='abbreviation' and not re.fullmatch('[A-Z0-9]{2,5}',value):
                    raise ValueError('Abkürzung: 2–5 Großbuchstaben oder Ziffern.')
        if 'audio' in values:
            city=original['city_audio']
            if values['audio']==NORDIQUES_AUDIO:city=NORDIQUES_AUDIO
            elif city==NORDIQUES_AUDIO and values['audio']!=original['audio']:
                city=NATIVE_CITY_AUDIO.get(self.team_records[team].world_id,city)
            values={**values,'city_audio':city}
        if 'logo' in values:
            # Like the probes L2/L3: the second logo goes along when it was the same one; a different one is the user's choice.
            values={**values,'logo2':values['logo'] if original['logo2']==original['logo'] else original['logo2']}
        pending=dict(self.pending)
        for key,value in values.items():
            target=(-team-1,'team.'+key)
            if value==original[key]:pending.pop(target,None)
            else:pending[target]=value
        self._set_pending(pending)

    def apply_team_changes(self,streams):
        for team in {-offset-1 for offset,key in self.pending if offset<0 and key.startswith('team.')}:
            r=self.team_records[team];values=self.team_values(team)
            keys={key.removeprefix('team.') for offset,key in self.pending if offset==-team-1}
            stream=streams.setdefault(self.team_frame,bytearray(self.inner[self.team_frame].decoded))
            if 'city' in keys:stream[r.offset:r.offset+40]=encode_text(values['city'],40,'Stadt')
            if 'nickname' in keys:
                stream[r.offset+0xFB:r.offset+0xFB+40]=encode_text(values['nickname'],40,'Team-Spitzname')
            if 'name' in keys:stream[r.offset+0x154:r.offset+0x154+40]=encode_text(values['name'],40,'Teamname')
            if 'abbreviation' in keys:stream[r.offset+0x123:r.offset+0x123+8]=encode_text(values['abbreviation'],8,'Abkürzung')
            if 'audio' in keys:
                row=stream[r.offset:r.offset+STRIDE]
                stream[r.offset:r.offset+STRIDE]=set_bits(row,AUDIO_BIT,AUDIO_WIDTH,values['audio'])
            if 'city_audio' in keys:
                row=stream[r.offset:r.offset+STRIDE]
                stream[r.offset:r.offset+STRIDE]=set_bits(row,CITY_AUDIO_BIT,CITY_AUDIO_WIDTH,values['city_audio']+1)
            for key,bit in (('crest_art',ART_BIT),('crest_render',RENDER_ART_BIT)):
                if key in keys:
                    row=stream[r.offset:r.offset+STRIDE]
                    stream[r.offset:r.offset+STRIDE]=set_bits(row,bit,ART_WIDTH,values[key])
            for key,bit in (('logo',LOGO_BIT),('logo2',LOGO2_BIT)):
                if key in keys:
                    row=stream[r.offset:r.offset+STRIDE]
                    stream[r.offset:r.offset+STRIDE]=set_bits(row,bit,LOGO_WIDTH,values[key])
            header=name_header(self.inner[self.core_frame].decoded,team) if {'city','name','abbreviation'}&keys else None
            if header is not None:
                core=streams.setdefault(self.core_frame,bytearray(self.inner[self.core_frame].decoded))
                for key,relative in [('abbreviation',0),('city',40),('name',80)]:
                    if key in keys:core[header+relative:header+relative+40]=encode_text(values[key],40,key)
            if ({'arena_budget'}|FACILITY_FIELDS.keys())&keys:
                arena=self.arenas[team]
                core=streams.setdefault(self.core_frame,bytearray(self.inner[self.core_frame].decoded))
                if 'arena_budget' in keys:struct.pack_into('<I',core,arena.base,values['arena_budget'])
                for key in keys&FACILITY_FIELDS.keys():
                    core[arena.base+FACILITY_FIELDS[key][3]]=values[key]

    def original(self, offset, key):
        if offset not in self.players:
            raise ValueError('Unbekannter Spieler.')
        return self.field_for(offset,key).read(self.stream, offset)

    def position(self, offset):
        return self.pending.get((offset,'position_group'),self.stream[offset+0x1AC])

    def team_name(self, team):
        if team in self.team_records:
            if any((-team-1,'team.'+key) in self.pending for key in ('city','name')):
                values=self.team_values(team);return values['city']+' '+values['name']
            return self.team_records[team].name
        return self.team_names.get(team,f'Team {team}') if team>=0 else 'Ohne Team'

    def team_league(self,team):
        if team in self.team_records:return self.team_records[team].league
        return self.clubs[team].league if team in self.clubs else None if self.clubs else TEAMS.get(team,{}).get('league')

    def team_filter_label(self,team):
        if team<0:return 'Ohne Team'
        if team in self.team_records:
            league=self.team_league(team)
            return f"{LEAGUES.get(league,'Weitere Teams')} · {self.team_name(team)}"
        if self.clubs:return f"{LEAGUES.get(self.team_league(team),'Weitere Teams')} · {self.team_name(team)}"
        return team_filter_label(team,self.team_name(team))

    def team_membership(self, offset):
        team,pro=self.team_ids(offset)
        text=self.team_name(team)
        if pro>=0 and pro!=team:text+=f' · Pro-Team: {self.team_name(pro)}'
        return text

    def team_ids(self, offset):
        if (offset,'roster_team') in self.pending:
            values=self.roster_plan().player_values[offset]
            return values['roster_team'],values.get('roster_owner',struct.unpack_from('<b',self.stream,offset+0x1AF)[0])
        return (struct.unpack_from('<h',self.stream,offset+0x11A)[0],
                self.pending.get((offset,'roster_owner'),raw_owner(self,offset)))

    def contract_status(self,offset):
        if (offset,'roster_team') in self.pending:
            return self.roster_plan().player_values[offset].get('contract_status',self.stream[offset+0x14D])
        return self.stream[offset+0x14D]

    def roster_number(self,offset):
        if (offset,'roster_team') in self.pending:
            return self.roster_plan().player_values[offset]['roster_number']
        return self.stream[offset+0x176]

    def own_player(self, offset):
        """The player of a Be a Pro career. The game works out this one's attributes from experience points (nhl27_career)."""
        return self.career is not None and offset == self.career.player

    def field_enabled(self, offset, key):
        if FIELD_MAP[key].group == 'Attribute' and self.own_player(offset):
            return False
        return self.position(offset) != 4 or FIELD_MAP[key].group != 'Attribute' or key in GOALIE_FIELDS

    @property
    def game_date(self):
        """Approximate in-game date (newest event date, a few days early) or None; see nhl27_gamedate."""
        if not hasattr(self,'_game_date'):
            import nhl27_gamedate
            self._game_date=nhl27_gamedate.game_date(self.inner)
        return self._game_date

    def commentary_names(self):
        """Name ids of the game's own list (nhl27_commentary_names.csv), alphabetical, with a mark after the names
        that have a recording. Without the file: the last
        names most players of the save carry with an id."""
        if getattr(self,'_commentary_names',None) is None:
            names=commentary_name_list()
            if not names:
                seen={}
                for start,player in self.players.items():
                    number=int.from_bytes(self.stream[start+0x90:start+0x92],'little')
                    if number and player.last_name:seen.setdefault(number,Counter())[player.last_name]+=1
                names={number:count.most_common(1)[0][0] for number,count in seen.items()}
                names=dict(sorted(names.items(),key=lambda item:(sort_name(item[1]),item[0])))
            marks=recorded_marks()
            self._commentary_names={0:'Keiner',**{number:name+marks.get(number,'') for number,name in names.items()}}
        return self._commentary_names

    def field_for(self, offset, key, position=None):
        if key in MOVEMENT_FIELDS:return MOVEMENT_FIELDS[key]
        field = FIELD_MAP[key]
        if position is None:
            position = self.position(offset)
        if key in ('position','secondary_position'):
            goalie=self.stream[offset+0x1AC]==4
            choices={k:v for k,v in POSITIONS.items() if (k==5)==goalie}
            if key=='secondary_position':choices={255:'Keine',**choices}
            return replace(field,choices=choices)
        if key=='draft_team':
            choices={255:'Keine Angabe',**{k:self.team_name(k) for k in sorted(TEAMS) if k<32}}      # names of the save, the catalogue has old ones
            choices.update({k:self.team_name(k) for k in sorted(self.franchise_teams) if k<255})
            return replace(field,choices=choices)
        if key=='commentary_name':
            return replace(field,choices=self.commentary_names())
        if key=='potential':
            return replace(field,choices=potential_choices(position))
        if key=='precision':
            return replace(field,choices=dict(PRECISION_NAMES))
        if position == 4 and key in xfactors_mod.OFFSETS:
            return replace(field,offset=field.offset+xfactors_mod.GOALIE_SHIFT)
        if position == 4 and key in GOALIE_FIELDS:
            label,relative = GOALIE_FIELDS[key]
            return replace(field,label=label,offset=relative)
        if key == 'player_type':
            allowed = (0,1,2) if position == 4 else (1,2,3,4) if position == 3 else (5,6,7,8,9,10)
            choices = {0:'Stand-up',1:'Hybrid',2:'Butterfly'} if position == 4 else {n:field.choices[n] for n in allowed}
            return replace(field,choices=choices)
        return field

    def values(self, offset):
        automatic=(self.roster_plan().player_values[offset] if (offset,'roster_team') in self.pending else {})
        return {f.key:self.pending.get((offset,f.key),automatic.get(f.key,self.original(offset,f.key))) for f in FIELDS}

    def rating_keys(self, offset, group=None):
        """Fields the overall is computed from (attributes of the position class and the player type)."""
        goalie=(self.position(offset) if group is None else group)==4
        return (*(GOALIE_ATTRIBUTES if goalie else SKATER_ATTRIBUTES).values(),'player_type')

    def overall_for(self, offset, values):
        """(overall, model) for a full set of field values. While nothing the overall depends on differs from the save,
        the stored one counts (model ''), because it can deviate from the formula; so undoing an edit undoes the overall
        too. Otherwise the formula: (None, model) for incomplete attributes, (None, None) without a formula."""
        def side(group):return group if group in (3,4) else 0
        group=values['position_group']
        if side(group)==side(self.stream[offset+0x1AC]) and all(
                values[key]==self.original(offset,key) for key in self.rating_keys(offset,group)):
            return self.original(offset,'active_overall'),''
        return calculate_overall(group,values['player_type'],values)

    def player(self, offset):
        original = self.players[offset]
        return replace(original, **{key: self.pending.get((offset, key), getattr(original, key))
                                    for key in ('first_name', 'last_name', *PORTRAIT_FIELDS)})

    def stage(self, offset, values):
        if offset not in self.players:
            raise ValueError('Unbekannter Spieler.')
        values=dict(values)
        if 'position_group' in values and 'position' not in values:
            raise ValueError('Die Positionsgruppe wird automatisch aus der Position abgeleitet.')
        if 'position' in values:
            if type(values['position']) is not int or values['position'] not in POSITION_GROUP:
                raise ValueError('Unbekannte Position.')
            if (POSITION_GROUP[values['position']]==4)!=(self.stream[offset+0x1AC]==4):
                raise ValueError('Ein Wechsel zwischen Torwart und Feldspieler benötigt eine eigene Umwandlung.')
            group=POSITION_GROUP[values['position']]
            if 'position_group' in values and (type(values['position_group']) is not int or values['position_group']!=group):
                raise ValueError('Die Positionsgruppe muss zur Position passen.')
            values['position_group']=group
        if values.keys() & set(heads_mod.KEYS):
            values=self.checked_look(offset,values)
        target_group=values.get('position_group',self.position(offset))
        pending = dict(self.pending)
        for key, value in values.items():
            if key not in FIELD_MAP:
                raise ValueError('Unbekanntes NHL-27-Feld.')
            if value == self.original(offset, key):
                pending.pop((offset, key), None)
            else:
                if not self.field_enabled(offset,key):
                    raise ValueError('Die Attribute deines Spielers rechnet das Spiel aus den Erfahrungspunkten.' if self.own_player(offset) else
                                     'Dieses Attribut gehört nicht zum Torwartprofil.')
                self.field_for(offset,key,position=target_group).encode(value)
                pending[offset, key] = value
        if {'birth_year', 'birth_month', 'birth_day'} & values.keys():
            from datetime import date
            parts = {key: pending.get((offset, key), self.original(offset, key))
                     for key in ('birth_year', 'birth_month', 'birth_day')}
            date(parts['birth_year'], parts['birth_month'], parts['birth_day'])
        if values.keys() & set(xfactors_mod.KEYS):
            old={key:self.original(offset,key) for key in xfactors_mod.KEYS}
            reason=xfactors_mod.problem({key:pending.get((offset,key),old[key]) for key in old},target_group==4,
                                        [old[key] for key in xfactors_mod.NUMBERS])
            if reason:raise ValueError(reason)
        self._set_pending(pending)

    def checked_look(self, offset, values):
        """Head and hair have to fit together, the texture number always follows the head (nhl27_heads)."""
        values=dict(values);old={key:self.original(offset,key) for key in heads_mod.KEYS}
        if 'head_id' in values:
            head=values['head_id'];texture=old['head_texture'] if head==old['head_id'] else head
            if values.setdefault('head_texture',texture)!=texture:raise ValueError('Kopf und Kopftextur müssen gleich sein.')
        elif 'head_texture' in values:
            raise ValueError('Die Kopftextur folgt dem Kopf.')
        full={key:values.get(key,self.pending.get((offset,key),old[key])) for key in heads_mod.KEYS}
        reason=heads_mod.problem(full)
        if reason and not heads_mod.problem(old):raise ValueError(reason)
        return values

    def check_source(self):
        if hashlib.sha256(self.source.read_bytes()).hexdigest() != self.source_file_hash:
            raise ValueError('Die Quelldatei wurde verändert. Bitte neu laden.')
        if self.index_source and self.index_source.read_bytes() != self.index:
            raise ValueError('Die zugehörige INDEX wurde verändert. Bitte neu laden.')

    def build(self, progress=lambda message: None, confirm_expand=None):
        """confirm_expand(growth) -> bool is asked before the DATA copy grows;
        None keeps the previous behaviour (allowed)."""
        if not self.pending:
            raise ValueError('Keine Änderungen vorhanden.')
        self.check_source()
        for offset,key in self.pending:
            if offset>=0 and key=='position':
                kind=self.values(offset)['player_type']
                if kind not in self.field_for(offset,'player_type').choices:
                    raise ValueError('Nach dem Positionswechsel bitte einen passenden Spielertyp auswählen.')
        expected = bytearray(self.stream)
        for (offset, key), value in self.effective_pending().items():
            if offset<0 or parse_stat_key(key) or career_mod.is_key(key):continue
            field = self.field_for(offset,key)
            expected[offset+field.offset:offset+field.offset+field.size] = field.encode(value)
        for shift in self.base_shifts():
            expected[shift['offset']+shift['base_offset']] = shift['after']
        for mirror in self.shown_overall_mirrors():
            expected[mirror['offset']+SHOWN_OVERALL_OFFSET] = mirror['after']
        expected_streams={self.player_frame:expected}
        self.apply_team_changes(expected_streams)
        self.apply_staff_changes(expected_streams)
        growth=self.growth_shifts()
        if growth:
            core=expected_streams.setdefault(self.core_frame,bytearray(self.inner[self.core_frame].decoded))
            for shift in growth:
                core[shift['core_offset']]=shift['after']
        if moving(self.pending):
            apply_plan(self,expected_streams,self.roster_plan())
        captains_mod.apply(self,expected_streams)
        career_mod.apply_numbers(self,expected_streams)
        payroll=self.payroll_plan()
        apply_payroll(self,expected_streams,payroll)
        career=career_shifts(self)
        apply_stat_changes(self,expected_streams)
        self.apply_strategy_changes(expected_streams)
        self.apply_draft_changes(expected_streams)
        self.apply_league_changes(expected_streams)
        records_mod.apply(self,expected_streams)
        # 28.11.2026: Jede geänderte Datenbank braucht neue Tabellendaten-CRCs (sonst „Speichern fehlgeschlagen“).
        for index,wanted in expected_streams.items():
            if wanted!=self.inner[index].decoded and bytes(wanted[:4])==b'DB\0\x08':
                if not isinstance(wanted,bytearray):
                    wanted=expected_streams[index]=bytearray(wanted)
                update_data_crcs(wanted)
        # 30.11.2026: Altlast der Quelle (veraltete Daten-CRC) auch erneuern, wenn nur Spieler geändert werden.
        stale_source_crcs=[]
        for index,frame in enumerate(self.inner):
            if frame.decoded[:4]!=b'DB\0\x08':continue
            repaired=bytearray(frame.decoded);stale=update_data_crcs(repaired)
            stale_source_crcs+=stale
            if stale and (index not in expected_streams or expected_streams[index]==frame.decoded):
                expected_streams[index]=repaired
        progress('Änderungen werden kodiert …')
        payload=self.outer.decoded;methods={}
        for index,wanted in sorted(expected_streams.items()):
            frame=self.inner[index]
            if wanted==frame.decoded:continue
            previous=payload;method='literal_same_size'
            resized=len(wanted)!=len(frame.decoded)     # only X-Factors and perks of Be a Pro (nhl27_career)
            try:
                if resized:raise Lz4Error('resized')
                payload=patch_frame_decoded_same_size(payload,frame.offset,bytes(wanted))
            except Lz4Error:
                method='balanced_same_size'
                payload=patch_frame_balanced_size(payload,frame.offset,bytes(wanted),resized)
            methods[index]=method
            if len(payload)!=len(previous) or payload[:frame.offset]!=previous[:frame.offset] or payload[frame.end:]!=previous[frame.end:]:
                raise ValueError('Daten außerhalb des Ziel-Frames verändert.')
            if resized:payload=career_mod.set_unpacked(payload,frame.offset,len(wanted))
        payload=career_mod.apply(self,payload)
        inner_method=next(iter(methods.values())) if len(methods)==1 else 'multiple_streams'
        progress('DATA und INDEX werden als Paar aufgebaut …')
        changed = encode_outer(self.logical, self.outer, payload)
        spans = list(self.main_record['spans'])
        start, end = spans[-1]
        growth = len(changed)-len(self.logical)
        limit = min((a for r in self.records for a, b in r['spans'] if a >= end), default=len(self.data))
        outer_method = 'resized_with_verified_free_space'
        rebase_growth=0
        if not start < end+growth <= limit:
            progress('Unveränderte äußere Blöcke werden platzsparender gepackt …')
            # Earlier physical spans retain their lengths. Only the final span
            # can grow/shrink within its existing, verified allocation limit.
            capacity=len(self.logical)+(limit-end)
            changed=encode_outer(self.logical,self.outer,payload,max_size=capacity,progress=progress)
            growth=len(changed)-len(self.logical)
            outer_method='recompressed_with_verified_free_space'
        if not start < end+growth <= limit:
            can_grow=index_allows_growth(self.records,self.index)
            if not can_grow or growth<=0:
                # Last resort without growth. It can search for minutes, so not when DATA may simply grow (28.12.2026).
                progress('Zusätzlicher Platz reicht nicht: größengetreue Kodierung wird versucht …')
                outer_method = 'same_size'
                try:
                    changed = patch_frame_decoded_same_size(self.logical, 17, payload)
                except Lz4Error:
                    try:changed = patch_frame_balanced_size(self.logical, 17, payload)
                    except Lz4Error:
                        raise ValueError('Keine unterstützte Platzaufteilung für diesen Export.' if growth<=0 else
                                         'Unbekannte INDEX-Abschnittsmetadaten; Dateierweiterung abgebrochen.') from None
            else:
                # INDEX already defines physical offsets and logical sizes.
                # Insert space after the final main span; shift every later
                # span by the same delta while preserving its bytes exactly.
                # The 16 extra bytes of each section are never written.
                rebase_growth=growth
                if confirm_expand is not None and not confirm_expand(rebase_growth):
                    raise ExportCancelled('Speichern abgebrochen: Die Änderungen hätten eine Dateivergrößerung erfordert. '
                                          'Es wurde nichts geschrieben.')
                progress(f'Ausgabekopie wird um {rebase_growth} Byte erweitert; INDEX-Positionen werden angepasst …')
                outer_method='expanded_data_with_rebased_index'
            growth = len(changed)-len(self.logical)
        if changed[8:17] != self.logical[8:17] or changed[-4:] != self.logical[-4:]:
            raise ValueError('Logischer Header oder Trailer unbeabsichtigt verändert.')
        new_index = bytearray(self.index)
        if rebase_growth:
            for record in self.records:
                updated=[]
                for i,(a,b) in enumerate(record['spans']):
                    if record['name']==self.slot_name and i==len(record['spans'])-1:
                        b+=rebase_growth
                    elif a>=end:
                        a+=rebase_growth;b+=rebase_growth
                    elif b>end:
                        raise ValueError('Abschnitt überlappt die Einfügeposition.')
                    struct.pack_into('<QQ',new_index,record['index_offset']+48+i*32,a,b)
                    updated.append((a,b))
                if record['name']==self.slot_name:
                    spans=updated
                    struct.pack_into('<Q',new_index,record['index_offset']+40,len(changed))
            baseline=self.data[:end]+b'\0'*rebase_growth+self.data[end:]
        else:
            spans[-1]=(start,end+growth)
            baseline=self.data
        if growth and not rebase_growth:
            ipos = self.main_record['index_offset']
            struct.pack_into('<Q', new_index, ipos+40, len(changed))
            struct.pack_into('<Q', new_index, ipos+48+(len(spans)-1)*32+8, end+growth)
        result = bytearray(baseline)
        cursor = 0
        for a, b in spans:
            result[a:b] = changed[cursor:cursor+b-a]
            cursor += b-a
        if cursor != len(changed) or len(result) != len(baseline):
            raise ValueError('Physische DATA-Größe oder Abschnittslängen verändert.')
        progress(f'Alle {len(self.inner)} Streams, Metadaten und Prüfsummen werden geprüft …')
        checked_records = index_records(result, new_index)
        if len(checked_records)!=len(self.records):raise ValueError('Anzahl logischer Speicherdaten verändert.')
        for old, new in zip(self.records, checked_records):
            wanted_spans=[(a+rebase_growth,b+rebase_growth) if a>=end else (a,b) for a,b in old['spans']]
            if old['name'] != new['name'] or (old['name'] != self.slot_name and
                    (old['data']!=new['data'] or new['spans']!=wanted_spans or old['index_offset']!=new['index_offset'])):
                raise ValueError('Andere logische Speicherdaten verändert.')
        main, = [r for r in checked_records if r['name'] == self.slot_name]
        outer = decode_frame(main['data'], 17)
        if outer.end != len(main['data'])-4 or outer.decoded != payload:
            raise ValueError('Äußerer Rücklesevergleich fehlgeschlagen.')
        if career_mod.available(self):
            again_parts=career_mod.directory(outer.decoded)
        frames = find_frames(outer.decoded)
        if self.be_a_pro:career_mod.check_frames(career_mod.directory(outer.decoded),frames)
        if len(frames) != len(self.inner):
            raise ValueError('Anzahl der Streams verändert.')
        if self.career is not None:
            again=career_mod.read_career(outer.decoded,again_parts,expected,self.players,
                                         None if self.numbers_frame is None else frames[self.numbers_frame].decoded)
            if again is None or again.clubs!=career_mod.clubs_after(self):
                raise ValueError('Rücklesevergleich der Vereine fehlgeschlagen.')
            if career_mod.available(self):career_mod.check(self,again)
        counts = []
        db_header_crcs = 0
        db_data_crcs = 0
        terminal_checks = validate_terminal_rules(main['data'], outer)
        check_game_block_layout(outer, 'äußerer Frame')
        for i, (before, after) in enumerate(zip(self.inner, frames)):
            wanted = bytes(expected_streams[i]) if i in expected_streams else before.decoded
            if after.decoded != wanted or (before.offset, before.end) != (after.offset, after.end):
                raise ValueError(f'Unbeabsichtigte Änderung in Stream {i}.')
            counts.append(sum(a != b for a, b in zip(before.decoded, after.decoded)))
            if after.decoded.startswith(b'DB\0\x08'):
                # 26.11.2026 (Probe G1 Ladeabsturz): jede Tabellenkopf-CRC muss stimmen (seit 30.11. bei jedem Export geprüft).
                db_header_crcs += check_header_crcs(after.decoded)
                # 28.11.2026: ebenso jede Tabellendaten-CRC.
                db_data_crcs += check_data_crcs(after.decoded)
            terminal_checks += validate_terminal_rules(outer.decoded, after)
            check_game_block_layout(after, f'Stream {i}')
        cursor = 0
        for a, b in sorted(spans):
            if result[cursor:a] != baseline[cursor:a]:
                raise ValueError('Physische Daten außerhalb des Franchise-Records verändert.')
            cursor = b
        if result[cursor:] != baseline[cursor:]:
            raise ValueError('Nicht verwendete Restdaten verändert.')
        digest = lambda b: hashlib.sha256(b).hexdigest()
        report = {'format': 'NHL27 INDEX + nested LZ4 versioned player and team fields', 'source': str(self.source),
                  'slot': self.slot_name, 'changes': self.changes(),
                  'payroll_totals': [dict(team_id=c.team,team=self.team_name(c.team),before=c.before,after=c.after)
                                     for c in payroll],
                  'attribute_bases': [dict(player=self.players[s['offset']].full_name,field=s['key'],
                                           base_offset=hex(s['base_offset']),before=s['before'],after=s['after'])
                                      for s in self.base_shifts()],
                  'shown_overall': [dict(player=self.players[m['offset']].full_name,offset=hex(SHOWN_OVERALL_OFFSET),
                                         before=m['before'],after=m['after']) for m in self.shown_overall_mirrors()],
                  'growth_rows': [dict(player=self.players[g['offset']].full_name,field=g['key'],core_offset=hex(g['core_offset']),
                                       before=g['before'],after=g['after']) for g in self.growth_shifts()],
                  'experience': [dict(attribute=name,before=self.career.exp[name],after=career_mod.points(self,name))
                                 for name in self.career.role.attributes if career_mod.points(self,name)!=self.career.exp[name]]
                                if career_mod.available(self) else [],
                  'career_totals': [dict(player=self.players[o].full_name,field=hex(at),before=b,after=a)
                                    for o,at,b,a in career],
                  'source_data_sha256': digest(self.data), 'source_index_sha256': digest(self.index),
                  'output_data_sha256': digest(result), 'output_index_sha256': digest(new_index),
                  'decoded_byte_differences_per_stream': counts, 'terminal_checks': terminal_checks,
                  'db_header_crcs_checked': db_header_crcs,
                  'db_data_crcs_checked': db_data_crcs,
                  'db_data_crcs_stale_in_source': stale_source_crcs,
                  'inner_encoding': inner_method, 'outer_encoding': outer_method,
                  'inner_encoding_by_stream': methods,
                  'frame_roles': self.frame_roles,
                  'outer_compressed_growth': growth, 'data_size_unchanged': len(result)==len(self.data),
                  'physical_data_growth':rebase_growth, 'index_positions_rebased':bool(rebase_growth),
                  'other_records_unchanged': True, 'independent_decode_verified': True,
                  'in_game_test': 'pending', 'uploaded': False}
        return bytes(result), bytes(new_index), report

    def export(self, folder, progress=lambda message: None, confirm_expand=None):
        folder = Path(folder).resolve()
        if folder.exists():
            raise ValueError('Bitte einen neuen Ausgabeordner wählen.')
        data, index, report = self.build(progress, confirm_expand)
        self.check_source()
        folder.mkdir()
        created = []
        original = folder / 'original'
        try:
            original.mkdir()
            files = [(original/'DATA', self.data), (original/'INDEX', self.index),
                     (folder/'DATA', data), (folder/'INDEX', index),
                     (folder/'verification.json', (json.dumps(report, indent=2, ensure_ascii=False)+'\n').encode('utf-8')),
                     (folder/'LESEN.txt', ''.join(tr(line)+'\n' for line in (       # in the language of the window
                       'Nur in denselben Speicherplatz einsetzen: '+self.slot_name,
                       'DATA und INDEX gemeinsam ersetzen. Originalpaar liegt unter original/.',
                       'Nach dem Hochladen sauber unmounten und den Spielstand neu laden.',
                       'Export lokal geprüft; diese Änderungen sind im Spiel noch zu testen.')).encode('utf-8'))]
            for path, blob in files:
                with path.open('xb') as f:
                    created.append(path)
                    f.write(blob)
                if path.read_bytes() != blob:
                    raise ValueError('Rückleseprüfung fehlgeschlagen.')
        except Exception:
            for path in reversed(created):
                path.unlink()
            if original.exists():
                original.rmdir()
            folder.rmdir()
            raise
        return folder/'DATA', report


def portrait_info(player, images):
    """images: nhl27_gamefiles.Images. preview: number of the picture to show, or None."""
    found = images.has('portrait', player.portrait_id)
    if found:
        preview = player.portrait_id
        status = 'Zugeordnetes Bild' if player.portrait_flag else 'Zugeordnetes Bild · im Spiel deaktiviert'
        if player.portrait_id == 0:
            status = 'Standard-Silhouette'
    elif player.portrait_flag == 0:
        preview = 0
        status = 'Kein Bild zu dieser ID · Silhouette als Vorschau'
    else:
        preview = None
        status = 'Porträt aktiviert, aber kein Bild zu dieser ID gefunden'
    return {'portrait_id': player.portrait_id, 'enabled': bool(player.portrait_flag),
            'found': found, 'preview': preview, 'status': status}
