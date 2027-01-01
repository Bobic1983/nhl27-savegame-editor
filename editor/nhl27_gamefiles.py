"""Reads lists and pictures from the folder of the installed game (24.12.2026). Never writes there.

  runtime/python/python.exe -B editor/nhl27_gamefiles.py --game <PPSA34063> --cache <folder>

The editor starts this file as a process of its own (looking through the directories takes about 20 seconds and must not
freeze the window). Every line it prints is one JSON object: {"done": n, "total": m, "text": …}, at the end {"ok": …} or
{"error": …}. Result in the cache folder: liste.json (nhl27_heads.build), bilder.json (where each picture is in the game),
stand.json (which game files it is from). It is built next to the old cache and swapped in at the end, so a failure keeps
the old one. The pictures themselves are not stored: Images reads each one when it is shown (about 2 ms).

Portraits, crests and logos also come from the mod folder of the PC port, which puts own files over those of the game.
The layout of the archives is in nhl27_archives.py. Without a game folder the editor works with its own list and with PNG
files exported before.
"""
import collections
import csv
import io
import json
import re
import shutil
import struct
import sys
import time
from pathlib import Path

import nhl27_archives as archives
import nhl27_packed as packed

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
CACHE = BASE/'kopfbilder'

LISTS_TOC, MAPPING_TOC = 'Patch/Ps5/globals.toc', 'Patch/Ps5/contentlaunchsb.toc'
UI_TOCS = ('Patch/Ps5/ui.toc', 'Data/Ps5/ui.toc')
MAPPINGS = 'content/common/configs/mappings/'
HEAD_ROOT = 'ps5/content/character/skater/shared/head/'
TEXTURE = 0x6BDE20BA
COACH_ROOT = 'ps5/content/character/bench/shared/head/'
APPEARANCE = '/creationzone/appearance/'
IMAGES = {kind: APPEARANCE+name for kind, name in {
    'head': 'heads/head', 'hair': 'hairstyle/', 'hair_color': 'haircolor/', 'eye_color': 'eyecolour/eyecolour',
    'brow': 'eyebrowstyle/', 'beard': 'beardstyle/beardstyle', 'beard_color': 'beardcolour/beardcolour',
    'beard_length': 'beardlength/beardlength'}.items()}
PLACEHOLDERS = {kind: (995, 996, 997, 998, 999) for kind in IMAGES}     # pictures of the menu itself, no choice of the game
IMAGES.update(coach='/textures/common/coachportraits/coach', portrait='/playerportraits/p', team='/teamlogos/large/t',
              logo='/creationzone_xl/logos/', xfactor='/playerabilities/xfactors/medium/xfactor')
FORMAT = 4              # of the cache; an older one is read again
MOD_LIST = 'chunk-ersatz.txt'
EBOOT = 'eboot.bin'


# ---------------------------------------------------------------- game folder
def missing(game):
    """Why this folder cannot be read, or None."""
    try:
        found = all(packed.locate(game, toc) for toc in (LISTS_TOC, MAPPING_TOC, *UI_TOCS))
    except (OSError, ValueError) as error:          # a packed folder that is damaged or new to the editor
        return str(error)
    if not found:
        return 'Das ist kein Spielordner von NHL 27 (erwartet: der Ordner mit „Data“, „Patch“ und eboot.bin).'
    return None


def port_folder(save_folder):
    """Folder in which the PC port keeps its saves: …/_SaveData/PPSA34063/BeAGM0 -> …, or None."""
    for folder in (Path(save_folder), *Path(save_folder).parents):
        if folder.name == '_SaveData':
            return folder.parent
    return None


def guess(save_folder):
    """Game folder that belongs to a save folder of the PC port: the one its start script noted in game_path.txt, otherwise
    …/_SaveData/PPSA34063/BeAGM0 -> …/PPSA34063."""
    port, found = port_folder(save_folder), []
    if port is None:
        return None
    try:
        noted = (port/'game_path.txt').read_text(encoding='utf-8-sig', errors='replace').strip().splitlines()
        if noted and noted[0].strip():
            path = Path(noted[0].strip())
            found.append(path.parent if path.name.lower() == EBOOT else path)
    except OSError:
        pass
    parts = Path(save_folder).relative_to(port/'_SaveData').parts
    if parts:
        found.append(port/parts[0])
    return next((game for game in found if game.is_absolute() and missing(game) is None), None)


def mod_folder(game, port=None):
    """Folder whose files the PC port puts over those of the game (own portraits, own crest), or None. It is taken from the
    newest settings file that names one: in the folder of the port, or in one next to the game folder."""
    found = []
    for path in {*Path(game).parent.glob('Kyty*/cfgGlobal.json'), *([Path(port)/'cfgGlobal.json'] if port else [])}:
        try:
            match = re.search(r'"KYTY_MOD_DIR"\s*:\s*("(?:[^"\\]|\\.)*")', path.read_text(encoding='utf-8', errors='replace'))
            folder = path.parent/json.loads(match[1]) if match and json.loads(match[1]).strip() else None
            if folder and folder.is_dir():
                found.append((path.stat().st_mtime, folder))
        except (OSError, ValueError):
            continue
    return max(found)[1] if found else None


def signature(game, port=None):
    """Changes when the game gets an update or another mod: size and time of the directories read here."""
    paths, mod = {toc: packed.locate(game, toc) or Path(game)/toc for toc in (LISTS_TOC, MAPPING_TOC, *UI_TOCS)}, mod_folder(game, port)
    if mod:
        paths.update({f'{mod}: {name}': mod/name for name in (LISTS_TOC, MAPPING_TOC, *UI_TOCS, MOD_LIST) if (mod/name).is_file()})
    result = {}
    for name, path in paths.items():
        stat = path.stat()
        result[name] = [stat.st_size, int(stat.st_mtime)]
    return result


def state(cache=CACHE):
    """What the cache was read from: {'game', 'signature', 'date'}; {} without a cache."""
    try:
        data = json.loads((Path(cache)/'stand.json').read_text(encoding='utf-8'))
        return data if isinstance(data, dict) and isinstance(data.get('game'), str) else {}
    except (OSError, ValueError):
        return {}


def outdated(cache=CACHE, port=None):
    """Whether the game folder is there and differs from what the cache was read from. port: of the save just opened."""
    known = state(cache)
    try:
        return bool(known) and (known.get('format') != FORMAT
                                or signature(known['game'], port or known.get('port')) != known.get('signature'))
    except OSError:
        return False


def picture_name(kind, number):
    """How the name of a picture in the game ends. X-Factors have one per level: 132 = number 13, level 2."""
    return IMAGES[kind]+(f'{number//10}_{number % 10}' if kind == 'xfactor' else str(number))


# ---------------------------------------------------------------- archives
def replacements(mod):
    """Pieces of archives the mod replaces: [(archive, offset, size, file with the new bytes)]."""
    result = []
    try:
        lines = (Path(mod)/MOD_LIST).read_text(encoding='utf-8').splitlines()
    except OSError:
        return result
    for line in lines:
        parts = line.split(maxsplit=3)
        if len(parts) == 4 and not line.startswith('#'):
            result.append((parts[0], int(parts[1], 16), int(parts[2]), Path(mod)/parts[3]))
    return result


class Game:
    """Read access to the archives of one game folder, with the files of a mod on top."""

    def __init__(self, folder, mod=None):
        self.folder, self.mod = Path(folder), Path(mod) if mod else None
        self.replaced = replacements(mod) if mod else []
        self.known = {}         # toc -> its bundles
        reason = missing(folder)
        if reason:
            raise ValueError(reason)
        path = str(BASE/'tools/portrait-python')            # Pillow
        if path not in sys.path:
            sys.path.insert(0, path)

    def path(self, name):
        """File of the game, or the one the mod puts over it."""
        over = self.mod/name if self.mod else None
        return over if over is not None and over.is_file() else packed.locate(self.folder, name) or self.folder/name

    def read(self, place, decode=True):
        name, start, size = place
        raw = archives.piece(self.path(name), start, size)
        for archive, at, length, source in self.replaced:
            if archive == name and at < start+size and start < at+length:
                new, first, last = source.read_bytes(), max(at, start), min(at+length, start+size)
                if len(new) != length:
                    raise ValueError(f'{source.name}: falsche Länge')
                raw = raw[:first-start]+new[first-at:last-at]+raw[last-start:]
        return archives.unpack(raw) if decode else raw

    def index(self, toc):
        """[(name, place)] of its bundles"""
        if toc not in self.known:
            self.known[toc] = archives.bundles(self.path(toc))
        return self.known[toc]

    def bundle(self, toc, at):
        """(names, places of the files behind the names) of the bundle at this place of the toc."""
        first, *files = archives.files(self.path(toc), at)
        return archives.manifest(self.read(first, decode=False)), files

    def tables(self, headers, first=104):
        """The menu CSV tables live in one chunk (index 104 in version 27); the other chunks only as fallback."""
        found = {}
        chunks = archives.chunks(self.path(LISTS_TOC))
        for chunk in sorted(range(len(chunks)), key=lambda number: number != first):
            try:
                blob = self.read(chunks[chunk])
            except Exception:
                continue
            for key, header in headers.items():
                if key in found:
                    continue
                start = blob.find(header.encode()+b'\n')
                start = blob.find(header.encode()+b'\r\n') if start < 0 else start
                if start < 0:
                    continue
                columns, rows = header.split(','), []
                for line in blob[start:].split(b'\n')[1:]:
                    # Tables follow each other without a separator: stop at the first line that is no row of this one.
                    row = next(csv.reader(io.StringIO(line.strip(b'\r').decode('utf-8', 'replace'))), [])
                    if len(row) != len(columns) or not row[0].isdigit():
                        break
                    rows.append(dict(zip(columns, row)))
                found[key] = rows
            if len(found) == len(headers):
                return found
        raise ValueError(f'CSV-Tabellen nicht gefunden: {sorted(set(headers)-set(found))}')

    def mappings(self, names):
        """{table: {number: name in the game}}"""
        for _, at in sorted(self.index(MAPPING_TOC), key=lambda bundle: not bundle[0].endswith('/nhl_broadcast_wipes')):
            manifest, files = self.bundle(MAPPING_TOC, at)
            ebx = {name: i for i, name in enumerate(manifest.ebx)}
            if all(MAPPINGS+n in ebx for n in names):
                return {n: dict(name_table(self.read(files[ebx[MAPPINGS+n]]))) for n in names}
        raise ValueError('Namenstabellen nicht gefunden')

    def bundle_names(self):
        names = set()
        for layer in ('Patch', 'Data'):
            for toc in packed.names(self.folder, f'{layer}/Ps5', '.toc'):
                try:
                    names |= {name.lower() for name, _ in self.index(f'{layer}/Ps5/{toc}')}
                except ValueError:      # globalsfull.toc of the patch has no readable bundle table
                    pass
        return names

    def image_index(self):
        """{kind: {number: [[position in UI_TOCS, place of the bundle], …]}}, the best one first: the bundle with nothing but
        this picture, the patch before the base game."""
        patterns = {kind: re.compile(re.escape(start)+(r'(\d+_\d)_' if kind == 'xfactor' else r'(\d+)_')) for kind, start in IMAGES.items()}
        starts = {APPEARANCE if start.startswith(APPEARANCE) else start for start in IMAGES.values()}
        found = {kind: collections.defaultdict(list) for kind in IMAGES}
        for position, toc in enumerate(UI_TOCS):
            for name, at in self.index(toc):
                if not any(start in name for start in starts):
                    continue
                for kind, pattern in patterns.items():
                    match = pattern.search(name)
                    number = int(match[1].replace('_', '')) if match else None
                    if match and number not in PLACEHOLDERS.get(kind, ()):
                        found[kind][number].append(('_ui_textures_common_' not in name, position, at))
        return {kind: {number: [[position, at] for _, position, at in sorted(places)] for number, places in sorted(numbers.items())}
                for kind, numbers in found.items()}

    def image(self, kind, number, places):
        """Picture as RGBA; layouts that were never checked are refused instead of guessed."""
        from PIL import Image
        errors = []
        for position, at in places:
            try:
                manifest, files = self.bundle(UI_TOCS[position], at)
                hits = [i for i, (name, form) in enumerate(manifest.res) if form == TEXTURE and name.endswith(picture_name(kind, number))]
                if len(hits) != 1:
                    raise ValueError('Textur nicht eindeutig')
                header = self.read(files[len(manifest.ebx)+hits[0]])
                fmt, flags = struct.unpack_from('<I', header, 12)[0], struct.unpack_from('<H', header, 20)[0]
                width, height = struct.unpack_from('<HH', header, 22)
                chunk = self.read(files[len(manifest.ebx)+len(manifest.res)+manifest.chunks.index(header[40:56])])
                stored = -(-width//64)*64
                padded = len(chunk)//stored
                if len(header) != 184 or fmt not in (0x3C, 0x3D) or flags != 0x801 or len(chunk) != stored*padded or padded < height:
                    raise ValueError(f'ungeprüftes Texturformat {fmt:X}/{flags:X} {width}x{height}')
                linear = b''.join([chunk[start:start+16] for start in tile_map(stored, padded)])
                return Image.frombytes('RGBA', (stored, padded), linear, 'bcn', (3, 'BC3')).crop((0, 0, width, height))
            except Exception as error:
                errors.append(f'{UI_TOCS[position]} {at}: {error or type(error).__name__}')
        raise ValueError('; '.join(errors))


def tile_map(width, padded_height, _known={}):
    """Where each BC block of the picture starts in the texture. PS5 layout of the menu textures, both made of 1-KiB macro tiles with the block order 'yyxxyx'. Small ones (checked on
    the 164-px pictures of the Creation Zone): 4-KiB tiles of 16x16 BC blocks, row by row, macro tiles in 'yx' order.
    512 px wide (checked on all player portraits): 64 macro tiles in 'yxxxxy' order fill a strip of 128 px."""
    if (width, padded_height) in _known:
        return _known[width, padded_height]
    large = width == 512 and padded_height % 128 == 0
    if not large and (not 64 <= width < 512 or width % 64 or padded_height % 64):
        raise ValueError(f'ungeprüfte Texturgröße {width}x{padded_height}')

    def xy(value, pattern):
        place, bit = {'x': 0, 'y': 0}, {'x': 1, 'y': 1}
        for axis in pattern:
            place[axis] += (value & 1)*bit[axis]
            bit[axis] *= 2
            value >>= 1
        return place['x'], place['y']
    blocks, targets = width//4, []
    for macro in range(width*padded_height//1024 if large else 0):
        (mx, my) = xy(macro % 64, 'yxxxxy')
        my += macro//64*4
        for j in range(64):
            x, y = xy(j, 'yyxxyx')
            targets.append((my*8+y)*blocks+mx*8+x)
    for i in range(0 if large else blocks*(padded_height//4)):
        tile, within = divmod(i, 256)
        macro, j = divmod(within, 64)
        (mx, my), (x, y) = xy(macro, 'yx'), xy(j, 'yyxxyx')
        tx, ty = tile % (blocks//16), tile//(blocks//16)
        targets.append((ty*16+my*8+y)*blocks+tx*16+mx*8+x)
    if sorted(targets) != list(range(len(targets))):
        raise ValueError(f'ungeprüfte Texturgröße {width}x{padded_height}')
    result = [0]*len(targets)
    for i, target in enumerate(targets):
        result[target] = 16*i
    _known[width, padded_height] = result
    return result


def name_table(blob):
    """Longest run of 16-byte entries {int64 pointer relative to itself -> text, int32 number, int32 0}."""
    best = []
    for start in range(16):
        run = []
        for at in range(start, len(blob)-16, 16):
            relative, number, zero = struct.unpack_from('<qii', blob, at)
            target = at+relative
            text = None
            if zero == 0 and -5 < number <= 1 << 20 and 0 < target < len(blob) and blob[target-1] == 0:
                raw = blob[target:blob.find(b'\0', target)]
                text = raw.decode('ascii') if 0 < len(raw) < 80 and all(32 <= c < 127 for c in raw) else None
            if text is None:
                best, run = max(best, run, key=len), []
            else:
                run.append((number, text))
        best = max(best, run, key=len)
    return best


def model_folder(name):
    if re.fullmatch(r'(fe)?male_\d+', name):
        return 'generic/'+name
    if name.startswith('ferender_'):   # menu placeholder, no player head
        return 'special/'+name
    return 'special/'+name[8:] if name.startswith('special_') else 'licensed/'+name


# ---------------------------------------------------------------- lists
def read_lists(game):
    """Numbers and names as the game has them. heads/hair: {number: name}, models: numbers with a model,
    coaches, coach_models, coach_portraits: the same for the coaches, tone: skin of the made-up heads, menu: rows of the hair and hair colour menu, maps: beard, eyes, brows."""
    menu = game.tables({
        'heads': 'index,identifier,name,filter,assetid,renderassetid,skintone,gender,oldassetid',
        'hair': 'index,identifier,assetid,renderassetid,name,nameindex,gender,isafricanstyle,iscaucasianstyle,islatinasianstyle',
        'haircolor': 'index,identifier,assetid,renderassetid,name,isafricancolor,iscaucasiancolor,islatinasiancolor'})
    maps = game.mappings(['player_name_mapping', 'player_hair_mapping', 'player_beard_style_mapping',
                          'player_beard_stage_mapping', 'player_eye_color_mapping', 'player_eyebrow_style_mapping',
                          'coach_name_mapping'])
    bundles = game.bundle_names()
    heads, hair = maps['player_name_mapping'], maps['player_hair_mapping']
    coaches = maps['coach_name_mapping']
    folders = {b.split('/')[0] for b in (n[len(HEAD_ROOT+'hair/'):] for n in bundles if n.startswith(HEAD_ROOT+'hair/'))}
    return dict(heads=heads, hair=hair, menu=menu, maps=maps,
                models={n for n, name in heads.items() if HEAD_ROOT+model_folder(name)+'/components_player_head_brt' in bundles},
                hair_models={n for n, name in hair.items() if name in folders},
                coaches=coaches,
                coach_models={n for n, name in coaches.items()
                              if f'{COACH_ROOT}{model_folder(name)}/components/head_coach_{name}_coach_head_brt' in bundles},
                coach_portraits={int(m[1]) for b in bundles if (m := re.search(re.escape(IMAGES['coach'])+r'(\d+)_', b))},
                tone={int(r['assetid']): int(r['skintone']) for r in menu['heads']})


# ---------------------------------------------------------------- cache
def fill_cache(folder, cache=CACHE, report=lambda done, total, text: None, port=None):
    """Read lists and directories into a new folder and swap it in. Returns (number of pictures, pictures that failed)."""
    import nhl27_heads
    folder, cache = Path(folder).resolve(), Path(cache)
    before = signature(folder, port) if missing(folder) is None else None
    game = Game(folder, mod_folder(folder, port))
    report(0, 3, 'Listen werden gelesen …')
    catalog = nhl27_heads.build(read_lists(game))
    report(1, 3, 'Bilder werden gesucht …')
    found = game.image_index()
    report(2, 3, 'Bilder werden geprüft …')
    tested, failed = 0, []
    for kind, numbers in found.items():         # some of every kind; all crests, because only a readable one may be chosen
        for number in list(numbers)[::1 if kind == 'team' else len(numbers)//30 or 1]:
            tested += 1
            try:
                if game.image(kind, number, numbers[number]).width < 32:       # crest 9999 is an empty spot of 4x4
                    raise ValueError('leeres Bild')
            except ValueError as error:
                failed.append(f'{kind} {number}: {error}')
                del numbers[number]
    if len(failed) > tested//10:
        raise ValueError(f'{len(failed)} von {tested} Bildern nicht lesbar, z. B. {failed[0]}')
    images = sum(map(len, found.values()))
    fresh = cache.with_name(cache.name+'.neu')
    if fresh.exists():
        shutil.rmtree(fresh)
    try:
        fresh.mkdir(parents=True)
        (fresh/'bilder.json').write_text(json.dumps(found, separators=(',', ':')), encoding='utf-8')
        (fresh/'liste.json').write_text(nhl27_heads.dump(catalog), encoding='utf-8')
        (fresh/'stand.json').write_text(json.dumps(
            dict(format=FORMAT, game=str(folder), mod=str(game.mod or ''), port=str(port or ''), signature=before, date=time.strftime('%d.%m.%Y %H:%M'),
                 images=images, failed=failed), indent=1, ensure_ascii=False), encoding='utf-8')
        old = cache.with_name(cache.name+'.alt')
        if old.exists():
            shutil.rmtree(old)
        if cache.exists():
            cache.rename(old)
        fresh.rename(cache)
        shutil.rmtree(old, ignore_errors=True)
    except Exception:
        shutil.rmtree(fresh, ignore_errors=True)
        raise
    return images, failed


class Images:
    """Pictures for the editor: each one is read from the game when it is needed, otherwise from PNG files exported before."""
    FOLDERS = {'portrait': (BASE/'portraits/png', ''), 'team': (BASE/'teamlogos/png', 't'), 'logo': (BASE/'teamlogos/png', 'cz')}

    def __init__(self, cache=None):
        self.cache, self.folders = Path(cache or CACHE), dict(self.FOLDERS)
        self.load()

    def load(self):
        """Take over what the cache knows; called again when the game folder was read."""
        self.game, self.index, self.files = None, {}, {}
        known = state(self.cache)
        if known.get('format') != FORMAT:
            return
        try:
            data = json.loads((self.cache/'bilder.json').read_text(encoding='utf-8'))
            self.game = Game(known['game'], mod_folder(known['game'], known.get('port')))
            self.index = {kind: {int(number): places for number, places in numbers.items()} for kind, numbers in data.items()}
        except (OSError, ValueError, AttributeError, ImportError):
            self.game, self.index = None, {}

    def use_folder(self, kind, folder):
        """Another folder with exported PNG files."""
        self.folders[kind] = (Path(folder), self.folders[kind][1])
        self.files.pop(kind, None)

    def exported(self, kind):
        """Numbers of the PNG files."""
        if kind not in self.files:
            folder, start = self.folders.get(kind, (None, ''))
            names = [path.name for path in folder.glob(f'{start}*.png')] if folder else []
            self.files[kind] = {int(m[1]) for name in names if (m := re.fullmatch(start+r'(\d+)\.png', name))}
        return self.files[kind]

    def numbers(self, kind):
        return self.index.get(kind, {}).keys() | self.exported(kind)

    def has(self, kind, number):
        return number in self.index.get(kind, ()) or number in self.exported(kind)

    def open(self, kind, number):
        """Picture as RGBA, or None."""
        places = self.index.get(kind, {}).get(number)
        if places:
            try:
                return self.game.image(kind, number, places)
            except (ValueError, ImportError):
                pass            # an update of the game since the directories were read, or the folder is gone
        if number in self.exported(kind):
            from PIL import Image
            folder, start = self.folders[kind]
            try:
                with Image.open(folder/f'{start}{number}.png') as image:
                    return image.convert('RGBA')
            except (OSError, ValueError):
                pass
        return None


_shared = None


def images():
    """The one source of pictures of the running editor."""
    global _shared
    if _shared is None:
        _shared = Images()
    return _shared


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--cache', type=Path, default=CACHE)
    parser.add_argument('--port', type=Path, help='folder of the PC port, for its mod folder')
    args = parser.parse_args()
    sys.path.insert(0, str(HERE))
    sys.dont_write_bytecode = True

    def say(**values):      # plain ASCII, independent of the console code page
        print(json.dumps(values), flush=True)
    try:
        number, failed = fill_cache(args.game, args.cache, lambda done, total, text: say(done=done, total=total, text=text), args.port)
    except Exception as error:
        say(error=str(error) or type(error).__name__)
        return 1
    say(ok=number, failed=len(failed))
    return 0


if __name__ == '__main__':
    sys.exit(main())
