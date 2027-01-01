"""Version-specific NHL27 field positions; NHL25 offsets are never written directly."""
from nhl25_editor_core import FIELDS as NHL25_FIELDS, Field
from nhl27_heads import CHOICES as HEAD_CHOICES
import nhl27_xfactors as xfactors

# As at the ice hockey tournaments (IIHF/IOC), for narrow lists; the same in every language. Keys: field "nationality".
NATION_CODES = {
    0: 'CAN', 14: 'USA', 66: 'DEN', 67: 'FIN', 68: 'NOR', 69: 'SWE', 70: 'BLR', 71: 'EST', 72: 'KAZ', 73: 'KGZ', 74: 'LAT', 75: 'LTU', 76: 'RUS',
    77: 'UKR', 78: 'AUT', 79: 'BEL', 80: 'BIH', 81: 'CRO', 82: 'CZE', 83: 'GBR', 84: 'FRA', 85: 'GER', 86: 'HUN', 87: 'ITA', 88: 'MNE', 89: 'NED',
    90: 'NIR', 91: 'POL', 92: 'ROU', 93: 'SCO', 94: 'SRB', 95: 'SVK', 96: 'SLO', 97: 'SUI', 98: 'AUS', 99: 'BAH', 100: 'BRA', 101: 'BRU', 102: 'MYA',
    103: 'CHN', 104: 'COL', 105: 'COD', 106: 'FIJ', 107: 'IND', 108: 'ISR', 109: 'JPN', 110: 'LBR', 111: 'NZL', 112: 'NGR', 113: 'PRK', 114: 'PHI',
    115: 'PUR', 116: 'SGP', 117: 'RSA', 118: 'KOR', 119: 'TAN', 127: '—',
}
POSITIONS = {5:'G',3:'LV',4:'RV',1:'LA',0:'C',2:'RA'}
POSITION_GROUP = {0:0,1:1,2:2,3:3,4:3,5:4}

# In-game potential names per position group (user player cards 25.11.2026 and card probe PK1 27.11.2026,
# diagnostics/POTENTIAL-PRAEZISION-2026-11-25.md). All levels 1–10 are backed by a card.
POTENTIAL_NAMES = {
    'F': {10:'Franchise', 9:'Elite', 8:'Top 6 Stürmer', 7:'Top 9 Stürmer', 6:'Untere 6 Stürmer',
          5:'Top 6 AHL-Stürmer', 4:'Untere 6 AHL-Stürmer', 3:'4. Reihe AHL-Stürmer', 2:'Extra AHL-Stürmer',
          1:'Andere AHL-Stürmer'},
    'D': {10:'Franchise', 9:'Elite', 8:'Top 4 V', 7:'Top 6 V', 6:'7. Verteidiger', 5:'Top 2 AHL-V',
          4:'Top 4 AHL-V', 3:'Top 6 AHL-V', 2:'7. AHL-V', 1:'Andere AHL-V'},
    'G': {10:'Franchise', 9:'Elite', 8:'Starter', 7:'Fringe-Starter', 6:'Ersatz', 5:'AHL-Starter',
          4:'AHL-Fringe-Torhüter', 3:'AHL-Ersatz', 2:'AHL-Extra-Torhüter', 1:'Anderer AHL-Torhüter'},
}
# Stored precision 0–5; the game shows Hoch / Mitt. / Nied. Older players (about 27+) show "Exakt" regardless.
PRECISION_NAMES = {0:'Hoch', 1:'Mittel (Stufe 1)', 2:'Mittel (Stufe 2)', 3:'Mittel (Stufe 3)',
                   4:'Niedrig (Stufe 4)', 5:'Niedrig (Stufe 5)'}


def potential_choices(position_group):
    names = POTENTIAL_NAMES['G' if position_group == 4 else 'D' if position_group == 3 else 'F']
    return {n: f'{n} – {names[n]}' if n in names else f'{n} – (Name unbekannt)' for n in range(10, 0, -1)}


class NHL27Field(Field):
    def read(self, stream, start):
        if self.kind in ('name', 'place'):
            return stream[start+self.offset:start+self.offset+self.size].split(b'\0', 1)[0].decode('utf-8')
        if self.kind == 'potential':
            raw = int.from_bytes(stream[start+self.offset:start+self.offset+self.size], 'little')
            return 10-raw if 0 <= raw <= 9 else raw
        if self.kind == 'date_part':
            return stream[start+self.offset] + 1
        if self.kind == 'signed':
            return int.from_bytes(stream[start+self.offset:start+self.offset+self.size], 'little', signed=True)
        return super().read(stream, start)

    def encode(self, value):
        if self.kind == 'signed':
            if type(value) is not int or value not in self.choices:
                raise ValueError(f'{self.label}: Dieser Wert ist nicht zum Schreiben freigegeben.')
            return value.to_bytes(self.size, 'little', signed=True)
        if self.kind == 'date_part':
            if type(value) is not int or not self.minimum <= value <= self.maximum:
                raise ValueError(f'{self.label}: ganze Zahl von {self.minimum} bis {self.maximum} eingeben.')
            return bytes([value-1])
        if self.kind == 'potential':
            if type(value) is not int or not 1 <= value <= 10:
                raise ValueError('Potential: ganze Zahl von 1 bis 10 eingeben.')
            return bytes([10-value])
        if self.kind == 'place':
            # Birthplace (+0x00, 40 bytes UTF-8). The game stores it in capitals;
            # empty is valid (321 of 4771 players in the reference save).
            if not isinstance(value, str) or not all(c.isprintable() for c in value):
                raise ValueError(f'{self.label}: druckbaren Ortsnamen eingeben.')
            raw = value.strip().upper().encode('utf-8')
            if len(raw) >= self.size:
                raise ValueError(f'{self.label}: maximal {self.size-1} UTF-8-Bytes.')
            return raw.ljust(self.size, b'\0')
        if self.kind != 'name':
            return super().encode(value)
        if not isinstance(value, str) or not value.strip() or not all(c.isprintable() for c in value):
            raise ValueError(f'{self.label}: druckbaren Namen eingeben.')
        raw = value.encode('utf-8')
        if len(raw) >= self.size:
            raise ValueError(f'{self.label}: maximal {self.size-1} UTF-8-Bytes.')
        return raw.ljust(self.size, b'\0')


OFFSETS = {
    # Jersey: +0x175 = preferred number (kept by team-less created players),
    # +0x176 = number in the current team (0 without team). The in-game
    # "Kapitäne und Trikots" menu changes +0x176 only (user probe 06.11.2026,
    # Nadeau 82 -> 83). See 'team_jersey' below.
    'first_name': 0x28, 'last_name': 0x41, 'jersey': 0x175,
    'nationality': 0x16A, 'birth_year': 0x135, 'player_type': 0x1DF,
    'potential': 0x1D5, 'precision': 0x1D2,
    'draft_year': 0x154, 'draft_round': 0x152, 'draft_pick': 0xA4,
    'salary': 0xA0, 'term': 0x14C, 'contract_type': 0x16C,
}
# Both complete rating runs and the first rating group occur eight bytes later
# than their NHL25 counterparts in the decoded NHL27 franchise records.
for _field in NHL25_FIELDS:
    if _field.group == 'Attribute':
        OFFSETS[_field.key] = _field.offset + 8
# Skater labels were swapped in the inherited NHL25 map: +0x21D is Defensive Awareness, +0x1C0 Durability
# (user saw Reischeld's 93 under "Def. Bewusstsein" in-game, 24.11.2026; goalies already use +0x1C0 as durability).
OFFSETS['active_defensive_awareness'], OFFSETS['active_durability'] = 0x21D, 0x1C0

FIELDS = [NHL27Field(**{**f.__dict__, 'offset': OFFSETS[f.key],
                       **({'size': 2} if f.key == 'draft_pick' else {}),
                       **({'label': 'Bevorzugte Trikotnummer'} if f.key == 'jersey' else {}),
                       **({'kind': 'potential', 'minimum': 1, 'maximum': 10, 'choices': None,
                           'label': 'Potential (1–10)'} if f.key == 'potential' else {})}) for f in NHL25_FIELDS]
# +0x176 mirrors the number in the current team (0 without team). It is shown
# read-only: writing it had no in-game effect (probes M1/M2, 06.11.2026), the
# authoritative team number lives elsewhere. +0x175 (preferred number) is
# game-confirmed via the in-game player editor (probe M2).
TEAM_JERSEY_OFFSET = 0x176
FIELDS += [NHL27Field('birthplace', 'Geburtsort', 0x00, 40, kind='place'),
           NHL27Field('portrait_id', 'Porträt-ID', 0x9C, 2, maximum=65535, group='Porträt'),
           NHL27Field('portrait_flag', 'Bild aktiviert', 0x15F, choices={0: 'Nein', 1: 'Ja'}, group='Porträt'),
           NHL27Field('birth_day', 'Geburtstag: Tag', 0x132, minimum=1, maximum=31, kind='date_part'),
           NHL27Field('birth_month', 'Geburtstag: Monat', 0x133, minimum=1, maximum=12, kind='date_part'),
           NHL27Field('position', 'Position', 0x1AD, maximum=5, choices=POSITIONS),
           NHL27Field('secondary_position', 'Zweitposition', 0x1AE, choices={255:'Keine',**POSITIONS}),
           NHL27Field('draft_team', 'Draftteam', 0x153, choices={255:'Keine Angabe'}),
           # Commentary name (in-game editor "Kommentarname"): uint16 id of the game's audio name list, sorted
           # alphabetically (Aab = 1). Found by save diff F1 (21.12.2026: Reischeld 9372 "Reichert" -> 1 "Aab"),
           # probe KN1 (only +0x90, 9372 -> 6892) GAME-CONFIRMED: the game editor shows "MacKinnon";
           # same last name -> same id in 3887 of 3892 names. The game's editor also set +0x73 255 -> 0, meaning
           # unknown, so it is NOT written. Choices: the game's full name list, see nhl27_commentary.py.
           NHL27Field('commentary_name', 'Kommentarname', 0x90, 2, maximum=16383),
           NHL27Field('position_group', 'Positionsgruppe', 0x1AC, maximum=4, group='Intern'),
           NHL27Field('fighting_tendency', 'Kampfneigung', 0x1C2, maximum=3,
                      choices={0:'Nie',1:'Selten',2:'Manchmal',3:'Oft'})]


def _height_label(inches):
    return f"{round(inches*2.54)} cm ({inches//12} ft {inches%12} in)"


# Body data (07.11.2026, structural match with 12 known players, correlation 0.992, no second copy in the
# record): +0x15E shoots 0 = left / 1 = right (12/12), +0x160 height = inches - 54, +0x1BA weight = lbs - 120.
# Game-confirmed by the user (probe H1, Nadeau left/191 cm/95 kg, 07.11.2026).
# Native range (4771 players): 65..84 in, 121..277 lbs. Choices stay inside a conservative range.
FIELDS += [NHL27Field('shoots', 'Schusshand', 0x15E, maximum=1, choices={0:'Links', 1:'Rechts'}),
           NHL27Field('height', 'Größe', 0x160, minimum=6, maximum=36,
                      choices={raw: _height_label(raw+54) for raw in range(6, 37)}),
           NHL27Field('weight', 'Gewicht', 0x1BA, minimum=10, maximum=180,
                      choices={raw: f'{round((raw+120)*0.45359237)} kg ({raw+120} lbs)' for raw in range(10, 181)})]
# Injury (27.11.2026, diagnostics/STATISTIK-2026-11-26.md): 79 injured players carry these, all others 0. The game's
# own healing (13/13 players) zeroes exactly these six fields. Healing per editor (probe V1, Joshua Roy) is
# game-confirmed by the user (27.11.2026: Roy healthy, NHL alive). Day stamps: 46401 = 16.01.2027 (Excel date - 2).
INJURY_FIELDS = [NHL27Field('injury_date', 'Verletzung: Datum (Spieltag)', 0xD2, 2, maximum=65535, group='Verletzung'),
                 NHL27Field('injury_return', 'Verletzung: Rückkehr (Spieltag)', 0xD4, 2, maximum=65535, group='Verletzung'),
                 NHL27Field('injury_days', 'Verletzung: Resttage', 0x162, maximum=255, group='Verletzung'),
                 # 0..4, meaning open (Draisaitl 2, LaCombe 1); the game's healing zeroes it as well.
                 NHL27Field('injury_extra', 'Verletzung: Zusatzwert (+0x163)', 0x163, maximum=255, group='Verletzung'),
                 NHL27Field('injury_duration', 'Verletzung: Dauer (Tage)', 0x166, maximum=255, group='Verletzung'),
                 NHL27Field('injury_severity', 'Verletzung: Schwere', 0x168, maximum=255, group='Verletzung'),
                 NHL27Field('injury_type', 'Verletzung: Art', 0x169, maximum=255, group='Verletzung')]
FIELDS += INJURY_FIELDS
# Player morale (06.12.2026): five bytes +0x18B..+0x18F, order = in-game Moral page. Mapped with the user's
# Moral screenshots (Reischeld, Nordin, Ouellet) against BeAGM1: all five bars match within the day-to-day drift.
# Native range 0..99 (4967 players; 0 = not initialised). The overall value usually sits 0..2 below the mean of
# the four categories and follows category changes with a lag (Ouellet: 45 with categories 84/1/79/88).
# Writing game-confirmed by the user 06.12.2026 (7 Quebec players set to 99: full bars in game, NHL alive).
MORALE_FIELDS = [NHL27Field('morale_overall', 'Gesamtmoral', 0x18B, maximum=99, group='Moral'),
                 NHL27Field('morale_team', 'Teamleistung', 0x18C, maximum=99, group='Moral'),
                 NHL27Field('morale_individual', 'Individuelle Leistungen', 0x18D, maximum=99, group='Moral'),
                 NHL27Field('morale_teammates', 'Mitspieler', 0x18E, maximum=99, group='Moral'),
                 NHL27Field('morale_management', 'Management', 0x18F, maximum=99, group='Moral')]
MORALE_CATEGORIES = [f.key for f in MORALE_FIELDS[1:]]
FIELDS += MORALE_FIELDS
# 3D head and appearance (23.12.2026, all fields equal to the game database in 4 saves with 4,156-4,519 players each;
# diagnostics/KOPF-ID-2026-12-23.md). Lists and rules: nhl27_heads. head_texture always equals head_id and follows it. hair_id
# 0xFFFF (-1) = own hair of a licensed head. The game reads the model by head_id only. Tab "Kopf": nhl27_head_ui.
HEAD_FIELDS = [NHL27Field(key, label, offset, size, maximum=256**size-1, choices=HEAD_CHOICES[key], group='Kopf')
               for key, label, offset, size in (
                   ('head_id', 'Kopf', 0x78, 4), ('head_texture', 'Kopf (Textur)', 0x7C, 4), ('skin_tone', 'Hautton', 0x1B3, 1),
                   ('hair_id', 'Frisur', 0xCE, 2), ('hair_color', 'Haarfarbe', 0x15D, 1), ('eye_color', 'Augenfarbe', 0x15B, 1),
                   ('brow_id', 'Augenbrauen', 0x15A, 1), ('brow_color', 'Brauenfarbe', 0x159, 1),
                   ('beard_type', 'Bartform', 0x1AB, 1), ('beard_color', 'Bartfarbe', 0x1A7, 1),
                   ('beard_start', 'Bartlänge zu Beginn', 0x1AA, 1), ('beard_max', 'Bartlänge höchstens', 0x1A9, 1),
                   ('beard_growth', 'Bartwuchs', 0x1A8, 1))]
FIELDS += HEAD_FIELDS
# X-Factors (24.12.2026): equal to the game database for all 348 players with X-Factors of a fresh franchise, for the others -1/0.
# Goalies have them 0x84 bytes earlier (NHL27Document.field_for). Rules: nhl27_xfactors, tab "X-Factor": nhl27_xfactor_ui.
FIELDS += [NHL27Field(key, f'X-Factor {place+1}', xfactors.OFFSETS[key], 4, minimum=-1, maximum=127, kind='signed',
                      choices={xfactors.EMPTY: 'Frei', **xfactors.NAMES}, group='X-Factor') for place, key in enumerate(xfactors.NUMBERS)]
FIELDS += [NHL27Field(key, f'X-Factor {place+1}: Stufe', xfactors.OFFSETS[key], 4, maximum=3, kind='signed',
                      choices={0: 'Keine', **xfactors.LEVEL_NAMES}, group='X-Factor') for place, key in enumerate(xfactors.LEVELS)]
FIELD_MAP = {f.key: f for f in FIELDS}

# Base values ("Grundwerte") of the active skater attributes. The game shows base + a small context bonus and
# rebuilds the shown value from the base, e.g. after a trade; writing only the shown value is lost then
# (Reischeld, 24.11.2026). Group 1: +0x1BE..+0x1C7 -> +0x1E9..+0x1F1 (+0x1C2 has no base, later entries one
# byte closer); group 2: +0x21A..+0x22B -> +0x4F. Structure over all 4.474 skaters: shown-base within +-15,
# ~90 % equal. Goalies use another base layout (not mapped). See diagnostics/ATTRIBUT-BASISWERTE-2026-11-24.md.
_GROUP1_BASE = {0x1BE: 0x1E9, 0x1BF: 0x1EA, 0x1C0: 0x1EB, 0x1C1: 0x1EC,
                0x1C3: 0x1ED, 0x1C4: 0x1EE, 0x1C5: 0x1EF, 0x1C7: 0x1F1}
SKATER_BASE_OFFSETS = {key: (_GROUP1_BASE[f.offset] if f.offset in _GROUP1_BASE else f.offset + 0x4F)
                       for key, f in FIELD_MAP.items()
                       if key.startswith('active_') and (f.offset in _GROUP1_BASE or 0x21A <= f.offset <= 0x22B)}
# Second development limit ("G2", klod 19.12.2026, eboot 0x3a1b4e0): at season end the game clamps
# active - bonus to [min(G1,G2), max(G1,G2)] before the growth curve, so moving only G1 lets the edit fall back.
# Group 1: G2 = G1 - 0x21 (+0x1C8..+0x1D0); group 2: G2 = active + 0x12 (+0x22C..+0x23D, eboot 0x3b3c110; bonus
# active + 0x3C is left alone). Both game-confirmed by patch ED6 (Reischeld all 60 kept over season end). Overall left
# out (ED5/ED6 did not move it). See diagnostics/ZWEITE-GRENZE-G2-2026-12-19.md.
SKATER_LIMIT2_OFFSETS = {key: (base - 0x21 if base in _GROUP1_BASE.values() else FIELD_MAP[key].offset + 0x12)
                         for key, base in SKATER_BASE_OFFSETS.items() if key != 'active_overall'}
# Goalies (klod, patch ED7c game-confirmed 19.12.2026: Upton all 69 kept over season end). Keyed by the ACTIVE offset,
# because goalies reuse the skater keys on other bytes (nhl27_ratings.GOALIE_FIELDS). Group 1 as skaters plus +0x1C6;
# group 2: +0x21A..+0x21E -> G1 +0x250.., +0x21F has no limits, +0x220..+0x227 -> G1 +0x255..; G2 = G1 - 0x27.
# The skater rule G1 = active + 0x4F must never be used for goalies (+0x269/+0x26A hold 0xFF there).
# Overall: G1 only (like skaters). Goalie poise is active +0x1C5 like skaters (+0x1CE is its G2; in all 479 goalies of the
# BeAGM1 fixture +0x1C5 = +0x1CE = +0x1EF). Editors before 19.12.2026 wrote poise only to +0x1CE (= only the limit).
GOALIE_LIMITS = {**{a: (g1, None if a == 0x1C3 else g1 - 0x21) for a, g1 in {**_GROUP1_BASE, 0x1C6: 0x1F0}.items()},
                 **{0x21A + i: (0x250 + i, 0x229 + i) for i in range(5)},
                 **{0x220 + i: (0x255 + i, 0x22E + i) for i in range(8)}}
FORM_FIELDS = [f for f in FIELDS if f.group not in ('Porträt','Intern','Verletzung','Moral','Kopf','X-Factor') and f.key not in ('birth_day', 'birth_month')]
BIRTH_DAY_OFFSET = 0x132
BIRTH_MONTH_OFFSET = 0x133

# All positions use levels 1..10; 10 is Franchise, 9 is Elite.
# The save's inverted enum is 0..9: display_level = 10 - stored_enum.

# Shown overall ("Gesamt" in the game's player screens): a second copy of the overall at +0x212. Equal to +0x1C3 in
# 4963 of 4967 players (BeAGM0 17.12.2026); the in-game editor writes it (Reischeld 85 -> 99) and leaves +0x1C3/base.
# The four exceptions were edited by older editor versions that changed only +0x1C3. Mirrored on export when the
# overall is edited. NOT game-confirmed (probe O1). See diagnostics/INGAME-EDITOR-DIFF-2026-12-17.md.
SHOWN_OVERALL_OFFSET = 0x212
