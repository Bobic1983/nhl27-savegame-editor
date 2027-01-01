"""Game folders whose files are packed (01.01.2027, report of a user of 1.3.1: the right eboot.bin was refused). Only reads.

Such a folder keeps its directories, but the files are inside ampr_zstd-000.pak, -001.pak and so on. Faceoff plays from it as it is. The
layout was taken from the description in the source of Faceoff (pakOverlay.cpp). All numbers are little endian:
  ampr_zstd.index  "AMPRZPK1", at 0x14 number of paks, 0x28 of files, 0x30 of chunks, 0x38 place of the file table, 0x40 of the chunk table
                   file:  FNV-1a (64 bit) of the path ("Data/Ps5/ui.toc"), size, first chunk, 12 more bytes
                   chunk: bit 62 = packed with zstd, bits 44-61 stored size - 1, bits 32-43 number of the pak, bits 0-31 place in it
  ampr_emu.index   "AMPRIDX3", the names of all files ("/app0/Data/Ps5/ui.toc")
A chunk holds 256 KiB of its file, the last one the rest. Files that are on the disk as well come first, as in Faceoff.
"""
import functools
import struct
from pathlib import Path
from types import SimpleNamespace

INDEX, NAMES, ROOT = 'ampr_zstd.index', 'ampr_emu.index', '/app0/'
CHUNK = 0x40000
KEPT = 96               # unpacked chunks in memory, 24 MB


def _unpack(data, size):
    try:
        import zstandard
    except ImportError:
        raise ValueError('Dieser Spielordner ist gepackt. Zum Lesen fehlt das Python-Paket „zstandard“.') from None
    try:
        return zstandard.ZstdDecompressor().decompress(data, max_output_size=size, allow_extra_data=False)
    except zstandard.ZstdError as error:
        raise ValueError(f'Block beschädigt: {error}') from None


def _hash(text):
    value = 14695981039346656037
    for byte in text.encode('utf-8'):
        value = (value ^ byte)*1099511628211 & 0xFFFFFFFFFFFFFFFF
    return value


def _names(path):
    """Paths of the files in the folder, [] without this list."""
    try:
        data = path.read_bytes()
    except OSError:
        return []
    if data[:8] != b'AMPRIDX3' or len(data) < 0x30:
        return []
    entry, count = struct.unpack_from('<IQ', data, 0x0C)
    text = 0x30+entry*count
    if entry < 8 or text > len(data):
        return []
    found = []
    for at in range(0x30, text, entry):
        start, length = struct.unpack_from('<2I', data, at)
        name = data[text+start:text+start+length].decode('utf-8', 'replace')
        if name.startswith(ROOT):
            found.append(name[len(ROOT):])
    return found


class Packed:
    """The packed files of one game folder."""

    def __init__(self, folder):
        self.folder, self.time = folder, (folder/INDEX).stat().st_mtime
        data = (folder/INDEX).read_bytes()
        if len(data) < 0x80 or data[:8] != b'AMPRZPK1':
            raise ValueError(f'{INDEX}: unbekanntes Verzeichnis')
        files, self.count, at, self.chunks = struct.unpack_from('<4Q', data, 0x28)
        if at+32*files > len(data) or self.chunks+8*self.count > len(data):
            raise ValueError(f'{INDEX}: unbekanntes Verzeichnis')
        self.data = data
        self.files = {number: (size, first) for number, size, first in struct.iter_unpack('<QQI12x', data[at:at+32*files])}
        self.names = {name.lower(): name for name in _names(folder/NAMES)}      # Windows does not care about capitals, the numbers do
        self.chunk = functools.lru_cache(maxsize=KEPT)(self.chunk)

    def find(self, name):
        """(size, first chunk) of a file, or None."""
        return self.files.get(_hash(self.names.get(name.lower(), name)))

    def chunk(self, number, size):
        """Contents of a chunk that has to hold at least so many bytes."""
        if number >= self.count:
            raise ValueError(f'{INDEX}: unbekanntes Verzeichnis')
        word, = struct.unpack_from('<Q', self.data, self.chunks+8*number)
        pak, stored = self.folder/f'ampr_zstd-{word >> 32 & 0xFFF:03d}.pak', (word >> 44 & 0x3FFFF)+1
        try:
            with pak.open('rb') as file:
                file.seek(word & 0xFFFFFFFF)
                data = file.read(stored)
        except FileNotFoundError:
            raise ValueError(f'{pak.name} fehlt im Spielordner') from None
        if len(data) != stored:
            raise ValueError(f'{pak.name}: Datei zu kurz')
        if word >> 62 & 1:
            data = _unpack(data, CHUNK)
        if len(data) < size:
            raise ValueError('Block mit falscher Länge')
        return data


class PackedFile:
    """One packed file, used like a pathlib.Path that is opened for reading."""

    def __init__(self, packed, name, size, first):
        self.packed, self.path, self.size, self.first, self.at = packed, name, size, first, 0
        self.name = name.rpartition('/')[2]

    def stat(self):
        return SimpleNamespace(st_size=self.size, st_mtime=self.packed.time)

    def open(self, mode='rb'):
        if mode != 'rb':
            raise ValueError('Gepackte Spieldateien werden nur gelesen.')
        return PackedFile(self.packed, self.path, self.size, self.first)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def seek(self, at):
        self.at = at

    def read(self, size):
        """Like a file: less than asked for at its end."""
        end, parts = min(self.at+size, self.size), []
        while self.at < end:
            number, start = divmod(self.at, CHUNK)
            data = self.packed.chunk(self.first+number, min(CHUNK, self.size-number*CHUNK))
            part = data[start:min(CHUNK, end-number*CHUNK)]
            parts.append(part)
            self.at += len(part)
        return b''.join(parts)


@functools.lru_cache(maxsize=2)
def _load(folder, time, size):
    return Packed(Path(folder))


def packed(folder):
    """Packed files of this game folder, or None when it has no index of them. ValueError for an index that is not understood."""
    try:
        stat = (Path(folder)/INDEX).stat()
    except OSError:
        return None
    return _load(str(folder), stat.st_mtime_ns, stat.st_size)


def locate(folder, name):
    """A file of the game to open: from the disk, otherwise packed. None when there is no such file."""
    path = Path(folder)/name
    if path.is_file():
        return path
    source = packed(folder)
    found = source.find(name) if source else None
    return PackedFile(source, name, *found) if found else None


def names(folder, directory, ending):
    """Names of the files in a directory of the game, on the disk or packed."""
    result = {path.name for path in (Path(folder)/directory).glob('*'+ending)}
    source = packed(folder)
    if source:
        start = directory.lower()+'/'
        result |= {name[len(start):] for lower, name in source.names.items()
                   if lower.startswith(start) and lower.endswith(ending) and '/' not in lower[len(start):] and source.find(name)}
    return sorted(result)
