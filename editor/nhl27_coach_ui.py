"""Card of a coach: portrait and 3D head (24.12.2026, user request).

Box "Aussehen" shows both pictures, the portrait as large as a player's. A click on one of them opens the choice in place of
the other fields; a click there counts at once and closes it again. Numbers, rules and evidence: nhl27_heads (COACHES);
pictures: nhl27_gamefiles, as in the tab "Aussehen". Scouts have neither in the game.
"""
import tkinter as tk
from tkinter import ttk

import nhl27_heads as heads
import nhl27_placeholder as placeholder
from nhl27_head_ui import Gallery, WARNING
from nhl27_theme import fit_text, ACCENT, BG, FONT_FAMILY, LINE, LINE_STRONG, MUTED, RAISED, TEXT

PORTRAIT, HEAD = 'portrait', 'head'
GROUPS = {'Echte Trainer': 'real', 'Spieler als Trainer': 'player', 'Männer': 'male', 'Frauen': 'female'}
ONLY_PORTRAIT = 'Ohne 3D-Kopf'      # pictures of the menus that belong to no head
TITLES = {PORTRAIT: 'Porträt auswählen', HEAD: 'Kopf auswählen'}
FOLLOW = {PORTRAIT: 'Kopf im Spiel passend mitändern', HEAD: 'Porträt passend mitändern'}


class CoachPanel:
    NOTE = 'Das Porträt zeigt die Coach-Karte, den Kopf siehst du an der Bande.'
    GAP, CAPTION = 8, 34

    def __init__(self, section, parent):
        self.section, self.app = section, section.app
        self.coach = None
        self.field = None           # picture whose choice is open
        self.size = 180             # height of the two pictures
        self.busy, self.stale, self.failed = False, True, ''
        self.frame = ttk.LabelFrame(parent, text='Aussehen', padding=(10, 6, 10, 4))
        self.tiles = tk.Canvas(self.frame, bg=BG, highlightthickness=0, cursor='hand2')
        self.tiles.pack(anchor='nw')
        self.tile_pictures = []
        self.tiles.bind('<Button-1>', self.clicked)
        self.tiles.bind('<Motion>', lambda event: self.hover(self.field_at(event)))
        self.tiles.bind('<Leave>', lambda _event: self.hover(None))
        self.chooser = ttk.LabelFrame(parent, text=TITLES[PORTRAIT], padding=(10, 4, 10, 8))
        bar = ttk.Frame(self.chooser)
        bar.pack(fill='x', pady=(0, 6))
        self.group, self.search = tk.StringVar(value='Männer'), tk.StringVar()
        self.group_box = ttk.Combobox(bar, textvariable=self.group, values=tuple(GROUPS), state='readonly', width=18)
        self.group_box.pack(side='left')
        ttk.Label(bar, text='Suche', style='Filter.TLabel').pack(side='left', padx=(10, 6))
        self.search_entry = ttk.Entry(bar, textvariable=self.search, width=12)
        self.search_entry.pack(side='left')
        self.close_button = ttk.Button(bar, text='Schließen', style='Compact.TButton', command=self.close)
        self.close_button.pack(side='right')
        self.follow = tk.BooleanVar(value=True)
        self.follow_check = ttk.Checkbutton(self.chooser, variable=self.follow, text=FOLLOW[PORTRAIT])
        self.follow_check.pack(anchor='w', pady=(0, 4))
        foot = ttk.Frame(self.chooser)
        foot.pack(side='bottom', fill='x', pady=(6, 0))
        self.folder_button = ttk.Button(foot, text='eboot.bin auswählen …', style='Compact.TButton',
                                        command=lambda: self.app.head_tab.choose_folder())
        self.folder_button.pack(side='right', padx=(10, 0))
        self.note = tk.StringVar(value=self.NOTE)
        self.note_label = ttk.Label(foot, textvariable=self.note, foreground=MUTED, justify='left', wraplength=200)
        fit_text(self.note_label, 900).pack(side='left', fill='x', expand=True)
        self.note_label.bind('<Button-1>', lambda _event: self.note.get() == self.app.head_tab.NO_PICTURES and self.app.head_tab.choose_folder())
        self.gallery = Gallery(self.chooser, self.app.head_tab.pictures, self.choose)
        self.gallery.canvas.configure(width=300, height=90)
        self.gallery.box.pack(fill='both', expand=True)
        self.group_box.bind('<<ComboboxSelected>>', lambda _event: self.show_gallery(True))
        self.search.trace_add('write', lambda *_: self.show_gallery(True))
        for widget in (self.search_entry, self.group_box, self.close_button, self.follow_check):
            widget.bind('<Escape>', lambda _event: self.close())
        self.frame.bind('<Map>', self.mapped)
        self.app.head_tab.watchers.append(self.pictures_changed)
        self.resize(self.size)

    # -------------------------------------------------------- the two pictures
    def width(self, size=None):
        """The portrait keeps the shape of the picture (3:2), the head is a square."""
        size = size or self.size
        return size*3//2+self.GAP+size+2

    def resize(self, size):
        self.size = size
        self.tiles.configure(width=self.width(), height=size+self.CAPTION)
        self.draw_tiles()

    def areas(self):
        wide = self.size*3//2
        return {PORTRAIT: (0, wide), HEAD: (wide+self.GAP, self.size)}      # left edge, width

    def field_at(self, event):
        return next((field for field, (left, width) in self.areas().items() if left <= event.x < left+width and event.y < self.size), None)

    def hover(self, field):
        for name in (PORTRAIT, HEAD):
            colour = ACCENT if name == self.field else LINE_STRONG if name == field and self.ready else LINE
            self.tiles.itemconfigure(f'box-{name}', outline=colour)

    def clicked(self, event):
        hint = self.tiles.bbox('hint')              # the line that asks for the game
        if hint and hint[0] <= event.x <= hint[2] and hint[1] <= event.y <= hint[3]:
            self.app.head_tab.choose_folder()
            return
        field = self.field_at(event)
        if field is not None and self.ready:
            self.close() if field == self.field else self.open(field)

    def draw_tiles(self):
        canvas, size = self.tiles, self.size
        canvas.delete('all')
        self.tile_pictures = []
        now = self.values() if self.usable else None
        for field, (left, width) in self.areas().items():
            canvas.create_rectangle(left+1, 1, left+width-1, size-1, fill=RAISED, outline=LINE, width=2, tags=f'box-{field}')
            if now is None:
                continue
            pictures = self.gallery.pictures
            source = pictures.source('coach' if field == PORTRAIT else 'coach_head', now[field], None)
            picture = pictures.get(source, (width-6, size-6) if field == PORTRAIT else size-6)
            label = heads.coach_label(field, now[field])
            if picture is not None:
                self.tile_pictures.append(picture)
                canvas.create_image(left+width//2, size-3, anchor='s', image=picture)
            else:
                self.draw_missing(field, left, width)
            changed = self.section.marked(field)
            canvas.create_text(left+width//2, size+4, anchor='n', text=label+(' *' if changed else ''), width=width, justify='center',
                               fill=WARNING if changed else TEXT, font=(FONT_FAMILY, 9))
        self.hover(None)

    def draw_missing(self, field, left, width):
        """No picture: a silhouette, below it the way to the pictures or that there is none."""
        canvas, size, hint = self.tiles, self.size, self.app.head_tab.picture_hint('coach')
        picture = placeholder.photo('coach', size*11//20, canvas)
        self.tile_pictures.append(picture)
        canvas.create_image(left+width//2, size//20, anchor='n', image=picture)
        text, colour = hint or ('Kein Bild', MUTED)
        if hint is None or field == PORTRAIT:           # the hint once is enough
            canvas.create_text(left+width//2, size*13//20, anchor='n', text=text, fill=colour, width=width-16, justify='center',
                               font=(FONT_FAMILY, 9), tags='hint' if hint else ())

    # -------------------------------------------------------- choice open or closed
    def open(self, field):
        self.field, self.failed = field, ''
        self.chooser.configure(text=TITLES[field])
        self.follow_check.configure(text=FOLLOW[field])
        self.search.set('')
        self.start_group()
        self.section.place_card()
        self.refresh(True)
        self.search_entry.focus_set()

    def close(self):
        if self.field is not None:
            self.field = None
            self.section.place_card()
            self.hover(None)

    # -------------------------------------------------------- coach
    def show(self, coach):
        """Another coach (id or None), or this one changed. Drawing waits until the panel is visible."""
        moved, self.coach = coach != self.coach, coach
        self.failed = ''
        if moved:
            self.close()
        self.stale = True
        if self.frame.winfo_ismapped():
            self.refresh(moved)

    def mapped(self, _event=None):
        if self.stale:
            self.refresh(True)
        self.app.head_tab.read_if_needed()

    def pictures_changed(self, pictures):
        self.stale = self.stale or pictures
        if self.frame.winfo_ismapped():
            if pictures:
                self.refresh(False)
            else:
                self.draw_tiles()
                self.set_busy(self.busy)
                self.show_note()

    def values(self):
        return {field: self.section.value(field, self.coach) for field in (PORTRAIT, HEAD)}

    @property
    def usable(self):
        staff = getattr(self.app.document, 'staff', None)       # none without a file and in an NHL 25 save
        return staff is not None and self.coach in self.section.group()

    @property
    def ready(self):
        return self.usable and not self.busy

    def start_group(self):
        """Begin with the kind of person the coach is shown as."""
        now = self.values()
        coach = heads.COACHES.get(now[HEAD] if self.field == HEAD else heads.coach_head(now[PORTRAIT]))
        self.group.set(next((name for name, kind in GROUPS.items() if coach and coach.kind == kind),
                            'Männer' if self.field == HEAD else ONLY_PORTRAIT))

    def set_busy(self, busy):
        self.busy = busy
        on = self.ready
        for widget, state in ((self.group_box, 'readonly'), (self.search_entry, 'normal'), (self.follow_check, 'normal')):
            widget.configure(state=state if on else 'disabled')
        self.tiles.configure(cursor='hand2' if on else '')
        self.folder_button.configure(state='disabled' if self.app.head_tab.child else 'normal')
        if self.gallery.enabled != on:
            self.gallery.enabled = on
            self.gallery.range = None
            self.gallery.draw()

    def refresh(self, jump=False):
        self.stale = False
        if not self.usable:
            self.coach = None
        self.draw_tiles()
        self.show_gallery(jump)
        self.set_busy(self.busy)
        self.show_note()

    def show_note(self):
        tab = self.app.head_tab
        text, colour = self.NOTE, MUTED
        if self.failed or tab.failed:
            text, colour = self.failed or tab.failed, WARNING
        elif tab.reading:
            text = tab.reading
        elif self.app.images.game is None:
            text, colour = tab.NO_PICTURES, WARNING
        self.note.set(text)
        self.note_label.configure(foreground=colour, cursor='hand2' if text == tab.NO_PICTURES else '')

    # -------------------------------------------------------- choices
    def items(self):
        """[(number, caption)]: portraits or heads, depending on the picture that was clicked."""
        group = self.group.get()
        words = self.search.get().casefold().split()
        if group == ONLY_PORTRAIT:
            found = [(n, str(n)) for n in heads.portraits_without_head()]
        else:
            people = [c for c in heads.COACHES.values() if c.kind == GROUPS.get(group)
                      and (self.field == HEAD or heads.coach_portrait(c.number) in heads.COACH_PORTRAITS)]
            people.sort(key=lambda c: (c.name.split()[-1].casefold(), c.name.casefold(), c.number) if c.name else ('', '', c.number))
            found = [(c.number if self.field == HEAD else heads.coach_portrait(c.number), c.name or str(c.number)) for c in people]
        return [(n, text) for n, text in found if all(word in f'{text} [{n}]'.casefold() for word in words)]

    def show_gallery(self, jump=False):
        if not self.usable or self.field is None:
            return
        self.group_box.configure(values=(*GROUPS, *((ONLY_PORTRAIT,) if self.field == PORTRAIT else ())))
        self.gallery.show('coach' if self.field == PORTRAIT else 'coach_head', None, self.items(), self.values()[self.field], jump)

    def choose(self, _key, number):
        """A picture was clicked: takes effect at once and closes the choice."""
        if not self.ready or self.field is None:
            return
        values = {self.field: number}
        if self.follow.get():       # the partner, as far as the game has one
            if self.field == PORTRAIT and heads.coach_head(number) is not None:
                values[HEAD] = heads.coach_head(number)
            elif self.field == HEAD and heads.coach_portrait(number) in heads.COACH_PORTRAITS:
                values[PORTRAIT] = heads.coach_portrait(number)
        now = self.values()
        if any(now[field] != value for field, value in values.items()):
            try:
                self.app.document.stage_staff(self.section.kind_of(self.coach), self.coach, values)
            except ValueError as error:
                self.failed = str(error)
                self.show_note()
                return
            self.section.person_changed()
            self.app.status.set('Coach geändert: ' + ' · '.join(heads.coach_label(field, values[field]) for field in (PORTRAIT, HEAD)
                                                               if field in values) + '.')
        self.close()
