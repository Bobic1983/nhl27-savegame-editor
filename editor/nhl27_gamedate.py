"""Approximate in-game date of a franchise save (user request 21.12.2026: player age by franchise date).

The save holds no plain "current date" field that is mapped. The newest event date is close to it: league transactions
(jnbu.date) and league tweets (DkWG.createdate), Excel day numbers (base 1899-12-30). User save 08.07.2027: newest
event 05.07.2027, i.e. a few days early.

Better (01.01.2027): leaguegmdata.salarydatecalculated, the day up to which the game has worked out the salaries, the same for all clubs.
It is in every save, also in a new franchise (14.09.2026) and a new Be a Pro career (01.01.2026), where there are no events yet. In 16 saves it
was never older than the newest event, after the season up to 19 days newer. The newest of the three counts. None when nothing is found.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
from nhl_db_schema import tables  # noqa: E402
import nhl27_schema as schema

SOURCES = (('jnbu', 'date'), ('DkWG', 'createdate'), ('MuLx', 'salarydatecalculated'))
EXCEL_BASE = date(1899, 12, 30)


def game_date(inner):
    meta = schema.editor_meta()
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
