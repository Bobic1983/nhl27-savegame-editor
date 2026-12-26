"""3D heads, hair, eyes and beards of the players: lists of the game and the rules for changing a head (24.12.2026).

nhl27_heads.json is the list of the game version the editor was built for (tools/export_heads.py); after reading the game
folder kopfbilder/liste.json counts instead. Only heads whose model is in the game are listed: 144 licensed names
(Hasek, Kariya, …) exist without one and must never be offered. The 53 special figures (yeti, clown, …) are left out too.

Game-confirmed (user 23./24.12.2026): head and hair written by the editor (probe KOPF1, also licensed heads); heads
changed in the game's own editor for skaters, goalies and with women's heads, NHL alive. See
diagnostics/KOPF-ID-2026-12-23.md.
"""
import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHIPPED = HERE/'nhl27_heads.json'
CACHED = HERE.parent/'kopfbilder/liste.json'

OWN_HAIR = 0xFFFF           # stored as -1: the hair that belongs to a licensed head
DEFAULT_HAIR = 14           # short, marked by the game as fitting every type
DEFAULT_HAIR_FEMALE, DEFAULT_BROW_FEMALE = 1001, 100        # most frequent ones of the game database
# What a player looks like besides the head; order of the values in the list file.
LOOK_KEYS = ('hair_id', 'hair_color', 'eye_color', 'brow_id', 'brow_color', 'beard_type', 'beard_color', 'beard_start',
             'beard_max', 'beard_growth')
KEYS = ('head_id', 'head_texture', 'skin_tone', *LOOK_KEYS)
AREAS = {'Haare': ('hair_id', 'hair_color'), 'Augen': ('eye_color', 'brow_id', 'brow_color'),
         'Bart': ('beard_type', 'beard_color', 'beard_start', 'beard_max', 'beard_growth')}
NO_BEARD = {'beard_type': 0, 'beard_start': 0, 'beard_max': 0}

COLORS = {0: 'Schwarz', 1: 'Dunkelbraun', 2: 'Braun', 3: 'Dunkelblond', 4: 'Hellbraun', 5: 'Blond', 6: 'Rot', 7: 'Weiß',
          8: 'Orange', 9: 'Blassblond', 10: 'Blassbraun', 11: 'Rotblond', 12: 'Silber', 13: 'Graubraun'}
EYES = {0: 'Blau', 1: 'Hellblau', 2: 'Braun', 3: 'Hellbraun', 4: 'Haselnuss', 5: 'Grün', 6: 'Gelb'}
BEARDS = {0: 'Kein Bart', 1: 'Vollbart', 2: 'Kinnbart', 3: 'Teilbart', 4: 'Lückenhaft', 5: 'Wildwuchs', 6: 'Schnurrbart',
          7: 'Koteletten', 8: 'Jagr', 9: 'Kinnbetont', 10: 'Hufeisen', 11: 'Kinnbart 2', 12: 'Vollbart 2', 13: 'Teilbart 2',
          14: 'Gepflegt', 15: 'Kinnbetont 2', 16: 'Schnurrbart 2'}


@dataclass(frozen=True)
class Head:
    number: int
    name: str               # person, or '' for a made-up head
    female: bool
    skin: int | None        # skin tone 1 (light) to 13; None: licensed head no player of the game database has
    look: tuple | None      # values of LOOK_KEYS of the person in the game database

    @property
    def real(self):
        return bool(self.name)

    @property
    def label(self):
        return f'{self.name} [{self.number}]' if self.real else f'Kopf {self.number}'


@dataclass(frozen=True)
class CoachHead:
    """3D head of a coach (person row +60). Mapping 24.12.2026, diagnostics/COACH-KOEPFE-2026-12-24.md: the portrait of the
    menus (+64) has the same number, for women's heads (0-15) the number + 1000 (all 11,973 coach rows checked)."""
    number: int
    name: str               # person, or '' for a made-up coach

    @property
    def kind(self):
        """'real' coach, 'player' in a suit, 'female' or 'male' (made up)."""
        if self.name:
            return 'real' if self.number >= 60000 else 'player'
        return 'female' if self.number < 100 else 'male'


COACHES = {}                # number -> CoachHead, only heads whose model is in the game
COACH_PORTRAITS = set()     # numbers of the coach portraits; some belong to no head
HEADS = {}                  # number -> Head
CHOICES = {key: {} for key in KEYS}         # field key -> {value: label}; filled in place, the fields share these dicts


def is_female_hair(number):
    return 1000 <= number < 2000


def hair_label(number):
    return ('Eigene Haare' if number == OWN_HAIR else f'Frauenfrisur {number}' if is_female_hair(number) else f'Frisur {number}')


# ---------------------------------------------------------------- list file
def build(raw, persons=None, coaches=None):
    """List of the editor from what nhl27_gamefiles.read_lists found. persons: {number: dict(name, female, skin, look)} of
    the game database, coaches: {number: name}; without them the ones already known are kept."""
    if coaches is None:
        coaches = {c.number: c.name for c in COACHES.values() if c.name}
    if persons is None:
        persons = {h.number: dict(name=h.name, female=h.female, skin=h.skin, look=h.look) for h in HEADS.values() if h.real}
    heads = []
    for number, name in sorted(raw['heads'].items()):
        if number not in raw['models'] or name.startswith(('special_', 'ferender_')):
            continue
        if name.startswith(('male_', 'female_')):
            if number in raw['tone']:
                heads.append([number, '', int(name.startswith('female_')), raw['tone'][number], None])
        else:
            known = persons.get(number, {})
            look = known.get('look')
            heads.append([number, known.get('name') or name.replace('_', ' ').title(), int(known.get('female', False)),
                          known.get('skin'), list(look) if look else None])
    maps, menu = raw['maps'], raw['menu']
    return dict(
        heads=heads,
        hair=sorted({int(r['assetid']) for r in menu['hair']} & raw['hair_models']),
        colors=sorted(int(r['assetid']) for r in menu['haircolor']),
        eyes=sorted(n for n in maps['player_eye_color_mapping'] if n < 255),
        brows=sorted(maps['player_eyebrow_style_mapping']),
        beards=sorted(maps['player_beard_style_mapping']),
        lengths=sorted(maps['player_beard_stage_mapping']),
        coach_portraits=sorted(raw['coach_portraits']),
        coaches=[[n, '' if name.startswith(('male_', 'female_')) else coaches.get(n) or name.replace('_', ' ').title()]
                 for n, name in sorted(raw['coaches'].items()) if n in raw['coach_models']])


def dump(catalog):
    """One head per line, so that differences between game versions stay readable."""
    def rows(key):
        return f' {json.dumps(key)}: [\n' + ',\n'.join('  '+json.dumps(row, ensure_ascii=False) for row in catalog[key]) + '\n ]'
    lines = [f' {json.dumps(key)}: {json.dumps(value)}' for key, value in catalog.items() if key not in ('heads', 'coaches')]
    return '{\n' + ',\n'.join([*lines, rows('coaches'), rows('heads')]) + '\n}\n'


def _parse(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    heads = {n: Head(n, name, bool(female), skin, tuple(look) if look else None) for n, name, female, skin, look in data['heads']}
    lists = {key: [int(n) for n in data[key]] for key in ('hair', 'colors', 'eyes', 'brows', 'beards', 'lengths')}
    if not heads or not all(lists.values()) or any(h.look and len(h.look) != len(LOOK_KEYS) for h in heads.values()):
        raise ValueError('Kopfliste unvollständig')
    coaches = {n: CoachHead(n, name) for n, name in data['coaches']}
    portraits = {int(n) for n in data['coach_portraits']}
    if not coaches or not portraits:
        raise ValueError('Trainerliste unvollständig')
    return heads, lists, coaches, portraits


def load(paths=None):
    """Fill HEADS and CHOICES from the first readable list; returns its path (None: no list, nothing is offered)."""
    for path in paths or (CACHED, SHIPPED):
        try:
            heads, lists, coaches, portraits = _parse(path)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        HEADS.clear()
        HEADS.update(heads)
        COACHES.clear()
        COACHES.update(coaches)
        COACH_PORTRAITS.clear()
        COACH_PORTRAITS.update(portraits)
        colors = {n: COLORS.get(n, f'Farbe {n}') for n in lists['colors']}
        lengths = {n: 'Keine' if n == 0 else f'Stufe {n}' for n in lists['lengths']}
        labels = {n: h.label for n, h in heads.items()}
        new = dict(head_id=labels, head_texture=labels, skin_tone={n: f'Hautton {n}' for n in range(1, 14)},
                   hair_id={OWN_HAIR: hair_label(OWN_HAIR), **{n: hair_label(n) for n in lists['hair']}},
                   hair_color=colors, brow_color=colors, beard_color=colors,
                   eye_color={n: EYES.get(n, f'Augenfarbe {n}') for n in lists['eyes']},
                   brow_id={n: f'Brauen {n}' for n in lists['brows']},
                   beard_type={n: BEARDS.get(n, f'Bartform {n}') for n in lists['beards']},
                   beard_start=lengths, beard_max=lengths, beard_growth={n: f'Stufe {n}' for n in range(3)})
        for key, choices in new.items():
            CHOICES[key].clear()
            CHOICES[key].update(choices)
        return Path(path)
    return None


# ---------------------------------------------------------------- rules
def kind(number):
    """What decides about hair, brows and beard: 'real', 'female', 'male' or None (special figure, unknown)."""
    head = HEADS.get(number)
    return None if head is None else 'real' if head.real else 'female' if head.female else 'male'


def change(number, now, old):
    """Field values that belong to choosing this head. now/old: current and stored values of the player.

    Like the game's own editor: head and skin always change together, hair and beard stay between two men's heads.
    A licensed head brings its own hair and the eyes, brows and beard of the person (as in probe KOPF1). A made-up head is
    bald, so the own hair of a licensed one is replaced; women's heads get women's hair and brows and no beard.
    The gender byte stays as it is: the game did not touch it for a woman's head either (BeAGM9, 24.12.2026)."""
    if number == old['head_id']:
        back = {'head_id': number, 'skin_tone': old['skin_tone']}
        if kind(now['head_id']) != kind(number) or kind(number) == 'real':
            back.update({key: old[key] for key in LOOK_KEYS})
        return back
    head = HEADS.get(number)
    if head is None:
        raise ValueError('Dieser Kopf ist nicht in der Liste des Spiels.')
    values = {'head_id': number}
    if head.skin is not None:
        values['skin_tone'] = head.skin
    if head.real:
        values.update(zip(LOOK_KEYS, head.look) if head.look else {'hair_id': OWN_HAIR})
    elif head.female:
        values.update(NO_BEARD)
        if not is_female_hair(now['hair_id']):
            values['hair_id'] = DEFAULT_HAIR_FEMALE
        if now['brow_id'] < 100:
            values['brow_id'] = DEFAULT_BROW_FEMALE
    else:
        if now['hair_id'] == OWN_HAIR or is_female_hair(now['hair_id']):
            stored = old['hair_id']
            values['hair_id'] = DEFAULT_HAIR if stored == OWN_HAIR or is_female_hair(stored) else stored
        if now['brow_id'] >= 100:
            values['brow_id'] = old['brow_id'] if old['brow_id'] < 100 else 0
    return values


def companions(values, old):
    """Fields besides the head that only came with choosing it (their value is the one change() gives)."""
    if values['head_id'] == old['head_id']:
        return set()
    try:
        came = change(values['head_id'], old, old)
    except ValueError:
        return set()
    return {key for key, value in came.items() if key != 'head_id' and values[key] == value and old[key] != value}


def areas(keys):
    """Short names for a set of look fields: ['Haare', 'Bart']."""
    return [name for name, fields in AREAS.items() if set(fields) & set(keys)]


def problem(values):
    """Why this combination must not be written, or None."""
    if values['hair_id'] == OWN_HAIR and kind(values['head_id']) in ('male', 'female'):
        return 'Eigene Haare haben nur echte Köpfe. Bitte eine Frisur wählen.'
    if values['beard_start'] > values['beard_max']:
        return 'Der Bart kann zu Beginn nicht länger sein als höchstens.'
    return None


def with_beard(values, now):
    """Beard fields that follow the changed one: never longer at the start than at most, and a shape is visible."""
    values = dict(values)
    if 'beard_start' in values and values['beard_start'] > now['beard_max']:
        values['beard_max'] = values['beard_start']
    elif 'beard_max' in values and values['beard_max'] < now['beard_start']:
        values['beard_start'] = values['beard_max']
    elif values.get('beard_type') and now['beard_max'] == 0:
        values.update(beard_start=2, beard_max=3)
    return values


def options(key, head):
    """Values the tab offers for a field, depending on the head the player has."""
    values, group = list(CHOICES[key]), HEADS.get(head)
    female = bool(group and group.female)
    if key == 'hair_id':
        own = bool(group and group.real)
        return [n for n in values if (own if n == OWN_HAIR else is_female_hair(n) == female)]
    if key == 'brow_id':
        return [n for n in values if (n >= 100) == female]
    if key.startswith('beard') and female:
        return []
    if key == 'beard_type':         # 8 "jagr": no player of the game has it, its picture is only a placeholder
        return [n for n in values if n != 8]
    return values


# ---------------------------------------------------------------- coaches
def coach_portrait(head):
    """Portrait that belongs to a coach's head."""
    return head+1000 if head < 100 else head


def coach_head(portrait):
    """Head that belongs to a coach's portrait, None for a picture without one."""
    head = portrait-1000 if 1000 <= portrait < 1100 else portrait
    return head if head in COACHES and coach_portrait(head) == portrait else None


def portraits_without_head():
    return sorted(COACH_PORTRAITS-{coach_portrait(n) for n in COACHES})


def coach_label(field, number):
    """'Kopf Jared Bednar [60007]', 'Porträt 1015'. field: 'head' or 'portrait'."""
    coach = COACHES.get(number)
    text = f'{coach.name} [{number}]' if coach and coach.name else str(number)
    return f"{'Kopf' if field == 'head' else 'Porträt'} {text}"


load()
