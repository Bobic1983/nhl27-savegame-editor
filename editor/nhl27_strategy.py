"""Team strategies (Teamstrategien) in DB08 table JUfQ "leagueteamstrategies", one row per team (key index).

Mapping 05.12.2026, see diagnostics/MITARBEITER-ABGLEICH-2026-12-04.md:
- Probe ST1 (oz_forecheck 4 -> 5 for Quebec) game-confirmed: the game keeps a strategy written into the save
  after a game, reload, restart and save. The coach does not set it again.
- Probe ST3 (13 fields at once) game-confirmed: every shown value matches. The in-game ▶ cycle runs through
  the stored values in ascending order, which gives the complete tables below.
- Sliders: stored value = shown value. Unknown values (bias2/bias6, roles, face-off positions, 3-on-3, 4-on-3)
  are never written.
The second power play / penalty kill unit and lines 3/4 follow the same field names; only unit and line 1
(plus line 2 and pairs 1/2) were seen in the game.
Defensive pressure: option list from the user (0 Tor sichern … 4 Hoher Druck), 2 and 3 seen in the save.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

TOOLS = str(Path(__file__).resolve().parents[1]/'tools')
if TOOLS not in sys.path:
    sys.path.append(TOOLS)
from nhl_db_schema import tables  # noqa: E402
import nhl27_schema as schema

TABLE = 'JUfQ'
# Pending keys: (STRATEGY_BASE - team, 'strategy.<field>').
STRATEGY_BASE = -3_000_000

FORECHECK = {0: '1-2-2 Passiv', 1: '2-3', 2: 'Weakside Lock', 3: '1-2-2 Aggressiv', 4: '2-1-2-Stack',
             5: '2-1-2-Split'}
NEUTRAL_ZONE = {0: '1-3-1', 1: '1-4', 2: '1-2-2 Rot', 3: '1-2-2 Blau'}
# Order from the game's option list (user 05.12.2026); 2 Normal and 3 Agg. Deckung seen in the save.
DEFENSE_PRESSURE = {0: 'Tor sichern', 1: 'Puck sichern', 2: 'Normal', 3: 'Agg. Deckung', 4: 'Hoher Druck'}
DEFENSE = {0: 'Rückzug', 1: 'Gestaffelt', 2: 'Tight Point'}
OFFENSE_PRESSURE = {0: 'Führung verteidigen', 1: 'Zurückhaltend', 2: 'Standard', 3: 'Aggressiv',
                    4: 'Volle Offensive'}
CONTROLLED_BREAKOUT = {0: 'Starke Seite', 1: 'Schwachstelle', 2: 'Center Swing', 3: 'Stretch-Pass'}
BREAKOUT_STYLE = {0: 'Enge Unterstützung', 1: 'Abstand halten', 2: 'Zone früh verl.'}
LINE_OFFENSE = {0: 'Überzahl', 1: 'Zerfetz das Netz', 2: 'Hinterm Tor', 3: '2-3'}
PP_FORMATION = {0: '1-3-1', 1: 'Schirm', 2: 'Schuss', 3: 'Überzahl'}
PP_BREAKOUT = {0: 'Starke Seite', 1: 'Stretch-Pass', 2: 'Drop-Pass', 3: 'Schwachstelle'}
FACEOFF = {0: 'Defensive', 1: 'Normal', 2: 'Aggressiv'}
PK_FORMATION = {0: '1-1-2', 1: 'Diamant', 2: 'Passive Box', 3: 'Weite Box'}


@dataclass(frozen=True)
class Setting:
    field: str
    label: str
    choices: dict = None   # value -> name; None = slider 0..maximum
    maximum: int = 10


def _forward(n):
    return [Setting(f'offense{n}', 'Offensiv-Strategie', LINE_OFFENSE),
            Setting(f'forward{n}_bias1', 'Tragen/Dump'), Setting(f'forward{n}_bias3', 'Spielen/Schießen'),
            Setting(f'forward{n}_bias4', 'Effizienz/Energie'), Setting(f'forward{n}_bias5', 'Nicht blocken/Blocken')]


def _powerplay(n):
    return [Setting(f'pp_{n}_strat', 'Powerplay-Formation', PP_FORMATION),
            Setting(f'pp_{n}_ff', 'Bully-Formation', FACEOFF),
            Setting(f'pp_{n}_opressure', 'Offensiv-Druck', OFFENSE_PRESSURE),
            Setting(f'pp_{n}_carrydump', 'PP Carry/Dump'),
            Setting(f'pp_{n}_breakout', 'Powerplay-Breakout', PP_BREAKOUT),
            Setting(f'pp_{n}_breakout_quick', 'Breakout-Stil', BREAKOUT_STYLE)]


# (group title, [(sub-title, settings)]) in the order of the game's strategy pages.
GROUPS = (
    ('Team-Strategien', [('Defensiv-Strategie', [
        Setting('oz_forecheck', 'Forechecking', FORECHECK), Setting('nz_forecheck', 'Neutrale Zone', NEUTRAL_ZONE),
        Setting('trap_forecheck_bias', 'Trap/Forechecking', maximum=6),
        Setting('dpressure', 'Defensiv-Druck', DEFENSE_PRESSURE), Setting('defense', 'Defensiv-Strategie', DEFENSE)]),
        ('Offensiv-Strategie', [
            Setting('opressure', 'Offensiv-Druck', OFFENSE_PRESSURE),
            Setting('breakout_control', 'Kontroll. Konter', CONTROLLED_BREAKOUT),
            Setting('breakout_quick', 'Breakout-Stil', BREAKOUT_STYLE)])]),
    ('Angriffsreihen', [(f'Angriffsreihe {n}', _forward(n)) for n in (1, 2, 3, 4)]),
    ('Verteidigerpaare', [(f'Verteidigerpaar {n}', [Setting(f'defense{n}_bias1', 'Linie halten/Vorstoßen'),
                                                     Setting(f'defense{n}_bias2', 'Spielen/Schießen')])
                          for n in (1, 2, 3)]),
    ('Powerplay', [(f'Powerplay-Reihe {n}', _powerplay(n)) for n in (1, 2)]),
    ('Penalty Kill', [(f'Penalty-Kill-Reihe {n}', [Setting(f'pk4_{n}_strat', 'Penalty-Kill-Formation', PK_FORMATION),
                                                   Setting(f'pk4_{n}_ff', 'Bully-Formation', FACEOFF)])
                      for n in (1, 2)]),
)
SETTINGS = {s.field: s for _, parts in GROUPS for _, settings in parts for s in settings}
LABELS = {s.field: f'{title} · {s.label}' for _, parts in GROUPS for title, settings in parts for s in settings}


@dataclass
class Strategies:
    frame: int          # inner frame index of the database holding JUfQ
    table: object       # nhl_db_schema.DBTable
    rows: dict          # team -> row index
    fields: dict        # field name -> DBField


def read_strategies(inner):
    """Locate JUfQ once; None when it is missing, doubled or a team row is ambiguous (or the game metadata is absent)."""
    try:
        meta = schema.load_meta()[TABLE]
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
    rows = {}
    for row in table.active_indices():
        key = schema.key_of(table, row)
        if key in rows:
            return None
        rows[key] = row
    fields = {}
    for name in SETTINGS:
        try:
            short = meta.by_name(name).short
        except KeyError:
            return None
        field = table.fields.get(short)
        if field is None or field.kind != 3:
            return None
        fields[name] = field
    return Strategies(index, table, rows, fields)


def strategy_key(team):
    return STRATEGY_BASE - team


def is_strategy_key(offset, key):
    return offset <= STRATEGY_BASE and key.startswith('strategy.')


def parse_strategy_key(offset):
    return STRATEGY_BASE - offset


def original_value(strategies, team, field):
    return strategies.fields[field].read_int(strategies.table.row(strategies.rows[team]))


def shown_text(field, value):
    setting = SETTINGS.get(field)
    if setting is None or setting.choices is None:
        return str(value)
    return setting.choices.get(value, f'Wert {value} (Name offen)')


def check_value(field, value):
    setting = SETTINGS.get(field)
    if setting is None:
        raise ValueError('Unbekanntes Strategiefeld.')
    if type(value) is not int:
        raise ValueError('Bitte eine ganze Zahl eingeben.')
    if setting.choices is not None:
        if value not in setting.choices:
            raise ValueError(f'{setting.label}: nur im Spiel gesehene Werte '
                             f'({", ".join(setting.choices.values())}).')
    elif not 0 <= value <= setting.maximum:
        raise ValueError(f'{setting.label}: 0 bis {setting.maximum}.')


TACTIC_FORMAT = 'NHL27-Editor Taktik'


def write_tactic(path, values, team_name):
    """Save all strategy values of a team as a tactic file (JSON, written through a temporary sibling)."""
    import json
    import os
    path = Path(path)
    if path.suffix.lower() != '.json':
        raise ValueError('Bitte einen Dateinamen mit der Endung .json wählen.')
    for field, value in values.items():
        check_value(field, value)
    content = dict(format=TACTIC_FORMAT, version=1, team=team_name,
                   values={f: values[f] for f in SETTINGS if f in values},
                   shown={LABELS[f]: shown_text(f, values[f]) for f in SETTINGS if f in values})
    temporary = path.with_name(path.name+'.neu')
    try:
        temporary.write_text(json.dumps(content, indent=1, ensure_ascii=False), encoding='utf-8')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_tactic(path):
    """Values of a tactic file; every value is checked like a manual selection."""
    import json
    try:
        content = json.loads(Path(path).read_text(encoding='utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError('Die Datei ist nicht lesbar.') from None
    if not isinstance(content, dict) or content.get('format') != TACTIC_FORMAT or content.get('version') != 1:
        raise ValueError('Das ist keine Taktik-Datei des Editors.')
    values = content.get('values')
    if not isinstance(values, dict) or not values:
        raise ValueError('Die Taktik-Datei enthält keine Werte.')
    for field, value in values.items():
        check_value(field, value)
    return dict(values)


def write_value(stream, strategies, team, field, value):
    """Set one field in a bytearray copy of the database frame (bit field inside the team row)."""
    table, db_field = strategies.table, strategies.fields[field]
    if not 0 <= value < (1 << db_field.width):
        raise ValueError('Wert passt nicht in das Feld.')
    start = table.offset+table.row_start+strategies.rows[team]*table.row_size
    row = int.from_bytes(stream[start:start+table.row_size], 'little')
    mask = ((1 << db_field.width)-1) << db_field.bit
    row = (row & ~mask) | (value << db_field.bit)
    stream[start:start+table.row_size] = row.to_bytes(table.row_size, 'little')


def read_user_team(inner):
    """The NHL team the user controls, or None when it cannot be read unambiguously.

    leaguestates (IGRW) type 5 / tier 0 / key 35 = user NHL team, tier 1 / key 36 = its farm team
    (08.12.2026: Rangers save BeAGM2 = 19; all Quebec saves = 32 and Gatineau 65).
    """
    try:
        meta = schema.load_meta()
    except OSError:
        return None
    found = []
    for frame in inner:
        if frame.decoded[:4] == b'DB\0\x08':
            table = tables(frame.decoded, {'IGRW'}).get('IGRW')
            if table:
                found.append(table)
    if len(found) != 1:
        return None
    rows = [schema.row_dict(found[0], r, meta) for r in found[0].active_indices()]
    hits = [row.get('value') for row in rows if row.get('type') == 5 and row.get('tier') == 0 and row.get('key') == 35]
    if len(hits) != 1 or not isinstance(hits[0], int) or not 0 <= hits[0] < 255:
        return None
    return hits[0]
