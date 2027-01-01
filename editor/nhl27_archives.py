"""Reads the archives of the installed game: directories (.toc) and data files (.cas) (26.12.2026). Never writes.

Layout as measured on NHL 27 (PPSA34063):
  toc     big endian, 15 words at the start; files under Patch have a signature block of 0x22C bytes in front. Bundle
          table: 16 bytes each {bit position of the name, size, 64-bit place}. The names are packed with a prefix code; its
          tree and the packed bits are in the toc as well. Chunk table: 16 bytes each {layer, package and file, place, size}.
  bundle  nine words, then {place, size} per file; a set flag puts {layer, package and file} in front of an entry, the
          following entries stay in that file. The first file of a bundle is its manifest (little endian).
  cas     blocks of {size when unpacked, kind, stored size} + bytes. Everything the editor needs is stored unpacked
          (checked on all 22,064 pictures and all lists); zlib comes with Python, any other kind is refused.
Files are opened for each access only, so that a mod or an update can replace them while the editor runs.
"""
import struct
import zlib
from pathlib import Path
from typing import NamedTuple

TOC, SIGNED, SIGNATURE = 0x3C, 0x00D1CE01, 0x22C
MANIFEST = 0x9D798ED6
FIRST_PACKAGE, PACKAGES = 0x1B4, 8
STORED, ZLIB = 0x00, 0x02


class Place(NamedTuple):
    """Where a file of the game is."""
    archive: str        # path below the game folder
    start: int
    size: int


class Manifest(NamedTuple):
    ebx: list           # names
    res: list           # (name, type)
    chunks: list        # ids, 16 bytes as stored


def place(layer, archive, start, size):
    package, number = archive >> 16, archive & 0xFFFF
    if not FIRST_PACKAGE-4 <= package < FIRST_PACKAGE+12:
        raise ValueError(f'unbekanntes Archiv {package:X}')
    return Place(f"{'Patch' if layer >> 16 & 1 else 'Data'}/Ps5/superbundlelayout/"
                 f'nhl_installpackage_{(package-FIRST_PACKAGE) % PACKAGES:02d}/cas_{number:02d}.cas', start, size)


def _file(path):
    """A path, or a packed file that is used like one (nhl27_packed)."""
    return path if hasattr(path, 'open') else Path(path)


def piece(path, start, size):
    """These bytes of a file, all of them or an error."""
    with _file(path).open('rb') as file:
        file.seek(start)
        data = file.read(size)
    if len(data) != size:
        raise ValueError(f'{_file(path).name}: Datei zu kurz')
    return data


# ---------------------------------------------------------------- toc
def _head(path):
    """(place of the header in the file, its words)"""
    with _file(path).open('rb') as file:
        base = SIGNATURE if file.read(4) == SIGNED.to_bytes(4, 'big') else 0
        file.seek(base)
        data = file.read(60)
    if len(data) != 60 or int.from_bytes(data[:4], 'big') != TOC:
        raise ValueError(f'{_file(path).name}: unbekanntes Verzeichnis')
    return base, struct.unpack('>15I', data)


def chunks(path):
    """Places of the loose files of this directory, by index."""
    base, words = _head(path)
    count, start, end = words[5], words[6], words[8]
    if not count or end-start != 16*count:
        raise ValueError(f'{_file(path).name}: unbekannte Dateitabelle')
    return [place(*entry) for entry in struct.iter_unpack('>4I', piece(path, base+start, 16*count))]


def bundles(path):
    """[(name, place in the toc)] of all bundles of this directory."""
    base, words = _head(path)
    table, count, bits, length, tree_size, tree_at = words[1], words[2], words[8], words[12], words[13], words[14]
    if count and (tree_size < 2 or tree_size % 2):
        raise ValueError(f'{_file(path).name}: unbekannte Namenstabelle')
    packed = struct.unpack(f'>{length}I', piece(path, base+bits, 4*length))
    tree = struct.unpack(f'>{tree_size}i', piece(path, base+tree_at, 4*tree_size))
    result = []
    for bit, _, at in struct.iter_unpack('>IIQ', piece(path, base+table, 16*count)):
        try:
            name = _name(packed, tree, bit)
        except (IndexError, ValueError):
            name = ''
        result.append((name, base+at))
    return result


def _name(packed, tree, bit):
    """Follow the tree from its root bit by bit; a negative entry is a letter (-1 = end of the name)."""
    root = at = len(tree)-2
    text = []
    while True:
        node = tree[at+(packed[bit >> 5] >> (bit & 31) & 1)]
        bit += 1
        if node >= 0:
            at = 2*node
        elif node == -1:
            return ''.join(text)
        else:
            text.append(chr(-1-node))
            at = root


def files(path, at):
    """Places of the files of the bundle at this place of the toc; the first one is the manifest."""
    with _file(path).open('rb') as file:
        file.seek(at)
        head = file.read(36)
        if len(head) != 36:
            raise ValueError(f'{_file(path).name}: Datei zu kurz')
        _, _, flags_at, count, start = struct.unpack_from('>5I', head)
        if start < 36 or flags_at < start+8*count or flags_at > start+16*count:
            raise ValueError(f'{_file(path).name}: unbekannter Bundle-Aufbau')
        file.seek(at+start)
        table = file.read(flags_at-start)
        file.seek(at+flags_at)
        flags = file.read(count)
    if len(flags) != count or len(table) != 8*(count+sum(map(bool, flags))) or count and not flags[0]:
        raise ValueError(f'{_file(path).name}: unbekannter Bundle-Aufbau')
    result, position, source = [], 0, None
    for flag in flags:
        if flag:
            source = struct.unpack_from('>2I', table, position)
            position += 8
        result.append(place(*source, *struct.unpack_from('>2I', table, position)))
        position += 8
    return result


# ---------------------------------------------------------------- contents
def unpack(data):
    """Contents of a file made of blocks."""
    result, at = [], 0
    while at < len(data):
        if len(data)-at < 8:
            raise ValueError('Block unvollständig')
        size, kind, high, low = struct.unpack_from('>IBBH', data, at)
        size, kind, stored = size & 0xFFFFFF, kind & 0x7F, (high & 0x0F) << 16 | low
        block = data[at+8:at+8+stored]
        if len(block) != stored:
            raise ValueError('Block unvollständig')
        if kind == ZLIB:
            try:
                block = zlib.decompress(block)
            except zlib.error as error:
                raise ValueError(f'Block beschädigt: {error}') from None
        elif kind != STORED:
            raise ValueError(f'Kompression {kind:X} wird nicht unterstützt')
        if len(block) != size:
            raise ValueError('Block mit falscher Länge')
        result.append(block)
        at += 8+stored
    return b''.join(result)


def manifest(data):
    """Names of the files of a bundle, in the order of files()[1:]: ebx, res, chunks."""
    if len(data) < 36 or int.from_bytes(data[4:8], 'little') != MANIFEST:
        raise ValueError('unbekanntes Bundle')
    total, ebx, res, chunk, strings = struct.unpack_from('<5I', data, 8)
    at = 36+20*total                # a hash of 20 bytes for each file
    if total != ebx+res+chunk or at+8*(ebx+res)+28*res+24*chunk > len(data):
        raise ValueError('unbekanntes Bundle')

    def text(offset):
        start = 4+strings+offset
        return data[start:data.index(b'\0', start)].decode('utf-8', 'replace')
    names = [text(offset) for offset, _ in struct.iter_unpack('<2I', data[at:at+8*(ebx+res)])]
    at += 8*(ebx+res)
    types = struct.unpack_from(f'<{res}I', data, at)
    at += 28*res                    # type, 16 bytes, id of 8 bytes
    return Manifest(names[:ebx], list(zip(names[ebx:], types)), [data[at+24*i:at+24*i+16] for i in range(chunk)])
