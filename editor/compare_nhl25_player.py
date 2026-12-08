#!/usr/bin/env python3
"""Compare one player's decoded record across two NHL 25 DATA files or ZIPs."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from nhl25_records import (
    ACTIVE_ATTRIBUTE_OFFSETS, ACTIVE_NATIONALITY_OFFSET, ACTIVE_PLAYER_TYPE_OFFSET, ATTRIBUTE_OFFSETS, JERSEY_OFFSET,
    PLAYER_STREAM_NUMBER, POTENTIAL_CANDIDATE_OFFSETS, find_unique_player,
    DRAFT_CANDIDATE_OFFSETS,
)
from nhl_lz4 import find_frames


KNOWN_FIELDS = {
    **{offset: name for name, offset in DRAFT_CANDIDATE_OFFSETS.items()},
    ACTIVE_NATIONALITY_OFFSET: "active_nationality",
    ACTIVE_PLAYER_TYPE_OFFSET: "active_player_type",
    JERSEY_OFFSET: "jersey",
    JERSEY_OFFSET + 1: "preferred_jersey",
    **{offset: f"reference_{name}" for name, offset in ATTRIBUTE_OFFSETS.items()},
    **{offset: name for name, offset in ACTIVE_ATTRIBUTE_OFFSETS.items()},
    **{offset: name for name, offset in POTENTIAL_CANDIDATE_OFFSETS.items()},
}


def read_data(path: Path) -> bytes:
    if path.suffix.casefold() == ".zip":
        with zipfile.ZipFile(path) as archive:
            return archive.read("DATA")
    return path.read_bytes()


def player_stream(path: Path) -> bytes:
    outer = find_frames(read_data(path))
    if len(outer) != 1:
        raise ValueError(f"{path}: expected one outer LZ4 frame, found {len(outer)}")
    inner = find_frames(outer[0].decoded)
    if len(inner) != 10:
        raise ValueError(f"{path}: expected ten inner LZ4 frames, found {len(inner)}")
    return inner[PLAYER_STREAM_NUMBER].decoded


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--first-name", default="Bob")
    parser.add_argument("--last-name", default="Reischeld")
    parser.add_argument(
        "--record-size", type=lambda value: int(value, 0), default=0x280,
        help="bytes to compare from the player-record start (default: 0x280)",
    )
    args = parser.parse_args()

    try:
        before_stream = player_stream(args.before)
        after_stream = player_stream(args.after)
        before_player = find_unique_player(before_stream, args.first_name, args.last_name)
        after_player = find_unique_player(after_stream, args.first_name, args.last_name)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        parser.error(str(error))

    changes = []
    for relative in range(args.record_size):
        before_offset = before_player.offset + relative
        after_offset = after_player.offset + relative
        if before_offset >= len(before_stream) or after_offset >= len(after_stream):
            break
        old = before_stream[before_offset]
        new = after_stream[after_offset]
        if old != new:
            changes.append((relative, old, new, KNOWN_FIELDS.get(relative, "unknown")))

    print(f"Player: {before_player.full_name}")
    print(f"Before record: 0x{before_player.offset:X}")
    print(f"After record:  0x{after_player.offset:X}")
    print(f"Changed bytes in first 0x{args.record_size:X} bytes: {len(changes)}")
    print("relative_offset,before,after,field")
    for relative, old, new, field in changes:
        print(f"0x{relative:X},{old},{new},{field}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
