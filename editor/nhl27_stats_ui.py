"""Player tabs Statistik / Karriere / Verletzung / Moral and the league tab Verletzungen (27.11.2026, user request).

Season lines are edited in the table itself (23.12.2026, user request: no extra window); career is display-only.
Healing stages the game's own healing (probe V1, game-confirmed 27.11.2026); assigning and editing injuries since 30.12.2026.
"""
import struct
import tkinter as tk
from dataclasses import replace
from datetime import datetime
from tkinter import ttk, messagebox

import nhl27_stats as T
import nhl27_i18n as i18n
from nhl27_cells import CellEditor, no_wheel
from nhl27_fields import MORALE_FIELDS, MORALE_CATEGORIES
from nhl27_i18n import PlainVar
from nhl27_theme import fit_text, MUTED

LEAGUE_NAMES = {0: 'NHL', 1: 'AHL', 255: '—'}
WARNING = '#ffb067'
NO_INJURY = 'Keine'
FIRST_LENGTH = 14       # days of an injury before another length is entered
SUMS = {'ppp': ('ppg', 'ppa', 'Überzahlpunkte (PPP)'), 'shp': ('shg', 'sha', 'Unterzahlpunkte (UZP)')}   # shown = goals + assists
SKATER_NOTE = ('Doppelklick ändert einen Wert, Tab springt zum nächsten. Punkte und Quoten rechnen mit, in der NHL-Saison auch '
               'Karriere-Spiele und -Tore; die Eiszeit gilt je Spiel. Im Spiel bestätigt sind Tore und Assists (Probe S1), '
               'andere Werte und das Weiterzählen noch nicht.')
GOALIE_NOTE = ('Doppelklick ändert einen Wert, Tab springt zum nächsten. Paraden, Fangquote und Gegentorschnitt '
               'rechnen mit. Geänderte Torhüterwerte sind im Spiel noch nicht geprüft.')
PRO_NOTE = ('Doppelklick ändert einen Wert, Tab springt zum nächsten. Punkte und Quoten rechnen mit, in der NHL-Saison auch '
            'Karriere-Spiele und -Tore; die Eiszeit gilt je Spiel. Geänderte Werte sind bei Be a Pro noch nicht im Spiel geprüft.')
OWN_CAREER = 'Alle Saisons und Turniere aus dem Spielstand. Gesamtwerte nur NHL.'
GOALIE_LOCKED_NOTE = ('Spiele, Siege, Niederlagen und OT-Niederlagen sind gesperrt: Probe S1 zeigte, dass das Spiel die Siege '
                      'nicht aus dieser Zeile nimmt.')


def _tree(parent, height=12):
    box = ttk.Frame(parent)
    box.pack(fill='both', expand=True)
    tree = ttk.Treeview(box, show='headings', height=height)
    ys = ttk.Scrollbar(box, orient='vertical', command=tree.yview)
    xs = ttk.Scrollbar(box, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    ys.pack(side='right', fill='y')
    xs.pack(side='bottom', fill='x')
    tree.pack(fill='both', expand=True)
    tree.tag_configure('total', font=('Bahnschrift', 9, 'bold'), background='#24435a')
    tree.bars = (ys, xs)
    return tree


def _set_columns(tree, lead, columns):
    keys = [k for k, _, _ in lead] + [k for k, _ in columns]
    tree.configure(columns=keys)
    for key, title, width in lead:
        tree.heading(key, text=title)
        tree.column(key, width=width, minwidth=40, anchor='w', stretch=False)
    english = i18n.current() == 'en'
    for key, title in columns:
        tree.heading(key, text=T.COLUMN_EN.get(key, title) if english else title)
        tree.column(key, width=62, minwidth=40, anchor='e', stretch=False)
    return [k for k, _ in columns]


def _league(code, doc=None):
    return LEAGUE_NAMES.get(code) or T.league_name(doc, code)


def typed_value(column, text, inputs):
    """Input fields (nhl27_stats.line_inputs) one typed table value stands for; ValueError when it is not readable."""
    text = text.strip()
    if column == 'toi_avg':
        T.parse_time(text)
        return {column: text}
    goals, assists, label = SUMS.get(column, (None, None, T.LABELS.get(column)))
    try:
        value = int(text)
    except ValueError:
        raise ValueError(f'{label}: ganze Zahl eingeben.') from None
    if goals is None:
        return {column: value}
    if value < inputs[goals]:
        raise ValueError(f'{label}: mindestens {inputs[goals]}, die Tore zählen mit.')
    return {assists: value - inputs[goals]}


def _tournament_rounds(doc, lines):
    """Tournaments of a Be a Pro career stand with the seasons, they are no playoffs of a league."""
    return [line for line in lines if T.is_tournament(doc, line)]


class PlayerStatsTabs:
    def __init__(self, app, notebook):
        self.app = app
        self.stats = None
        self.offset = None
        # Statistik: all lines of the running franchise season
        self.stats_frame = ttk.Frame(notebook, padding=12)
        head = ttk.Frame(self.stats_frame)
        head.pack(fill='x')
        ttk.Label(head, text='Saisonstatistik', font=('Bahnschrift', 13, 'bold')).pack(side='left')
        self.reset_line_button = ttk.Button(head, text='Zeile zurücksetzen', command=self.reset_line, state='disabled')
        self.reset_line_button.pack(side='left', padx=(16, 0))
        self.stats_note = tk.StringVar()
        self.stats_note_label = ttk.Label(self.stats_frame, textvariable=self.stats_note, foreground=MUTED, wraplength=900,
                                          justify='left')
        fit_text(self.stats_note_label, 900).pack(fill='x', pady=(2, 6))
        self.stats_tree = _tree(self.stats_frame)
        self.stats_tree.configure(selectmode='browse')
        self.stats_tree.tag_configure('staged', background='#5a4a1f')
        self.stats_tree.tag_configure('draft', background='#7a342c')
        self.stats_tree.bind('<<TreeviewSelect>>', lambda e: self.update_line_buttons())
        self.line_items = {}    # table row -> season line
        self.columns = []       # value columns of the table
        self.drafts = {}        # (goalie, index) -> (typed inputs, why they do not fit together yet)
        self.cells = CellEditor(self.stats_tree, self.stat_cell, self.commit_cell, self.show_stats_note,
                                ready=lambda: not app.busy, bars=self.stats_tree.bars)
        # Karriere: shipped history + franchise seasons
        self.career_frame = ttk.Frame(notebook, padding=12)
        head = ttk.Frame(self.career_frame)
        head.pack(fill='x')
        ttk.Label(head, text='Karriere (nur Anzeige)', font=('Bahnschrift', 13, 'bold')).pack(side='left')
        self.career_kind = tk.StringVar(value='season')
        for key, title in (('season', 'Saisonstatistik'), ('playoff', 'Playoff-Statistik')):
            ttk.Radiobutton(head, text=title, value=key, variable=self.career_kind,
                            command=self.refresh_career).pack(side='left', padx=(16, 0))
        self.career_note = tk.StringVar()
        fit_text(ttk.Label(self.career_frame, textvariable=self.career_note, foreground=MUTED, wraplength=900), 900).pack(
            fill='x', pady=(2, 6))
        self.career_tree = _tree(self.career_frame)
        # Verletzung: type, length, return and severity count at once (30.12.2026, user request, goalies first)
        self.injury_frame = ttk.Frame(notebook, padding=16)
        ttk.Label(self.injury_frame, text='Verletzung', font=('Bahnschrift', 13, 'bold')).pack(anchor='w')
        self.injury_text = tk.StringVar(value='Spieler auswählen.')
        fit_text(ttk.Label(self.injury_frame, textvariable=self.injury_text, font=('Bahnschrift', 11), wraplength=800,
                           justify='left'), 800).pack(fill='x', pady=(8, 12))
        grid = ttk.Frame(self.injury_frame)
        grid.pack(anchor='w')
        self.injury_vars = {'type': tk.StringVar(), 'days': tk.StringVar(), 'back': PlainVar(), 'severity': tk.StringVar()}
        self.injury_inputs = {
            'type': ttk.Combobox(grid, textvariable=self.injury_vars['type'], state='readonly', width=24, height=20),
            'days': ttk.Spinbox(grid, from_=1, to=T.LONGEST_INJURY, width=7, textvariable=self.injury_vars['days']),
            'back': ttk.Entry(grid, width=12, textvariable=self.injury_vars['back']),
            'severity': ttk.Combobox(grid, textvariable=self.injury_vars['severity'], state='readonly', width=16,
                                     values=list(T.SEVERITY.values()))}
        self.injury_job = None          # after() job that takes a typed length or date over
        self.injury_typing = None       # 'days' or 'back': typed, not taken over yet
        self.loading_injury = False     # the fields are being filled by the editor itself
        for column, (key, title) in enumerate((('type', 'Art'), ('days', 'Ausfall (Tage)'), ('back', 'Rückkehr'),
                                               ('severity', 'Schwere'))):
            ttk.Label(grid, text=title).grid(row=0, column=column, sticky='w', padx=(0, 12))
            self.injury_inputs[key].grid(row=1, column=column, sticky='w', padx=(0, 12), pady=(2, 0))
            no_wheel(self.injury_inputs[key])
        self.injury_inputs['type'].bind('<<ComboboxSelected>>', lambda _event: self.choose_injury())
        self.injury_inputs['severity'].bind('<<ComboboxSelected>>', lambda _event: self.choose_severity())
        for key in ('days', 'back'):
            self.injury_vars[key].trace_add('write', lambda *_, key=key: self.injury_typed(key))
            for event in ('<FocusOut>', '<Return>', '<KP_Enter>'):
                self.injury_inputs[key].bind(event, lambda _event: self.leave_injury(), add='+')
        self.injury_note = tk.StringVar()
        self.injury_label = ttk.Label(self.injury_frame, textvariable=self.injury_note, foreground=MUTED, wraplength=800,
                                      justify='left')
        fit_text(self.injury_label, 800).pack(fill='x', pady=(8, 12))
        self.heal_button = ttk.Button(self.injury_frame, text='Verletzung heilen', command=self.heal, state='disabled')
        self.heal_button.pack(anchor='w')
        fit_text(ttk.Label(self.injury_frame, foreground=MUTED, wraplength=800, justify='left', text=(
            'Eingaben gelten sofort. Die Schwere richtet sich nach der Dauer und lässt sich danach ändern. Das Spiel selbst '
            'vergibt höchstens 100 Tage, auch 200 Tage sind im Spiel bestätigt. '
            'Die Wertabzüge im Verletzungsbericht rechnet es selbst; sie verschwinden mit der Verletzung.')
                  ), 800).pack(fill='x', pady=(12, 0))

        # Moral (06.12.2026): five bytes +0x18B..+0x18F, mapped with the user's Moral screenshots; writing not
        # game-confirmed 06.12.2026 by the user.
        self.morale_frame = ttk.Frame(notebook, padding=16)
        ttk.Label(self.morale_frame, text='Moral', font=('Bahnschrift', 13, 'bold')).pack(anchor='w')
        grid = ttk.Frame(self.morale_frame)
        grid.pack(anchor='w', pady=(10, 6))
        self.morale_vars = {}
        self.morale_bars = {}
        self.morale_job = None          # after() job that takes the morale fields over
        self.loading_morale = False     # the fields are being filled by the editor itself
        for row, field in enumerate(MORALE_FIELDS):
            ttk.Label(grid, text=field.label, width=24).grid(row=row, column=0, sticky='w', pady=3)
            var = tk.IntVar(value=0)
            box = ttk.Spinbox(grid, from_=0, to=99, width=5, textvariable=var)
            box.grid(row=row, column=1, padx=(0, 10))
            no_wheel(box)
            for event in ('<FocusOut>', '<Return>', '<KP_Enter>'):
                box.bind(event, lambda _event: self.apply_morale(), add='+')
            bar = tk.Canvas(grid, width=300, height=10, highlightthickness=0, bg='#2f5470')
            bar.grid(row=row, column=2, sticky='w')
            self.morale_vars[field.key] = var
            self.morale_bars[field.key] = bar
            var.trace_add('write', self.morale_typed)
        self.morale_mean = tk.StringVar()
        self.morale_label = ttk.Label(self.morale_frame, textvariable=self.morale_mean, foreground=MUTED, wraplength=800,
                                      justify='left')
        fit_text(self.morale_label, 800).pack(fill='x')
        buttons = ttk.Frame(self.morale_frame)
        buttons.pack(anchor='w', pady=(10, 0))
        self.morale_buttons = [
            ttk.Button(buttons, text='Gesamt = Mittel der Kategorien', command=self.morale_overall_from_mean),
            ttk.Button(buttons, text='Alle auf 99', command=lambda: self.morale_fill(99))]
        for button in self.morale_buttons:
            button.pack(side='left', padx=(0, 8))
        fit_text(ttk.Label(self.morale_frame, foreground=MUTED, wraplength=800, justify='left', text=(
            'Reihenfolge wie im Spiel (Profi-Karte > Moral), Werte 0–99. Die Gesamtmoral liegt im Spiel meist knapp unter '
            'dem Mittel der vier Kategorien und folgt Änderungen verzögert. 0 bei allen = Moral noch nicht angelegt. '
            'Schreiben im Spiel bestätigt (06.12.2026, sieben Quebec-Spieler auf 99, NHL lebt).')), 800).pack(
                fill='x', pady=(12, 0))

    def frames(self):
        return [(self.stats_frame, 'Statistik'), (self.career_frame, 'Karriere'), (self.injury_frame, 'Verletzung'),
                (self.morale_frame, 'Moral')]

    # ------------------------------------------------------------------ morale (counts at once)
    def morale_now(self, field):
        doc = self.app.document
        return doc.pending.get((self.offset, field.key), doc.original(self.offset, field.key))

    def refresh_morale(self):
        self.cancel_morale()
        ok = self.app.document is not None and self.offset is not None
        self.set_morale({field.key: self.morale_now(field) if ok else 0 for field in MORALE_FIELDS})
        for button in self.morale_buttons:
            button.configure(state='normal' if ok else 'disabled')

    def set_morale(self, values):
        self.loading_morale = True
        try:
            for key, value in values.items():
                self.morale_vars[key].set(value)
        finally:
            self.loading_morale = False
        self.update_morale_bars()

    def morale_value(self, field):
        try:
            value = int(self.morale_vars[field.key].get())
        except (tk.TclError, ValueError):
            raise ValueError(f'{field.label}: ganze Zahl 0–99 eingeben.') from None
        if not 0 <= value <= 99:
            raise ValueError(f'{field.label}: Wert 0–99.')
        return value

    def morale_values(self):
        return {field.key: self.morale_value(field) for field in MORALE_FIELDS}

    def update_morale_bars(self):
        """Bars and the line below them; a value that does not fit is explained there."""
        try:
            values = self.morale_values()
        except ValueError as error:
            self.morale_mean.set(f'Noch nicht übernommen: {error}')
            self.morale_label.configure(foreground=WARNING)
            return
        for key, bar in self.morale_bars.items():
            bar.delete('all')
            bar.create_rectangle(0, 0, 3 * values[key], 10, fill='#e4e8eb', width=0)
        mean = sum(values[k] for k in MORALE_CATEGORIES) / 4
        self.morale_mean.set(f'Mittel der vier Kategorien: {mean:.1f}')
        self.morale_label.configure(foreground=MUTED)

    def morale_typed(self, *_):
        if self.loading_morale:
            return
        self.update_morale_bars()
        self.cancel_morale()
        if self.offset is not None and not self.app.busy:
            self.morale_job = self.app.root.after(self.app.APPLY_DELAY, self.apply_morale)

    def cancel_morale(self):
        if self.morale_job is not None:
            self.app.root.after_cancel(self.morale_job)
            self.morale_job = None

    def apply_morale(self):
        """Take the morale fields over; returns the reasons for values that do not fit."""
        self.cancel_morale()
        app, changed, errors = self.app, {}, []
        if app.busy or app.document is None or self.offset is None:
            return errors
        for field in MORALE_FIELDS:
            try:
                value = self.morale_value(field)
            except ValueError as error:
                errors.append(str(error))
                continue
            if value != self.morale_now(field):
                changed[field.key] = value
        if changed:
            app.document.stage(self.offset, changed)
            app.player_changed(self.offset, 'Moral übernommen. Mit „Speichern …“ exportieren.')
        return errors

    def morale_overall_from_mean(self):
        try:
            values = self.morale_values()
        except ValueError as error:
            messagebox.showerror('Moral', str(error), parent=self.app.root)
            return
        self.set_morale({'morale_overall': round(sum(values[k] for k in MORALE_CATEGORIES) / 4)})
        self.apply_morale()

    def morale_fill(self, value):
        self.set_morale({key: value for key in self.morale_vars})
        self.apply_morale()

    # ------------------------------------------------------------------ display
    def load(self, document):
        self.drop_inputs()
        self.stats = T.PlayerStats(document) if document is not None else None
        self.offset = None

    def show(self, offset):
        if offset != self.offset:
            self.drop_inputs()
        self.offset = offset
        self.refresh_stats()
        self.refresh_career()
        self.refresh_injury()
        self.refresh_morale()

    def drop_inputs(self):
        """Forget what was typed on these tabs but not taken over yet."""
        self.cells.finish(False)
        self.cancel_morale()
        self.cancel_injury()
        self.injury_typing = None
        self.drafts.clear()

    def apply_inputs(self):
        """Take over what is still open on these tabs; returns the reasons for inputs that do not fit."""
        self.cells.finish(True)
        return self.apply_morale() + self.apply_injury() + [reason for _, reason in self.drafts.values()]

    def goalie(self):
        return self.app.document.position(self.offset) == 4

    def league_width(self):
        return 110 if self.app.document.be_a_pro else 55        # „Memorial Cup“

    def refresh_stats(self):
        tree = self.stats_tree
        self.cells.finish(True)
        chosen, top, left, before = tree.selection(), tree.yview()[0], tree.xview()[0], set(self.line_items)
        tree.delete(*tree.get_children())
        self.line_items = {}
        if self.stats is None or self.offset is None:
            return
        self.columns = _set_columns(tree, [('season', 'Saison', 90), ('type', 'Spielart', 125), ('league', 'Liga', self.league_width()),
                                           ('team', 'Team', 170)], T.GOALIE_COLUMNS if self.goalie() else T.SKATER_COLUMNS)
        for line in sorted(self.stats.lines(self.offset),
                           key=lambda l: (-l.year, l.game_type != 0, l.league, l.team, l.game_type)):
            item = f"{'G' if line.goalie else 'S'}{line.index}"
            tree.insert('', 'end', iid=item)
            self.line_items[item] = line
            self.draw_line(line)
        if before & set(self.line_items):       # still the same player: keep the place in the table
            tree.selection_set([item for item in chosen if tree.exists(item)])
            tree.yview_moveto(top)
            tree.xview_moveto(left)
        self.show_stats_note()
        self.update_line_buttons()

    def draw_line(self, line):
        """Fill the table row of one season line."""
        doc, key = self.app.document, (line.goalie, line.index)
        staged, draft = key in T.staged_lines(doc), self.drafts.get(key)
        values = {**line.values, **T.stored_from_inputs(line, draft[0])} if draft else T.pending_values(doc, line)
        v = T.derive(values, line.goalie)
        self.stats_tree.item(f"{'G' if line.goalie else 'S'}{line.index}", tags=(
            ('draft',) if draft else ('staged',) if staged else ()), values=(
            T.season_label(line.year) + (' *' if staged or draft else ''),
            T.type_name(doc, line),
            _league(line.league, doc), doc.team_name(line.team), *(T.format_value(k, v.get(k)) for k in self.columns)))

    def show_stats_note(self, text=None):
        """Line above the table: why the clicked cell is fixed, what does not fit yet or how the table works."""
        reasons = [reason for _, reason in self.drafts.values()]
        if text is None and reasons:
            text = 'Noch nicht übernommen (rot): ' + ' '.join(reasons)
        self.stats_note_label.configure(foreground=WARNING if text else MUTED)
        if text is None:
            text = ('Statistikbereich nicht lesbar: ' + self.stats.error if self.stats.error else
                    'Keine Einträge in dieser Saison.' if not self.line_items else
                    GOALIE_NOTE if self.goalie() else PRO_NOTE if self.app.document.be_a_pro else SKATER_NOTE)
        self.stats_note.set(text)

    # ------------------------------------------------------------------ editing in the table
    def selected_line(self):
        chosen = self.stats_tree.selection()
        return self.line_items.get(chosen[0]) if chosen else None

    def update_line_buttons(self):
        line = self.selected_line()
        key = line and (line.goalie, line.index)
        changed = line is not None and (key in self.drafts or key in T.staged_lines(self.app.document))
        self.reset_line_button.configure(state='normal' if changed and not self.app.busy else 'disabled')

    def stat_cell(self, row, column):
        """What a cell of the table offers (see CellEditor)."""
        line = self.line_items.get(row)
        if line is None:
            return None
        if T.locked_reason(line):
            return T.locked_reason(line)
        if column in ('season', 'type', 'league', 'team'):
            return 'Saison, Spielart, Liga und Team einer Zeile sind fest.'
        if line.goalie and column in dict(T.GOALIE_LOCKED):
            return GOALIE_LOCKED_NOTE
        inputs = self.current_inputs(line)
        if column in SUMS and not line.goalie:
            return dict(text=inputs[SUMS[column][0]] + inputs[SUMS[column][1]], width=64, justify='right')
        if column in dict(T.GOALIE_INPUTS if line.goalie else T.SKATER_INPUTS):
            return dict(text=inputs.get(column, '0:00'), width=64, justify='right')
        return 'Dieser Wert rechnet sich selbst aus den anderen.'

    def current_inputs(self, line):
        """What counts for the line right now: a draft that does not fit yet, else the taken over values."""
        draft = self.drafts.get((line.goalie, line.index))
        return dict(draft[0]) if draft else T.line_inputs(self.app.document, line)

    def commit_cell(self, row, column, text):
        """One typed value. Values that do not fit together yet (goals above shots) wait in red until they do."""
        app, line = self.app, self.line_items[row]
        key, inputs = (line.goalie, line.index), self.current_inputs(line)
        try:
            inputs.update(typed_value(column, text, inputs))
        except ValueError as error:
            messagebox.showerror('Statistik', str(error), parent=app.root)
            return False
        try:
            T.stage_line(app.document, line, inputs)
            self.drafts.pop(key, None)
        except ValueError as error:
            self.drafts[key] = inputs, str(error)
        self.line_changed(line, 'Die Zeile passt noch nicht zusammen, siehe Hinweis über der Tabelle.' if key in self.drafts
                          else 'Statistik übernommen. Mit „Speichern …“ exportieren.')
        return key not in self.drafts

    def line_changed(self, line, message):
        self.draw_line(line)
        self.show_stats_note()
        self.update_line_buttons()
        self.refresh_career()
        self.app.player_changed(self.offset, message)

    def reset_line(self):
        app, line = self.app, self.selected_line()
        if app.busy or line is None:
            return
        self.cells.finish(False)
        self.drafts.pop((line.goalie, line.index), None)
        doc = app.document
        offset = T.player_offset(doc, line)
        doc._set_pending({k: v for k, v in doc.pending.items() if not (
            k[0] == offset and (T.parse_stat_key(k[1]) or (None, None))[:2] == (line.goalie, line.index))})
        self.line_changed(line, 'Statistikzeile zurückgesetzt.')

    def refresh_career(self):
        tree = self.career_tree
        tree.delete(*tree.get_children())
        if self.stats is None or self.offset is None:
            return
        doc = self.app.document
        goalie = self.goalie()
        kind = self.career_kind.get()
        keys = _set_columns(tree, [('season', 'Saison', 90), ('league', 'Liga', self.league_width()), ('team', 'Team', 170)],
                            T.GOALIE_COLUMNS if goalie else T.SKATER_COLUMNS)
        game_id = struct.unpack_from('<i', doc.stream, self.offset+0x74)[0]
        lines = [line for line in self.stats.lines(self.offset) if line.goalie == goalie]      # others have other columns
        tournaments = _tournament_rounds(doc, lines)
        wanted = ([line for line in lines if line.game_type == 0] + tournaments if kind == 'season' else
                  [line for line in lines if line.game_type in T.PLAYOFF_TYPES and line not in tournaments])
        rows = [(T.season_label(year), league, team, v) for year, league, team, v in T.merge_rounds(
            replace(line, values=T.pending_values(doc, line)) for line in wanted)]
        rows.sort(key=lambda r: r[0], reverse=True)
        rows += T.stock_career(game_id, kind, goalie)
        for season, league, team, v in rows:
            tree.insert('', 'end', values=(season, _league(league, doc), doc.team_name(team) if team >= 0 else '—',
                                           *(T.format_value(k, v.get(k)) for k in keys)))
        nhl = [v for _, league, _, v in rows if league == 0]
        total = T.add_up(nhl, goalie)
        if total:
            if not goalie:
                total['toi_avg'] = total['toi'] / total['gp'] if total['gp'] else None
            tree.insert('', 'end', tags=('total',), values=('NHL-Gesamtwerte', '', '',
                                                             *(T.format_value(k, total.get(k)) for k in keys)))
        notes = []
        if not T._stock_rows():
            notes.append('Spieldatenbank (diagnostics/nhl27-datenbank/nhl_game.db) fehlt: nur Franchise-Saisons.')
        notes = [OWN_CAREER] if doc.own_player(self.offset) else notes + [
            'Vorgeschichte aus der Spieldatenbank, laufende Saisons aus dem Spielstand. Gesamtwerte nur NHL.']
        self.career_note.set(' '.join(notes))

    def refresh_injury(self, typed=None):
        """typed: field the user is still typing in, it stays as it is."""
        doc, ready = self.app.document, self.app.document is not None and self.offset is not None
        self.cancel_injury()
        self.injury_typing = None
        info = T.injury(doc, self.offset) if ready else None
        self.fill_injury(info, typed)
        self.show_injury_note(info)
        if info is None:
            pending = ready and any((self.offset, key) in doc.pending for key in T.HEAL_VALUES)
            self.injury_text.set('Verletzung wird beim Speichern geheilt.' if pending else 'Nicht verletzt.')
            self.heal_button.configure(state='disabled')
            return
        back = info['back'].strftime('%d.%m.%Y') if info['back'] else '—'
        since = info['date'].strftime('%d.%m.%Y') if info['date'] else '—'
        self.injury_text.set(f"{info['type_name']}  ·  Schwere {info['severity']} ({info['severity_name']})\n"
                             f"Verletzt seit {since}  ·  Rückkehr {back}  ·  noch {info['days']} Tage "
                             f"(Dauer {info['duration']} Tage)")
        self.heal_button.configure(state='normal')

    def fill_injury(self, info, typed=None):
        doc, ready = self.app.document, self.app.document is not None and self.offset is not None
        self.loading_injury = True
        try:
            kinds = T.injury_types(doc, self.offset) if ready else {}
            self.injury_inputs['type'].configure(values=[NO_INJURY, *kinds.values()], state='readonly' if ready else 'disabled')
            shown = {'type': NO_INJURY, 'days': '', 'back': '', 'severity': ''}
            if info:
                shown = {'type': T.INJURY_TYPES.get(info['type'], f"Art {info['type']}"), 'days': str(info['duration']),
                         'back': info['back'].strftime('%d.%m.%Y') if info['back'] else '',
                         'severity': T.SEVERITY.get(info['severity'], str(info['severity']))}
            for key, text in shown.items():
                if key != typed:
                    self.injury_vars[key].set(text)
            for key in ('days', 'back', 'severity'):
                self.injury_inputs[key].configure(state='disabled' if not info else 'readonly' if key == 'severity' else 'normal')
        finally:
            self.loading_injury = False

    def show_injury_note(self, info, problem=None):
        """Line below the fields: why an input does not count yet, the missing goalie or the names in the game."""
        text, colour = '', MUTED
        if problem:
            text, colour = f'Noch nicht übernommen: {problem}', WARNING
        elif info:
            (first, _), *later = T.injury_names(info['type'])
            text = ('Name im Spiel je nach Dauer: '+', '.join((first, *(f'ab {days} Tagen {name}' for name, days in later))) if later else
                    'Name im Spiel: '+first)
            doc = self.app.document
            team = doc.registered_team(self.offset)
            if self.goalie() and team is not None:
                left = len(T.healthy_goalies(doc, team))
                if left < 2:
                    text = (f'{doc.team_name(team)}: kein gesunder Torhüter mehr im Kader.' if not left else
                            f'{doc.team_name(team)}: nur noch ein gesunder Torhüter im Kader.')+' Bitte vor dem nächsten Spiel einen holen.'
                    colour = WARNING
        self.injury_note.set(text)
        self.injury_label.configure(foreground=colour)

    # ------------------------------------------------------------------ injury (counts at once)
    def injury_typed(self, key):
        if self.loading_injury or self.offset is None or self.app.busy:
            return
        self.cancel_injury()
        self.injury_typing = key
        self.injury_job = self.app.root.after(self.app.APPLY_DELAY, self.apply_injury)

    def cancel_injury(self):
        if self.injury_job is not None:
            self.app.root.after_cancel(self.injury_job)
            self.injury_job = None

    def injury_length(self, key):
        """Days from the field 'days' or 'back'."""
        text = self.injury_vars[key].get().strip()
        if key == 'days':
            if not (text.isascii() and text.isdecimal()) or not 1 <= int(text) <= T.LONGEST_INJURY:
                raise ValueError(f'Ausfall: 1 bis {T.LONGEST_INJURY} Tage.')
            return int(text)
        first = T.injury_start(self.app.document, self.offset)
        try:
            days = (datetime.strptime(text, '%d.%m.%Y').date()-first).days
        except ValueError:
            raise ValueError('Rückkehr: Datum als TT.MM.JJJJ eingeben.') from None
        if not 1 <= days <= T.LONGEST_INJURY:
            raise ValueError(f'Rückkehr: 1 bis {T.LONGEST_INJURY} Tage nach dem {first:%d.%m.%Y}.')
        return days

    def apply_injury(self):
        """Take a typed length or date over; returns the reason if it does not fit."""
        self.cancel_injury()
        key, info = self.injury_typing, None
        if key is None or self.app.busy or self.app.document is None or self.offset is None:
            return []
        try:
            info = T.injury(self.app.document, self.offset)
            days = self.injury_length(key)
            if days != info['duration']:
                self.set_injury(info['type'], days, typed=key)
        except ValueError as error:
            self.show_injury_note(info, error)
            return [str(error)]
        self.refresh_injury(typed=key)
        return []

    def leave_injury(self):
        """An input field was left: take it over and show every field the way it counts now."""
        if self.injury_typing is not None and not self.apply_injury():
            self.refresh_injury()

    def set_injury(self, kind, days, severity=None, typed=None):
        app = self.app
        doc, offset = app.document, self.offset
        if severity is None and (kind, days) == (doc.original(offset, 'injury_type'), doc.original(offset, 'injury_duration')):
            severity = doc.original(offset, 'injury_severity') or None
        T.injure(doc, offset, kind, days, severity)
        self.refresh_injury(typed)
        app.league_page.injury_page.load()
        app.player_changed(offset, 'Verletzung übernommen. Mit „Speichern …“ exportieren.')

    def choose_injury(self):
        app, text = self.app, self.injury_vars['type'].get()
        if app.busy or app.document is None or self.offset is None:
            return
        self.apply_injury()             # a length that does not fit gives way to the one that counts
        info = T.injury(app.document, self.offset)
        if text == NO_INJURY:
            if info:
                self.heal()
            else:
                self.refresh_injury()
            return
        kind = next((n for n, name in T.injury_types(app.document, self.offset).items() if name == text), None)
        days = info['duration'] if info else app.document.original(self.offset, 'injury_duration') or FIRST_LENGTH
        try:
            # A severity chosen by hand stays, the usual one follows the type.
            chosen = info and info['severity'] != T.usual_severity(info['type'], days)
            self.set_injury(kind, days, info['severity'] if chosen else None)
        except ValueError as error:
            self.refresh_injury()
            self.show_injury_note(None, error)

    def choose_severity(self):
        app = self.app
        if app.busy or app.document is None or self.offset is None:
            return
        self.apply_injury()
        info, text = T.injury(app.document, self.offset), self.injury_vars['severity'].get()
        if info:
            self.set_injury(info['type'], info['duration'], next(n for n, name in T.SEVERITY.items() if name == text))

    def heal(self):
        app = self.app
        if app.busy or app.document is None or self.offset is None or not app.stage():
            return
        try:
            if app.document.original(self.offset, 'injury_type'):
                T.heal(app.document, self.offset)
            else:                       # only entered in the editor
                T.reset_injury(app.document, self.offset)
        except ValueError as error:
            messagebox.showerror('Verletzung', str(error), parent=app.root)
            return
        self.refresh_injury()
        app.league_page.injury_page.load()
        app.player_changed(self.offset, 'Verletzung geheilt. Mit „Speichern …“ exportieren.')


class LeagueInjuryPage:
    """All injured players of the league; heal a selection."""

    def __init__(self, app, notebook):
        self.app = app
        self.frame = ttk.Frame(notebook, padding=(0, 6, 0, 0))
        ttk.Label(self.frame, text='Liga · Verletzungen', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        actions = ttk.Frame(self.frame)
        actions.pack(fill='x', pady=(6, 6))
        self.heal_button = ttk.Button(actions, text='Ausgewählte heilen', command=self.heal_selected)
        self.heal_button.pack(side='left')
        ttk.Button(actions, text='Alle auswählen', command=lambda: self.tree.selection_set(self.tree.get_children())).pack(side='left', padx=6)
        self.summary = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.summary, foreground=MUTED).pack(anchor='w', pady=(0, 6))
        box = ttk.Frame(self.frame)
        box.pack(fill='both', expand=True)
        columns = [('player', 'Spieler', 200), ('team', 'Team', 190), ('type', 'Verletzung', 180),
                   ('severity', 'Schwere', 120), ('back', 'Rückkehr', 95), ('days', 'Resttage', 75), ('state', 'Status', 140)]
        self.tree = ttk.Treeview(box, columns=[k for k, _, _ in columns], show='headings', selectmode='extended')
        for key, title, width in columns:
            self.tree.heading(key, text=title, command=lambda k=key: self.sort(k))
            self.tree.column(key, width=width, minwidth=50, anchor='e' if key == 'days' else 'w')
        self.tree.bind('<Double-1>', self.open_player)
        bar = ttk.Scrollbar(box, orient='vertical', command=self.tree.yview)
        bar.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        self.tree.configure(yscrollcommand=bar.set)
        ttk.Label(self.frame, foreground=MUTED, wraplength=980, text=(
            'Heilen wie das Spiel selbst: im Spiel bestätigt (Probe V1, 27.11.2026). '
            'Eintragen und ändern: beim Spieler im Reiter „Verletzung“. Doppelklick öffnet ihn.')
                  ).pack(anchor='w', pady=(6, 0))
        self.sort_key, self.sort_reverse = 'back', False

    def load(self):
        tree = self.tree
        tree.delete(*tree.get_children())
        doc = self.app.document
        if doc is None or not hasattr(doc, 'team_ids'):   # NHL 25 documents have no injury mapping
            self.summary.set('')
            return
        injured = 0
        changed = {offset for offset, key in doc.pending if key in T.HEAL_VALUES}
        for offset in doc.players:
            original = {key: doc.original(offset, key) for key in T.HEAL_VALUES}
            before = bool(original['injury_date'] or original['injury_type'])
            if not before and offset not in changed:
                continue
            injured += before
            info = T.injury(doc, offset)
            if not info and not before:
                continue
            team, _ = doc.team_ids(offset)
            shown = info or dict(type_name=T.injury_name(original['injury_type'], original['injury_duration']),
                                 severity=original['injury_severity'], severity_name='', back=T.day_to_date(original['injury_return']),
                                 days=original['injury_days'])
            tree.insert('', 'end', iid=str(offset), values=(
                doc.player(offset).full_name, doc.team_name(team), shown['type_name'],
                f"{shown['severity']} {shown['severity_name']}".strip(),
                shown['back'].strftime('%d.%m.%Y') if shown['back'] else '—', shown['days'],
                'wird geheilt' if not info else 'neu' if not before else 'geändert' if offset in changed else 'verletzt'))
        self.summary.set(f'{injured} verletzte Spieler im Spielstand.')
        self.apply_sort()

    def sort(self, key):
        self.sort_reverse = not self.sort_reverse if self.sort_key == key else False
        self.sort_key = key
        self.apply_sort()

    def apply_sort(self):
        def value(item):
            text = self.tree.set(item, self.sort_key)
            if self.sort_key == 'days':
                return int(text)
            if self.sort_key == 'back' and text.count('.') == 2:
                d, m, y = text.split('.')
                return f'{y}{m}{d}'
            return text.casefold()
        for position, item in enumerate(sorted(self.tree.get_children(), key=value, reverse=self.sort_reverse)):
            self.tree.move(item, '', position)

    def open_player(self, event):
        row = self.tree.identify_row(event.y)
        if row and not self.app.busy and self.app.stage():
            self.app.show_player(int(row))
            self.app.tabs.select(self.app.stats_tabs.injury_frame)

    def heal_selected(self):
        app = self.app
        if app.busy or app.document is None or not app.stage():
            return
        chosen = [int(i) for i in self.tree.selection() if T.injury(app.document, int(i))]
        if not chosen:
            messagebox.showinfo('Verletzungen', 'Zuerst verletzte Spieler auswählen.', parent=app.root)
            return
        for offset in chosen:
            if app.document.original(offset, 'injury_type'):
                T.heal(app.document, offset)
            else:
                T.reset_injury(app.document, offset)
        self.load()
        app.refresh_review()
        if app.current is not None:
            app.stats_tabs.refresh_injury()
        app.status.set(f'{len(chosen)} Verletzungen geheilt. Mit „Speichern …“ exportieren.')
