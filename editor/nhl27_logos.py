"""Logos of created teams from the Creation Zone (24.12.2026, user request: change the logo in the editor).

The team row stores two numbers the editor may change: main logo (logostyle1) and second logo (logostyle2). The game shows
the main logo on jersey, ice, team selection and in the menus (confirmed in game: probes L2 and L3).
A number of the save is not always the number of its picture: 41 to 73 are shifted by one (Quebec stores 70 = igloo =
picture 71). nhl27_logos.json is the list of the game with both numbers (tools/export_logos.py).
Evidence: diagnostics/TEAMLOGO-2026-12-24.md.
"""
import json
from dataclasses import dataclass
from pathlib import Path

# Choices of the list: name shown -> groups of the logos. "Fest farbig" is a property, not a group.
EVERY, FIXED = 'Alle Logos', 'Fest farbig'
GROUPS = {'Motive': 'motive', 'Vintage': 'vintage', 'NHL': 'nhl', 'ECHL': 'echl', 'Buchstaben': 'letters',
          'Turniere': 'event', 'Weitere': 'extra'}


@dataclass(frozen=True)
class Logo:
    number: int         # as stored in the save
    picture: int        # creationzone_xl/logos/<picture>
    group: str
    name: str
    zones: int          # parts the game paints in the colours of the team, 0 for a picture with its own colours
    fixed: bool


def _load(path=Path(__file__).resolve().parent/'nhl27_logos.json'):
    rows = json.loads(path.read_text(encoding='utf-8'))['logos']
    return {row[0]: Logo(*row[:5], bool(row[5])) for row in rows}


LOGOS = _load()


def picture(number):
    """Number of the picture that belongs to a number of the save."""
    return LOGOS[number].picture if number in LOGOS else number


def name(number):
    logo = LOGOS.get(number)
    if logo is None:
        return f'Logo {number}'
    return logo.name or f"{'Vintage' if logo.group == 'vintage' else 'Motiv'} {number}"


def choices(group=EVERY, query=''):
    """[(number, name)] for the list of the editor, named logos first."""
    words, found = query.casefold().split(), []
    for logo in LOGOS.values():
        if group == FIXED and not logo.fixed or group in GROUPS and logo.group != GROUPS[group]:
            continue
        text = name(logo.number)
        if all(word in f'{text} {logo.number}'.casefold() for word in words):
            found.append((logo.number, text))
    order = list(GROUPS.values())
    return sorted(found, key=lambda entry: (order.index(LOGOS[entry[0]].group), entry[0]))
