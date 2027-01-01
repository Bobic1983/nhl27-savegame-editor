"""Pictures of the user as portraits of the game: cut to size and packed as BC3 (01.01.2027). Pure Python, about a second per picture.

The encoder is the one of the portrait mod by nhl-klod (tools/portraet-mod/bc3.py): the DXT5 writer of Pillow chose poor colours at the edges of
a face, which was visible in the game (06.12.2026). Colour ends: main axis of the 16 pixels, refined by least squares, always four colours.
Alpha: eight steps between smallest and largest. Pixels count as much as they are visible.
"""
import struct
import sys
from collections import deque
from pathlib import Path

WIDTH, HEIGHT, PADDED = 512, 340, 384
TOP = 30                # free rows above the head; the portraits of the game have 15 to 58, mostly about 30
OPAQUE, SOLID = 250, 64


def _pillow():
    path = str(Path(__file__).resolve().parents[1]/'tools/portrait-python')
    if path not in sys.path:
        sys.path.insert(0, path)


def prepare(path):
    """The picture as the game needs it: 512 x 340 with a transparent background, the person at the bottom in the middle."""
    _pillow()
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert('RGBA')
    except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError):
        raise ValueError(f'{Path(path).name} ist kein lesbares Bild.') from None
    alpha = image.getchannel('A').point(lambda value: 255 if value >= OPAQUE else value)
    image.putalpha(alpha)
    if abs(image.width*HEIGHT-image.height*WIDTH) <= image.height*WIDTH//100:      # already laid out like a portrait
        return image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS) if image.size != (WIDTH, HEIGHT) else image
    box = alpha.point(lambda value: 255 if value > 8 else 0).getbbox()
    if not box:
        raise ValueError(f'{Path(path).name} ist leer.')
    cut_out = alpha.getextrema()[0] < SOLID
    image = image.crop(box)
    scale = min(WIDTH/image.width, (HEIGHT-TOP*cut_out)/image.height)
    image = image.resize((max(1, round(image.width*scale)), max(1, round(image.height*scale))), Image.Resampling.LANCZOS)
    result = Image.new('RGBA', (WIDTH, HEIGHT))
    result.paste(image, ((WIDTH-image.width)//2, HEIGHT-image.height))
    return result


def _bleed(image):
    """Give (almost) transparent pixels the colour of the nearest visible one; otherwise a wrong colour shines through at the edges."""
    width, height = image.size
    data = image.tobytes()
    pixels = [tuple(data[at:at+4]) for at in range(0, len(data), 4)]
    seen, queue = bytearray(len(pixels)), deque()
    for at, pixel in enumerate(pixels):
        if pixel[3] >= SOLID:
            seen[at] = 1
            queue.append(at)
    while queue:
        at = queue.popleft()
        x, y, colour = at % width, at//width, pixels[at][:3]
        for near in (at-1 if x else -1, at+1 if x+1 < width else -1, at-width if y else -1, at+width if y+1 < height else -1):
            if near >= 0 and not seen[near]:
                seen[near] = 1
                pixels[near] = (*colour, pixels[near][3])
                queue.append(near)
    return pixels


def _to565(colour):
    red, green, blue = (max(0, min(top, int(value*top/255+0.5))) for value, top in zip(colour, (31, 63, 31)))
    return red << 11 | green << 5 | blue


def _from565(value):
    red, green, blue = value >> 11 & 31, value >> 5 & 63, value & 31
    return red << 3 | red >> 2, green << 2 | green >> 4, blue << 3 | blue >> 2


def _match(first, second, pixels, weights):
    """(ends in the order for four colours, index per pixel, error)"""
    if first < second:
        first, second = second, first
    a, b = _from565(first), _from565(second)
    if first == second:
        return first, second, [0]*16, sum(w*((p[0]-a[0])**2+(p[1]-a[1])**2+(p[2]-a[2])**2) for p, w in zip(pixels, weights))
    palette = (a, b, tuple((2*x+y)//3 for x, y in zip(a, b)), tuple((x+2*y)//3 for x, y in zip(a, b)))
    indexes, error = [], 0.0
    for (red, green, blue), weight in zip(pixels, weights):
        distances = [(red-c[0])**2+(green-c[1])**2+(blue-c[2])**2 for c in palette]
        best = min(distances)
        indexes.append(distances.index(best))
        error += best*weight
    return first, second, indexes, error


def _refined(pixels, weights, indexes):
    """Best ends for these indexes, or None."""
    aa = bb = ab = 0.0
    ax, bx = [0.0]*3, [0.0]*3
    for pixel, weight, index in zip(pixels, weights, indexes):
        a = (1.0, 0.0, 2/3, 1/3)[index]
        b = 1-a
        aa += weight*a*a
        bb += weight*b*b
        ab += weight*a*b
        for i in range(3):
            ax[i] += weight*a*pixel[i]
            bx[i] += weight*b*pixel[i]
    det = aa*bb-ab*ab
    if abs(det) < 1e-9:
        return None
    return [(ax[i]*bb-bx[i]*ab)/det for i in range(3)], [(bx[i]*aa-ax[i]*ab)/det for i in range(3)]


def _colours(pixels, weights):
    if len(set(pixels)) == 1:
        value = _to565(pixels[0])
        return struct.pack('<2HI', value, value, 0)
    total = sum(weights) or 1.0
    mean = [sum(p[i]*w for p, w in zip(pixels, weights))/total for i in range(3)]
    spread = [[0.0]*3 for _ in range(3)]
    for pixel, weight in zip(pixels, weights):
        d = [pixel[i]-mean[i] for i in range(3)]
        for i in range(3):
            for j in range(3):
                spread[i][j] += weight*d[i]*d[j]
    axis = [1.0]*3
    for _ in range(8):
        after = [sum(spread[i][j]*axis[j] for j in range(3)) for i in range(3)]
        largest = max(map(abs, after))
        if largest < 1e-9:
            break
        axis = [value/largest for value in after]
    along = [sum((p[i]-mean[i])*axis[i] for i in range(3)) for p in pixels]
    visible = [i for i in range(16) if weights[i] > 0.05] or list(range(16))
    best = _match(_to565(pixels[max(visible, key=along.__getitem__)]), _to565(pixels[min(visible, key=along.__getitem__)]), pixels, weights)
    for _ in range(2):
        ends = _refined(pixels, weights, best[2])
        found = _match(_to565(ends[0]), _to565(ends[1]), pixels, weights) if ends else best
        if found[3] >= best[3]:
            break
        best = found
    flat = _match(_to565(mean), _to565(mean), pixels, weights)
    first, second, indexes, _ = min(best, flat, key=lambda found: found[3])
    return struct.pack('<2HI', first, second, sum(index << 2*at for at, index in enumerate(indexes)))


def _alpha(values):
    high, low = max(values), min(values)
    if high == low:
        return bytes((high, low))+bytes(6)
    steps = [high, low]+[((7-k)*high+k*low)//7 for k in range(1, 7)]
    bits = sum(min(range(8), key=lambda k: abs(steps[k]-value)) << 3*at for at, value in enumerate(values))
    return bytes((high, low))+bits.to_bytes(6, 'little')


def encode(image):
    """Texture of a prepared picture, its blocks in the order of the PS5."""
    import nhl27_gamefiles as gamefiles
    if image.size != (WIDTH, HEIGHT) or image.mode != 'RGBA':
        raise ValueError('Bild mit falscher Größe')
    pixels = _bleed(image)+[(0, 0, 0, 0)]*(WIDTH*(PADDED-HEIGHT))
    linear = []
    for top in range(0, PADDED, 4):
        for left in range(0, WIDTH, 4):
            part = [pixel for row in range(4) for pixel in pixels[(top+row)*WIDTH+left:(top+row)*WIDTH+left+4]]
            alpha = [pixel[3] for pixel in part]
            weights = [value/255+0.01 for value in alpha] if max(alpha) else [1.0]*16
            linear.append(_alpha(alpha)+_colours([pixel[:3] for pixel in part], weights))
    result = bytearray(WIDTH*PADDED)
    for block, at in zip(linear, gamefiles.tile_map(WIDTH, PADDED)):
        result[at:at+16] = block
    return bytes(result)
