"""More portraits: puts the portrait pack and pictures of the user into the installed game and takes them out again (01.01.2027).

  runtime/python/python.exe -B editor/nhl27_portraits.py --game <PPSA34063> --pack <NHL27-Portraits-1.0.zip>
  runtime/python/python.exe -B editor/nhl27_portraits.py --game <PPSA34063> --add <picture> --drop <number> | --remove

The pack holds pictures only (pack.json and faces/<number>.bc3, the texture as the PS5 stores it), no file of the game. Six files are
built on the user's computer from their own game:
  Data/Ps5/ui.toc and cas_27.cas   three new bundles per face, copied from portrait 10001 with names and ids of their own
  three directories of the patch and cas_09.cas   the list in which the menus look up every picture, grown by the new names
Layout and values are those of the portrait mod by nhl-klod (tools/portraet-mod, confirmed in the game since 06.12.2026); the result is the
same byte for byte. No picture of the game is replaced: the numbers from 40000 to 49999 are free.

Everything is built and read back in <game>/NHL27-Portraits first. Only then the files are swapped, and the originals stay in
NHL27-Portraits/original. Files of a packed game folder (nhl27_packed) have no original on the disk; ours lie next to the packs, where
they come first, and are deleted again when the faces are taken out. The PC port can also put a mod folder over the game: if that one has
portraits of its own, the files there are built on and swapped instead of those of the game.

Pictures of the user are kept as NHL27-Portraits/eigene/<number> <name>.png, also when the faces are taken out of the game.

The editor starts this file as a process of its own. Every line it prints is one JSON object, as in nhl27_gamefiles.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import uuid
import zipfile
import zlib
from pathlib import Path

import nhl27_archives as archives
import nhl27_bc3 as bc3
import nhl27_gamefiles as gamefiles
import nhl27_packed as packed

PACK_LIST, PACK_FORMAT = 'pack.json', 1
NUMBERS, OWN_NUMBERS = range(40_000, 45_000), range(45_000, 50_000)
OWN = 'eigene'                  # group of the pictures of the user, and the folder they are kept in
TEXTURE_SIZE = 512*384          # BC3, one byte per pixel; the picture is 512 x 340
FOLDER, STATE = 'NHL27-Portraits', 'stand.json'

UI = 'Data/Ps5/ui.toc'
UI_DATA = 'Data/Ps5/superbundlelayout/nhl_installpackage_00/cas_27.cas'
UI_DATA_ID = (0x0000F895, 0x01B4001B)
LIST_TOCS = ('Patch/Ps5/ui.toc', 'Patch/Ps5/contentlaunchsb.toc', 'Patch/Ps5/globals.toc')
LIST_DATA = 'Patch/Ps5/superbundlelayout/nhl_installpackage_00/cas_09.cas'
LIST_DATA_ID = (0x0001F895, 0x01B40009)
FILES = (UI_DATA, LIST_DATA, UI, *LIST_TOCS)
ARCHIVE_LIMIT = 0x40000000      # no archive of the game is larger than 1 GiB

TEMPLATE = 10001                # five digits like the new numbers, so that no length changes
TEXTURE = 'ui/textures/common/playerportraits/p'
KINDS = ('ui_textures_common', 'ui_realm_textures_player_portraits', 'arena_graphics_textures')
LIST_BUNDLE = 'ps5/content/common/configs/bundles/ui_sba'
LIST_NAME = 'content/common/configs/bundlereftable/ui_textures_common_brt'
NAMESPACE = uuid.UUID('6f1c2d0a-27aa-4b1e-9e4f-4e484c32372d')


def bundle_name(number, kind):
    return f'ps5/{TEXTURE}{number}_{kind}_brt'


# ---------------------------------------------------------------- pack
class Pack:
    """The downloaded ZIP. faces: {number: group of nations}."""

    def __init__(self, path):
        try:
            self.zip = zipfile.ZipFile(path)
            data = json.loads(self.zip.read(PACK_LIST))
            self.version, self.credits = str(data['version']), [str(line) for line in data['credits']]
            self.faces = {int(number): str(group) for number, group in data['faces'].items()}
            sizes = {info.filename: info.file_size for info in self.zip.infolist()}
        except (OSError, zipfile.BadZipFile, KeyError, ValueError, TypeError, AttributeError):
            raise ValueError('Das ist kein Porträtpaket. Bitte die heruntergeladene ZIP-Datei „NHL27-Portraits-….zip“ auswählen.') from None
        if data.get('format') != PACK_FORMAT:
            raise ValueError('Dieses Porträtpaket braucht eine neuere Version des Editors.')
        if not self.faces or any(number not in NUMBERS or sizes.get(f'faces/{number}.bc3') != TEXTURE_SIZE for number in self.faces):
            raise ValueError('Das Porträtpaket ist unvollständig. Bitte noch einmal herunterladen.')

    def texture(self, number):
        try:
            return self.zip.read(f'faces/{number}.bc3')         # checks the CRC of the ZIP
        except (OSError, zipfile.BadZipFile, EOFError, zlib.error):
            raise ValueError('Das Porträtpaket ist beschädigt. Bitte noch einmal herunterladen.') from None

    def close(self):
        self.zip.close()


# ---------------------------------------------------------------- state of a game folder
def home(game, port=None):
    """Folder whose files the game reads first: the mod folder of the PC port if it has portraits of its own, otherwise the game."""
    mod = gamefiles.mod_folder(game, port)
    return mod if mod and (mod/UI).is_file() else Path(game)


def _hash(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as file:
        while block := file.read(1 << 22):
            digest.update(block)
    return digest.hexdigest()


def _ours(path, noted, _known={}):
    """Whether this file is still the one that was put there."""
    try:
        stat = path.stat()
    except OSError:
        return False
    if stat.st_size != noted['size'] or stat.st_mtime_ns == noted['time']:
        return stat.st_size == noted['size']
    key = str(path), stat.st_size, stat.st_mtime_ns             # a copied folder has other times: read it once
    if key not in _known:
        _known[key] = _hash(path)
    return _known[key] == noted['sha256']


class State:
    """What the editor did to this game folder.

    base      the folder whose files are swapped, see home()
    faces     {number: (group, place of the texture in the archive)} of the faces in the game
    foreign   files that somebody changed after us while others are still ours; nothing is touched then
    broken    the swap was interrupted: take the faces out first
    """

    def __init__(self, game, port=None):
        self.game, self.port, self.base = Path(game), port, home(game, port)
        self.folder = self.base/FOLDER
        self.faces, self.version, self.credits, self.foreign, self.broken, self.files = {}, '', [], [], False, {}
        try:
            data = json.loads((self.folder/STATE).read_text(encoding='utf-8'))
            self.files = {name: data['files'][name] for name in FILES}
            self.broken = data['done'] is not True
            faces = {int(number): (str(group), int(at)) for number, (group, at) in data['faces'].items()}
            version, credits = data['version'], data['credits']
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise ValueError(f'{self.folder/STATE} ist nicht lesbar.') from None
        if not self.broken:
            foreign = [name for name in FILES if not _ours(self.base/name, self.files[name])]
            if len(foreign) == len(FILES):          # a new copy of the game: what was noted is history
                self.files = {}
                return
            self.foreign = foreign
        self.faces, self.version, self.credits = faces, version, credits

    def original(self, name):
        """The file to build from, without our faces: kept by us, in the folder itself, in the game below a mod, or packed."""
        kept, found = self.folder/'original'/name, None
        if self.files and not self.files[name]['added']:
            if not kept.is_file():
                raise ValueError(f'Die gesicherte Originaldatei {kept} fehlt.')
            return kept
        if not self.files and (self.base/name).is_file():
            return self.base/name
        if self.base != self.game:
            found = packed.locate(self.game, name)
        else:
            source = packed.packed(self.game)
            place = source.find(name) if source else None
            found = packed.PackedFile(source, name, *place) if place else None
        if not found:
            raise ValueError(f'{name} fehlt im Spielordner.')
        return found


    def texture(self, number):
        """Texture of a face that is in the game."""
        size = len(block(b''))+TEXTURE_SIZE
        return archives.unpack(archives.piece(self.base/UI_DATA, self.faces[number][1], size))

    def own(self):
        """{number: file} of the pictures of the user"""
        found = {path: re.fullmatch(r'(\d{5}) ?(.*)\.png', path.name) for path in (self.folder/OWN).glob('*.png')}
        return {int(match[1]): path for path, match in sorted(found.items()) if match and int(match[1]) in OWN_NUMBERS}


def installed_faces(game, port=None):
    """{number: group} without an error; {} when nothing can be said."""
    try:
        state = State(game, port)
    except (OSError, ValueError):
        return {}
    return {} if state.broken else {number: group for number, (group, _) in state.faces.items()}


def faces_in_game():
    """The same for the game the editor has its pictures from."""
    known = gamefiles.state()
    return installed_faces(known['game'], known.get('port')) if known else {}


def _in_use(path):
    """Whether a program has this file open. The emulator allows renaming while it reads, so a failing rename would not tell."""
    if os.name != 'nt' or not path.is_file():
        return False
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                   wintypes.DWORD, wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)     # read, shared with nobody, only if it exists
    if handle == wintypes.HANDLE(-1).value:
        return ctypes.get_last_error() == 32        # ERROR_SHARING_VIOLATION
    kernel.CloseHandle(handle)
    return False


def check_closed(game, base):
    """ValueError while the game is running."""
    game = Path(game)
    paths = [folder/name for folder in {game, Path(base)} for name in FILES]+sorted(game.glob('ampr_zstd-*.pak'))
    for folder in ('Data', 'Patch'):
        paths += (game/folder/'Ps5/superbundlelayout').glob('*/*.cas')
    if any(_in_use(path) for path in paths):
        raise ValueError('Das Spiel läuft noch. Bitte erst das Spiel beenden.')


# ---------------------------------------------------------------- blocks and directories
def block(data):
    """One unpacked block of an archive."""
    return struct.pack('>IBBH', len(data), 0, 0x70 | len(data) >> 16, len(data) & 0xFFFF)+data


def name_slot(name, count, seed=0x811C9DC5):
    for byte in name:
        seed = (seed*0x01000193 ^ byte) & 0xFFFFFFFF
    return seed % 0x01000193 % count


def perfect_hash(names):
    """(table of the directory, position in names for each slot): every name has a slot of its own."""
    count = len(names)
    buckets = [[] for _ in range(count)]
    for position, name in enumerate(names):
        buckets[name_slot(name, count)].append(position)
    order = sorted(range(count), key=lambda bucket: -len(buckets[bucket]))
    table, slots, free = [-1]*count, [-1]*count, 0
    for bucket in order:
        members = buckets[bucket]
        if len(members) > 1:
            seed = 1
            while True:
                places = [name_slot(names[position], count, seed) for position in members]
                if len(set(places)) == len(places) and all(slots[place] < 0 for place in places):
                    break
                seed += 1
            table[bucket] = seed
            for position, place in zip(members, places):
                slots[place] = position
        elif members:
            while slots[free] >= 0:
                free += 1
            table[bucket], slots[free] = -free-1, members[0]
    return table, slots


class Directory:
    """A whole .toc in memory. entries: [name, bit position of the name, size with flags, place]."""

    def __init__(self, path):
        with path.open('rb') as file:
            data = file.read(path.stat().st_size)
        self.start = archives.SIGNATURE if data[:4] == archives.SIGNED.to_bytes(4, 'big') else 0
        self.head, self.data = data[:self.start], data[self.start:]
        w = self.words = struct.unpack_from('>15I', self.data)
        # As measured: the parts follow each other without gaps, the bundles are at the end.
        if not (w[0] == archives.TOC and w[11] & 4 and w[1] == w[0]+4*w[2]+7 & ~7 and w[3] == w[1]+16*w[2] and w[4] == w[3]+4*w[5]
                and w[6] == w[7] == w[9] == w[4]+20*w[5] and w[8] == w[9]+4*w[10] and w[14] == w[8]+4*w[12]):
            raise ValueError(f'{path.name}: unbekannter Aufbau')
        self.bundles_at = w[14]+4*w[13]
        names = archives.bundles(path)
        self.entries = [[name, *entry] for (name, _), entry in zip(names, struct.iter_unpack('>IIQ', self.data[w[1]:w[1]+16*w[2]]))]
        if any(not entry[0] for entry in self.entries) or min(entry[3] for entry in self.entries) < self.bundles_at:
            raise ValueError(f'{path.name}: unbekannter Aufbau')

    def bundle(self, entry):
        return self.data[entry[3]:entry[3]+(entry[2] & 0x3FFFFFFF)]

    def letters(self):
        """{letter: bits} of the packed names"""
        tree = struct.unpack_from(f'>{self.words[13]}i', self.data, self.words[14])
        found, open_ = {}, [(len(tree)//2-1, ())]
        while open_:
            node, bits = open_.pop()
            for bit in (0, 1):
                child = tree[2*node+bit]
                if child < 0:
                    found[-1-child] = bits+(bit,)
                else:
                    open_.append((child, bits+(bit,)))
        return found

    def with_bundles(self, added):
        """The directory with these bundles more, [(name, bytes)]; everything else keeps its contents."""
        w, data, letters = self.words, self.data, self.letters()
        names = list(struct.unpack_from(f'>{w[12]}I', data, w[8]))
        taken, shift = {entry[0].lower() for entry in self.entries}, None
        entries = [(name.lower().encode('ascii'), bit, size, place, None) for name, bit, size, place in self.entries]
        for name, contents in added:
            if name.lower() in taken:
                raise ValueError('Im Spielordner sind schon Porträts mit diesen Nummern, wahrscheinlich aus einem anderen Mod.')
            bits = [bit for letter in name.encode('ascii')+b'\0' for bit in letters[letter]]
            entries.append((name.lower().encode('ascii'), 32*len(names), len(contents) | 0x40000000, None, contents))
            names += [sum(bit << place for place, bit in enumerate(bits[at:at+32])) for at in range(0, len(bits), 32)]
        table, slots = perfect_hash([entry[0] for entry in entries])
        count = len(entries)
        out = bytearray(60)+struct.pack(f'>{count}i', *table)
        out += bytes(-len(out) % 8)
        bundles = len(out)
        out += bytes(16*count)
        parts = [len(out)]
        for start, size in ((w[3], 4*w[5]), (w[4], 20*w[5]), (w[9], 4*w[10])):
            out += data[start:start+size]
            parts.append(len(out))
        chunk_hash, chunk_ids, chunk_data, text = parts
        out += struct.pack(f'>{len(names)}I', *names)
        tree = len(out)
        out += data[w[14]:w[14]+4*w[13]]
        shift = len(out)-self.bundles_at
        out += data[self.bundles_at:]
        places = []
        for *_, place, contents in entries:
            places.append(len(out) if contents else place+shift)
            out += contents or b''
        for slot, position in enumerate(slots):
            _, bit, size, _, _ = entries[position]
            struct.pack_into('>IIQ', out, bundles+16*slot, bit, size, places[position])
        struct.pack_into('>15I', out, 0, 60, bundles, count, chunk_hash, chunk_ids, w[5], chunk_data, chunk_data, text, chunk_data, w[10],
                         w[11], len(names), w[13], tree)
        return self.head+bytes(out)


def bundle_entry(places, first):
    """Bundle in a directory: [(id of the archive, place, size)], the first one is the manifest."""
    body, flags, archive = b'', [], None
    for source, start, size in places:
        flags.append(0 if source == archive else 0x80)
        if source != archive:
            body += struct.pack('>2I', *source)
            archive = source
        body += struct.pack('>2I', start, size)
    flags[0] = first
    count = len(places)
    return struct.pack('>9I', 0, 0, 36+len(body), count, 36, 36, 36, 0, count)+body+bytes(flags)


# ---------------------------------------------------------------- faces
def texture_hash(text):
    value = 5381
    for byte in text.encode('ascii'):
        value = (value*33 ^ byte) & 0xFFFFFFFFFFFFFFFF
    return struct.pack('<Q', value)


def _swap(data, old, new, times=None):
    if times is not None and data.count(old) != times:
        raise ValueError('Das Porträt 10001 des Spiels hat einen unbekannten Aufbau.')
    return data.replace(old, new)


class Template:
    """Portrait 10001 of the game, from which the new ones are made."""

    def __init__(self, game, directory):
        entries = {entry[0]: entry for entry in directory.entries}
        self.kinds = {}
        for kind in KINDS:
            entry = entries.get(bundle_name(TEMPLATE, kind))
            if not entry:
                raise ValueError('Das Porträt 10001 des Spiels fehlt.')
            contents = directory.bundle(entry)
            flag = contents[struct.unpack_from('>I', contents, 8)[0]]
            first, *files = archives.files(game.path(UI), directory.start+entry[3])
            head = game.read(first, decode=False)
            raw, manifest = [game.read(place, decode=False) for place in files], archives.manifest(head)
            data = [archives.unpack(part) for part in raw]
            if (len(manifest.ebx) != 3 or [name for name, _ in manifest.res] != [f'{TEXTURE}{TEMPLATE}'] or len(manifest.chunks) != 1
                    or [block(part) for part in data] != raw):
                raise ValueError('Das Porträt 10001 des Spiels hat einen unbekannten Aufbau.')
            self.kinds[kind] = flag, head, manifest.ebx, data
        _, _, names, data = self.kinds[KINDS[0]]
        texture, self.header = data[names.index(f'{TEXTURE}{TEMPLATE}')], data[3]
        self.chunk, self.hash, self.resource = self.header[0x28:0x38], self.header[0x78:0x80], texture[0x50:0x58]
        if self.hash != texture_hash(f'{TEXTURE}{TEMPLATE}') or len(data[4]) != TEXTURE_SIZE:
            raise ValueError('Das Porträt 10001 des Spiels hat einen unbekannten Aufbau.')
        self.ids = set()
        for _, _, _, data in self.kinds.values():
            for part in data[:3]:
                fixups = part.index(b'EFIX')
                self.ids |= {part[0x20:0x30], part[fixups+8:fixups+24]}

    def face(self, number, texture, put):
        """Write one face with put(bytes) -> place. Returns (its bundles for the directory [(name, bytes)], place of the texture)."""
        old, new = f'p{TEMPLATE}'.encode(), f'p{number}'.encode()
        resource = bytearray(hashlib.sha256(f'nhl27-portrait-mod:{number}:rid'.encode()).digest()[:8])
        resource[0] |= 1                # always odd in the game; an even one was taken for a pointer and crashed (06.12.2026)
        chunk, hashed = uuid.uuid5(NAMESPACE, f'{number}:chunk').bytes_le, texture_hash(f'{TEXTURE}{number}')
        ids = {key: uuid.uuid5(NAMESPACE, f'{number}:{key.hex()}').bytes_le for key in self.ids}

        def renamed(part):
            part = part.replace(old, new).replace(self.resource, resource)
            for before, after in ids.items():
                part = part.replace(before, after)
            return block(part)
        header = block(_swap(_swap(self.header, self.chunk, chunk, 1), self.hash, hashed, 1))
        texture = block(texture)
        _, _, names, data = self.kinds[KINDS[0]]
        picture = names.index(f'{TEXTURE}{TEMPLATE}')
        shared = renamed(data[picture])
        shared_place, header_place, texture_place = put(shared), put(header), put(texture)
        result = []
        for kind, (flag, head, names, data) in self.kinds.items():
            parts, places = [], []
            for name, part in zip(names, data):
                raw = renamed(part)
                if name == f'{TEXTURE}{TEMPLATE}':
                    if raw != shared:
                        raise ValueError('Das Porträt 10001 des Spiels hat einen unbekannten Aufbau.')
                    places.append(shared_place)
                else:
                    places.append(put(raw))
                parts.append(raw)
            head = _swap(_swap(_swap(_swap(head, old, new, 4), self.resource, resource, 1), self.chunk, chunk, 1), self.hash, hashed, 1)
            hashes = b''.join(hashlib.sha1(part).digest() for part in (*parts, header, texture))
            head = head[:36]+hashes+head[36+len(hashes):]
            places = [put(head), *places, header_place, texture_place]
            result.append((bundle_name(number, kind), bundle_entry([(UI_DATA_ID, *place) for place in places], flag)))
        return result, texture_place[0]


# ---------------------------------------------------------------- list of all pictures
class NameList:
    """The list in which the menus look up a picture by its name. Numbers are little endian.

    0x08 place of the hash table, 0x18 of the picture list, 0x48 and 0x4C their lengths; names from 0x80 on.
    name     pointer: bits 0-22 place, bit 23 = letters right there, bits 24-31 number of letters. At the place: pointer to the
             name in front of it (or FFFFFFFF), then the letters or the place of the letters
    picture  pointer to its name, group (2 = menus)
    hash     FNV-1 (64 bit) of the name, position in the picture list, pointer to the name; sorted. 20 more bytes follow.
    """
    NAMES, END = 0x80, 0xFFFFFFFF

    def __init__(self, data):
        self.data = data
        self.hashes_at, self.pictures_at = struct.unpack_from('<Q', data, 8)[0], struct.unpack_from('<Q', data, 0x18)[0]
        hashes, pictures = struct.unpack_from('<2I', data, 0x48)
        filling, rest = self.hashes_at-self.pictures_at-8*pictures, len(data)-self.hashes_at-16*hashes
        if not (self.NAMES <= self.pictures_at and 0 <= filling < 16 and 0 <= rest <= 32):
            raise ValueError('Bilderliste des Spiels: unbekannter Aufbau')
        self.pictures = list(struct.iter_unpack('<2I', data[self.pictures_at:self.pictures_at+8*pictures]))
        self.hashes = list(struct.iter_unpack('<Q2I', data[self.hashes_at:self.hashes_at+16*hashes]))
        self.tail = data[self.hashes_at+16*hashes:]

    @staticmethod
    def hash(name):
        value = 0xCBF29CE484222325
        for byte in name:
            value = value*0x100000001B3 & 0xFFFFFFFFFFFFFFFF ^ byte
        return value

    def name(self, pointer):
        parts = []
        while pointer != self.END:
            at, length = self.NAMES+(pointer & 0x7FFFFF), pointer >> 24
            before, = struct.unpack_from('<I', self.data, at)
            letters = at+4
            if before != self.END and not pointer >> 23 & 1:
                letters = self.NAMES+(struct.unpack_from('<I', self.data, at+4)[0] & 0x7FFFFF)
            parts.append(self.data[letters:letters+length])
            pointer = before
        return b''.join(reversed(parts))

    def check(self):
        """Every entry leads to its own name. Returns the names."""
        names, last = set(), -1
        for value, position, pointer in self.hashes:
            name = self.name(pointer)
            if value < last or self.hash(name) != value or position >= len(self.pictures) or self.pictures[position][0] != pointer:
                raise ValueError('Bilderliste des Spiels: unbekannter Aufbau')
            last = value
            names.add(name)
        return names

    def pointer(self, text):
        """A pointer that gives exactly this text."""
        seen, open_ = set(), [pointer for pointer, _ in self.pictures if pointer != self.END]
        direct = list(open_)
        while open_:
            place = open_.pop() & 0x7FFFFF
            if place not in seen:
                seen.add(place)
                before, = struct.unpack_from('<I', self.data, self.NAMES+place)
                if before != self.END:
                    direct.append(before)
                    open_.append(before)
        return next((pointer for pointer in direct if self.name(pointer) == text), None)

    def grown(self, numbers):
        """The list with the portraits of these numbers more."""
        start = self.pointer(TEXTURE.encode())
        if start is None:
            raise ValueError('Bilderliste des Spiels: unbekannter Aufbau')
        names, pictures, hashes = bytearray(self.data[self.NAMES:self.pictures_at]), list(self.pictures), list(self.hashes)
        for number in sorted(numbers):
            letters = str(number).encode()
            pointer = len(names) | 0x800000 | len(letters) << 24
            if len(names) > 0x7FFFFF:
                raise ValueError('Bilderliste des Spiels ist voll')
            names += struct.pack('<I', start)+letters
            hashes.append((self.hash(TEXTURE.encode()+letters), len(pictures), pointer))
            pictures.append((pointer, 2))
        hashes.sort(key=lambda entry: entry[0])
        out = bytearray(self.data[:self.NAMES])+names
        out += bytes(-len(out) % 16)
        pictures_at = len(out)
        out += b''.join(struct.pack('<2I', *entry) for entry in pictures)
        out += bytes(-(len(out)-pictures_at) % 16)
        struct.pack_into('<Q', out, 8, len(out))
        struct.pack_into('<Q', out, 0x18, pictures_at)
        struct.pack_into('<2I', out, 0x48, len(hashes), len(pictures))
        out += b''.join(struct.pack('<Q2I', *entry) for entry in hashes)+self.tail
        return bytes(out)


def _list_manifest(head, size, grown, raw):
    """(manifest for the grown list, position of the list in the bundle)"""
    manifest = archives.manifest(head)
    at = [name for name, _ in manifest.res].index(LIST_NAME)
    total, ebx, res = struct.unpack_from('<3I', head, 8)
    size_at, meta_at, position = 36+20*total+8*(ebx+at)+4, 36+20*total+8*(ebx+res)+4*res+16*at, 1+ebx+at
    head = bytearray(head)
    if struct.unpack_from('<I', head, size_at)[0] != size or struct.unpack_from('<I', head, meta_at)[0] != size-20:
        raise ValueError('Bilderliste des Spiels: unbekannter Aufbau')
    struct.pack_into('<I', head, size_at, grown)
    struct.pack_into('<I', head, meta_at, grown-20)
    head[36+20*(position-1):36+20*position] = hashlib.sha1(raw).digest()
    return bytes(head), position


def grow_lists(game, numbers, put):
    """The list is in 26 bundles of three directories; the game keeps the one it loads last, so all of them get the new one.
    The directories stay as they are except for these bundles, whose new entries are added at the end. {name: bytes}"""
    directories = {name: Directory(game.path(name)) for name in LIST_TOCS}
    first = directories[LIST_TOCS[0]]
    entry = next((entry for entry in first.entries if entry[0] == LIST_BUNDLE), None)
    if not entry:
        raise ValueError('Bilderliste des Spiels fehlt.')
    head, *files = archives.files(game.path(LIST_TOCS[0]), first.start+entry[3])
    manifest = archives.manifest(game.read(head, decode=False))
    place = files[len(manifest.ebx)+[name for name, _ in manifest.res].index(LIST_NAME)]
    raw = game.read(place, decode=False)
    old = NameList(archives.unpack(raw))
    known = old.check()
    if any(f'{TEXTURE}{number}'.encode() in known for number in numbers):
        raise ValueError('Im Spielordner sind schon Porträts mit diesen Nummern, wahrscheinlich aus einem anderen Mod.')
    grown, step = old.grown(numbers), struct.unpack_from('>I', raw)[0] & 0xFFFFFF
    if NameList(grown).check() != known | {f'{TEXTURE}{number}'.encode() for number in numbers}:
        raise ValueError('Bilderliste des Spiels: Prüfung fehlgeschlagen')
    new = b''.join(block(grown[at:at+step]) for at in range(0, len(grown), step))
    new_place, result = put(new), {}
    for name, directory in directories.items():
        out = bytearray(directory.data)
        for position, (_, bit, size, at) in enumerate(directory.entries):
            contents = directory.bundle((None, bit, size, at))
            if struct.pack('>2I', place.start, place.size) not in contents:
                continue
            places = archives.files(game.path(name), directory.start+at)
            if place not in places:
                continue
            head, index = _list_manifest(game.read(places[0], decode=False), len(old.data), len(grown), new)
            if places[index] != place:
                raise ValueError('Bilderliste des Spiels: unbekannter Aufbau')
            ids = _archive_ids(contents)
            entries = [(ids[i], p.start, p.size) for i, p in enumerate(places)]
            entries[0], entries[index] = (LIST_DATA_ID, *put(head)), (LIST_DATA_ID, *new_place)
            entry = bundle_entry(entries, 0x84)
            struct.pack_into('>IIQ', out, directory.words[1]+16*position, bit, len(entry) | size & 0xC0000000, len(out))
            out += entry
        if len(out) == len(directory.data):
            raise ValueError('Bilderliste des Spiels: unbekannter Aufbau')
        result[name] = directory.head+bytes(out)
    return result


def _archive_ids(contents):
    """Id of the archive for every file of a bundle, as written in the directory."""
    flags_at, count, at = struct.unpack_from('>3I', contents, 8)
    ids, current = [], None
    for flag in contents[flags_at:flags_at+count]:
        if flag:
            current = struct.unpack_from('>2I', contents, at)
            at += 8
        ids.append(current)
        at += 8
    return ids


# ---------------------------------------------------------------- put in
class _Source(gamefiles.Game):
    """The game (and the mod over it) as it was before us."""

    def __init__(self, state):
        super().__init__(state.game, mod=state.base if state.base != state.game else None)
        self.originals = {name: state.original(name) for name in FILES}

    def path(self, name):
        return self.originals.get(name) or super().path(name)


def _copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open('rb') as file, open(target, 'wb') as out:
        while part := file.read(1 << 22):
            out.write(part)


def build(state, numbers, texture, folder, report=lambda done, text: None):
    """Build the six files with these faces into the folder; texture(number) gives the bytes. Nothing of the game is changed.
    Returns (the directory as it was, {number: place of the texture})."""
    game = _Source(state)
    need = sum(path.stat().st_size for path in game.originals.values())+len(numbers)*(TEXTURE_SIZE+8192)+(64 << 20)
    if shutil.disk_usage(folder).free < need:
        raise ValueError(f'Auf dem Laufwerk des Spiels ist zu wenig Platz. Gebraucht werden etwa {-(-need >> 20)} MB.')
    report(2, 'Spieldateien werden gelesen …')
    directory = Directory(game.path(UI))
    template, added, places = Template(game, directory), [], {}
    _copy(game.path(UI_DATA), folder/UI_DATA)

    def writer(file, limit=ARCHIVE_LIMIT):
        def put(data):
            at = file.tell()
            if at+len(data) > limit:
                raise ValueError('Das Archiv des Spiels ist voll.')
            file.write(data)
            return at, len(data)
        return put
    with open(folder/UI_DATA, 'ab') as file:
        put = writer(file)
        for done, number in enumerate(sorted(numbers)):
            if not done % 100:
                report(10+done*30//len(numbers), 'Gesichter werden eingebaut …')
            bundles, places[number] = template.face(number, texture(number), put)
            added += bundles
    report(40, 'Verzeichnis wird geschrieben …')
    (folder/UI).write_bytes(directory.with_bundles(added))
    report(60, 'Bilderliste wird erweitert …')
    _copy(game.path(LIST_DATA), folder/LIST_DATA)
    with open(folder/LIST_DATA, 'ab') as file:
        for name, data in grow_lists(game, numbers, writer(file)).items():
            (folder/name).parent.mkdir(parents=True, exist_ok=True)
            (folder/name).write_bytes(data)
    return directory, places


def verify(state, numbers, texture, folder, before, report=lambda done, text: None):
    """Read the built files back like the game: every name leads to its bundle, the old bundles are unchanged, all faces are there."""
    report(75, 'Alles wird geprüft …')
    after = Directory(folder/UI)
    table = struct.unpack_from(f'>{after.words[2]}i', after.data, after.words[0])
    for slot, entry in enumerate(after.entries):
        name = entry[0].lower().encode('ascii')
        seed = table[name_slot(name, len(table))]
        if (-seed-1 if seed < 0 else name_slot(name, len(table), seed)) != slot:
            raise ValueError('Prüfung fehlgeschlagen: Verzeichnis')
    new = {entry[0]: entry for entry in after.entries}
    if len(new) != len(before.entries)+len(KINDS)*len(numbers) or any(before.bundle(entry) != after.bundle(new[entry[0]]) for entry in before.entries):
        raise ValueError('Prüfung fehlgeschlagen: Verzeichnis')
    report(85, 'Alles wird geprüft …')
    game, wanted = gamefiles.Game(state.game, mod=folder), {f'{TEXTURE}{number}'.encode() for number in numbers}
    for number in numbers:
        for kind in KINDS:
            head, *files = archives.files(folder/UI, new[bundle_name(number, kind)][3])
            head, parts = game.read(head, decode=False), [game.read(place, decode=False) for place in files]
            if (head[36:36+20*len(parts)] != b''.join(hashlib.sha1(part).digest() for part in parts)
                    or archives.manifest(head).res[0][0] != f'{TEXTURE}{number}' or archives.unpack(parts[-1]) != texture(number)):
                raise ValueError(f'Prüfung fehlgeschlagen: Gesicht {number}')
    ours_from, known = state.original(LIST_DATA).stat().st_size, {}
    for name in LIST_TOCS:
        found = 0
        for _, at in archives.bundles(folder/name):
            head, *files = archives.files(folder/name, at)
            if head.archive != LIST_DATA or head.start < ours_from:
                continue
            manifest = archives.manifest(game.read(head, decode=False))
            place = files[len(manifest.ebx)+[entry for entry, _ in manifest.res].index(LIST_NAME)]
            if place not in known:
                known[place] = wanted <= NameList(game.read(place)).check()
            if not known[place]:
                raise ValueError('Prüfung fehlgeschlagen: Bilderliste')
            found += 1
        if not found:
            raise ValueError('Prüfung fehlgeschlagen: Bilderliste')


def _write_state(state, data):
    fresh = state.folder/(STATE+'.neu')
    fresh.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
    os.replace(fresh, state.folder/STATE)


def _ready(game, port):
    """State of a game folder that may be changed now."""
    reason = gamefiles.missing(game)
    if reason:
        raise ValueError(reason)
    state = State(game, port)
    check_closed(state.game, state.base)
    if state.foreign:
        raise ValueError('Diese Spieldateien wurden nach dem Einbau der Porträts von etwas anderem geändert: '+', '.join(state.foreign)
                         + '. Der Editor fasst sie nicht an. Abhilfe: den Spielordner neu kopieren.')
    return state


def change(game, pack_file=None, add=(), drop=(), port=None, report=lambda done, text: None):
    """Put the faces of a pack or pictures of the user into the game, or take some of these pictures out; the other faces stay.

    Returns (number of faces now in the game, [numbers of the new pictures]). Everything is built and checked before the first file of
    the game is touched. If swapping the files fails, the originals are put back."""
    state = _ready(game, port)
    if state.broken:
        _restore(state)
        state = State(game, port)
    report(1, 'Bilder werden vorbereitet …')
    pack, known, files = Pack(pack_file) if pack_file else None, {}, []
    try:
        faces = dict(pack.faces) if pack else {number: group for number, (group, _) in state.faces.items() if group != OWN}
        own = state.own()
        free = [number for number in OWN_NUMBERS if number > max(own, default=0)] or [number for number in OWN_NUMBERS if number not in own]
        if len(add) > len(free):
            raise ValueError('Mehr eigene Bilder passen nicht hinein.')
        new = {number: (Path(path), bc3.prepare(path)) for number, path in zip(free, add)}
        for number, path in own.items():
            if number not in drop:
                faces[number] = OWN
                if number not in state.faces:           # kept when the faces were taken out, or the game is a new copy
                    known[number] = bc3.encode(bc3.prepare(path))
        for number, (_, picture) in new.items():
            faces[number], known[number] = OWN, bc3.encode(picture)
        if not faces:
            _restore(state)
            _forget(state, drop)
            return 0, []

        def texture(number):
            if number in known:
                return known[number]
            return pack.texture(number) if pack and number in pack.faces else state.texture(number)
        fresh = state.folder/'neu'
        shutil.rmtree(fresh, ignore_errors=True)
        fresh.mkdir(parents=True)
        try:
            before, places = build(state, faces, texture, fresh, report)
            verify(state, faces, texture, fresh, before, report)
            report(97, 'Dateien werden getauscht …')
            for number, (path, picture) in new.items():
                name = re.sub(r'[^\w .()-]', '', path.stem).strip(' .')[:60]
                files.append(state.folder/OWN/(f'{number} {name}'.strip()+'.png'))
                files[-1].parent.mkdir(exist_ok=True)
                picture.save(files[-1])
            check_closed(state.game, state.base)
            _swap_in(state, fresh, pack, {str(number): [faces[number], places[number]] for number in sorted(faces)})
        except Exception:
            for path in files:
                path.unlink(missing_ok=True)
            raise
        finally:
            shutil.rmtree(fresh, ignore_errors=True)
            _tidy(state)
        _forget(state, drop)
        report(100, 'Fertig')
        return len(faces), list(new)
    finally:
        if pack:
            pack.close()


def _swap_in(state, fresh, pack, faces):
    files, kept = {}, state.folder/'original'
    for name in FILES:
        stat = (fresh/name).stat()
        files[name] = dict(size=stat.st_size, time=stat.st_mtime_ns, sha256=_hash(fresh/name),
                           added=state.files[name]['added'] if state.files else not (state.base/name).is_file())
    if not state.files:                 # nothing of ours is in the folder: what lies there is from an older copy of the game
        shutil.rmtree(kept, ignore_errors=True)
    source = pack or state
    data = dict(done=False, version=source.version, credits=source.credits, files=files, faces=faces)
    _write_state(state, data)
    try:
        for name in FILES:
            target = state.base/name
            if not files[name]['added'] and not (kept/name).is_file():
                (kept/name).parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, kept/name)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(fresh/name, target)
        _write_state(state, dict(data, done=True))
    except OSError as error:
        _restore(State(state.game, state.port))
        raise ValueError(f'Die Spieldateien ließen sich nicht austauschen ({error.strerror}). Das Spiel ist wieder im Original.') from None


def _forget(state, numbers):
    for number, path in state.own().items():
        if number in numbers:
            path.unlink(missing_ok=True)
    _tidy(state)


def _tidy(state):
    """Delete our folder when nothing is left in it."""
    for folder in (state.folder/OWN, state.folder):
        try:
            folder.rmdir()
        except OSError:
            pass


# ---------------------------------------------------------------- take out
def _restore(state):
    """Put the originals back."""
    if not state.files:
        return
    kept = state.folder/'original'
    if not state.broken:
        for name in FILES:                  # before anything is touched
            state.original(name)
    for name in FILES:
        if state.files[name]['added']:
            (state.base/name).unlink(missing_ok=True)
        elif (kept/name).is_file():         # otherwise the swap was interrupted before this file
            os.replace(kept/name, state.base/name)
    (state.folder/STATE).unlink()
    shutil.rmtree(kept, ignore_errors=True)
    _tidy(state)


def remove(game, port=None):
    """Take all faces out of the game. Returns how many there were. The pictures of the user stay in NHL27-Portraits/eigene."""
    state = _ready(game, port)
    _restore(state)
    return len(state.faces)


# ---------------------------------------------------------------- process of its own
def run(arguments, tell=lambda text: None):
    """Start this file for the editor and wait. tell(text) for every step; returns the last line, ValueError with the message of an error."""
    child = subprocess.Popen([sys.executable, '-B', str(Path(__file__)), *map(str, arguments)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    result = {}
    for line in child.stdout:
        try:
            result = json.loads(line)
        except ValueError:
            continue
        if 'text' in result:
            tell(result['text'])
    child.wait()
    if 'ok' not in result:
        raise ValueError(result.get('error') or 'Der Vorgang wurde abgebrochen. Die Spieldateien sind unverändert.')
    return result


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--port', type=Path, help='folder of the PC port, for its mod folder')
    parser.add_argument('--pack', type=Path)
    parser.add_argument('--add', type=Path, action='append', default=[])
    parser.add_argument('--drop', type=int, action='append', default=[])
    parser.add_argument('--remove', action='store_true')
    args = parser.parse_args()
    sys.dont_write_bytecode = True

    def say(**values):
        print(json.dumps(values), flush=True)
    try:
        if args.remove:
            number, new = remove(args.game, args.port), []
        else:
            number, new = change(args.game, args.pack, args.add, args.drop, args.port, lambda done, text: say(done=done, total=100, text=text))
    except Exception as error:
        say(error=str(error) or type(error).__name__)
        return 1
    say(ok=number, numbers=new)
    return 0


if __name__ == '__main__':
    sys.exit(main())
