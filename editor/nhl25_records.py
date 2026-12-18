"""Recognized NHL 25 player-record fields inside decoded inner stream 03."""

from __future__ import annotations

from dataclasses import dataclass


PLAYER_STREAM_NUMBER = 3
# User-confirmed combined three-player contract edit (2026-10-17), not
# independent isolated field tests. Salary is uint16le in units of5000.
ACTIVE_CONTRACT_SALARY_OFFSET = 0x98
ACTIVE_CONTRACT_SALARY_MULTIPLIER = 5000
ACTIVE_CONTRACT_REMAINING_YEARS_OFFSET = 0x144
ACTIVE_CONTRACT_TYPE_OFFSET = 0x163
# Native user-labelled 1-way controls changed0->1 and displayed2-way.
# Reverse transition and other contexts have not been tested.
VERIFIED_CONTRACT_TYPE_VALUES = {0: "1-way", 1: "2-way"}
# Eleven official draft references match these fields; no isolated edit yet.
DRAFT_CANDIDATE_OFFSETS = {
    "draft_year_candidate": 0x14B,
    "draft_round_candidate": 0x149,
    "draft_overall_pick_candidate": 0x9C,
}
# Wladimir Ulitin's isolated 85 -> 76 edit displayed Russia (2026-10-17).
ACTIVE_NATIONALITY_OFFSET = 0x161
VERIFIED_NATIONALITY_VALUES = {76: "Russland"}
# Cross-player nationality matches with primary-source team references, not
# isolated in-game edit tests. Evidence: reports/nationality-mapping-20261017.*.
CROSS_PLAYER_NATIONALITY_VALUES = {
    0: "Kanada", 14: "USA", 66: "Daenemark", 67: "Finnland",
    68: "Norwegen", 69: "Schweden", 70: "Belarus", 74: "Lettland",
    75: "Litauen",
    76: "Russland", 78: "Oesterreich", 82: "Tschechien",
    83: "Grossbritannien", 84: "Frankreich", 85: "Deutschland",
    87: "Italien", 95: "Slowakei", 96: "Slowenien", 97: "Schweiz",
    98: "Australien",
}
# User-supplied countries matched to the named players' saved bytes.
USER_CONFIRMED_NATIONALITY_VALUES = {
    71: "Estland", 72: "Kasachstan", 77: "Ukraine", 79: "Belgien",
    80: "Bosnien",  # user 13.12.2026: Darius Sloan (only player with 80) shows Bosnia in-game
    81: "Kroatien", 86: "Ungarn", 89: "Niederlande", 91: "Polen",
    94: "Serbien", 108: "Israel", 109: "Japan",
    # Probe N1 (13.12.2026, user screenshots of the in-game flag, one unknown code per Quebec player):
    73: "Kirgisistan", 88: "Montenegro", 90: "Nordirland", 92: "Rumaenien", 93: "Schottland",
    99: "Bahamas", 100: "Brasilien", 101: "Brunei", 102: "Myanmar", 103: "China", 104: "Kolumbien",
    105: "DR Kongo", 106: "Fidschi", 107: "Indien", 110: "Liberia", 111: "Neuseeland",
    # Probe N2a (13.12.2026, screenshots); N2 with 112-126 together crashed, split probes follow.
    112: "Nigeria", 113: "Nordkorea", 114: "Philippinen", 115: "Puerto Rico", 116: "Singapur",
    117: "Suedafrika", 118: "Suedkorea", 119: "Tansania",
    # Probes N2b/N2d: the list ends at 119. Showing a player with 120 or 121 anywhere crashes the game,
    # so 120-126 must never be written (the editor only offers the named codes above).
    # Probe N3: sampled codes 1-13 and 15-65 show the USA flag in-game (no crash); not separate countries.
}
# User reports no assigned country for this observed value; not a country.
NATIONALITY_SPECIAL_VALUES = {127: "Kein Land zugeordnet"}
NATIONALITY_VALUES = {
    **CROSS_PLAYER_NATIONALITY_VALUES, **USER_CONFIRMED_NATIONALITY_VALUES,
    **VERIFIED_NATIONALITY_VALUES, **NATIONALITY_SPECIAL_VALUES,
}
# Bob's isolated +0x1D7 7 -> 8 probe displayed Power Forward (2026-10-16).
# These franchise values differ from custom-roster NXqo.QgFs values.
ACTIVE_PLAYER_TYPE_OFFSET = 0x1D7
# Type labels with their observed position context; do not assume every label
# is displayed identically for every position (see Bob's value-4 override).
VERIFIED_FRANCHISE_PLAYER_TYPE_VALUES = {
    1: "Defensiver Verteidiger",
    2: "Offensiver Verteidiger",
    3: "Vollstrecker",
    4: "2-Way-Verteidiger",
    5: "Grinder",
    6: "Motor",
    7: "Scharfschuetze", 8: "Power Forward", 9: "2-Way-Angriff",
    10: "Vollstrecker",
    11: "Stand-up",
    12: "Hybrid",
    13: "Butterfly",
    14: "Aus",
}
# User clarification, 2026-10-17: same displayed label, distinct position types.
FRANCHISE_PLAYER_TYPE_POSITION_CONTEXT = {3: "Verteidiger", 10: "Stuermer"}
# Bob's isolated value-4 edit displayed Motor; native defender Marc-Olivier
# Beaudry has value 4 and user-confirmed display 2-Way-Verteidiger.
BOB_PLAYER_TYPE_DISPLAY_OVERRIDES = {4: "Motor"}
# Isolated in-game probe confirmed Bob 0 -> 1 displays Franchise -> Elite.
# These two values have isolated edit validation; Panarin +0x1CD=2
# correlates with user-observed Top 6 Stuermer, without an isolated tier edit.
ACTIVE_POTENTIAL_RANGE_OFFSET = 0x1CD
VERIFIED_POTENTIAL_RANGE_VALUES = {0: "Franchise", 1: "Elite"}
# Bob's isolated probes: 0=Hoch, 1/2/3=Mitt., 4/5=Niedrig.
# Do not infer the displayed confidence for other ages/players from this test.
ACTIVE_POTENTIAL_ACCURACY_OFFSET = 0x1CA
VERIFIED_BOB_POTENTIAL_ACCURACY_VALUES = {0: "Hoch", 1: "Mitt.", 2: "Mitt.", 3: "Mitt.", 4: "Niedrig", 5: "Niedrig"}
FIRST_NAME_OFFSET = 0x28
FIRST_NAME_SIZE = 0x19
LAST_NAME_OFFSET = 0x41
# First name, last name, and nickname are consecutive 25-byte fields.  Earlier
# analysis treated the empty nickname area as part of the last-name padding,
# which rejected records whose nickname or trailing identifier was populated.
LAST_NAME_SIZE = 0x19
STRUCTURE_MARKER_OFFSETS = (0x74, 0x78, 0x7C)
JERSEY_OFFSET = 0x16C

# Matched against official NHL 25 ratings for multiple players.  The first
# in-game attribute round trip showed that these are a reference/start-value
# copy, not the active franchise values displayed by the player editor.
ATTRIBUTE_OFFSETS = {
    "overall": 0x1E5,
    "passing": 0x1E6,
    "speed": 0x1E9,
    "acceleration": 0x224,
    "deking": 0x228,
    "slap_shot_power": 0x231,
    "wrist_shot_power": 0x235,
}

# Active franchise values matched exactly against all 26 values visible in
# Bob's in-game overview and attributes screens. Wrist-shot power additionally
# has a write round trip: changing +0x223 from 90 to 91 displayed 91 in-game.
ACTIVE_ATTRIBUTE_OFFSETS = {
    "active_aggressiveness": 0x1B6,
    "active_agility": 0x1B7,
    "active_defensive_awareness": 0x1B8,
    "active_endurance": 0x1B9,
    "active_overall": 0x1BB,
    "active_passing": 0x1BC,
    "active_poise": 0x1BD,
    "active_speed": 0x1BF,
    "active_acceleration": 0x212,
    "active_balance": 0x213,
    "active_body_checking": 0x214,
    "active_durability": 0x215,
    "active_deking": 0x216,
    "active_discipline": 0x217,
    "active_faceoffs": 0x218,
    "active_fighting_skill": 0x219,
    "active_hand_eye": 0x21A,
    "active_offensive_awareness": 0x21B,
    "active_puck_control": 0x21C,
    "active_shot_blocking": 0x21D,
    "active_slap_shot_accuracy": 0x21E,
    "active_slap_shot_power": 0x21F,
    "active_stick_checking": 0x220,
    "active_strength": 0x221,
    "active_wrist_shot_accuracy": 0x222,
    "active_wrist_shot_power": 0x223,
}

# Legacy hypotheses, not established potential enums. The isolated +0x1AB
# test had no visible effect. +0x1AA=3 occurs in 808 records, inconsistent with
# identifying that value as Franchise. Neither reference-copy semantics nor
# a separate franchise/scouting record has been demonstrated.
POTENTIAL_CANDIDATE_OFFSETS = {
    "potential_range_candidate": 0x1AA,
    "potential_accuracy_candidate": 0x1AB,
}


@dataclass(frozen=True)
class PlayerRecord:
    offset: int
    city: str
    first_name: str
    last_name: str
    jersey: int
    preferred_jersey: int
    overall: int
    passing: int
    speed: int
    acceleration: int
    deking: int
    slap_shot_power: int
    wrist_shot_power: int
    active_aggressiveness: int
    active_agility: int
    active_defensive_awareness: int
    active_endurance: int
    active_overall: int
    active_passing: int
    active_poise: int
    active_speed: int
    active_acceleration: int
    active_balance: int
    active_body_checking: int
    active_durability: int
    active_deking: int
    active_discipline: int
    active_faceoffs: int
    active_fighting_skill: int
    active_hand_eye: int
    active_offensive_awareness: int
    active_puck_control: int
    active_shot_blocking: int
    active_slap_shot_accuracy: int
    active_slap_shot_power: int
    active_stick_checking: int
    active_strength: int
    active_wrist_shot_accuracy: int
    active_wrist_shot_power: int

    @property
    def adjacent_jersey(self) -> int:
        """Backward-compatible alias from before the field was identified."""
        return self.preferred_jersey

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


def _padded_ascii(data: bytes, offset: int, size: int, allow_empty: bool = False) -> str | None:
    field = data[offset:offset + size]
    if len(field) != size:
        return None
    terminator = field.find(0)
    if terminator < 0:
        return None
    raw = field[:terminator]
    if not raw and not allow_empty:
        return None
    if any(not 32 <= value < 127 for value in raw) or any(field[terminator:]):
        return None
    return raw.decode("ascii")


def find_player_records(stream: bytes) -> list[PlayerRecord]:
    """Find both known player-record variants by padded names and marker."""
    records: dict[int, PlayerRecord] = {}
    marker = b"\xff\xff\xff\xff"
    search = 0
    while True:
        marker_offset = stream.find(marker, search)
        if marker_offset < 0:
            return [records[offset] for offset in sorted(records)]
        for marker_relative_offset in STRUCTURE_MARKER_OFFSETS:
            record_offset = marker_offset - marker_relative_offset
            required_end = record_offset + max(ATTRIBUTE_OFFSETS.values())
            if record_offset < 0 or required_end >= len(stream):
                continue
            city = _padded_ascii(stream, record_offset, FIRST_NAME_OFFSET, allow_empty=True)
            first = _padded_ascii(stream, record_offset + FIRST_NAME_OFFSET, FIRST_NAME_SIZE)
            last = _padded_ascii(stream, record_offset + LAST_NAME_OFFSET, LAST_NAME_SIZE)
            if city is not None and first is not None and last is not None:
                jersey = stream[record_offset + JERSEY_OFFSET]
                preferred_jersey = stream[record_offset + JERSEY_OFFSET + 1]
                if jersey <= 99 and preferred_jersey <= 99:
                    records[record_offset] = PlayerRecord(
                        offset=record_offset,
                        city=city,
                        first_name=first,
                        last_name=last,
                        jersey=jersey,
                        preferred_jersey=preferred_jersey,
                        overall=stream[record_offset + ATTRIBUTE_OFFSETS["overall"]],
                        passing=stream[record_offset + ATTRIBUTE_OFFSETS["passing"]],
                        speed=stream[record_offset + ATTRIBUTE_OFFSETS["speed"]],
                        acceleration=stream[record_offset + ATTRIBUTE_OFFSETS["acceleration"]],
                        deking=stream[record_offset + ATTRIBUTE_OFFSETS["deking"]],
                        slap_shot_power=stream[record_offset + ATTRIBUTE_OFFSETS["slap_shot_power"]],
                        wrist_shot_power=stream[record_offset + ATTRIBUTE_OFFSETS["wrist_shot_power"]],
                        **{
                            name: stream[record_offset + relative_offset]
                            for name, relative_offset in ACTIVE_ATTRIBUTE_OFFSETS.items()
                        },
                    )
        search = marker_offset + 1


def find_unique_player(stream: bytes, first_name: str, last_name: str) -> PlayerRecord:
    matches = [
        record for record in find_player_records(stream)
        if record.first_name.casefold() == first_name.casefold()
        and record.last_name.casefold() == last_name.casefold()
    ]
    if len(matches) != 1:
        raise ValueError(
            f"expected one player named {first_name} {last_name}, found {len(matches)}"
        )
    return matches[0]

