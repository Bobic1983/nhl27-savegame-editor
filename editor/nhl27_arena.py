"""Native franchise facilities, keyed by the serialized finance team ID."""
from dataclasses import dataclass
import struct


# Native FacilityId switch in the NHL27 facility provider, independently
# cross-checked against the localization map and raw finance serialization.
# Offsets remain relative to the already correlated budget anchor.
# Four areas have a condition but no CurrentLevel in the native provider.
FACILITIES = (
    (0, 'Imbiss', 188, 190),
    (1, 'Fanshop', 256, 258),
    (2, 'Parkplatz 1', 221, 223),
    (3, 'Parkplatz 2', 228, 229),
    (4, 'Fitnessraum', 202, 204),
    (5, 'Umkleide', 209, 211),
    (6, 'Trainingsanlage', 236, 238),
    (7, 'Teamflugzeug', 231, 233),
    (8, 'Club-Sitzplätze', 241, 243),
    (9, 'Unterer Rang', None, 246),
    (10, 'Oberer Rang', None, 252),
    (11, 'Logen', None, 249),
    (12, 'Sanitäranlagen', None, 185),
)

# Native raw order reader 0x3e83150 and its 0x3e5e... helpers.
# These layouts differ; never assume seven bytes for every facility.
ORDER_BYTES = {
    0: (189,191,193), 1: (257,259,260,261), 2: (222,224,226),
    3: (230,), 4: (203,205,206), 5: (210,212,213),
    6: (237,239,240), 7: (232,234,235), 8: (242,244,245),
    9: (247,248), 10: (253,254), 11: (250,251), 12: (186,187),
}


def facility_key(number, kind):
    return f'concessions_{kind}' if number == 0 else f'facility_{number}_{kind}'


FACILITY_FIELDS = {
    facility_key(number, kind): (number, name, kind, offset)
    for number, name, level, condition in FACILITIES
    for kind, offset in (('level', level), ('condition', condition)) if offset is not None
}


def level_limits(number):
    # Extended parking is an on/off facility, not a five-star upgrade.
    # The game shows five stars for every upgradable facility (incl. team store).
    return (0, 1) if number == 3 else (1, 5)


# Team store (facility 1): every level written by the editor (1->2, 1->3,
# 1->5; probes K2, J3, I1) crashed the game on the first simulated day
# (user console tests 06.11.2026), while native in-game upgrades work.
# The game writes something else on upgrade; locked until that is mapped.
LOCKED_LEVELS = {1: 'Teamladen-Stufe gesperrt: Jede vom Editor gesetzte Stufe führte im Spieltest '
                    'zum Absturz beim Simulieren. Bitte im Spiel ausbauen.'}


@dataclass(frozen=True)
class Facility:
    id: int
    name: str
    level: int | None
    condition: int
    busy: bool = False


def read_facilities(stream, arena):
    """Read the native provider's thirteen facilities for a validated arena."""
    if arena.base < 0 or arena.base + 262 > len(stream):
        return ()
    result = tuple(Facility(number, name,
                            None if level is None else stream[arena.base+level],
                            stream[arena.base+condition],
                            any(stream[arena.base+r] for r in ORDER_BYTES[number]))
                   for number, name, level, condition in FACILITIES)
    if any(f.condition > 100 or (f.level is not None and f.level > 5)
           for f in result):
        return ()
    return result


@dataclass(frozen=True)
class Arena:
    base: int
    remaining: int
    expenses: int
    level: int
    condition: int
    repair_step: int
    repair_duration: int
    upgrade_step: int = 0

    @property
    def repairing(self):
        return self.repair_step != 0

    @property
    def upgrading(self):
        return self.upgrade_step != 0

    @property
    def busy(self):
        # The duration field is shared by native repair and upgrade orders.
        return self.repairing or self.upgrading or self.repair_duration != 0


def read_arenas(stream, teams):
    """Locate one valid native finance array and resolve rows by stored ID.

    Current sources have 33 NHL rows. AHL rows are supported only when
    actually serialized; no row is synthesized or borrowed from a parent.
    """
    hits = []
    for count in range(1, min(256, len(teams))+1):
        signature = struct.pack('<IQ', count*340+8, count)
        start = 0
        while (header := stream.find(signature, start)) >= 0:
            start = header+1
            first = header+12
            if first+count*340 > len(stream):
                continue
            result = {}
            for index in range(count):
                row = first+index*340
                number = stream[row+334]
                team = teams.get(number)
                if number in result or team is None or team.league not in (0,1):
                    break
                base = row+72
                arena = Arena(base, struct.unpack_from('<I',stream,base)[0],
                              struct.unpack_from('<I',stream,base+12)[0],
                              stream[base+188],stream[base+190],
                              stream[base+191],stream[base+193],stream[base+189])
                if not read_facilities(stream,arena):
                    break
                result[number] = arena
            else:
                hits.append(result)
    return hits[0] if len(hits) == 1 else {}


def read_arena(stream, team):
    # Compatibility wrapper for the original single-team locator probes.
    if not (team.id == 32 and team.world_id == 400 and team.custom and team.league == 0):
        return None
    from types import SimpleNamespace
    teams = {i: SimpleNamespace(league=0) for i in range(33)}
    return read_arenas(stream,teams).get(team.id)
