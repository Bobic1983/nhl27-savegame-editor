"""Scouts without a contract (27.12.2026): who they are and what they can do. Only read, never written.

The save holds 8 bytes for each: u32 number, u8 age, u8 region group (nhl27_staff.REGION_GROUPS), u8 level (1 best … 6), u8 unknown;
the table lies right behind the free coaches. Everything else the game works out again each time from the seed of the franchise
(leaguestates IGRW type 156, tier 0) plus the number. Way of working it out found by klod in the game
(report SCOUTS-HERKUNFT-2026-12-27.md), checked here with 86 scouts of five new franchises (name, skills,
regions, overall grade) and the names of 7 hired later (tests/test_scouts.py). The list is GAME-CONFIRMED (user, 27.12.2026, BeAGM0).

A small generator is started anew with seed + number for each of three steps: person (age, extra, name bank), name (first, last), skills
and regions. For the list one memory of used last names serves all, in the order of the numbers: who would get a used one draws again.
Signing starts without that memory, so those few get another name with their contract. GAME-CONFIRMED (user, 27.12.2026, BeAGM9):
Yuri Grebeshkov became Mikhail Lazarev; skills, regions and grade of the signed row are the ones worked out before.
Former players are in a list of their own (60 bytes: names, number, age, group, level) and keep their name.
nhl27_scouts.json: name lists and weights of game version 01.003.001, made by tools/build_scout_rules.py.
"""
import json
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import nhl27_staff as staff_mod

RULES = Path(__file__).with_name('nhl27_scouts.json')
STRIDE, PLAYER_STRIDE = 8, 60
SEED_TYPE = 156
NOWHERE = 23            # fills up the region blocks
GROUP_NAMES = ('NHL', 'AHL', 'WHL', 'OHL', 'QMJHL', 'USA', 'Europa', 'Nordisch', 'Russland')


@dataclass(frozen=True)
class FreeScout:
    id: int
    age: int
    group: int
    level: int
    first: str
    last: str
    grade: int
    knowledge: tuple        # 23 regions, nhl27_staff.REGIONS
    evaluation: tuple       # 14 skills, nhl27_staff.EVAL_SKILLS
    signed: str = ''        # name after signing if it is another one
    player: bool = False    # former player

    @property
    def name(self):
        return f'{self.first} {self.last}'.strip()


@lru_cache(maxsize=1)
def rules():
    return json.loads(RULES.read_text(encoding='utf-8'))


# ---------------------------------------------------------------- how the game works it out
class Generator:
    def __init__(self, seed, number):
        self.state = seed+number & 0xFFFFFFFF

    def draw(self, count):
        """0 … count-1"""
        while True:
            product = self.state*0x41C64E6D+0x3039
            self.state, out = product & 0xFFFFFFFF, product >> 16 & 0xFFFFFFFF
            if count & count-1 == 0:
                return out*count >> 32
            rest = out % count
            if rest-count & 0xFFFFFFFF >= out:      # the last, incomplete stretch does not count
                return rest


def pick(weights, value):
    """Number of the part in which the value falls; beyond all parts the first one."""
    for index, weight in enumerate(weights):
        value -= weight
        if value < 0:
            return index
    return 0


def bank_of(seed, number, group):
    generator = Generator(seed, number)
    generator.draw(100)     # age, already in the save
    generator.draw(100)     # extra value (+114 of a signed scout), meaning unknown
    return min(pick(rules()['bank'][group], generator.draw(100)), 7)


def name_of(seed, number, bank, sex=None, used=None):
    """(first, last). sex 0/1: scouts of a new franchise get only names of men or women, all others any."""
    firsts = [name for name, woman in rules()['first'][bank] if sex is None or woman == sex]
    lasts, generator = rules()['last'][bank], Generator(seed, number)
    for _ in lasts:
        first, last = generator.draw(len(firsts)), generator.draw(len(lasts))
        if used is None or (bank, last) not in used:
            break
    if used is not None:
        used.add((bank, last))
    return firsts[first], lasts[last]


def grades_of(seed, number, group, level):
    """(15 skills, 23 regions, overall grade); the skills 1-14 are EVAL_SKILLS, the meaning of the first one is unknown."""
    data, generator = rules(), Generator(seed, number)

    def grade(weights, offset):
        return pick(weights, max(0, min(generator.draw(100)+offset, 99)))+1
    skills = [grade(rows[level], 0 if level == 3 else rows[8 if level > 3 else 7][group]) for rows in data['skills']]
    regions = [0]*len(staff_mod.REGIONS)
    for block, zone in zip(data['regions'], data['zones'][group]):
        for region, offset in zip(block[0], block[1]):
            if region == NOWHERE:
                break
            regions[region] = grade(block[2+zone], offset)
    overall = sum(value*share for value, share in zip(skills, data['shares']))//1000
    return tuple(skills), tuple(regions), max(1, min(overall, 10))


# ---------------------------------------------------------------- the save
def read_seed(inner):
    """Seed of the franchise, or None if it cannot be read without doubt."""
    from nhl_db_schema import tables
    found = []
    for frame in inner:
        if frame.decoded[:4] == b'DB\0\x08' and (table := tables(frame.decoded, {'IGRW'}).get('IGRW')):
            fields = table.fields
            if not {'ZpXz', 'ZBjI', 'SbfX'} <= fields.keys():
                return None
            rows = (table.row(index) for index in table.active_indices())
            found += [fields['SbfX'].read_int(row) for row in rows
                      if fields['ZpXz'].read_int(row) == SEED_TYPE and fields['ZBjI'].read_int(row) == 0]
    return found[0]-(1 << 31) & 0xFFFFFFFF if len(found) == 1 else None


def _rows(stream, staff):
    """[(number, age, group, level)] behind the free coaches, [] if there is no such table. A coach may have the same number."""
    if not staff.free:
        return []
    start = max(coach.row for coach in staff.free.values())+staff_mod.FREE_STRIDE
    if start+12 > len(stream):
        return []
    size, count = struct.unpack_from('<IQ', stream, start)
    if size != count*STRIDE+8 or start+12+count*STRIDE > len(stream):
        return []
    rows = [struct.unpack_from('<I3B', stream, start+12+STRIDE*index) for index in range(count)]
    good = all(number <= 0xFFFF and 16 <= age <= 99 and group < len(GROUP_NAMES) and level <= 6 for number, age, group, level in rows)
    numbers = {row[0] for row in rows}
    return rows if good and len(numbers) == count and not numbers & staff.scouts.keys() else []


def _players(stream, headers):
    """{number: (first, last)} of the former players, {} if there is no such list (before the first summer) or more than one."""
    found = []
    for start, count in staff_mod._tables(stream, PLAYER_STRIDE, 256, headers):
        people = {}
        for row in range(start, start+count*PLAYER_STRIDE, PLAYER_STRIDE):
            names = staff_mod._text(stream[row:row+26]), staff_mod._text(stream[row+26:row+52])
            number, age, group = struct.unpack_from('<I2B', stream, row+52)
            if None in names or number in people or number > 0xFFFF or not 16 <= age <= 99 or group >= len(GROUP_NAMES):
                break
            people[number] = names
        else:
            found.append(people)
    return found[0] if len(found) == 1 else {}


def confirmed(seed, scouts, players=()):
    """(scouts under contract whose name the rules give, all that could be checked). Names changed in the editor do not match."""
    hits = checked = 0
    for scout in scouts.values():
        if scout.id in players:
            continue
        checked += 1
        hits += any(name_of(seed, scout.id, bank, sex) == (scout.first, scout.last) for bank in range(8) for sex in (None, 0, 1))
    return hits, checked


def read_free_scouts(inner, core_frame, staff):
    """({number: FreeScout}, '') or ({}, reason). Shown only if the rules also give the names of a third of the scouts under
    contract: a game update could bring other lists."""
    if core_frame is None:
        return {}, 'In diesem Save wurde keine eindeutige Scout-Tabelle gefunden.'
    stream = inner[core_frame].decoded
    rows, seed = _rows(stream, staff), read_seed(inner)
    if not rows or seed is None:
        return {}, 'In diesem Save wurde keine eindeutige Scout-Tabelle gefunden.'
    players = _players(stream, staff_mod._headers(stream))
    hits, checked = confirmed(seed, staff.scouts, players)
    if not hits or 3*hits < checked:        # single hits happen by chance, some names may have been changed in the editor
        return {}, 'Die Namensregeln passen nicht zu diesem Save (andere Spielversion?). Freie Scouts werden deshalb nicht angezeigt.'
    result, used = {}, set()
    for number, age, group, level in sorted(rows):
        if number in players:
            first, last = players[number]
            signed = first, last
        else:
            bank = bank_of(seed, number, group)
            first, last = name_of(seed, number, bank, used=used)
            signed = name_of(seed, number, bank)
        skills, regions, overall = grades_of(seed, number, group, level)
        result[number] = FreeScout(number, age, group, level, first, last, overall, regions, skills[1:],
                                   '' if signed == (first, last) else ' '.join(signed), number in players)
    return result, ''
