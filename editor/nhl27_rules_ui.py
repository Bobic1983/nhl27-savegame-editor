"""League tab "Gehaltsregeln": NHL salary floor, maximum player salary, salary cap on/off and amount (leaguestates, see nhl27_leaguerules)."""
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_leaguerules as rules_mod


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
        self.floor_button = ttk.Button(floor, text='Untergrenze vormerken', command=self.stage_floor)
        self.floor_button.pack(side='left', padx=(12, 0))
        ttk.Label(self.frame, wraplength=980, foreground='#9db3c4', text=(
            'Liegt ein Team zum Saisonstart unter der Untergrenze, erhöht das Spiel selbst Gehälter. Im Spiel bestätigt '
            '(Probe G1): 50 Mio. nach dem Wechseltag (05.06.) gesetzt hält über den Saisonstart, keine automatischen '
            'Erhöhungen. Am Wechseltag rechnet das Spiel die Grenzen neu: vorher gesetzt wird der Wert überschrieben (G2). '
            'Also jede Saison nach dem Wechseltag und vor dem Saisonstart setzen.')).pack(anchor='w', pady=(0, 12))

        salary = ttk.Frame(self.frame)
        salary.pack(fill='x', pady=(0, 2))
        self.salary_vars, self.salary_widgets = {}, []
        for rule, title in ((rules_mod.MINIMUM, 'Mindestgehalt'), (rules_mod.ROOKIE_MAX, 'Rookie-Höchstgehalt')):
            ttk.Label(salary, text=title, font=('Bahnschrift', 10, 'bold')).pack(side='left', padx=(0, 10))
            var = tk.StringVar()
            entry = ttk.Entry(salary, textvariable=var, width=8, justify='right')
            entry.pack(side='left', padx=(0, 4))
            ttk.Label(salary, text='Mio. $').pack(side='left', padx=(0, 24))
            self.salary_vars[rule.name] = var
            self.salary_widgets.append(entry)
        self.salary_button = ttk.Button(salary, text='Gehälter vormerken', command=self.stage_salaries)
        self.salary_button.pack(side='left')
        self.salary_widgets.append(self.salary_button)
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
        self.max_button = ttk.Button(maximum, text='Höchstgehalt vormerken', command=self.stage_maximum)
        self.max_button.pack(side='left', padx=(12, 0))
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
        self.cap_amount_button = ttk.Button(height, text='Obergrenze vormerken', command=self.stage_cap_amount)
        self.cap_amount_button.pack(side='left', padx=(12, 0))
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
        ttk.Label(self.frame, textvariable=self.note, wraplength=980).pack(anchor='w', pady=(8, 0))

    @property
    def doc(self):
        return self.app.document

    @property
    def rules(self):
        doc = self.doc
        return getattr(doc, 'league_rules', None) if doc is not None and getattr(self.app, 'is_nhl27', False) else None

    def load(self):
        rules = self.rules
        if rules is None:
            self.current.set('In diesem Save wurden die Ligaregeln (leaguestates) nicht eindeutig gefunden.'
                             if self.doc is not None else '')
            self.floor_text.set('')
            self.max_text.set('')
            self.max_note.set('')
            self.cap_text.set('')
            for var in self.salary_vars.values():
                var.set('')
            self.cap_on.set(-1)
        else:
            self.show()
        self.set_busy(self.app.busy)

    def show(self):
        rules, doc = self.rules, self.doc
        on = doc.league_value(rules_mod.SALARY_CAP_ON)
        floor = doc.league_value(rules_mod.FLOOR)
        cap = doc.league_value(rules_mod.CAP)
        effective = doc.league_effective()
        parts = [f'{name} {money(effective.get(t, rules.values[t]))} $' for t, name in rules_mod.SHOWN.items()]
        self.current.set('Im Save (NHL): ' + ' · '.join(parts) + f' · Gehaltsobergrenze {"an" if on else "aus"}.')
        self.floor_text.set(f'{floor/1_000_000:g}'.replace('.', ','))
        self.cap_on.set(on)
        self.cap_text.set(f'{cap/1_000_000:g}'.replace('.', ','))
        for rule in (rules_mod.MINIMUM, rules_mod.ROOKIE_MAX):
            self.salary_vars[rule.name].set(f'{doc.league_value(rule)/1_000_000:g}'.replace('.', ','))
        start = doc.league_value(rules_mod.MAX_START)
        same = rules_mod.next_maximum(rules, start, cap)
        self.max_text.set(f'{same/1_000_000:g}'.replace('.', ','))
        self.max_note.set(f'Startwert im Save {money(start)} $ → ab dem nächsten Wechsel {money(same)} $ bei gleicher '
                          f'Obergrenze, {money(rules_mod.next_maximum(rules, start, cap*11//10))} $ '
                          'bei 10 % höherer Obergrenze.')

    def floor_value(self, var=None):
        text = (var or self.floor_text).get().strip().replace(' ', '').replace(',', '.')
        try:
            return round(float(text)*1_000_000) if text else None
        except ValueError:
            return None

    def stage_maximum(self):
        if self.rules is None or self.app.busy:
            return False
        wanted = self.floor_value(self.max_text)
        if wanted is None:
            messagebox.showerror('Gehaltsregeln', 'Höchstgehalt in Mio. $ eingeben, z. B. 15.', parent=self.app.root)
            self.show()
            return False
        start = rules_mod.start_for_maximum(self.rules, wanted, self.doc.league_value(rules_mod.CAP))
        return self.stage(rules_mod.MAX_START, start, f'Höchstgehalt je Spieler vorgemerkt (Startwert {money(start)} $). '
                          'Wirkt ab dem nächsten Wechseltag.')

    def stage(self, rule, value, message):
        try:
            if value is None:
                raise ValueError('Untergrenze in Mio. $ eingeben, z. B. 50 oder 62,5.')
            self.doc.stage_league_rule(rule, value)
        except ValueError as error:
            messagebox.showerror('Gehaltsregeln', str(error), parent=self.app.root)
            self.show()
            return False
        self.show()
        self.note.set(message)
        self.app.status.set(message)
        self.app.refresh_review()
        return True

    def stage_floor(self):
        if self.rules is None or self.app.busy:
            return False
        value = self.floor_value()
        return self.stage(rules_mod.FLOOR, value, f'Gehaltsuntergrenze {money(value or 0)} $ vorgemerkt. '
                          'Der Paar-Export übernimmt sie.')

    def stage_salaries(self):
        """Stage minimum and rookie maximum together (order so that min <= rookie max holds in between)."""
        if self.rules is None or self.app.busy:
            return False
        values = {name: self.floor_value(var) for name, var in self.salary_vars.items()}
        if None in values.values():
            messagebox.showerror('Gehaltsregeln', 'Mindest- und Rookie-Höchstgehalt in Mio. $ eingeben, z. B. 0,9.',
                                 parent=self.app.root)
            self.show()
            return False
        lo, hi = rules_mod.MINIMUM, rules_mod.ROOKIE_MAX
        order = (hi, lo) if values[lo.name] > self.doc.league_value(hi) else (lo, hi)
        saved = dict(self.doc.pending)
        try:
            for rule in order:
                self.doc.stage_league_rule(rule, values[rule.name])
        except ValueError as error:
            self.doc._set_pending(saved)
            messagebox.showerror('Gehaltsregeln', str(error), parent=self.app.root)
            self.show()
            return False
        message = (f'Mindestgehalt {money(values[lo.name])} $ und Rookie-Höchstgehalt {money(values[hi.name])} $ '
                   'vorgemerkt. Der Paar-Export übernimmt sie.')
        self.show()
        self.note.set(message)
        self.app.status.set(message)
        self.app.refresh_review()
        return True

    def stage_cap_amount(self):
        if self.rules is None or self.app.busy:
            return False
        value = self.floor_value(self.cap_text)
        if value is None:
            messagebox.showerror('Gehaltsregeln', 'Obergrenze in Mio. $ eingeben, z. B. 120.', parent=self.app.root)
            self.show()
            return False
        if value != self.rules.values[31] and not messagebox.askyesno('Gehaltsregeln', (
                'Eine geänderte Obergrenze funktioniert nur mit dem Emulator des PC-Ports samt Patch CAP1. '
                'Ohne den Patch stürzt das Spiel am Wechseltag ab.\n\nTrotzdem vormerken?'), parent=self.app.root):
            self.show()
            return False
        return self.stage(rules_mod.CAP, value, f'Gehaltsobergrenze {money(value)} $ vorgemerkt '
                          '(nur mit CAP1-Patch). Der Paar-Export übernimmt sie.')

    def stage_cap(self):
        if self.rules is None or self.app.busy:
            return False
        on = int(self.cap_on.get())
        return self.stage(rules_mod.SALARY_CAP_ON, on, f'Gehaltsobergrenze {"an" if on else "aus"} vorgemerkt. '
                          'Der Paar-Export übernimmt das.')

    def reset(self):
        if self.rules is None or self.app.busy:
            return
        self.doc.reset_league_rules()
        self.show()
        self.note.set('Änderungen der Gehaltsregeln verworfen.')
        self.app.refresh_review()

    def set_busy(self, busy):
        state = 'normal' if not busy and self.rules is not None else 'disabled'
        for widget in (self.floor_entry, self.floor_button, self.max_entry, self.max_button, *self.cap_buttons,
                       self.cap_entry, self.cap_amount_button, *self.salary_widgets,
                       self.reset_button):
            widget.configure(state=state)
