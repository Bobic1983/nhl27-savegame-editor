"""Player tab "X-Factor" (24.12.2026, user request): the three places on top, below them every X-Factor of the game in the groups of
its menu, each with its three levels as pictures.

A click on a level counts at once and can be undone on the page "Geändert". It goes to the next free place or replaces the one
marked on top; for an X-Factor the player already has it changes the level. Rules and names: nhl27_xfactors; pictures:
nhl27_gamefiles, without a game folder plain signs in the same colours.

For the own player of Be a Pro every level also shows its price in the game, in orange when his attributes are too low: the game takes such a
level away when it loads the save. Pointing at a level tells what it needs (31.12.2026, rules: nhl27_career).
"""
import tkinter as tk
from tkinter import font as tkfont, ttk

import nhl27_career as career
import nhl27_changes as changes
import nhl27_i18n as i18n
import nhl27_xfactors as xfactors
from nhl27_head_ui import WARNING
from nhl27_theme import (fit_text, ACCENT, ACCENT_DARK, BG, FIELD, FONT_FAMILY, LINE, LINE_STRONG, MUTED, RAISED, SELECT, SURFACE, TEXT)

COLOURS = {1: '#d8b25c', 2: '#86b7ff', 3: '#ff7d45'}        # gold, blue and red like the pictures of the game
SIGNS = {1: 'I', 2: 'II', 3: 'III'}


class XFactorTab:
    NOTE = 'Das Spiel ändert X-Factors auch selbst, vor allem zwischen zwei Saisons.'
    OWN_NOTE = ('Zahl: Preis in X-Factor-Punkten im Spiel, hier kostet es nichts. Orange: Attribut zu niedrig, das Spiel entfernt die Stufe '
                'beim Laden.')
    FULL = 'Alle drei Plätze sind belegt. Klicke oben zuerst den an, der ersetzt werden soll.'
    PLACE_HEIGHTS = (78, 48)        # the places on top, normal and for a low window
    SYMBOLS = (56, 48, 40, 34)      # sizes for the pictures of the levels, the largest that fits is taken
    GAP, HEAD = 8, 22               # space between two columns, height of a group title

    def __init__(self, app, notebook):
        self.app = app
        self.offset = None
        self.place = None           # place marked for replacing, None = the next free one
        self.stale, self.busy, self.failed = True, False, ''
        self.fonts = {size: tkfont.Font(root=app.root, family=FONT_FAMILY, size=size, weight='bold') for size in (9, 10, 11)}
        self.frame = ttk.Frame(notebook, padding=(12, 8))
        self.bar = tk.Canvas(self.frame, bg=BG, highlightthickness=0, height=self.PLACE_HEIGHTS[0], width=300)
        self.bar.pack(fill='x')
        line = ttk.Frame(self.frame)
        line.pack(fill='x', pady=(6, 4))
        for level in reversed(xfactors.LEVEL_NAMES):
            ttk.Label(line, text=xfactors.LEVEL_NAMES[level], foreground=COLOURS[level], font=(FONT_FAMILY, 10, 'bold')).pack(
                side='right', padx=(12, 0))
        self.caption = tk.StringVar()
        self.caption_label = ttk.Label(line, textvariable=self.caption, justify='left', wraplength=600)
        fit_text(self.caption_label, 700).pack(side='left', fill='x', expand=True)
        box = ttk.Frame(self.frame)
        box.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(box, bg=BG, highlightthickness=0, height=160)
        scroll = ttk.Scrollbar(box, orient='vertical', command=self.canvas.yview)
        scroll.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=scroll.set)
        # Per canvas: (x1, y1, x2, y2, what a click there does) and the pictures it shows.
        self.spots, self.shown = {self.bar: [], self.canvas: []}, {self.bar: [], self.canvas: []}
        for canvas in (self.bar, self.canvas):
            canvas.bind('<Configure>', lambda _event: self.draw())
            canvas.bind('<Button-1>', self.clicked)
            canvas.bind('<Motion>', self.moved)
            canvas.bind('<Leave>', self.left)
        for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.canvas.bind(event, self.wheel)
        self.frame.bind('<Map>', lambda _event: self.refresh() if self.stale else None)

    # -------------------------------------------------------- player
    def show(self, offset):
        """Another player, or this one changed."""
        if offset != self.offset:
            self.place = None
            self.canvas.yview_moveto(0)
        self.offset, self.failed = offset, ''
        self.changed()

    def changed(self):
        """Something shown here is different now. Drawing waits until the tab is open."""
        self.stale = True
        if self.frame.winfo_ismapped():
            self.refresh()

    def set_busy(self, busy):
        self.busy = busy

    def ready(self):
        return self.offset is not None and self.app.document is not None and self.app.is_nhl27

    def items(self):
        """[(number, level)] the player has now."""
        doc = self.app.document
        return xfactors.chosen({key: doc.pending.get((self.offset, key), doc.original(self.offset, key)) for key in xfactors.KEYS})

    def own_player(self):
        """The document if the rules of Be a Pro count for this player, else None."""
        doc = self.app.document
        return doc if career.available(doc) and doc.own_player(self.offset) else None

    def needs(self, number, level):
        """What a level needs, as text; empty if nothing."""
        return ' · '.join('hängt an der Karriere, siehe Voraussetzungen im Spiel' if name in career.COUNTERS else
                          f"{changes.RATING_LABELS[self.app.document.career.role.goalie]['active_'+name]} ab {least} (jetzt {now})"
                          for name, least, now in career.needs(self.app.document, number, level))

    def target(self, items):
        """Place the next X-Factor goes to, or None when all are taken and none is marked."""
        if self.place is not None and self.place < len(items):
            return self.place
        return len(items) if len(items) < xfactors.PLACES else None

    # -------------------------------------------------------- drawing
    def refresh(self):
        self.stale = False
        self.draw()

    def draw(self):
        height = self.PLACE_HEIGHTS[1 < self.frame.winfo_height() < 330]
        if int(self.bar.cget('height')) != height:
            self.bar.configure(height=height)
        for canvas in (self.bar, self.canvas):
            canvas.delete('all')
            self.spots[canvas], self.shown[canvas] = [], []
        if not self.ready():
            self.caption.set('Spieler auswählen')
            return
        items = self.items()
        target = self.target(items)
        self.draw_places(items, target, height)
        self.draw_choices(dict(items), self.app.document.position(self.offset) == 4)
        for canvas in (self.bar, self.canvas):
            canvas.create_rectangle(0, 0, 0, 0, outline='', width=2, tags='hover')
        self.tell()

    def tell(self, choice=None):
        """The line above the levels; choice: (number, level) under the mouse."""
        items, own = self.items(), self.own_player()
        target = self.target(items)
        lost = next((item for item in items if own and not career.allowed(own, *item)), None)
        warning = bool(self.failed)
        if self.failed:
            text = self.failed
        elif own and choice:
            number, level = choice
            text = f'{xfactors.name(number)} · {xfactors.LEVEL_NAMES[level]} · {self.needs(number, level) or "keine Voraussetzungen"}'
            warning = not career.allowed(own, number, level)
        elif lost:
            text, warning = f'Das Spiel wird {xfactors.name(lost[0])} entfernen · {self.needs(*lost)}', True
        elif target is None:
            text = 'Stufe unten anklicken. Zum Ersetzen zuerst oben den Platz wählen.'
        elif target < len(items):
            text = f'Der nächste Klick unten ersetzt Platz {target+1}.'
        else:
            text = f'Platz {target+1} ist frei: Klicke unten auf eine Stufe.'
        self.caption.set(text)
        self.caption_label.configure(foreground=WARNING if warning else TEXT)

    def fitting(self, text, width):
        """The largest font size with which the text fits into one line."""
        return next((size for size in (11, 10, 9) if self.fonts[size].measure(i18n.tr(text)) <= width), 9)

    def label(self, number, width):
        """The name for a cell of this width. Tk breaks lines at spaces only, so a hyphen gets its line break here."""
        text = i18n.tr(xfactors.name(number)).replace('\u00a0', ' ')
        return text if self.fonts[9].measure(text) <= width else text.replace('-', '-\n')

    def symbol(self, canvas, number, level, x, y, size):
        """The picture of the game, or a plain sign when there is none."""
        picture = self.app.head_tab.pictures.get(('xfactor', number*10+level), size)
        if picture is not None:
            self.shown[canvas].append(picture)
            canvas.create_image(x, y, image=picture)
            return
        half, colour = size*2//5, COLOURS.get(level, MUTED)
        canvas.create_polygon(x, y-half, x+half, y, x, y+half, x-half, y, fill=FIELD, outline=colour, width=2)
        canvas.create_text(x, y, text=SIGNS.get(level, '?'), fill=colour, font=(FONT_FAMILY, max(8, size//5), 'bold'))

    def draw_places(self, items, target, height):
        bar, low = self.bar, height == self.PLACE_HEIGHTS[1]
        card = (bar.winfo_width()-(xfactors.PLACES-1)*self.GAP)//xfactors.PLACES
        if card < 100:
            return
        size, own = 38 if low else 62 if card >= 250 else 46, self.own_player()
        first, second = (16, 34) if low else (36, 59)
        for place in range(xfactors.PLACES):
            x, used, marked = place*(card+self.GAP), place < len(items), place == target
            box, middle, left, right = (x+1, 1, x+card-2, height-2), x+8+size//2, x+size+16, x+card-12
            bar.create_rectangle(*box, fill=ACCENT_DARK if marked else RAISED if used else FIELD, outline=ACCENT if marked else LINE,
                                 width=2 if marked else 1)
            if not low:
                bar.create_text(left, 15, anchor='w', text=f'PLATZ {place+1}', fill=TEXT if marked else MUTED, font=(FONT_FAMILY, 8, 'bold'))
            if not used:
                half = size*2//5
                bar.create_polygon(middle, height//2-half, middle+half, height//2, middle, height//2+half, middle-half, height//2,
                                   fill='', outline=MUTED if marked else LINE_STRONG, dash=(3, 3))
                bar.create_text(left, height//2 if low else first, anchor='w', text='Frei', fill=TEXT if marked else MUTED,
                                font=(FONT_FAMILY, 11, 'bold'))
                continue
            number, level = items[place]
            self.spots[bar].append((*box, ('mark', place)))
            self.symbol(bar, number, level, middle, height//2, size)
            text = xfactors.name(number)
            bar.create_text(left, first, anchor='w', text=text, fill=TEXT, font=(FONT_FAMILY, self.fitting(text, right-left), 'bold'))
            lost = own is not None and not career.allowed(own, number, level)
            bar.create_text(left, second, anchor='w', text=xfactors.LEVEL_NAMES.get(level, f'Stufe {level}'), fill=WARNING if lost else COLOURS.get(level, MUTED),
                            font=(FONT_FAMILY, 10, 'bold'))
            remove = bar.create_text(right, second, anchor='e', text='Entfernen', fill=TEXT if marked else MUTED, font=(FONT_FAMILY, 9, 'underline'))
            x1, y1, x2, y2 = bar.bbox(remove)
            self.spots[bar].append((x1-4, y1-3, x2+4, y2+3, ('remove', place)))

    def draw_choices(self, items, goalie):
        canvas, width, gap = self.canvas, self.canvas.winfo_width(), self.GAP
        if width < 100:
            return
        groups = [(title.upper(), list(names)) for title, names in xfactors.groups(goalie)]
        # Name on the left, its three levels on the right: as many columns as the longest word of a name allows.
        word = 20+max(self.fonts[9].measure(part) for _, names in groups for number in names for part in self.label(number, 0).split())
        columns = next((n for n in ((5, 3, 2) if goalie else (4, 2)) if (width+gap)//n-gap >= word+3*(self.SYMBOLS[-1]+4)), 1)
        cell = (width+gap)//columns-gap
        if goalie:                  # one group only: its X-Factors side by side
            title, names = groups[0]
            groups = [('' if column else title, names[column::columns]) for column in range(columns)]
        stacks = [groups[column::columns] for column in range(columns)]
        rows = max(sum(len(names) for _, names in stack) for stack in stacks)
        free = canvas.winfo_height()-max(map(len, stacks))*(self.HEAD+gap)+gap
        size = next((size for size in self.SYMBOLS if rows*(size+8) <= free and 3*(size+4) <= cell-word), self.SYMBOLS[-1])
        bottoms = []
        for column, stack in enumerate(stacks):
            x, y = column*(cell+gap), 0
            for title, names in stack:
                canvas.create_text(x+1, y+9, anchor='w', text=title, fill=MUTED, font=(FONT_FAMILY, 9, 'bold'))
                y += self.HEAD
                for number in names:
                    self.draw_cell(x, y, cell, size, number, items.get(number))
                    y += size+8
                y += gap
            bottoms.append(y)
        # The note fills the space below the shortest group; for goalies there is only one, it goes below everything.
        column = bottoms.index(min(bottoms))
        note = canvas.create_text(1 if goalie else column*(cell+gap)+1, max(bottoms) if goalie else bottoms[column], anchor='nw',
                                  text=self.OWN_NOTE if self.own_player() else self.NOTE,
                                  width=(width if goalie else cell)-4, fill=MUTED, font=(FONT_FAMILY, 9))
        canvas.configure(scrollregion=(0, 0, width, max(max(bottoms)-gap, canvas.bbox(note)[3])))

    def draw_cell(self, x, y, width, size, number, has):
        canvas, step, centre, half = self.canvas, size+4, y+size//2+2, size//2+1
        own = self.own_player()
        canvas.create_rectangle(x+1, y, x+width-2, y+size+4, fill=ACCENT_DARK if has else SURFACE, outline=ACCENT if has else LINE)
        space = width-3*step-14
        canvas.create_text(x+8, centre, anchor='w', text=self.label(number, space), width=space, fill=TEXT, font=(FONT_FAMILY, 9, 'bold'))
        for place, level in enumerate(xfactors.LEVEL_NAMES):
            middle = x+width-4-(2-place)*step-step//2
            box = (middle-half, centre-half, middle+half, centre+half)
            if level == has:
                canvas.create_rectangle(*box, fill=FIELD, outline=SELECT, width=2)
            self.symbol(canvas, number, level, middle, centre, size)
            if own and (number, level) in own.career.role.rules:
                price = canvas.create_text(middle+half-2, centre+half-1, anchor='se', text=str(own.career.role.rules[number, level][0]), tags='price',
                                           fill=TEXT if career.allowed(own, number, level) else WARNING, font=(FONT_FAMILY, 9, 'bold'))
                x1, y1, x2, y2 = canvas.bbox(price)
                canvas.tag_lower(canvas.create_rectangle(x1-2, y1, x2+1, y2, fill=BG, outline=''), price)
            self.spots[canvas].append((*box, ('choose', number, level)))

    # -------------------------------------------------------- mouse
    def spot_at(self, event):
        """The last one drawn wins: "Entfernen" lies on its place."""
        canvas = event.widget
        x, y = canvas.canvasx(event.x), canvas.canvasy(event.y)
        return next((spot for spot in reversed(self.spots[canvas]) if spot[0] <= x <= spot[2] and spot[1] <= y <= spot[3]), None)

    def moved(self, event):
        spot = None if self.busy else self.spot_at(event)
        event.widget.configure(cursor='hand2' if spot else '')
        if spot:
            event.widget.coords('hover', *spot[:4])
        event.widget.itemconfigure('hover', outline=SELECT if spot else '')
        if self.ready() and self.own_player():
            self.tell(spot[4][1:] if spot and spot[4][0] == 'choose' else None)

    def left(self, event):
        event.widget.itemconfigure('hover', outline='')
        if self.ready() and self.own_player():
            self.tell()

    def clicked(self, event):
        spot = self.spot_at(event)
        if spot and not self.busy and self.ready():
            action, *values = spot[4]
            getattr(self, action)(*values)

    def wheel(self, event):
        if self.canvas.yview() != (0.0, 1.0):
            steps = (-1 if event.num == 4 else 1) if getattr(event, 'num', None) in (4, 5) else -event.delta/120
            total = max(1, float(str(self.canvas.cget('scrollregion')).split()[3]))
            self.canvas.yview_moveto(self.canvas.yview()[0]+steps*70/total)
        return 'break'

    # -------------------------------------------------------- changes
    def mark(self, place):
        """The next X-Factor replaces this place; a second click takes that back."""
        self.failed, self.place = '', None if place == self.place else place
        self.refresh()

    def remove(self, place):
        items = self.items()
        number, _ = items.pop(place)
        self.place = None
        self.take(items, f'X-Factor entfernt: {xfactors.name(number)}.')

    def choose(self, number, level):
        items = self.items()
        known, target = [has for has, _ in items], self.target(items)
        if number in known:
            place = known.index(number)
        elif target is None:
            self.failed = self.FULL
            self.refresh()
            return
        else:
            place = target
        items[place:place+1] = [(number, level)]
        self.take(items, f'X-Factor geändert: {xfactors.name(number)} ({xfactors.LEVEL_NAMES[level]}).')

    def take(self, items, message):
        self.failed = ''
        try:
            self.app.document.stage(self.offset, xfactors.fields(items))
        except ValueError as error:
            self.failed = str(error)
        else:
            self.app.player_changed(self.offset, message)
        self.refresh()
