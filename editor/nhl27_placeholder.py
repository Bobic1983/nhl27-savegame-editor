"""Own drawings for places without a picture, and the line that says how to get the pictures (user, 26.12.2026).

The editor comes without pictures of the game. Until it knows the game folder, a silhouette stands in for the portrait,
the logo or the coach, with a line below it; a click on it opens the choice of eboot.bin. Nothing here is from the game.
"""
import functools
import math

HINTS = {
    'player': 'Um Spielerporträts anzuzeigen, wähle die eboot.bin deines Spiels.',
    'logo': 'Um Logos anzuzeigen, wähle die eboot.bin deines Spiels.',
    'coach': 'Um Coach-Bilder anzuzeigen, wähle die eboot.bin deines Spiels.',
}
SHAPE, SHADE, CUT = '#3b6580', '#2d5069', '#13283a'
FINE = 4                    # drawn larger, then reduced: smooth edges


def person(draw, coach):
    """Head and shoulders in a field of 120 x 100; a player with the collar of a jersey, a coach with suit and tie."""
    draw.ellipse((6, 66, 114, 150), fill=SHAPE)
    draw.rectangle((49, 48, 71, 72), fill=SHADE)
    draw.ellipse((40, 6, 80, 60), fill=SHAPE)
    if coach:
        draw.polygon([(44, 64), (76, 64), (60, 100)], fill=CUT)
        draw.polygon([(56, 68), (64, 68), (62, 74), (66, 100), (54, 100), (58, 74)], fill=SHAPE)
    else:
        draw.line([(43, 65), (60, 82), (77, 65)], fill=CUT, width=5, joint='curve')
        draw.line([(9, 92), (24, 100)], fill=CUT, width=4)
        draw.line([(111, 92), (96, 100)], fill=CUT, width=4)


def crest(draw):
    """Shield with two crossed sticks and a puck in a field of 120 x 100."""
    def shield(inset):
        top, side, tip = 4+inset, 22+inset, 97-inset*1.4
        curve = [(120-side-(60-side)*(1-math.cos(t*math.pi/24)), 52+(tip-52)*math.sin(t*math.pi/24)) for t in range(13)]
        return [(side, top), (120-side, top), *curve, *((120-x, y) for x, y in reversed(curve))]
    draw.polygon(shield(0), fill=SHAPE)
    draw.polygon(shield(5), fill=CUT)
    draw.polygon(shield(8), fill=SHADE)
    for flip in (1, -1):
        draw.line([(60+flip*x, y) for x, y in ((19, 20), (-13, 64), (-22, 64))], fill=SHAPE, width=5, joint='curve')
    draw.ellipse((53, 71, 67, 78), fill=SHAPE)


class Scaled:
    """Drawing with coordinates of the small field on the large picture."""
    def __init__(self, draw, factor):
        self.draw, self.factor = draw, factor

    def __getattr__(self, name):
        method = getattr(self.draw, name)

        def call(points, **options):
            if 'width' in options:
                options['width'] = round(options['width']*self.factor)
            flat = [value for point in points for value in (point if isinstance(point, tuple) else (point,))]
            return method([value*self.factor for value in flat], **options)
        return call


@functools.lru_cache(maxsize=32)
def silhouette(kind, height):
    """Picture with transparent background, 1.2 times as wide as high."""
    from PIL import Image, ImageDraw
    image = Image.new('RGBA', (height*6//5*FINE, height*FINE))
    draw = Scaled(ImageDraw.Draw(image), height*FINE/100)
    crest(draw) if kind == 'logo' else person(draw, kind == 'coach')
    return image.resize((height*6//5, height), Image.Resampling.LANCZOS)


def photo(kind, height, master):
    from PIL import ImageTk
    return ImageTk.PhotoImage(silhouette(kind, height), master=master)


def show(label, kind, height, text, colour, width):
    """Silhouette with a line of text below it in a ttk.Label. The caller keeps the returned picture."""
    picture = photo(kind, height, label)
    label.configure(image=picture, text=text, compound='top', foreground=colour, wraplength=width, justify='center')
    return picture
