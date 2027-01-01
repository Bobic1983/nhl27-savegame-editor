"""Independent LZ4 block encoding with an exact encoded-size target.

Used only as a fallback for a changed 64-KiB block. Frame headers, block
boundaries and checksums remain the responsibility of the frame patcher.
Terminal rules: https://github.com/lz4/lz4/blob/dev/doc/lz4_Block_format.md
"""

from __future__ import annotations

from bisect import bisect_left
import struct

from nhl_lz4 import (
    Lz4Error, _block_sequences, _encode_last_literals, _encode_sequence,
    decode_block, decode_frame, xxh32,
)


def _previous_matches(data: bytes) -> list[tuple[int, int]]:
    """Find exact longest earlier matches using suffix ranks and LCP minima."""
    size = len(data)
    if not size:
        return []
    suffixes = list(range(size))
    ranks = list(data)
    width = 1
    while width < size:
        keys = [(ranks[i], ranks[i + width] if i + width < size else -1) for i in range(size)]
        suffixes.sort(key=keys.__getitem__)
        new_ranks = [0] * size
        for index in range(1, size):
            prior, current = suffixes[index - 1:index + 1]
            new_ranks[current] = new_ranks[prior] + (keys[current] != keys[prior])
        ranks = new_ranks
        if ranks[suffixes[-1]] == size - 1:
            break
        width *= 2
    inverse = [0] * size
    for rank, position in enumerate(suffixes):
        inverse[position] = rank
    lcp = [0] * size
    length = 0
    for position in range(size):
        rank = inverse[position]
        if rank == 0:
            length = 0
            continue
        prior = suffixes[rank - 1]
        while position + length < size and prior + length < size and data[position + length] == data[prior + length]:
            length += 1
        lcp[rank] = length
        length = max(0, length - 1)
    base = 1 << (size - 1).bit_length()
    tree = [size] * (base * 2)
    tree[base:base + size] = lcp
    for index in range(base - 1, 0, -1):
        tree[index] = min(tree[index * 2], tree[index * 2 + 1])

    def common(left: int, right: int) -> int:
        left, right = sorted((left, right))
        left += base + 1
        right += base + 1
        result = size
        while left < right:
            if left & 1:
                result = min(result, tree[left])
                left += 1
            if right & 1:
                right -= 1
                result = min(result, tree[right])
            left //= 2
            right //= 2
        return result

    seen = []
    matches = []
    for position, rank in enumerate(inverse):
        index = bisect_left(seen, rank)
        best = (-1, 0)
        for neighbor in seen[max(0, index - 1):index + 1]:
            length = common(rank, neighbor)
            if length > best[1]:
                best = (suffixes[neighbor], length)
        matches.append(best)
        seen.insert(index, rank)
    return matches


_DENSE_CACHE: dict[bytes, bytes] = {}
_DENSE_CACHE_LIMIT = 256  # 64-KiB blocks: bounded to a few dozen MiB


def remember_dense(data: bytes, encoded: bytes) -> None:
    """Store a dense encoding computed elsewhere (e.g. in a worker process)."""
    if len(_DENSE_CACHE) >= _DENSE_CACHE_LIMIT:
        _DENSE_CACHE.pop(next(iter(_DENSE_CACHE)))
    _DENSE_CACHE[bytes(data)] = bytes(encoded)


def encode_block_dense(data: bytes) -> bytes:
    """Deterministic dense encoding, memoised by block content.

    The encoder is a pure function of its input, so returning a remembered
    result yields byte-identical output while avoiding repeated work (the
    export re-encodes the same unchanged blocks in several fallback steps).
    """
    key = bytes(data)
    cached = _DENSE_CACHE.get(key)
    if cached is None:
        cached = _encode_block_dense_uncached(key)
        remember_dense(key, cached)
    return cached


def _encode_block_dense_uncached(data: bytes) -> bytes:
    """Choose a low-cost parse while obeying LZ4's terminal literal rules."""
    if len(data) > 65536:
        raise ValueError("dense block encoder is limited to 64 KiB")
    matches = _previous_matches(data)
    infinity = len(data) * 2 + 1024
    costs = [infinity] * (len(data) + 1)
    costs[0] = 0
    previous = {}
    # Literal overhead is floor((length + 240) / 255). Keeping the best
    # anchor per residue lets each match start query all literal-run lengths
    # without scanning every previous decoded position.
    residue_costs = [infinity] * 255
    residue_anchors = [-1] * 255
    last_start = len(data) - 12
    for pos in range(max(0, last_start + 1)):
        if costs[pos] < infinity:
            residue = pos % 255
            anchor_cost = costs[pos] - pos - pos // 255
            if anchor_cost < residue_costs[residue]:
                residue_costs[residue] = anchor_cost
                residue_anchors[residue] = pos
        best_reference, best_length = matches[pos]
        maximum = len(data) - 5 - pos
        best_length = min(best_length, maximum)
        if best_reference < 0 or best_length < 4:
            continue
        quotient, residue = divmod(pos + 240, 255)
        low = min(range(residue + 1), key=residue_costs.__getitem__)
        best_residue = low
        adjusted_cost = residue_costs[low]
        if residue < 254:
            high = min(range(residue + 1, 255), key=residue_costs.__getitem__)
            if residue_costs[high] - 1 < adjusted_cost:
                best_residue = high
                adjusted_cost = residue_costs[high] - 1
        anchor = residue_anchors[best_residue]
        literal_cost = adjusted_cost + quotient + pos + 1
        lengths = set(range(4, min(best_length, 256) + 1))
        lengths.add(best_length)
        for length in lengths:
            end = pos + length
            cost = literal_cost + 2 + (length + 236) // 255
            if cost < costs[end]:
                costs[end] = cost
                previous[end] = (anchor, pos, best_reference, length)
    anchors = [0] + [a for a in previous if a <= len(data) - 5]
    final_anchor = min(
        anchors,
        key=lambda a: costs[a] + len(data) - a + 1 + (len(data) - a + 240) // 255,
    )
    chunks = [_encode_last_literals(data[final_anchor:])]
    anchor = final_anchor
    while anchor:
        prior, match_start, reference, length = previous[anchor]
        chunks.append(_encode_sequence(data[prior:match_start], match_start - reference, length))
        anchor = prior
    result = b"".join(reversed(chunks))
    if decode_block(result) != data:
        raise ValueError("dense LZ4 block encoding failed verification")
    return result


def encode_block_exact_size(data: bytes, target_size: int) -> bytes | None:
    """Encode a block, then trade matches for literals to reach a fixed size."""
    block = encode_block_dense(data)
    if len(block) > target_size:
        return None
    while len(block) < target_size:
        remaining = target_size - len(block)
        sequences = _block_sequences(block)
        chosen = None
        chosen_gain = 0
        for current, following in zip(sequences, sequences[1:]):
            if not current.has_match:
                continue
            literals_end = current.decoded_start + current.literal_length
            next_end = following.decoded_start + following.literal_length

            def append_following(literals: bytes) -> bytes:
                if following.has_match:
                    return _encode_sequence(literals, following.match_offset, following.match_length)
                return _encode_last_literals(literals)

            variants = [append_following(data[current.decoded_start:next_end])]
            # A shortened match gives its removed suffix to the following
            # literal run. Neither decoded positions nor future offsets move.
            limit = min(current.match_length - 4, remaining + 2)
            for moved in range(limit, 0, -1):
                variants.append(
                    _encode_sequence(
                        data[current.decoded_start:literals_end],
                        current.match_offset,
                        current.match_length - moved,
                    )
                    + append_following(data[current.decoded_end - moved:next_end])
                )
            old_length = following.encoded_end - current.encoded_start
            for variant in variants:
                gain = len(variant) - old_length
                if chosen_gain < gain <= remaining:
                    chosen = (current.encoded_start, following.encoded_end, variant)
                    chosen_gain = gain
            if chosen_gain == remaining:
                break
        if chosen is None:
            return None
        start, end, replacement = chosen
        block = block[:start] + replacement + block[end:]
    if len(block) != target_size or decode_block(block) != data:
        raise ValueError("exact-size LZ4 block verification failed")
    return block


def patch_frame_balanced_size(data: bytes, offset: int, expected: bytes, longer: bool = False) -> bytes:
    """Balance block sizes while retaining the frame's total encoded length.

    Decoded block sizes and frame boundaries stay fixed. Encoded sizes may
    shift between blocks; one changed block can borrow compression savings
    from another block whose decoded content remains identical.

    longer: expected may have another length; the last block takes the difference. The
    encoded length stays the same all the same.
    """
    original = decode_frame(data, offset)
    if len(expected) != len(original.decoded) and not longer:
        raise ValueError("decoded frame length must remain fixed")
    if not original.block_independent or original.block_checksum:
        raise Lz4Error("balanced patch requires independent blocks without block checksums")
    pos = offset + 4
    flg, bd = data[pos:pos + 2]
    pos += 2 + (8 if flg & 0x08 else 0) + (4 if flg & 0x01 else 0) + 1
    header_end = pos
    maximum = 1 << (8 + 2 * ((bd >> 4) & 7))
    blocks = []
    decoded_base = 0
    while True:
        raw_size = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        if raw_size == 0:
            break
        stored = bool(raw_size & 0x80000000)
        size = raw_size & 0x7FFFFFFF
        block = data[pos:pos + size]
        pos += size
        decoded = block if stored else decode_block(block)
        last = data[pos:pos + 4] == b"\0\0\0\0"
        wanted = expected[decoded_base:None if last else decoded_base + len(decoded)]
        if len(wanted) > maximum:
            raise Lz4Error("last block has no room for the additional bytes")
        if not wanted or not last and len(wanted) != len(decoded):
            raise Lz4Error("only the last block may get shorter")
        changed = wanted != decoded
        encoded = block
        if changed:
            if stored:
                encoded = wanted
            else:
                encoded = encode_block_exact_size(wanted, size)
                if encoded is None:
                    encoded = encode_block_dense(wanted)
                    if len(encoded) > maximum:
                        encoded, stored = wanted, True
        blocks.append({
            "size": size, "encoded": encoded, "stored": stored,
            "wanted": wanted, "changed": changed,
        })
        decoded_base += len(decoded)
    delta = sum(len(block["encoded"]) - block["size"] for block in blocks)
    if delta > 0:
        # Changed blocks come last: their encoding may still be looser than needed (31.12.2026).
        for block in sorted(blocks, key=lambda block: block["changed"]):
            if block["stored"]:
                continue
            dense = encode_block_dense(block["wanted"])
            savings = len(block["encoded"]) - len(dense)
            if savings <= 0:
                continue
            take = min(delta, savings)
            replacement = encode_block_exact_size(block["wanted"], len(block["encoded"]) - take)
            if replacement is None:
                continue
            block["encoded"] = replacement
            delta -= take
            if delta == 0:
                break
    if delta < 0:
        for block in blocks:
            if block["stored"]:
                continue
            addition = min(-delta, maximum - len(block["encoded"]))
            if addition <= 0:
                continue
            replacement = encode_block_exact_size(block["wanted"], len(block["encoded"]) + addition)
            if replacement is None:
                continue
            block["encoded"] = replacement
            delta += addition
            if delta == 0:
                break
    if delta != 0:
        raise Lz4Error(f"cannot balance LZ4 frame size; remaining difference {delta}")
    result = bytearray(data[offset:header_end])
    for block in blocks:
        encoded = block["encoded"]
        raw_size = len(encoded) | (0x80000000 if block["stored"] else 0)
        result.extend(struct.pack("<I", raw_size))
        result.extend(encoded)
    result.extend(b"\0\0\0\0")
    if original.content_checksum:
        result.extend(struct.pack("<I", xxh32(expected)))
    if len(result) != original.end - offset:
        raise Lz4Error("balanced frame size changed")
    patched = data[:offset] + bytes(result) + data[original.end:]
    check = decode_frame(patched, offset)
    if check.decoded != expected or check.end != original.end:
        raise Lz4Error("balanced frame readback failed")
    return patched
