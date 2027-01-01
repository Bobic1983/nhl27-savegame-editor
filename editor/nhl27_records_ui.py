"""League tab "Rekorde" (30.12.2026, user request): records of the league and of every club, list on top, card of the chosen entry below.

Every input counts at once. Wrong career records, which the game writes itself, are marked and can be replaced together (nhl27_records).
"""
import re
import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

import nhl27_records as R
import nhl27_stats as T
from nhl27_cells import no_wheel
from nhl27_commentary import sort_name
from nhl27_i18n import PlainVar
from nhl27_theme import FONT_FAMILY, MUTED, fit_text

WHOLE_LEAGUE = 'NHL (ganze Liga)'
ALL_KINDS = 'Alle'
KINDS = (ALL_KINDS, R.CAREER, R.SEASON, R.ROOKIE, R.GAME)
COLUMNS = (('record', 'Rekord', 250), ('rank', 'Platz', 55), ('holder', 'Halter', 200), ('value', 'Wert', 70), ('date', 'Datum', 95),
           ('club', 'Aktiv bei', 190), ('note', 'Hinweis', 260))
WARNING = '#ffb067'
OFFERS = 60             # players in the open list
NOTE = ('Eintrag wählen und unten ändern, jede Eingabe gilt sofort. Das Spiel trägt bei den Karriere-Rekorden der Liga manchmal die Werte '
        'eines anderen Spielers ein. Solche Einträge sind orange. Ohne den Rekord-Patch des PC-Ports kann das nach weiteren Partien '
        'wieder passieren. Im Spiel bestätigt sind Änderungen an den Karriere-Rekorden der Liga, alle anderen noch nicht.')


def parse_day(text):
    """Day of '', '1986' or '09.04.2027'."""
    text = text.strip()
    if not text:
        return 0
    try:
        if re.fullmatch(r'\d{4}', text):
            when = date(int(text), 1, 1)
        else:
            day, month, year = map(int, re.fullmatch(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', text).groups())
            when = date(year, month, day)
    except (AttributeError, ValueError):
        raise ValueError('Datum als TT.MM.JJJJ oder nur als Jahr eingeben, leer = kein Datum.') from None
    number = T.date_to_day(when)
    if not 0 < number <= 0xFFFF:
        raise ValueError('Dieses Datum lässt sich nicht speichern.')
    return number


class RecordsPage:
    def __init__(self, app, parent):
        self.app = app
        self.stale = True           # the list is only drawn when the tab is looked at
        self.rows = {}              # table row -> (place, rank)
        self.chosen = None          # (place, rank) on the card
        self.shown = {}             # texts of the card as last drawn
        self.team_ids = {}
        self.frame = ttk.Frame(parent, padding=(0, 6, 0, 0))
        self.build_top()
        self.build_card()           # before the table, so that a low window takes the space from the table
        self.build_table()
        self.frame.bind('<Map>', lambda event: self.refresh() if event.widget is self.frame and self.stale else None)

    # ------------------------------------------------------------------ building
    def build_top(self):
        ttk.Label(self.frame, text='Liga · Rekorde', font=(FONT_FAMILY, 18, 'bold')).pack(anchor='w')
        fit_text(ttk.Label(self.frame, text=NOTE, foreground=MUTED, wraplength=980), 1400).pack(fill='x', pady=(4, 6))
        bar = ttk.Frame(self.frame)
        bar.pack(fill='x', pady=(0, 6))
        self.owner, self.kind = tk.StringVar(value=WHOLE_LEAGUE), tk.StringVar(value=ALL_KINDS)
        self.boxes = []
        for title, variable, values, width in (('Rekorde von', self.owner, (WHOLE_LEAGUE,), 28), ('Art', self.kind, KINDS, 16)):
            ttk.Label(bar, text=title).pack(side='left')
            box = ttk.Combobox(bar, textvariable=variable, values=values, state='readonly', width=width, height=20)
            box.pack(side='left', padx=(6, 16))
            box.bind('<<ComboboxSelected>>', lambda _event: self.other_list())
            no_wheel(box)
            self.boxes.append(box)
        self.clean_button = ttk.Button(bar, text='Falsche Einträge ersetzen', command=self.clean)
        self.clean_button.pack(side='left')
        self.count = tk.StringVar()
        ttk.Label(bar, textvariable=self.count, foreground=WARNING).pack(side='left', padx=(10, 0))

    def build_table(self):
        holder = ttk.Frame(self.frame)
        holder.pack(fill='both', expand=True)
        self.table = ttk.Treeview(holder, columns=[key for key, *_ in COLUMNS], show='headings', selectmode='browse', height=6)
        for key, title, width in COLUMNS:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=40, anchor='e' if key in ('rank', 'value') else 'w', stretch=key == 'note')
        bar = ttk.Scrollbar(holder, orient='vertical', command=self.table.yview)
        bar.pack(side='right', fill='y')
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(fill='both', expand=True)
        self.table.tag_configure('wrong', foreground=WARNING)
        self.table.bind('<<TreeviewSelect>>', lambda _event: self.select())

    def build_card(self):
        self.card = ttk.LabelFrame(self.frame, text='Eintrag', padding=(10, 4, 10, 8))
        self.card.pack(side='bottom', fill='x', pady=(8, 0))
        self.heading = tk.StringVar()
        ttk.Label(self.card, textvariable=self.heading, font=(FONT_FAMILY, 12, 'bold')).pack(anchor='w', pady=(0, 6))
        line = ttk.Frame(self.card)
        line.pack(fill='x')
        self.texts, self.entries = {}, {}
        for key, title, width in (('holder', 'Halter', 44), ('value', 'Wert', 8), ('date', 'Datum', 12)):
            ttk.Label(line, text=title).pack(side='left')
            variable = self.texts[key] = PlainVar()
            if key == 'holder':
                entry = ttk.Combobox(line, textvariable=variable, width=width, height=20, postcommand=self.offer)
                entry.bind('<<ComboboxSelected>>', lambda _event: self.commit('holder'))
            else:
                entry = ttk.Entry(line, textvariable=variable, width=width)
            entry.pack(side='left', padx=(6, 16))
            no_wheel(entry)
            for event in ('<Return>', '<KP_Enter>'):
                entry.bind(event, lambda _event, key=key: self.commit(key))
            entry.bind('<FocusOut>', lambda _event, key=key: self.left(key))
            entry.bind('<Escape>', lambda _event: self.draw_card())
            self.entries[key] = entry
        self.buttons = {}
        for key, title, command in (('remove', 'Eintrag entfernen', self.remove), ('reset', 'Zurücksetzen', self.reset)):
            button = self.buttons[key] = ttk.Button(line, text=title, command=command)
            button.pack(side='left', padx=(0, 6))
        self.note = tk.StringVar()
        self.note_label = fit_text(ttk.Label(self.card, textvariable=self.note, foreground=MUTED, wraplength=980), 1400)
        self.note_label.pack(fill='x', pady=(8, 0))

    # ------------------------------------------------------------------ list
    @property
    def doc(self):
        return self.app.document if getattr(self.app, 'is_nhl27', False) else None

    @property
    def lists(self):
        return R.lists(self.doc) if self.doc is not None else None

    def load(self):
        """Another save was opened."""
        self.chosen = None
        self.owner.set(WHOLE_LEAGUE)
        self.kind.set(ALL_KINDS)
        self.refresh()

    def refresh(self):
        """Draw everything again, or later when nobody is looking."""
        self.stale = not self.frame.winfo_ismapped()
        if self.stale:
            return
        doc, lists = self.doc, self.lists
        self.team_ids = {doc.team_name(team): team for team in lists.teams} if lists else {}
        self.boxes[0].configure(values=(WHOLE_LEAGUE, *sorted(self.team_ids, key=str.casefold)))
        self.fill()

    def places(self):
        """Places of the chosen list and kind, in the order of the categories."""
        if self.lists is None:
            return []
        team = self.team_ids.get(self.owner.get())
        kind = R.LEAGUE if team is None else R.CLUB
        wanted = self.kind.get()
        return [R.Place(kind, number, -1 if team is None else team) for number, (group, _) in enumerate(R.CATEGORIES[kind])
                if wanted in (ALL_KINDS, group)]

    def hint(self, place, row):
        """(note, whether the entry is wrong)."""
        doc, notes = self.doc, []
        most = R.wrong(doc, place, row)
        if most:
            value, exact = most
            notes.append(f'Falsch: eigener Wert {value}' if exact else 'Falsch: kein Torhüter' if not value else
                         f'Falsch: höchstens {value} möglich')
        elif row.number != R.NOBODY and R.holder(doc, row) is None:
            other = R.player_numbers(doc).get(row.number)
            if other is not None:
                notes.append(f'Nummer gehört jetzt {doc.player(other).full_name}')
        if row not in R.stored(doc, place):
            notes.append('geändert')
        return ' · '.join(notes), bool(most)

    def fill(self):
        table, doc = self.table, self.doc
        table.delete(*table.get_children())
        self.rows = {}
        for place in self.places():
            for rank, row in enumerate(R.current(doc, place)):
                note, wrong = self.hint(place, row)
                offset = R.holder(doc, row)
                club = doc.registered_team(offset) if offset is not None else None
                iid = f'{place.list}.{place.category}.{place.team}.{rank}'
                table.insert('', 'end', iid=iid, tags=('wrong',) if wrong else (), values=(
                    R.title(place) if rank == 0 else '', rank+1 if place.list == R.LEAGUE else '', R.name(row) or '—',
                    row.value or '', R.day_text(place, row.day) if row.value else '',
                    doc.team_name(club) if club is not None and club >= 0 else '', note))
                self.rows[iid] = place, rank
        wrong = len(R.wrong_entries(doc)) if self.lists else 0
        self.count.set('' if not wrong else '1 falscher Eintrag' if wrong == 1 else f'{wrong} falsche Einträge')
        if self.chosen not in self.rows.values():
            self.chosen = next(iter(self.rows.values()), None)
        self.mark()
        self.draw_card()

    def mark(self):
        whole = [iid for iid, (place, _) in self.rows.items() if self.chosen and place == self.chosen[0]]
        for iid in whole:
            if self.rows[iid] == self.chosen and self.table.selection() != (iid,):
                self.table.selection_set(iid)
                for row in (whole[-1], whole[0], iid):       # all places of the category, if there is room
                    self.table.see(row)

    def other_list(self):
        self.chosen = None
        self.fill()

    def select(self):
        picked = self.rows.get((self.table.selection() or ('',))[0])
        if picked is None or picked == self.chosen:
            return
        ready = self.stage_inputs()
        if ready:
            self.chosen = picked
        self.mark()
        if ready:               # otherwise the text and its note stay on the card
            self.draw_card()

    def show_entry(self, place):
        """Jump to a record from the page "Geändert"."""
        self.refresh()
        self.owner.set(WHOLE_LEAGUE if place.list == R.LEAGUE else self.doc.team_name(place.team))
        self.kind.set(ALL_KINDS)
        changed = [rank for rank, row in enumerate(R.current(self.doc, place)) if row not in R.stored(self.doc, place)]
        self.chosen = place, changed[0] if changed else 0
        self.fill()

    # ------------------------------------------------------------------ card
    def row(self):
        place, rank = self.chosen
        return R.current(self.doc, place)[rank]

    def draw_card(self, message=''):
        self.show_note(message, bool(message))
        if self.chosen is None or self.lists is None:
            self.heading.set('In diesem Save wurden die Rekordlisten nicht eindeutig gefunden.' if self.doc is not None else '')
            self.shown = dict.fromkeys(self.texts, '')
        else:
            place, rank = self.chosen
            row = self.row()
            owner = 'NHL' if place.list == R.LEAGUE else self.doc.team_name(place.team)
            self.heading.set(f'{R.title(place)} · {owner}'+(f' · Platz {rank+1}' if place.list == R.LEAGUE else ''))
            self.shown = {'holder': R.name(row), 'value': str(row.value or ''), 'date': R.day_text(place, row.day) if row.value else ''}
            if not message:
                self.show_note(*self.about(place, row))
        for key, text in self.shown.items():
            self.texts[key].set(text)
        self.set_busy(self.app.busy)

    def about(self, place, row):
        """What the card says about the entry, and whether it is a warning."""
        note, wrong = self.hint(place, row)
        if wrong:
            return note+'.', True
        offset = R.holder(self.doc, row)
        if offset is None:
            text = 'Kein Eintrag.' if row.value == 0 else 'Kein Spieler dieses Spielstands.' if row.number == R.NOBODY else note+'.'
            return text, False
        most = R.limit(self.doc, place, row)
        return (f'Eigener Karrierewert: {most[0]}.' if most and most[1] else 'Spieler dieses Spielstands.'), False

    def show_note(self, text, warning=False):
        self.note.set(text)
        self.note_label.configure(foreground=WARNING if warning else MUTED)

    def offer(self):
        """Players for the open list: whose name contains the typed words, else those of the club."""
        doc = self.doc
        if doc is None or self.chosen is None:
            return
        typed = sort_name(self.texts['holder'].get())
        if typed == sort_name(self.shown['holder']):
            team = self.chosen[0].team if self.chosen[0].list == R.CLUB else doc.user_team
            players = [o for o in doc.players if doc.registered_team(o) == team] if team is not None else []
        else:
            words = typed.split()
            players = [o for o in doc.players if words and all(word in sort_name(doc.player(o).full_name) for word in words)]
        players = [o for o in players if R.number_of(doc, o) is not None]
        players.sort(key=lambda o: (sort_name(doc.player(o).last_name), sort_name(doc.player(o).first_name)))
        self.entries['holder'].configure(values=[
            f'{doc.player(o).full_name} · {doc.team_name(doc.registered_team(o))} [{R.number_of(doc, o)}]'
            if doc.registered_team(o) is not None else f'{doc.player(o).full_name} [{R.number_of(doc, o)}]' for o in players[:OFFERS]])

    def read_holder(self, text):
        """Fields of the person typed or picked; a name nobody in the save has is somebody of the past."""
        doc, text = self.doc, ' '.join(text.split())
        picked = re.search(r' \[(\d+)\]$', text)
        if picked:
            offsets = [R.player_numbers(doc)[int(picked.group(1))]] if int(picked.group(1)) in R.player_numbers(doc) else []
            if not offsets:
                raise ValueError('Diesen Spieler gibt es im Spielstand nicht.')
        else:
            offsets = [o for o in doc.players if doc.player(o).full_name.casefold() == text.casefold() and R.number_of(doc, o) is not None]
        if len(offsets) > 1:
            raise ValueError('Diesen Namen gibt es mehrfach. Bitte den Spieler aus der Liste wählen.')
        if offsets:
            return dict(zip(('first', 'last', 'number'), R.person(doc, offsets[0])))
        first, _, last = text.partition(' ')
        return dict(first=first if last else '', last=last or first, number=R.NOBODY)

    def read(self, key):
        text = self.texts[key].get().strip()
        if key == 'holder':
            return self.read_holder(text)
        if key == 'date':
            return dict(day=parse_day(text))
        if not re.fullmatch(r'\d{1,6}', text):
            raise ValueError(f'Der Wert muss zwischen 1 und {R.HIGHEST} liegen.')
        return dict(value=int(text))

    def left(self, key):
        """The field lost the focus; the open list of the players belongs to it."""
        focus = str(self.frame.tk.call('focus'))
        if not focus.startswith(str(self.entries[key])):
            self.commit(key)

    def commit(self, key):
        """Take over one field. False (with a note) when it does not fit; the text then stays to be corrected."""
        if self.chosen is None or self.lists is None or self.app.busy or self.texts[key].get() == self.shown.get(key):
            return True
        return self.take([key])

    def take(self, keys):
        before = place, rank = self.chosen
        clicked = self.rows.get((self.table.selection() or ('',))[0])      # a click on another entry ended the input
        try:
            values = {name: value for key in keys for name, value in self.read(key).items()}
            row = self.row()
            if row.value == 0:                  # an empty record needs holder and value before it counts
                values = self.first_entry(values)
                if values is None:
                    return True
            rank = R.edit(self.doc, place, rank, **values)
        except ValueError as error:
            self.show_note(str(error), True)
            return False
        self.chosen = (place, rank) if clicked in (None, before) else clicked
        self.done('Rekord geändert. Mit „Speichern …“ exportieren.')
        return True

    def first_entry(self, values):
        """All fields of a record nobody holds yet; None (with a note) while holder or value is missing."""
        texts = {key: variable.get().strip() for key, variable in self.texts.items()}
        if not texts['holder'] or not texts['value']:
            self.show_note('Für einen neuen Rekord braucht es Halter und Wert.')
            return None
        game_day = T.date_to_day(self.doc.game_date) if self.doc.game_date else 0
        return {**self.read('holder'), **self.read('value'), 'day': parse_day(texts['date']) if texts['date'] else game_day}

    def stage_inputs(self):
        """Before another section is opened or the save is written; False when an input does not fit."""
        if self.chosen is None or self.lists is None or self.app.busy or self.stale:
            return True
        keys = [key for key, variable in self.texts.items() if variable.get() != self.shown.get(key)]
        return self.take(keys) if keys else True

    # ------------------------------------------------------------------ actions
    def done(self, message):
        self.fill()
        self.app.refresh_review()
        self.app.status.set(message)

    def act(self, action, message):
        if self.doc is None or self.lists is None or self.app.busy:
            return False
        try:
            action()
        except ValueError as error:
            messagebox.showerror('Rekorde', str(error), parent=self.app.root)
            return False
        self.done(message)
        return True

    def remove(self):
        if self.chosen is None or self.row().value == 0:
            return False
        name = R.name(self.row())
        return self.act(lambda: R.remove(self.doc, *self.chosen), f'Rekord entfernt: {name}.')

    def reset(self):
        return self.chosen is not None and self.act(lambda: R.reset(self.doc, self.chosen[0]), 'Rekord zurückgesetzt.')

    def clean(self):
        count = len(R.wrong_entries(self.doc)) if self.lists else 0
        return bool(count) and self.act(lambda: R.clean(self.doc), 'Falscher Eintrag ersetzt.' if count == 1 else
                                        f'{count} falsche Einträge ersetzt.')

    def set_busy(self, busy):
        ready = not busy and self.lists is not None
        for box in self.boxes:
            box.configure(state='readonly' if ready else 'disabled')
        chosen = ready and self.chosen is not None
        for entry in self.entries.values():
            entry.configure(state='normal' if chosen else 'disabled')
        self.buttons['remove'].configure(state='normal' if chosen and self.row().value else 'disabled')
        self.buttons['reset'].configure(state='normal' if chosen and R.pending_key(self.chosen[0]) in self.doc.pending else 'disabled')
        self.clean_button.configure(state='normal' if ready and self.count.get() else 'disabled')
