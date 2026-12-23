"""Approximate in-game date of a franchise save (user request 21.12.2026: player age by franchise date).

The save holds no plain "current date" field that is mapped. The newest event date is close to it: league transactions
(jnbu.date) and league tweets (DkWG.createdate), Excel day numbers (base 1899-12-30). User save 08.07.2027: newest
event 05.07.2027, i.e. a few days early. None when neither table is found.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
from nhl_db_schema import tables  # noqa: E402
import nhl27_schema as schema

SOURCES = (('jnbu', 'date'), ('DkWG', 'createdate'))
EXCEL_BASE = date(1899, 12, 30)


def game_date(inner):
    try:
        meta = schema.load_meta()
    except OSError:
        return None
    newest = None
    for frame in inner:
        if frame.decoded[:4] != b'DB\0\x08':
            continue
        found = tables(frame.decoded, {name for name, _ in SOURCES})
        for name, field in SOURCES:
            table, tm = found.get(name), meta.get(name)
            if table is None or tm is None:
                continue
            short = next((k for k, f in tm.fields.items() if f.name == field), None)
            if short is None or short not in table.fields:
                continue
            for index in table.active_indices():
                value = schema.decode(table.fields[short], tm.fields[short], table.row(index))[1]
                if isinstance(value, int) and 36000 < value < 80000:   # 1998 .. 2119
                    newest = value if newest is None else max(newest, value)
    return EXCEL_BASE + timedelta(days=newest) if newest is not None else None
