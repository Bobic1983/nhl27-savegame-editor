"""Own drawings for places without a picture, and the line that says how to get the pictures (user, 26.12.2026).

The editor comes without pictures of the game. Until it knows the game folder, a silhouette stands in for the portrait,
the logo or the coach, with a line below it; a click on it opens the choice of eboot.bin. Nothing here is from the game.
"""
import functools
import math

from nhl27_theme import colour

HINTS = {
    'player': 'Um Spielerporträts anzuzeigen, wähle die eboot.bin deines Spiels.',
    'logo': 'Um Logos anzuzeigen, wähle die eboot.bin deines Spiels.',
    'coach': 'Um Coach-Bilder anzuzeigen, wähle die eboot.bin deines Spiels.',
}
SHAPE, SHADE, CUT = '#3b6580', '#2d5069', '#13283a'
FINE = 4                    # drawn larger, then reduced: smooth edges


# Hair in a field of 120 x 100, from the left ear over the top to the right ear: end of each lock and how far its tip stands out.
HAIR = [(38.5, 41, 0), (36.8, 32, .5), (36.6, 24, 1), (39, 17, .7), (43, 11.5, 1.5), (49.5, 7, 1), (57, 4.6, 1.8), (66, 4.8, 1.2), (73, 7.6, 2),
        (78.5, 12.4, 1.4), (82, 19, 1.6), (83.4, 26, .8), (83, 34, .6), (81.5, 41, 0)]


def bezier(start, first, second, end, steps=12):
    """Points of a cubic curve, without the start."""
    weights = [((1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3) for t in (n/steps for n in range(1, steps+1))]
    return [tuple(sum(w*point[axis] for w, point in zip(row, (start, first, second, end))) for axis in (0, 1)) for row in weights]


def person(draw, coach):
    """Head and shoulders in a field of 120 x 100; a player with the collar of a jersey, a coach with suit and tie."""
    hair = [HAIR[0][:2]]
    for (x, y, _), (u, v, out) in zip(HAIR, HAIR[1:]):
        dx, dy = u-x, v-y
        tip = (u+(u-60)*out*.05+dx*out*.12, v+(v-38)*out*.05+dy*out*.12)
        hair += [*bezier((x, y), (x+dx*.3+dy*.12, y+dy*.3-dx*.12), (x+dx*.7+dy*.12, y+dy*.7-dx*.12), tip, 6), (u, v)]
    side = [*bezier((81.5, 41), (88, 37.5), (87, 51), (81.5, 55), 10), *bezier((81.5, 55), (80.5, 62), (77, 66), (75, 69), 6),
            *bezier((75, 69), (74, 80), (81, 81), (90, 83.5)), *bezier((90, 83.5), (104, 87), (111, 92), (113, 100))]
    draw.polygon([*hair, *side, *((120-x, y) for x, y in reversed(side))], fill=SHAPE)
    if coach:
        draw.polygon([(45, 75.5), (51, 80), (60, 82), (69, 80), (75, 75.5), (60, 104)], fill=CUT)
        draw.polygon([(55.5, 84), (64.5, 84), (62, 89), (66, 100), (54, 100), (58, 89)], fill=SHAPE)
    else:
        draw.line([(43, 78), (60, 93), (77, 78)], fill=CUT, width=4.5, joint='curve')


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
    def __init__(self, draw, factor, colours):
        self.draw, self.factor, self.colours = draw, factor, colours

    def __getattr__(self, name):
        method = getattr(self.draw, name)

        def call(points, **options):
            if 'width' in options:
                options['width'] = round(options['width']*self.factor)
            options['fill'] = self.colours[options['fill']]
            flat = [value for point in points for value in (point if isinstance(point, tuple) else (point,))]
            return method([value*self.factor for value in flat], **options)
        return call


def silhouette(kind, height):
    """Picture with transparent background, 1.2 times as wide as high, in the colours of the window."""
    return _silhouette(kind, height, (colour(SHAPE), colour(SHADE), colour(CUT)))


@functools.lru_cache(maxsize=32)
def _silhouette(kind, height, colours):
    from PIL import Image, ImageDraw
    image = Image.new('RGBA', (height*6//5*FINE, height*FINE))
    draw = Scaled(ImageDraw.Draw(image), height*FINE/100, dict(zip((SHAPE, SHADE, CUT), colours)))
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
