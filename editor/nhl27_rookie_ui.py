"""League tab „Rookies“: make game-generated draft prospects believable, with a preview before staging."""
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_rookies as rookies


class RookiePage:
    HINT = ('Jahrgang wählen, dann „Vorschau anzeigen“. Geändert werden nur vom Spiel generierte Spieler '
            'und, falls angehakt, beim Porträt mitgelieferte Talente ohne Bild.')

    def __init__(self, app, parent):
        self.app = app
        self.preview = None      # (parameters, proposals)
        self.staged = set()
        self.seed = 0
        self.image = None
        self.frame = ttk.Frame(parent, padding=(0, 6, 0, 0))
        ttk.Label(self.frame, text='Liga · Rookies glaubwürdig machen', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        options = ttk.Frame(self.frame)
        options.pack(fill='x', pady=(6, 8))
        ttk.Label(options, text='Jahrgang (Draftjahr)', font=('Bahnschrift', 10, 'bold')).grid(row=0, column=0, sticky='w')
        self.year = tk.StringVar()
        self.year_box = ttk.Combobox(options, textvariable=self.year, state='readonly', width=24)
        self.year_box.grid(row=0, column=1, sticky='w', padx=(10, 0))
        self.year_box.bind('<<ComboboxSelected>>', lambda _: self.invalidate())
        self.portraits = tk.StringVar(value='33')
        self.names = tk.StringVar(value='600')   # whole class; 100 left the odd nations behind it (user, 23.12.2026)
        for row, (variable, title) in enumerate([(self.portraits, 'Porträts für die besten'),
                                                 (self.names, 'Nation und Geburtsort prüfen für die besten')], 1):
            ttk.Label(options, text=title).grid(row=row, column=0, sticky='w', pady=(4, 0))
            entry = ttk.Spinbox(options, from_=0, to=600, textvariable=variable, width=6, justify='right')
            entry.grid(row=row, column=1, sticky='w', padx=(10, 0), pady=(4, 0))
            variable.trace_add('write', lambda *_: self.invalidate())
            setattr(self, 'portraits_entry' if row == 1 else 'names_entry', entry)
        self.premade = tk.BooleanVar(value=True)
        self.premade_check = ttk.Checkbutton(options, variable=self.premade, command=self.invalidate,
                                             text='Auch mitgelieferte Talente ohne Bild: nur Porträt ergänzen')
        self.premade_check.grid(row=3, column=0, columnspan=3, sticky='w', pady=(4, 0))
        ttk.Label(options, text='Rang: gedraftet nach Runde/Pick, sonst nach Potential und GES.',
                  foreground='#9db3c4').grid(row=4, column=0, columnspan=3, sticky='w', pady=(4, 0))
        actions = ttk.Frame(self.frame)
        actions.pack(fill='x', pady=(0, 6))
        self.preview_button = ttk.Button(actions, text='Vorschau anzeigen', command=self.show_preview)
        self.preview_button.pack(side='left')
        self.reroll_button = ttk.Button(actions, text='Neu würfeln', command=self.reroll, state='disabled')
        self.reroll_button.pack(side='left', padx=6)
        self.apply_button = ttk.Button(actions, text='Rookies vormerken', command=self.apply, state='disabled')
        self.apply_button.pack(side='left')
        self.discard_button = ttk.Button(actions, text='Rookie-Änderungen verwerfen', command=self.discard)
        self.discard_button.pack(side='left', padx=6)
        self.summary = tk.StringVar(value=self.HINT)
        ttk.Label(self.frame, textvariable=self.summary, wraplength=980).pack(anchor='w', pady=(0, 6))
        body = ttk.Frame(self.frame)
        body.pack(fill='both', expand=True)
        side = ttk.Frame(body, width=270)
        side.pack(side='right', fill='y', padx=(10, 0))
        self.portrait_label = ttk.Label(side, text='Zeile wählen für Porträtvorschau', anchor='center', width=36)
        self.portrait_label.pack(anchor='n', pady=(4, 4))
        self.portrait_text = tk.StringVar()
        ttk.Label(side, textvariable=self.portrait_text, wraplength=260, justify='left').pack(anchor='w')
        table = ttk.Frame(body)
        table.pack(side='left', fill='both', expand=True)
        columns = [('rank', 'Rang', 50), ('name', 'Spieler', 190), ('nation', 'Nation', 190),
                   ('place', 'Geburtsort', 170), ('portrait', 'Porträt-ID', 85), ('note', 'Hinweis', 260)]
        self.table = ttk.Treeview(table, columns=[key for key, _, _ in columns], show='headings')
        for key, title, width in columns:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=40, anchor='e' if key in ('rank', 'portrait') else 'w',
                              stretch=key == 'note')
        bar = ttk.Scrollbar(table, orient='vertical', command=self.table.yview)
        bar.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.configure(yscrollcommand=bar.set)
        self.table.bind('<<TreeviewSelect>>', lambda _: self.show_portrait())
        ttk.Label(self.frame, wraplength=980, foreground='#9db3c4', text=(
            'Geändert werden nur vom Spiel generierte Spieler (kein Geburtsort, Porträt-ID ohne Spielbild). '
            'Echte und selbst erstellte Spieler bleiben unverändert. Mit der Option „mitgelieferte Talente“ bekommen '
            'vom Spiel mitgelieferte Draft-Talente ohne Spielbild nur ein freies Porträt (Name, Nation, Geburtsort '
            'bleiben; noch nicht spielbestätigt). Namen bleiben, die Nation wird nur bei klar '
            'unpassendem Namen, bei englischen Namen aus Nationen ohne eigene Namensliste (z. B. Dänemark, Polen) oder '
            'zu vielen Spielern aus kleinen osteuropäischen Nationen angepasst. '
            'Geburtsorte stammen von echten Spielern derselben Nation im Spielstand. Porträts kommen aus den jungen '
            'Prospect-Porträts des Spiels, die im Spielstand niemand verwendet, möglichst aus derselben Nation. '
            'Porträtzuweisung und Geburtsort sind spielbestätigt; die automatische Kombination noch nicht.')
                  ).pack(anchor='w', pady=(6, 0))

    # ----------------------------------------------------------------- state
    def load(self):
        self.preview = None
        self.staged = set()
        self.seed = 0
        self.table.delete(*self.table.get_children())
        self.apply_button.configure(state='disabled')
        self.reroll_button.configure(state='disabled')
        doc = self.app.document
        if doc is None or getattr(doc, 'version', None) != 'NHL 27':   # NHL 25 has no rookie data
            self.year_box.configure(values=())
            return
        years, counts = rookies.draft_classes(doc)
        labels = [f'{year} · {counts[year]} generiert' for year in years]
        self.year_box.configure(values=labels)
        self.year.set(labels[0] if labels else '')
        self.summary.set(self.HINT if labels else 'Im Spielstand gibt es keine generierten Spieler ohne Geburtsort und Porträt.')

    def set_busy(self, busy):
        state = 'disabled' if busy else 'normal'
        for widget in (self.preview_button, self.discard_button, self.portraits_entry, self.names_entry,
                       self.premade_check):
            widget.configure(state=state)
        self.year_box.configure(state='disabled' if busy else 'readonly')
        if busy:
            self.apply_button.configure(state='disabled')
            self.reroll_button.configure(state='disabled')

    def parameters(self):
        try:
            year = int(self.year.get().split(' ')[0])
            portraits, names = int(self.portraits.get()), int(self.names.get())
        except ValueError:
            return None
        # 600 covers a whole draft class (about 500 players in 2027, user 10.11.2026).
        if not (0 <= portraits <= 600 and 0 <= names <= 600):
            return None
        return year, portraits, names, bool(self.premade.get())

    def invalidate(self):
        if self.preview is not None and self.preview[0][:4] != self.parameters():
            self.apply_button.configure(state='disabled')
            self.summary.set('Einstellungen geändert: bitte Vorschau neu anzeigen.')

    # --------------------------------------------------------------- preview
    def show_preview(self):
        doc = self.app.document
        parameters = self.parameters()
        if doc is None:
            return
        if parameters is None:
            message = 'Jahrgang wählen und Anzahlen als ganze Zahlen von 0 bis 600 eingeben.'
            self.summary.set(message)
            messagebox.showerror('Vorschau nicht möglich', message, parent=self.app.root)
            return
        year, portraits, names, premade = parameters
        proposals = rookies.plan(doc, year, portraits=portraits, names=names, seed=self.seed, premade=premade)
        self.preview = ((year, portraits, names, premade, self.seed), proposals)
        self.fill(doc, proposals)
        self.apply_button.configure(state='normal' if proposals else 'disabled')
        self.reroll_button.configure(state='normal' if proposals else 'disabled')

    def reroll(self):
        self.seed += 1
        self.show_preview()

    def fill(self, doc, proposals):
        choices = doc.field_for(next(iter(doc.players)), 'nationality').choices
        self.table.delete(*self.table.get_children())
        nations = portraits = places = premade = 0
        for proposal in proposals:
            premade += getattr(proposal, 'premade', False)
            values = doc.values(proposal.offset)
            if 'nationality' in proposal.values:
                nation = f"{choices.get(proposal.before['nationality'])} → {choices.get(proposal.values['nationality'])}"
                nations += 1
            else:
                nation = choices.get(values['nationality'], str(values['nationality']))
            places += 'birthplace' in proposal.values
            portraits += 'portrait_id' in proposal.values
            self.table.insert('', 'end', iid=str(proposal.offset), values=(
                proposal.rank, proposal.name, nation, proposal.values.get('birthplace', values['birthplace'] or '—'),
                proposal.values.get('portrait_id', '—'), '; '.join(proposal.reasons)))
        if proposals:
            self.summary.set(f'{len(proposals)-premade} generierte Spieler · {premade} mitgelieferte Talente ohne Bild · '
                             f'{portraits} Porträts · {nations} Nationen · '
                             f'{places} Geburtsorte. „Neu würfeln“ wählt andere Porträts und Orte. Noch nichts vorgemerkt.')
        else:
            self.summary.set('In diesem Bereich gibt es keine generierten Spieler ohne Porträt bzw. Geburtsort.')
        self.show_portrait()

    def show_portrait(self):
        selected = self.table.selection()
        self.image = None
        self.portrait_label.configure(image='', text='Zeile wählen für Porträtvorschau')
        self.portrait_text.set('')
        if not selected or self.preview is None:
            return
        offset = int(selected[0])
        proposal = next((p for p in self.preview[1] if p.offset == offset), None)
        if proposal is None or 'portrait_id' not in proposal.values:
            self.portrait_label.configure(text='Kein neues Porträt für diesen Spieler')
            return
        path = self.app.portrait_folder/f"{proposal.values['portrait_id']}.png"
        try:
            from PIL import Image, ImageTk
            with Image.open(path) as image:
                image = image.convert('RGBA')
                image.thumbnail((256, 170), Image.Resampling.LANCZOS)
                self.image = ImageTk.PhotoImage(image, master=self.frame)
            self.portrait_label.configure(image=self.image, text='')
        except (OSError, ValueError, tk.TclError, ImportError):
            self.portrait_label.configure(text='Porträtbild nicht lesbar')
        self.portrait_text.set(f"{proposal.name}\nPorträt-ID {proposal.values['portrait_id']}")

    # ----------------------------------------------------------------- stage
    def apply(self):
        doc = self.app.document
        if self.preview is None or self.preview[0][:4] != self.parameters():
            self.invalidate()
            return
        try:
            offsets = rookies.stage(doc, self.preview[1])
        except ValueError as error:
            messagebox.showerror('Nicht vorgemerkt', str(error), parent=self.app.root)
            return
        self.staged |= offsets
        self.apply_button.configure(state='disabled')
        self.reroll_button.configure(state='disabled')
        self.summary.set(f'{len(offsets)} Rookies vorgemerkt. Mit „Speichern“ als neues DATA/INDEX-Paar exportieren.')
        self.app.status.set(self.summary.get())
        self.app.refresh_review();self.app.filter_players()

    def discard(self):
        doc = self.app.document
        if doc is None:
            return
        if not self.staged:
            self.summary.set('Keine Rookie-Änderungen vorgemerkt.')
            return
        keys = {'nationality', 'birthplace', 'portrait_id', 'portrait_flag'}
        pending = {key: value for key, value in doc.pending.items()
                   if not (key[0] in self.staged and key[1] in keys)}
        try:
            doc._set_pending(pending)
        except ValueError as error:
            messagebox.showerror('Nicht verworfen', str(error), parent=self.app.root)
            return
        self.staged = set()
        self.preview = None
        self.apply_button.configure(state='disabled')
        self.reroll_button.configure(state='disabled')
        self.summary.set('Vorgemerkte Rookie-Änderungen verworfen.')
        self.app.refresh_review();self.app.filter_players()
