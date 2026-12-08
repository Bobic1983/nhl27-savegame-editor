"""Player tabs Statistik / Karriere / Verletzung and the league tab Verletzungen (27.11.2026, user request).

Season lines are editable (27.11.2026, user request, not game-confirmed); career is display-only. Healing stages the game's own healing (probe V1, game-confirmed 27.11.2026).
"""
import struct
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_stats as T
import nhl27_i18n as i18n
from nhl27_fields import MORALE_FIELDS, MORALE_CATEGORIES

LEAGUE_NAMES = {0: 'NHL', 1: 'AHL', 255: '—'}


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


def _league(code):
    return LEAGUE_NAMES.get(code, f'Liga {code}')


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
        self.edit_button = ttk.Button(head, text='Zeile bearbeiten …', command=self.edit_line, state='disabled')
        self.edit_button.pack(side='left', padx=(16, 0))
        self.reset_line_button = ttk.Button(head, text='Zeile zurücksetzen', command=self.reset_line, state='disabled')
        self.reset_line_button.pack(side='left', padx=(6, 0))
        self.stats_note = tk.StringVar()
        ttk.Label(self.stats_frame, textvariable=self.stats_note, foreground='#9db3c4', wraplength=900).pack(anchor='w', pady=(2, 6))
        self.stats_tree = _tree(self.stats_frame)
        self.stats_tree.configure(selectmode='browse')
        self.stats_tree.tag_configure('staged', background='#5a4a1f')
        self.stats_tree.bind('<<TreeviewSelect>>', lambda e: self.update_line_buttons())
        self.stats_tree.bind('<Double-1>', lambda e: self.edit_line())
        self.line_items = {}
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
        ttk.Label(self.career_frame, textvariable=self.career_note, foreground='#9db3c4', wraplength=900).pack(anchor='w', pady=(2, 6))
        self.career_tree = _tree(self.career_frame)
        # Verletzung
        self.injury_frame = ttk.Frame(notebook, padding=16)
        ttk.Label(self.injury_frame, text='Verletzung', font=('Bahnschrift', 13, 'bold')).pack(anchor='w')
        self.injury_text = tk.StringVar(value='Spieler auswählen.')
        ttk.Label(self.injury_frame, textvariable=self.injury_text, font=('Bahnschrift', 11), wraplength=800,
                  justify='left').pack(anchor='w', pady=(8, 12))
        self.heal_button = ttk.Button(self.injury_frame, text='Verletzung heilen (vormerken)', command=self.heal,
                                      state='disabled')
        self.heal_button.pack(anchor='w')
        ttk.Label(self.injury_frame, foreground='#9db3c4', wraplength=800, justify='left', text=(
            'Heilen setzt genau die Felder zurück, die das Spiel bei einer natürlichen Heilung zurücksetzt '
            '(Datum, Rückkehr, Resttage, Dauer, Schwere, Art). Im Spiel bestätigt (Probe V1, Joshua Roy, 27.11.2026). '
            'Die Wertabzüge im Verletzungsbericht rechnet das Spiel selbst; sie verschwinden mit der Verletzung.')
                  ).pack(anchor='w', pady=(12, 0))

        # Moral (06.12.2026): five bytes +0x18B..+0x18F, mapped with the user's Moral screenshots; writing not
        # game-confirmed 06.12.2026 by the user.
        self.morale_frame = ttk.Frame(notebook, padding=16)
        ttk.Label(self.morale_frame, text='Moral', font=('Bahnschrift', 13, 'bold')).pack(anchor='w')
        grid = ttk.Frame(self.morale_frame)
        grid.pack(anchor='w', pady=(10, 6))
        self.morale_vars = {}
        self.morale_bars = {}
        for row, field in enumerate(MORALE_FIELDS):
            ttk.Label(grid, text=field.label, width=24).grid(row=row, column=0, sticky='w', pady=3)
            var = tk.IntVar(value=0)
            ttk.Spinbox(grid, from_=0, to=99, width=5, textvariable=var,
                        command=self.update_morale_bars).grid(row=row, column=1, padx=(0, 10))
            bar = tk.Canvas(grid, width=300, height=10, highlightthickness=0, bg='#2f5470')
            bar.grid(row=row, column=2, sticky='w')
            self.morale_vars[field.key] = var
            self.morale_bars[field.key] = bar
        self.morale_mean = tk.StringVar()
        ttk.Label(self.morale_frame, textvariable=self.morale_mean, foreground='#9db3c4').pack(anchor='w')
        buttons = ttk.Frame(self.morale_frame)
        buttons.pack(anchor='w', pady=(10, 0))
        self.morale_buttons = [
            ttk.Button(buttons, text='Gesamt = Mittel der Kategorien', command=self.morale_overall_from_mean),
            ttk.Button(buttons, text='Alle auf 99', command=lambda: self.morale_fill(99)),
            ttk.Button(buttons, text='Vormerken', style='Accent.TButton', command=self.stage_morale)]
        for button in self.morale_buttons:
            button.pack(side='left', padx=(0, 8))
        ttk.Label(self.morale_frame, foreground='#9db3c4', wraplength=800, justify='left', text=(
            'Reihenfolge wie im Spiel (Profi-Karte > Moral), Werte 0–99. Die Gesamtmoral liegt im Spiel meist knapp unter '
            'dem Mittel der vier Kategorien und folgt Änderungen verzögert. 0 bei allen = Moral noch nicht angelegt. '
            'Schreiben im Spiel bestätigt (06.12.2026, sieben Quebec-Spieler auf 99, NHL lebt).')).pack(anchor='w', pady=(12, 0))

    def frames(self):
        return [(self.stats_frame, 'Statistik'), (self.career_frame, 'Karriere'), (self.injury_frame, 'Verletzung'),
                (self.morale_frame, 'Moral')]

    def refresh_morale(self):
        doc = self.app.document
        ok = doc is not None and self.offset is not None
        for field in MORALE_FIELDS:
            value = doc.pending.get((self.offset, field.key), doc.original(self.offset, field.key)) if ok else 0
            self.morale_vars[field.key].set(value)
        for button in self.morale_buttons:
            button.configure(state='normal' if ok else 'disabled')
        self.update_morale_bars()

    def morale_values(self):
        values = {}
        for field in MORALE_FIELDS:
            try:
                value = int(self.morale_vars[field.key].get())
            except (tk.TclError, ValueError):
                raise ValueError(f'{field.label}: ganze Zahl 0–99 eingeben.')
            if not 0 <= value <= 99:
                raise ValueError(f'{field.label}: Wert 0–99.')
            values[field.key] = value
        return values

    def update_morale_bars(self):
        try:
            values = self.morale_values()
        except ValueError:
            return
        for key, bar in self.morale_bars.items():
            bar.delete('all')
            bar.create_rectangle(0, 0, 3 * values[key], 10, fill='#e4e8eb', width=0)
        mean = sum(values[k] for k in MORALE_CATEGORIES) / 4
        self.morale_mean.set(f'Mittel der vier Kategorien: {mean:.1f}')

    def morale_overall_from_mean(self):
        try:
            values = self.morale_values()
        except ValueError as error:
            messagebox.showerror('Moral', str(error), parent=self.app.root)
            return
        self.morale_vars['morale_overall'].set(round(sum(values[k] for k in MORALE_CATEGORIES) / 4))
        self.update_morale_bars()

    def morale_fill(self, value):
        for var in self.morale_vars.values():
            var.set(value)
        self.update_morale_bars()

    def stage_morale(self):
        app = self.app
        if app.busy or app.document is None or self.offset is None or not app.stage():
            return
        try:
            app.document.stage(self.offset, self.morale_values())
        except ValueError as error:
            messagebox.showerror('Moral', str(error), parent=app.root)
            return
        self.refresh_morale()
        app.refresh_review()
        app.status.set('Moral vorgemerkt. Mit „Speichern …“ exportieren.')

    def load(self, document):
        self.stats = T.PlayerStats(document) if document is not None else None
        self.offset = None

    # ------------------------------------------------------------------ display
    def show(self, offset):
        self.offset = offset
        self.refresh_stats()
        self.refresh_career()
        self.refresh_injury()
        self.refresh_morale()

    def goalie(self):
        return self.app.document.position(self.offset) == 4

    def refresh_stats(self):
        tree = self.stats_tree
        tree.delete(*tree.get_children())
        if self.stats is None or self.offset is None:
            return
        goalie = self.goalie()
        keys = _set_columns(tree, [('season', 'Saison', 90), ('type', 'Spielart', 95), ('league', 'Liga', 55),
                                   ('team', 'Team', 170)], T.GOALIE_COLUMNS if goalie else T.SKATER_COLUMNS)
        doc = self.app.document
        lines = sorted(self.stats.lines(self.offset), key=lambda l: (-l.year, l.game_type != 0, l.league, l.team))
        staged = T.staged_lines(doc)
        self.line_items = {}
        for line in lines:
            changed = (line.goalie, line.index) in staged
            v = T.derive(T.pending_values(doc, line) if changed else line.values, line.goalie)
            item = tree.insert('', 'end', tags=('staged',) if changed else (), values=(
                T.season_label(line.year) + (' *' if changed else ''),
                T.GAME_TYPES.get(line.game_type, f'Typ {line.game_type}'),
                _league(line.league), doc.team_name(line.team), *(T.format_value(k, v.get(k)) for k in keys)))
            self.line_items[item] = line
        if self.stats.error:
            self.stats_note.set('Statistikbereich nicht lesbar: ' + self.stats.error)
        elif not lines:
            self.stats_note.set('Keine Einträge in dieser Saison.')
        else:
            self.stats_note.set('Je Team und Spielart eine Zeile, wie im Spiel gespeichert. Siege, Paraden, Quoten und '
                                'Schnitte rechnet der Editor wie das Spiel aus den gespeicherten Werten. Bearbeiten: Zeile '
                                'doppelklicken. Bearbeitete Werte sind im Spiel noch nicht bestätigt.')
        self.update_line_buttons()

    # ------------------------------------------------------------------ editing
    def selected_line(self):
        chosen = self.stats_tree.selection()
        return self.line_items.get(chosen[0]) if chosen else None

    def update_line_buttons(self):
        line = self.selected_line()
        editable = line is not None and not self.app.busy
        self.edit_button.configure(state='normal' if editable else 'disabled')
        staged = line is not None and (line.goalie, line.index) in T.staged_lines(self.app.document)
        self.reset_line_button.configure(state='normal' if staged else 'disabled')

    def after_stat_change(self, line):
        self.refresh_stats()
        for item, shown in self.line_items.items():
            if shown is line:
                self.stats_tree.selection_set(item)
        self.app.refresh_review()
        self.app.filter_players()

    def reset_line(self):
        app, line = self.app, self.selected_line()
        if app.busy or line is None:
            return
        doc = app.document
        offset = T.player_offset(doc, line)
        pending = {k: v for k, v in doc.pending.items()
                   if not (k[0] == offset and (T.parse_stat_key(k[1]) or (None, None))[:2] == (line.goalie, line.index))}
        doc._set_pending(pending)
        self.after_stat_change(line)
        app.status.set('Statistikzeile zurückgesetzt.')

    def edit_line(self):
        app, line = self.app, self.selected_line()
        if app.busy or line is None or not app.stage():
            return
        StatLineDialog(self, line)

    def refresh_career(self):
        tree = self.career_tree
        tree.delete(*tree.get_children())
        if self.stats is None or self.offset is None:
            return
        doc = self.app.document
        goalie = self.goalie()
        kind = self.career_kind.get()
        keys = _set_columns(tree, [('season', 'Saison', 90), ('league', 'Liga', 55), ('team', 'Team', 170)],
                            T.GOALIE_COLUMNS if goalie else T.SKATER_COLUMNS)
        game_id = struct.unpack_from('<i', doc.stream, self.offset+0x74)[0]
        rows = []
        if kind == 'season':
            for line in self.stats.lines(self.offset):
                if line.game_type == 0:
                    rows.append((T.season_label(line.year), line.league, line.team, T.derive(line.values, line.goalie)))
        rows.sort(key=lambda r: r[0], reverse=True)
        rows += T.stock_career(game_id, kind, goalie)
        for season, league, team, v in rows:
            tree.insert('', 'end', values=(season, _league(league), doc.team_name(team) if team >= 0 else '—',
                                           *(T.format_value(k, v.get(k)) for k in keys)))
        nhl = [v for _, league, _, v in rows if league == 0]
        total = T.add_up(nhl, goalie)
        if total:
            if not goalie:
                total['toi_avg'] = total['toi'] / total['gp'] if total['gp'] else None
            tree.insert('', 'end', tags=('total',), values=('NHL-Gesamtwerte', '', '',
                                                             *(T.format_value(k, total.get(k)) for k in keys)))
        notes = []
        if kind == 'playoff':
            notes.append('Playoffs der Franchise erscheinen erst, wenn im Spielstand Playoffs gespielt sind '
                         '(Kennung im Save noch nicht gesehen); angezeigt wird die mitgelieferte Vorgeschichte.')
        if not T._stock_rows():
            notes.append('Spieldatenbank (diagnostics/nhl27-datenbank/nhl_game.db) fehlt: nur Franchise-Saisons.')
        notes.append('Vorgeschichte aus der Spieldatenbank, laufende Saisons aus dem Spielstand. Gesamtwerte nur NHL.')
        self.career_note.set(' '.join(notes))

    def refresh_injury(self):
        doc = self.app.document
        info = T.injury(doc, self.offset) if doc is not None and self.offset is not None else None
        if info is None:
            pending = doc is not None and self.offset is not None and any(
                (self.offset, key) in doc.pending for key in T.HEAL_VALUES)
            self.injury_text.set('Verletzung wird beim Speichern geheilt (vorgemerkt).' if pending else 'Nicht verletzt.')
            self.heal_button.configure(state='disabled')
            return
        back = info['back'].strftime('%d.%m.%Y') if info['back'] else '—'
        since = info['date'].strftime('%d.%m.%Y') if info['date'] else '—'
        self.injury_text.set(f"{info['type_name']}  ·  Schwere {info['severity']} ({info['severity_name']})\n"
                             f"Verletzt seit {since}  ·  Rückkehr {back}  ·  noch {info['days']} Tage "
                             f"(Dauer {info['duration']} Tage)")
        self.heal_button.configure(state='normal')

    def heal(self):
        app = self.app
        if app.busy or app.document is None or self.offset is None or not app.stage():
            return
        try:
            T.heal(app.document, self.offset)
        except ValueError as error:
            messagebox.showerror('Verletzung', str(error), parent=app.root)
            return
        self.refresh_injury()
        app.refresh_review()
        app.filter_players()
        app.league_page.injury_page.load()
        app.status.set('Heilung vorgemerkt. Mit „Speichern …“ exportieren.')


class StatLineDialog:
    """Edit one season line; derived columns (points, goalie games, averages) follow automatically."""

    def __init__(self, tabs, line):
        self.tabs, self.line = tabs, line
        app = tabs.app
        doc = app.document
        self.window = top = tk.Toplevel(app.root)
        top.title('Statistikzeile bearbeiten')
        top.transient(app.root)
        top.resizable(False, False)
        body = ttk.Frame(top, padding=14)
        body.pack(fill='both', expand=True)
        title = (f"{doc.player(T.player_offset(doc, line)).full_name} · {T.season_label(line.year)} · "
                 f"{T.GAME_TYPES.get(line.game_type, f'Typ {line.game_type}')} · {_league(line.league)} · {doc.team_name(line.team)}")
        ttk.Label(body, text=title, font=('Bahnschrift', 11, 'bold')).grid(row=0, column=0, columnspan=4, sticky='w', pady=(0, 8))
        shown = T.derive(T.pending_values(doc, line), line.goalie)
        inputs = T.GOALIE_INPUTS if line.goalie else T.SKATER_INPUTS
        self.variables = {}
        for i, (key, label) in enumerate(inputs):
            row, col = 1 + i // 2, (i % 2) * 2
            ttk.Label(body, text=label).grid(row=row, column=col, sticky='w', padx=(0 if col == 0 else 18, 6), pady=2)
            value = shown.get(key)
            text = T.format_value('toi_avg', value) if key == 'toi_avg' else ('' if value is None else str(value))
            var = tk.StringVar(value=text)
            entry = ttk.Entry(body, textvariable=var, width=10, justify='right')
            entry.grid(row=row, column=col+1, sticky='w', pady=2)
            var.trace_add('write', lambda *a: self.update_preview())
            self.variables[key] = var
        last = 2 + len(inputs) // 2
        self.preview = tk.StringVar()
        ttk.Label(body, textvariable=self.preview, foreground='#9db3c4', wraplength=520, justify='left').grid(
            row=last, column=0, columnspan=4, sticky='w', pady=(10, 4))
        note = ('Spiele, Siege, Niederlagen und OT-Niederlagen sind gesperrt ('
                + ', '.join(f"{label} {shown[key]}" for key, label in T.GOALIE_LOCKED) +
                '): Probe S1 zeigte, dass das Spiel die Siege nicht aus dieser Zeile nimmt. Paraden, Fangquote und '
                'Gegentorschnitt rechnet das Spiel.' if line.goalie else
                'Punkte = Tore + Assists (automatisch). Überzahl-/Unterzahlpunkte = Tore + Assists der jeweiligen Art. '
                'Die Eiszeit wird als Ø je Spiel eingegeben und als Gesamtzeit gespeichert.')
        if line.game_type == 0 and line.league == 0:
            note += ' NHL-Saison: Karriere-Spiele' + ('' if line.goalie else ' und -Tore') + ' im Spielerdatensatz werden um die Differenz mitgeführt.'
        note += ' Im Spiel noch nicht bestätigt.'
        ttk.Label(body, text=note, foreground='#9db3c4', wraplength=520, justify='left').grid(
            row=last+1, column=0, columnspan=4, sticky='w')
        buttons = ttk.Frame(body)
        buttons.grid(row=last+2, column=0, columnspan=4, sticky='e', pady=(12, 0))
        ttk.Button(buttons, text='Abbrechen', command=top.destroy).pack(side='right')
        ttk.Button(buttons, text='Übernehmen (vormerken)', command=self.apply).pack(side='right', padx=(0, 6))
        top.bind('<Escape>', lambda e: top.destroy())
        top.bind('<Return>', lambda e: self.apply())
        self.update_preview()
        top.grab_set()

    def parsed(self):
        result = {}
        for key, var in self.variables.items():
            text = var.get().strip()
            if key == 'toi_avg':
                result[key] = T.parse_time(text)
                continue
            try:
                result[key] = int(text)
            except ValueError:
                raise ValueError(f'{T.LABELS[key]}: ganze Zahl eingeben.') from None
        return result

    def update_preview(self):
        try:
            inputs = self.parsed()
        except ValueError as error:
            self.preview.set(str(error))
            return
        if self.line.goalie:
            sa, ga = inputs['shots_against'], inputs['goals_against']
            pct = f"{(sa-ga)/sa:.3f}".replace('.', ',') if sa else '—'
            gaa = f"{ga*60/inputs['minutes']:.2f}".replace('.', ',') if inputs['minutes'] else '—'
            self.preview.set(f'Ergebnis: {sa-ga} Paraden · Fangquote {pct} · Gegentorschnitt {gaa}')
        else:
            self.preview.set(f"Ergebnis: {inputs['goals']+inputs['assists']} Punkte · "
                             f"PPP {inputs['ppg']+inputs['ppa']} · UZP {inputs['shg']+inputs['sha']}")

    def apply(self):
        try:
            changed = T.stage_line(self.tabs.app.document, self.line, self.parsed())
        except ValueError as error:
            messagebox.showerror('Statistik', str(error), parent=self.window)
            return
        self.window.destroy()
        self.tabs.after_stat_change(self.line)
        self.tabs.app.status.set(('Statistikänderung vorgemerkt. Mit „Speichern …“ exportieren.') if changed
                                 else 'Keine Änderung an dieser Zeile.')


class LeagueInjuryPage:
    """All injured players of the league; heal a selection."""

    def __init__(self, app, notebook):
        self.app = app
        self.frame = ttk.Frame(notebook, padding=(0, 6, 0, 0))
        ttk.Label(self.frame, text='Liga · Verletzungen', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        actions = ttk.Frame(self.frame)
        actions.pack(fill='x', pady=(6, 6))
        self.heal_button = ttk.Button(actions, text='Ausgewählte heilen (vormerken)', command=self.heal_selected)
        self.heal_button.pack(side='left')
        ttk.Button(actions, text='Alle auswählen', command=lambda: self.tree.selection_set(self.tree.get_children())).pack(side='left', padx=6)
        self.summary = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.summary, foreground='#9db3c4').pack(anchor='w', pady=(0, 6))
        box = ttk.Frame(self.frame)
        box.pack(fill='both', expand=True)
        columns = [('player', 'Spieler', 200), ('team', 'Team', 190), ('type', 'Verletzung', 180),
                   ('severity', 'Schwere', 120), ('back', 'Rückkehr', 95), ('days', 'Resttage', 75), ('state', 'Status', 140)]
        self.tree = ttk.Treeview(box, columns=[k for k, _, _ in columns], show='headings', selectmode='extended')
        for key, title, width in columns:
            self.tree.heading(key, text=title, command=lambda k=key: self.sort(k))
            self.tree.column(key, width=width, minwidth=50, anchor='e' if key == 'days' else 'w')
        bar = ttk.Scrollbar(box, orient='vertical', command=self.tree.yview)
        bar.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        self.tree.configure(yscrollcommand=bar.set)
        ttk.Label(self.frame, foreground='#9db3c4', wraplength=980, text=(
            'Heilen wie das Spiel selbst: im Spiel bestätigt (Probe V1, 27.11.2026). Spieltag 46401 = 16.01.2027. '
            'Arten mit bekanntem Namen stammen aus dem Verletzungsbericht des Spiels, andere zeigen die Nummer.')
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
        for offset in doc.players:
            original = {key: doc.original(offset, key) for key in T.HEAL_VALUES}
            if not original['injury_date'] and not original['injury_type']:
                continue
            injured += 1
            info = T.injury(doc, offset)
            team, _ = doc.team_ids(offset)
            shown = info or dict(type_name=T.INJURY_TYPES.get(original['injury_type'], f"Art {original['injury_type']}"),
                                 severity=original['injury_severity'], severity_name='', back=T.day_to_date(original['injury_return']),
                                 days=original['injury_days'])
            tree.insert('', 'end', iid=str(offset), values=(
                doc.player(offset).full_name, doc.team_name(team), shown['type_name'],
                f"{shown['severity']} {shown['severity_name']}".strip(),
                shown['back'].strftime('%d.%m.%Y') if shown['back'] else '—', shown['days'],
                'verletzt' if info else 'Heilung vorgemerkt'))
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

    def heal_selected(self):
        app = self.app
        if app.busy or app.document is None or not app.stage():
            return
        chosen = [int(i) for i in self.tree.selection() if T.injury(app.document, int(i))]
        if not chosen:
            messagebox.showinfo('Verletzungen', 'Zuerst verletzte Spieler auswählen.', parent=app.root)
            return
        for offset in chosen:
            T.heal(app.document, offset)
        self.load()
        app.refresh_review()
        app.filter_players()
        if app.current is not None:
            app.stats_tabs.refresh_injury()
        app.status.set(f'{len(chosen)} Heilungen vorgemerkt. Mit „Speichern …“ exportieren.')
