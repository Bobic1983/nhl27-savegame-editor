"""League section: rules, league-wide salary limit (with a preview before anything changes), rookies, draft, injuries, records."""
import tkinter as tk
from tkinter import ttk, messagebox

from nhl27_rookie_ui import RookiePage
from nhl27_portraits_ui import PortraitPage
from nhl27_stats_ui import LeagueInjuryPage
from nhl27_draft_ui import DraftPage
from nhl27_records_ui import RecordsPage
from nhl27_rules_ui import RulesPage
from nhl27_payroll import (salary_cap, preview_payroll, stored_totals, scope_teams,
                           LEAGUE_MINIMUM, MAX_SALARY, SALARY_STEP)

# A percent reduction was removed (user, 07.11.2026): league-wide -15 % and also -10 % only above 8 M
# (probe R2, 93 salaries, no expansion) loaded, but the league died and the game crashed on 15 Sept.
# The limit mode is game-confirmed (15 M and 11 M). Backend nhl27_payroll.salary_reduction stays for analysis.


def money(value):
    return f'{value:,}'.replace(',', '.')


class LeaguePage:
    HINT = 'Maximalgehalt und Bereich wählen, dann „Vorschau anzeigen“.'

    def __init__(self, app, parent):
        self.app = app
        self.preview = None      # (parameters, changes)
        self.staged = set()      # player offsets changed by this page
        self.frame = ttk.Frame(parent, padding=(18, 0, 18, 8))
        # Order of the tabs as the user wants it (26.12.2026). Same look as the player and team tabs; no focus ring on the tab labels.
        self.tabs = ttk.Notebook(self.frame, style='Editor.TNotebook', takefocus=False)
        self.tabs.pack(fill='both', expand=True)
        self.rules_page = RulesPage(app, self.tabs)
        self.tabs.add(self.rules_page.frame, text='Gehaltsregeln')
        body = ttk.Frame(self.tabs, padding=(0, 6, 0, 0))
        self.tabs.add(body, text='Spielergehälter')
        self.rookie_page = RookiePage(app, self.tabs)
        self.tabs.add(self.rookie_page.frame, text='Rookies')
        self.portrait_page = PortraitPage(app, self.tabs)
        self.tabs.add(self.portrait_page.frame, text='Porträts')
        self.draft_page = DraftPage(app, self.tabs)
        self.tabs.add(self.draft_page.frame, text='Draft-Reihenfolge')
        self.injury_page = LeagueInjuryPage(app, self.tabs)
        self.tabs.add(self.injury_page.frame, text='Verletzungen')
        self.records_page = RecordsPage(app, self.tabs)
        self.tabs.add(self.records_page.frame, text='Rekorde')
        ttk.Label(body, text='Liga · Spielergehälter', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        options = ttk.Frame(body)
        options.pack(fill='x', pady=(6, 8))
        ttk.Label(options, text='Maximalgehalt begrenzen: höhere Gehälter werden auf diesen Wert gesetzt.').grid(
            row=0, column=0, columnspan=3, sticky='w')
        cap = ttk.Frame(options)
        cap.grid(row=1, column=0, columnspan=3, sticky='w', pady=(4, 10))
        ttk.Label(cap, text='Maximalgehalt', font=('Bahnschrift', 10, 'bold')).pack(side='left')
        self.cap_text = tk.StringVar(value='15')
        self.cap_text.trace_add('write', lambda *_: self.invalidate())
        self.cap_entry = ttk.Entry(cap, textvariable=self.cap_text, width=8, justify='right')
        self.cap_entry.pack(side='left', padx=(10, 4))
        ttk.Label(cap, text='Mio. $  (z. B. 15 oder 12,5)').pack(side='left')
        ttk.Label(options, text='Anwendungsbereich', font=('Bahnschrift', 10, 'bold')).grid(row=2, column=0, sticky='w')
        self.scope = tk.StringVar(value='all')
        self.scope_buttons = {}
        for row, (key, title) in enumerate([('all', 'Alle NHL-Teams'), ('cpu', 'Nur CPU-Teams'),
                                            ('custom', 'Nur erstelltes Team')], 3):
            button = ttk.Radiobutton(options, text=title, value=key, variable=self.scope, command=self.invalidate)
            button.grid(row=row, column=0, columnspan=3, sticky='w', pady=1)
            self.scope_buttons[key] = button
        # One NHL organisation (user, 03.12.2026: "Gehälter pro Team senken").
        single = ttk.Frame(options)
        single.grid(row=6, column=0, columnspan=3, sticky='w', pady=1)
        button = ttk.Radiobutton(single, text='Einzelnes Team:', value='team', variable=self.scope,
                                 command=self.invalidate)
        button.pack(side='left')
        self.scope_buttons['team'] = button
        self.team_ids = {}
        self.team_choice = tk.StringVar()
        self.team_box = ttk.Combobox(single, textvariable=self.team_choice, state='readonly', width=28)
        self.team_box.pack(side='left', padx=(6, 0))
        self.team_box.bind('<<ComboboxSelected>>', lambda _: (self.scope.set('team'), self.invalidate()))
        actions = ttk.Frame(body)
        actions.pack(fill='x', pady=(0, 6))
        self.preview_button = ttk.Button(actions, text='Vorschau anzeigen', command=self.show_preview)
        self.preview_button.pack(side='left')
        self.apply_button = ttk.Button(actions, text='Gehälter ändern', command=self.apply, state='disabled')
        self.apply_button.pack(side='left', padx=6)
        self.discard_button = ttk.Button(actions, text='Gehaltsänderungen verwerfen', command=self.discard)
        self.discard_button.pack(side='left')
        self.summary = tk.StringVar(value=self.HINT)
        ttk.Label(body, textvariable=self.summary, wraplength=980).pack(anchor='w', pady=(0, 6))
        table = ttk.Frame(body)
        table.pack(fill='both', expand=True)
        self.table = ttk.Treeview(table, columns=('before', 'after', 'diff', 'note'), show='tree headings')
        self.table.heading('#0', text='Team / Spieler')
        self.table.column('#0', width=300, minwidth=160, stretch=True)
        for key, title, width in [('before', 'Bisher', 130), ('after', 'Neu', 130),
                                  ('diff', 'Differenz', 120), ('note', 'Hinweis', 330)]:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=60, anchor='e' if key != 'note' else 'w',
                              stretch=key == 'note')
        bar = ttk.Scrollbar(table, orient='vertical', command=self.table.yview)
        bar.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.configure(yscrollcommand=bar.set)
        ttk.Label(body, wraplength=980, foreground='#9db3c4', text=(
            f'Grundlage sind die Gehälter im geladenen Spielstand; erneutes Anwenden kumuliert nicht. '
            f'Werte in Schritten von {money(SALARY_STEP)} $ (Speicherformat). Es ändern sich nur '
            'Gehälter über dem Wert, alle anderen bleiben. Erfasst werden Spieler mit Vertrag '
            'bei einer NHL-Organisation, auch im Farmteam; Spielerrechte ohne Vertrag nicht. '
            'Die gespeicherten Teamgehaltssummen werden mitgeführt. Ein einzelnes geändertes Gehalt ist '
            'spielbestätigt, ebenso das Maximalgehalt (11 und 15 Mio.).')).pack(anchor='w', pady=(6, 0))

    def available(self):
        return self.app.team_page.available() and not self.app.document.be_a_pro and bool(stored_totals(self.app.document))

    def load(self):
        self.rules_page.load()
        self.rookie_page.load()
        self.portrait_page.reload()
        self.injury_page.load()
        self.draft_page.load()
        self.records_page.load()
        self.preview = None
        self.staged = set()
        self.table.delete(*self.table.get_children())
        self.apply_button.configure(state='disabled')
        doc = self.app.document
        if not self.available():
            return
        custom = sorted(scope_teams(doc, 'custom'))
        title = ('Nur ' + doc.team_name(custom[0])) if len(custom) == 1 else 'Nur erstellte Teams'
        self.scope_buttons['custom'].configure(text=title, state='normal' if custom else 'disabled')
        if not custom and self.scope.get() == 'custom':
            self.scope.set('all')
        self.team_ids = {doc.team_name(t): t for t in scope_teams(doc, 'all')}
        names = sorted(self.team_ids)
        self.team_box.configure(values=names)
        if self.team_choice.get() not in self.team_ids:
            self.team_choice.set(names[0] if names else '')
        self.summary.set(self.HINT)

    def stage_inputs(self):
        """Before another section is opened or the save is written; False (after a message) if an input does not fit."""
        return self.rules_page.stage_inputs() and self.records_page.stage_inputs()

    def reload_values(self):
        """Something was changed or reset on another page: show the current values again."""
        self.rules_page.load()
        self.injury_page.load()
        self.draft_page.load()
        self.records_page.refresh()

    def set_busy(self, busy):
        self.rules_page.set_busy(busy)
        self.rookie_page.set_busy(busy)
        self.portrait_page.set_busy(busy)
        self.draft_page.set_busy(busy)
        self.records_page.set_busy(busy)
        state = 'disabled' if busy else 'normal'
        for widget in (self.preview_button, self.discard_button, self.cap_entry):
            widget.configure(state=state)
        self.team_box.configure(state='disabled' if busy else 'readonly')
        if busy:
            self.apply_button.configure(state='disabled')

    def cap_value(self):
        """Entered limit in dollars (input in millions, comma or point), or None if unreadable."""
        text = self.cap_text.get().strip().replace(' ', '').replace(',', '.')
        try:
            value = round(float(text)*1_000_000)
        except ValueError:
            return None
        return value if text and value > 0 else None

    def scope_value(self):
        """'all', 'cpu', 'custom' or the selected team id."""
        if self.scope.get() == 'team':
            team = self.team_ids.get(self.team_choice.get())
            if team is None:
                raise ValueError('Bitte ein Team auswählen.')
            return team
        return self.scope.get()

    def parameters(self):
        try:
            scope = self.scope_value()
        except ValueError:
            scope = None
        return self.cap_value(), scope

    def invalidate(self):
        if self.preview is not None and self.preview[0] != self.parameters():
            self.apply_button.configure(state='disabled')
            self.summary.set('Einstellungen geändert: bitte Vorschau neu anzeigen.')

    def show_preview(self):
        doc = self.app.document
        if doc is None:
            return
        try:
            value = self.cap_value()
            if value is None or value % SALARY_STEP:
                raise ValueError(f'Maximalgehalt in Mio. $ eingeben, z. B. 15 oder 12,5 (Schritte von '
                                 f'{money(SALARY_STEP)} $, {money(LEAGUE_MINIMUM)} bis {money(MAX_SALARY)} $).')
            changes = salary_cap(doc, value, self.scope_value())
            if not changes:
                raise ValueError(f'Im gewählten Bereich verdient niemand mehr als {money(value)} $. Nichts zu ändern.')
            totals = preview_payroll(doc, changes)
        except ValueError as error:
            self.preview = None
            self.apply_button.configure(state='disabled')
            self.summary.set(str(error))
            messagebox.showerror('Vorschau nicht möglich', str(error), parent=self.app.root)
            return
        self.preview = (self.parameters(), changes)
        self.fill(doc, changes, {c.team: c for c in totals})
        self.apply_button.configure(state='normal' if any(c.after != c.before for c in changes) else 'disabled')

    def fill(self, doc, changes, totals):
        self.table.delete(*self.table.get_children())
        stored = stored_totals(doc)
        by_team = {}
        for change in changes:
            by_team.setdefault(change.team, []).append(change)
        reduced = sum(c.after != c.before for c in changes)
        saved = sum(c.before-c.after for c in changes)
        for team in sorted(by_team, key=doc.team_name):
            rows = sorted(by_team[team], key=lambda c: -c.before)
            total = totals.get(team)
            before = stored[team][1]
            after = total.after if total else before
            parent = self.table.insert('', 'end', text=f'{doc.team_name(team)} · {len(rows)} Verträge',
                                       values=(money(before), money(after), money(after-before),
                                               'gespeicherte Teamgehaltssumme'), open=False)
            for c in rows:
                notes = []
                notes.append(f'auf Maximalgehalt {money(c.after)} gesetzt')
                if c.replaces_pending is not None:
                    notes.append(f'ersetzt geänderte {money(c.replaces_pending)}')
                self.table.insert(parent, 'end', text=doc.players[c.offset].full_name,
                                  values=(money(c.before), money(c.after), money(c.after-c.before), '; '.join(notes)))
        detail = f'{reduced} Gehälter über {money(changes[0].after)} $ werden auf diesen Wert gesetzt'
        self.summary.set(
            f'{len(by_team)} Teams · {detail} · Summe aller Gehälter −{money(saved)} $. '
            'Teamzeile aufklappen zeigt die Spieler. Noch nichts geändert.')

    def apply(self):
        doc = self.app.document
        if self.preview is None or self.preview[0] != self.parameters():
            self.invalidate()
            return
        changes = self.preview[1]
        try:
            doc.stage_salaries(changes)
        except ValueError as error:
            messagebox.showerror('Nicht übernommen', str(error), parent=self.app.root)
            return
        self.staged |= {c.offset for c in changes}
        self.apply_button.configure(state='disabled')
        count = sum(c.after != c.before for c in changes)
        self.summary.set(f'{count} Gehälter geändert. Mit „Speichern …“ exportieren.')
        self.app.status.set(self.summary.get())
        self.app.refresh_review()

    def discard(self):
        doc = self.app.document
        if doc is None:
            return
        offsets = self.staged
        if not offsets:
            self.summary.set('Es gibt keine ligaweiten Gehaltsänderungen.')
            return
        pending = {key: value for key, value in doc.pending.items()
                   if not (key[1] == 'salary' and key[0] in offsets)}
        try:
            doc._set_pending(pending)
        except ValueError as error:
            messagebox.showerror('Nicht verworfen', str(error), parent=self.app.root)
            return
        self.staged = set()
        self.preview = None
        self.apply_button.configure(state='disabled')
        self.summary.set('Ligaweite Gehaltsänderungen verworfen.')
        self.app.refresh_review()
