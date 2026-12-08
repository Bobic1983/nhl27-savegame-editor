#!/usr/bin/env python3
"""Small dependency-free LZ4 frame reader for NHL save analysis.

This module is intentionally read-only.  It accepts a byte string, decodes one
LZ4 frame at a caller-provided offset, and reports the first byte after it.
Checksums are consumed but not validated because XXH32 is not part of Python's
standard library.
"""

from __future__ import annotations

from dataclasses import dataclass
import struct


LZ4_FRAME_MAGIC = b"\x04\x22\x4d\x18"


class Lz4Error(ValueError):
    """Raised when an input is not a supported, well-formed LZ4 frame."""


def _rotl32(value: int, count: int) -> int:
    return ((value << count) | (value >> (32 - count))) & 0xFFFFFFFF


def xxh32(data: bytes, seed: int = 0) -> int:
    """Return the standard XXH32 digest used by LZ4 frame checksums."""
    p1, p2, p3, p4, p5 = 0x9E3779B1, 0x85EBCA77, 0xC2B2AE3D, 0x27D4EB2F, 0x165667B1
    pos = 0
    if len(data) >= 16:
        v1 = (seed + p1 + p2) & 0xFFFFFFFF
        v2 = (seed + p2) & 0xFFFFFFFF
        v3 = seed & 0xFFFFFFFF
        v4 = (seed - p1) & 0xFFFFFFFF
        limit = len(data) - 16
        while pos <= limit:
            values = struct.unpack_from("<4I", data, pos)
            pos += 16
            accumulators = [v1, v2, v3, v4]
            for index, value in enumerate(values):
                accumulator = (accumulators[index] + value * p2) & 0xFFFFFFFF
                accumulators[index] = (_rotl32(accumulator, 13) * p1) & 0xFFFFFFFF
            v1, v2, v3, v4 = accumulators
        result = (_rotl32(v1, 1) + _rotl32(v2, 7) + _rotl32(v3, 12) + _rotl32(v4, 18)) & 0xFFFFFFFF
    else:
        result = (seed + p5) & 0xFFFFFFFF
    result = (result + len(data)) & 0xFFFFFFFF
    while pos + 4 <= len(data):
        value = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        result = (result + value * p3) & 0xFFFFFFFF
        result = (_rotl32(result, 17) * p4) & 0xFFFFFFFF
    while pos < len(data):
        result = (result + data[pos] * p5) & 0xFFFFFFFF
        pos += 1
        result = (_rotl32(result, 11) * p1) & 0xFFFFFFFF
    result ^= result >> 15
    result = (result * p2) & 0xFFFFFFFF
    result ^= result >> 13
    result = (result * p3) & 0xFFFFFFFF
    result ^= result >> 16
    return result & 0xFFFFFFFF


def _write_length(output: bytearray, extra: int) -> None:
    while extra >= 255:
        output.append(255)
        extra -= 255
    output.append(extra)


def encode_block(data: bytes) -> bytes:
    """Encode one independent raw LZ4 block with a simple greedy matcher."""
    if not data:
        return b""
    output = bytearray()
    table: dict[int, int] = {}
    anchor = 0
    pos = 0
    last_match_start = len(data) - 4
    while pos <= last_match_start:
        sequence = struct.unpack_from("<I", data, pos)[0]
        key = ((sequence * 2654435761) & 0xFFFFFFFF) >> 16
        reference = table.get(key, -1)
        table[key] = pos
        if (
            reference < 0 or pos - reference > 65535 or
            data[reference:reference + 4] != data[pos:pos + 4]
        ):
            pos += 1
            continue
        match_length = 4
        maximum = len(data) - pos
        while match_length < maximum and data[reference + match_length] == data[pos + match_length]:
            match_length += 1
        literal_length = pos - anchor
        token_pos = len(output)
        output.append(0)
        output[token_pos] = min(literal_length, 15) << 4 | min(match_length - 4, 15)
        if literal_length >= 15:
            _write_length(output, literal_length - 15)
        output.extend(data[anchor:pos])
        output.extend(struct.pack("<H", pos - reference))
        if match_length - 4 >= 15:
            _write_length(output, match_length - 19)
        pos += match_length
        anchor = pos
        # Seed positions near the new cursor to improve compression without
        # changing the already selected greedy match.
        for candidate in range(max(anchor - 3, 0), min(anchor, last_match_start + 1)):
            value = struct.unpack_from("<I", data, candidate)[0]
            table[((value * 2654435761) & 0xFFFFFFFF) >> 16] = candidate
    literal_length = len(data) - anchor
    token_pos = len(output)
    output.append(min(literal_length, 15) << 4)
    if literal_length >= 15:
        _write_length(output, literal_length - 15)
    output.extend(data[anchor:])
    return bytes(output)


def encode_frame(data: bytes, block_size: int = 65536) -> bytes:
    """Encode bytes as an independent-block LZ4 frame with content checksum."""
    size_codes = {65536: 4, 262144: 5, 1048576: 6, 4194304: 7}
    try:
        block_code = size_codes[block_size]
    except KeyError as error:
        raise ValueError("unsupported LZ4 frame block size") from error
    flg = 0x64  # Version 1, independent blocks, content checksum.
    bd = block_code << 4
    descriptor = bytes((flg, bd))
    output = bytearray(LZ4_FRAME_MAGIC + descriptor)
    output.append((xxh32(descriptor) >> 8) & 0xFF)
    for start in range(0, len(data), block_size):
        raw = data[start:start + block_size]
        compressed = encode_block(raw)
        if len(compressed) >= len(raw):
            output.extend(struct.pack("<I", len(raw) | 0x80000000))
            output.extend(raw)
        else:
            output.extend(struct.pack("<I", len(compressed)))
            output.extend(compressed)
    output.extend(b"\x00\x00\x00\x00")
    output.extend(struct.pack("<I", xxh32(data)))
    return bytes(output)


@dataclass(frozen=True)
class Lz4Frame:
    offset: int
    end: int
    decoded: bytes
    block_count: int
    content_size: int | None
    block_independent: bool
    block_checksum: bool
    content_checksum: bool
    block_sizes: tuple[int, ...] = ()  # decoded size of every block, in order


def _extended_length(data: bytes, pos: int, initial: int, limit: int) -> tuple[int, int]:
    length = initial
    if initial != limit:
        return length, pos
    while True:
        if pos >= len(data):
            raise Lz4Error("truncated extended length")
        value = data[pos]
        pos += 1
        length += value
        if value != 255:
            return length, pos


def decode_block(block: bytes, dictionary: bytes = b"") -> bytes:
    """Decode one raw LZ4 block, optionally using a preceding 64 KiB dictionary."""
    source = 0
    output = bytearray(dictionary[-65536:])
    prefix = len(output)
    while source < len(block):
        token = block[source]
        source += 1
        literal_length, source = _extended_length(block, source, token >> 4, 15)
        literal_end = source + literal_length
        if literal_end > len(block):
            raise Lz4Error("literal run exceeds block")
        output.extend(block[source:literal_end])
        source = literal_end
        if source == len(block):
            break
        if source + 2 > len(block):
            raise Lz4Error("truncated match offset")
        match_offset = struct.unpack_from("<H", block, source)[0]
        source += 2
        if match_offset == 0 or match_offset > len(output):
            raise Lz4Error("invalid match offset")
        match_length, source = _extended_length(block, source, token & 0x0F, 15)
        match_length += 4
        match_pos = len(output) - match_offset
        for _ in range(match_length):
            output.append(output[match_pos])
            match_pos += 1
    return bytes(output[prefix:])


def decode_block_with_origins(block: bytes, input_base: int = 0) -> tuple[bytes, list[int]]:
    """Decode a raw independent block and track each byte's compressed origin.

    Literal bytes point to their absolute source position. Match-produced bytes
    inherit the origin of the earlier output byte they copy.
    """
    source = 0
    output = bytearray()
    origins: list[int] = []
    while source < len(block):
        token = block[source]
        source += 1
        literal_length, source = _extended_length(block, source, token >> 4, 15)
        literal_end = source + literal_length
        if literal_end > len(block):
            raise Lz4Error("literal run exceeds block")
        output.extend(block[source:literal_end])
        origins.extend(range(input_base + source, input_base + literal_end))
        source = literal_end
        if source == len(block):
            break
        if source + 2 > len(block):
            raise Lz4Error("truncated match offset")
        match_offset = struct.unpack_from("<H", block, source)[0]
        source += 2
        if match_offset == 0 or match_offset > len(output):
            raise Lz4Error("invalid match offset")
        match_length, source = _extended_length(block, source, token & 0x0F, 15)
        match_length += 4
        match_pos = len(output) - match_offset
        for _ in range(match_length):
            output.append(output[match_pos])
            origins.append(origins[match_pos])
            match_pos += 1
    return bytes(output), origins


@dataclass(frozen=True)
class _BlockSequence:
    encoded_start: int
    encoded_end: int
    decoded_start: int
    decoded_end: int
    has_match: bool
    literal_length: int
    match_offset: int
    match_length: int


def _block_sequences(block: bytes) -> list[_BlockSequence]:
    """Return token and decoded boundaries for each sequence in a raw block."""
    source = 0
    decoded = bytearray()
    sequences = []
    while source < len(block):
        encoded_start = source
        decoded_start = len(decoded)
        token = block[source]
        source += 1
        literal_length, source = _extended_length(block, source, token >> 4, 15)
        decoded.extend(block[source:source + literal_length])
        source += literal_length
        has_match = source < len(block)
        match_offset = 0
        match_length = 0
        if has_match:
            match_offset = struct.unpack_from("<H", block, source)[0]
            source += 2
            match_length, source = _extended_length(block, source, token & 0x0F, 15)
            match_length += 4
            match_pos = len(decoded) - match_offset
            for _ in range(match_length):
                decoded.append(decoded[match_pos])
                match_pos += 1
        sequences.append(
            _BlockSequence(
                encoded_start, source, decoded_start, len(decoded), has_match,
                literal_length, match_offset, match_length,
            )
        )
    return sequences


def _length_bytes(extra: int) -> bytes:
    result = bytearray()
    _write_length(result, extra)
    return bytes(result)


def _encode_sequence(literals: bytes, match_offset: int, match_length: int) -> bytes:
    literal_length = len(literals)
    match_code = match_length - 4
    result = bytearray((min(literal_length, 15) << 4 | min(match_code, 15),))
    if literal_length >= 15:
        result.extend(_length_bytes(literal_length - 15))
    result.extend(literals)
    result.extend(struct.pack("<H", match_offset))
    if match_code >= 15:
        result.extend(_length_bytes(match_code - 15))
    return bytes(result)


def _encode_last_literals(literals: bytes) -> bytes:
    result = bytearray((min(len(literals), 15) << 4,))
    if len(literals) >= 15:
        result.extend(_length_bytes(len(literals) - 15))
    result.extend(literals)
    return bytes(result)


def _shrink_block_one(block: bytes, expected: bytes) -> bytes | None:
    """Save one encoded byte by extending a match into the next literal run."""
    sequences = _block_sequences(block)
    for index in range(len(sequences) - 1):
        current = sequences[index]
        following = sequences[index + 1]
        if not current.has_match or following.literal_length < 1:
            continue
        if not following.has_match and following.literal_length <= 5:
            continue
        if expected[current.decoded_end - current.match_offset] != expected[current.decoded_end]:
            continue
        current_literals_end = current.decoded_start + current.literal_length
        current_literals = expected[current.decoded_start:current_literals_end]
        rewritten_current = _encode_sequence(
            current_literals, current.match_offset, current.match_length + 1
        )
        following_literals_start = following.decoded_start + 1
        following_literals_end = following.decoded_start + following.literal_length
        following_literals = expected[following_literals_start:following_literals_end]
        if following.has_match:
            rewritten_following = _encode_sequence(
                following_literals, following.match_offset, following.match_length
            )
        else:
            rewritten_following = _encode_last_literals(following_literals)
        old_start = current.encoded_start
        old_end = following.encoded_end
        replacement = rewritten_current + rewritten_following
        if len(replacement) != old_end - old_start - 1:
            continue
        candidate = block[:old_start] + replacement + block[old_end:]
        if decode_block(candidate) == expected:
            return candidate
    return None


def _literalize_match_pair_same_size(
    block: bytes, expected: bytes, mismatch: int
) -> bytes | None:
    """Replace one shared match with literals and compensate in the same block.

    The next sequence retains its match, so boundaries in the rest of the
    block remain intact. Later matches may still copy the edited byte; the
    caller's first-mismatch loop verifies and repairs those separately.
    """
    sequences = _block_sequences(block)
    index = next(
        index for index, seq in enumerate(sequences)
        if seq.decoded_start <= mismatch < seq.decoded_end
    )
    if index + 1 >= len(sequences):
        return None
    current, following = sequences[index:index + 2]
    if not current.has_match:
        return None
    literals_end = following.decoded_start + following.literal_length
    literals = expected[current.decoded_start:literals_end]
    if following.has_match:
        replacement = _encode_sequence(
            literals, following.match_offset, following.match_length
        )
    else:
        replacement = _encode_last_literals(literals)
    old_size = following.encoded_end - current.encoded_start
    extra = len(replacement) - old_size
    if not 0 <= extra <= 32:
        return None
    candidate = (
        block[:current.encoded_start] + replacement + block[following.encoded_end:]
    )
    decoded = decode_block(candidate)
    if decoded[current.decoded_start:following.decoded_end] != expected[
        current.decoded_start:following.decoded_end
    ]:
        return None
    for _ in range(extra):
        candidate = _shrink_block_one(candidate, decoded)
        if candidate is None:
            return None
    if len(candidate) != len(block):
        raise Lz4Error("literal replacement compensation changed block size")
    return candidate


def _rewrite_block_region_same_size(
    block: bytes, expected: bytes, mismatch: int, size_delta: int = 0
) -> bytes | None:
    """Locally re-tokenize a block while retaining its exact encoded size."""
    sequences = _block_sequences(block)
    sequence_index = next(
        index
        for index, sequence in enumerate(sequences)
        if sequence.decoded_start <= mismatch < sequence.decoded_end
    )
    # Four-byte values provide all legal LZ4 match starts.  Keeping the most
    # recent candidates favors short offsets and makes the bounded search fast.
    positions: dict[bytes, list[int]] = {}
    for pos in range(max(0, len(expected) - 3)):
        positions.setdefault(expected[pos:pos + 4], []).append(pos)

    for radius in (2, 4, 8, 12, 20, 32, 48, 64, 96):
        start_index = max(0, sequence_index - radius)
        end_index = min(len(sequences) - 1, sequence_index + radius + 1)
        if start_index >= end_index:
            continue
        start_sequence = sequences[start_index]
        end_sequence = sequences[end_index]
        decoded_start = start_sequence.decoded_start
        decoded_end = end_sequence.decoded_start
        encoded_start = start_sequence.encoded_start
        encoded_end = end_sequence.encoded_start
        target_cost = encoded_end - encoded_start + size_delta
        if not decoded_start <= mismatch < decoded_end:
            continue
        # This is a local repair, not a whole-block recompressor. Dense state
        # searches over large zero runs otherwise take unbounded time.
        if decoded_end - decoded_start > 2048 or target_cost > 1024:
            continue

        # (decoded position, encoded size) -> preceding state and one sequence.
        states: dict[tuple[int, int], tuple[tuple[int, int] | None, bytes]] = {
            (decoded_start, 0): (None, b"")
        }
        costs_by_position: dict[int, list[int]] = {decoded_start: [0]}
        match_cache: dict[int, tuple[int, int] | None] = {}
        for decoded_pos in range(decoded_start, decoded_end):
            if len(states) > 10000:
                break
            active = costs_by_position.get(decoded_pos, ())
            if not active:
                continue
            maximum_literal = min(256, decoded_end - decoded_pos - 4)
            for literal_length in range(maximum_literal + 1):
                match_start = decoded_pos + literal_length
                cached_match = match_cache.get(match_start, False)
                if cached_match is False:
                    key = expected[match_start:match_start + 4]
                    candidates = [
                        candidate
                        for candidate in reversed(positions.get(key, ()))
                        if max(0, match_start - 65535) <= candidate < match_start
                    ]
                    best = None
                    for candidate in candidates:
                        candidate_length = 4
                        while (
                            candidate_length < decoded_end - match_start
                            and expected[candidate + candidate_length]
                            == expected[match_start + candidate_length]
                        ):
                            candidate_length += 1
                        if best is None or candidate_length > best[1]:
                            best = (candidate, candidate_length)
                            if candidate_length == decoded_end - match_start:
                                break
                    match_cache[match_start] = best
                    cached_match = best
                if cached_match is None:
                    continue
                reference, maximum_match = cached_match
                if maximum_match < 4:
                    continue
                literals = expected[decoded_pos:match_start]
                for match_length in range(4, maximum_match + 1):
                    encoded = _encode_sequence(
                        literals, match_start - reference, match_length
                    )
                    new_pos = match_start + match_length
                    for cost in active:
                        new_cost = cost + len(encoded)
                        state = (new_pos, new_cost)
                        if new_cost <= target_cost and state not in states:
                            states[state] = ((decoded_pos, cost), encoded)
                            costs_by_position.setdefault(new_pos, []).append(new_cost)

        final = (decoded_end, target_cost)
        if final not in states:
            continue
        chunks = []
        state = final
        while states[state][0] is not None:
            previous, encoded = states[state]
            chunks.append(encoded)
            state = previous
        replacement = b"".join(reversed(chunks))
        if len(replacement) != target_cost:
            raise Lz4Error("internal same-size region encoding error")
        candidate_block = block[:encoded_start] + replacement + block[encoded_end:]
        if len(candidate_block) != len(block) + size_delta:
            raise Lz4Error("local LZ4 rewrite has an unexpected block size")
        decoded = decode_block(candidate_block)
        if decoded[decoded_start:decoded_end] != expected[decoded_start:decoded_end]:
            difference = next(
                index
                for index, (actual, wanted) in enumerate(
                    zip(
                        decoded[decoded_start:decoded_end],
                        expected[decoded_start:decoded_end],
                    )
                )
                if actual != wanted
            )
            raise Lz4Error(
                "local LZ4 rewrite verification failed at decoded offset "
                f"{decoded_start + difference:#x}"
            )
        return candidate_block
    return None


def trace_frame_origins(data: bytes, offset: int, output_offsets: list[int]) -> dict[int, int]:
    """Map selected decoded offsets to absolute literal bytes in a frame."""
    requested = set(output_offsets)
    if any(value < 0 for value in requested):
        raise ValueError("output offsets must be non-negative")
    if data[offset:offset + 4] != LZ4_FRAME_MAGIC:
        raise Lz4Error("LZ4 frame magic not found at requested offset")
    pos = offset + 4
    flg, bd = data[pos], data[pos + 1]
    pos += 2
    if flg >> 6 != 1 or not (flg & 0x20):
        raise Lz4Error("origin tracing requires a version-1 independent-block frame")
    if flg & 0x08:
        pos += 8
    if flg & 0x01:
        pos += 4
    pos += 1
    decoded_base = 0
    found: dict[int, int] = {}
    while True:
        raw_size = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        if raw_size == 0:
            break
        uncompressed = bool(raw_size & 0x80000000)
        block_size = raw_size & 0x7FFFFFFF
        block_start = pos
        block = data[pos:pos + block_size]
        pos += block_size
        if uncompressed:
            decoded = block
            origins = list(range(block_start, block_start + block_size))
        else:
            decoded, origins = decode_block_with_origins(block, block_start)
        for wanted in requested:
            relative = wanted - decoded_base
            if 0 <= relative < len(decoded):
                found[wanted] = origins[relative]
        decoded_base += len(decoded)
        if flg & 0x10:
            pos += 4
    missing = requested - set(found)
    if missing:
        raise Lz4Error(f"decoded offsets outside frame: {sorted(missing)}")
    return found


def patch_frame_decoded_same_size(
    data: bytes, offset: int, expected_decoded: bytes
) -> bytes:
    """Change decoded bytes by redirecting LZ4 matches without resizing a frame.

    A changed literal may feed multiple later matches.  The routine repeatedly
    compares the decoded result with *expected_decoded* and redirects each
    affected match to an earlier byte-identical sequence.  It fails closed if
    no same-size representation is available.
    """
    original = decode_frame(data, offset)
    if len(expected_decoded) != len(original.decoded):
        raise ValueError("same-size frame patch requires unchanged decoded length")
    if not original.block_independent:
        raise Lz4Error("same-size frame patch requires independent LZ4 blocks")
    if original.block_checksum:
        raise Lz4Error("same-size frame patch does not support block checksums")
    working = bytearray(data)
    maximum_iterations = max(64, sum(a != b for a, b in zip(original.decoded, expected_decoded)) * 64)

    for _ in range(maximum_iterations):
        current = decode_frame(working, offset, validate_checksums=False).decoded
        mismatch = next(
            (index for index, (actual, wanted) in enumerate(zip(current, expected_decoded))
             if actual != wanted),
            None,
        )
        if mismatch is None:
            if original.content_checksum:
                working[original.end - 4:original.end] = struct.pack(
                    "<I", xxh32(expected_decoded)
                )
            verified = decode_frame(working, offset).decoded
            if verified != expected_decoded:
                raise Lz4Error("same-size frame patch verification failed")
            if len(working) != len(data):
                raise Lz4Error("same-size frame patch changed encoded length")
            return bytes(working)

        pos = offset + 4
        flg = working[pos]
        pos += 2
        if flg & 0x08:
            pos += 8
        if flg & 0x01:
            pos += 4
        pos += 1
        decoded_base = 0
        changed = False
        while True:
            raw_size = struct.unpack_from("<I", working, pos)[0]
            pos += 4
            if raw_size == 0:
                break
            uncompressed = bool(raw_size & 0x80000000)
            block_size = raw_size & 0x7FFFFFFF
            block_start = pos
            block = bytes(working[pos:pos + block_size])
            pos += block_size
            decoded = block if uncompressed else decode_block(block)
            if decoded_base <= mismatch < decoded_base + len(decoded):
                relative = mismatch - decoded_base
                if uncompressed:
                    working[block_start + relative] = expected_decoded[mismatch]
                    changed = True
                    break

                source = 0
                output = bytearray()
                while source < len(block):
                    token = block[source]
                    source += 1
                    literal_length, source = _extended_length(
                        block, source, token >> 4, 15
                    )
                    literal_start = source
                    output_start = len(output)
                    output.extend(block[source:source + literal_length])
                    source += literal_length
                    if output_start <= relative < len(output):
                        working[
                            block_start + literal_start + relative - output_start
                        ] = expected_decoded[mismatch]
                        changed = True
                        break
                    if source == len(block):
                        break
                    offset_position = source
                    match_offset = struct.unpack_from("<H", block, source)[0]
                    source += 2
                    match_length, source = _extended_length(
                        block, source, token & 0x0F, 15
                    )
                    match_length += 4
                    match_start = len(output)
                    match_source = match_start - match_offset
                    for _match_index in range(match_length):
                        output.append(output[match_source])
                        match_source += 1
                    if match_start <= relative < len(output):
                        global_start = decoded_base + match_start
                        desired = expected_decoded[
                            global_start:global_start + match_length
                        ]
                        earliest = max(0, match_start - 65535)
                        replacement = bytes(output[:match_start]).rfind(
                            desired, earliest
                        )
                        if replacement < 0:
                            expected_block = expected_decoded[
                                decoded_base:decoded_base + len(decoded)
                            ]
                            rewritten = _literalize_match_pair_same_size(
                                block, expected_block, relative
                            )
                            if rewritten is None and len(expected_block) <= 65536:
                                # Reparse only this block, retaining its exact
                                # encoded size and every frame/block boundary.
                                from nhl_lz4_exact import encode_block_exact_size
                                rewritten = encode_block_exact_size(
                                    expected_block, block_size
                                )
                            if rewritten is None:
                                rewritten = _rewrite_block_region_same_size(
                                    block, expected_block, relative
                                )
                            if rewritten is None:
                                for size_delta in range(1, 17):
                                    grown = _rewrite_block_region_same_size(
                                        block, expected_block, relative, size_delta
                                    )
                                    if grown is None:
                                        continue
                                    compensated = grown
                                    for _ in range(size_delta):
                                        compensated = _shrink_block_one(
                                            compensated, expected_block
                                        )
                                        if compensated is None:
                                            break
                                    if compensated is not None:
                                        rewritten = compensated
                                        break
                            if rewritten is None:
                                preshrunk = block
                                for size_delta in range(1, 17):
                                    preshrunk = _shrink_block_one(
                                        preshrunk, decoded
                                    )
                                    if preshrunk is None:
                                        break
                                    grown = _rewrite_block_region_same_size(
                                        preshrunk,
                                        expected_block,
                                        relative,
                                        size_delta,
                                    )
                                    if grown is not None and len(grown) == block_size:
                                        rewritten = grown
                                        break
                            if rewritten is None:
                                raise Lz4Error(
                                    "no same-size LZ4 representation for requested edit "
                                    f"(decoded offset {global_start:#x}, match length "
                                    f"{match_length}, mismatch {mismatch:#x})"
                                )
                            working[block_start:block_start + block_size] = rewritten
                            changed = True
                            break
                        struct.pack_into(
                            "<H", working, block_start + offset_position,
                            match_start - replacement,
                        )
                        changed = True
                        break
                break
            decoded_base += len(decoded)
            if flg & 0x10:
                pos += 4
        if not changed:
            raise Lz4Error("failed to locate mismatched decoded byte in frame")
    raise Lz4Error("same-size LZ4 patch did not converge")


def decode_frame(data: bytes, offset: int = 0, validate_checksums: bool = True) -> Lz4Frame:
    """Decode one standard LZ4 frame beginning at *offset*."""
    if data[offset:offset + 4] != LZ4_FRAME_MAGIC:
        raise Lz4Error("LZ4 frame magic not found at requested offset")
    pos = offset + 4
    if pos + 3 > len(data):
        raise Lz4Error("truncated frame header")
    descriptor_start = pos
    flg, bd = data[pos], data[pos + 1]
    pos += 2
    if flg >> 6 != 1:
        raise Lz4Error("unsupported LZ4 frame version")
    if flg & 0x02:
        raise Lz4Error("reserved FLG bit is set")
    block_code = (bd >> 4) & 0x07
    if block_code not in (4, 5, 6, 7) or bd & 0x8F:
        raise Lz4Error("invalid block descriptor")
    block_independent = bool(flg & 0x20)
    block_checksum = bool(flg & 0x10)
    has_content_size = bool(flg & 0x08)
    content_checksum = bool(flg & 0x04)
    has_dictionary_id = bool(flg & 0x01)
    content_size = None
    if has_content_size:
        if pos + 8 > len(data):
            raise Lz4Error("truncated content size")
        content_size = struct.unpack_from("<Q", data, pos)[0]
        pos += 8
    if has_dictionary_id:
        if pos + 4 > len(data):
            raise Lz4Error("truncated dictionary id")
        pos += 4
    descriptor_end = pos
    header_checksum = data[pos]
    pos += 1
    if validate_checksums and header_checksum != ((xxh32(data[descriptor_start:descriptor_end]) >> 8) & 0xFF):
        raise Lz4Error("invalid frame header checksum")
    output = bytearray()
    blocks = 0
    sizes = []
    max_block_size = 1 << (8 + 2 * block_code)
    while True:
        if pos + 4 > len(data):
            raise Lz4Error("truncated block size")
        raw_size = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        if raw_size == 0:
            break
        uncompressed = bool(raw_size & 0x80000000)
        block_size = raw_size & 0x7FFFFFFF
        if block_size == 0 or block_size > max_block_size or pos + block_size > len(data):
            raise Lz4Error("invalid or truncated block")
        block = data[pos:pos + block_size]
        pos += block_size
        if uncompressed:
            decoded = block
        else:
            dictionary = b"" if block_independent else bytes(output[-65536:])
            decoded = decode_block(block, dictionary)
        output.extend(decoded)
        sizes.append(len(decoded))
        blocks += 1
        if block_checksum:
            if pos + 4 > len(data):
                raise Lz4Error("truncated block checksum")
            expected = struct.unpack_from("<I", data, pos)[0]
            if validate_checksums and expected != xxh32(block):
                raise Lz4Error("invalid block checksum")
            pos += 4
    if content_checksum:
        if pos + 4 > len(data):
            raise Lz4Error("truncated content checksum")
        expected = struct.unpack_from("<I", data, pos)[0]
        if validate_checksums and expected != xxh32(bytes(output)):
            raise Lz4Error("invalid content checksum")
        pos += 4
    if content_size is not None and len(output) != content_size:
        raise Lz4Error(
            f"decoded size mismatch: expected {content_size}, got {len(output)}"
        )
    return Lz4Frame(
        offset=offset,
        end=pos,
        decoded=bytes(output),
        block_count=blocks,
        content_size=content_size,
        block_independent=block_independent,
        block_checksum=block_checksum,
        content_checksum=content_checksum,
        block_sizes=tuple(sizes),
    )


def find_frames(data: bytes) -> list[Lz4Frame]:
    """Return every candidate magic that parses as a complete LZ4 frame."""
    frames: list[Lz4Frame] = []
    start = 0
    while True:
        offset = data.find(LZ4_FRAME_MAGIC, start)
        if offset < 0:
            return frames
        try:
            frame = decode_frame(data, offset)
        except Lz4Error:
            start = offset + 1
            continue
        frames.append(frame)
        start = frame.end

