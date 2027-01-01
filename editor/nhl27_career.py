"""Be a Pro saves (slots BeAPro…), 30.12.2026. Same container, player table and database as a franchise, but no franchise teams.

At the end of the outer stream is a directory of all parts: 16 bytes each (id, position, stored size, size when unpacked or 0), last a u16
with their number. A part with an unpacked size starts with one byte: 1 = an LZ4 frame follows, 0 = the plain bytes follow (small parts). A
part without one is plain and starts at a multiple of 4, like the directory itself. The parts follow each other without other gaps. The same
in all saves so far; small parts become frames as they grow, so the number of frames changes (6 before the first game, 8 after it).

The own player is the one whose number stands at the start of part CAREER. That part also holds the experience points (EXP) per attribute.
GAME-CONFIRMED (probe BP2, user 30.12.2026): the points lead, the game works out the attribute from them after every game. A changed
attribute alone falls back.

Points -> attribute: table 114 of enhancedkernel.brk, four curves with 64 steps for 36 to 99 (tools/be-a-pro/export_merkmale.py). Which
curve counts depends on the player type (TYPE_CURVES). Checked with all saves the game wrote itself so far, all of a sniper: 10 states with 25
attributes each, no difference (tools/be-a-pro/kurven_pruefen.py). With another type the same points give other attributes. The overall
follows from the attributes with the known formula.

Traits (nhl27_traits.csv, from beaprokernel.brk): one bit each at TRAITS_BOUGHT, 20 per tree (trait_bit). Found 31.12.2026 with a purchase of the
user: apart from the bit the game only adds the points of the trait and takes the trait points away. „Einflussreich“ is there from the start.
GAME-CONFIRMED (probe FS1): the tree shows them, buying goes on as usual, and they stay after a game.

Purse: trait points are an int32 of the career part, GAME-CONFIRMED (probe PU1). X-factor points and energy are in the list at the start of part
NUMBERS: u32 size of the part, u32 size of the list, then pairs (number, value). 235 = X-factor points, 242 = energy; right in all 33 saves
looked at. Energy GAME-CONFIRMED (PU4), but the game cuts it to 12 when it is used. X-factor points GAME-CONFIRMED (FS2), also after
saving and after a game. FS1 had read the pairs one value off and wrote to the wrong numbers.

X-Factors: what the player has bought follows that list: u32 size, u32 number of entries, u32 0, then per X-Factor four bytes: shown as new,
1, number, level. The game needs a level there and in the places of the player (nhl27_xfactors), GAME-CONFIRMED (XS1 without, XS2 with it; also
after a game). A purchase in the game appends four bytes; the part gets longer, so the editor packs it again into the same space, also
GAME-CONFIRMED (user, 31.12.2026: „Wildheit“ Elite, bought only in the editor). When a save
is loaded the game takes away every X-Factor whose attributes are too low (needs). Prices and needs: nhl27_xfactor_rules.csv.

Likings (brand, management, teammates; -100 to +100): in the third block of the player stream, 15 bits each, taken from 32-bit words with the
highest bit first, stored as hundredths + 10000. The fourth value is the legacy (starts at -10, +15 in the game = +0.15, user 31.12.2026), the
last change of all four follows; these are left alone. The second block grows with the first game in the NHL, so the place moves.
GAME-CONFIRMED (probe SY1, user 31.12.2026: management 100 and teammates 90 shown as such, also kept after a
game, which moved them by about 2).

Health = number 241 of the list, 0 to 100. Known from a swap in the game (25 health for 1 energy: 100 -> 50, energy 0 -> 2). Probe GE1: the game
keeps a health of 100 from the editor, also over the change of the week. Low health takes experience points of the durability away (99 -> 84 at
50). The game keeps that loss until the week ends and works it out again when it changes the health itself; then the lower value stays for good.
Health from the editor gave back only a part (87 -> 91), so the durability has to be raised as an attribute.

Money ("Verfügbare Mittel") = number 69 of the list, whole dollars. GAME-CONFIRMED (probe GD1, user 01.01.2027: 1,000,000 from the editor shown
with the income of the month on top, 1,111,500 of it spent in the game). Number 68 is most likely the income of the month. The game sells
perks only once a month.

Perks (nhl27_perks.csv, from beaprokernel.brk): the fifth block behind the list of numbers holds the active ones, u32 size, u32 number of
entries, u32 0, then seven u16: number, end, end, number, day of purchase, 1, 1 (the last two without their upper bytes, which hold rests).
Bought on the last day of a month, a perk runs over the whole next month, a yearly one over the next year; days as in nhl27_stats. 46 purchases
of the user in two saves, no exception. Lists written by the editor are game-confirmed. The game also moves the experience points of the
attributes at a purchase (gains stop at 99, losses count); the editor leaves them alone, and what the game does with them at the end of a perk
is not known yet. The game takes the list of the editor and saves it again (three legendary ones of the user, 01.01.2027), but adds no points for it.

Changes: doc.pending[player, 'exp.<attribute>'] = points without the newly unlocked traits, doc.pending[player, 'trait.<number>'] = 1,
doc.pending[player, 'perk.<number>'] = 1, doc.pending[player, 'purse.<name>'] = new count, doc.pending[player, 'liking.<name>'] = hundredths. The attributes and the overall that follow are kept in doc.pending as well (settle), so
everything that shows a player works as usual.
"""
import csv
import re
import struct
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import nhl27_xfactors as xfactors
from nhl27_fields import FIELD_MAP
from nhl27_ratings import GOALIE_FIELDS
from nhl27_stats import date_to_day, day_to_date

PREFIX = 'BeAPro'
CAREER, NUMBERS = 0xC0F3C086, 0x1B9A22BB
CLUBS = 0x135E       # farm team and NHL club of the own player, one byte each, behind his junior team (53, 0 before the draft; 59, 27 after it)
PLAYER_NUMBER = 0x8C            # u16 in the player record
POSITION_GROUP, GOALIE = 0x1AC, 4
EXP_TOTAL, EXP_GAME = 0x17AC, 0x18F0
# Order in the save = English names of the game in alphabetical order; here the field names of the editor (nhl27_fields, without „active_“).
ATTRIBUTES = ('acceleration', 'aggressiveness', 'agility', 'balance', 'body_checking', 'defensive_awareness', 'deking', 'discipline', 'durability',
              'endurance', 'faceoffs', 'fighting_skill', 'hand_eye', 'offensive_awareness', 'passing', 'poise', 'puck_control', 'shot_blocking',
              'slap_shot_accuracy', 'slap_shot_power', 'speed', 'stick_checking', 'strength', 'wrist_shot_accuracy', 'wrist_shot_power')

GROUPS = (('Schuss', ('slap_shot_accuracy', 'slap_shot_power', 'wrist_shot_accuracy', 'wrist_shot_power')),
          ('Puckkontrolle', ('deking', 'hand_eye', 'passing', 'puck_control')),
          ('Sinne', ('discipline', 'offensive_awareness', 'poise')),
          ('Skating', ('acceleration', 'agility', 'balance', 'endurance', 'speed')),
          ('Physis', ('aggressiveness', 'body_checking', 'durability', 'fighting_skill', 'strength')),
          ('Verteidigung', ('faceoffs', 'defensive_awareness', 'shot_blocking', 'stick_checking')))      # order of the game and of the save
GROUP_PROGRESS, GROUP_LEVEL = 0x1880, 0x18B8        # as of the last game, AREA_SLOTS x int32 each; a skater fills the first 6
AREA_SLOTS = 14
LOWEST, HIGHEST, MOST_POINTS = 36, 99, 55000
CURVES = (                      # first points of 36, 37, … 99
    (0, 121, 246, 371, 501, 701, 901, 1101, 1301, 1501, 1701, 1901, 2101, 2301, 2501, 3001, 3751, 4501, 5251, 6001, 6751, 7501, 8251, 9001,
     10001, 11001, 12001, 13001, 14001, 15001, 16001, 17001, 18001, 19001, 20001, 21001, 22001, 23001, 24001, 25001, 26001, 27001, 28001,
     29001, 30001, 31001, 32001, 33001, 34001, 35001, 36001, 37001, 38001, 39001, 40001, 41001, 42001, 43001, 44001, 45001, 46001, 47001,
     48001, 49001),
    (0, 6976, 7216, 7601, 7996, 8401, 8816, 9241, 9676, 10121, 10576, 11041, 11516, 12001, 12496, 13001, 13516, 14041, 14576, 15121, 15676,
     16241, 16816, 17401, 17996, 18601, 19216, 19841, 20476, 21121, 21776, 22441, 23116, 23801, 24496, 25201, 25916, 26641, 27376, 28121,
     28876, 29641, 30416, 31201, 31996, 32801, 33621, 34441, 35276, 36121, 36976, 37841, 38716, 39601, 40496, 41401, 42316, 43241, 44176,
     45121, 46076, 47041, 48016, 49001),
    (0, 701, 861, 1041, 1236, 1451, 1686, 1936, 2206, 2496, 2801, 3131, 3476, 3846, 4231, 4636, 5061, 5506, 5971, 6456, 6966, 7491, 8041,
     8606, 9196, 9806, 10436, 11086, 11761, 12456, 13171, 13906, 14666, 15446, 16251, 17071, 17916, 18786, 19676, 20586, 21516, 22476,
     23151, 24451, 25476, 26521, 27586, 28676, 29786, 30921, 32081, 33261, 34466, 35691, 36941, 38211, 39506, 40826, 42171, 43536, 44921,
     46331, 47766, 49226),
    (0, 66, 76, 86, 96, 106, 116, 126, 136, 146, 156, 166, 176, 186, 196, 206, 216, 226, 326, 471, 646, 851, 1091, 1361, 1671, 2016, 2401,
     2821, 3281, 3781, 4326, 4906, 5536, 6206, 6916, 7676, 8481, 9331, 10231, 11176, 12166, 13206, 14301, 15446, 16631, 17871, 19166, 20511,
     21911, 23361, 24866, 26426, 28036, 29706, 31426, 33206, 35041, 36936, 38886, 40891, 42956, 45081, 47261, 49506))
# Number of the curve for each attribute in the order of the save, by player type (field player_type). Table 112 of enhancedkernel.brk, last of the 9 rows
# of each entry; the function of the game at VA 0x3cbd790 takes the curve from there (01.01.2027). Checked with saves of a sniper only.
TYPE_CURVES = {5: '3133133213323330323332123',          # Grinder
               6: '3333331233131110132333322',          # Playmaker
               7: '3333332233232120231233311',          # Sniper
               8: '3133133223322220232233121',          # Power Forward
               9: '3233222223232120222232212',          # Two-Way Forward
               10: '3133133313313330333333132',          # Enforcer (forward)
               1: '3133213223333330313331233',          # Defensive Defenseman
               2: '3333332223332120231133321',          # Offensive Defenseman
               3: '3133123213313330323332133',          # Enforcer (defense)
               4: '3233313223332220222232222',          # Two-Way Defenseman
               }       # the strong sides of each type have curve 1, e.g. body checking and strength of a grinder, high shots of a stand-up goalie
GOALIE_TYPE_CURVES = {0: '0322033132022333132',                # Stand-up
                      1: '0322032222022333222',                # Hybrid
                      2: '0322031322022333322',                # Butterfly
                      }
CURVE = dict(zip(ATTRIBUTES, map(int, TYPE_CURVES[7])))         # of a sniper
# Goalies have 19 attributes, again in the order of their English names, here under the field names the editor uses for them (nhl27_ratings).
GOALIE_ATTRIBUTES = ('aggressiveness', 'agility', 'fighting_skill', 'balance', 'defensive_awareness', 'endurance', 'acceleration', 'durability', 'deking',
                     'passing', 'poise', 'faceoffs', 'hand_eye', 'offensive_awareness', 'puck_control', 'speed', 'shot_blocking', 'slap_shot_accuracy',
                     'slap_shot_power')
GOALIE_GROUPS = (('Reflexe', ('fighting_skill', 'balance', 'acceleration', 'durability', 'deking', 'shot_blocking', 'slap_shot_accuracy')),
                 ('Puckkontrolle', ('passing', 'poise', 'faceoffs', 'hand_eye', 'offensive_awareness', 'puck_control')),
                 ('Athletik', ('aggressiveness', 'agility', 'defensive_awareness', 'endurance', 'speed', 'slap_shot_power')))
GOALIE_FILE = '_goalie'


@dataclass(frozen=True, eq=False)
class Role:
    """What differs between skaters and goalies and, for the curves, between the player types."""
    goalie: bool
    attributes: tuple           # order of the save
    groups: tuple
    first_area: int             # number of the first group in the trait trees
    curve: dict

    @property
    def areas(self):
        return *range(self.first_area, self.first_area+len(self.groups)), TALK

    @property
    def traits(self):
        return traits(self.goalie)

    @property
    def rules(self):
        return xfactor_rules(self.goalie)

    @property
    def perks(self):
        return perks(self.goalie)


def _roles(goalie, attributes, groups, first_area, curves):
    return {(goalie, kind): Role(goalie, attributes, groups, first_area, dict(zip(attributes, map(int, row), strict=True))) for kind, row in curves.items()}


ROLES = _roles(False, ATTRIBUTES, GROUPS, 0, TYPE_CURVES) | _roles(True, GOALIE_ATTRIBUTES, GOALIE_GROUPS, len(GROUPS), GOALIE_TYPE_CURVES)
SKATER, KEEPER = ROLES[False, 7], ROLES[True, 1]        # for everything that does not depend on the type
SLOTS = len(ATTRIBUTES)         # places for the points of one game, the sums follow behind them
EXP, TRAIT, PURSE, LIKING, PERK, TRAINING = 'exp.', 'trait.', 'purse.', 'liking.', 'perk.', 'training.'
PERK_BLOCK, MONTH_ENDS = 4, 25          # the newest event of the save may be a few days old: from this day on the next month counts
LIKINGS = {'brand': 'Marke', 'management': 'Management', 'teammates': 'Mitspieler'}      # order of the save
LIKING_BLOCK, LIKING_PLACE, LIKING_MOST, LIKING_ZERO = 539468, 0x11AF0, 10000, 10000     # size of the third block and place in it
FIRST_TRAIT = 23601     # every career starts with it; it stays
TRAINING_PLACE, TRAINING_BITS = 43704, {'traits': 4, 'xfactor': 40}
TRAINING_PARTS = (0, 17, 34, 50, 67, 84)        # percent for 0 to 5 of 6 parts; the last one is left to the game, which gives the point then (user)
TRAIT_POINTS, TRAITS_BOUGHT, PER_TREE = 0x197C, 0x1980, 20
LIMITS = {'xfactor': 99, 'traits': 999, 'energy': 12, 'health': 100, 'money': 9_999_999}   # all traits together cost 417; money: own limit, 1.1 million seen
LISTED = {'xfactor': 235, 'energy': 242, 'health': 241, 'money': 69}
COUNTERS = (245, 246)               # only „Auserkorenes Vorbild“ needs them; what they count is not known yet


@dataclass(frozen=True)
class Part:
    offset: int                 # of its data in the outer stream
    end: int
    unpacked: int               # size of the data after unpacking
    packed: bool


def directory(outer):
    """{id: Part}; ValueError if it does not describe the whole stream."""
    count, = struct.unpack_from('<H', outer, len(outer)-2)
    start = len(outer)-2-16*count
    parts, position = {}, 0
    if count and start > 0:
        for number, at, size, unpacked in struct.iter_unpack('<4I', outer[start:-2]):
            method = outer[at] if unpacked and at < start else None
            expected = position if unpacked else -(-position//4)*4
            if at != expected or not size or at+size > start or number in parts or method not in (None, 0, 1) or (method == 0 and unpacked != size-1):
                break
            parts[number] = Part(at+(method is not None), at+size, unpacked or size, method == 1)
            position = at+size
    if len(parts) != count or not count or -(-position//4)*4 != start:
        raise ValueError('Das Verzeichnis des Be-a-Pro-Spielstands ist unbekannt aufgebaut.')
    return parts


def check_frames(parts, frames):
    """The frames found are exactly the packed parts of the directory, each with its place and size."""
    wanted = sorted((part.offset, part.end, part.unpacked) for part in parts.values() if part.packed)
    if wanted != [(frame.offset, frame.end, len(frame.decoded)) for frame in frames]:
        raise ValueError('Die Abschnitte des Be-a-Pro-Spielstands passen nicht zu seinem Verzeichnis.')


@dataclass(frozen=True)
class Career:
    player: int                 # offset of the own player in the player table
    offset: int                 # of the career part in the outer stream
    exp: dict                   # {attribute: points}; empty if they do not give the attributes of a goalie (_fits_goalie) or the player type is unknown
    last_game: dict
    levels: tuple = ()          # [(level, progress in percent)] of GROUPS after the last game
    bought: frozenset = frozenset()     # numbers of the traits
    purse: dict = field(default_factory=dict)       # {name of LIMITS: count}, without the ones this save does not have
    owned: tuple | None = None                      # bought X-Factors, four bytes each; None if the list looks different
    counters: dict = field(default_factory=dict)    # {number in the list of part NUMBERS: value} that X-Factors need
    likings: dict = field(default_factory=dict)     # {name of LIKINGS: hundredths}; empty if the stream looks different
    training: dict = field(default_factory=dict)    # {'traits' and 'xfactor': percent of the way to the next point}
    clubs: tuple = ()           # (farm team, NHL club)
    perks: dict | None = None                       # {number: (day of purchase, end)} of the active perks; None if the list looks different
    role: Role = SKATER
    sources: tuple = ()         # what last_game adds up to: off-ice training, games played, games simulated, health and purchases


def numbers(first):
    """{number: position of its value} in the list at the start of part NUMBERS; empty if it looks different."""
    size, length = struct.unpack_from('<2I', first)
    if length % 8 or 4+length > size or size > len(first)-4:
        return {}
    places = {struct.unpack_from('<I', first, at)[0]: at+4 for at in range(8, 8+length, 8)}
    return places if len(places) == length//8 else {}


def owned_list(first):
    """(position, [entry]) of the bought X-Factors behind the list of numbers; None if it looks different."""
    if first is None or not numbers(first):
        return None
    at = 8+struct.unpack_from('<I', first, 4)[0]
    total, = struct.unpack_from('<I', first)
    if at+12 > total+4:
        return None
    size, count, zero = struct.unpack_from('<3I', first, at)
    if zero or size != 8+4*count or at+4+size > total+4:
        return None
    entries = [bytes(first[i:i+4]) for i in range(at+12, at+12+4*count, 4)]
    known = {entry[2] for entry in entries} <= xfactors.NAMES.keys() and all(entry[3] in xfactors.LEVEL_NAMES for entry in entries)
    return (at, entries) if known and len({entry[2] for entry in entries}) == count else None


def perk_list(first):
    """(position, [entry]) of the active perks in part NUMBERS, seven u16 each; None if it looks different."""
    if first is None or not numbers(first):
        return None
    total, length = struct.unpack_from('<2I', first)
    at, end = 8+length, total+4
    for _ in range(PERK_BLOCK):
        if at+12 > end:
            return None
        at += 4+struct.unpack_from('<I', first, at)[0]
    if at+12 > end:
        return None
    size, count, zero = struct.unpack_from('<3I', first, at)
    if zero or size != 8+14*count or at+4+size > end:
        return None
    entries = [struct.unpack_from('<7H', first, i) for i in range(at+12, at+12+14*count, 14)]
    fits = all(e[0] == e[3] and e[1] == e[2] > e[4] and (e[0] in perks() or e[0] in perks(True)) for e in entries)
    return (at, entries) if fits and len({e[0] for e in entries}) == count else None


def _liking_place(stream):
    """Position of the likings in the player stream (three blocks with their size in front); None if it is built differently."""
    at = 0
    for _ in range(2):
        if at+4 > len(stream):
            return None
        at += 4+struct.unpack_from('<I', stream, at)[0]
    fits = at+4+LIKING_BLOCK == len(stream) and struct.unpack_from('<I', stream, at)[0] == LIKING_BLOCK
    return at+4+LIKING_PLACE if fits else None


def _bits(stream, at):
    return ''.join(f'{word:032b}' for word in struct.unpack_from('<2I', stream, at))


def read_likings(stream):
    at = _liking_place(stream)
    if at is None:
        return {}
    bits = _bits(stream, at)
    values = {name: int(bits[15*i:15*i+15], 2)-LIKING_ZERO for i, name in enumerate(LIKINGS)}
    return values if all(abs(value) <= LIKING_MOST for value in values.values()) else {}


def read_training(stream):
    """Progress to the next trait point and X-factor point in percent: 7 bits each in a row of 16 bytes in the same block. Every deposit of 2
    energy gave 25 (single deposits of the user, 31.12.2026). The game draws it in six parts, a full bar is one point."""
    at = _liking_place(stream)
    if at is None:
        return {}
    row = int.from_bytes(stream[at-LIKING_PLACE+TRAINING_PLACE:][:16], 'little')
    values = {name: row >> bit & 127 for name, bit in TRAINING_BITS.items()}
    return values if max(values.values()) < 100 else {}


def write_training(stream, values):
    at = _liking_place(stream)-LIKING_PLACE+TRAINING_PLACE
    row = int.from_bytes(stream[at:at+16], 'little')
    for name, percent in values.items():
        row = row & ~(127 << TRAINING_BITS[name]) | percent << TRAINING_BITS[name]
    stream[at:at+16] = row.to_bytes(16, 'little')


def write_likings(stream, values):
    at = _liking_place(stream)
    bits = _bits(stream, at)
    for i, name in enumerate(LIKINGS):
        if name in values:
            bits = f'{bits[:15*i]}{values[name]+LIKING_ZERO:015b}{bits[15*i+15:]}'
    struct.pack_into('<2I', stream, at, int(bits[:32], 2), int(bits[32:], 2))


def _read_purse(outer, part, first):
    found = {'traits': struct.unpack_from('<i', outer, part.offset+TRAIT_POINTS)[0]}
    places = numbers(first) if first is not None else {}
    found.update({name: struct.unpack_from('<i', first, places[number])[0] for name, number in LISTED.items() if number in places})
    return {name: count for name, count in found.items() if count >= 0 or name == 'money'}       # an overdrawn account stays visible


def _fits_goalie(stream, offset, role, total):
    """The points of a goalie are where those of a skater are. No save of one was known when this was written, so they have to give the attributes.
    Curve 0 (poise of the skaters; aggressiveness, durability and poise of the goalies) does not count."""
    used = [name for name in total if role.curve[name]]
    hits = sum(0 <= points <= MOST_POINTS and value_of(name, points, role) == stream[offset+GOALIE_FIELDS['active_'+name][1]] for name, points in total.items() if name in used)
    return hits >= len(used)-2


def read_career(outer, parts, stream, players, first=None):
    """The own player and the points, or None if the save does not name exactly one player. first: the unpacked part NUMBERS."""
    part = parts.get(CAREER)
    if part is None or part.packed or part.unpacked < TRAITS_BOUGHT+(PER_TREE*max(TREES)+PER_TREE)//8+1:
        return None
    number, = struct.unpack_from('<I', outer, part.offset)
    own = [offset for offset in players if struct.unpack_from('<H', stream, offset+PLAYER_NUMBER)[0] == number]
    if len(own) != 1:
        return None
    clubs = tuple(outer[part.offset+CLUBS:part.offset+CLUBS+2])
    goalie = stream[own[0]+POSITION_GROUP] == GOALIE
    role = ROLES.get((goalie, stream[own[0]+FIELD_MAP['player_type'].offset]))
    if role is None:
        return Career(own[0], part.offset, {}, {}, clubs=clubs, role=KEEPER if goalie else SKATER)
    total, game = (dict(zip(role.attributes, struct.unpack_from(f'<{len(role.attributes)}i', outer, part.offset+at))) for at in (EXP_TOTAL, EXP_GAME))
    progress, level = (struct.unpack_from(f'<{AREA_SLOTS}i', outer, part.offset+at) for at in (GROUP_PROGRESS, GROUP_LEVEL))
    place = slice(role.first_area, role.first_area+len(role.groups))        # goalies: places of their areas or the first ones, no save was known
    if any(level[place]):
        progress, level = progress[place], level[place]
    if goalie and not _fits_goalie(stream, own[0], role, total):
        return Career(own[0], part.offset, {}, {}, clubs=clubs, role=role)
    bits = part.offset+TRAITS_BOUGHT
    bought = frozenset(number for number in role.traits if outer[bits+trait_bit(number)//8] >> trait_bit(number) % 8 & 1)
    owned, places = owned_list(first), numbers(first) if first is not None else {}
    counters = {number: struct.unpack_from('<i', first, places[number])[0] for number in COUNTERS if number in places}
    active = perk_list(first)
    return Career(own[0], part.offset, total, game, tuple(zip(level, progress))[:len(role.groups)], bought, _read_purse(outer, part, first),
                  tuple(owned[1]) if owned else None, counters, read_likings(stream), read_training(stream), clubs,
                  {e[0]: (e[4], e[1]) for e in active[1]} if active else None,
                  role, struct.unpack_from('<4i', outer, part.offset+EXP_GAME+4*SLOTS))


# ---------------------------------------------------------------- points and attributes
def value_of(attribute, points, role=None):
    """The attribute the game shows for these points."""
    return LOWEST-1+max(1, sum(first <= points for first in CURVES[(role or SKATER).curve[attribute]]))


def limits(attribute, value, role=None):
    """(first, last) points of a value."""
    curve, step = CURVES[(role or SKATER).curve[attribute]], value-LOWEST
    return curve[step], curve[step+1]-1 if value < HIGHEST else MOST_POINTS


def points_for(attribute, value, now, role=None):
    """Points for a value: the present ones if they already give it, else the middle of its range, so that a weak game does not cost it."""
    first, last = limits(attribute, value, role)
    return now if first <= now <= last else (first+last)//2


def progress(attribute, points, role=None):
    """How far the points are on the way to the next value, 0 to 1."""
    first, last = limits(attribute, value_of(attribute, points, role), role)
    return min(1, max(0, (points-first)/(last+1-first)))


def share(attribute, points, role=None):
    """Place of the points on the whole way from the lowest to the highest value, 0 to 1."""
    return (value_of(attribute, points, role)-LOWEST+progress(attribute, points, role))/(HIGHEST+1-LOWEST)


def points_at(attribute, place, now, role=None):
    """The other way round in whole values; the very end gives all points. now: kept if they already give the value."""
    if place >= 1:
        return MOST_POINTS
    value = min(HIGHEST, LOWEST+int(max(0, place)*(HIGHEST+1-LOWEST)))
    return points_for(attribute, value, now, role)


# ---------------------------------------------------------------- traits
@dataclass(frozen=True)
class Trait:
    number: int
    area: int                   # index of GROUPS, TALK = dialogue
    tree: int
    branch: int
    step: int                   # „ST n“ in the game
    column: int
    row: int
    cost: int                   # trait points
    parents: tuple
    gains: dict                 # {attribute: points}


TALK = 9
AREAS = SKATER.areas
TREES = {1: 'Versiegelt', 2: 'Blitzschnelle Hände', 3: 'Ganz allein', 4: 'Kontrolliert', 5: 'Schlägerarbeit', 6: 'Schnelle Füße', 7: 'Fitness-Enthusiasmus',
         8: 'Eis-Vision',        # 1 to 8: goalies
         43: 'Kraftvoller Schuss', 44: 'Präzise Schüsse', 46: 'Weiches Händchen', 47: 'Präzisionspässe', 45: 'Hyperfokus', 50: 'Raketenantritt',
         52: 'Fitness-Enthusiasmus', 51: 'Zorn', 48: 'Bullymacht', 49: 'Abwehrgenie', 36: 'Einflussreich', 34: 'Anführer:in', 37: 'Selbstvertrauen'}


def trait_bit(number):
    """Place among the bits at TRAITS_BOUGHT."""
    return (number//100-200)*PER_TREE+number % 100-1


@lru_cache(maxsize=None)
def traits(goalie=False):
    """{number: Trait}, without the ones the game hides."""
    result = {}
    with (Path(__file__).resolve().parent/f'nhl27_traits{GOALIE_FILE*goalie}.csv').open(encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle, delimiter=';'):
            if row['visible'] == '1':
                number, area, branch, step, column, line, cost = (int(row[k]) for k in ('id', 'area', 'branch', 'step', 'column', 'row', 'cost'))
                gains = {name: int(points) for name, points in (part.split(':') for part in row['gains'].split())}
                result[number] = Trait(number, area, number//100-200, branch, step, column, line, cost, tuple(map(int, row['parents'].split())), gains)
    return {number: Trait(**{**trait.__dict__, 'parents': tuple(p for p in trait.parents if p in result)}) for number, trait in result.items()}


# ---------------------------------------------------------------- X-Factors
@lru_cache(maxsize=None)
def xfactor_rules(goalie=False):
    """{(number, level): (price, {attribute or number of COUNTERS: lowest value})}."""
    result = {}
    with (Path(__file__).resolve().parent/f'nhl27_xfactor_rules{GOALIE_FILE*goalie}.csv').open(encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle, delimiter=';'):
            needs = {int(name) if name.isdigit() else name: int(value) for name, value in (part.split(':') for part in row['needs'].split())}
            result[int(row['id']), int(row['level'])] = int(row['price']), needs
    return result


def needs(doc, number, level):
    """[(attribute or number of COUNTERS, lowest value, present value)] of a level for the own player."""
    values = doc.values(doc.career.player)
    return [(name, least, doc.career.counters.get(name, 0) if name in COUNTERS else values['active_'+name])
            for name, least in doc.career.role.rules.get((number, level), (0, {}))[1].items()]


def allowed(doc, number, level):
    """The game leaves the player this level."""
    return all(now >= least for _, least, now in needs(doc, number, level))


def owned(doc):
    """Bought X-Factors as they will be saved: what stands in the three places is bought with the same level."""
    own, entries = doc.career.player, list(doc.career.owned or ())
    if doc.career.owned is None or not any((own, key) in doc.pending for key in xfactors.KEYS):
        return doc.career.owned
    places = {entry[2]: i for i, entry in enumerate(entries)}
    first = entries[0][0] if entries else 0         # 1 in the first saves of a goalie, 0 as soon as the game wrote the list again (01.01.2027)
    for number, level in xfactors.chosen({key: doc.pending.get((own, key), doc.original(own, key)) for key in xfactors.KEYS}):
        if number not in places:
            entries.append(bytes((first, 1, number, level)))
        elif entries[places[number]][3] != level:
            entries[places[number]] = bytes((first, 1, number, level))
    return tuple(entries)


# ---------------------------------------------------------------- perks
@dataclass(frozen=True)
class Perk:
    number: int
    category: str
    name: str
    english: str
    price: int
    yearly: bool
    effects: tuple              # [(attribute or key of PERK_PERCENT or PERK_POINTS, amount)]


PERK_PERCENT = {**LIKINGS, 'legacy': 'Legacy', 'follower': 'Social-Media-Follower', 'pk': 'Penalty-Kill-Reihen-Score'}
PERK_POINTS = {'brand_points': 'Marke', 'legacy_points': 'Legacy', 'fans': 'Social-Media-Follower', 'traits': 'Merkmalpunkte', 'xfactor': 'X-Factor-Punkte'}


@lru_cache(maxsize=None)
def perks(goalie=False):
    """{number: Perk} in the order of the game: all 72 it sells. 45 of them stood in the list of a save, the user had no money left for the others."""
    result = {}
    with (Path(__file__).resolve().parent/f'nhl27_perks{GOALIE_FILE*goalie}.csv').open(encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle, delimiter=';'):
            effects = tuple((name, int(amount)) for name, amount in (part.split(':') for part in row['effects'].split()))
            result[int(row['id'])] = Perk(int(row['id']), row['category'], row['name'], row['english'], int(row['price']), row['yearly'] == '1', effects)
    return result


def _switched(doc, prefix, value, pending):
    """Numbers of traits or perks that a change adds (1) or takes out of the save (0)."""
    return {int(key[len(prefix):]) for (_, key), now in (doc.pending if pending is None else pending).items() if key.startswith(prefix) and now == value}


def chosen_perks(doc, pending=None):
    """Numbers of the perks that are added by a change."""
    return _switched(doc, PERK, 1, pending)


def dropped_perks(doc, pending=None):
    """Numbers of the perks of the save that are taken out by a change."""
    return _switched(doc, PERK, 0, pending)


def perk_days(doc, yearly):
    """(day of purchase, end) a perk of the game would have now; None without a date."""
    active = [(bought, end) for number, (bought, end) in (doc.career.perks or {}).items() if number in doc.career.role.perks and not doc.career.role.perks[number].yearly]
    if active and (doc.game_date is None or day_to_date(max(active)[1]) > doc.game_date):       # together with the ones that are running
        bought, end = max(active)
        last = day_to_date(end)
        start = date(last.year-(last.month == 1), (last.month-2) % 12+1, 1)
    elif doc.game_date is None:
        return None
    else:
        now = doc.game_date
        late = now.day >= MONTH_ENDS
        start = date(now.year+(late and now.month == 12), now.month % 12+1 if late else now.month, 1)
        bought = min(date_to_day(now), date_to_day(start)-1)
    return bought, date_to_day(date(start.year+1, start.month, 1) if yearly else date(start.year+(start.month == 12), start.month % 12+1, 1))


def switch_perks(doc, wanted, on):
    """Choose perks or take them out, also the active ones of the save (user 01.01.2027). Returns the numbers that changed."""
    _checked(doc)
    if doc.career.perks is None or perk_days(doc, False) is None:
        raise ValueError('Die Liste der Käufe wurde in diesem Spielstand nicht gefunden.')
    if not set(wanted) <= doc.career.role.perks.keys():
        raise ValueError('Diesen Kauf kennt der Editor nicht.')
    have, pending = active_perks(doc).keys(), dict(doc.pending)
    changed = set(wanted)-have if on else set(wanted) & have
    for number in changed:
        key = doc.career.player, f'{PERK}{number}'
        pending.pop(key, None)
        if on != (number in doc.career.perks):
            pending[key] = int(on)
    doc._set_pending(pending)
    return changed


def active_perks(doc):
    """Career.perks as it will be saved."""
    if doc.career.perks is None:
        return None
    kept = {number: days for number, days in doc.career.perks.items() if number not in dropped_perks(doc)}
    return kept | {number: perk_days(doc, doc.career.role.perks[number].yearly) for number in chosen_perks(doc)}


# ---------------------------------------------------------------- changes
def is_key(key):
    return key.startswith((EXP, TRAIT, PURSE, LIKING, PERK, TRAINING))


def role(doc, pending=None):
    """Role of the own player with the player type as it will be saved: the curves follow the type."""
    kind = (doc.pending if pending is None else pending).get((doc.career.player, 'player_type'))
    return doc.career.role if kind is None else ROLES.get((doc.career.role.goalie, kind), doc.career.role)


def available(doc):
    """The save has points that can be changed."""
    return doc.career is not None and bool(doc.career.exp)


def credited(doc, pending=None):
    """Numbers of the traits that are unlocked by a change."""
    return _switched(doc, TRAIT, 1, pending)


def dropped(doc, pending=None):
    """Numbers of the bought traits that are taken out by a change."""
    return _switched(doc, TRAIT, 0, pending)


def active_traits(doc, pending=None):
    return (doc.career.bought | credited(doc, pending))-dropped(doc, pending)


def _bonus(doc, attribute, pending):
    return (sum(doc.career.role.traits[number].gains.get(attribute, 0) for number in credited(doc, pending))
            - sum(doc.career.role.traits[number].gains.get(attribute, 0) for number in dropped(doc, pending)))


def points(doc, attribute, pending=None):
    """Points of the own player as they will be saved."""
    pending = doc.pending if pending is None else pending
    base = pending.get((doc.career.player, EXP+attribute), doc.career.exp[attribute])
    return max(0, min(MOST_POINTS, base+_bonus(doc, attribute, pending))) if credited(doc, pending) or dropped(doc, pending) else base


def _checked(doc):
    if not available(doc):
        raise ValueError('In diesem Spielstand wurden keine Erfahrungspunkte gefunden.')


def stage_points(doc, wanted):
    """Set the points of some attributes, {attribute: points}. Credited traits are part of them."""
    _checked(doc)
    pending, own = dict(doc.pending), doc.career.player
    for attribute, number in wanted.items():
        if attribute not in doc.career.role.curve or type(number) is not int or not 0 <= number <= MOST_POINTS:
            raise ValueError('Erfahrungspunkte: ganze Zahl von 0 bis 55.000 eingeben.')
        if number == points(doc, attribute):
            continue            # nothing typed that is not there already
        base = number-_bonus(doc, attribute, pending)
        if base < 0:
            raise ValueError('Das sind weniger Punkte, als die freigeschalteten Merkmale geben.')
        pending[own, EXP+attribute] = base
        if base == doc.career.exp[attribute]:
            del pending[own, EXP+attribute]
    doc._set_pending(pending)


def stage_values(doc, wanted):
    """Set some attributes, {attribute: value}, through their points."""
    _checked(doc)
    if any(attribute not in doc.career.role.curve or type(value) is not int or not LOWEST <= value <= HIGHEST for attribute, value in wanted.items()):
        raise ValueError('Attributwert: ganze Zahl von 36 bis 99 eingeben.')
    stage_points(doc, {attribute: points_for(attribute, value, points(doc, attribute), role(doc)) for attribute, value in wanted.items()})


def way_to(number):
    """The trait and all traits before it."""
    found, waiting = set(), [number]
    while waiting:
        number = waiting.pop()
        if number not in found:
            found.add(number)
            waiting += (traits().get(number) or traits(True)[number]).parents
    return found


def switch_trait(doc, number):
    """Unlock a trait together with the ones before it, or take it back together with the ones that need it, bought ones too (user 01.01.2027):
    their points of experience go as well, trait points do not come back. Returns the numbers."""
    _checked(doc)
    if number not in doc.career.role.traits:
        raise ValueError('Dieses Merkmal kennt der Editor nicht.')
    have, pending = active_traits(doc), dict(doc.pending)
    on = number not in have
    changed = way_to(number)-have if on else {other for other in have if number in way_to(other)}
    if not on and FIRST_TRAIT in changed:
        raise ValueError('Mit diesem Merkmal beginnt jede Karriere, es bleibt.')
    for other in changed:
        key = doc.career.player, f'{TRAIT}{other}'
        pending.pop(key, None)
        if on != (other in doc.career.bought):
            pending[key] = int(on)
    doc._set_pending(pending)
    return changed


def purse(doc, name):
    """Trait points, X-factor points or energy as they will be saved; None if this save does not have them."""
    return doc.pending.get((doc.career.player, PURSE+name), doc.career.purse.get(name))


PURSE_LABELS = {'xfactor': 'X-Factor-Punkte', 'traits': 'Merkmalpunkte', 'energy': 'Energie', 'health': 'Gesundheit', 'money': 'Geld'}


def purse_text(name, count):
    """Money with dots, everything else plain."""
    return f'{count:,}'.replace(',', '.') if name == 'money' else str(count)


def stage_purse(doc, name, count):
    _checked(doc)
    if name not in doc.career.purse:
        raise ValueError('In diesem Spielstand nicht gefunden.')
    if type(count) is not int or not 0 <= count <= LIMITS[name] and count != doc.career.purse[name]:
        raise ValueError(f'ganze Zahl von 0 bis {purse_text(name, LIMITS[name])} eingeben.')
    pending, key = dict(doc.pending), (doc.career.player, PURSE+name)
    pending[key] = count
    if count == doc.career.purse[name]:
        del pending[key]
    doc._set_pending(pending)


def liking(doc, name):
    """Hundredths as they will be saved; None if this save does not have them."""
    return doc.pending.get((doc.career.player, LIKING+name), doc.career.likings.get(name))


def training(doc, name):
    """Percent of the way to the next point, as it will be saved."""
    return doc.pending.get((doc.career.player, TRAINING+name), doc.career.training.get(name))


def training_parts(percent):
    """Full parts of six."""
    return sum(percent >= least for least in TRAINING_PARTS[1:])


def training_share(percent):
    """Length of the bar from 0 to 1; whole parts end at their line (84 percent are five parts)."""
    return TRAINING_PARTS.index(percent)/6 if percent in TRAINING_PARTS else percent/100


def stage_training(doc, name, parts):
    _checked(doc)
    if name not in doc.career.training:
        raise ValueError('In diesem Spielstand nicht gefunden.')
    if type(parts) is not int or not 0 <= parts < len(TRAINING_PARTS):
        raise ValueError('0 bis 5 Teile.')
    pending, key = dict(doc.pending), (doc.career.player, TRAINING+name)
    pending.pop(key, None)
    if parts != training_parts(doc.career.training[name]):
        pending[key] = TRAINING_PARTS[parts]
    doc._set_pending(pending)


def liking_text(value):
    """Like the game: 9948 -> 9.948."""
    return f'{value:,}'.replace(',', '.')


def liking_value(text):
    """The other way round, also with the comma of the game (1,072); ValueError if it is no whole number."""
    match = re.fullmatch(r'([+-]?)([0-9]{1,5}|[0-9]{1,2}[.,][0-9]{3})', text.strip().replace('−', '-'))
    if not match:
        raise ValueError('Zahl von -10.000 bis 10.000 eingeben.')
    value = int(re.sub('[.,]', '', match[2]))
    return -value if match[1] == '-' else value


def stage_liking(doc, name, value):
    _checked(doc)
    if name not in doc.career.likings:
        raise ValueError('In diesem Spielstand nicht gefunden.')
    if type(value) is not int or abs(value) > LIKING_MOST:
        raise ValueError('Zahl von -10.000 bis 10.000 eingeben.')
    pending, key = dict(doc.pending), (doc.career.player, LIKING+name)
    pending[key] = value
    if value == doc.career.likings[name]:
        del pending[key]
    doc._set_pending(pending)


def stored(doc, key):
    """What the loaded save has for a key of this module."""
    if key.startswith(TRAIT):
        return int(int(key[len(TRAIT):]) in doc.career.bought)
    if key.startswith(LIKING):
        return doc.career.likings.get(key[len(LIKING):])
    if key.startswith(TRAINING):
        return doc.career.training.get(key[len(TRAINING):])
    if key.startswith(PERK):
        return int(int(key[len(PERK):]) in (doc.career.perks or {}))
    return doc.career.purse[key[len(PURSE):]] if key.startswith(PURSE) else doc.career.exp[key[len(EXP):]]


def restore(doc, values):
    """Stage {key: value} as kept in a file of changes."""
    _checked(doc)
    for key, value in values.items():
        fits = (value in (0, 1) and int(key[len(TRAIT):]) in doc.career.role.traits.keys()-({FIRST_TRAIT} if not value else set()) if key.startswith(TRAIT) else
                value in (0, 1) and int(key[len(PERK):]) in doc.career.role.perks and doc.career.perks is not None and perk_days(doc, False) is not None if key.startswith(PERK) else
                key[len(PURSE):] in doc.career.purse and 0 <= value <= LIMITS[key[len(PURSE):]] if key.startswith(PURSE) else
                key[len(LIKING):] in doc.career.likings and abs(value) <= LIKING_MOST if key.startswith(LIKING) else
                key[len(TRAINING):] in doc.career.training and value in TRAINING_PARTS if key.startswith(TRAINING) else
                key[len(EXP):] in doc.career.role.curve and 0 <= value <= 2*MOST_POINTS)       # more than the most if bought traits are taken out
        if not fits:
            raise ValueError('Enthält unbekannte Erfahrungspunkte oder Merkmale.')
    doc._set_pending({**doc.pending, **{(doc.career.player, key): value for key, value in values.items() if value != stored(doc, key)}})


def settle(doc, pending):
    """Attributes and overall follow the points; called for every change of doc.pending (which is `pending` by then)."""
    if not available(doc):
        return
    own = doc.career.player
    # A trait whose way was taken back elsewhere (page „Geändert“) goes too.
    # And what stays bought keeps its way.
    for number in doc.career.bought-dropped(doc, pending):
        for other in way_to(number) & dropped(doc, pending):
            pending.pop((own, f'{TRAIT}{other}'))
    have = credited(doc, pending)
    for number in have:
        if not way_to(number) <= active_traits(doc, pending):
            pending.pop((own, f'{TRAIT}{number}'), None)
    kind = role(doc, pending)
    for attribute in doc.career.role.attributes:
        key, now = (own, 'active_'+attribute), points(doc, attribute, pending)
        value = doc.original(*key) if now == doc.career.exp[attribute] and kind is doc.career.role else value_of(attribute, now, kind)
        if value == doc.original(*key):
            pending.pop(key, None)
        else:
            pending[key] = value
    key = own, 'active_overall'
    overall, _ = doc.overall_for(own, doc.values(own))
    if overall is None or overall == doc.original(*key):
        pending.pop(key, None)
    else:
        pending[key] = overall


def apply_numbers(doc, streams):
    """X-factor points, energy and bought X-Factors, in the stream of part NUMBERS (it may get longer); likings in the player stream."""
    if not available(doc):
        return
    changed = {name: liking(doc, name) for name in LIKINGS if (doc.career.player, LIKING+name) in doc.pending}
    if changed:
        write_likings(streams.setdefault(doc.player_frame, bytearray(doc.stream)), changed)
    changed = {name: training(doc, name) for name in doc.career.training if (doc.career.player, TRAINING+name) in doc.pending}
    if changed:
        write_training(streams.setdefault(doc.player_frame, bytearray(doc.stream)), changed)
    index = doc.numbers_frame
    for name, number in LISTED.items():
        key = doc.career.player, PURSE+name
        if key in doc.pending:
            first = streams.setdefault(index, bytearray(doc.inner[index].decoded))
            struct.pack_into('<i', first, numbers(first)[number], doc.pending[key])
    entries = owned(doc)
    if entries != doc.career.owned:
        first = streams.setdefault(index, bytearray(doc.inner[index].decoded))
        at, before = owned_list(first)
        first[at:at+12+4*len(before)] = struct.pack('<3I', 8+4*len(entries), len(entries), 0)+b''.join(entries)
        struct.pack_into('<I', first, 0, struct.unpack_from('<I', first)[0]+4*(len(entries)-len(before)))
    if chosen_perks(doc) or dropped_perks(doc):
        first = streams.setdefault(index, bytearray(doc.inner[index].decoded))
        at, before = perk_list(first)
        raw = {entry[0]: bytes(first[at+12+14*i:at+26+14*i]) for i, entry in enumerate(before)}
        for number in dropped_perks(doc):
            del raw[number]
        for number in chosen_perks(doc):
            bought, end = perk_days(doc, doc.career.role.perks[number].yearly)
            raw[number] = struct.pack('<7H', number, end, end, number, bought, 1, 1)
        first[at:at+12+14*len(before)] = struct.pack('<3I', 8+14*len(raw), len(raw), 0)+b''.join(raw[number] for number in sorted(raw))
        struct.pack_into('<I', first, 0, struct.unpack_from('<I', first)[0]+14*(len(raw)-len(before)))


def set_unpacked(outer, offset, size):
    """The outer stream with another unpacked size for the packed part whose frame starts at offset."""
    count, = struct.unpack_from('<H', outer, len(outer)-2)
    start = len(outer)-2-16*count
    entry, = (at for at in range(start, len(outer)-2, 16) if struct.unpack_from('<I', outer, at+4)[0] == offset-1)
    result = bytearray(outer)
    struct.pack_into('<I', result, entry+12, size)
    return bytes(result)


def clubs_after(doc):
    """(farm team, NHL club) of the own player with a staged transfer."""
    if (doc.career.player, 'roster_team') not in doc.pending:
        return doc.career.clubs
    from nhl27_rosters import system
    return system(doc, doc.team_ids(doc.career.player)[0])[::-1]


def apply(doc, outer):
    """The outer stream with the changed clubs, points, traits and trait points."""
    if getattr(doc, 'career', None) is not None and clubs_after(doc) != doc.career.clubs:
        at = doc.career.offset+CLUBS
        outer = outer[:at]+bytes(clubs_after(doc))+outer[at+2:]
    if not available(doc):
        return outer
    result = bytearray(outer)
    wanted = [points(doc, attribute) for attribute in doc.career.role.attributes]
    struct.pack_into(f'<{len(wanted)}i', result, doc.career.offset+EXP_TOTAL, *wanted)
    for number in credited(doc):
        result[doc.career.offset+TRAITS_BOUGHT+trait_bit(number)//8] |= 1 << trait_bit(number) % 8
    for number in dropped(doc):
        result[doc.career.offset+TRAITS_BOUGHT+trait_bit(number)//8] &= ~(1 << trait_bit(number) % 8)
    if (doc.career.player, PURSE+'traits') in doc.pending:
        struct.pack_into('<i', result, doc.career.offset+TRAIT_POINTS, purse(doc, 'traits'))
    return bytes(result)


def check(doc, again):
    """again: Career read back from the finished save."""
    if (again is None or again.exp != {name: points(doc, name) for name in doc.career.role.attributes} or again.bought != active_traits(doc)
            or again.purse != {name: purse(doc, name) for name in doc.career.purse} or again.owned != owned(doc)
            or again.clubs != clubs_after(doc) or again.perks != active_perks(doc) or again.likings != {name: liking(doc, name) for name in doc.career.likings}
            or again.training != {name: training(doc, name) for name in doc.career.training}):
        raise ValueError('Rücklesevergleich der Erfahrungspunkte fehlgeschlagen.')
