"""Klarnamen der DB08-Tabellen aus der Original-Metadatei des Spiels (nur lesend).

Quelle: diagnostics/nhl27-datenbank/nhl_game-meta.xml (aus Patch/Ps5/globals.toc, Übergabe 26.11.2026).
Die Metadatei beschreibt die Stock-Datenbank nhl_game.db. Ob eine Save-Tabelle dasselbe Layout hat, wird
nie angenommen, sondern mit compare_tables() gegen die Deskriptoren im Save selbst geprüft.

Gespeicherter Rohwert = Wert - rangelow (aus NHL-24-Doku übernommen; für Felder mit rangelow != 0
ist das im Save einzeln zu belegen). decode() liefert deshalb immer beide Werte.
"""
import csv
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
META_PATH = ROOT/'diagnostics'/'nhl27-datenbank'/'nhl_game-meta.xml'
STOCK_DB_PATH = ROOT/'diagnostics'/'nhl27-datenbank'/'nhl_game.db'
# The tables the editor itself reads, as a list that comes with it. The metadata file is not public, so editor modules use editor_meta()
# only; what works here then works for everybody (01.01.2027). Written by tools/export_schema.py.
LIST_PATH = Path(__file__).resolve().parent/'nhl27_schema.csv'
LIST_COLUMNS = ('table', 'table_name', 'field', 'name', 'type', 'depth', 'low', 'high', 'key', 'update')
EDITOR_TABLES = ('JbDs', 'jnbu', 'DkWG', 'MuLx', 'IGRW', 'JUfQ')    # draft picks, transactions, tweets, club finances, league states, strategies

# Deskriptor-Typcodes im DB08-Kopf (aus nhl_game.db gegen die Metadatei belegt, siehe Report).
KIND_NAMES = {0: 'FIELDTYPE_STRING', 3: 'FIELDTYPE_INTEGER'}


@dataclass(frozen=True)
class FieldMeta:
    short: str
    name: str
    type: str
    depth: int
    low: int
    high: int
    key: bool = False
    update: bool = False

    @property
    def is_string(self):
        return self.type == 'FIELDTYPE_STRING'


@dataclass
class TableMeta:
    short: str
    name: str
    savegroups: tuple
    maxinsert: int | None
    fields: dict = field(default_factory=dict)

    def by_name(self, name):
        for f in self.fields.values():
            if f.name == name:
                return f
        raise KeyError(f'{self.name}.{name}')

    @property
    def in_franchise(self):
        return 'dynasty' in self.savegroups


@lru_cache(maxsize=4)
def load_meta(path=META_PATH):
    root = ET.parse(path).getroot()
    result = {}
    for t in root.iter('table'):
        mi = t.get('maxinsert')
        meta = TableMeta(t.get('shortname'), t.get('name'), tuple(t.get('savegroups', '').split(',')),
                         int(mi) if mi not in (None, '-1') else None)
        for f in t.iter('field'):
            meta.fields[f.get('shortname')] = FieldMeta(
                f.get('shortname'), f.get('name'), f.get('type'), int(f.get('depth')),
                int(f.get('rangelow')), int(f.get('rangehigh')),
                f.get('key') == 'True', f.get('update') == 'True')
        if meta.short in result:
            raise ValueError('Doppelter Tabellenkurzname in der Metadatei: '+meta.short)
        result[meta.short] = meta
    return result


@lru_cache(maxsize=1)
def editor_meta():
    result = {}
    with open(LIST_PATH, encoding='utf-8', newline='') as source:
        for r in csv.DictReader(source, delimiter=';'):
            meta = result.setdefault(r['table'], TableMeta(r['table'], r['table_name'], (), None))
            meta.fields[r['field']] = FieldMeta(r['field'], r['name'], r['type'], int(r['depth']), int(r['low']), int(r['high']),
                                                r['key'] == '1', r['update'] == '1')
    return result


def table_name(short, meta=None):
    meta = meta or load_meta()
    return meta[short].name if short in meta else short


def field_name(table, short, meta=None):
    meta = meta or load_meta()
    t = meta.get(table)
    return t.fields[short].name if t and short in t.fields else short


def raw_value(db_field, row):
    """Rohwert eines Deskriptorfelds; Strings als Bytes (byteweise ab Bit-Offset)."""
    if db_field.kind == 3:
        return db_field.read_int(row)
    if db_field.kind == 0:
        if db_field.bit % 8 or db_field.width % 8:
            raise ValueError('String nicht bytegenau: '+db_field.name)
        start = db_field.bit//8
        return bytes(row[start:start+db_field.width//8])
    raise ValueError(f'Unbekannter Feldtyp {db_field.kind}: {db_field.name}')


def decode(db_field, fmeta, row):
    """(Rohwert, Wert). Wert = Rohwert + rangelow bzw. Text bis NUL."""
    raw = raw_value(db_field, row)
    if isinstance(raw, bytes):
        text = raw.split(b'\0', 1)[0]
        try:
            return raw, text.decode('utf-8')
        except UnicodeDecodeError:
            return raw, text.decode('latin1')
    return raw, raw + (fmeta.low if fmeta else 0)


def row_dict(table, index, meta=None, raw=False):
    """{Feldname: Wert} einer Zeile; unbekannte Felder unter ihrem Kurznamen."""
    meta = meta or load_meta()
    tm = meta.get(table.name)
    row = table.row(index)
    out = {}
    for short, f in sorted(table.fields.items(), key=lambda kv: kv[1].bit):
        fm = tm.fields.get(short) if tm else None
        r, v = decode(f, fm, row)
        out[fm.name if fm else short] = r if raw else v
    return out


def key_of(table, index, meta=None):
    """Wert des Schlüsselfelds laut Metadatei (sonst Zeilennummer)."""
    meta = meta or load_meta()
    tm = meta.get(table.name)
    if tm:
        for short, fm in tm.fields.items():
            if fm.key and short in table.fields and table.fields[short].kind == 3:
                return table.fields[short].read_int(table.row(index)) + fm.low
    return index


@dataclass
class TableCheck:
    short: str
    name: str
    status: str               # 'gleich', 'abweichend', 'unbekannt'
    row_size: int
    rows: int
    capacity: int
    maxinsert: int | None
    problems: list = field(default_factory=list)


def compare_tables(db_tables, meta=None):
    """Deskriptoren einer DB08-Datenbank gegen die Metadatei: Felder, Breiten, Typen."""
    meta = meta or load_meta()
    result = []
    for short in sorted(db_tables, key=str.lower):
        t = db_tables[short]
        tm = meta.get(short)
        if tm is None:
            result.append(TableCheck(short, '?', 'unbekannt', t.row_size, t.row_count, t.capacity, None,
                                     ['Tabelle fehlt in der Metadatei']))
            continue
        problems = []
        for s in sorted(set(tm.fields) - set(t.fields)):
            problems.append(f'Feld {s} ({tm.fields[s].name}) fehlt im Deskriptor')
        for s in sorted(set(t.fields) - set(tm.fields)):
            problems.append(f'Deskriptorfeld {s} nicht in der Metadatei')
        for s in sorted(set(t.fields) & set(tm.fields)):
            f, fm = t.fields[s], tm.fields[s]
            if f.width != fm.depth:
                problems.append(f'{s} ({fm.name}): Breite {f.width} statt {fm.depth}')
            if KIND_NAMES.get(f.kind) != fm.type:
                problems.append(f'{s} ({fm.name}): Typ {f.kind} statt {fm.type}')
        result.append(TableCheck(short, tm.name, 'abweichend' if problems else 'gleich',
                                 t.row_size, t.row_count, t.capacity, tm.maxinsert, problems))
    return result


def range_violations(table, meta=None, limit=None):
    """Belegte Zeilen, deren Wert (Rohwert+rangelow) außerhalb von rangelow..rangehigh liegt."""
    meta = meta or load_meta()
    tm = meta.get(table.name)
    out = []
    if not tm:
        return out
    for i in table.active_indices():
        row = table.row(i)
        for short, f in table.fields.items():
            fm = tm.fields.get(short)
            if not fm or f.kind != 3:
                continue
            v = f.read_int(row) + fm.low
            if not fm.low <= v <= fm.high:
                out.append((i, fm.name, v))
                if limit and len(out) >= limit:
                    return out
    return out
