"""League tab "Gehaltsregeln": NHL salary floor, maximum player salary, salary cap on/off and amount (leaguestates, see nhl27_leaguerules).

23.12.2026 (user request): typed values count at once, without a button. Only the amount of the cap waits until its field is
left, because it asks a question first.
"""
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_leaguerules as rules_mod
from nhl27_theme import MUTED


def money(value):
    return f'{value:,}'.replace(',', '.')


class RulesPage:
    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent, padding=(0, 6, 0, 0))
        ttk.Label(self.frame, text='Liga · Gehaltsregeln', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        self.current = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.current, wraplength=980).pack(anchor='w', pady=(4, 10))

        floor = ttk.Frame(self.frame)
        floor.pack(fill='x', pady=(0, 2))
        ttk.Label(floor, text='Gehaltsuntergrenze', font=('Bahnschrift', 10, 'bold')).pack(side='left')
        self.floor_text = tk.StringVar()
        self.floor_entry = ttk.Entry(floor, textvariable=self.floor_text, width=8, justify='right')
        self.floor_entry.pack(side='left', padx=(10, 4))
        ttk.Label(floor, text='Mio. $  (z. B. 50 oder 62,5)').pack(side='left')
        ttk.Label(self.frame, wraplength=980, foreground='#9db3c4', text=(
            'Liegt ein Team zum Saisonstart unter der Untergrenze, erhöht das Spiel selbst Gehälter. Im Spiel bestätigt '
            '(Probe G1): 50 Mio. nach dem Wechseltag (05.06.) gesetzt hält über den Saisonstart, keine automatischen '
            'Erhöhungen. Am Wechseltag rechnet das Spiel die Grenzen neu: vorher gesetzt wird der Wert überschrieben (G2). '
            'Also jede Saison nach dem Wechseltag und vor dem Saisonstart setzen.')).pack(anchor='w', pady=(0, 12))

        salary = ttk.Frame(self.frame)
        salary.pack(fill='x', pady=(0, 2))
        self.salary_vars, salary_entries = {}, {}
        for rule, title in ((rules_mod.MINIMUM, 'Mindestgehalt'), (rules_mod.ROOKIE_MAX, 'Rookie-Höchstgehalt')):
            ttk.Label(salary, text=title, font=('Bahnschrift', 10, 'bold')).pack(side='left', padx=(0, 10))
            var = tk.StringVar()
            entry = ttk.Entry(salary, textvariable=var, width=8, justify='right')
            entry.pack(side='left', padx=(0, 4))
            ttk.Label(salary, text='Mio. $').pack(side='left', padx=(0, 24))
            self.salary_vars[rule.name] = var
            salary_entries[rule.name] = entry
        ttk.Label(self.frame, wraplength=980, foreground='#9db3c4', text=(
            'Mindest- und Rookie-Höchstgehalt hebt das Spiel am Wechseltag (05.06.) nach einer festen Tabelle an '
            '(z. B. 0,85 → 0,90 Mio. und 1,025 → 1,075 Mio.), unabhängig von der Obergrenze. Wie die Untergrenze also '
            'nach dem Wechseltag setzen; gilt bis zum nächsten Wechsel. Schritte 25.000 $. Im Spiel bestätigt (Proben M1/M2).')
                  ).pack(anchor='w', pady=(0, 12))

        maximum = ttk.Frame(self.frame)
        maximum.pack(fill='x', pady=(0, 2))
        ttk.Label(maximum, text='Höchstgehalt je Spieler', font=('Bahnschrift', 10, 'bold')).pack(side='left')
        self.max_text = tk.StringVar()
        self.max_entry = ttk.Entry(maximum, textvariable=self.max_text, width=8, justify='right')
        self.max_entry.pack(side='left', padx=(10, 4))
        ttk.Label(maximum, text='Mio. $  (z. B. 15)').pack(side='left')
        self.max_note = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.max_note, wraplength=980).pack(anchor='w', pady=(0, 2))
        ttk.Label(self.frame, wraplength=980, foreground='#9db3c4', text=(
            'Wirkt ab dem nächsten Wechseltag: Das Spiel setzt dann Höchstgehalt = Startwert × neue Obergrenze ÷ '
            'Start-Obergrenze (abgerundet auf 10.000 $). Der Editor schreibt den Startwert so, dass bei gleicher Obergrenze '
            'genau dein Wert herauskommt; steigt die Obergrenze, steigt das Höchstgehalt im selben Verhältnis mit. Im Spiel '
            'bestätigt (Probe G5): Startwert 13,9 Mio. ergab 15,03 Mio. bei 104 → 112,5 Mio. Bestehende Verträge ändert das '
            'nicht; dafür gibt es „Spielergehälter“.')).pack(anchor='w', pady=(0, 12))

        cap = ttk.Frame(self.frame)
        cap.pack(fill='x', pady=(0, 2))
        # On/off switch like the section switch at the top (user 15.12.2026: "Schalter an/aus, kein Häkchen").
        ttk.Label(cap, text='Gehaltsobergrenze', font=('Bahnschrift', 10, 'bold')).pack(side='left', padx=(0, 10))
        self.cap_on = tk.IntVar()
        self.cap_buttons = []
        for value, title in ((1, 'An'), (0, 'Aus')):
            button = ttk.Radiobutton(cap, text=title, value=value, variable=self.cap_on, command=self.stage_cap,
                                     style='Section.TRadiobutton', width=5)
            button.pack(side='left', padx=(0, 4))
            self.cap_buttons.append(button)
        ttk.Label(self.frame, wraplength=980, foreground='#9db3c4', text=(
            'Aus = keine Ober- und keine Untergrenze für alle NHL-Teams (Anzeige im Spiel „N/V“). Das Spiel bietet den '
            'Schalter nur vor dem Franchise-Start an; Zuordnung aus zwei neu angelegten Franchises. Im laufenden Franchise '
            'ausgeschaltet im Spiel bestätigt: lädt, Anzeige „N/V“, NHL lebt (S1), Wechseltag ohne Popup und ohne Absturz (S2). '
            'Saisonstart damit noch nicht getestet.')).pack(anchor='w', pady=(0, 12))

        # Cap amount: only with the local CAP1 release file (hidden in the public release, see nhl27_leaguerules).
        height = ttk.Frame(self.frame)
        if rules_mod.CAP_AMOUNT_ENABLED:
            height.pack(fill='x', pady=(0, 2))
        ttk.Label(height, text='Höhe der Obergrenze', font=('Bahnschrift', 10, 'bold')).pack(side='left')
        self.cap_text = tk.StringVar()
        self.cap_entry = ttk.Entry(height, textvariable=self.cap_text, width=8, justify='right')
        self.cap_entry.pack(side='left', padx=(10, 4))
        ttk.Label(height, text='Mio. $  (z. B. 120)').pack(side='left')
        warning = ttk.Label(self.frame, wraplength=980, foreground='#e0a040', text=(
            'NUR mit dem Emulator des PC-Ports samt Patch CAP1. Ohne CAP1, im offiziellen RC3/Faceoff und auf der '
            'Konsole stürzt das Spiel mit geänderter Obergrenze am Wechseltag (05.06.) ab (G3).'))
        tested = ttk.Label(self.frame, wraplength=980, foreground='#9db3c4', text=(
            'Im Spiel bestätigt (G3 + CAP1): 120 Mio. am Tag vor dem Wechsel gesetzt, Popup zeigt 120 Mio., Höchstgehalt '
            'je Profi wächst mit (24 Mio.), über den Saisonstart, NHL lebt. Andere Werte und andere Zeitpunkte sind nicht '
            'getestet.'))
        if rules_mod.CAP_AMOUNT_ENABLED:
            warning.pack(anchor='w')
            tested.pack(anchor='w', pady=(0, 12))

        actions = ttk.Frame(self.frame)
        actions.pack(fill='x')
        self.reset_button = ttk.Button(actions, text='Änderungen der Gehaltsregeln verwerfen', command=self.reset)
        self.reset_button.pack(side='left')
        self.note = tk.StringVar()
        self.note_label = ttk.Label(self.frame, textvariable=self.note, wraplength=980, justify='left')
        self.note_label.pack(anchor='w', pady=(8, 0))

        self.inputs = {'floor': (self.floor_text, self.floor_entry), 'max': (self.max_text, self.max_entry),
                       'cap': (self.cap_text, self.cap_entry),
                       **{name: (var, salary_entries[name]) for name, var in self.salary_vars.items()}}
        self.shown = {}         # texts as last shown or taken over
        self.loading = False    # the page fills its own inputs
        self.asking = False     # the question about the cap amount is open
        self.apply_job = None   # after() job that takes the inputs over
        for variable, entry in self.inputs.values():
            variable.trace_add('write', self.schedule_apply)
            for event in ('<FocusOut>', '<Return>', '<KP_Enter>'):
                entry.bind(event, lambda _event: self.frame.after_idle(self.left), add='+')

    @property
    def doc(self):
        return self.app.document

    @property
    def rules(self):
        doc = self.doc
        return getattr(doc, 'league_rules', None) if doc is not None and getattr(self.app, 'is_nhl27', False) else None

    def load(self):
        self.cancel_apply()
        if self.rules is None:
            self.current.set('In diesem Save wurden die Ligaregeln (leaguestates) nicht eindeutig gefunden.'
                             if self.doc is not None else '')
            self.max_note.set('')
            self.show_texts({name: '' for name in self.inputs})
            self.cap_on.set(-1)
        else:
            self.show()
        self.show_note('')
        self.set_busy(self.app.busy)

    def show_texts(self, texts):
        """Fill inputs without counting that as typing."""
        self.loading = True
        try:
            for name, text in texts.items():
                self.inputs[name][0].set(text)
                self.shown[name] = text
        finally:
            self.loading = False

    def show(self, keep=()):
        """Everything as it counts now; the inputs in keep stay as typed."""
        rules, doc = self.rules, self.doc
        on = doc.league_value(rules_mod.SALARY_CAP_ON)
        cap = doc.league_value(rules_mod.CAP)
        effective = doc.league_effective()
        parts = [f'{name} {money(effective.get(t, rules.values[t]))} $' for t, name in rules_mod.SHOWN.items()]
        self.current.set('Im Save (NHL): ' + ' · '.join(parts) + f' · Gehaltsobergrenze {"an" if on else "aus"}.')
        self.cap_on.set(on)
        start = doc.league_value(rules_mod.MAX_START)
        same = rules_mod.next_maximum(rules, start, cap)
        amounts = {'floor': doc.league_value(rules_mod.FLOOR), 'max': same, 'cap': cap,
                   **{rule.name: doc.league_value(rule) for rule in (rules_mod.MINIMUM, rules_mod.ROOKIE_MAX)}}
        self.show_texts({name: f'{amount/1_000_000:g}'.replace('.', ',') for name, amount in amounts.items() if name not in keep})
        self.max_note.set(f'Startwert im Save {money(start)} $ → ab dem nächsten Wechsel {money(same)} $ bei gleicher '
                          f'Obergrenze, {money(rules_mod.next_maximum(rules, start, cap*11//10))} $ '
                          'bei 10 % höherer Obergrenze.')

    def show_note(self, text, warning=False):
        self.note.set(text)
        self.note_label.configure(foreground='#ffb067' if warning else MUTED)

    # ------------------------------------------------------------------ inputs count at once
    @staticmethod
    def millions(variable):
        """Dollars of an input in Mio. $; None when it is not a number."""
        try:
            return round(float(variable.get().strip().replace(' ', '').replace(',', '.'))*1_000_000)
        except (ValueError, OverflowError):
            return None

    def take_floor(self):
        value = self.millions(self.floor_text)
        if value is None:
            raise ValueError('Untergrenze in Mio. $ eingeben, z. B. 50 oder 62,5.')
        self.doc.stage_league_rule(rules_mod.FLOOR, value)
        return f'Gehaltsuntergrenze {money(value)} $ übernommen.'

    def take_salaries(self):
        """Minimum and rookie maximum together (order so that min <= rookie max holds in between)."""
        lo, hi = rules_mod.MINIMUM, rules_mod.ROOKIE_MAX
        values = {name: self.millions(var) for name, var in self.salary_vars.items()}
        if None in values.values():
            raise ValueError('Mindest- und Rookie-Höchstgehalt in Mio. $ eingeben, z. B. 0,9.')
        saved = dict(self.doc.pending)
        try:
            for rule in (hi, lo) if values[lo.name] > self.doc.league_value(hi) else (lo, hi):
                self.doc.stage_league_rule(rule, values[rule.name])
        except ValueError:
            self.doc._set_pending(saved)
            raise
        return f'Mindestgehalt {money(values[lo.name])} $ und Rookie-Höchstgehalt {money(values[hi.name])} $ übernommen.'

    def take_maximum(self):
        wanted = self.millions(self.max_text)
        if wanted is None:
            raise ValueError('Höchstgehalt in Mio. $ eingeben, z. B. 15.')
        start = rules_mod.start_for_maximum(self.rules, wanted, self.doc.league_value(rules_mod.CAP))
        self.doc.stage_league_rule(rules_mod.MAX_START, start)
        return f'Höchstgehalt je Spieler übernommen (Startwert {money(start)} $). Wirkt ab dem nächsten Wechseltag.'

    def take_cap_amount(self):
        """Empty result: the user does not want the changed cap, the old amount is back."""
        value = self.millions(self.cap_text)
        if value is None:
            raise ValueError('Obergrenze in Mio. $ eingeben, z. B. 120.')
        if value != self.rules.values[31]:
            self.asking = True
            try:
                wanted = messagebox.askyesno('Gehaltsregeln', (
                    'Eine geänderte Obergrenze funktioniert nur mit dem Emulator des PC-Ports samt Patch CAP1. '
                    'Ohne den Patch stürzt das Spiel am Wechseltag ab.\n\nTrotzdem ändern?'), parent=self.app.root)
            finally:
                self.asking = False
            if not wanted:
                self.show_texts({'cap': self.shown['cap']})
                return ''
        self.doc.stage_league_rule(rules_mod.CAP, value)
        return f'Gehaltsobergrenze {money(value)} $ übernommen (nur mit CAP1-Patch).'

    def stage(self, take):
        """Take one input over; a value that does not fit is explained and put back."""
        if self.rules is None or self.app.busy:
            return False
        self.cancel_apply()
        try:
            message = take()
        except ValueError as error:
            messagebox.showerror('Gehaltsregeln', str(error), parent=self.app.root)
            self.show()
            return False
        if message:
            self.show()
            self.taken(message)
        return bool(message)

    def taken(self, message):
        self.show_note(message)
        self.app.status.set(message)
        self.app.refresh_review()

    def stage_floor(self):
        return self.stage(self.take_floor)

    def stage_salaries(self):
        return self.stage(self.take_salaries)

    def stage_maximum(self):
        return self.stage(self.take_maximum)

    def stage_cap_amount(self):
        return self.stage(self.take_cap_amount)

    def stage_cap(self):
        def take():
            on = int(self.cap_on.get())
            self.doc.stage_league_rule(rules_mod.SALARY_CAP_ON, on)
            return f'Gehaltsobergrenze {"eingeschaltet" if on else "ausgeschaltet"}.'
        # Typed values first: the page is drawn again afterwards.
        self.apply_inputs()
        return self.stage(take)

    def schedule_apply(self, *_):
        if self.loading or self.app.busy or self.rules is None:
            return
        self.cancel_apply()
        self.apply_job = self.app.root.after(self.app.APPLY_DELAY, self.apply_inputs)

    def cancel_apply(self):
        if self.apply_job is not None:
            self.app.root.after_cancel(self.apply_job)
            self.apply_job = None

    def left(self):
        """A field was left or Return was pressed. Nothing to do while another program is used."""
        if str(self.app.root.tk.call('focus')):
            self.apply_inputs(leaving=True)

    def apply_inputs(self, leaving=False):
        """Take over every input that fits; returns the reasons for those that do not, their texts stay.
        leaving: also show the inputs the way they are stored and take the amount of the cap over."""
        self.cancel_apply()
        if self.rules is None or self.app.busy or self.asking:
            return []
        changed = [name for name, (variable, _) in self.inputs.items() if variable.get() != self.shown.get(name)]
        steps = [(('floor',), self.take_floor), (tuple(self.salary_vars), self.take_salaries), (('max',), self.take_maximum)]
        if leaving:
            steps.append((('cap',), self.take_cap_amount))
        done, messages, errors = [], [], []
        for names, take in steps:
            if set(names) & set(changed):
                try:
                    messages.append(take())
                    done += names
                except ValueError as error:
                    errors.append(str(error))
        if messages:
            # While typing the text stays as it is ("62," must not turn into "62").
            self.show(keep=[name for name in changed if not leaving or name not in done])
            for name in done:
                self.shown[name] = self.inputs[name][0].get()
        messages = [message for message in messages if message]
        if messages:
            self.taken(' · '.join(messages))
        if errors:
            self.show_note('Noch nicht übernommen: ' + ' '.join(errors), warning=True)
        elif 'cap' in changed and not leaving:
            self.show_note('Höhe der Obergrenze: mit Enter bestätigen, dann fragt der Editor nach.', warning=True)
        elif not messages:
            self.show_note('')
        return errors

    def stage_inputs(self):
        """Before another section is opened or the save is written: False (after a message) if an input does not fit."""
        errors = self.apply_inputs(leaving=True)
        if errors:
            messagebox.showerror('Gehaltsregeln', '\n'.join(errors), parent=self.app.root)
        return not errors

    def reset(self):
        if self.rules is None or self.app.busy:
            return
        self.cancel_apply()
        self.doc.reset_league_rules()
        self.show()
        self.show_note('Änderungen der Gehaltsregeln verworfen.')
        self.app.refresh_review()

    def set_busy(self, busy):
        state = 'normal' if not busy and self.rules is not None else 'disabled'
        for widget in (*(entry for _, entry in self.inputs.values()), *self.cap_buttons, self.reset_button):
            widget.configure(state=state)
