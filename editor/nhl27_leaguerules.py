"""League salary rules in DB08 table IGRW "leaguestates" (rows type / tier / key / value), NHL = tier 0.

Mapping, see diagnostics/GEHALTSGRENZE-2026-12-14.md:
- type 27..31 = current minimum salary, maximum salary, rookie maximum, salary floor, salary cap;
  type 32..36 = the values at franchise start. Stored value = shown value - rangelow (nhl27_schema).
- Probe G1 (15.12.2026) game-confirmed: floor type 30 set to 50 M after the season changeover (05.06.) stayed over the
  season start; Quebec kept its 62.7 M payroll, no automatic raises. G2: set BEFORE the changeover the game computes
  a new floor (85.3 M) anyway. G3: the cap type 31 changed before the changeover = crash on the changeover day,
  so the cap itself is never written here.
- type 120 / tier 0 = salary cap on (1) / off (0): the only setting that differs between two fresh franchises
  (user 15.12.2026, BeAGM5 off / BeAGM6 on), = DYNASTY_SALARYCAP in the game's code. The game offers it only
  before a franchise starts. Switched off in a running franchise game-confirmed: S1 (loads, N/V, league alive),
  S2 (changeover without popup, N/V). The cap amount itself comes from the game: G4 (start cap 36 = 120 M) still gave 112.5 M.
- Maximum player salary: on the changeover the game sets type 28 = floor_10000(type 33 x new cap / type 36)
  (G1 natural 20.8 x 112.5 / 104 = 22.5; G4 20.8 x 112.5 / 120 = 19.5). Probe G5 game-confirmed: 33 = 13.9 M gave 15.03 M.
  So the editor writes the start value 33 = wanted x 36 / current cap 31: from the next changeover the maximum is
  wanted x new cap / current cap, i.e. it grows with the cap like the real 20 % rule.
- Cap amount type 31 (current cap): G3 (31 = 120 M the day before the changeover) crashed in the original game at the
  year end (CoachAttributeLevel::ProcessYearEnd -> GetJuniorPlayersInRegion gets NULL for one player and writes into it).
  The PC port's emulator patch CAP1 skips that entry: G3 + CAP1 game-confirmed 16.12.2026 (changeover popup cap 120 M,
  floor 76.9 M, max player 24.0 M = 20.8 x 120 / 104, simulated to 13.09.2027, league alive). Released on user request
  16.12.2026 with a warning: ONLY with that emulator + CAP1, not the official RC3/Faceoff, not on the console.
- Minimum salary type 27 and rookie maximum type 29: on the changeover the game raises them by fixed steps
  (0.85 -> 0.90 M, 1.025 -> 1.075 M), the same in G1 and G4 although the start cap differed (104 / 120 M): a fixed
  table per season, not derived from the cap. So they are written like the floor (current value, set after the
  changeover, holds until the next one). Mapping only, NOT game-confirmed yet (user request 16.12.2026).
"""
import sys
from dataclasses import dataclass
from pathlib import Path

TOOLS = str(Path(__file__).resolve().parents[1]/'tools')
if TOOLS not in sys.path:
    sys.path.append(TOOLS)
from nhl_db_schema import tables  # noqa: E402
import nhl27_schema as schema  # noqa: E402

TABLE = 'IGRW'
NHL = 0
# Pending keys: (LEAGUE_BASE, 'league.<rule>').
LEAGUE_BASE = -5_000_000
FLOOR_STEP = 100_000
SALARY_STEP = 25_000   # minimum / rookie maximum: all native values are multiples of 25.000 $
CAP_STEP = 100_000
CAP_MAX = 200_000_000  # sane upper bound; 120 M is the tested value (G3 + CAP1)
MAX_STEP = 10_000      # the game rounds the new maximum down to 10.000 $ (G5)


@dataclass(frozen=True)
class Rule:
    name: str
    label: str
    type: int


# Rules the editor may write, and the shown-only values.
SALARY_CAP_ON = Rule('salarycap', 'Gehaltsobergrenze aktiv', 120)
FLOOR = Rule('floor', 'Gehaltsuntergrenze', 30)
MAX_START = Rule('maxstart', 'Höchstgehalt Profi (Startwert, wirkt ab dem nächsten Wechsel)', 33)
CAP = Rule('cap', 'Gehaltsobergrenze (Höhe, nur mit CAP1-Patch)', 31)
# The cap amount needs the PC port's CAP1 emulator patch. User 18.12.2026: hidden in the public release (no CAP1 there);
# only the local marker file unlocks it. github_export copies only *.py and listed data files from editor/.
CAP_AMOUNT_ENABLED = (Path(__file__).resolve().parent/'CAP1-FREIGABE.txt').is_file()
MINIMUM = Rule('minimum', 'Mindestgehalt je Spieler', 27)
ROOKIE_MAX = Rule('rookiemax', 'Höchstgehalt Rookie', 29)
WRITABLE = {r.name: r for r in (SALARY_CAP_ON, FLOOR, MAX_START, CAP, MINIMUM, ROOKIE_MAX)}
SHOWN = {27: 'Mindestgehalt', 28: 'Höchstgehalt Profi', 29: 'Höchstgehalt Rookie', 30: 'Gehaltsuntergrenze',
         31: 'Gehaltsobergrenze'}


@dataclass
class LeagueRules:
    frame: int          # inner frame index of the database holding IGRW
    table: object       # nhl_db_schema.DBTable
    field: object       # DBField of 'value'
    low: int            # rangelow of 'value'
    rows: dict          # type -> row index (NHL rows only, unique)
    values: dict        # type -> stored value

    def value(self, rule):
        return self.values[rule.type]


def read_rules(inner):
    """Locate the NHL rows of IGRW once; None when the table is missing or doubled, or a needed row is missing or
    doubled (or the game metadata is absent)."""
    try:
        meta = schema.load_meta()
    except OSError:
        return None
    found = []
    for index, frame in enumerate(inner):
        if frame.decoded[:4] != b'DB\0\x08':
            continue
        table = tables(frame.decoded, {TABLE}).get(TABLE)
        if table:
            found.append((index, table))
    if len(found) != 1:
        return None
    index, table = found[0]
    try:
        fm = meta[TABLE].by_name('value')
    except KeyError:
        return None
    field = table.fields.get(fm.short)
    if field is None or field.kind != 3:
        return None
    wanted = set(SHOWN) | {r.type for r in WRITABLE.values()} | {32, 36}
    rows, values, seen = {}, {}, set()
    for row in table.active_indices():
        d = schema.row_dict(table, row, meta)
        if d.get('tier') != NHL or d.get('type') not in wanted:
            continue
        if d['type'] in seen:
            return None
        seen.add(d['type'])
        rows[d['type']] = row
        values[d['type']] = d['value']
    if seen != wanted or values[SALARY_CAP_ON.type] not in (0, 1):
        return None
    return LeagueRules(index, table, field, fm.low, rows, values)


def rule_key(rule):
    return (LEAGUE_BASE, 'league.'+rule.name)


def is_league_key(offset, key):
    return offset == LEAGUE_BASE and key.startswith('league.')


def parse_league_key(key):
    return WRITABLE[key.removeprefix('league.')]


def check_value(rules, rule, value, effective=None):
    """effective: type -> effective (possibly staged) value; missing types = stored values."""
    now = {**rules.values, **(effective or {})}
    cap, floor = now[31], now[30]
    if type(value) is not int:
        raise ValueError('Bitte eine ganze Zahl eingeben.')
    if rule is SALARY_CAP_ON:
        if value not in (0, 1):
            raise ValueError('Gehaltsobergrenze: nur an oder aus.')
        return
    if rule is MAX_START:
        low, high = rules.values[32], rules.values[36]
        if not low <= value <= high or value % MAX_STEP:
            raise ValueError(f'Höchstgehalt (Startwert): {money(low)} bis {money(high)} $, '
                             f'in Schritten von {money(MAX_STEP)} $.')
        return
    if rule is MINIMUM:
        high = min(now[29], now[28])
        if not 0 < value <= high or value % SALARY_STEP:
            raise ValueError(f'Mindestgehalt: über 0 bis zum Rookie-Höchstgehalt ({money(high)} $), '
                             f'in Schritten von {money(SALARY_STEP)} $.')
        return
    if rule is ROOKIE_MAX:
        low, high = now[27], now[28]
        if not low <= value <= high or value % SALARY_STEP:
            raise ValueError(f'Rookie-Höchstgehalt: vom Mindestgehalt ({money(low)} $) bis zum Höchstgehalt Profi '
                             f'({money(high)} $), in Schritten von {money(SALARY_STEP)} $.')
        return
    if rule is CAP:
        if not CAP_AMOUNT_ENABLED:
            raise ValueError('Die Höhe der Gehaltsobergrenze ist in dieser Version nicht änderbar.')
        if not floor <= value <= CAP_MAX or value % CAP_STEP:
            raise ValueError(f'Gehaltsobergrenze: von der Untergrenze ({money(floor)} $) bis {money(CAP_MAX)} $, '
                             f'in Schritten von {money(CAP_STEP)} $.')
        return
    if not 0 < value <= cap or value % FLOOR_STEP:
        raise ValueError(f'Gehaltsuntergrenze: über 0 bis zur Gehaltsobergrenze ({money(cap)} $), '
                         f'in Schritten von {money(FLOOR_STEP)} $.')


def start_for_maximum(rules, wanted, cap=None):
    """Start value 33 that gives `wanted` as maximum player salary if the cap stayed as it is now (31).
    After the next changeover the game computes 33 x new cap / 36, so the maximum grows with the cap."""
    cap = rules.values[31] if cap is None else cap
    return round(wanted*rules.values[36]/cap/MAX_STEP)*MAX_STEP


def next_maximum(rules, start, cap):
    """Maximum player salary the game sets on a changeover to `cap` (G1/G4/G5)."""
    return start*cap//rules.values[36]//MAX_STEP*MAX_STEP


def money(value):
    return f'{value:,}'.replace(',', '.')


def shown_text(rule, value):
    if rule is SALARY_CAP_ON:
        return {0: 'aus', 1: 'an'}.get(value, f'Wert {value}')
    return f'{money(value)} $'


def write_value(stream, rules, rule, value):
    """Set one value in a bytearray copy of the database frame (bit field inside the IGRW row)."""
    table, field = rules.table, rules.field
    raw = value - rules.low
    if not 0 <= raw < (1 << field.width):
        raise ValueError('Wert passt nicht in das Feld.')
    start = table.offset+table.row_start+rules.rows[rule.type]*table.row_size
    data = int.from_bytes(stream[start:start+table.row_size], 'little')
    mask = ((1 << field.width)-1) << field.bit
    data = (data & ~mask) | (raw << field.bit)
    stream[start:start+table.row_size] = data.to_bytes(table.row_size, 'little')
