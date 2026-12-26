"""X-Factors of the players (24.12.2026): numbers, names, places in the save and the rules they follow.

A player has three places. The save keeps six int32: the numbers of the three X-Factors (-1 = empty), then their three levels
(0 = empty). Skaters have them at +0x2E8 of the record, goalies at +0x264, because their record is shorter. Nothing else in
the save goes with them. Numbers, groups and which ones are in use are from the game's own table xfactorabilitiescommon.csv,
the names from its menu, matched by the pictures. Evidence: diagnostics/X-FACTOR-2026-12-24.md.
"""
PLACES = 3
NUMBERS = ('xfactor1', 'xfactor2', 'xfactor3')
LEVELS = ('xfactor1_level', 'xfactor2_level', 'xfactor3_level')
KEYS = NUMBERS+LEVELS
OFFSETS = dict(zip(KEYS, range(0x2E8, 0x300, 4)))
GOALIE_SHIFT = 0x264-0x2E8
EMPTY = -1
LEVEL_NAMES = {1: 'Spezialist:in', 2: 'All-Star', 3: 'Elite'}
# Groups and order of the game's menu. 10 (Third Eye), 14 (Magnetic) and 20 (Jacked Up) are switched off in the game.
# 22 has a no-break space: "Schläger hoch" is also an attribute of the goalies, with another name in English.
GROUPS = (('Laufen/Stärke', {0: 'Wheels', 1: 'Kreisel', 2: 'Zweite Luft', 24: 'Kein Wettkampf', 25: 'Kriegerisch'}),
          ('Schießen/Passen', {3: 'Rakete', 4: 'Schneller Abschluss', 5: 'Direktschuss', 6: 'Druck+', 7: 'Grandiose Rückhand',
                               8: 'Schick schon', 9: 'Präziser Pass'}),
          ('Puckbeherrschung', {11: 'Auf die Knöchel', 12: 'Panzer', 13: 'Urgewalt', 15: 'Mega-Ablenkung', 16: 'Blitzstart',
                                17: 'Auserkorenes Vorbild'}),
          ('Body-/Schläger-Check', {18: 'Wildheit', 19: 'Zündkerze', 21: 'Hipster', 22: 'Schläger hoch', 23: 'Schneller Pick'}))
GOALIE_GROUPS = (('Goalie', {26: 'Pfosten zu Pfosten', 27: 'Schwamm', 28: 'Eingewählt', 29: 'Showstopper', 30: 'Aufladen'}),)
SKATER_NUMBERS = {number for _, names in GROUPS for number in names}
GOALIE_NUMBERS = {number for _, names in GOALIE_GROUPS for number in names}
NAMES = {number: name for _, names in GROUPS+GOALIE_GROUPS for number, name in names.items()}


def groups(goalie):
    return GOALIE_GROUPS if goalie else GROUPS


def name(number):
    return NAMES.get(number, f'X-Factor {number}')


def chosen(values):
    """[(number, level)] of the places in use, for the six field values of a player."""
    return [(values[number], values[level]) for number, level in zip(NUMBERS, LEVELS) if values[number] != EMPTY]


def fields(items):
    """The six field values for up to three (number, level); empty places are always the last ones, as in the game."""
    items = [*items, *[(EMPTY, 0)]*(PLACES-len(items))]
    return dict(zip(KEYS, [number for number, _ in items]+[level for _, level in items]))


def text(values):
    items = chosen(values)
    return ', '.join(f'{name(number)} ({LEVEL_NAMES.get(level, level)})' for number, level in items) if items else 'keine'


def problem(values, goalie, stored=()):
    """Why a player cannot have this, or None. Every player of 40 saves keeps to these rules. stored: numbers the player had
    in the save; one the editor does not know may stay."""
    numbers, levels = [values[key] for key in NUMBERS], [values[key] for key in LEVELS]
    used = [number for number in numbers if number != EMPTY]
    for number in used:
        if number not in (GOALIE_NUMBERS if goalie else SKATER_NUMBERS) and number not in stored:
            return ('Torhüter und Feldspieler haben verschiedene X-Factors.' if number in NAMES
                    else 'Diesen X-Factor gibt es im Spiel nicht.')
    if len(set(used)) != len(used):
        return 'Einen X-Factor kann ein Spieler nur einmal haben.'
    if numbers[:len(used)] != used:
        return 'X-Factors stehen ohne Lücke ab dem ersten Platz.'
    if any((number == EMPTY) != (level == 0) or level not in (0, *LEVEL_NAMES) for number, level in zip(numbers, levels)):
        return 'Zu jedem X-Factor gehört eine Stufe.'
    return None
