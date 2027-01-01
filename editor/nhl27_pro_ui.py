"""Section "Pro" (30.12.2026, user request): the own player of a Be a Pro career apart from all other players, laid out like the menus of
the game ("damit sofort verständlich und intuitiv wird").

It shares the right half of the player page: the list on the left is taken away, a header with the overall takes the place of the portrait
(the game makes that picture from the 3D head), and two tabs come first. "Profiattribute" has the six groups and the attributes of the chosen
one, "Merkmale" the trait trees. An attribute and its experience points belong together, both can be typed. Money, X-factor points, trait points
and energy stand in the header as in the game and can be typed there. "Sympathie" (31.12.2026) has the bars of brand,
management and teammates and the health. Rules: nhl27_career.
"""
import tkinter as tk
from tkinter import ttk

import nhl27_career as career
import nhl27_changes as changes
import nhl27_i18n as i18n
from nhl27_stats import COLUMN_EN, add_up, day_to_date, format_value
from nhl27_theme import (fit_text, ACCENT, BG, FIELD, FONT_BOLD, FONT_FAMILY, HEADING, LINE, LINE_STRONG, MUTED, RAISED, SELECT, SELECT_TEXT,
                         SURFACE, TEXT)

GREEN, RED = '#46d13a', '#ff5a5f'          # gain and loss as in the game
CAPS = 'Bahnschrift SemiBold Condensed'
SHORT = {'slap_shot_accuracy': 'Schlag-Präz.', 'slap_shot_power': 'Schlag-Kraft', 'wrist_shot_accuracy': 'Wrist-Präz.', 'wrist_shot_power': 'Wrist-Kraft',
         'deking': 'Deking', 'hand_eye': 'Hand-Auge', 'passing': 'Passen', 'puck_control': 'Kontrolle', 'discipline': 'Disziplin',
         'offensive_awareness': 'Off. Bew.', 'poise': 'Fassung', 'acceleration': 'Beschl.', 'agility': 'Bewegl.', 'balance': 'Balance',
         'endurance': 'Ausdauer', 'speed': 'Tempo', 'aggressiveness': 'Aggressiv', 'body_checking': 'Bodycheck', 'durability': 'Widerstand',
         'fighting_skill': 'Kampf', 'strength': 'Stärke', 'faceoffs': 'Bullys', 'defensive_awareness': 'Def. Bew.', 'shot_blocking': 'Blocken',
         'stick_checking': 'Schläger'}
MEANING = {'slap_shot_accuracy': 'Wie genau deine Schlagschüsse sind.', 'slap_shot_power': 'Wie hart deine Schlagschüsse sind.',
           'wrist_shot_accuracy': 'Wie genau deine Wristshots sind.', 'wrist_shot_power': 'Wie hart deine Wristshots sind.',
           'deking': 'Wie sicher du den Puck bei Dekes behältst.', 'hand_eye': 'Wie gut du Abpraller und harte Pässe erwischst.',
           'passing': 'Wie genau deine Pässe sind.', 'puck_control': 'Wie gut du den Puck trotz Checks behältst.',
           'discipline': 'Ein hoher Wert bringt dir weniger Strafzeiten.', 'offensive_awareness': 'Wie gut du im Angriff den Überblick hast.',
           'poise': 'Wie ruhig du unter Druck bleibst.', 'acceleration': 'Wie schnell du auf dein Höchsttempo kommst.',
           'agility': 'Wie eng und wendig du fährst.', 'balance': 'Wie gut du nach Checks auf den Beinen bleibst.',
           'endurance': 'Wie schnell du dich auf dem Eis erholst.', 'speed': 'Wie schnell du höchstens fährst.',
           'aggressiveness': 'Wie angriffslustig du spielst.', 'body_checking': 'Wie hart deine Bodychecks sind.',
           'durability': 'Ein hoher Wert senkt das Verletzungsrisiko.', 'fighting_skill': 'Wie gut du dich in Kämpfen schlägst.',
           'strength': 'Hilft bei Schüssen, Checks und Zweikämpfen.', 'faceoffs': 'Wie oft du Bullys gewinnst.',
           'defensive_awareness': 'Wie gut du in der eigenen Zone den Überblick hast.', 'shot_blocking': 'Wie gut du Schüsse blockst.',
           'stick_checking': 'Wie gut du mit dem Schläger den Puck eroberst.'}
GOALIE_SHORT = {'fighting_skill': 'Winkel', 'balance': 'Breakaway', 'acceleration': 'Five Hole', 'durability': 'Fang hoch', 'deking': 'Fang tief',
                'shot_blocking': 'Schl. hoch', 'slap_shot_accuracy': 'Schl. tief', 'passing': 'Passen', 'poise': 'Fassung', 'faceoffs': 'Poke-Check',
                'hand_eye': 'Puckspiel', 'offensive_awareness': 'Rebound', 'puck_control': 'Erholung', 'aggressiveness': 'Aggressiv', 'agility': 'Bewegl.',
                'defensive_awareness': 'Widerstand', 'endurance': 'Ausdauer', 'speed': 'Tempo', 'slap_shot_power': 'Übersicht'}
GOALIE_MEANING = {'fighting_skill': 'Wie gut du den Winkel verkürzt.', 'balance': 'Wie gut du Alleingänge stoppst.', 'acceleration': 'Wie gut du Schüsse zwischen die Beine hältst.',
                  'durability': 'Wie gut du hohe Schüsse auf der Fanghandseite hältst.', 'deking': 'Wie gut du flache Schüsse auf der Fanghandseite hältst.',
                  'shot_blocking': 'Wie gut du hohe Schüsse auf der Schlägerseite hältst.', 'slap_shot_accuracy': 'Wie gut du flache Schüsse auf der Schlägerseite hältst.',
                  'passing': 'Wie genau deine Pässe sind.', 'poise': 'Wie ruhig du unter Druck bleibst.', 'faceoffs': 'Wie gut du den Puck mit dem Schläger wegstößt.',
                  'hand_eye': 'Wie oft du selbst mit dem Puck spielst.', 'offensive_awareness': 'Wie gut du Abpraller kontrollierst.',
                  'puck_control': 'Wie schnell du nach einer Parade wieder bereit bist.', 'aggressiveness': 'Wie weit du Schützen entgegenkommst.',
                  'agility': 'Wie wendig du dich im Tor bewegst.', 'defensive_awareness': 'Ein hoher Wert senkt das Verletzungsrisiko.',
                  'endurance': 'Wie lange du frisch bleibst.', 'speed': 'Wie schnell du dich im Tor bewegst.', 'slap_shot_power': 'Wie gut du den Puck durch Verkehr siehst.'}
# Dialogue trees have no points: {tree: [(name of the tile, what it does)] by branch}
_TRADE, _LIKING, _LEAD = ('10 % mehr Chance auf eine erfolgreiche Trade-Anfrage.', '10 % mehr Sympathie aus Herausforderungen.',
                          'Herausforderungen als Anführer:in bringen mehr für deine Attribute.')
TALK = {36: [('Einflussreich', 'Neue Antworten, die zu leichteren Herausforderungen führen.'), ('Einfluss – 1', _TRADE), ('Einfluss – 2', _TRADE),
             ('Einfluss – 3', _TRADE), ('Bedeutung – 1', 'Eine Antwort, mit der du in der NHL bleiben kannst.'),
             ('Bedeutung – 2', 'Eine Antwort, mit der du nicht Ersatz wirst.'), ('Bedeutung – 3', 'Eine Antwort, mit der du nicht in die letzte Reihe rückst.'),
             ('Bedeutung – 4', 'Eine Antwort, mit der du im Powerplay bleibst.')],
        37: [('Selbstvertrauen', 'Neue Antworten, die Herausforderungen mit besserer Belohnung bringen.'), ('Selbstbewusst – 1', _LIKING),
             ('Selbstbewusst – 2', _LIKING), ('Selbstbewusst – 3', _LIKING)],
        34: [('Anführer:in', 'Neue Antworten, mit denen du Anführer:in werden kannst.'), ('Anführer:in – 1', _LEAD), ('Anführer:in – 2', _LEAD),
             ('Anführer:in – 3', _LEAD)]}


def tile(canvas, box, colour, chosen):
    """A tile whose whole area is filled when it counts (user 01.01.2027: no ticks); chosen: with a frame around it."""
    x1, y1, x2, y2 = box
    canvas.create_rectangle(x1, y1, x2, y2, fill=colour or (RAISED if chosen else SURFACE), outline=colour or LINE, tags='tile')
    if chosen:
        canvas.create_rectangle(x1-2, y1-2, x2+2, y2+2, outline=ACCENT, width=2, tags='frame')


def signed(number):
    return ('+' if number > 0 else '−' if number < 0 else '')+changes.number(abs(number))


def bar(canvas, x1, x2, y, old, new, thick=4, tag='bar'):
    """Progress from 0 to 1 like in the game: white what was there, green the gain, red the loss."""
    at = lambda share: x1+(x2-x1)*share
    canvas.create_rectangle(x1, y, x2, y+thick, fill=FIELD, width=0, tags=tag)
    canvas.create_rectangle(x1, y, at(min(old, new)), y+thick, fill=SELECT, width=0, tags=tag)
    if old != new:
        canvas.create_rectangle(at(min(old, new)), y, at(max(old, new)), y+thick, fill=GREEN if new > old else RED, width=0, tags=tag)


def step_bar(canvas, attribute, before, after, x1, x2, y, tag='bar', role=None):
    """The bar of an attribute between the value it has and the next one, with a gain or a loss."""
    value = career.value_of(attribute, after, role)
    first, _ = career.limits(attribute, value, role)
    old = career.progress(attribute, before, role) if career.value_of(attribute, before, role) == value else 0 if before < first else 1
    canvas.create_text(x1-6, y+2, anchor='e', text=str(value), fill=TEXT, font=FONT_BOLD, tags=tag)
    canvas.create_text(x2+6, y+2, anchor='w', text=str(value+1) if value < career.HIGHEST else 'Max.', fill=MUTED, font=FONT_BOLD, tags=tag)
    bar(canvas, x1, x2, y, old, career.progress(attribute, after, role), tag=tag)


def slider(canvas, page, preview):
    """Make a bar one that can be clicked and dragged (user 01.01.2027). preview(x) draws the bar and fills the field beside it; on release the
    field counts like a typed one."""
    def drag(event):
        if page.has_points() and not page.app.busy:
            page.cancel()
            page.filling = True             # typing would count after a moment, dragging counts at the end
            try:
                preview(event.x)
            finally:
                page.filling = False

    canvas.configure(cursor='hand2')
    canvas.bind('<Button-1>', drag)
    canvas.bind('<B1-Motion>', drag)
    canvas.bind('<ButtonRelease-1>', lambda _event: page.leave())


def double_clicks(canvas, at, choose, switch):
    """Every second click on the same tile within half a second switches it. Double-Button-1 of Tk counts on: of two quick double clicks the second
    one would be lost or count twice, and a hand that moves a little loses the first (user 01.01.2027)."""
    last = [None, 0]

    def clicked(event):
        what = at(event)
        if what is not None and what == last[0] and 0 <= event.time-last[1] <= 500:
            last[0] = None
            switch(what)
        else:
            last[:] = what, event.time
            choose(what)
    canvas.bind('<Button-1>', clicked)


def knob(canvas, x, y1, y2, width):
    """The handle at the end of a bar."""
    x = min(width-4, max(4, x))
    canvas.create_rectangle(x-3, y1-3, x+3, y2+3, fill=TEXT, outline=SURFACE, tags='knob')


class ProPage:
    TRACK = 26, 34              # room for the numbers left and right of a bar
    GROUP_ROW = 52
    HEADER = ('money', 'xfactor', 'traits', 'energy')       # health has its bar on the page "Aktivitäten"

    def __init__(self, app, notebook):
        self.app = app
        self.group = 0
        self.placed = False
        self.other = None               # player that was open in the list before
        self.sash = None                # width of the list
        self.job = None                 # after() job that takes typed numbers over
        self.filling = False
        self.shown = {}                 # {variable name: text it was filled with}
        self.header = tk.Canvas(notebook.master, bg=SURFACE, highlightthickness=0, height=74)
        self.header.bind('<Configure>', lambda _event: self.draw_header())
        self.purse = {}                 # {name of career.LIMITS: (text, entry)}
        for name in self.HEADER:
            text = tk.StringVar()
            entry = ttk.Entry(self.header, textvariable=text, width=10 if name == 'money' else 5, justify='center')
            self.watch(text, entry)
            self.purse[name] = text, entry
        self.attributes = ttk.Frame(notebook, padding=(14, 12))
        self.purchases = PurchasePage(self, notebook)
        self.build_attributes()
        self.traits = TraitPage(self, notebook)
        self.sympathy, self.activities = SympathyPage(self, notebook), ActivityPage(self, notebook)
        self.pages = ((self.attributes, 'Profiattribute'), (self.traits.frame, 'Merkmale'), (self.activities.frame, 'Aktivitäten'), (self.sympathy.frame, 'Sympathie'),
                      (self.purchases.frame, 'Käufe'))

    def watch(self, variable, entry):
        """What is typed counts at once, leaving the field tidies it up."""
        variable.trace_add('write', self.schedule)
        for event in ('<FocusOut>', '<Return>', '<KP_Enter>'):
            entry.bind(event, lambda _event: self.leave(), add='+')

    # -------------------------------------------------------- place in the window
    def available(self):
        return self.app.is_nhl27 and getattr(self.app.document, 'career', None) is not None      # while loading it may still be one of NHL 25

    def has_points(self):
        return self.available() and career.available(self.app.document)

    @property
    def own(self):
        return self.app.document.career.player

    @property
    def role(self):
        """Skater or goalie, with their attributes, groups, traits and purchases."""
        return career.role(self.app.document) if self.available() else career.SKATER

    def label(self, attribute):
        return changes.RATING_LABELS[self.role.goalie]['active_'+attribute]

    def place(self, show):
        """Turn the player page into the page of the own player and back."""
        if show == self.placed:
            return
        app, panes = self.app, self.app.player_body
        self.placed = show
        portrait, first = app.preview_label.master.master, app.tabs
        if show:
            self.list_part = app.root.nametowidget(panes.panes()[0])
            if app.root.winfo_ismapped() and panes.winfo_width() > 1:
                self.sash = panes.sashpos(0)
            panes.forget(self.list_part)
            for part in (app.player_title, app.player_details, portrait):
                part.pack_forget()
            self.header.pack(fill='x', before=first, pady=(0, 10))
        else:
            self.header.pack_forget()
            panes.insert(0, self.list_part, weight=0)
            app.player_title.pack(anchor='w', pady=(0, 4), before=first)
            app.player_details.pack(anchor='w', pady=(0, 10), before=first)
            portrait.pack(fill='x', before=first, pady=(0, 8))
            app.root.after_idle(self.restore_sash)
        app.layout_tabs(show)

    def restore_sash(self):
        self.app.root.update_idletasks()
        if not self.placed and len(self.app.player_body.panes()) > 1:
            self.app.player_body.sashpos(0, self.sash or self.app.list_width())

    # -------------------------------------------------------- header
    def draw_header(self):
        canvas = self.header
        canvas.delete('all')
        if not self.available():
            return
        app, doc = self.app, self.app.document
        values, old = doc.values(self.own), doc.original(self.own, 'active_overall')
        overall = values['active_overall']
        canvas.create_text(44, 30, text=str(overall), fill=TEXT, font=(CAPS, 32))
        canvas.create_text(44, 60, text='GES' if overall == old else f'GES · vorher {old}', fill=MUTED if overall == old else GREEN, font=(FONT_FAMILY, 9, 'bold'))
        canvas.create_line(92, 12, 92, 62, fill=LINE_STRONG)
        canvas.create_text(108, 26, anchor='w', text=doc.player(self.own).full_name.upper(), fill=TEXT, font=(CAPS, 22))

        def choice(key):
            return i18n.tr(doc.field_for(self.own, key).choices.get(values[key], '—').split(' [')[0])
        number = doc.roster_number(self.own) or values['jersey']
        canvas.create_text(108, 54, anchor='w', fill=MUTED, font=FONT_BOLD, text=' · '.join(
            (f'#{number}', choice('position'), choice('player_type'), doc.team_name(doc.team_ids(self.own)[0]))))
        x, season = canvas.winfo_width()-20, self.season()
        for title, text in reversed(season):
            canvas.create_text(x, 27, anchor='e', text=text, fill=TEXT, font=(CAPS, 20))
            canvas.create_text(x, 54, anchor='e', text=title, fill=MUTED, font=FONT_BOLD)
            x -= 56 if len(text) < 4 else 76
        if self.has_points():
            if season:
                canvas.create_line(x, 12, x, 62, fill=LINE_STRONG)
            for name in reversed([name for name in self.HEADER if name in doc.career.purse]):
                changed = career.purse(doc, name) != doc.career.purse[name]
                canvas.create_window(x-56, 27, window=self.purse[name][1])
                canvas.create_text(x-56, 54, text=career.PURSE_LABELS[name], fill=GREEN if changed else MUTED, font=(FONT_FAMILY, 9, 'bold'))
                x -= 106

    def season(self):
        """[(title, text)] of the newest season of the own player, before the first league game of all its games: games, goals, assists and points,
        for a goalie games, wins, goals against average and save percentage."""
        stats, goalie = self.app.stats_tabs.stats, self.app.document.position(self.own) == career.GOALIE
        lines = [line for line in stats.lines(self.own) if line.goalie == goalie] if stats else []
        year = max((line.year for line in lines), default=None)
        newest = [line for line in lines if line.year == year]
        newest = [line for line in newest if line.game_type == 0] or newest
        if not newest:
            return []
        total = add_up([line.values for line in newest], goalie)
        if not goalie:          # lines of a tournament do not have the assists of a goalie
            total['points'] = total['goals']+total['assists']
        columns = (('gp', 'SP'), ('wins', 'S'), ('gaa', 'GTS'), ('save_pct', 'FQ')) if goalie else (('gp', 'SP'), ('goals', 'T'), ('assists', 'A'), ('points', 'P'))
        return [(COLUMN_EN.get(key, title) if i18n.current() == 'en' else title, format_value(key, total.get(key))) for key, title in columns]

    # -------------------------------------------------------- page of attributes
    def build_attributes(self):
        page = self.attributes
        page.columnconfigure(0, weight=4, uniform='halves')
        page.columnconfigure(1, weight=5, uniform='halves')
        page.rowconfigure(0, weight=1)
        self.groups = tk.Canvas(page, bg=BG, highlightthickness=0, width=300, height=self.GROUP_ROW*len(career.GROUPS)+40)
        self.groups.grid(row=0, column=0, sticky='nsew', padx=(0, 14))
        self.groups.bind('<Configure>', lambda _event: self.draw_groups())
        self.groups.bind('<Button-1>', self.group_clicked)
        self.groups.bind('<Motion>', lambda event: self.groups.configure(cursor='hand2' if event.y < self.GROUP_ROW*len(self.role.groups) else ''))
        style = ttk.Style(page)
        style.configure('Card.TFrame', background=SURFACE)
        for name, options in (('Card.TLabel', dict(foreground=TEXT)), ('CardNote.TLabel', dict(foreground=MUTED)),
                              ('CardHead.TLabel', dict(foreground=ACCENT, font=HEADING)), ('CardTitle.TLabel', dict(foreground=TEXT, font=(CAPS, 20)))):
            style.configure(name, background=SURFACE, **options)
        card = ttk.Frame(page, style='Card.TFrame', padding=(18, 14))
        card.grid(row=0, column=1, sticky='nsew')
        card.columnconfigure(4, weight=1)
        self.card_title, self.card_level = tk.StringVar(), tk.StringVar()
        ttk.Label(card, textvariable=self.card_title, style='CardTitle.TLabel').grid(row=0, column=0, columnspan=5, sticky='w', pady=(0, 8))
        ttk.Label(card, textvariable=self.card_level, style='CardNote.TLabel').grid(row=0, column=5, columnspan=2, sticky='e', pady=(0, 8))
        for column, title in ((0, 'ATTRIBUT'), (2, 'WERT'), (5, 'EP'), (6, 'LETZTE PARTIE')):
            ttk.Label(card, text=title, style='CardHead.TLabel').grid(row=1, column=column, sticky='w' if not column else 'e' if column == 6 else '', pady=(0, 6))
        self.rows = []
        for index in range(max(len(names) for _, names in career.GROUPS+career.GOALIE_GROUPS)):
            value, points, last = tk.StringVar(), tk.StringVar(), tk.StringVar()
            label = ttk.Label(card, style='Card.TLabel')
            minus, plus = (ttk.Button(card, text=sign, width=2, style='Step.TButton', takefocus=False, command=lambda i=index, d=delta: self.step(i, d))
                           for sign, delta in (('−', -1), ('+', 1)))
            entry, exp = ttk.Entry(card, textvariable=value, width=4, justify='center'), ttk.Entry(card, textvariable=points, width=8, justify='right')
            track = tk.Canvas(card, bg=SURFACE, highlightthickness=0, height=26, width=120)
            gain = ttk.Label(card, textvariable=last, style='CardNote.TLabel', anchor='e')
            widgets = (label, minus, entry, plus, track, exp, gain)
            for column, widget in enumerate(widgets):
                widget.grid(row=index+2, column=column, sticky='w' if not column else 'ew' if column == 4 else 'e' if column == 6 else '',
                            pady=6, padx=(0, 8) if not column else (10, 10) if column == 4 else (12, 0) if column == 6 else 2)
            track.bind('<Configure>', lambda _event, i=index: self.draw_track(i))
            slider(track, self, lambda x, i=index: self.drag_track(i, x))
            self.watch(value, entry)
            self.watch(points, exp)
            self.rows.append(dict(widgets=widgets, value=value, points=points, last=last, label=label, track=track, gain=gain))
        ttk.Separator(card).grid(row=9, column=0, columnspan=7, sticky='ew', pady=(12, 10))
        actions = ttk.Frame(card, style='Card.TFrame')
        actions.grid(row=10, column=0, columnspan=7, sticky='ew')
        self.bulk = tk.StringVar(value='99')
        ttk.Label(actions, text='Auf den Wert', style='Card.TLabel').pack(side='left')
        ttk.Entry(actions, textvariable=self.bulk, width=4, justify='center').pack(side='left', padx=8)
        self.bulk_buttons = [ttk.Button(actions, text=text, style='Compact.TButton', command=lambda whole=whole: self.set_all(whole))
                             for text, whole in (('Diese Gruppe', False), ('Alle Attribute', True))]
        for button in self.bulk_buttons:
            button.pack(side='left', padx=(0, 6))
        self.card_note = tk.StringVar()
        fit_text(ttk.Label(card, textvariable=self.card_note, style='CardNote.TLabel', wraplength=600, justify='left'), 760).grid(
            row=11, column=0, columnspan=7, sticky='ew', pady=(12, 0))
        self.card, self.low = card, False
        page.bind('<Configure>', self.fit_height)

    def fit_height(self, event):
        """Move the rows closer together in a low window."""
        low = event.height < 400
        if low != self.low:
            self.low, self.GROUP_ROW = low, 42 if low else type(self).GROUP_ROW
            self.card.configure(padding=(18, 6) if low else (18, 14))
            self.groups.configure(height=self.GROUP_ROW*len(career.GROUPS)+(0 if low else 40))
            self.draw_groups()
            for row in self.rows:
                for widget in row['widgets']:
                    shown = widget.winfo_manager()
                    widget.grid_configure(pady=1 if low else 6)
                    if not shown:               # grid_configure brings hidden rows back
                        widget.grid_remove()

    def group_clicked(self, event):
        index = event.y//self.GROUP_ROW
        if index < len(self.role.groups) and self.has_points() and not self.app.busy:
            self.leave()
            self.group = index
            self.refresh_attributes()

    def draw_groups(self):
        canvas = self.groups
        canvas.delete('all')
        if not self.has_points():
            canvas.create_text(4, 10, anchor='nw', width=max(200, canvas.winfo_width()-20), fill=MUTED, font=(FONT_FAMILY, 11), text=(
                'Die Erfahrungspunkte in diesem Spielstand passen nicht zu den Attributen. Der Editor lässt sie deshalb gesperrt.' if self.available() else ''))
            return
        doc, width = self.app.document, max(320, canvas.winfo_width())
        for index, ((title, names), (level, progress)) in enumerate(zip(self.role.groups, doc.career.levels)):
            y = index*self.GROUP_ROW
            middle = y+self.GROUP_ROW//2
            if index == self.group:
                canvas.create_rectangle(0, y+3, width, y+self.GROUP_ROW-5, fill=RAISED, width=0)
                canvas.create_rectangle(0, y+self.GROUP_ROW-6, width, y+self.GROUP_ROW-4, fill=SELECT, width=0)
            canvas.create_text(12, middle, anchor='w', text=title.upper(), fill=TEXT, font=(CAPS, 15))
            left, right = int(width*.40), int(width*.72)
            canvas.create_text(left-10, middle, anchor='e', text=f'ST. {level}', fill=TEXT, font=(CAPS, 13))
            bar(canvas, left, right, middle-1, progress/100, progress/100)
            canvas.create_text(right+10, middle, anchor='w', text=f'ST. {level+1}', fill=TEXT, font=(CAPS, 13))
            staged = sum(career.points(doc, name)-doc.career.exp[name] for name in names)
            gain = staged or sum(doc.career.last_game[name] for name in names)
            canvas.create_text(width-12, middle, anchor='e', text=signed(gain)+' EXP', fill=GREEN if gain > 0 else RED if gain < 0 else MUTED, font=(CAPS, 13))
        canvas.create_text(12, self.GROUP_ROW*len(self.role.groups)+10, anchor='nw', width=width-24, fill=MUTED, font=(FONT_FAMILY, 9), text=(
            'Stufe und Balken: nach der letzten Partie. Rechts: EXP deiner Änderungen, sonst der Partie.'))

    def attribute(self, index):
        names = self.role.groups[self.group][1]
        return names[index] if index < len(names) else None

    def refresh_attributes(self, typing=False):
        """Fill the card; while someone types, the field in use keeps its text."""
        doc, ready = self.app.document, self.has_points()
        self.draw_groups()
        try:
            focus = self.attributes.focus_get() if typing else None
        except KeyError:            # the open list of a choice has the focus, tkinter does not know that window
            focus = None
        levels = self.app.forms.update_relevance() if ready else {}
        title = self.role.groups[self.group][0]
        self.card_title.set(title.upper() if ready else '')
        self.card_level.set(f'ST. {doc.career.levels[self.group][0]}' if ready else '')
        self.card_note.set('Wert oder Erfahrungspunkte (EP) eintippen oder den Balken ziehen. Farben: wie stark das Attribut bei deinem Spielertyp in die '
                           'Gesamtstärke eingeht (grün viel, blau wenig).' if ready else '')
        self.filling = True
        try:
            for name, (text, entry) in self.purse.items():
                if entry is not focus:
                    text.set(career.purse_text(name, career.purse(doc, name)) if ready and name in doc.career.purse else '')
                self.shown['purse', name] = text.get()
            self.sympathy.fill(focus)
            self.activities.fill()
            for index, row in enumerate(self.rows):
                name = self.attribute(index) if ready else None
                for widget in row['widgets']:
                    widget.grid() if name else widget.grid_remove()
                if name is None:
                    continue
                key, points, last = 'active_'+name, career.points(doc, name), doc.career.last_game[name]
                level = levels.get(key)
                row['label'].configure(text=self.label(name), style=f'Relevance{level}.TLabel' if level is not None else 'Card.TLabel')
                row['last'].set(signed(last)+' EXP')
                row['gain'].configure(foreground=GREEN if last > 0 else RED if last < 0 else MUTED)
                for kind, text, column in (('value', str(doc.values(self.own)[key] if points == doc.career.exp[name] else career.value_of(name, points, self.role)), 2),
                                           ('points', changes.number(points), 5)):
                    if row['widgets'][column] is not focus:
                        row[kind].set(text)
                    self.shown[index, kind] = row[kind].get()
                self.draw_track(index)
        finally:
            self.filling = False

    def track_ends(self, index):
        left, right = self.TRACK
        return left, max(60, self.rows[index]['track'].winfo_width()-right)

    def draw_track(self, index, points=None):
        """The whole way from the lowest to the highest value, so that every step moves the bar by the same amount; points: while dragging."""
        name, track = self.attribute(index), self.rows[index]['track']
        track.delete('all')
        if name and self.has_points():
            doc, (x1, x2) = self.app.document, self.track_ends(index)
            old, new = (career.share(name, number, self.role) for number in (doc.career.exp[name], career.points(doc, name) if points is None else points))
            for x, anchor, number in ((x1-6, 'e', career.LOWEST), (x2+6, 'w', career.HIGHEST)):
                track.create_text(x, 13, anchor=anchor, text=str(number), fill=MUTED, font=(FONT_FAMILY, 9))
            bar(track, x1, x2, 10, old, new, 7)
            knob(track, x1+(x2-x1)*new, 10, 17, track.winfo_width())

    def drag_track(self, index, x):
        name, row, (x1, x2) = self.attribute(index), self.rows[index], self.track_ends(index)
        if name is None:
            return
        points = career.points_at(name, (x-x1)/(x2-x1), self.app.document.career.exp[name], self.role)
        row['value'].set(str(career.value_of(name, points, self.role)))
        row['points'].set(changes.number(points))
        self.draw_track(index, points)

    # -------------------------------------------------------- inputs count at once
    def schedule(self, *_):
        if self.filling or self.app.busy or not self.has_points():
            return
        self.cancel()
        self.job = self.app.root.after(self.app.APPLY_DELAY, self.apply_inputs)

    def cancel(self):
        if self.job is not None:
            self.app.root.after_cancel(self.job)
            self.job = None

    def apply_inputs(self, typing=True):
        """Take over the typed numbers; returns the reasons for those that do not fit."""
        self.cancel()
        if not self.placed or not self.has_points() or self.app.busy:
            return []
        errors, taken = [], False
        doc = self.app.document
        inputs = [((index, kind), row[kind], self.label(name), lambda number, name=name, stage=stage: stage(doc, {name: number}))
                  for index, row in enumerate(self.rows) if (name := self.attribute(index)) is not None
                  for kind, stage in (('value', career.stage_values), ('points', career.stage_points))]
        inputs += [(('liking', name), text, career.LIKINGS[name], lambda number, name=name: career.stage_liking(doc, name, number))
                   for name, (text, _) in self.sympathy.inputs.items() if name in doc.career.likings]
        inputs += [(('purse', name), text, career.PURSE_LABELS[name], lambda number, name=name: career.stage_purse(doc, name, number))
                   for name, (text, _) in self.purse.items()]
        for place, variable, label, stage in inputs:
            text = variable.get()
            if text == self.shown.get(place):
                continue
            plain = text.replace('.', '').replace(' ', '')
            if place == ('purse', 'money'):
                plain = plain.replace(',', '').removesuffix('$')        # the game writes 1,000,000 $
            try:
                if place[0] == 'liking':
                    stage(career.liking_value(text))
                    taken = True
                    continue
                if not plain.isascii() or not plain.isdecimal():
                    raise ValueError('ganze Zahl eingeben.')
                stage(int(plain))
                taken = True
            except ValueError as error:
                errors.append(f'{label}: {error}')
        if taken:
            self.refresh_attributes(typing)
            self.changed('Änderung übernommen. „Speichern …“ erstellt DATA und INDEX als Paar.')
        self.app.show_form_note(errors)
        return errors

    def leave(self):
        """A field was left: show the numbers the way they are kept."""
        if not self.filling and not self.apply_inputs(typing=False) and self.has_points():
            self.refresh_attributes()

    def step(self, index, delta):
        name = self.attribute(index)
        if name and self.has_points() and not self.app.busy:
            self.apply_inputs(typing=False)
            value = self.app.document.values(self.own)['active_'+name]+delta
            if career.LOWEST <= value <= career.HIGHEST:
                self.stage(lambda: career.stage_values(self.app.document, {name: value}), f"{self.label(name)}: {value}")

    def set_all(self, whole):
        text = self.bulk.get().strip()
        names = self.role.attributes if whole else self.role.groups[self.group][1]
        value = int(text) if text.isascii() and text.isdecimal() else -1
        self.stage(lambda: career.stage_values(self.app.document, dict.fromkeys(names, value)), f'{len(names)} Attribute auf {value} gesetzt.')

    def stage(self, action, message):
        """Do something with the points; a reason why not goes into the line below the tabs."""
        if not self.has_points() or self.app.busy:
            return
        try:
            action()
        except ValueError as error:
            self.app.show_form_note([str(error)])
            return
        self.app.show_form_note([])
        self.refresh()
        self.changed(message)

    def changed(self, message):
        self.app.career_changed(message)
        self.draw_header()
        self.traits.changed()
        self.purchases.changed()

    # -------------------------------------------------------- everything
    def refresh(self):
        """Another save, or something outside changed."""
        self.cancel()
        self.draw_header()
        self.refresh_attributes()
        self.traits.changed()
        self.purchases.changed()

    def show_entry(self, entry):
        """A row of the page "Geändert" was chosen: its group or its trait."""
        key = entry.id.partition('.')[2]
        if entry.place == 'Profiattribute':
            name = key.removeprefix(career.EXP)
            self.group = next(index for index, (_, names) in enumerate(self.role.groups) if name in names)
            self.refresh_attributes()
        elif key.startswith(career.PURSE):
            if key == career.PURSE+'health':
                self.activities.show('health')
            else:
                self.purse[key.removeprefix(career.PURSE)][1].focus_set()
        elif entry.place in ('Aktivitäten', 'Sympathie'):
            (self.activities if entry.place == 'Aktivitäten' else self.sympathy).show(key.partition('.')[2])
        elif entry.place == 'Käufe':
            self.purchases.show(key.removeprefix(career.PERK))
        elif entry.place == 'Merkmale':
            trait = self.role.traits[int(key.removeprefix(career.TRAIT))]
            self.traits.show_area(trait.area, trait.number)

    def set_busy(self, busy):
        state = ['disabled' if busy or not self.has_points() else '!disabled']
        for row in self.rows:
            for column in (1, 2, 3, 5):
                row['widgets'][column].state(state)
        for _, entry in self.purse.values():
            entry.state(state)
        self.sympathy.set_busy(busy)
        self.activities.set_busy(busy)
        for button in self.purchases.buttons:
            button.state(['disabled' if busy or not self.purchases.ready() else '!disabled'])
        for button in (*self.bulk_buttons, *self.traits.buttons):
            button.state(state)
        self.traits.update_button()


class PurchasePage:
    """What the game sells for money (01.01.2027, user request): categories on the left, their perks as tiles on the right. A double click chooses a
    perk or takes it out, the active ones of the save as well."""
    WIDTH, HEIGHT, GAP = 230, 92, 10        # smallest size of a tile

    def __init__(self, page, notebook):
        self.page, self.app = page, page.app
        self.chosen, self.boxes, self.stale = None, {}, True
        self.categories = list(dict.fromkeys(perk.category for perk in career.perks().values()))       # a goalie has the same ones
        self.frame = ttk.Frame(notebook, padding=(14, 12))
        actions = ttk.Frame(self.frame)
        actions.pack(fill='x', pady=(0, 8))
        # For all categories, not only the open one (user 01.01.2027).
        self.buttons = [ttk.Button(actions, text=text, style='Compact.TButton', command=lambda on=on: self.switch(list(self.perks), on))
                        for text, on in (('Alle auswählen', True), ('Alle abwählen', False))]
        for button in self.buttons:
            button.pack(side='left', padx=(0, 6))
        self.total = tk.StringVar()
        ttk.Label(actions, textvariable=self.total, font=FONT_BOLD).pack(side='left', padx=(10, 0))
        self.note = tk.StringVar()
        fit_text(ttk.Label(self.frame, textvariable=self.note, foreground=MUTED, wraplength=900, justify='left'), 900).pack(side='bottom', fill='x', pady=(8, 0))
        body = ttk.Frame(self.frame)
        body.pack(fill='both', expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        side = ttk.Frame(body, padding=(0, 0, 14, 0))
        side.grid(row=0, column=0, sticky='ns')
        ttk.Style(page.app.root).configure('Side.Section.TRadiobutton', padding=(10, 3))       # eleven of them have to fit
        self.category, self.labels = tk.StringVar(value=self.categories[0]), {}
        for name in self.categories:
            self.labels[name] = ttk.Radiobutton(side, text=name, value=name, variable=self.category, style='Side.Section.TRadiobutton', command=self.category_changed)
            self.labels[name].pack(fill='x', pady=(0, 2))
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0, width=300, height=200)
        self.canvas.grid(row=0, column=1, sticky='nsew')
        self.scroll = ttk.Scrollbar(body, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.bind('<Configure>', lambda _event: self.draw())
        double_clicks(self.canvas, self.at, self.choose, self.toggle)
        self.canvas.bind('<Motion>', lambda event: self.canvas.configure(cursor='hand2' if self.at(event) is not None else ''))
        for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.canvas.bind(event, TraitPage.wheel)
        self.frame.bind('<Map>', lambda _event: self.refresh() if self.stale else None)

    @property
    def perks(self):
        return self.page.role.perks

    def ready(self):
        doc = self.app.document
        return self.page.has_points() and doc.career.perks is not None and career.perk_days(doc, False) is not None

    def shown(self):
        return [number for number, perk in self.perks.items() if perk.category == self.category.get()]

    def at(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        return next((number for number, (x1, y1, x2, y2) in self.boxes.items() if x1 <= x <= x2 and y1 <= y <= y2), None)

    def effects(self, perk):
        """Effects like on the tiles of the game."""
        return ' · '.join(f'{i18n.tr(career.PERK_PERCENT[name])} {signed(amount)} %' if name in career.PERK_PERCENT else
                          f"{i18n.tr(career.PERK_POINTS.get(name) or self.page.label(name))} {signed(amount)}" for name, amount in perk.effects)

    def category_changed(self):
        self.chosen = None
        self.canvas.yview_moveto(0)
        self.refresh()

    def changed(self):
        """Drawing waits until the tab is open."""
        self.stale = True
        if self.frame.winfo_ismapped():
            self.refresh()

    def refresh(self):
        self.stale = False
        ready = self.ready()
        for button in self.buttons:
            button.state(['!disabled' if ready and not self.app.busy else 'disabled'])
        doc = self.app.document
        have = career.active_perks(doc) if ready else {}
        for name, label in self.labels.items():
            numbers = [number for number, perk in self.perks.items() if perk.category == name]
            label.configure(text=f'{i18n.tr(name)}  {sum(number in have for number in numbers)}/{len(numbers)}' if ready else name)
        self.draw()
        if not ready:
            self.total.set('')
            self.note.set('In diesem Spielstand gibt es noch keine Käufe. Im Spiel beginnen sie mit der ersten NHL-Saison.')
            return
        chosen = career.chosen_perks(doc)
        gone = len(career.dropped_perks(doc))
        self.total.set(f'Ausgewählt: {len(chosen)} · Schon aktiv: {len(doc.career.perks)}'+(f' · Abgewählt: {gone}' if gone else ''))
        self.note.set('Doppelklick wählt einen Kauf aus oder ab. Weiß: schon aktiv, grün: ausgewählt. Das Spiel zeigt die Auswahl als aktiv an, Geld kostet sie '
                      'nicht. Merkmal- und X-Factor-Punkte gibt es nur bei einem Kauf im Spiel. Noch nicht geprüft: was beim Ablauf passiert.')

    def draw(self):
        canvas = self.canvas
        canvas.delete('all')
        self.boxes = {}
        if not self.ready():
            return
        doc = self.app.document
        new, have, gone = career.chosen_perks(doc), career.active_perks(doc), career.dropped_perks(doc)
        room = canvas.winfo_width()-6
        columns = max(1, (room+self.GAP)//(self.WIDTH+self.GAP))
        width = min(340, (room+self.GAP)/columns-self.GAP)
        y = 3
        numbers = self.shown()
        for start in range(0, len(numbers), columns):       # row by row: the longest text makes the height
            row, bottom = numbers[start:start+columns], y+self.HEIGHT
            for column, number in enumerate(row):
                perk, active = self.perks[number], number in have
                strong, weak = (SELECT_TEXT, SELECT_TEXT) if active else (TEXT, MUTED)
                time = f'bis {day_to_date(have[number][1]):%d.%m.%Y}' if active else 'abgewählt' if number in gone else '1 Jahr' if perk.yearly else '1 Monat'
                x, line = 15+column*(width+self.GAP), y+9
                for text, colour, font in ((changes.perk_name(perk), strong, (CAPS, 13)), (f'{changes.number(perk.price)} $ · {i18n.tr(time)}', strong, (FONT_FAMILY, 9, 'bold')),
                                           (self.effects(perk), weak, (FONT_FAMILY, 9))):
                    line = canvas.bbox(canvas.create_text(x, line, anchor='nw', text=text, fill=colour, font=font, width=width-22))[3]+3
                bottom = max(bottom, line+6)
            for column, number in enumerate(row):
                x = 3+column*(width+self.GAP)
                self.boxes[number] = x, y, x+width, bottom
                tile(canvas, self.boxes[number], GREEN if number in new else TEXT if number in have else None, number == self.chosen)
            y = bottom+self.GAP
        canvas.tag_lower('tile')
        if TraitPage.scrollable(canvas, max(box[3] for box in self.boxes.values())+4):
            self.scroll.grid(row=0, column=2, sticky='ns')
        else:
            self.scroll.grid_remove()

    def choose(self, number):
        if number is not None:
            self.chosen = number
            self.draw()

    def toggle(self, number):
        if number is not None and self.ready():
            self.chosen = number
            self.switch([number], number not in career.active_perks(self.app.document))

    def switch(self, wanted, on):
        if not self.ready() or self.app.busy:
            return
        changed = career.switch_perks(self.app.document, wanted, on)
        if changed:
            self.page.changed(f'Käufe: {len(changed)} {"ausgewählt" if on else "abgewählt"}.')
            self.app.show_form_note([])

    def show(self, number):
        self.chosen = int(number)
        self.category.set(self.perks[self.chosen].category)
        self.app.tabs.select(self.frame)
        self.refresh()


class SympathyPage:
    """The likings themselves in the numbers of the game (user 01.01.2027: apart from the activities, whose energy makes them grow)."""
    def __init__(self, page, notebook):
        self.page, self.app = page, page.app
        self.frame = ttk.Frame(notebook, padding=(14, 12))
        self.inputs, self.bars, self.levels = {}, {}, {}
        for name, title in career.LIKINGS.items():
            card = ttk.Frame(self.frame, style='Card.TFrame', padding=(18, 12))
            card.pack(fill='x', pady=(0, 10))
            card.columnconfigure(1, weight=1)
            text, level = tk.StringVar(), tk.StringVar()
            canvas = tk.Canvas(card, bg=SURFACE, highlightthickness=0, height=40, width=200)
            canvas.bind('<Configure>', lambda _event, name=name: self.draw(name))
            slider(canvas, page, lambda x, name=name: self.drag(name, x))
            ttk.Label(card, text=title, style='CardTitle.TLabel', width=14).grid(row=0, column=0, sticky='w')
            ttk.Label(card, textvariable=level, style='CardNote.TLabel').grid(row=1, column=0, sticky='w')
            canvas.grid(row=0, column=1, rowspan=2, sticky='ew', padx=14)
            entry = ttk.Entry(card, textvariable=text, width=9, justify='center')
            entry.grid(row=0, column=2, rowspan=2)
            ttk.Label(card, text='von 10.000', style='CardNote.TLabel').grid(row=0, column=3, rowspan=2, padx=(8, 0))
            page.watch(text, entry)
            self.inputs[name], self.bars[name], self.levels[name] = (text, entry), canvas, level
        actions = ttk.Frame(self.frame)
        actions.pack(fill='x')
        self.button = ttk.Button(actions, text='Alle aufs Maximum', style='Compact.TButton', command=self.all)
        self.button.pack(side='left', padx=(0, 12))
        self.note = tk.StringVar()
        fit_text(ttk.Label(actions, textvariable=self.note, foreground=MUTED, wraplength=600, justify='left'), 760).pack(side='left', fill='x', expand=True)

    def ready(self):
        return self.page.has_points() and bool(self.app.document.career.likings)

    def fill(self, focus):
        ready = self.ready()
        for name, (text, entry) in self.inputs.items():
            if entry is not focus:
                text.set(career.liking_text(career.liking(self.app.document, name)) if ready else '')
            self.page.shown['liking', name] = text.get()
            self.draw(name)
        self.note.set('Balken ziehen oder Zahl von -10.000 bis 10.000 eintippen, 0 ist neutral. Was die Stufen bringen, steht bei „Aktivitäten“.'
                      if ready else 'Die Sympathien wurden in diesem Spielstand nicht gefunden.')

    def drag(self, name, x):
        if self.ready():
            value = ActivityPage.value_at(2*x/max(200, self.bars[name].winfo_width())-1)
            self.inputs[name][0].set(career.liking_text(value))
            self.draw(name, value)

    def draw(self, name, value=None):
        self.bars[name].delete('all')
        if not self.ready():
            self.levels[name].set('')
            return
        doc = self.app.document
        value = career.liking(doc, name) if value is None else value
        ActivityPage.draw_liking(self.bars[name], value)
        self.levels[name].set(ActivityPage.level_text(value))
        self.inputs[name][1].configure(foreground=GREEN if value != doc.career.likings[name] else TEXT)

    def all(self):
        def highest():
            for name in self.app.document.career.likings:
                career.stage_liking(self.app.document, name, career.LIKING_MOST)
        if self.ready():
            self.page.stage(highest, 'Sympathien aufs Maximum gesetzt.')

    def show(self, name):
        """From the page "Geändert"."""
        self.app.tabs.select(self.frame)
        self.inputs[name][1].focus_set()

    def set_busy(self, busy):
        state = ['disabled' if busy or not self.ready() else '!disabled']
        for _, entry in self.inputs.values():
            entry.state(state)
        self.button.state(state)


class ActivityPage:
    """The screen of the game for the energy (picture and wish of the user, 01.01.2027): six cards on the left, the chosen one on the right. Brand,
    management and teammates have bars of six parts, neutral in the middle: the levels -3 to 3 (user) with their limits and effects from
    beaprokernel.brk, tables 14 to 16, 23 and 24. The bars of the two trainings have six parts, too, and a full one is
    a point; here they go up to five, the last part is paid in the game (user)."""
    STEPS = {1: (0, 2500, 6000, career.LIKING_MOST), -1: (0, 2999, 6999, career.LIKING_MOST)}       # last values of the levels 0 to 3 on both sides
    TRAININGS = {'traits': ('Techniktraining', 'Merkmalpunkte'), 'xfactor': ('X-Factor-Training', 'X-Factor-Punkte')}
    TITLES = {**career.LIKINGS, 'health': career.PURSE_LABELS['health'], **{name: titles[1] for name, titles in TRAININGS.items()}}
    # Percent on the levels 1 to 3 of a skater, with the other sign on -1 to -3. Goalies have other ones for management and teammates.
    EFFECTS = {'brand': (('Social-Media-Follower', (5, 10, 15)), ('Geld', (5, 10, 15)), ('Managementsympathie', (-5, -10, -15))),
               'management': (('Penalty-Kill-Reihen-Score', (5, 10, 15)), ('Zusätzlicher-Angriff-Score', (5, 10, 15)), ('Markensympathie', (-5, -10, -15))),
               'teammates': (('Passen', (1, 3, 5)), ('Off. Bewusstsein', (1, 3, 5)), ('Markensympathie', (-5, -10, -15)))}
    GOALIE_EFFECTS = {**EFFECTS, 'management': (('Rebound-Kontrolle', (1, 3, 5)), ('Erholung', (1, 3, 5)), ('Markensympathie', (-5, -10, -15))),
                      'teammates': (('Tempo', (1, 3, 5)), ('Übersicht', (1, 3, 5)), ('Markensympathie', (-5, -10, -15)))}        # tables, no save yet
    GOALIE_HEALTHY = tuple((name, 5) for name in ('Beweglichkeit', 'Widerstandsfähigkeit', 'Ausdauer', 'Rebound-Kontrolle', 'Erholung', 'Tempo'))
    HEALTHY = tuple((name, 5) for name in ('Beschleunigung', 'Beweglichkeit', 'Widerstandsfähigkeit', 'Ausdauer'))       # picture of the user, 31.12.2026
    # Names of the language files (TXT_LIKEABILITIES_NAME_TEXT_LEVEL_0 to 6, TXT_HEALTH_NAME_TEXT_LEVEL_0 to 6), first values of health: table 22.
    NAMES = {-3: 'VERSTOSSEN', -2: 'NICHT BEVORZUGT', -1: 'UNBELIEBT', 0: 'NEUTRAL', 1: 'BELIEBT', 2: 'BEVORZUGT', 3: 'ZUVERLÄSSIG'}
    HEALTH = {90: 'MAXIMUM', 76: 'ENERGIEGELADEN', 61: 'AKTIV', 46: 'MÜDE', 31: 'ERSCHÖPFT', 16: 'MATT', 0: 'AUSGELAUGT'}
    FRESH = 76          # the bar of the game is green with 85 and orange with 67 (pictures of the user, 01.01.2027)
    GAP, ORANGE = 6, '#f0a30a'

    def __init__(self, page, notebook):
        self.page, self.app, self.chosen, self.parts = page, page.app, 'brand', None        # parts: while a training bar moves
        self.frame = ttk.Frame(notebook, padding=(14, 12))
        self.frame.columnconfigure(0, weight=2, uniform='activities')
        self.frame.columnconfigure(1, weight=3, uniform='activities')
        self.frame.rowconfigure(0, weight=1)
        self.cards = tk.Canvas(self.frame, bg=BG, highlightthickness=0, width=260, height=300, cursor='hand2')
        self.cards.grid(row=0, column=0, sticky='nsew', padx=(0, 14))
        self.cards.bind('<Configure>', lambda _event: self.draw_cards())
        self.cards.bind('<Button-1>', self.clicked)
        self.bars, self.effects, self.details, self.counts = {}, {}, {}, {}
        for name, title in self.TITLES.items():
            card = self.details[name] = ttk.Frame(self.frame, style='Card.TFrame', padding=(20, 14))
            card.columnconfigure(0, weight=1)
            card.rowconfigure(2, weight=int(name not in self.TRAININGS))
            ttk.Label(card, text=title.upper(), style='CardTitle.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 8))
            canvas = self.bars[name] = tk.Canvas(card, bg=SURFACE, highlightthickness=0, height=40, width=200)
            canvas.grid(row=1, column=0, columnspan=2, sticky='ew')
            canvas.bind('<Configure>', lambda _event, name=name: self.draw_one(name))
            slider(canvas, page, lambda x, name=name: self.drag(name, x))
            if name in self.TRAININGS:
                canvas.bind('<ButtonRelease-1>', lambda _event, name=name: self.train(name))
                self.add_points(card, name)
                continue
            if name == 'health':
                text = tk.StringVar()
                value = ttk.Frame(card, style='Card.TFrame')
                value.grid(row=0, column=1, sticky='e', pady=(0, 8))
                entry = ttk.Entry(value, textvariable=text, width=8, justify='center')
                entry.pack(side='left')
                ttk.Label(value, text='von 100', style='CardNote.TLabel').pack(side='left', padx=(8, 0))
                page.watch(text, entry)
                page.purse[name] = text, entry
            else:
                ttk.Label(card, text='Hier in ganzen Teilen, mit genauer Zahl im Reiter „Sympathie“. Beides ist derselbe Wert.', style='CardNote.TLabel',
                          wraplength=520, justify='left').grid(row=3, column=0, columnspan=2, sticky='w', pady=(12, 0))
            effect = self.effects[name] = tk.Canvas(card, bg=SURFACE, highlightthickness=0, height=110, width=200)
            effect.grid(row=2, column=0, columnspan=2, sticky='nsew', pady=(10, 0))
            effect.bind('<Configure>', lambda _event, name=name: self.draw_one(name))
        actions = ttk.Frame(self.frame)
        actions.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        self.button = ttk.Button(actions, text='Alle aufs Maximum', style='Compact.TButton', command=self.all)
        self.button.pack(side='left', padx=(0, 12))
        self.note = tk.StringVar()
        fit_text(ttk.Label(actions, textvariable=self.note, foreground=MUTED, wraplength=600, justify='left'), 760).pack(side='left', fill='x', expand=True)
        self.choose('brand')

    def add_points(self, card, name):
        """The points a training gives, with buttons; the field for typing them stands in the header."""
        row = ttk.Frame(card, style='Card.TFrame')
        row.grid(row=2, column=0, columnspan=2, sticky='nw', pady=(14, 0))
        ttk.Label(row, text='Vorhandene Punkte', style='Card.TLabel').pack(side='left', padx=(0, 14))
        count = self.counts[name] = tk.StringVar()
        buttons = []
        for sign, delta in (('−', -1), ('+', 1)):
            buttons.append(ttk.Button(row, text=sign, width=2, style='Step.TButton', takefocus=False, command=lambda d=delta: self.add(name, d)))
        buttons[0].pack(side='left')
        ttk.Label(row, textvariable=count, style='Card.TLabel', width=5, anchor='center', font=FONT_BOLD).pack(side='left')
        buttons[1].pack(side='left')
        self.details[name].buttons = buttons
        ttk.Label(card, text='6 von 6 = 1 Punkt. Hier gehen höchstens 5, den letzten Teil zahlst du im Spiel ein.', style='CardNote.TLabel',
                  wraplength=520, justify='left').grid(row=3, column=0, columnspan=2, sticky='w', pady=(12, 0))

    def add(self, name, delta):
        doc = self.app.document
        if self.page.has_points() and name in doc.career.purse:
            self.page.apply_inputs(typing=False)
            count = career.purse(doc, name)+delta
            if 0 <= count <= career.LIMITS[name]:
                self.page.stage(lambda: career.stage_purse(doc, name, count), f'{career.PURSE_LABELS[name]}: {count}')

    def train(self, name):
        """The bar was let go."""
        parts, self.parts = self.parts, None
        if parts is not None:
            self.page.stage(lambda: career.stage_training(self.app.document, name, parts), f'{self.TITLES[name]}: {parts} von 6 Teilen.')

    def choose(self, name):
        self.chosen = name
        for other, card in self.details.items():
            card.grid(row=0, column=1, sticky='nsew') if other == name else card.grid_remove()
        self.draw_cards()

    def show(self, name):
        """From the page "Geändert"."""
        self.app.tabs.select(self.frame)
        self.choose(name)
        if name == 'health':
            self.page.purse[name][1].focus_set()

    def card_height(self):
        return max(44, (self.cards.winfo_height()-5*self.GAP)/6)

    def clicked(self, event):
        index = int(event.y//(self.card_height()+self.GAP))
        if 0 <= index < len(self.TITLES):
            self.page.leave()               # what is typed on the card that goes away counts
            self.choose(list(self.TITLES)[index])

    @classmethod
    def level(cls, value):
        """-3 to 3."""
        side = -1 if value < 0 else 1
        return side*next(i for i, last in enumerate(cls.STEPS[side]) if abs(value) <= last)

    @classmethod
    def level_text(cls, value):
        level = cls.level(value)
        return f'STUFE {signed(level)} · {i18n.tr(cls.NAMES[level])}'

    @classmethod
    def gains(cls, name, level, goalie=False):
        """[(what, percent)] of a level. On 0 the game counts the same as on 1 (table 24)."""
        return [(what, percent[max(1, abs(level))-1]*(-1 if level < 0 else 1)) for what, percent in (cls.GOALIE_EFFECTS if goalie else cls.EFFECTS)[name]]

    @classmethod
    def health_text(cls, value):
        return f'{value} · {i18n.tr(next(name for first, name in cls.HEALTH.items() if value >= first))}'

    def draw_cards(self, dragged=None):
        """dragged: (name, value) while a bar moves."""
        canvas = self.cards
        canvas.delete('all')
        if not self.page.has_points():
            return
        doc, width, height = self.app.document, canvas.winfo_width(), self.card_height()
        for index, (name, title) in enumerate(self.TITLES.items()):
            y, chosen = index*(height+self.GAP), name == self.chosen
            canvas.create_rectangle(0, y, width, y+height, fill=RAISED if chosen else SURFACE, width=0)
            if chosen:
                canvas.create_rectangle(0, y+height-3, width, y+height, fill=SELECT, width=0)
            heading = canvas.create_text(14, y+height*.3, anchor='w', text=title.upper(), fill=TEXT, font=(CAPS, 13))
            x1, x2, top = 14, width-14, y+height*.62
            middle, colour = x1, GREEN
            if name in self.TRAININGS:
                percent = dragged[1] if dragged and dragged[0] == name else career.training(doc, name) or 0
                share, colour, right = career.training_share(percent), self.ORANGE, f'{career.training_parts(percent)} von 6'
                canvas.create_text(canvas.bbox(heading)[2]+10, y+height*.3, anchor='w', text=self.TRAININGS[name][0], fill=MUTED, font=(FONT_FAMILY, 9))
            elif name == 'health':
                value = dragged[1] if dragged and dragged[0] == name else career.purse(doc, name) if name in doc.career.purse else 0
                share, colour, right = value/100, GREEN if value >= self.FRESH else self.ORANGE, self.health_text(value)
            elif name in doc.career.likings:
                value = dragged[1] if dragged and dragged[0] == name else career.liking(doc, name)
                middle, share, right = (x1+x2)/2, self.share(value)/2, self.level_text(value)
                colour = GREEN if value > 0 else RED
            else:
                share, right = 0, ''
            canvas.create_text(x2, y+height*.3, anchor='e', text=right, fill=TEXT if chosen else MUTED, font=FONT_BOLD)
            canvas.create_rectangle(x1, top, x2, top+8, fill=FIELD, width=0)
            canvas.create_rectangle(middle, top, middle+(x2-x1)*share, top+8, fill=colour, width=0)
            for part in range(1, 6):
                canvas.create_line(x1+(x2-x1)*part/6, top, x1+(x2-x1)*part/6, top+8, fill=SURFACE)

    def draw_one(self, name):
        if name in self.TRAININGS:
            self.draw_training(name)
        elif name == 'health':
            self.draw_health()
        else:
            self.draw(name)

    def draw_training(self, name, percent=None):
        canvas = self.bars[name]
        canvas.delete('all')
        doc = self.app.document
        if not self.page.has_points() or name not in doc.career.training:
            return
        width, percent = max(200, canvas.winfo_width()), career.training(doc, name) if percent is None else percent
        canvas.create_text(0, 8, anchor='w', text=self.TRAININGS[name][0], fill=MUTED, font=(FONT_FAMILY, 9))
        canvas.create_text(width, 8, anchor='e', text=f'{career.training_parts(percent)} von 6', font=FONT_BOLD,
                           fill=GREEN if percent != doc.career.training[name] else TEXT)
        canvas.create_rectangle(0, 20, width, 32, fill=FIELD, width=0)
        canvas.create_rectangle(0, 20, width*career.training_share(percent), 32, fill=self.ORANGE, width=0, tags='value')
        for part in range(1, 6):
            canvas.create_line(width*part/6, 20, width*part/6, 32, fill=SURFACE)
        knob(canvas, width*career.training_share(percent), 20, 32, width)

    def draw_effects(self, name, blocks):
        """Small signs like in the game. blocks: [(heading, [(what, percent)], True = counts now)]"""
        canvas, y = self.effects[name], 0
        canvas.delete('all')
        room = max(200, canvas.winfo_width())
        for heading, gains, now in blocks:
            canvas.create_text(0, y+10, anchor='w', text=heading, fill=ACCENT if now else MUTED, font=HEADING)
            x, y = 0, y+26
            for what, percent in gains:
                first = canvas.create_text(x+8, y+12, anchor='w', text=f'{signed(percent)} %', fill=(GREEN if percent > 0 else RED) if now else MUTED, font=FONT_BOLD)
                second = canvas.create_text(canvas.bbox(first)[2]+8, y+12, anchor='w', text=what, fill=TEXT if now else MUTED, font=(FONT_FAMILY, 9))
                end = canvas.bbox(second)[2]+8
                if end > room and x:
                    for item in (first, second):
                        canvas.move(item, -x, 30)
                    x, y, end = 0, y+30, end-x
                canvas.tag_lower(canvas.create_rectangle(x, y, end, y+24, fill=RAISED, outline=LINE))
                x = end+8
            y += 40
        if name == 'health':
            canvas.create_text(0, y, anchor='nw', text='Gesunkene Widerstandsfähigkeit bei „Profiattribute“ anheben.', fill=MUTED, font=(FONT_FAMILY, 9), width=room)

    def ready(self):
        return self.page.has_points() and bool(self.app.document.career.likings)

    def fill(self):
        for name, count in self.counts.items():
            have = self.page.has_points() and name in self.app.document.career.purse
            count.set(str(career.purse(self.app.document, name)) if have else '')
        for name in self.TITLES:
            self.draw_one(name)
        self.draw_cards()
        self.note.set('Hier setzt du, was im Spiel Energie kostet: Karte links wählen, rechts auf einen der sechs Teile klicken.' if self.ready() else
                      'Die Sympathien wurden in diesem Spielstand nicht gefunden.')

    @classmethod
    def share(cls, value):
        """Place on the bar from -1 to 1."""
        size = abs(value)
        side = -1 if value < 0 else 1
        part = next(i for i in range(3) if size <= cls.STEPS[side][i+1])
        low, high = cls.STEPS[side][part:part+2]
        return side*(part+(size-low)/(high-low))/3

    @classmethod
    def value_at(cls, share):
        """The other way round, in whole numbers."""
        size = min(1, abs(share))*3
        part = min(2, int(size))
        low, high = cls.STEPS[-1 if share < 0 else 1][part:part+2]
        value = round((low+(high-low)*(size-part))/100)*100
        return -value if share < 0 else value

    def drag(self, name, x):
        width = max(200, self.bars[name].winfo_width())
        part = min(6, max(1, int(6*x/width)+1))         # whole parts like in the game; the part under the mouse is filled
        if name in self.TRAININGS:
            if name in self.app.document.career.training:
                self.parts = 0 if x < 6 else min(5, part)
                percent = career.TRAINING_PARTS[self.parts]
                self.draw_training(name, percent)
                self.draw_cards((name, percent))
        elif name == 'health':
            if name in self.app.document.career.purse:
                value = 0 if x < 6 else round(100*part/6)
                self.page.purse[name][0].set(str(value))
                self.draw_health(value)
                self.draw_cards((name, value))
        elif self.ready():
            value = 0 if abs(x-width/2) < 6 else self.STEPS[1][part-3] if part > 3 else -self.STEPS[-1][4-part]
            self.page.sympathy.inputs[name][0].set(career.liking_text(value))       # one value in the save: the field counts on release
            self.draw(name, value)
            self.draw_cards((name, value))

    def draw(self, name, value=None):
        canvas = self.bars[name]
        canvas.delete('all')
        if not self.ready():
            return
        value = career.liking(self.app.document, name) if value is None else value
        self.draw_liking(canvas, value)
        level = self.level(value)
        self.draw_effects(name, [(f'WIRKT GERADE (STUFE {signed(level)})', self.gains(name, level, self.page.role.goalie), True)]
                          + ([(f'NÄCHSTE STUFE ({signed(level+1)})', self.gains(name, level+1, self.page.role.goalie), False)] if level < 3 else []))

    @classmethod
    def draw_liking(cls, canvas, value):
        width = max(200, canvas.winfo_width())
        middle = width/2
        end = middle+cls.share(value)*middle
        canvas.create_rectangle(0, 18, width, 30, fill=FIELD, width=0)
        canvas.create_rectangle(min(middle, end), 18, max(middle, end), 30, fill=GREEN if value > 0 else RED, width=0, tags='value')
        for part in range(1, 6):
            canvas.create_line(width*part/6, 18, width*part/6, 30, fill=SURFACE)
        knob(canvas, end, 18, 30, width)
        for x, anchor, text in ((0, 'w', 'VERSTOSSEN'), (middle, 'center', 'NEUTRAL'), (width, 'e', 'ZUVERLÄSSIG')):
            canvas.create_text(x, 8, anchor=anchor, text=text, fill=MUTED, font=(FONT_FAMILY, 8))

    def draw_health(self, value=None):
        canvas = self.bars['health']
        canvas.delete('all')
        if not self.page.has_points() or 'health' not in self.app.document.career.purse:
            return
        doc, width = self.app.document, max(200, canvas.winfo_width())
        value = career.purse(doc, 'health') if value is None else value
        canvas.create_rectangle(0, 18, width, 30, fill=FIELD, width=0)
        canvas.create_rectangle(0, 18, width*value/100, 30, fill=GREEN if value >= self.FRESH else self.ORANGE, width=0, tags='value')
        for part in range(1, 6):
            canvas.create_line(width*part/6, 18, width*part/6, 30, fill=SURFACE)
        knob(canvas, width*value/100, 18, 30, width)
        for x, anchor, text in ((0, 'w', 'GERING'), (width/2, 'center', 'MITTEL'), (width, 'e', 'MAXIMUM')):
            canvas.create_text(x, 8, anchor=anchor, text=text, fill=MUTED, font=(FONT_FAMILY, 8))
        self.page.purse['health'][1].configure(foreground=GREEN if value != doc.career.purse['health'] else TEXT)
        self.draw_effects('health', [('WIRKT GERADE' if value == 100 else 'BEI VOLLER GESUNDHEIT', self.GOALIE_HEALTHY if self.page.role.goalie else self.HEALTHY, value == 100)])

    def all(self):
        def highest():
            if 'health' in self.app.document.career.purse:
                career.stage_purse(self.app.document, 'health', 100)
            for name in self.app.document.career.likings:
                career.stage_liking(self.app.document, name, career.LIKING_MOST)
            for name in self.app.document.career.training:
                career.stage_training(self.app.document, name, 5)
        if self.ready():
            self.page.stage(highest, 'Alle Aktivitäten aufs Maximum gesetzt.')

    def set_busy(self, busy):
        state = ['disabled' if busy or not self.ready() else '!disabled']
        self.button.state(state)
        for name in self.TRAININGS:
            for button in self.details[name].buttons:
                button.state(state)


class TraitPage:
    """The trait trees. A click shows a trait, the button or a double click unlocks it."""
    CELL, ROW = (62, 104), (46, 64)     # smallest and largest width and height of a place in the grid

    def __init__(self, page, notebook):
        self.page, self.app = page, page.app
        self.area, self.chosen, self.stale = 0, None, True
        self.boxes = {}                 # {number of the trait: (x1, y1, x2, y2)}
        self.frame = ttk.Frame(notebook, padding=(14, 10))
        top = ttk.Frame(self.frame)
        top.pack(fill='x', pady=(0, 8))
        self.area_choice = tk.IntVar(value=0)
        self.areas = {}                 # {number: button}, only those of the role are shown
        for role in (career.SKATER, career.KEEPER):
            for area in role.areas:
                title = 'Dialog' if area == career.TALK else role.groups[area-role.first_area][0]
                self.areas[area] = ttk.Radiobutton(top, text=title, value=area, variable=self.area_choice, style='Section.TRadiobutton', command=self.area_changed)
        self.all_button = ttk.Button(top, text='Alle freischalten', style='Compact.TButton', command=lambda: self.all(True))
        self.none_button = ttk.Button(top, text='Alle zurücknehmen', style='Compact.TButton', command=lambda: self.all(False))
        for button in (self.none_button, self.all_button):
            button.pack(side='right', padx=(6, 0))
        self.note = tk.StringVar()
        fit_text(ttk.Label(self.frame, textvariable=self.note, foreground=MUTED, wraplength=900, justify='left'), 1300).pack(side='bottom', fill='x', pady=(8, 0))
        body = ttk.Frame(self.frame)
        body.pack(fill='both', expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0, width=300, height=200)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.scroll = ttk.Scrollbar(body, orient='vertical', command=self.canvas.yview)     # only there while the tree is too high
        self.canvas.configure(yscrollcommand=self.scroll.set)
        side = ttk.Frame(body, padding=(14, 0, 0, 0))
        side.grid(row=0, column=2, sticky='ns')
        side.rowconfigure(0, weight=1)
        self.card = tk.Canvas(side, bg=SURFACE, highlightthickness=0, width=380, height=200)
        self.card.grid(row=0, column=0, sticky='nsew')
        self.button = ttk.Button(side, style='Accent.TButton', command=lambda: self.switch(self.chosen))
        self.button.grid(row=1, column=0, sticky='ew', pady=(8, 0))
        self.buttons = (self.button, self.all_button, self.none_button)
        self.canvas.bind('<Configure>', lambda _event: self.draw())
        self.card.bind('<Configure>', lambda _event: self.draw_card())
        double_clicks(self.canvas, self.at, self.choose, self.switch)
        for canvas in (self.canvas, self.card):
            for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                canvas.bind(event, self.wheel)
        self.canvas.bind('<Motion>', lambda event: self.canvas.configure(cursor='hand2' if self.at(event) else ''))
        self.frame.bind('<Map>', lambda _event: self.refresh() if self.stale else None)

    def at(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        return next((number for number, (x1, y1, x2, y2) in self.boxes.items() if x1 <= x <= x2 and y1 <= y <= y2), None)

    @staticmethod
    def wheel(event):
        if event.widget.yview() != (0.0, 1.0):
            event.widget.yview_scroll(-1 if event.num == 4 or event.delta > 0 else 1, 'units')
        return 'break'

    @staticmethod
    def scrollable(canvas, height):
        """Let the canvas scroll if its content is higher; returns whether it is."""
        room = canvas.winfo_height()
        canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), max(height, room)), yscrollincrement=24)
        if height <= room:
            canvas.yview_moveto(0)
        return height > room > 1

    def area_changed(self):
        self.show_area(self.area_choice.get())

    def show_area(self, area, number=None):
        self.area, self.chosen = area, number
        self.area_choice.set(area)
        self.refresh()

    def choose(self, number):
        if number is not None:
            self.chosen = number
            self.card.yview_moveto(0)
            self.refresh()

    def switch(self, number):
        if number is None or self.app.busy or not self.page.has_points():
            return
        self.chosen, had = number, number in career.active_traits(self.app.document)
        self.page.stage(lambda: career.switch_trait(self.app.document, number), 'Merkmal zurückgenommen.' if had else 'Merkmal freigeschaltet.')

    def all(self, unlock):
        """Unlock every trait of the shown area or take them back."""
        doc = self.app.document

        def action():
            for number, trait in self.page.role.traits.items():
                if trait.area == self.area and number != career.FIRST_TRAIT and (number in career.active_traits(doc)) != unlock:
                    career.switch_trait(doc, number)
        self.page.stage(action, 'Merkmale freigeschaltet.' if unlock else 'Merkmale zurückgenommen.')

    def changed(self):
        """Drawing waits until the tab is open."""
        self.stale = True
        if self.frame.winfo_ismapped():
            self.refresh()

    def show_areas(self):
        """The groups of the role in front of the dialogue."""
        wanted = self.page.role.areas
        if [button for button in self.frame.winfo_children()[0].pack_slaves() if button in self.areas.values()] != [self.areas[area] for area in wanted]:
            for button in self.areas.values():
                button.pack_forget()
            for area in wanted:
                self.areas[area].pack(side='left', padx=(0, 6))
        if self.area not in wanted:
            self.area, self.chosen = wanted[0], None
            self.area_choice.set(self.area)

    def refresh(self):
        self.stale = False
        self.show_areas()
        if self.chosen is None or self.page.role.traits[self.chosen].area != self.area:
            self.chosen = next(number for number, trait in self.page.role.traits.items() if trait.area == self.area)
        self.draw()
        self.draw_card()
        self.update_button()
        ready = self.page.has_points()
        have = [self.page.role.traits[number] for number in career.credited(self.app.document)] if ready else []
        count = f"{len(have)} {'Merkmal' if len(have) == 1 else 'Merkmale'} freigeschaltet (im Spiel {sum(t.cost for t in have)} MP). " if have else ''
        self.note.set('' if not ready else count+'Ein Merkmal schaltet auch alle davor frei und kostet hier keine Merkmalpunkte. Doppelklick wählt an und ab. Weiß: im Spiel gekauft, grün: neu. '
                      'Im Spiel bestätigt.')

    def update_button(self):
        trait = self.page.role.traits.get(self.chosen)
        ready = trait is not None and self.page.has_points()
        first = ready and trait.number == career.FIRST_TRAIT
        usable = ready and not first and not self.app.busy
        had = usable and trait.number in career.active_traits(self.app.document)
        self.button.configure(text='Startmerkmal' if first else 'Abwählen' if had else 'Freischalten', state='normal' if usable else 'disabled')
        for button in (self.all_button, self.none_button):
            button.configure(state='normal' if self.page.has_points() and not self.app.busy else 'disabled')

    # -------------------------------------------------------- drawing
    def draw(self):
        canvas = self.canvas
        canvas.delete('all')
        self.boxes = {}
        if not self.page.has_points():
            return
        shown = [trait for trait in self.page.role.traits.values() if trait.area == self.area]
        first, last = min(t.column for t in shown), max(t.column for t in shown)
        rows = max(t.row for t in shown)
        limit = lambda size, bounds: max(bounds[0], min(bounds[1], size))
        cell = limit((canvas.winfo_width()-8)/(last-first+1), self.CELL)
        root = 74                                   # height of the big tile on top
        row = limit((canvas.winfo_height()-root-14)/max(1, rows), self.ROW)
        new, width, height = career.credited(self.app.document), cell-10, min(row-12, 44)
        bought = career.active_traits(self.app.document)-new
        have = new | bought
        mark = lambda number: GREEN if number in new else TEXT
        for trait in shown:
            x = 4+(trait.column-first+.5)*cell
            if trait.row:
                y = root+14+(trait.row-1)*row
                self.boxes[trait.number] = (x-width/2, y, x+width/2, y+height)
            else:
                self.boxes[trait.number] = (max(2, x-70), 2, max(2, x-70)+140, root-6)
        for trait in shown:                         # lines first, they lie below the tiles
            x1, y1, x2, y2 = self.boxes[trait.number]
            for parent in trait.parents:
                p1, q1, p2, q2 = self.boxes[parent]
                colour = mark(trait.number) if trait.number in have else LINE_STRONG
                if abs(q1-y1) < 1:
                    canvas.create_line(min(p2, x2), y1+height/2, max(p1, x1), y1+height/2, fill=colour)
                else:
                    middle, centre, turn = (p1+p2)/2, (x1+x2)/2, y1-5
                    canvas.create_line(middle, q2, middle, turn, centre, turn, centre, y1, fill=colour)
        for trait in shown:
            x1, y1, x2, y2 = self.boxes[trait.number]
            active, chosen, middle, centre = trait.number in have, trait.number == self.chosen, (x1+x2)/2, (y1+y2)/2
            tile(canvas, (x1, y1, x2, y2), mark(trait.number) if active else None, chosen)
            colour = SELECT_TEXT if active else TEXT if chosen else MUTED
            if not trait.row:
                gain = next(iter(trait.gains.values()), 0)
                canvas.create_text(middle, centre-(8 if gain else 0), text=career.TREES[trait.tree], fill=SELECT_TEXT if active else TEXT, width=132, justify='center', font=(CAPS, 13))
                if gain:
                    canvas.create_text(middle, y2-14, text='+'+changes.number(gain)+' EXP', fill=colour, font=(FONT_FAMILY, 9))
            elif trait.gains:
                (name, points), more = next(iter(trait.gains.items())), len(trait.gains) > 1
                canvas.create_text(middle, centre-8, text=(GOALIE_SHORT if self.page.role.goalie else SHORT)[name]+(' …' if more else ''), fill=colour, font=(FONT_FAMILY, 9, 'bold'))
                canvas.create_text(middle, centre+8, text='+'+changes.number(points), fill=colour, font=(FONT_FAMILY, 9))
            else:
                canvas.create_text(middle, centre, text=TALK[trait.tree][trait.branch-1][0], width=width-4, justify='center', fill=colour, font=(FONT_FAMILY, 8, 'bold'))
        if self.scrollable(canvas, max(box[3] for box in self.boxes.values())+4):
            self.scroll.grid(row=0, column=1, sticky='ns')
        else:
            self.scroll.grid_remove()

    def draw_card(self):
        canvas = self.card
        canvas.delete('all')
        trait = self.page.role.traits.get(self.chosen)
        if trait is None or not self.page.has_points():
            return
        doc, width = self.app.document, canvas.winfo_width()
        active = trait.number in career.active_traits(doc)
        bought, gone = active and trait.number in doc.career.bought, trait.number in career.dropped(doc)
        talk = TALK.get(trait.tree)
        canvas.create_text(18, 16, anchor='nw', text=(talk[trait.branch-1][0] if talk else career.TREES[trait.tree]).upper(), fill=TEXT, font=(CAPS, 21), width=width-30)
        names = list(trait.gains)
        x = 18
        if trait.row and len(names) == 1:
            item = canvas.create_text(x, 62, anchor='w', text=self.page.label(names[0]), fill=TEXT, font=FONT_BOLD)
            x = canvas.bbox(item)[2]+10
        item = canvas.create_text(x+6, 62, anchor='w', text=f'ST {trait.step}', fill=TEXT, font=(FONT_FAMILY, 9, 'bold'))
        x1, y1, x2, y2 = canvas.bbox(item)
        canvas.create_rectangle(x1-5, y1-2, x2+4, y2+2, outline=LINE_STRONG)
        canvas.create_text(18, 90, anchor='w', text='IM SPIEL GEKAUFT' if bought else 'FREIGESCHALTET' if active else 'ABGEWÄHLT' if gone else f'KOSTET IM SPIEL {trait.cost} MP', fill=TEXT if bought else GREEN if active else MUTED, font=(FONT_FAMILY, 9, 'bold'))
        text = (talk[trait.branch-1][1] if talk else (GOALIE_MEANING if self.page.role.goalie else MEANING)[names[0]] if len(names) == 1 else
                'Der Einstieg in diesen Baum. Er verbessert mehrere Attribute.' if not trait.row else 'Verbessert mehrere Attribute.')
        item = canvas.create_text(18, 108, anchor='nw', text=text, fill=TEXT, font=(FONT_FAMILY, 10), width=width-36)
        y = canvas.bbox(item)[3]+22
        self.scrollable(canvas, y+28+26*len(names) if names else y)
        if not names:
            return
        canvas.create_text(18, y, anchor='w', text='WIRKUNG AUF DEINE ATTRIBUTE', fill=ACCENT, font=HEADING)
        canvas.create_line(18, y+12, width-18, y+12, fill=LINE_STRONG)
        y += 28
        for name in names:
            now, gain = career.points(doc, name), trait.gains[name]
            before, after = (now-gain, now) if active else (now, min(career.MOST_POINTS, now+gain))
            canvas.create_text(18, y+2, anchor='w', text=self.page.label(name), fill=TEXT, font=(FONT_FAMILY, 9, 'bold'))
            canvas.create_text(width-164, y+2, anchor='e', text=f'(+{changes.number(gain)})', fill=GREEN, font=(FONT_FAMILY, 9, 'bold'))
            step_bar(canvas, name, max(0, before), after, width-130, width-50, y, role=self.page.role)
            y += 26
