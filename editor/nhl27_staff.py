"""Coaches and scouts of the franchise (core frame, native arrays). Mapping 04.12.2026.

Game comparison with user screenshots (port slot BeAGM0, game date 11.02.2027), see
diagnostics/MITARBEITER-ABGLEICH-2026-12-04.md:
- Coach people, 80-byte rows: +0 u32 staff id, +4 u8 team, +8/+34 first/last name (26 bytes each),
  +60 u32 3D head, +64 u32 portrait (24.12.2026, diagnostics/COACH-KOEPFE-2026-12-24.md),
  +68 u32 salary, +74 u8 age, +76 u8 years left. Sum of the 8 Quebec/Gatineau salaries = shown 6,372 M$.
- Coach skills, 44-byte rows with the same ids: +8 six i16 (offense, defense, power play, penalty kill,
  teaching, influence), +35 overall stage 1-10 (E … A+), +40 role slot. The game shows stored+200 (stored >= 800), below that (stored+30)/0.83.
- Scouts of the user's organisation, 120-byte rows: +0/+26 names, +96 u32 id, +100 u32 salary,
  +104 u8 7 = pro scout, +106 u8 age, +109 u8 years left, +113 u8 overall grade. Sum of 18 salaries = shown 2,130 M$.
The id and salary of a scout come AFTER the names inside the same row.
Scouts, mapped 05.12.2026 (all 18 cards of the user's scouts, 252/252 values):
  +52..+74 region knowledge (23 regions, REGIONS order), +78..+91 the 14 evaluation skills (EVAL_SKILLS order),
  each 1-10 = E … A+; +115 assigned region, +116 its region group (REGION_GROUPS, same pairs in all 18 saves).
  +75..+77 and +114/+117 are unknown and never written.
- Coaches without a contract (26.12.2026, diagnostics/PERSONALMARKT-2026-12-26.md), 96-byte rows: +0/+26 names, +52 six grades 1-10
  (SKILLS order), +60 u32 3D head, +64 u32 staff id (kept when hired), +68 u32 portrait, +72 u32 salary asked, +80 i16/+93 u8
  training focus, +82 u8 age, +87 u8 overall grade, +92 u8 1 = goalie coach. Checked with 58 coaches hired between two saves.
  +85 contract years wanted and +90 the post on the card (0 = NHL head coach … 5 = AHL assistant) are certain since 27.12.2026
  (220 of 220 coach objects of the running game), but not shown and never written, like every other byte of the row.
  Free scouts have only id, age, region group and a level in the save, no name and no grades.

Writes: salary, coach skills, scout salary/grade game-confirmed (probes M1-M4, several days, "NHL lebt").
Region knowledge, evaluation skills and assigned region: NOT game-confirmed yet. Tables are located by their
native header <I size><Q count> and validated row by row; nothing is guessed when the layout does not match.
"""
import re
import struct
from dataclasses import dataclass, field

import nhl27_heads as heads_mod

COACH_STRIDE = 80
SKILL_STRIDE = 44
SCOUT_STRIDE = 120
FREE_STRIDE = 96
SKILLS = ('offense', 'defense', 'powerplay', 'penalty_kill', 'teaching', 'influence')
SKILL_LABELS = {'offense': 'Angriff', 'defense': 'Verteidigung', 'powerplay': 'Powerplay',
                'penalty_kill': 'Penalty Kill', 'teaching': 'Lehre', 'influence': 'Coach-Einfluss'}
ROLES = {0: 'Chefcoach', 1: 'Associate Coach', 2: 'Assistenzcoach', 3: 'Goalie-Coach'}
GRADE_LETTERS = {1: 'E', 2: 'D-', 3: 'D', 4: 'C-', 5: 'C', 6: 'B-', 7: 'B', 8: 'A-', 9: 'A', 10: 'A+'}
# Scout overall stage: natively only 1-6 seen; 7-10 written by the editor, A+ game-confirmed (Busch, NHL lebt, 06.12.2026).
SCOUT_GRADES = GRADE_LETTERS
REGIONS = ('NHL Pacific', 'NHL Central', 'NHL Metropolitan', 'NHL Atlantic', 'AHL Pacific', 'AHL Central',
           'AHL North', 'AHL Atlantic', 'WHL', 'OHL', 'QMJHL', 'USA West', 'USA Central', 'USA East', 'DEL', 'NLA',
           'Extraliga', 'ICE', 'SHL', 'Liiga', 'Allsvenskan', 'Russland', 'Rest der Welt')
# Region group stored next to the assigned region (+116); the groups follow the game's region card.
# "Rest der Welt" is left out: its group was never seen (it may share Russland's 8 or have its own).
REGION_GROUPS = {0: 0, 1: 0, 2: 0, 3: 0, 4: 1, 5: 1, 6: 1, 7: 1, 8: 2, 9: 3, 10: 4, 11: 5, 12: 5, 13: 5,
                 14: 6, 15: 6, 16: 6, 17: 6, 18: 7, 19: 7, 20: 7, 21: 8}
EVAL_SKILLS = ('Feldprofi - Schießen', 'Feldprofi - Puckbeherrschung', 'Feldprofi - Sinne', 'Feldprofi - Skating',
               'Feldprofi - Körperkraft', 'Feldprofi - Verteidigung', 'Goalie - Reflexe', 'Goalie - Puckkontrolle',
               'Goalie - Athletik', 'Charakter-Bewertung', 'Team-Stärken', 'Scout-Effizienz', 'Talent-Entdeckung',
               'X-Factor-Attribut')
# Order on the game's card (two columns) as indices into EVAL_SKILLS.
EVAL_CARD_ORDER = (0, 2, 1, 4, 5, 3, 6, 8, 7, 9, 10, 11, 12, 13)
# Coach overall stage (GES) in the skill row: 1-10 = E … A+, all ten stages occur natively (264 coaches per save).
# Writing it: NOT game-confirmed (05.12.2026); the game might recompute it from the skills.
COACH_GRADE_OFFSET = 35
KNOWLEDGE_OFFSET = 52
EVAL_OFFSET = 78
# Grade letters of a coach skill from the shown EP (upper bounds, game screenshots 04.12.2026).
SKILL_GRADES = ((1000, 'E'), (2000, 'D-'), (3000, 'D'), (4000, 'C-'), (5000, 'C'), (6000, 'B-'),
                (7000, 'B'), (8000, 'A-'), (9200, 'A'))
SHOWN_CAP = 10902       # Lawson influence: stored 10,877 is shown as 10,902 / 10,902 EP
SHOWN_MAX = 10900
SALARY_MAX = 20_000_000
# Training focus (TRSP, game card „Trainingsschwerpunkt“), rule found by klod (C1/C2, eboot 0x3f45f50, 21.12.2026):
# a special number w (int16) 0..41 except 6/22 picks FOCUS_TABLE[w]; otherwise the preset index b (byte, capped
# at 232) decides by range. Team coaches: w = person row +72, b = skill row +42 (5/5 Quebec coaches and
# Brind'Amour/Tocchet match), probe TR2 GAME-CONFIRMED (21.12.). Free-coach pool: w = row +0x50, b = row +0x5D, probe TR1
# GAME-CONFIRMED (21.12.).
FOCUS = {0: 'Defensive', 1: 'Stürmer', 2: 'Generalist', 3: 'Goalies', 4: 'Veteranen'}
FOCUS_TABLE = (2, 4, 2, 1, 0, 2, 0, 1, 4, 1, 2, 2, 4, 1, 1, 3, 2, 0, 4, 2, 4, 0, 0, 4, 0, 2, 2, 2, 0, 2, 4, 0, 2, 2, 0, 0,
               2, 4, 2, 1, 0, 2)
# The game's own table of b, read from its memory (27.12.2026, diagnostics/COACH-STIL-2026-12-27.md): 220 of 220 free coaches
# agree, 0-196 and 212 were also seen on cards. 201-232 are single values, 1/0/2/3 in turn.
FOCUS_RANGES = ((0, 39, 2), (40, 79, 1), (80, 119, 0), (120, 150, 2), (151, 159, 3), (160, 200, 4),
                *((b, b, (1, 0, 2, 3)[(b-201) % 4]) for b in range(201, 233)))
# Coaching style (card „Stil“), from the same b (eboot 0x3f46000, 27.12.2026): 13 of 13 cards agree. w has no say in it.
STYLE = {0: 'Ausgewogen', 2: 'Offensiv', 1: 'Defensiv', 3: 'Körperlich', 4: 'Lehrer'}
STYLE_RANGES = ((0, 39, 0), (40, 79, 2), (80, 119, 1), (120, 159, 3), (160, 200, 4),
                *((b, b, (0, 2, 1, 3, 4)[(b-201) % 5]) for b in range(201, 231)), (231, 232, 3))
COACH_SPECIAL_OFFSET = 72    # person row, int16
COACH_PRESET_OFFSET = 42     # skill row, byte
LOOK_OFFSETS = {'head': 60, 'portrait': 64}     # person row, u32


def special_active(w):
    return 0 <= w < len(FOCUS_TABLE) and w not in (6, 22)


def focus_of(w, b):
    """Training focus 0-4; None only for a negative preset."""
    if special_active(w):
        return FOCUS_TABLE[w]
    b = min(b, 232)
    return next((focus for low, high, focus in FOCUS_RANGES if low <= b <= high), None)


def style_of(b):
    """Coaching style 0-4; None only for a negative preset."""
    b = min(b, 232)
    return next((style for low, high, style in STYLE_RANGES if low <= b <= high), None)


# b written for (style, focus). The six pairs with a range of their own get its middle, every other one the only fitting preset
# of 201-220. The game itself has each of 201-232 once (January 2027), so these mixed pairs are NOT game-confirmed yet.
# Veterans exist only with the style teacher.
TRAINING_PRESETS = {**{(style_of(b), focus_of(-1, b)): b for b in range(201, 221)},
                    (0, 2): 20, (2, 1): 60, (1, 0): 100, (3, 2): 135, (3, 3): 155, (4, 4): 176}
STYLE_PRESET = {0: 20, 2: 60, 1: 100, 3: 135, 4: 176}       # while w decides about the focus, b only has to give the style
TEACHER, VETERANS = 4, 4
TRAINING = 'style', 'focus'


def training_write(w, b, style, focus):
    """(new w, new b) that give style and focus; what already fits is kept. ValueError if the game has no such pair."""
    if special_active(w):
        if focus_of(w, b) == focus:
            return w, (b if style_of(b) == style else STYLE_PRESET[style])
        w = -1
    if (style_of(b), focus_of(-1, b)) == (style, focus):
        return w, b
    if (style, focus) not in TRAINING_PRESETS:
        raise ValueError('Den Schwerpunkt Veteranen gibt es nur mit dem Stil Lehrer.')
    return w, TRAINING_PRESETS[style, focus]


def complete_training(coach, values, style, focus):
    """Values to stage, given the style and focus shown now: choosing the veterans brings the style teacher along."""
    if not any(key in values for key in TRAINING):
        return values
    style, focus = values.get('style', style), values.get('focus', focus)
    try:
        training_write(coach.special, coach.preset, style, focus)
    except ValueError:
        if 'style' in values:
            raise
        return {**values, 'style': TEACHER}
    return values


SCOUT_SALARY_MAX = 2_000_000
# Pending keys: (STAFF_BASE - code, 'staff.<field>'); coach code = id, scout code = SCOUT_CODE + id, free coach = FREE_CODE + id.
STAFF_BASE = -1_000_000
SCOUT_CODE = 100_000
FREE_CODE = 200_000


@dataclass
class Coach:
    id: int
    team: int
    first: str
    last: str
    person: int      # row offset in the core stream
    skill_row: int
    salary: int
    age: int
    years: int
    role: int
    skills: tuple
    grade: int = 0   # skill row +35, overall stage 1-10 = E … A+ (8/8 Quebec coaches = game card)
    special: int = -1    # person row +72 (int16), see FOCUS_TABLE
    preset: int = 0      # skill row +42
    head: int = 0        # person row +60, 3D head at the bench
    portrait: int = 0    # person row +64, picture of the menus

    @property
    def focus(self):
        return focus_of(self.special, self.preset)

    @property
    def style(self):
        return style_of(self.preset)

    @property
    def name(self):
        return f'{self.first} {self.last}'.strip()


@dataclass
class Scout:
    row: int
    id: int
    first: str
    last: str
    salary: int
    age: int
    years: int
    pro: bool
    grade: int
    knowledge: tuple = ()
    evaluation: tuple = ()
    region: int = -1
    group: int = -1

    @property
    def region_consistent(self):
        return REGION_GROUPS.get(self.region) == self.group

    @property
    def name(self):
        return f'{self.first} {self.last}'.strip()


@dataclass
class FreeCoach:
    """A coach without a contract; the skills are grades 1-10 here, not EP."""
    id: int
    row: int
    first: str
    last: str
    ratings: tuple
    salary: int      # what the coach asks for
    age: int
    grade: int
    special: int
    preset: int
    goalie: bool
    head: int
    portrait: int

    @property
    def focus(self):
        return focus_of(self.special, self.preset)

    @property
    def style(self):
        return style_of(self.preset)

    @property
    def name(self):
        return f'{self.first} {self.last}'.strip()


@dataclass
class Staff:
    coaches: dict    # id -> Coach
    scouts: dict     # id -> Scout
    free: dict = field(default_factory=dict)     # id -> FreeCoach

    def people(self, kind):
        """{id: person} of one kind: 'coach', 'scout' or 'free' (coach without a contract)."""
        return {'coach': self.coaches, 'scout': self.scouts, 'free': self.free}.get(kind, {})


def shown_skill(stored):
    """EP as the game shows it."""
    return min(stored + 200, SHOWN_CAP) if stored >= 800 else round((stored + 30) / 0.83)


def stored_skill(shown):
    """Inverse of shown_skill (exact for shown >= 1000, within 1 EP below)."""
    return shown - 200 if shown >= 1000 else round(shown * 0.83) - 30


def skill_grade(shown):
    return next((letter for limit, letter in SKILL_GRADES if shown <= limit), 'A+')


def _text(raw):
    end = raw.find(b'\0')
    if end < 0:
        return None
    if raw[end:].strip(b'\0'):
        return None
    try:
        text = raw[:end].decode('utf-8')
    except UnicodeDecodeError:
        return None
    return text if text and text.isprintable() else None


# Native header <I size><Q count>, count 1-1279 (the reader looks for up to 1024); all headers are found in one pass.
_HEADER = re.compile(rb'(?s)(?=..[\x00-\x0f]\x00(?:[^\x00][\x00-\x04]|\x00[\x01-\x04])\x00{6})')


def _headers(stream):
    return [(match.start(), *struct.unpack_from('<IQ', stream, match.start())) for match in _HEADER.finditer(stream)]


def _tables(stream, stride, limit, headers=None):
    for header, size, count in _headers(stream) if headers is None else headers:
        if count <= limit and size == count * stride + 8 and header + 12 + count * stride <= len(stream):
            yield header + 12, count


def _coach_people(stream, first, count):
    result = {}
    for index in range(count):
        row = first + index * COACH_STRIDE
        number = struct.unpack_from('<I', stream, row)[0]
        names = _text(stream[row+8:row+34]), _text(stream[row+34:row+60])
        salary = struct.unpack_from('<I', stream, row+68)[0]
        if number in result or number > 0xFFFF or None in names or salary > SALARY_MAX or not 18 <= stream[row+74] <= 99:
            return None
        result[number] = row
    return result


def _coach_skills(stream, first, count):
    result = {}
    for index in range(count):
        row = first + index * SKILL_STRIDE
        number = struct.unpack_from('<I', stream, row)[0]
        if number in result or stream[row+40] not in ROLES:
            return None
        result[number] = row
    return result


def _scouts(stream, first, count):
    result = {}
    for index in range(count):
        row = first + index * SCOUT_STRIDE
        names = _text(stream[row:row+26]), _text(stream[row+26:row+52])
        number, salary = struct.unpack_from('<II', stream, row+96)
        if (None in names or number in result or salary > SCOUT_SALARY_MAX or not 16 <= stream[row+106] <= 99
                or not 1 <= stream[row+113] <= 12):
            return None
        result[number] = Scout(row, number, names[0], names[1], salary, stream[row+106], stream[row+109],
                               stream[row+104] == 7, stream[row+113],
                               tuple(stream[row+KNOWLEDGE_OFFSET:row+KNOWLEDGE_OFFSET+len(REGIONS)]),
                               tuple(stream[row+EVAL_OFFSET:row+EVAL_OFFSET+len(EVAL_SKILLS)]),
                               stream[row+115], stream[row+116])
    return result


def _free_coaches(stream, first, count):
    result = {}
    for index in range(count):
        row = first + index * FREE_STRIDE
        names = _text(stream[row:row+26]), _text(stream[row+26:row+52])
        head, number, portrait, salary = struct.unpack_from('<4I', stream, row+60)
        ratings = tuple(stream[row+52:row+58])
        if (None in names or number in result or number > 0xFFFF or not 0 < salary <= SALARY_MAX or not 18 <= stream[row+82] <= 99
                or not all(1 <= grade <= 10 for grade in (*ratings, stream[row+87])) or stream[row+92] > 1):
            return None
        result[number] = FreeCoach(number, row, *names, ratings, salary, stream[row+82], stream[row+87],
                                   struct.unpack_from('<h', stream, row+80)[0], stream[row+93], stream[row+92] == 1, head, portrait)
    return result


def read_staff(stream):
    """Coaches and scouts; an empty part when its table is missing or ambiguous.
    In the season the coach tables hold four rows per team (260); in the off-season vacant posts are dropped
    (user save 08.07.2027: 230 rows), so every count is searched. Rows are validated and both tables must hold
    the same ids, which rules out chance matches (21.12.2026)."""
    headers = _headers(stream)
    people = [rows for first, count in _tables(stream, COACH_STRIDE, 1024, headers)
              if (rows := _coach_people(stream, first, count))]
    skills = [rows for first, count in _tables(stream, SKILL_STRIDE, 1024, headers)
              if (rows := _coach_skills(stream, first, count))]
    pairs = [(p, s) for p in people for s in skills if p.keys() == s.keys()]
    coaches = {}
    if len(pairs) == 1:
        persons, skill_rows = pairs[0]
        for number, row in persons.items():
            srow = skill_rows[number]
            if stream[row+4] != stream[srow+4]:
                coaches = {}
                break
            coaches[number] = Coach(number, stream[row+4], _text(stream[row+8:row+34]), _text(stream[row+34:row+60]),
                                    row, srow, struct.unpack_from('<I', stream, row+68)[0], stream[row+74],
                                    stream[row+76], stream[srow+40], struct.unpack_from('<6h', stream, srow+8),
                                    stream[srow+COACH_GRADE_OFFSET],
                                    struct.unpack_from('<h', stream, row+COACH_SPECIAL_OFFSET)[0],
                                    stream[srow+COACH_PRESET_OFFSET],
                                    *struct.unpack_from('<II', stream, row+LOOK_OFFSETS['head']))
    scouts = [rows for first, count in _tables(stream, SCOUT_STRIDE, 64, headers) if (rows := _scouts(stream, first, count))]
    free = [rows for first, count in _tables(stream, FREE_STRIDE, 1024, headers) if (rows := _free_coaches(stream, first, count))]
    # Nobody is hired and free at the same time.
    free = free[0] if len(free) == 1 and not free[0].keys() & coaches.keys() else {}
    return Staff(coaches, scouts[0] if len(scouts) == 1 else {}, free)


def coach_key(coach_id):
    return STAFF_BASE - coach_id


def scout_key(scout_id):
    return STAFF_BASE - SCOUT_CODE - scout_id


def staff_key(kind, number):
    return STAFF_BASE - {'coach': 0, 'scout': SCOUT_CODE, 'free': FREE_CODE}[kind] - number


def is_staff_key(offset, key):
    return offset <= STAFF_BASE and key.startswith('staff.')


def parse_staff_key(offset):
    code = STAFF_BASE - offset
    if code >= FREE_CODE:
        return 'free', code - FREE_CODE
    return ('scout', code - SCOUT_CODE) if code >= SCOUT_CODE else ('coach', code)


# 05.12.2026 (user request): age, contract years and names. NOT game-confirmed yet. The name is written only into
# the person row; older game records (180-byte rows with both coaches' names) keep the old name.
PERSON_FIELDS = {'first': 'Vorname', 'last': 'Nachname', 'age': 'Alter', 'years': 'Vertragsjahre'}
NAME_BYTES = 25          # 26-byte field incl. terminating NUL
YEARS_MAX = 10
COACH_FIELDS = {'salary': 'Gehalt ($)', **PERSON_FIELDS, 'grade': 'Gesamtnote (1 = E … 10 = A+)',
                'focus': 'Trainingsschwerpunkt', 'style': 'Stil',
                **{f'skill.{k}': f'{v} (EP, Anzeige)' for k, v in SKILL_LABELS.items()},
                'portrait': 'Porträt', 'head': 'Kopf im Spiel'}
SCOUT_FIELDS = {'salary': 'Gehalt ($)', **PERSON_FIELDS, 'grade': 'Gesamtnote (1 = E … 10 = A+)',
                'region': 'Eingesetzte Region',
                **{f'knowledge.{i}': f'Regionskenntnis {name} (1 = E … 10 = A+)'
                   for i, name in enumerate(REGIONS)},
                **{f'eval.{i}': f'{name} (1 = E … 10 = A+)' for i, name in enumerate(EVAL_SKILLS)}}
FREE_FIELDS = {'salary': 'Gehaltsforderung ($)', **{key: PERSON_FIELDS[key] for key in ('first', 'last', 'age')},
               'grade': 'Gesamtnote (1 = E … 10 = A+)', 'focus': 'Trainingsschwerpunkt', 'style': 'Stil',
               **{f'rating.{k}': f'{v} (1 = E … 10 = A+)' for k, v in SKILL_LABELS.items()},
               'portrait': 'Porträt', 'head': 'Kopf im Spiel'}
FIELDS_OF = {'coach': COACH_FIELDS, 'scout': SCOUT_FIELDS, 'free': FREE_FIELDS}
KIND_LABELS = {'coach': 'Coach', 'scout': 'Scout', 'free': 'Freier Coach'}
PLACES = {'coach': 'Coaches', 'scout': 'Scouts', 'free': 'Personal'}       # tab or page on which the values stand


def original_value(staff, kind, number, field):
    person = staff.people(kind)[number]
    if field in PERSON_FIELDS:
        return getattr(person, field)
    if kind == 'free':
        return person.ratings[SKILLS.index(field.removeprefix('rating.'))] if field.startswith('rating.') else getattr(person, field)
    if kind == 'coach':
        coach = staff.coaches[number]
        if field == 'salary':
            return coach.salary
        if field == 'grade':
            return coach.grade
        if field in TRAINING:
            return getattr(coach, field)
        if field in LOOK_OFFSETS:
            return getattr(coach, field)
        return shown_skill(coach.skills[SKILLS.index(field.removeprefix('skill.'))])
    scout = staff.scouts[number]
    if field.startswith('knowledge.'):
        return scout.knowledge[int(field.removeprefix('knowledge.'))]
    if field.startswith('eval.'):
        return scout.evaluation[int(field.removeprefix('eval.'))]
    return {'salary': scout.salary, 'grade': scout.grade, 'region': scout.region}[field]


def shown_text(kind, field, value):
    """Value for the change list, as the game shows it."""
    if field in PERSON_FIELDS:
        return str(value)
    if field == 'salary':
        return f'{value:,} $'.replace(',', '.')
    if field == 'focus':
        return FOCUS.get(value, f'unbekannt ({value})')
    if field == 'style':
        return STYLE.get(value, f'unbekannt ({value})')
    if field in LOOK_OFFSETS:
        return heads_mod.coach_label(field, value)
    if field.startswith('skill.'):
        return f'{value:,} EP {skill_grade(value)}'.replace(',', '.')
    if field == 'region':
        return REGIONS[value] if 0 <= value < len(REGIONS) else f'Rohwert {value}'
    if field == 'grade' or field.startswith(('knowledge.', 'eval.', 'rating.')):
        return f'{GRADE_LETTERS.get(value, "?")} ({value})'
    return str(value)


def check_scout(scout, field, value):
    """Row-specific check: the region group is only rewritten when the stored pair is a known one."""
    if field == 'region' and not scout.region_consistent:
        raise ValueError(f'{scout.name}: gespeicherte Region {scout.region} und Gruppe {scout.group} passen nicht zur '
                         'bekannten Zuordnung, Region wird nicht geändert.')


def encode_name(text):
    raw = text.encode('utf-8')
    return raw + b'\0' * (NAME_BYTES + 1 - len(raw))


def check_value(kind, field, value):
    if field in ('first', 'last'):
        if not isinstance(value, str) or value != value.strip() or not value or not value.isprintable():
            raise ValueError(f'{PERSON_FIELDS[field]}: bitte einen Namen ohne Leerzeichen am Anfang/Ende eingeben.')
        if len(value.encode('utf-8')) > NAME_BYTES:
            raise ValueError(f'{PERSON_FIELDS[field]}: höchstens {NAME_BYTES} Byte (Umlaute zählen doppelt).')
        return
    if type(value) is not int:
        raise ValueError('Bitte eine ganze Zahl eingeben.')
    if field == 'salary':
        limit = SCOUT_SALARY_MAX if kind == 'scout' else SALARY_MAX
        if not 0 < value <= limit:
            raise ValueError(f'Gehalt: 1 bis {limit:,} $.'.replace(',', '.'))
    elif field == 'age':
        low = 16 if kind == 'scout' else 18   # the reader's plausibility limits
        if not low <= value <= 99:
            raise ValueError(f'Alter: {low} bis 99.')
    elif field == 'years':
        if not 0 <= value <= YEARS_MAX:
            raise ValueError(f'Vertragsjahre: 0 bis {YEARS_MAX}.')
    elif field == 'grade':
        if value not in GRADE_LETTERS:
            raise ValueError('Gesamtnote: 1 (E) bis 10 (A+).')
    elif field == 'focus' and kind != 'scout':
        if value not in FOCUS:
            raise ValueError('Trainingsschwerpunkt: 0 Defensive, 1 Stürmer, 2 Generalist, 3 Goalies, 4 Veteranen.')
    elif field == 'style' and kind != 'scout':
        if value not in STYLE:
            raise ValueError('Stil: 0 Ausgewogen, 1 Defensiv, 2 Offensiv, 3 Körperlich, 4 Lehrer.')
    elif field == 'head' and kind != 'scout':
        if value not in heads_mod.COACHES:
            raise ValueError('Diesen Coach-Kopf gibt es im Spiel nicht.')
    elif field == 'portrait' and kind != 'scout':
        if value not in heads_mod.COACH_PORTRAITS:
            raise ValueError('Dieses Coach-Porträt gibt es im Spiel nicht.')
    elif field == 'region':
        if value not in REGION_GROUPS:
            raise ValueError('Region: 0 (NHL Pacific) bis 21 (Russland); „Rest der Welt“ ist noch nicht zugeordnet.')
    elif kind == 'scout' and field in SCOUT_FIELDS or kind == 'free' and field in FREE_FIELDS:   # knowledge.<i>, eval.<i>, rating.<skill>
        if value not in GRADE_LETTERS:
            raise ValueError('Note: 1 (E) bis 10 (A+).')
    elif field.removeprefix('skill.') in SKILLS:
        if not 0 <= value <= SHOWN_MAX:
            raise ValueError(f'Fähigkeit: 0 bis {SHOWN_MAX} EP.')
    else:
        raise ValueError('Unbekanntes Mitarbeiterfeld.')


def write_training(stream, staff, kind, number, values):
    """Style and focus come from the same two stored numbers and are written together; values: those that changed."""
    coach = staff.people(kind)[number]
    special, preset = training_write(coach.special, coach.preset, *(values.get(key, getattr(coach, key)) for key in TRAINING))
    special_at, preset_at = ((coach.person+COACH_SPECIAL_OFFSET, coach.skill_row+COACH_PRESET_OFFSET) if kind == 'coach' else
                             (coach.row+80, coach.row+93))
    struct.pack_into('<h', stream, special_at, special)
    stream[preset_at] = preset


def write_value(stream, staff, kind, number, field, value):
    """Write one staged value (as shown in the game) into a bytearray copy of the core stream."""
    if field in TRAINING and kind != 'scout':
        write_training(stream, staff, kind, number, {field: value})
    elif kind == 'coach':
        coach = staff.coaches[number]
        if field == 'salary':
            struct.pack_into('<I', stream, coach.person+68, value)
        elif field in ('first', 'last'):
            start = coach.person + (8 if field == 'first' else 34)
            stream[start:start+NAME_BYTES+1] = encode_name(value)
        elif field == 'age':
            stream[coach.person+74] = value
        elif field == 'years':
            stream[coach.person+76] = value
        elif field == 'grade':
            stream[coach.skill_row+COACH_GRADE_OFFSET] = value
        elif field in LOOK_OFFSETS:
            struct.pack_into('<I', stream, coach.person+LOOK_OFFSETS[field], value)
        else:
            index = SKILLS.index(field.removeprefix('skill.'))
            # An unchanged shown value never rewrites the stored one (the inverse is approximate below 1000).
            struct.pack_into('<h', stream, coach.skill_row+8+2*index, stored_skill(value))
    elif kind == 'free':
        coach = staff.free[number]
        if field in ('first', 'last'):
            start = coach.row + (0 if field == 'first' else 26)
            stream[start:start+NAME_BYTES+1] = encode_name(value)
        elif field in ('head', 'portrait', 'salary'):
            struct.pack_into('<I', stream, coach.row+{'head': 60, 'portrait': 68, 'salary': 72}[field], value)
        elif field in ('age', 'grade'):
            stream[coach.row+{'age': 82, 'grade': 87}[field]] = value
        elif field.startswith('rating.'):
            stream[coach.row+52+SKILLS.index(field.removeprefix('rating.'))] = value
        else:
            raise ValueError('Unbekanntes Mitarbeiterfeld.')
    else:
        scout = staff.scouts[number]
        if field == 'salary':
            struct.pack_into('<I', stream, scout.row+100, value)
        elif field in ('first', 'last'):
            start = scout.row + (0 if field == 'first' else 26)
            stream[start:start+NAME_BYTES+1] = encode_name(value)
        elif field == 'age':
            stream[scout.row+106] = value
        elif field == 'years':
            stream[scout.row+109] = value
        elif field == 'grade':
            stream[scout.row+113] = value
        elif field == 'region':
            check_scout(scout, field, value)
            stream[scout.row+115] = value
            stream[scout.row+116] = REGION_GROUPS[value]
        elif field.startswith('knowledge.'):
            stream[scout.row+KNOWLEDGE_OFFSET+int(field.removeprefix('knowledge.'))] = value
        elif field.startswith('eval.'):
            stream[scout.row+EVAL_OFFSET+int(field.removeprefix('eval.'))] = value
        else:
            raise ValueError('Unbekanntes Mitarbeiterfeld.')
