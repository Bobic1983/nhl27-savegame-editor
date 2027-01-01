"""Player statistics and injuries for NHL 27 franchise saves (27.11.2026).

Field mapping checked column by column against in-game screens (Reischeld, Draisaitl, Upton, Bosch),
see diagnostics/STATISTIK-2026-11-26.md. Season lines (frame 0) are editable since 27.11.2026 (user request;
NOT game-confirmed): edits are staged in doc.pending under 'stat.<G|S><index>.<field>' and written by
apply_stat_changes() during export. Career stays display-only; only the record's career games/goals follow
NHL regular-season edits by the same delta. Healing injuries goes through NHL27Document.stage() with the
INJURY_FIELDS (game-confirmed, probe V1). Assigning injuries (30.12.2026, user request, goalies first) is NOT game-confirmed yet.
"""
import struct
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache

STATS_FRAME = 0
SKATER_SIZE, GOALIE_SIZE = 52, 48
# 4 = playoffs (14.12.2026: BeAGM0 after playoff game 1, six players column by column against in-game screens).
# 4..7 = playoff rounds 1..4 (23.12.2026, user saves with finished playoffs: NHL goalies 32/16/8/4 lines per type, i.e.
# half of the teams drop out per round). One line per player, team and round; before this the whole block was rejected.
GAME_TYPES = {0: 'Saison', 4: 'Playoffs Runde 1', 5: 'Playoffs Runde 2', 6: 'Playoffs Runde 3',
              7: 'Playoffs Finale', 9: 'Vorbereitung'}
PLAYOFFS = 4        # first round
PLAYOFF_TYPES = (4, 5, 6, 7)
LEAGUES = {0: 'NHL', 1: 'AHL'}
# Tournaments before the draft of a Be a Pro career (01.01.2027, six saves): all teams of league 6 consist of one nation, the four of
# league 2 are Kelowna, Edmonton, Kitchener and Chicoutimi, as in the news of the save about the Memorial Cup.
# Franchises use these numbers for simulated leagues, so the names count for Be a Pro only.
TOURNAMENTS = {2: 'Memorial Cup', 6: 'U20-WM'}
TOURNAMENT_ROUNDS = {(2, 7): 'Turnier', (6, 6): 'Halbfinale', (6, 7): 'Finalspiel'}
# 46401 = 16.01.2027 in the save (in-game injury report); i.e. Excel serial - 2.
DAY_ZERO = date(2027, 1, 16) - timedelta(days=46401)
# Injuries of the game (30.12.2026): 1-29 skaters, 30-44 goalies, in 402 injuries of five saves never mixed.
# type: (part of the body, names light/medium/severe, medium and severe from this many days, severity 2, 3 and 4 from this many days)
# Order: list INJ_SKATER_... / INJ_GOALIE_... in the eboot. Names: loc/ger_de.db. Days: tables 109 and 111 of enhancedkernel.brk,
# rows 6 and 1. The game picks the name by the whole length of the injury, not by the severity or the days left (read in game: 7 of 7).
_INJURIES = {
    1: ('Bauch', ('Bauchverletzung', 'Bauchmuskelzerrung', 'Leistenbruch'), (8, 22), (8, 15, 22)),
    2: ('Rippen', ('Rippenverletzung', 'Rippenprellung', 'Rippenbruch'), (15, 31), (8, 15, 42)),
    3: ('Rücken', ('Rückenverletzung', 'Rückenkrämpfe', 'Bandscheibenvorfall'), (7, 31), (8, 15, 90)),
    4: ('Schulter links', ('Schulterverletzung', 'Schulterschmerzen', 'Schultereckgelenksprengung'), (8, 21), (8, 15, 42)),
    5: ('Schulter rechts', ('Schulterverletzung', 'Schulterschmerzen', 'Schultereckgelenksprengung'), (8, 21), (8, 15, 42)),
    6: ('Nacken', ('Nackenverletzung', 'Nackenzerrung', 'Schlüsselbeinbruch'), (8, 22), (8, 15, 31)),
    7: ('Gehirnerschütterung', ('Oberkörperverletzung', 'Oberkörperverletzung', 'Oberkörperverletzung'), (14, 41), (7, 25, 50)),
    8: ('Nase', ('Nasenbruch', 'Nasenbruch', 'Nasenbruch'), (8, 25), (8, 15, 22)),
    9: ('Kiefer', ('Kieferbruch', 'Kieferbruch', 'Kieferbruch'), (6, 28), (8, 15, 22)),
    10: ('Grippe', ('Grippe', 'Grippe', 'Grippe'), (6, 21), (3, 5, 9)),
    11: ('Fuß links', ('Fußverletzung', 'Fußschmerzen', 'Fußbruch'), (8, 22), (8, 15, 30)),
    12: ('Fuß rechts', ('Fußverletzung', 'Fußschmerzen', 'Gebrochener rechter Fuß'), (8, 22), (8, 15, 30)),
    13: ('Knöchel links', ('Knöchelverletzung', 'Knöchelverstauchung', 'Knöchelbruch'), (6, 22), (8, 15, 42)),
    14: ('Knöchel rechts', ('Knöchelverletzung', 'Knöchelverstauchung', 'Knöchelbruch'), (6, 22), (8, 15, 42)),
    15: ('Knie links', ('Knieverletzung', 'Knieschmerzen', 'Innenbandzerrung'), (8, 15), (8, 28, 42)),
    16: ('Knie rechts', ('Knieverletzung', 'Knieschmerzen', 'Innenbandzerrung'), (8, 15), (8, 28, 42)),
    17: ('Bein links', ('Beinverletzung', 'Muskelfaserriss', 'Beinbruch'), (7, 14), (8, 11, 70)),
    18: ('Bein rechts', ('Beinverletzung', 'Muskelfaserriss', 'Beinbruch'), (7, 14), (8, 11, 70)),
    19: ('Leiste', ('Leistenverletzung', 'Leistenzerrung', 'Leistenzerrung'), (8, 18), (8, 15, 22)),
    20: ('Hüfte links', ('Hüftverletzung', 'Hüftschmerzen', 'Hüftgelenkprellung'), (7, 17), (8, 15, 22)),
    21: ('Hüfte rechts', ('Hüftverletzung', 'Hüftschmerzen', 'Hüftgelenkprellung'), (7, 17), (8, 15, 22)),
    22: ('Arm links', ('Armverletzung', 'Armprellung', 'Armverletzung'), (8, 31), (8, 15, 60)),
    23: ('Arm rechts', ('Armverletzung', 'Armprellung', 'Armverletzung'), (8, 31), (8, 15, 60)),
    24: ('Handgelenk links', ('Handgelenksverletzung', 'Handgelenksverstauchung', 'Handgelenksbruch'), (8, 31), (8, 15, 60)),
    25: ('Handgelenk rechts', ('Handgelenksverletzung', 'Handgelenksverstauchung', 'Handgelenksbruch'), (8, 31), (8, 15, 60)),
    26: ('Ellbogen links', ('Ellbogenverletzung', 'Ellbogenfraktur links', 'Ellbogen-OP'), (15, 31), (8, 25, 60)),
    27: ('Ellbogen rechts', ('Ellbogenverletzung', 'Ellbogenfraktur', 'Ellbogen-OP'), (15, 31), (8, 25, 60)),
    28: ('Hand links', ('Handverletzung', 'Handprellung', 'Handbruch'), (8, 22), (8, 15, 30)),
    29: ('Hand rechts', ('Handverletzung', 'Handprellung', 'Handbruch'), (8, 22), (8, 15, 30)),
    30: ('Leiste', ('Leistenverletzung', 'Leistenzerrung', 'Leistenzerrung'), (8, 35), (5, 14, 28)),
    31: ('Hüfte', ('Hüftverletzung', 'Geprellte Hüfte', 'Hüftgelenkprellung'), (8, 37), (5, 14, 28)),
    32: ('Schlüsselbein', ('Armverletzung', 'Schlüsselbeinbruch', 'Gebrochenes Schlüsselbein'), (8, 35), (6, 14, 28)),
    33: ('Rücken', ('Rückenverletzung', 'Rückenkrämpfe', 'Bandscheibenvorfall'), (8, 35), (6, 14, 28)),
    34: ('Gehirnerschütterung', ('Oberkörperverletzung', 'Oberkörperverletzung', 'Oberkörperverletzung'), (8, 30), (4, 14, 28)),
    35: ('Schulter', ('Schulterverletzung', 'Geprellte Schulter', 'Schultereckgelenksprengung'), (8, 35), (6, 14, 28)),
    36: ('Knie', ('Knieverletzung', 'Geschwollenes Knie', 'Innenbandzerrung'), (8, 35), (5, 14, 28)),
    37: ('Knöchel', ('Knöchelverletzung', 'Knöchelverstauchung', 'Gebrochener Knöchel'), (8, 35), (4, 14, 28)),
    38: ('Zeh', ('Zehenverletzung', 'Gebrochener Zeh', 'Gebrochener Zeh'), (8, 32), (4, 14, 28)),
    39: ('Fuß', ('Fußverletzung', 'Geprellter Fuß', 'Gebrochener Fuß'), (8, 33), (6, 14, 28)),
    40: ('Oberschenkel', ('Kniesehnenverletzung', 'Muskelfaserriss', 'Oberschenkelverletzung'), (8, 35), (5, 14, 28)),
    41: ('Finger', ('Fingerverletzung', 'Verstauchter Finger', 'Fingerbruch'), (8, 31), (5, 14, 28)),
    42: ('Handgelenk', ('Handgelenksverletzung', 'Verstauchtes Handgelenk', 'Handgelenksbruch'), (8, 35), (4, 14, 28)),
    43: ('Daumen', ('Daumenverletzung', 'Verstauchter Daumen', 'Gebrochener Daumen'), (8, 30), (5, 14, 28)),
    44: ('Hand', ('Handverletzung', 'Handprellung', 'Handbruch'), (8, 34), (5, 14, 28)),
}
SKATER_INJURIES = {kind: row[0] for kind, row in _INJURIES.items() if kind < 30}
GOALIE_INJURIES = {kind: row[0] for kind, row in _INJURIES.items() if kind >= 30}
INJURY_TYPES = {**SKATER_INJURIES, **GOALIE_INJURIES}
SEVERITY = {1: 'leicht', 2: 'spielt verletzt', 3: 'fällt aus', 4: 'schwer'}

SKATER_COLUMNS = [('gp', 'SP'), ('goals', 'T'), ('assists', 'A'), ('points', 'P'), ('plus_minus', '+/-'),
                  ('pim', 'STM'), ('shots', 'S'), ('shot_pct', 'S %'), ('gwg', 'SGT'), ('ppg', 'PPT'),
                  ('ppp', 'PPP'), ('shg', 'TU'), ('shp', 'UZP'), ('toi_avg', 'ZAE/S'), ('fo_won', 'BUG'),
                  ('fo_taken', 'BU'), ('hits', 'Checks'), ('blocks', 'BKS'), ('giveaways', 'PV'),
                  ('takeaways', 'PE'), ('fights', 'Kämpfe')]
GOALIE_COLUMNS = [('gp', 'SP'), ('wins', 'S'), ('losses', 'N'), ('otl', 'OTN'), ('shutouts', 'SO'),
                  ('save_pct', 'FQ'), ('gaa', 'GTS'), ('saves', 'P'), ('shots_against', 'GGS'),
                  ('goals_against', 'GT'), ('minutes', 'MIN'), ('assists', 'A')]
# English column abbreviations (08.12.2026). By key, because German 'S'/'P' mean different things for skaters and goalies.
COLUMN_EN = {'gp': 'GP', 'goals': 'G', 'points': 'P', 'pim': 'PIM', 'shots': 'S', 'shot_pct': 'S%', 'gwg': 'GWG',
             'ppg': 'PPG', 'shg': 'SHG', 'shp': 'SHP', 'toi_avg': 'TOI/GP', 'fo_won': 'FOW', 'fo_taken': 'FO',
             'hits': 'HITS', 'blocks': 'BLK', 'giveaways': 'GVA', 'takeaways': 'TKA', 'fights': 'FIGHTS',
             'wins': 'W', 'losses': 'L', 'otl': 'OTL', 'save_pct': 'SV%', 'gaa': 'GAA', 'saves': 'SV',
             'shots_against': 'SA', 'goals_against': 'GA'}


def date_to_day(when):
    return (when-DAY_ZERO).days


def day_to_date(day):
    return DAY_ZERO + timedelta(days=day) if day else None


def _u16(data, at):
    return struct.unpack_from('<H', data, at)[0]


@dataclass
class StatLine:
    player: int
    team: int
    year: int
    game_type: int
    league: int
    goalie: bool
    values: dict = field(default_factory=dict)
    index: int = 0      # position within its section (goalies / skaters)
    at: int = 0         # byte offset of the entry in the decoded stats frame

    @property
    def size(self):
        return GOALIE_SIZE if self.goalie else SKATER_SIZE


def _skater(e):
    v = dict(toi=struct.unpack_from('<I', e, 8)[0], assists=_u16(e, 12), blocks=_u16(e, 14), fo_taken=_u16(e, 16),
             fo_won=_u16(e, 18), giveaways=_u16(e, 20), goals=_u16(e, 22), hits=_u16(e, 24), pim=_u16(e, 26),
             plus_minus=struct.unpack_from('<h', e, 28)[0], points=_u16(e, 30), shots=_u16(e, 36),
             takeaways=_u16(e, 38), fights=e[40], gp=e[41], gwg=e[43], ppa=e[45], ppg=e[46], sha=e[47], shg=e[48])
    return v


def _goalie(e):
    # Games are stored twice: +14 u16 and +39 u8. NHL/AHL/preseason: equal in 293/293 lines. Simulated leagues
    # (2/3/4/255): +14 is always 0 and only +39 carries the games (27.11.2026) -> +39 is the games column.
    return dict(toi=struct.unpack_from('<I', e, 8)[0], assists=_u16(e, 12), gp=e[39], gp_detail=_u16(e, 14),
                goals_against=_u16(e, 18), otl=_u16(e, 30), shots_against=_u16(e, 36), losses=e[42], shutouts=e[43])


def _goalie_playoff(e):
    # Playoff goalie lines are laid out differently (14.12.2026, 9 goalies against in-game screens after playoff
    # game 2): GGS +34, GT +41 u8, OTN +18, N +43, SO +44; minutes and games as in the season. Assists not located
    # (all 0 on the screens) -> shown as unknown. Wins = SP - N - OTN holds 9/9. Display only, editing locked.
    return dict(toi=struct.unpack_from('<I', e, 8)[0], assists=None, gp=e[39], gp_detail=_u16(e, 14),
                goals_against=e[41], otl=_u16(e, 18), shots_against=_u16(e, 34), losses=e[43], shutouts=e[44])


def locked_reason(line):
    """Why a stat line cannot be edited, or None."""
    if line.goalie and line.game_type in PLAYOFF_TYPES:
        return 'Torhüter-Playoffzeilen: nur Anzeige (Zuordnung belegt, Bearbeiten noch nicht im Spiel geprüft).'
    return None


# ---------------------------------------------------------------- editing (27.11.2026, user request)
# Only stored, mapped columns are writable; points (P = T + A, 3976/3976 lines) and goalie games
# (SP = S + N + OTN) follow automatically. Unmapped bytes of a line stay untouched.
SKATER_EDIT = {'gp': (41, 'B'), 'goals': (22, 'H'), 'assists': (12, 'H'), 'plus_minus': (28, 'h'), 'pim': (26, 'H'),
               'shots': (36, 'H'), 'gwg': (43, 'B'), 'ppg': (46, 'B'), 'ppa': (45, 'B'), 'shg': (48, 'B'),
               'sha': (47, 'B'), 'toi': (8, 'I'), 'fo_won': (18, 'H'), 'fo_taken': (16, 'H'), 'hits': (24, 'H'),
               'blocks': (14, 'H'), 'giveaways': (20, 'H'), 'takeaways': (38, 'H'), 'fights': (40, 'B'),
               'points': (30, 'H')}
GOALIE_EDIT = {'gp': (39, 'B'), 'gp_detail': (14, 'H'), 'losses': (42, 'B'), 'otl': (30, 'H'), 'shutouts': (43, 'B'),
               'goals_against': (18, 'H'), 'shots_against': (36, 'H'), 'toi': (8, 'I'), 'assists': (12, 'H')}
DERIVED_STORED = {'points', 'gp', 'gp_detail'}   # skater points, goalie games: never typed directly
LIMITS = {'B': (0, 255), 'H': (0, 65535), 'h': (-32768, 32767), 'I': (0, 4_294_967_295)}
# Skater bytes +42/+44/+49 (unmapped) never exceed the games in 3976/3976 lines.
SKATER_GAME_BOUND = (42, 44, 49)
# Editable columns as shown in the stats dialog: (key, title). Goalie wins are typed; games follow.
SKATER_INPUTS = [('gp', 'Spiele (SP)'), ('goals', 'Tore (T)'), ('assists', 'Assists (A)'), ('plus_minus', '+/-'),
                 ('pim', 'Strafminuten (STM)'), ('shots', 'Schüsse (S)'), ('gwg', 'Siegtore (SGT)'),
                 ('ppg', 'Überzahltore (PPT)'), ('ppa', 'Überzahl-Assists'), ('shg', 'Unterzahltore (TU)'),
                 ('sha', 'Unterzahl-Assists'), ('toi_avg', 'Ø Eiszeit (mm:ss)'), ('fo_won', 'Bullys gewonnen (BUG)'),
                 ('fo_taken', 'Bullys (BU)'), ('hits', 'Checks'), ('blocks', 'Geblockte Schüsse (BKS)'),
                 ('giveaways', 'Puckverluste (PV)'), ('takeaways', 'Puckeroberungen (PE)'), ('fights', 'Kämpfe')]
# Goalie games/wins/losses/OTL locked (probe S1, user screen 27.11.: SP 24 -> 27 shown, but S stays 10 -> the game
# does not derive wins from this line; source of the wins open, probe S2).
GOALIE_INPUTS = [('shutouts', 'Shutouts (SO)'), ('shots_against', 'Schüsse gegen (GGS)'),
                 ('goals_against', 'Gegentore (GT)'), ('minutes', 'Minuten (MIN)'), ('assists', 'Assists (A)')]
GOALIE_LOCKED = [('gp', 'Spiele (SP)'), ('wins', 'Siege (S)'), ('losses', 'Niederlagen (N)'), ('otl', 'OT-Niederlagen (OTN)')]
LABELS = {**dict(SKATER_INPUTS), **dict(GOALIE_INPUTS), **dict(GOALIE_LOCKED), 'toi': 'Eiszeit gesamt (Sek.)', 'points': 'Punkte (P, automatisch)',
          'gp_detail': 'Spiele, zweites Feld (automatisch)'}
CAREER_GAMES, CAREER_GOALS = 0x108, 0x10A    # record: NHL regular-season career (stock + franchise seasons)


def parse_time(text):
    """'24:06' -> 1446 seconds."""
    minutes, sep, seconds = str(text).strip().partition(':')
    if not sep or not minutes.isdigit() or not seconds.isdigit() or len(seconds) != 2 or int(seconds) > 59:
        raise ValueError('Ø Eiszeit als mm:ss eingeben, z. B. 18:30.')
    return int(minutes)*60 + int(seconds)


def stored_from_inputs(line, inputs):
    """Convert the dialog values (SKATER_INPUTS/GOALIE_INPUTS keys) of one line into stored fields.
    Unchanged inputs keep the exact stored value (no rounding of the ice time)."""
    old = line.values
    shown = derive(old, line.goalie)
    new = dict(old)
    allowed = {k for k, _ in (GOALIE_INPUTS if line.goalie else SKATER_INPUTS)}
    for key, value in inputs.items():
        if key not in allowed:
            raise ValueError(f'{LABELS.get(key, key)}: bei {"Torhütern" if line.goalie else "Feldspielern"} nicht editierbar.')
        if key in ('toi_avg', 'minutes'):
            continue
        if not isinstance(value, int):
            raise ValueError(f'{LABELS[key]}: ganze Zahl eingeben.')
        new[key] = value
    if line.goalie:
        if 'minutes' in inputs and inputs['minutes'] != shown['minutes']:
            new['toi'] = inputs['minutes']*60
    else:
        new['points'] = new['goals'] + new['assists']
        avg = inputs.get('toi_avg')
        seconds = parse_time(avg) if isinstance(avg, str) else avg
        old_avg = int(old['toi'] / old['gp']) if old['gp'] else 0
        if seconds is not None and (seconds != old_avg or new['gp'] != old['gp']):
            new['toi'] = seconds * new['gp']
    return {k: v for k, v in new.items() if v != old.get(k)}


def check_line(line, raw, values):
    """Validate the full stored values of one line (rules hold in every line of the reference save)."""
    layout = GOALIE_EDIT if line.goalie else SKATER_EDIT
    for key, (_, fmt) in layout.items():
        low, high = LIMITS[fmt]
        if not low <= values[key] <= high:
            raise ValueError(f'{LABELS.get(key, key)}: Wert {values[key]} außerhalb {low} … {high}.')
    v = values
    if line.goalie:
        if v['gp'] > 255:
            raise ValueError('Torhüter: höchstens 255 Spiele (Siege + Niederlagen + OT-Niederlagen).')
        if v['goals_against'] > v['shots_against']:
            raise ValueError('Gegentore können nicht höher sein als die Schüsse gegen.')
        if v['shutouts'] > v['gp'] - v['losses'] - v['otl']:
            raise ValueError('Shutouts können nicht mehr sein als Spiele ohne Niederlage.')
        if not v['gp'] and any(v[k] for k in ('toi', 'goals_against', 'shots_against', 'assists')):
            raise ValueError('Ohne Spiele müssen alle Werte 0 sein.')
    else:
        if v['gp'] == 0:
            raise ValueError('Eine Statistikzeile hat immer mindestens 1 Spiel.')
        if v['ppg'] + v['shg'] > v['goals'] or v['gwg'] > v['goals']:
            raise ValueError('Überzahl-, Unterzahl- und Siegtore können nicht mehr sein als die Tore.')
        if v['goals'] > v['shots']:
            raise ValueError('Tore können nicht mehr sein als Schüsse.')
        if v['fo_won'] > v['fo_taken']:
            raise ValueError('Gewonnene Bullys können nicht mehr sein als Bullys.')
        bound = max(raw[o] for o in SKATER_GAME_BOUND)
        if v['gp'] < bound:
            raise ValueError(f'Mindestens {bound} Spiele (gespeicherte Spielzähler dieser Zeile).')


def encode_line(line, raw, values):
    out = bytearray(raw)
    for key, (at, fmt) in (GOALIE_EDIT if line.goalie else SKATER_EDIT).items():
        struct.pack_into('<'+fmt, out, at, values[key])
    return bytes(out)


def stat_key(line, field):
    return f"stat.{'G' if line.goalie else 'S'}{line.index}.{field}"


def parse_stat_key(key):
    """'stat.S12.goals' -> (False, 12, 'goals'); None for other keys."""
    if not isinstance(key, str) or not key.startswith('stat.'):
        return None
    _, line, field = key.split('.', 2)
    return line[0] == 'G', int(line[1:]), field


def stat_table(doc):
    """(lines, error) of the loaded document, cached on the document."""
    cached = getattr(doc, '_stat_table', None)
    if cached is None:
        try:
            cached = (parse_stat_lines(doc.inner[STATS_FRAME].decoded, stats_start(doc)), None)
        except (ValueError, struct.error, IndexError) as exc:
            cached = ([], str(exc))
        doc._stat_table = cached
    return cached


def find_line(doc, goalie, index):
    for line in stat_table(doc)[0]:
        if line.goalie == goalie and line.index == index:
            return line
    raise ValueError('Statistikzeile nicht gefunden.')


def player_offset(doc, line):
    index = getattr(doc, '_stat_player_index', None)
    if index is None:
        index = doc._stat_player_index = {struct.unpack_from('<H', doc.stream, o+0x8C)[0]: o for o in doc.players}
    if line.player not in index:
        raise ValueError('Kein Spielerdatensatz zu dieser Statistikzeile.')
    return index[line.player]


def pending_values(doc, line):
    """Stored values of one line including staged edits."""
    offset = player_offset(doc, line)
    values = dict(line.values)
    for (o, key), value in doc.pending.items():
        parsed = o == offset and parse_stat_key(key)
        if parsed and parsed[:2] == (line.goalie, line.index):
            values[parsed[2]] = value
    return values


def stage_line(doc, line, inputs):
    """Stage dialog inputs for one stat line in doc.pending (keys 'stat.<G|S><index>.<field>')."""
    if locked_reason(line):
        raise ValueError(locked_reason(line))
    offset = player_offset(doc, line)
    changed = stored_from_inputs(line, inputs)
    values = {**line.values, **changed}
    raw = doc.inner[STATS_FRAME].decoded[line.at:line.at+line.size]
    check_line(line, raw, values)
    pending = {k: v for k, v in doc.pending.items() if not (k[0] == offset and (parse_stat_key(k[1]) or (None, None))[:2] == (line.goalie, line.index))}
    for field, value in changed.items():
        pending[offset, stat_key(line, field)] = value
    doc._set_pending(pending)
    return changed


def line_inputs(doc, line):
    """Complete current input set of one line (staged edits included), as stage_line() expects it."""
    shown = derive(pending_values(doc, line), line.goalie)
    return {key: format_value(key, shown[key]) if key == 'toi_avg' else shown[key]
            for key, _ in (GOALIE_INPUTS if line.goalie else SKATER_INPUTS) if shown[key] is not None}


def reset_inputs(doc, line, fields):
    """Give some stored fields of a staged line their original value back, the other edits of the line stay.
    Raises ValueError when the rest would no longer fit together (e.g. goals above shots)."""
    inputs, original = line_inputs(doc, line), derive(line.values, line.goalie)
    for field in fields:
        key = {'toi': 'minutes' if line.goalie else 'toi_avg'}.get(field, field)
        if key in inputs:          # the automatic fields (points, second games field) follow by themselves
            inputs[key] = format_value(key, original[key]) if key == 'toi_avg' else original[key]
    return stage_line(doc, line, inputs)


def staged_lines(doc):
    """{(goalie, index): {field: value}} of all staged stat edits."""
    result = {}
    for (offset, key), value in doc.pending.items():
        parsed = offset >= 0 and parse_stat_key(key)
        if parsed:
            result.setdefault(parsed[:2], {})[parsed[2]] = value
    return result


def career_shifts(doc):
    """Career fields in the player record follow NHL regular-season edits by the same delta:
    +0x108 games (skaters and goalies), +0x10A goals (skaters). [(offset, field offset, before, after)]"""
    totals = {}
    for (goalie, index), changed in staged_lines(doc).items():
        line = find_line(doc, goalie, index)
        if line.game_type != 0 or line.league != 0:
            continue
        offset = player_offset(doc, line)
        for key, at in (('gp', CAREER_GAMES), ('goals', CAREER_GOALS)):
            if key in changed:
                totals[offset, at] = totals.get((offset, at), 0) + changed[key] - line.values[key]
    result = []
    for (offset, at), delta in sorted(totals.items()):
        before = struct.unpack_from('<H', doc.stream, offset+at)[0]
        after = before + delta
        if not 0 <= after <= 65535:
            raise ValueError(f'{doc.players[offset].full_name}: Karrierewert außerhalb des gespeicherten Bereichs.')
        if delta:
            result.append((offset, at, before, after))
    return result


def apply_stat_changes(doc, streams):
    staged = staged_lines(doc)
    if not staged:
        return
    lines, error = stat_table(doc)
    if error:
        raise ValueError('Statistikbereich nicht lesbar: ' + error)
    frame = streams.setdefault(STATS_FRAME, bytearray(doc.inner[STATS_FRAME].decoded))
    for (goalie, index), changed in staged.items():
        line = find_line(doc, goalie, index)
        if locked_reason(line):
            raise ValueError(locked_reason(line))
        raw = bytes(frame[line.at:line.at+line.size])
        values = {**line.values, **changed}
        check_line(line, raw, values)
        frame[line.at:line.at+line.size] = encode_line(line, raw, values)
    shifts = career_shifts(doc)
    if shifts:
        player = streams.setdefault(doc.player_frame, bytearray(doc.stream))
        for offset, at, _, after in shifts:
            struct.pack_into('<H', player, offset+at, after)


def derive(values, goalie):
    """Add the columns the game computes (wins, saves, percentages, averages)."""
    v = dict(values)
    gp = v.get('gp', 0)
    if goalie:
        v['wins'] = max(0, gp - v['losses'] - v['otl'])
        v['saves'] = v['shots_against'] - v['goals_against']
        v['minutes'] = v['toi'] // 60
        v['save_pct'] = v['saves'] / v['shots_against'] if v['shots_against'] else None
        v['gaa'] = v['goals_against'] * 3600 / v['toi'] if v['toi'] else None
    else:
        v['ppp'] = v['ppg'] + v['ppa']
        v['shp'] = v['shg'] + v['sha']
        v['shot_pct'] = v['goals'] / v['shots'] if v['shots'] else None
        v['toi_avg'] = v['toi'] / gp if gp else None
    return v


def stats_start(doc):
    """First section in frame 0. Blocks with their length in front follow each other there: the statistics are the first block of a
    franchise and the second one of a Be a Pro career (01.01.2027, the first one holds the numbers of the career)."""
    return 8 + struct.unpack_from('<I', doc.inner[STATS_FRAME].decoded)[0] if getattr(doc, 'be_a_pro', False) else 4


def parse_stat_lines(decoded, start=4):
    """Frame 0: 4-byte prefix (length of the block), then four sections: goalie playoffs, goalie season, skater playoffs, skater season.
    Each section: u32 count, 4 bytes, then count entries (48 resp. 52 bytes). Before the playoffs both playoff
    sections are empty (8 zero bytes). A team part follows (not mapped). Raises on a broken layout.
    index numbers the lines of one kind (goalies / skaters) across both of its sections."""
    lines, at = [], start
    for goalie, size in ((True, GOALIE_SIZE), (False, SKATER_SIZE)):
        index = 0
        for playoffs in (True, False):
            if at + 8 > len(decoded):
                raise ValueError('Statistikbereich unbekannt aufgebaut.')
            count = struct.unpack_from('<I', decoded, at)[0]
            at += 8
            if at + count*size > len(decoded):
                raise ValueError('Statistikbereich unbekannt aufgebaut.')
            for _ in range(count):
                e = decoded[at:at+size]
                pid, team, year = struct.unpack_from('<HHH', e)
                if not 1900 < year < 2200 or (e[6] in PLAYOFF_TYPES) != playoffs:
                    raise ValueError('Statistikbereich unbekannt aufgebaut.')
                decode = (_goalie_playoff if playoffs else _goalie) if goalie else _skater
                lines.append(StatLine(pid, team, year, e[6], e[7], goalie, decode(e), index, at))
                index += 1
                at += size
    return lines


def season_label(year):
    return f'{year}/{year+1}'


def is_tournament(doc, line):
    return getattr(doc, 'be_a_pro', False) and line.league in TOURNAMENTS


def type_name(doc, line):
    """Kind of game of a line: season, preseason, playoff round or round of a tournament."""
    return ((TOURNAMENT_ROUNDS.get((line.league, line.game_type)) if is_tournament(doc, line) else None)
            or GAME_TYPES.get(line.game_type, f'Typ {line.game_type}'))


def league_name(doc, league):
    if getattr(doc, 'be_a_pro', False) and league in TOURNAMENTS:
        return TOURNAMENTS[league]
    return LEAGUES.get(league, f'Liga {league}')


def line_name(doc, line):
    return f'Statistik {season_label(line.year)} {type_name(doc, line)} {league_name(doc, line.league)}'


def format_value(key, value):
    if value is None:
        return '—'
    if key in ('shot_pct',):
        return f'{value*100:.1f} %'.replace('.', ',')
    if key == 'save_pct':
        return f'{value:.3f}'.replace('.', ',')
    if key == 'gaa':
        return f'{value:.2f}'.replace('.', ',')
    if key == 'toi_avg':
        seconds = int(value)  # the game truncates (Reischeld 65.102 s / 45 = 24:06)
        return f'{seconds//60}:{seconds%60:02d}'
    return str(value)


def add_up(lines, goalie):
    total = {}
    for line in lines:
        for key, value in line.items():
            if isinstance(value, int):
                total[key] = total.get(key, 0) + value
    return derive(total, goalie) if total else None


def merge_rounds(lines):
    """Playoff lines of one player added up per season, league and team (the game stores one line per round).
    [(year, league, team, derived values)]; a value unknown in one round stays unknown."""
    merged = {}
    for line in lines:
        total = merged.setdefault((line.year, line.league, line.team, line.goalie), {})
        for key, value in line.values.items():
            old = total.get(key, 0)
            total[key] = None if value is None or old is None else old + value
    return [(year, league, team, derive(total, goalie)) for (year, league, team, goalie), total in merged.items()]


class PlayerStats:
    """Season lines of one document, indexed by player index (+0x8C)."""

    def __init__(self, doc):
        self.doc = doc
        self.index = {}
        for offset in doc.players:
            self.index[struct.unpack_from('<H', doc.stream, offset+0x8C)[0]] = offset
        lines, self.error = stat_table(doc)
        self.by_player = {}
        for line in lines:
            self.by_player.setdefault(line.player, []).append(line)

    def player_index(self, offset):
        return struct.unpack_from('<H', self.doc.stream, offset+0x8C)[0]

    def lines(self, offset):
        return self.by_player.get(self.player_index(offset), [])


# ---------------------------------------------------------------- stock career (before the franchise)

STOCK_TABLES = {('season', False): 'tsSy', ('season', True): 'USfF', ('playoff', False): 'OAqO', ('playoff', True): 'nCDp'}


@lru_cache(maxsize=1)
def _stock_rows():
    import nhl27_schema as S
    from nhl_db_schema import tables
    if not S.STOCK_DB_PATH.is_file():
        return {}
    db = tables(S.STOCK_DB_PATH.read_bytes(), set(STOCK_TABLES.values()))
    result = {}
    for kind, code in STOCK_TABLES.items():
        t = db.get(code)
        if t is None:
            continue
        for i in t.active_indices() if hasattr(t, 'active_indices') else range(t.row_count):
            r = S.row_dict(t, i)
            result.setdefault((*kind, r['game_id']), []).append(r)
    return result


def _stock_values(r, goalie):
    if goalie:
        v = dict(gp=r.get('gamesplayed', 0), losses=r.get('losses', 0), otl=r.get('overtimelosses', r.get('otlosses', 0)),
                 shutouts=r.get('shutouts', 0), goals_against=r.get('goalsagainst', 0), shots_against=r.get('shotsagainst', 0),
                 toi=r.get('timeinnetseconds', 0), assists=r.get('assists', 0))
        v = derive(v, True)
        if 'wins' in r:
            v['wins'] = r['wins']
        return v
    v = dict(gp=r.get('gamesplayed', 0), goals=r.get('goals', 0), assists=r.get('assists', 0),
             plus_minus=r.get('plusminus', 0), pim=r.get('penaltyminutes', 0), shots=r.get('shots', 0),
             gwg=r.get('gamewinninggoals', 0), ppg=r.get('powerplaygoals', 0), ppa=r.get('powerplayassists', 0),
             shg=r.get('shorthandedgoals', 0), sha=r.get('shorthandedassists', 0), toi=r.get('timeoniceseconds', 0),
             fo_won=r.get('faceoffswon', 0), fo_taken=r.get('faceoffs', r.get('faceoffstaken', 0)),
             hits=r.get('hits', 0), blocks=r.get('blockedshots', 0), giveaways=r.get('giveaways', 0),
             takeaways=r.get('takeaways', 0), fights=r.get('fights', 0))
    v['points'] = v['goals'] + v['assists']
    return derive(v, False)


def stock_career(game_id, kind, goalie):
    """Rows of the shipped career before the franchise: list of (season label, league, team, values)."""
    rows = _stock_rows().get((kind, goalie, game_id), []) if game_id >= 0 else []      # -1: the own player of Be a Pro
    result = []
    for r in sorted(rows, key=lambda r: r['year'], reverse=True):
        end = 1900 + r['year']
        result.append((f'{end-1}/{end}', r.get('league', 0), r.get('team', -1), _stock_values(r, goalie)))
    return result


# ---------------------------------------------------------------- injuries
LONGEST_INJURY = 255        # one byte; the game itself hands out up to 100 days
LONGEST_SEEN = 100


def injury_names(kind):
    """Names of the game for a type and the first day each of them counts from: [(name, days)], light to severe."""
    if kind not in _INJURIES:
        return [(f'Art {kind}', 0)]
    _, names, starts, _ = _INJURIES[kind]
    return [(name, start) for i, (name, start) in enumerate(zip(names, (0, *starts))) if not i or name != names[i-1]]


def injury_name(kind, days):
    return [name for name, start in injury_names(kind) if start <= days][-1]


def injury_types(doc, offset):
    return GOALIE_INJURIES if doc.position(offset) == 4 else SKATER_INJURIES


def usual_severity(kind, days):
    """Severity the game gives an injury of this type and length (true for 201 of 205 injuries in 33 saves, the others miss by a day)."""
    return 1+sum(start <= days for start in _INJURIES.get(kind, ((),)*4)[3])


def injure(doc, offset, kind, days, severity=None):
    """Stage an injury or change the one of the save (type, length in days, severity 1-4; None = the usual one).

    A new injury starts on the date of the save. One that is already there keeps its first day, and the days left change by as
    many days as its length."""
    if kind not in injury_types(doc, offset):
        raise ValueError('Diese Verletzung gibt es im Spiel nur für Torhüter.' if kind in GOALIE_INJURIES else
                         'Diese Verletzung gibt es im Spiel nur für Feldspieler.' if kind in SKATER_INJURIES else
                         'Unbekannte Verletzungsart.')
    if type(days) is not int or not 1 <= days <= LONGEST_INJURY:
        raise ValueError(f'Ausfall: 1 bis {LONGEST_INJURY} Tage.')
    severity = usual_severity(kind, days) if severity is None else severity
    if severity not in SEVERITY:
        raise ValueError('Unbekannter Schweregrad.')
    old = {key: doc.original(offset, key) for key in HEAL_VALUES}
    if old['injury_date'] and old['injury_type']:
        first, extra = old['injury_date'], old['injury_extra']
        left = max(1, min(255, old['injury_days']+days-old['injury_duration']))
    else:
        if doc.game_date is None:
            raise ValueError('Das Datum dieses Spielstands ist nicht lesbar. Eine neue Verletzung ist deshalb nicht möglich.')
        first, left, extra = date_to_day(doc.game_date), days, 0
    doc.stage(offset, {'injury_date': first, 'injury_return': first+days, 'injury_days': left, 'injury_extra': extra,
                       'injury_duration': days, 'injury_severity': severity, 'injury_type': kind})


def injury_start(doc, offset):
    """First day of the injury: the one of the save, otherwise the date of the save (None = unknown)."""
    return day_to_date(doc.original(offset, 'injury_date')) or doc.game_date


def reset_injury(doc, offset):
    doc._set_pending({(o, key): value for (o, key), value in doc.pending.items() if o != offset or key not in HEAL_VALUES})


def healthy_goalies(doc, team):
    return [o for o in doc.players if doc.position(o) == 4 and doc.registered_team(o) == team and not injury(doc, o)]


def injury(doc, offset):
    v = doc.values(offset)
    if not v['injury_date'] and not v['injury_type']:
        return None
    return dict(type=v['injury_type'], type_name=injury_name(v['injury_type'], v['injury_duration']),
                severity=v['injury_severity'], severity_name=SEVERITY.get(v['injury_severity'], str(v['injury_severity'])),
                date=day_to_date(v['injury_date']), back=day_to_date(v['injury_return']),
                days=v['injury_days'], duration=v['injury_duration'])


def injured_players(doc):
    return [offset for offset in doc.players if injury(doc, offset)]


HEAL_VALUES = {'injury_date': 0, 'injury_return': 0, 'injury_days': 0, 'injury_extra': 0, 'injury_duration': 0,
               'injury_severity': 0, 'injury_type': 0}


def heal(doc, offset):
    """Stage the game's own healing for one player (probe V1, game-confirmed 27.11.2026)."""
    if not injury(doc, offset):
        raise ValueError('Dieser Spieler ist nicht verletzt.')
    doc.stage(offset, HEAL_VALUES)
