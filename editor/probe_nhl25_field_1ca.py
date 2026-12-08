#!/usr/bin/env python3
"""Create an isolated +0x1CA potential-accuracy probe.

Bob's isolated tests show 0=Hoch, 1/2/3=Mitt., 4/5=Niedrig (2026-10-14).
All six observed values are mapped for Bob; Exakt context remains unresolved.
Franchise and all ratings stay fixed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from compare_nhl25_player import read_data
from nhl25_records import ACTIVE_ATTRIBUTE_OFFSETS, find_unique_player
from nhl_lz4 import _block_sequences, find_frames, patch_frame_decoded_same_size
from nhl_lz4_exact import patch_frame_balanced_size


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def validate_terminal_rules(data: bytes, frame) -> int:
    """Require the LZ4 terminal rules in every compressed block."""
    pos = frame.offset + 4
    flg = data[pos]
    pos += 3 + (8 if flg & 8 else 0) + (4 if flg & 1 else 0)
    checked = 0
    while True:
        raw_size = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        if raw_size == 0:
            return checked
        size = raw_size & 0x7FFFFFFF
        if not raw_size & 0x80000000:
            sequences = _block_sequences(data[pos:pos + size])
            last = sequences[-1]
            decoded_size = last.decoded_end
            if last.has_match or last.literal_length < min(5, decoded_size):
                raise ValueError("LZ4 block lacks required final literals")
            matches = [sequence for sequence in sequences if sequence.has_match]
            if matches:
                match_start = matches[-1].decoded_start + matches[-1].literal_length
                if match_start > decoded_size - 12:
                    raise ValueError("LZ4 final match starts too close to block end")
            checked += 1
        pos += size + (4 if flg & 0x10 else 0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--value", type=int, choices=(1, 2, 3, 4, 5), default=3,
                        help="target accuracy value; 0=Hoch, 1/2/3=Mitt., 4/5=Niedrig are verified for Bob")
    args = parser.parse_args()
    report_path = args.output.parent / "verification.json"
    if args.output.exists() or report_path.exists():
        parser.error("refusing to overwrite existing output or verification report")
    data = read_data(args.source)
    outer_frames = find_frames(data)
    if len(outer_frames) != 1:
        parser.error("expected exactly one outer frame")
    outer = outer_frames[0]
    inner = find_frames(outer.decoded)
    if len(inner) != 10:
        parser.error("expected exactly ten inner frames")
    player = find_unique_player(inner[3].decoded, "Bob", "Reischeld")
    if inner[3].decoded[player.offset + 0x1CD] != 0:
        parser.error("source must retain Bob's verified Franchise tier (0)")
    target = player.offset + 0x1CA
    if inner[3].decoded[target] != 0:
        parser.error("Bob's accuracy field is not the expected starting value 0 (Hoch)")
    if not all(inner[3].decoded[player.offset + off] == 99 for off in ACTIVE_ATTRIBUTE_OFFSETS.values()):
        parser.error("source does not contain all 26 of Bob's active ratings at 99")
    expected = bytearray(inner[3].decoded)
    expected[target] = args.value
    print(f"Patching inner player stream (+0x1CA: 0 -> {args.value}; Franchise unchanged)...", flush=True)
    payload = patch_frame_decoded_same_size(outer.decoded, inner[3].offset, bytes(expected))
    print("Inner stream verified; patching outer frame...", flush=True)
    patched = patch_frame_balanced_size(data, outer.offset, payload)
    verified_outer = find_frames(patched)
    if len(verified_outer) != 1:
        raise ValueError("outer frame count changed")
    verified = find_frames(verified_outer[0].decoded)
    if len(verified) != 10 or len(data) != len(patched):
        raise ValueError("stream count or DATA size changed")
    differences = []
    for index, (before, after) in enumerate(zip(inner, verified)):
        wanted = bytes(expected) if index == 3 else before.decoded
        if (before.offset, before.end) != (after.offset, after.end) or after.decoded != wanted:
            raise ValueError(f"collateral data or frame boundary changes in stream {index}")
        differences.append(sum(a != b for a, b in zip(before.decoded, after.decoded)))
    if differences != [0, 0, 0, 1, 0, 0, 0, 0, 0, 0]:
        raise ValueError("probe does not contain exactly one intended decoded change")
    if data[:outer.offset] != patched[:outer.offset] or data[outer.end:] != patched[outer.end:]:
        raise ValueError("data outside outer frame changed")
    if sha256(read_data(args.source)) != sha256(data):
        raise ValueError("source changed during processing")
    checked_blocks = validate_terminal_rules(patched, verified_outer[0])
    checked_blocks += sum(validate_terminal_rules(verified_outer[0].decoded, frame) for frame in verified)
    report = {
        "experimental": True,
        "in_game_test": "pending",
        "expected_display": "Mitt." if args.value in (1, 2, 3) else "Niedrig" if args.value in (4, 5) else "Accuracy label unknown; inspect in game",
        "field_semantics": "active potential accuracy; 0=Hoch, 1/2/3=Mitt., 4/5=Niedrig verified for Bob; Exakt context unresolved",
        "preserved_potential_class": "Franchise (+0x1CD=0)",
        "source": str(args.source),
        "source_data_sha256": sha256(data),
        "output_data_sha256": sha256(patched),
        "data_size": len(patched),
        "compressed_blocks_terminal_rules_checked": checked_blocks,
        "outer_encoding": "balanced block sizes; outer frame size and decoded block sizes unchanged",
        "player": player.full_name,
        "player_record_offset": hex(player.offset),
        "relative_offset": "0x1CA",
        "before": 0,
        "after": args.value,
        "decoded_byte_differences_per_stream": differences,
        "bob_active_ratings": {name: verified[3].decoded[player.offset + off] for name, off in ACTIVE_ATTRIBUTE_OFFSETS.items()},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as output:
        output.write(patched)
    if args.output.read_bytes() != patched:
        raise ValueError("output readback differs")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Created experimental probe: {args.output}", flush=True)
    print(f"DATA size: {len(patched)} (unchanged)", flush=True)
    print(f"SHA-256: {sha256(patched)}", flush=True)


if __name__ == "__main__":
    main()
