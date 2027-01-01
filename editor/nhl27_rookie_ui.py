"""League tab „Rookies“: make game-generated draft prospects believable, with a preview before staging."""
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_rookies as rookies


class RookiePage:
    HINT = ('Jahrgang wählen, dann „Vorschau anzeigen“. Geändert werden nur vom Spiel generierte Spieler '
            'und, falls angehakt, beim Porträt mitgelieferte Talente ohne Bild.')
    NOTHING = 'Im Spielstand gibt es keine generierten Spieler ohne Geburtsort und Porträt und keine Talente ohne Bild.'

    def __init__(self, app, parent):
        self.app = app
        self.preview = None      # (parameters, proposals)
        self.staged = set()
        self.seed = 0
        self.missing = {}        # draft year -> shipped prospects without a picture
        self.image = None
        self.frame = ttk.Frame(parent, padding=(0, 6, 0, 0))
        ttk.Label(self.frame, text='Liga · Rookies glaubwürdig machen', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        options = ttk.Frame(self.frame)
        options.pack(fill='x', pady=(6, 8))
        ttk.Label(options, text='Jahrgang (Draftjahr)', font=('Bahnschrift', 10, 'bold')).grid(row=0, column=0, sticky='w')
        self.year = tk.StringVar()
        self.year_box = ttk.Combobox(options, textvariable=self.year, state='readonly', width=42)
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
        self.apply_button = ttk.Button(actions, text='Rookies ändern', command=self.apply, state='disabled')
        self.apply_button.pack(side='left')
        self.discard_button = ttk.Button(actions, text='Rookie-Änderungen verwerfen', command=self.discard)
        self.discard_button.pack(side='left', padx=6)
        self.silhouette_button = ttk.Button(actions, text='Fehlende Bilder: graue Silhouette', command=self.silhouettes)
        self.silhouette_button.pack(side='left', padx=(18, 0))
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
            'Porträtzuweisung und Geburtsort sind spielbestätigt; die automatische Kombination noch nicht. '
            '„Fehlende Bilder“ gilt für die ganze Liga: Manche Spieler haben ab Werk ein eingeschaltetes Porträt, zu dem es kein Bild gibt.')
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
        generated, counts = rookies.draft_classes(doc)
        self.missing = rookies.classes_without_pictures(doc)
        years = sorted({*generated, *self.missing}, reverse=True)
        labels = {year: f'{year} · {counts[year]} generiert · {self.missing[year]} ohne Bild' for year in years}
        self.year_box.configure(values=list(labels.values()))
        # First the newest class with generated players, otherwise the one of the next draft.
        today = getattr(doc, 'game_date', None)
        draft = today.year+(today.month > 6) if today else None
        first = generated[0] if generated else draft if draft in labels else years[0] if years else None
        self.year.set(labels.get(first, ''))
        self.summary.set(self.HINT if labels else self.NOTHING)

    def set_busy(self, busy):
        state = 'disabled' if busy else 'normal'
        for widget in (self.preview_button, self.discard_button, self.portraits_entry, self.names_entry,
                       self.premade_check, self.silhouette_button):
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
        if not self.year_box.cget('values'):
            self.summary.set(self.NOTHING)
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
                             f'{places} Geburtsorte. „Neu würfeln“ wählt andere Porträts und Orte. Noch nichts geändert.')
        elif self.preview[0][3] and self.missing.get(self.preview[0][0]):
            self.summary.set(f'Unter den besten {self.preview[0][1]} gibt es nichts zu ändern. In diesem Jahrgang haben noch '
                             f'{self.missing[self.preview[0][0]]} Talente kein Bild: „Porträts für die besten“ höher stellen, höchstens 600.')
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
        image = self.app.images.open('portrait', proposal.values['portrait_id'])
        try:
            from PIL import Image, ImageTk
            if image is None:
                raise ValueError('kein Bild')
            image.thumbnail((256, 170), Image.Resampling.LANCZOS)
            self.image = ImageTk.PhotoImage(image, master=self.frame)
            self.portrait_label.configure(image=self.image, text='')
        except (ValueError, tk.TclError, ImportError):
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
            messagebox.showerror('Nicht übernommen', str(error), parent=self.app.root)
            return
        self.staged |= offsets
        self.apply_button.configure(state='disabled')
        self.reroll_button.configure(state='disabled')
        self.summary.set(f'{len(offsets)} Rookies geändert. Mit „Speichern …“ exportieren.')
        self.app.status.set(self.summary.get())
        self.app.refresh_review()

    def silhouettes(self):
        """Portraits that are on without a picture in the game, in the whole league (user wish 01.01.2027)."""
        doc = self.app.document
        if doc is None or getattr(doc, 'version', None) != 'NHL 27':
            return
        try:
            offsets = rookies.show_silhouettes(doc, rookies.faceless(doc, self.app.images.numbers('portrait')))
        except ValueError as error:
            messagebox.showerror('Nicht übernommen', str(error), parent=self.app.root)
            return
        if not offsets:
            self.summary.set('Zu jedem eingeschalteten Porträt gibt es ein Bild.')
            return
        self.staged |= offsets
        self.invalidate()
        self.summary.set(f'Bei {len(offsets)} Spielern ohne Bild im Spiel ist das Porträt jetzt ausgeschaltet. Das Spiel sollte dann die graue '
                         'Silhouette zeigen (noch nicht spielbestätigt). Mit „Speichern …“ exportieren.')
        self.app.status.set(self.summary.get())
        self.app.refresh_review()

    def discard(self):
        doc = self.app.document
        if doc is None:
            return
        if not self.staged:
            self.summary.set('Es gibt keine Rookie-Änderungen.')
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
        self.summary.set('Rookie-Änderungen verworfen.')
        self.app.refresh_review()
