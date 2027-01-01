"""Page "Transfers" (01.01.2027, after a sketch of the user): a club on each side with its players, between them what each club offers.

Double-click puts a player into the offer of his club and takes him out again, the button between the offers trades both of them at once.
Below the club its players can be filtered as in the game, and there are its talents without a contract and its draft picks (user wish).
Franchise and Be a Pro; what a trade writes is described in nhl27_rosters and nhl27_draft, and there what is game-confirmed.

An offer is a list of numbers: a player is his place in the save, a draft pick its draft_key, which is negative.
"""
import tkinter as tk
from tkinter import messagebox, ttk

import nhl27_draft as draft_mod
import nhl27_i18n as i18n
from nhl27_cells import no_wheel
from nhl27_fields import NATION_CODES, POSITIONS
from nhl27_rosters import rights_only, system, tradeable
from nhl27_team_records import club_records, crest_info, organisation
from nhl27_theme import ACCENT, MUTED, TEXT, fit_text

LEAGUES = 'NHL', 'AHL'
RIGHTS, PICKS = 'Nicht verpflichtet (Spielerrechte)', 'Draft-Picks'
# The groups of the game; the positions of the players shown, None for the two that are no positions.
CATEGORIES = {'Alle Spieler': (0, 1, 2, 3, 4, 5), 'Stürmer': (0, 1, 2), 'Center': (0,), 'Linksaußen': (1,), 'Rechtsaußen': (2,),
              'Verteidiger': (3, 4), 'Torhüter': (5,), RIGHTS: None, PICKS: None}


def abbreviation(doc, club):
    return doc.team_values(club)['abbreviation'] if club in doc.team_records else club_records(doc)[club].abbreviation


def kind(doc, item):
    """What a trade of this item changes: 'pick', 'player' (team and roster), 'rights' (only the owner), or None."""
    if item < 0:
        return 'pick'
    if (item, 'roster_team') not in doc.pending and rights_only(doc, item):
        return 'rights'
    return 'player' if tradeable(doc, item) else None


def title(doc, item, short=False):
    """Name of an item in messages, or short enough for the narrow list of an offer."""
    if item >= 0:
        return doc.player(item).full_name
    pick = doc.draft.picks[draft_mod.parse_draft_key(item)]
    return f'{draft_mod.season(pick.year)} · {"R" if short else i18n.tr("Runde")+" "}{pick.round} · {abbreviation(doc, pick.orig)}'


class Side:
    """One club: its name, its players, and the ones it offers."""
    def __init__(self, page, column):
        self.page, self.club, self.offer, self.order = page, None, [], ('overall', True)
        frame = ttk.Frame(page.frame)
        frame.grid(row=0, column=column, sticky='nsew')
        head = ttk.Frame(frame, height=74)
        head.pack(fill='x', pady=(0, 8))
        head.pack_propagate(False)          # the same height with and without a crest
        self.crest, self.picture = ttk.Label(head, width=9, anchor='center'), None
        self.crest.pack(side='left', padx=(0, 10))
        self.name = tk.StringVar()
        boxes = ttk.Frame(head)
        boxes.pack(side='left', fill='x', expand=True)
        self.choice = ttk.Combobox(boxes, textvariable=self.name, state='readonly', height=20, width=24, font=('Bahnschrift', 13, 'bold'))
        self.choice.pack(fill='x')
        no_wheel(self.choice)
        self.category = next(iter(CATEGORIES))
        self.filter = ttk.Combobox(boxes, state='readonly', height=len(CATEGORIES), width=24, values=list(CATEGORIES))
        self.filter.current(0)
        self.filter.pack(fill='x', pady=(6, 0))
        no_wheel(self.filter)
        self.filter.bind('<<ComboboxSelected>>', lambda _event: self.show(list(CATEGORIES)[self.filter.current()]))
        self.choice.bind('<<ComboboxSelected>>', lambda _event: page.choose(self, page.clubs[self.choice.current()]))
        self.table = self.list(frame, [('name', 'Spieler', 122), ('nation', 'Nat.', 46), ('overall', 'GES', 42), ('position', 'Pos.', 42),
                                       ('league', 'Liga', 66)], 20)
        self.table.master.pack(fill='both', expand=True)
        for key in self.table['columns']:
            self.table.heading(key, command=lambda key=key: self.sort(key))
        self.picks = self.list(frame, [('year', 'Jahr', 60), ('round', 'Runde', 60), ('name', 'Ursprünglicher Besitzer', 190)], 20)
        for tree in (self.table, self.picks):
            tree.tag_configure('offered', foreground=ACCENT)
            tree.tag_configure('fixed', foreground=MUTED)
        box = ttk.Frame(page.middle)
        box.grid(row=1, column=column, sticky='nsew')
        self.title = tk.StringVar()
        ttk.Label(box, textvariable=self.title, font=('Bahnschrift', 11, 'bold')).pack(anchor='w', pady=(0, 4))
        self.offered = self.list(box, [('name', 'Angebot', 104), ('overall', 'GES', 42), ('position', 'Pos.', 42)], 8)
        self.offered.master.pack(fill='x')
        self.total = tk.StringVar()
        ttk.Label(box, textvariable=self.total, foreground=MUTED).pack(anchor='w', pady=(4, 0))
        for tree in (self.table, self.picks, self.offered):
            for event in ('<Double-1>', '<Return>'):
                tree.bind(event, lambda event, tree=tree: self.clicked(event, tree))

    @staticmethod
    def list(parent, columns, height):
        frame = ttk.Frame(parent)
        tree = ttk.Treeview(frame, columns=[column[0] for column in columns], show='headings', selectmode='browse', height=height)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=36, stretch=key == 'name')
        bar = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        bar.pack(side='right', fill='y')
        tree.pack(fill='both', expand=True)
        tree.configure(yscrollcommand=bar.set)
        return tree

    def clicked(self, event, tree):
        row = tree.identify_row(event.y) if event.type == tk.EventType.ButtonPress else tree.focus()
        if row and not self.page.app.busy:
            self.page.toggle(self, int(row))

    def sort(self, key):
        self.order = key, not self.order[1] if self.order[0] == key else key == 'overall'
        self.draw()

    def show(self, category):
        """Another group of the club; what is already in the offer stays there."""
        self.category = category
        self.filter.current(list(CATEGORIES).index(category))
        old, new = (self.table, self.picks) if category == PICKS else (self.picks, self.table)
        old.master.pack_forget()
        new.master.pack(fill='both', expand=True)
        self.table.heading('league', text='Vertrag' if category == RIGHTS else 'Liga')
        self.table.yview_moveto(0)
        if self.club is not None:
            self.draw()

    def draw_picks(self):
        """Returns the keys of the picks the club holds."""
        doc, top, chosen = self.page.app.document, self.picks.yview()[0], self.picks.selection()
        own = [pick for pick in doc.draft.picks.values() if pick.player < 0 and doc.pick_owner(pick.row) == self.club] if doc.draft else []
        self.picks.delete(*self.picks.get_children())
        for pick in sorted(own, key=lambda pick: (pick.year, pick.round, pick.orig != self.club, doc.team_name(pick.orig).casefold())):
            key = draft_mod.draft_key(pick.row)
            self.picks.insert('', 'end', iid=str(key), values=(draft_mod.season(pick.year), pick.round, doc.team_name(pick.orig)),
                              tags=('offered',) if key in self.offer else ())
        self.picks.selection_set([row for row in chosen if self.picks.exists(row)])
        self.picks.yview_moveto(top)
        return {draft_mod.draft_key(pick.row) for pick in own}

    def draw(self):
        doc, app = self.page.app.document, self.page.app
        self.name.set(doc.team_name(self.club))
        self.show_crest()
        groups, everyone, shown = organisation(doc, self.club)[2], {}, set()
        positions = CATEGORIES[self.category] or ()
        picks = self.draw_picks()
        for league, key in zip((*LEAGUES, ''), ('pro', 'farm', 'rights')):
            for offset in groups[key]:
                values = doc.values(offset)
                everyone[offset] = (doc.player(offset).full_name, NATION_CODES.get(values['nationality'], '?'), values['active_overall'],
                                    POSITIONS.get(values['position'], '?'), league or i18n.tr('Nein' if doc.contract_status(offset) else 'Ja'))
                if values['position'] in positions if league else self.category == RIGHTS:
                    shown.add(offset)
        self.offer = [item for item in self.offer if item in everyone or item in picks]
        place, down = self.table['columns'].index(self.order[0]), self.order[1]
        rows = sorted(shown, key=lambda offset: everyone[offset][0].casefold())
        rows.sort(key=lambda offset: value.casefold() if isinstance(value := everyone[offset][place], str) else value, reverse=down)
        top, chosen = self.table.yview()[0], self.table.selection()
        self.table.delete(*self.table.get_children())
        self.offered.delete(*self.offered.get_children())
        for offset in rows:
            self.table.insert('', 'end', iid=str(offset), values=everyone[offset],
                              tags=('offered',) if offset in self.offer else () if kind(doc, offset) else ('fixed',))
        for item in self.offer:
            self.offered.insert('', 'end', iid=str(item), values=(title(doc, item, True), *(everyone[item][2:4] if item >= 0 else ())))
        self.table.selection_set([row for row in chosen if self.table.exists(row)])
        self.table.yview_moveto(top)
        self.title.set(f'{doc.team_name(self.club)} gibt ab')
        pay = f"{sum(doc.values(item)['salary'] for item in self.offer if item >= 0 and doc.contract_status(item) == 0):,}".replace(',', '.')
        self.total.set(f'Gehälter zusammen: {pay} $')

    def show_crest(self):
        from PIL import Image, ImageTk
        doc, record = self.page.app.document, club_records(self.page.app.document)[self.club]
        values = doc.team_values(self.club) if not doc.be_a_pro else dict(crest_art=record.art, crest_render=record.render_art, logo=record.logo)
        source, _ = crest_info(values['crest_art'], values['crest_render'], values['logo'], self.page.app.images)
        image, self.picture = self.page.app.images.open(*source) if source else None, None
        if image is not None:
            image.thumbnail((64, 64), Image.Resampling.LANCZOS)
            self.picture = ImageTk.PhotoImage(image, master=self.crest)
        self.crest.configure(image=self.picture or '', text='', width=0 if self.picture else 9)


class TransferPage:
    HINT = ('Doppelklick legt einen Spieler oder Draft-Pick ins Angebot, Doppelklick im Angebot nimmt ihn wieder heraus. „Transfer ausführen“ tauscht '
            'beide Angebote; eine Seite darf leer bleiben. Spieler aus dem Farmteam kommen ins Farmteam des anderen Vereins, nicht verpflichtete '
            'Spieler bleiben bei ihrem jetzigen Team. Graue Spieler sind nicht transferierbar. Zurücksetzen: oben auf „Geändert“. Transfers '
            'sind im Spiel geprüft, bei Be a Pro nur der Tausch von Spielern.')

    def __init__(self, app, parent):
        self.app, self.clubs = app, []
        self.frame = ttk.Frame(parent, padding=(18, 4, 18, 8))
        self.middle = ttk.Frame(self.frame)
        self.middle.grid(row=0, column=1, sticky='nsew', padx=14)
        for column, weight in ((0, 3), (1, 2), (2, 3)):
            self.frame.columnconfigure(column, weight=weight)
        self.frame.rowconfigure(0, weight=1)
        for row in (0, 2):
            self.middle.rowconfigure(row, weight=1)
        for column in (0, 2):
            self.middle.columnconfigure(column, weight=1, uniform='offer')
        self.sides = Side(self, 0), Side(self, 2)
        arrows = ttk.Frame(self.middle)
        arrows.grid(row=1, column=1, padx=10)
        for arrow in '→←':
            ttk.Label(arrows, text=arrow, font=('Segoe UI', 24), foreground=TEXT).pack()
        self.button = ttk.Button(self.middle, text='Transfer ausführen', style='Accent.TButton', command=self.trade)
        self.button.grid(row=2, column=0, columnspan=3, sticky='n', pady=(16, 0))
        hint = fit_text(ttk.Label(self.frame, text=self.HINT, foreground=MUTED, wraplength=1100, justify='left'), 1100)
        hint.grid(row=1, column=0, columnspan=3, sticky='ew', pady=(8, 0))

    def available(self):
        return self.app.team_page.available()

    def load(self):
        """A new save is open: the own club against the first other one."""
        self.clubs = []
        for side in self.sides:
            side.club, side.offer = None, []
            side.show(next(iter(CATEGORIES)))
        if not self.available():
            return
        doc = self.app.document
        for club in club_records(doc).values():
            try:
                if club.league == 0 and system(doc, club.id):
                    self.clubs.append(club.id)
            except ValueError:          # All-Star teams
                pass
        self.clubs.sort(key=lambda club: doc.team_name(club).casefold())
        if len(self.clubs) < 2:
            return
        own = (doc.career.clubs[1] if doc.career else None) if doc.be_a_pro else next((c for c in self.clubs if club_records(doc)[c].custom), None)
        self.sides[0].club = own if own in self.clubs else self.clubs[0]
        self.sides[1].club = next(club for club in self.clubs if club != self.sides[0].club)

    def refresh(self):
        if not self.available() or self.sides[0].club is None:
            return
        for side in self.sides:
            side.choice.configure(values=[self.app.document.team_name(club) for club in self.clubs])
            side.draw()
        self.set_busy(self.app.busy)

    def other(self, side):
        return self.sides[side is self.sides[0]]

    def choose(self, side, club):
        """Another club; the one of the other side changes places with it."""
        other = self.other(side)
        if club == other.club:
            other.club, other.offer = side.club, side.offer
            side.offer = []
        elif club != side.club:
            side.offer = []
        side.club = club
        self.refresh()

    def toggle(self, side, offset):
        if offset in side.offer:
            side.offer.remove(offset)
        elif kind(self.app.document, offset):
            side.offer.append(offset)
        else:
            self.app.status.set(f'{self.app.document.player(offset).full_name} kann nicht transferiert werden.')
            return
        self.refresh()

    def offer(self, offset):
        """A player from another page: his club on the left, and he is in its offer."""
        club = self.app.document.team_ids(offset)[1]
        if club not in self.clubs:
            return
        self.choose(self.sides[0], club)
        self.sides[0].show(RIGHTS if kind(self.app.document, offset) == 'rights' else next(iter(CATEGORIES)))
        if offset not in self.sides[0].offer:
            self.toggle(self.sides[0], offset)
        self.sides[0].table.selection_set(str(offset))
        self.sides[0].table.see(str(offset))

    def show_pick(self, key):
        """A traded pick from the page "Geändert": at the club that holds it now."""
        club = self.app.document.pick_owner(draft_mod.parse_draft_key(key))
        side = next((side for side in self.sides if side.club == club), self.sides[0])
        self.choose(side, club)
        side.show(PICKS)
        side.picks.selection_set(str(key))
        side.picks.see(str(key))

    def trade(self):
        doc, moves, rights, picks = self.app.document, {}, {}, {}
        if self.app.busy or not self.available():
            return False
        for side in self.sides:
            club = self.other(side).club
            target = system(doc, club)
            for item in side.offer:
                what = kind(doc, item)
                if what == 'pick':
                    picks[draft_mod.parse_draft_key(item)] = club
                elif what == 'rights':
                    rights[item] = club
                else:
                    team, owner = doc.team_ids(item)
                    moves[item] = target[team != owner]
        if not (moves or rights or picks):
            return False
        try:
            doc.stage_trade(moves, rights, picks)
        except ValueError as error:
            messagebox.showerror('Transfer', str(error), parent=self.app.root)
            return False
        for side in self.sides:
            side.offer = []
        self.refresh()
        self.app.refresh_review()
        for offset in (*moves, *rights):
            self.app.refresh_row(offset)
        places = {**moves, **rights, **{draft_mod.draft_key(row): club for row, club in picks.items()}}
        names = ', '.join(f'{title(doc, item)} → {doc.team_name(team)}' for item, team in places.items())
        self.app.status.set(f'Transfer: {names}.')
        return True

    def set_busy(self, busy):
        ready = not busy and self.available() and any(side.offer for side in self.sides)
        self.button.configure(state='normal' if ready else 'disabled')
        for side in self.sides:
            for box in (side.choice, side.filter):
                box.configure(state='readonly' if not busy and side.club is not None else 'disabled')
