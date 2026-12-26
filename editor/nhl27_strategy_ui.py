"""Team page section "Strategien": team strategies of the user's franchise team, laid out like the game's pages.

Mapping game-confirmed by probes ST1/ST3 (05.12.2026). Every change is staged at once; the pair export
writes it into table leagueteamstrategies (JUfQ) and renews the table's data CRC.
"""
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, simpledialog

import nhl27_strategy as strategy_mod
from nhl27_cells import no_wheel
from nhl27_theme import fit_text

TACTIC_FOLDER = Path(__file__).resolve().parents[1]/'saves'/'taktiken'

# Three equal columns (user 05.12.2026): team strategies + defence pairs, forward lines, power play + penalty kill.
COLUMNS = ((0, 2), (1,), (3, 4))


class StrategySection:
    def __init__(self, app, parent):
        self.app = app
        self.team = None
        self.tactic_folder = TACTIC_FOLDER   # tests use a temporary folder
        self.controls = {}   # field -> (widget, variable, mark variable)
        self.frame = ttk.Frame(parent, padding=(10, 10, 10, 4))
        fit_text(ttk.Label(self.frame, text='Teamstrategien wie im Spiel (Strategien-Seiten). Eine Auswahl gilt sofort; das Spiel '
                 'übernimmt sie unabhängig vom Trainer (Proben ST1/ST3 im Spiel bestätigt). Bearbeitbar nur für das eigene '
                 'Franchise-Team. * = geändert.',
                 wraplength=1000), 1000).pack(fill='x', pady=(0, 6))
        bar = ttk.Frame(self.frame)
        bar.pack(side='bottom', fill='x', pady=(6, 0))
        self.reset_button = ttk.Button(bar, text='Strategien dieses Teams zurücksetzen', command=self.reset)
        self.reset_button.pack(side='left')
        self.note = tk.StringVar()
        fit_text(ttk.Label(bar, textvariable=self.note, wraplength=760), 760).pack(side='left', fill='x', expand=True, padx=12)
        # Tactics (user 05.12.2026): switch live in the editor between saved tactics (files in saves/taktiken).
        tactics = ttk.Frame(self.frame)
        tactics.pack(fill='x', pady=(0, 8))
        ttk.Label(tactics, text='Taktik', font=('Bahnschrift', 10, 'bold')).pack(side='left')
        self.tactic_choice = tk.StringVar()
        self.tactic_box = ttk.Combobox(tactics, textvariable=self.tactic_choice, state='readonly', width=30)
        self.tactic_box.pack(side='left', padx=(8, 6))
        self.tactic_box.bind('<<ComboboxSelected>>', lambda _: self.switch_tactic(self.tactic_choice.get()))
        self.save_button = ttk.Button(tactics, text='Aktuelle Einstellung als Taktik speichern …', command=self.save_tactic)
        self.save_button.pack(side='left')
        self.delete_button = ttk.Button(tactics, text='Taktik löschen', command=self.delete_tactic)
        self.delete_button.pack(side='left', padx=(6, 0))
        ttk.Label(tactics, text='Eine Taktik setzt alle Werte sofort; im Spiel wirksam nach Export und Laden.',
                  foreground='#9db3c4').pack(side='left', padx=(12, 0))
        body = ttk.Frame(self.frame)
        body.pack(fill='both', expand=True)
        for column, groups in enumerate(COLUMNS):
            body.columnconfigure(column, weight=1, uniform='strategy')
            stack = ttk.Frame(body)
            stack.grid(row=0, column=column, sticky='new', padx=(0 if column == 0 else 6, 0))
            for group in groups:
                title, parts = strategy_mod.GROUPS[group]
                box = ttk.LabelFrame(stack, text=title, padding=(8, 2, 8, 6))
                box.pack(fill='x', anchor='n', pady=(0, 8))
                self._group(box, parts)

    def _group(self, box, parts):
        box.columnconfigure(3, weight=1)   # free space right of the controls, not between label and control
        line = 0
        for title, settings in parts:
            ttk.Label(box, text=title.upper(), foreground='#7cc4ff').grid(row=line, column=0, columnspan=3,
                                                                       sticky='w', pady=(6 if line else 0, 1))
            line += 1
            for setting in settings:
                ttk.Label(box, text=setting.label).grid(row=line, column=0, sticky='w', padx=(0, 6))
                variable = tk.StringVar()
                mark = tk.StringVar()
                cell = ttk.Frame(box)
                cell.grid(row=line, column=1, sticky='w', pady=1)
                if setting.choices is not None:
                    widget = ttk.Combobox(cell, textvariable=variable, state='readonly', width=18)
                    widget.bind('<<ComboboxSelected>>', lambda _, f=setting.field: self.commit(f))
                    widget.pack(side='left')
                else:
                    widget = ttk.Spinbox(cell, from_=0, to=setting.maximum, textvariable=variable, width=4,
                                         command=lambda f=setting.field: self.commit(f))
                    widget.bind('<Return>', lambda _, f=setting.field: self.commit(f))
                    widget.bind('<KP_Enter>', lambda _, f=setting.field: self.commit(f))
                    widget.bind('<FocusOut>', lambda _, f=setting.field: self.commit(f))
                    widget.pack(side='left')
                    ttk.Label(cell, text=f'(0–{setting.maximum})', foreground='#9db3c4').pack(side='left', padx=(6, 0))
                no_wheel(widget)
                ttk.Label(box, textvariable=mark, foreground='#ffb067', width=2).grid(row=line, column=2, sticky='w')
                self.controls[setting.field] = (widget, variable, mark)
                line += 1

    @property
    def doc(self):
        return self.app.document

    def editable(self):
        doc = self.doc
        return (doc is not None and self.team is not None and not self.app.busy
                and doc.strategy_editable(self.team))

    def show(self, team):
        if team != self.team:
            self.tactic_choice.set('')
        self.refresh_tactics(self.tactic_choice.get())
        self.team = team
        doc = self.doc
        known = doc is not None and team is not None and doc.strategies is not None and team in doc.strategies.rows
        for field, (widget, variable, mark) in self.controls.items():
            setting = strategy_mod.SETTINGS[field]
            if not known:
                variable.set('')
                mark.set('')
                continue
            value = doc.strategy_value(team, field)
            if setting.choices is not None:
                current = strategy_mod.shown_text(field, value)
                names = list(setting.choices.values())
                widget.configure(values=names if current in names else names+[current])
                variable.set(current)
            else:
                variable.set(str(value))
            mark.set('*' if (strategy_mod.strategy_key(team), 'strategy.'+field) in doc.pending else '')
        if doc is None or team is None:
            self.note.set('')
        elif doc.strategies is None:
            self.note.set('In diesem Save wurde keine eindeutige Strategietabelle gefunden.')
        elif not known:
            self.note.set('Für dieses Team enthält der Save keine Strategiezeile.')
        elif not doc.strategy_editable(team):
            self.note.set('Nur Anzeige: Strategien sind nur für das eigene Franchise-Team bearbeitbar.')
        else:
            self.note.set('Reihe/Einheit 1 im Spiel geprüft, weitere Reihen gleich aufgebaut.')
        self.set_busy(self.app.busy)

    def commit(self, field):
        if not self.editable():
            return False
        widget, variable, mark = self.controls[field]
        setting = strategy_mod.SETTINGS[field]
        text = variable.get().strip()
        if setting.choices is not None:
            value = next((v for v, name in setting.choices.items() if name == text), None)
            if value is None:   # stored value without a known name: nothing to stage
                return False
        else:
            if not text.isdigit():
                messagebox.showerror('Wert prüfen', f'{setting.label}: 0 bis {setting.maximum}.', parent=self.app.root)
                self.show(self.team)
                return False
            value = int(text)
        if value == self.doc.strategy_value(self.team, field):
            return True
        try:
            self.doc.stage_strategy(self.team, {field: value})
        except ValueError as error:
            messagebox.showerror('Wert prüfen', str(error), parent=self.app.root)
            self.show(self.team)
            return False
        self.tactic_choice.set('')   # the values no longer match the chosen tactic
        self.show(self.team)
        self.app.refresh_review()
        self.app.status.set('Strategie geändert. Mit „Speichern …“ exportieren.')
        return True

    def finish_inputs(self):
        """Take over numbers that were typed but not confirmed; False (after a message) when one does not fit."""
        if not self.editable():
            return True
        return all([self.commit(field) for field, (_, variable, _) in self.controls.items()
                    if strategy_mod.SETTINGS[field].choices is None
                    and variable.get() != str(self.doc.strategy_value(self.team, field))])

    def tactic_names(self):
        folder = self.tactic_folder
        return sorted((p.stem for p in folder.glob('*.json')), key=str.casefold) if folder.is_dir() else []

    def refresh_tactics(self, chosen=None):
        names = self.tactic_names()
        self.tactic_box.configure(values=names)
        self.tactic_choice.set(chosen if chosen in names else '')

    def save_tactic(self, name=None):
        doc = self.doc
        if doc is None or self.team is None or doc.strategies is None or self.team not in doc.strategies.rows:
            return False
        if name is None:
            name = simpledialog.askstring('Taktik speichern', 'Name der Taktik (z. B. Angriff, Defensiv):',
                                          initialvalue=self.tactic_choice.get(), parent=self.app.root)
            if not name:
                return False
        name = name.strip()
        if not name or any(c in name for c in '\\/:*?"<>|') or name.startswith('.'):
            messagebox.showerror('Taktik speichern', 'Bitte einen Namen ohne \\ / : * ? " < > | wählen.',
                                 parent=self.app.root)
            return False
        path = self.tactic_folder/(name+'.json')
        if path.exists() and not messagebox.askyesno('Taktik speichern', f'Taktik „{name}“ überschreiben?',
                                                     parent=self.app.root):
            return False
        try:
            self.tactic_folder.mkdir(parents=True, exist_ok=True)
            strategy_mod.write_tactic(path, {f: doc.strategy_value(self.team, f) for f in strategy_mod.SETTINGS},
                                      doc.team_name(self.team))
        except (OSError, ValueError) as error:
            messagebox.showerror('Taktik speichern', str(error), parent=self.app.root)
            return False
        self.refresh_tactics(name)
        self.app.status.set(f'Taktik „{name}“ gespeichert.')
        return True

    def switch_tactic(self, name):
        """Apply a saved tactic at once: all its values are staged for the shown team."""
        if not self.editable() or not name:
            return False
        try:
            values = strategy_mod.read_tactic(self.tactic_folder/(name+'.json'))
            self.doc.stage_strategy(self.team, values)
        except (OSError, ValueError) as error:
            messagebox.showerror('Taktik wechseln', str(error), parent=self.app.root)
            return False
        self.show(self.team)
        self.tactic_choice.set(name)
        self.app.refresh_review()
        self.app.status.set(f'Taktik „{name}“ übernommen. Mit „Speichern …“ exportieren.')
        return True

    def delete_tactic(self):
        name = self.tactic_choice.get()
        if not name or not messagebox.askyesno('Taktik löschen', f'Taktik „{name}“ löschen? Die Werte im Save bleiben.',
                                               parent=self.app.root):
            return False
        (self.tactic_folder/(name+'.json')).unlink(missing_ok=True)
        self.refresh_tactics()
        return True

    def reset(self):
        if self.team is None or self.app.busy or self.doc is None:
            return
        self.doc.reset_strategy(self.team)
        self.show(self.team)
        self.app.refresh_review()

    def set_busy(self, busy):
        enabled = not busy and self.editable()
        for field, (widget, variable, mark) in self.controls.items():
            widget.configure(state=('readonly' if strategy_mod.SETTINGS[field].choices is not None else 'normal')
                             if enabled else 'disabled')
        self.reset_button.configure(state='normal' if enabled else 'disabled')
        self.tactic_box.configure(state='readonly' if enabled else 'disabled')
        doc = self.doc
        readable = (not busy and doc is not None and self.team is not None and doc.strategies is not None
                    and self.team in doc.strategies.rows)
        self.save_button.configure(state='normal' if readable else 'disabled')
        self.delete_button.configure(state='normal' if not busy and self.tactic_names() else 'disabled')
