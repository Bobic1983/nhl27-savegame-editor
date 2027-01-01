"""Player tab "Aussehen" (24.12.2026, user request): portrait, 3D head, eyes, hair and beard, laid out like the page
"Charakter" of the game.

On top the tiles, below them all choices for the selected tile as pictures; a click counts at once and can be undone on the
page "Geändert". No extra window. Rules and lists: nhl27_heads; pictures: nhl27_gamefiles, straight from the game folder. A
process of its own looks once through its directories; without them the tab shows names and numbers.
"""
import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
from collections import OrderedDict
from pathlib import Path
from tkinter import ttk, filedialog

import nhl27_gamefiles as gamefiles
import nhl27_heads as heads
import nhl27_logos as logos
import nhl27_placeholder as placeholder
import nhl27_portraits as portraits
from nhl27_fields import FIELD_MAP
from nhl27_theme import (fit_text, ACCENT, ACCENT_DARK, BG, DISABLED_FG, FIELD, FONT_FAMILY, LINE, LINE_STRONG, MUTED, RAISED,
                         SURFACE, TEXT)

TILES = (('PORTRÄT', (('portrait_id', 'Bild'),)),
         ('KOPF', (('head_id', 'Kopf'),)),
         ('AUGEN', (('eye_color', 'Farbe'), ('brow_id', 'Brauen'), ('brow_color', 'Farbe'))),
         ('HAARE', (('hair_id', 'Frisur'), ('hair_color', 'Farbe'))),
         ('BART', (('beard_type', 'Form'), ('beard_color', 'Farbe'), ('beard_start', 'zu Beginn'), ('beard_max', 'höchstens'))))
PICTURES = {'portrait_id': 'portrait', 'crest': 'team', 'logo': 'logo', 'head_id': 'head', 'hair_id': 'hair', 'hair_color': 'hair_color', 'brow_color': 'hair_color', 'eye_color': 'eye_color',
            'brow_id': 'brow', 'beard_type': 'beard', 'beard_color': 'beard_color', 'beard_start': 'beard_length',
            'beard_max': 'beard_length', 'coach': 'coach'}         # field of the save -> kind of picture
MEN, WOMEN, REAL = 'Männer', 'Frauen', 'Echte Spieler'
EVERY, FREE, OWN = 'Alle', 'Unbenutzt', 'Eigene Gesichter'     # portraits; the last ones are added to the game
ADDED = range(portraits.NUMBERS.start, portraits.OWN_NUMBERS.stop)
SKINS = {'Alle': (0, 99), 'Hell': (1, 2), 'Mittel': (3, 5), 'Dunkel': (6, 99)}
WARNING = '#ffb067'


class Pictures:
    """Small pictures for the tab, the least recently used ones are dropped."""
    LIMIT = 700

    def __init__(self, app):
        self.app = app
        self.known = OrderedDict()

    def source(self, key, value, head):
        """(kind, number) of the picture for a value of the save."""
        if key == 'coach_head':                     # heads of coaches: the portrait that belongs to them
            key, value = 'coach', heads.coach_portrait(value)
        if key == 'logo':                           # some logos have another number in the save than their picture
            value = logos.picture(value)
        if key == 'hair_id' and value == heads.OWN_HAIR:
            key, value = 'head_id', head            # own hair: the picture of the person
        if key == 'head_id' and value < 100000:     # licensed heads have no menu picture; same number = same person's portrait
            key = 'portrait_id'
        return PICTURES[key], value

    def ready(self, source, size):
        """(True, picture or None) when it was loaded before."""
        if (source, size) not in self.known:
            return False, None
        self.known.move_to_end((source, size))
        return True, self.known[source, size]

    def load(self, source, size):
        from PIL import Image, ImageTk
        image, picture = self.app.images.open(*source), None
        if image is not None:
            box = size if isinstance(size, tuple) else (size, size)         # (width, height): the whole picture
            if image.width > image.height and box is not size:              # portraits: the face fills the cell
                left = (image.width-image.height)//2
                image = image.crop((left, 0, left+image.height, image.height))
            image.thumbnail(box, Image.Resampling.LANCZOS)
            try:
                picture = ImageTk.PhotoImage(image, master=self.app.root)
            except tk.TclError:
                pass
        self.known[source, size] = picture
        while len(self.known) > self.LIMIT:
            self.known.popitem(last=False)
        return picture

    def get(self, source, size):
        ready, picture = self.ready(source, size)
        return picture if ready else self.load(source, size)


class Gallery:
    """Scrolling grid of pictures; only the visible cells are drawn, their pictures follow in small steps."""
    CAPTION = 30
    SIZES = ((104, 88), (80, 64))       # cell and picture, normal and for a low window

    def __init__(self, parent, pictures, choose):
        self.pictures, self.choose = pictures, choose
        self.box = ttk.Frame(parent)
        self.canvas = tk.Canvas(self.box, bg=BG, highlightthickness=0, height=160)
        self.bar = ttk.Scrollbar(self.box, orient='vertical', command=self.canvas.yview)
        self.bar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=self.scrolled)
        self.key, self.head, self.items, self.current = 'head_id', None, [], None
        self.enabled = True
        self.waiting, self.job, self.shown = [], None, []       # pictures still to load, their after() job, drawn pictures
        self.range = None
        self.laid = None            # (columns, visible) of the last layout
        self.CELL, self.PICTURE = self.SIZES[0]
        self.canvas.bind('<Configure>', lambda _event: self.layout())
        self.canvas.bind('<Button-1>', self.clicked)
        self.canvas.bind('<Motion>', self.moved)
        self.canvas.bind('<Leave>', lambda _event: self.canvas.itemconfigure('hover', outline=''))
        for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.canvas.bind(event, self.wheel)

    # -------------------------------------------------------- content
    def show(self, key, head, items, current, jump):
        """items: [(value, caption)]; jump: scroll to the current value (otherwise the position stays)."""
        self.key, self.head, self.items, self.current = key, head, items, current
        self.layout()
        if jump:
            self.jump()

    def jump(self):
        row = next((i for i, (value, _) in enumerate(self.items) if value == self.current), 0)//self.columns
        visible = self.canvas.winfo_height()/(self.CELL+self.CAPTION)
        total = max(1, self.rows)
        self.canvas.yview_moveto(max(0, (row-max(0, visible-1)/2)/total))
        self.draw()

    @property
    def columns(self):
        return max(1, self.canvas.winfo_width()//self.CELL)

    @property
    def rows(self):
        return -(-len(self.items)//self.columns)

    def layout(self):
        self.CELL, self.PICTURE = self.SIZES[1 < self.canvas.winfo_height() < 2*(self.SIZES[0][0]+self.CAPTION)]
        self.canvas.configure(scrollregion=(0, 0, self.columns*self.CELL, max(1, self.rows*(self.CELL+self.CAPTION))))
        self.range = None
        laid, self.laid = self.laid, (self.columns, self.canvas.winfo_height() > 1)
        if laid != self.laid:       # first time visible, or another width: the current picture stays in sight
            self.jump()
        else:
            self.draw()

    def scrolled(self, first, last):
        self.bar.set(first, last)
        self.draw()

    def draw(self):
        height = self.CELL+self.CAPTION
        top = int(self.canvas.canvasy(0)//height)
        bottom = int(self.canvas.canvasy(max(1, self.canvas.winfo_height()))//height)+1
        if self.range == (top, bottom):
            return
        self.range = (top, bottom)
        self.canvas.delete('all')
        self.waiting, self.shown = [], []
        for index in range(max(0, top)*self.columns, min(len(self.items), max(0, bottom)*self.columns)):
            value, caption = self.items[index]
            x, y = index % self.columns*self.CELL, index//self.columns*height
            chosen = value == self.current
            self.canvas.create_rectangle(x+3, y+3, x+self.CELL-3, y+height-3, fill=ACCENT_DARK if chosen else SURFACE,
                                         outline=ACCENT if chosen else LINE, width=2 if chosen else 1)
            self.canvas.create_text(x+self.CELL//2, y+self.CELL+self.CAPTION//2-5, text=caption, width=self.CELL-12, justify='center',
                                    fill=TEXT if self.enabled else DISABLED_FG, font=(FONT_FAMILY, 8))
            source = self.pictures.source(self.key, value, self.head)
            ready, picture = self.pictures.ready(source, self.PICTURE)
            if ready:
                self.place(x, y, picture)
            else:
                self.waiting.append((x, y, source))
        self.canvas.create_rectangle(0, 0, 0, 0, outline='', width=2, tags='hover')
        if self.waiting and self.job is None:
            self.job = self.pictures.app.root.after(1, self.load_some)
        if not self.items:
            self.canvas.create_text(12, 14, anchor='nw', text='Nichts gefunden.', fill=MUTED, font=(FONT_FAMILY, 10))

    def place(self, x, y, picture):
        if picture is not None:
            self.shown.append(picture)
            self.canvas.create_image(x+self.CELL//2, y+6+self.PICTURE//2, image=picture, state='normal')

    def load_some(self):
        self.job = None
        for x, y, source in self.waiting[:6]:
            self.place(x, y, self.pictures.get(source, self.PICTURE))
        self.canvas.tag_raise('hover')
        self.waiting = self.waiting[6:]
        if self.waiting:
            self.job = self.pictures.app.root.after(5, self.load_some)

    # -------------------------------------------------------- mouse
    def index_at(self, event):
        column, row = int(self.canvas.canvasx(event.x)//self.CELL), int(self.canvas.canvasy(event.y)//(self.CELL+self.CAPTION))
        index = row*self.columns+column
        return index if 0 <= column < self.columns and 0 <= row and index < len(self.items) else None

    def clicked(self, event):
        index = self.index_at(event)
        if index is not None and self.enabled:
            self.choose(self.key, self.items[index][0])

    def moved(self, event):
        index = self.index_at(event)
        if index is None or not self.enabled:
            self.canvas.itemconfigure('hover', outline='')
            return
        x, y = index % self.columns*self.CELL, index//self.columns*(self.CELL+self.CAPTION)
        self.canvas.coords('hover', x+3, y+3, x+self.CELL-3, y+self.CELL+self.CAPTION-3)
        self.canvas.itemconfigure('hover', outline=LINE_STRONG if self.items[index][0] != self.current else ACCENT)

    def wheel(self, event):
        if self.canvas.yview() != (0.0, 1.0):
            steps = (-1 if event.num == 4 else 1) if getattr(event, 'num', None) in (4, 5) else -event.delta/120
            region = max(1, self.rows*(self.CELL+self.CAPTION))
            self.canvas.yview_moveto(self.canvas.yview()[0]+steps*70/region)
        return 'break'


class HeadTab:
    NOTE = 'Kopf, Frisur, Augenbrauen und Bart aus dem Editor sind im Spiel bestätigt. Das Porträt bleibt gleich.'
    PORTRAIT_NOTE = 'Das Porträt ist das Bild in den Menüs. Der 3D-Kopf bleibt gleich.'
    OWN_PORTRAIT_NOTE = 'Dieses Foto zeigt die Einblendung in der Partie. Die Menüs zeigen den 3D-Kopf.'
    NO_PICTURES = ('Noch ohne Bilder. Klicke hier oder oben auf „eboot.bin auswählen …“ und wähle die Datei im Ordner deines Spiels, '
                   'dann liest der Editor die Bilder daraus. Das Spiel wird dabei nicht verändert.')
    auto_read = False           # read the game folder without asking when it is known; switched on by nhl_editor.main

    def __init__(self, app, notebook):
        self.app = app
        self.offset = None
        self.key = 'head_id'
        self.stale = True
        self.busy = False
        self.child, self.lines, self.reading, self.failed = None, None, '', ''
        self.watchers = []          # called when the state of the pictures changed (coach panel)
        self.pictures = Pictures(app)
        self.frame = ttk.Frame(notebook, padding=(12, 8))
        self.bar = tk.Canvas(self.frame, bg=BG, highlightthickness=0, height=100, width=300)
        self.bar.pack(fill='x')
        self.boxes, self.bar_pictures = [], []          # (x1, y1, x2, y2, key) of the tiles
        line = ttk.Frame(self.frame)
        line.pack(fill='x', pady=(4, 4))
        self.caption = tk.StringVar()
        self.filters = ttk.Frame(line)
        self.filters.pack(side='right')
        fit_text(ttk.Label(line, textvariable=self.caption, font=(FONT_FAMILY, 11, 'bold'), justify='left', wraplength=700), 700).pack(
            side='left', fill='x', expand=True)
        self.group = tk.StringVar(value=MEN)
        self.portrait_group = tk.StringVar(value=EVERY)
        self.skin = tk.StringVar(value='Alle')
        self.search = tk.StringVar()
        self.group_box = ttk.Combobox(self.filters, textvariable=self.group, values=(MEN, WOMEN, REAL), state='readonly', width=16)
        self.own_button = ttk.Button(self.filters, text='Eigenes Bild …', command=self.own_picture)
        self.group_box.pack(side='left')
        self.skin_label = ttk.Label(self.filters, text='Haut', style='Filter.TLabel')
        self.skin_label.pack(side='left', padx=(8, 4))
        self.skin_box = ttk.Combobox(self.filters, textvariable=self.skin, values=tuple(SKINS), state='readonly', width=7)
        self.skin_box.pack(side='left')
        self.search_label = ttk.Label(self.filters, text='Suche', style='Filter.TLabel')
        self.search_label.pack(side='left', padx=(8, 4))
        self.search_entry = ttk.Entry(self.filters, textvariable=self.search, width=14)
        self.search_entry.pack(side='left')
        foot = ttk.Frame(self.frame)
        foot.pack(side='bottom', fill='x', pady=(6, 0))
        self.note = tk.StringVar(value=self.NOTE)
        self.note_label = ttk.Label(foot, textvariable=self.note, foreground=MUTED, justify='left', wraplength=560)
        fit_text(self.note_label, 900).pack(side='left', fill='x', expand=True)
        self.note_label.bind('<Button-1>', self.note_clicked)
        self.gallery = Gallery(self.frame, self.pictures, self.choose)
        self.gallery.box.pack(fill='both', expand=True)
        for box in (self.group_box, self.skin_box):
            box.bind('<<ComboboxSelected>>', lambda _event: self.show_gallery(True))
        self.search.trace_add('write', lambda *_: self.show_gallery(True))
        self.bar.bind('<Configure>', lambda _event: self.draw_bar())
        self.bar.bind('<Button-1>', self.bar_clicked)
        self.frame.bind('<Map>', self.mapped)
        self.frame.bind('<Destroy>', lambda event: self.stop_reading() if event.widget is self.frame else None)

    # -------------------------------------------------------- player
    def show(self, offset):
        """Another player, or this one changed. Drawing waits until the tab is open."""
        moved, self.offset = offset != self.offset, offset
        self.failed = ''
        self.stale = True
        if self.frame.winfo_ismapped():
            self.refresh(jump=moved)

    def mapped(self, _event=None):
        if self.stale:
            self.refresh(jump=True)
        self.read_if_needed()

    def set_busy(self, busy):
        self.busy = busy
        on = not busy and self.offset is not None
        for widget, state in ((self.group_box, 'readonly'), (self.skin_box, 'readonly'), (self.search_entry, 'normal')):
            widget.configure(state=state if on else 'disabled')
        self.own_button.configure(state='normal' if on else 'disabled')
        self.app.folder_button.configure(state='disabled' if self.child else 'normal')
        if self.gallery.enabled != on:
            self.gallery.enabled = on
            self.gallery.range = None
            self.gallery.draw()

    def values(self, stored=False):
        doc = self.app.document
        return {key: doc.original(self.offset, key) if stored else doc.pending.get((self.offset, key), doc.original(self.offset, key))
                for key in ('portrait_id', *heads.KEYS)}

    @staticmethod
    def offered(key, now):
        """Whether this player can have another value here."""
        return key == 'portrait_id' or bool(heads.options(key, now['head_id']))

    def refresh(self, jump=False):
        self.stale = False
        if self.app.document is None or not self.app.is_nhl27:
            self.offset = None
        if self.offset is None:
            self.caption.set('Spieler auswählen')
            self.draw_bar()
            self.gallery.show('head_id', None, [], None, False)
            self.set_busy(self.busy)
            self.show_note()
            return
        now = self.values()
        if jump:                # start with the kind of head the player has
            group = {'real': REAL, 'female': WOMEN}.get(heads.kind(now['head_id']), MEN)
            if self.group.get() != group:
                self.group.set(group)
        if not self.offered(self.key, now):
            self.key = 'head_id'
        self.draw_bar()
        self.show_gallery(jump)
        self.set_busy(self.busy)
        self.show_note()

    def portrait_names(self):
        """({portrait: name}, portraits in use): whoever has it in this save, otherwise the player of the game it belongs to."""
        doc, used = self.app.document, {}
        for offset, player in doc.players.items():
            used.setdefault(doc.pending.get((offset, 'portrait_id'), player.portrait_id), player.full_name)
        names = {number: head.name for number, head in heads.HEADS.items() if head.real}
        # Be a Pro: the menus show the 3D head of the own player, but the TV graphics of a game this portrait (user, 31.12.2026).
        own = self.offset is not None and doc.own_player(self.offset)
        return {**names, **used, 0: 'Standard des Spiels' if own else 'Standard-Silhouette'}, used.keys()

    def label(self, key, value):
        if key == 'portrait_id':
            name = self.portrait_names()[0].get(value)
            return f'Porträt {value} · {name}' if name else f'Porträt {value}'
        return heads.CHOICES[key].get(value, f'Unbekannt [{value}]')

    def show_caption(self, now):
        old = self.values(stored=True)
        text, field = self.label(self.key, now[self.key]), FIELD_MAP[self.key].label
        if self.key != 'portrait_id' and not text.startswith(field):        # not "Kopf: Kopf 100239"
            text = f'{field}: {text}'
        if now[self.key] != old[self.key]:
            before = f'Porträt {old[self.key]}' if self.key == 'portrait_id' else self.label(self.key, old[self.key])
            text += f' · vorher {before}'
        self.caption.set(text)

    # -------------------------------------------------------- tiles
    def draw_bar(self):
        bar, width = self.bar, self.bar.winfo_width()
        bar.delete('all')
        self.boxes, self.bar_pictures = [], []
        if width < 50:
            return
        gap, space, number = 12, 4, sum(len(tiles) for _, tiles in TILES)
        size = max(30, min(84, (width-gap*(len(TILES)-1)-space*(number-len(TILES)))//number))
        if bar.winfo_reqheight() != size+36:
            bar.configure(height=size+36)
        now = self.values() if self.offset is not None and self.app.document is not None else None
        changed = {key for key in now if (self.offset, key) in self.app.document.pending} if now else set()
        x = 0
        for title, tiles in TILES:
            bar.create_text(x, 8, anchor='w', text=title, fill=MUTED, font=(FONT_FAMILY, 9, 'bold'))
            for key, name in tiles:
                usable = now is not None and self.offered(key, now)
                chosen = usable and key == self.key
                bar.create_rectangle(x+1, 19, x+size-1, 19+size, fill=ACCENT_DARK if chosen else RAISED if usable else FIELD,
                                     outline=ACCENT if chosen else LINE, width=2 if chosen else 1)
                picture = self.pictures.get(self.pictures.source(key, now[key], now['head_id']), size-8) if usable else None
                if picture is not None:
                    self.bar_pictures.append(picture)
                    bar.create_image(x+size//2, 19+size//2, image=picture)
                elif usable:
                    bar.create_text(x+size//2, 19+size//2, text=self.label(key, now[key]), width=size-6, justify='center', fill=TEXT,
                                    font=(FONT_FAMILY, 8))
                bar.create_text(x+size//2, 19+size+9, text=name, fill=ACCENT if key in changed else TEXT if usable else DISABLED_FG,
                                font=(FONT_FAMILY, 8))
                if usable:
                    self.boxes.append((x, 19, x+size, 19+size+16, key))
                x += size+space
            x += gap-space

    def bar_clicked(self, event):
        for x1, y1, x2, y2, key in self.boxes:
            if x1 <= event.x < x2 and y1 <= event.y <= y2:
                self.select(key)

    def select(self, key):
        self.key = key
        self.draw_bar()
        self.show_gallery(True)
        self.show_note()

    # -------------------------------------------------------- choices
    def portraits(self):
        """All portraits of the game and of the mod, or those nobody has in this save, or only the own faces."""
        (names, used), numbers = self.portrait_names(), self.app.images.numbers('portrait')
        if self.portrait_group.get() == FREE:
            numbers = numbers-used-{0}
        elif self.portrait_group.get() == OWN:
            numbers = self.added_portraits()
        words = self.search.get().casefold().split()
        found = [(number, names.get(number) or str(number)) for number in sorted(numbers)]
        return [(number, text) for number, text in found if all(word in f'{text} {number}'.casefold() for word in words)]

    def added_portraits(self):
        """Portraits that are not from the game itself: of a mod, of the portrait pack, or pictures of the user."""
        return {number for number in self.app.images.numbers('portrait') if number in ADDED}

    def own_picture(self):
        if not self.busy and self.offset is not None:
            self.app.league_page.portrait_page.add_for(self.offset)

    def items(self, now):
        if self.key == 'portrait_id':
            return self.portraits()
        if self.key != 'head_id':
            return [(value, self.label(self.key, value)) for value in heads.options(self.key, now['head_id'])]
        group, (low, high) = self.group.get(), SKINS.get(self.skin.get(), SKINS['Alle'])
        words = self.search.get().casefold().split()
        found = []
        for head in heads.HEADS.values():
            if (head.real if group == REAL else not head.real and head.female == (group == WOMEN)) and (
                    low == 0 or head.skin is not None and low <= head.skin <= high):
                text = head.label.casefold()
                if all(word in text for word in words):
                    found.append(head)
        found.sort(key=lambda h: (h.name.split()[-1].casefold(), h.name.casefold(), h.number) if h.real else ('', '', (h.skin, h.number)))
        return [(h.number, h.name or str(h.number)) for h in found]

    def show_gallery(self, jump=False):
        if self.offset is None or self.app.document is None:
            return
        now = self.values()
        self.show_caption(now)
        self.show_filters()
        self.gallery.show(self.key, now['head_id'], self.items(now), now[self.key], jump)

    def show_filters(self):
        """Filters of the long lists: heads by kind and skin, portraits by use."""
        portraits = self.key == 'portrait_id'
        if not portraits and self.key != 'head_id':
            self.filters.pack_forget()
            return
        if not self.filters.winfo_manager():
            self.filters.pack(side='right')
        groups = (EVERY, FREE, *((OWN,) if self.added_portraits() else ())) if portraits else (MEN, WOMEN, REAL)
        self.group_box.configure(textvariable=self.portrait_group if portraits else self.group, values=groups)
        if not portraits:
            self.own_button.pack_forget()
        elif not self.own_button.winfo_manager():
            self.own_button.pack(side='left', padx=(0, 8), before=self.group_box)
        for widget, space in ((self.skin_label, (8, 4)), (self.skin_box, 0)):
            if portraits:
                widget.pack_forget()
            elif not widget.winfo_manager():
                widget.pack(side='left', padx=space, before=self.search_label)

    def choose(self, key, value):
        """A picture was clicked: takes effect at once."""
        app = self.app
        if self.busy or self.offset is None or app.document is None:
            return
        if key == 'portrait_id':                # an input of the player form
            app.assign_portrait(value)
            self.refresh()
            return
        now, old = self.values(), self.values(stored=True)
        if value == now[key]:
            return
        self.failed = ''
        try:
            if key == 'head_id':
                values = heads.change(value, now, old)
            else:
                values = heads.with_beard({key: value}, now)
            app.document.stage(self.offset, values)
        except ValueError as error:
            self.failed = str(error)
            self.show_note()
            return
        others = heads.areas(k for k in values if k != key and values[k] != now[k]) if key == 'head_id' else []
        text = f'{FIELD_MAP[key].label} geändert: {self.label(key, value)}.'
        if others:
            text += ' Mitgeändert: ' + ', '.join(others) + '.'
        app.player_changed(self.offset, text)
        self.refresh()

    # -------------------------------------------------------- pictures from the game folder
    def show_note(self):
        own = self.offset is not None and self.app.document is not None and self.app.document.own_player(self.offset)
        text, colour = (self.OWN_PORTRAIT_NOTE if own else self.PORTRAIT_NOTE) if self.key == 'portrait_id' else self.NOTE, MUTED
        if self.failed:
            text, colour = self.failed, WARNING
        elif self.reading:
            text = self.reading
        elif self.app.images.game is None and not (self.key == 'portrait_id' and self.app.images.numbers('portrait')):
            text, colour = self.NO_PICTURES, WARNING
        self.note.set(text)
        self.note_label.configure(foreground=colour, cursor='hand2' if text == self.NO_PICTURES else '')

    def note_clicked(self, _event=None):
        if self.note.get() == self.NO_PICTURES:
            self.choose_folder()

    def picture_hint(self, kind):
        """(text, colour) for the place of a missing picture as long as no game is known, otherwise None. A click on it chooses."""
        if self.reading:
            return self.reading, MUTED
        if self.app.images.game is not None:
            return None
        return (self.failed, WARNING) if self.failed else (placeholder.HINTS[kind], ACCENT)

    def port_folder(self):
        """Folder of the PC port the loaded save belongs to, or None."""
        source = getattr(self.app.document, 'source', None)
        return gamefiles.port_folder(Path(source).parent) if source else None

    def known_folder(self):
        """Game folder: chosen before, the one the pictures are from, or the one that belongs to the loaded save."""
        for folder in (self.app.read_settings().get('game_folder'), gamefiles.state().get('game')):
            if isinstance(folder, str) and gamefiles.missing(folder) is None:
                return Path(folder)
        source = getattr(self.app.document, 'source', None)
        folder = gamefiles.guess(Path(source).parent) if source else None
        return folder if folder and gamefiles.missing(folder) is None else None

    def read_if_needed(self):
        if not self.auto_read or self.child or self.failed or self.app.images.game is not None and not gamefiles.outdated(port=self.port_folder()):
            return
        folder = self.known_folder()
        if folder:
            self.read_folder(folder)

    def choose_folder(self):
        """The user picks eboot.bin of the game, or any of the PNG files exported before."""
        if self.child:
            return
        chosen = filedialog.askopenfilename(title='Datei eboot.bin im Ordner des Spiels auswählen', parent=self.app.root,
                                            initialdir=str(self.known_folder() or gamefiles.BASE),
                                            filetypes=[('NHL 27 (eboot.bin)', gamefiles.EBOOT), ('Eigene Porträts (*.png)', '*.png')])
        if not chosen:
            return
        folder = Path(chosen).parent
        if Path(chosen).name.lower() != gamefiles.EBOOT and self.app.use_portrait_folder(folder):
            return
        self.failed = gamefiles.missing(folder) or ''
        if self.failed:
            self.show_note()
            self.app.status.set(self.failed)        # the button is on every page
            self.tell_watchers()
            return
        self.app.remember_setting('game_folder', folder)
        self.read_folder(folder)

    def read_folder(self, folder):
        """Start reading in a process of its own, so that the window stays usable."""
        if self.child:
            return
        command = [sys.executable, '-B', str(Path(gamefiles.__file__)), '--game', str(folder), '--cache', str(gamefiles.CACHE)]
        port = self.port_folder()
        if port:
            command += ['--port', str(port)]
        try:
            self.child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError as error:
            self.failed = f'Bilder nicht gelesen: {error}'
            self.show_note()
            self.app.status.set(self.failed)
            self.tell_watchers()
            return
        self.lines, self.failed, self.reading = queue.Queue(), '', 'Bilder werden gesucht …'

        def listen(stream, lines):
            for line in stream:
                lines.put(line)
            lines.put(None)
        threading.Thread(target=listen, args=(self.child.stdout, self.lines), daemon=True).start()
        self.set_busy(self.busy)
        self.show_note()
        self.tell_watchers()
        self.app.root.after(200, self.poll)

    def poll(self):
        if self.child is None:
            return
        finished, result = False, {}
        while not self.lines.empty():
            line = self.lines.get_nowait()
            if line is None:
                finished = True
                break
            try:
                result = json.loads(line)
            except ValueError:
                continue
            if 'text' in result:
                self.reading = result['text']
            elif 'error' in result:
                self.failed = f"Bilder nicht gelesen: {result['error']}"
        if not finished:
            self.show_note()
            self.tell_watchers()
            self.app.root.after(200, self.poll)
            return
        self.child.wait()
        self.child, self.reading = None, ''
        if 'ok' in result:
            heads.load()
            self.app.images.load()
            self.app.pictures_changed()
            self.app.status.set(f"{result['ok']} Bilder im Spielordner gefunden.")
        else:
            self.failed = self.failed or 'Bilder nicht gelesen: Der Vorgang wurde abgebrochen.'
            self.app.status.set(self.failed)
        self.refresh(jump=False)
        self.tell_watchers(True)

    def tell_watchers(self, pictures=False):
        """pictures: new ones are there, otherwise only the note changed."""
        for watcher in self.watchers:
            watcher(pictures)

    def stop_reading(self):
        child, self.child = self.child, None
        if child and child.poll() is None:
            child.terminate()
