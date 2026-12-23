"""Team page section "Mitarbeiter": coaches of a team and its farm team, scouts of the user's organisation.

Values are shown as in the game (EP, $). Double-click a salary, skill or scout grade to stage a new value.
Salary, coach skills and scout grade game-confirmed by probes M1-M4 (04./05.12.2026, several days simulated).
Scout card dialog (05.12.): assigned region, region knowledge and evaluation skills, NOT game-confirmed yet.
"""
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_staff as staff_mod
from nhl27_team_records import farm_link


def money(value):
    return f'{value:,}'.replace(',', '.')


COACH_COLUMNS = [('name', 'Coach', 170), ('team', 'Team', 150), ('role', 'Rolle', 120), ('focus', 'Schwerpunkt', 95),
                 ('grade', 'Gesamt', 65),
                 ('age', 'Alter', 50), ('years', 'Jahre', 50), ('salary', 'Gehalt ($)', 95)] + [
                (f'skill.{k}', staff_mod.SKILL_LABELS[k], 95) for k in staff_mod.SKILLS]
SCOUT_COLUMNS = [('name', 'Scout', 170), ('type', 'Typ', 80), ('age', 'Alter', 50), ('years', 'Jahre', 50),
                 ('salary', 'Gehalt ($)', 95), ('grade', 'Gesamt', 80), ('region', 'Eingesetzt', 140), ('re', 'RE', 50)]
GRADE_CHOICES = [f'{letter} ({value})' for value, letter in staff_mod.GRADE_LETTERS.items()]
# Region card layout of the game: (heading, region indices).
REGION_CARD = (('NHL', (0, 1, 2, 3)), ('AHL', (4, 5, 6, 7)), ('CHL', (8, 9, 10)), ('Nordisch', (18, 19, 20)),
               ('USA', (11, 12, 13)), ('Europa', (14, 15, 16, 17)), ('Russland', (21, 22)))


def grade_value(text):
    return int(text.rsplit('(', 1)[1].rstrip(')'))


class StaffSection:
    def __init__(self, app, parent):
        self.app = app
        self.team = None
        self.cell_editor = None
        self.frame = ttk.Frame(parent, padding=(10, 10, 10, 4))
        ttk.Label(self.frame, text='Doppelklick auf Schwerpunkt, Gesamt, Alter, Jahre, Gehalt oder Fähigkeit ändert den Wert (Werte wie '
                  'im Spiel angezeigt, Fähigkeiten in EP). Gehalt, Coach-Fähigkeiten und Scout-Gesamtnote sind im Spiel '
                  'bestätigt (Proben M1–M4). Doppelklick auf einen Coach-Namen benennt um; Doppelklick auf Scout-Name oder '
                  'Region öffnet die Scout-Karte (Name, Region, Regionskenntnis, Bewertungsfähigkeiten). Alter, Jahre, Namen '
                  'und Scout-Karte sowie Coach-Gesamtnote: Spieltest offen. * = vorgemerkt.',
                  wraplength=1000).pack(anchor='w', pady=(0, 6))
        bar = ttk.Frame(self.frame)
        bar.pack(side='bottom', fill='x', pady=(6, 0))
        self.reset_button = ttk.Button(bar, text='Mitarbeiter dieses Teams zurücksetzen', command=self.reset)
        self.reset_button.pack(side='left')
        self.totals = tk.StringVar()
        ttk.Label(bar, textvariable=self.totals).pack(side='left', padx=12)
        ttk.Label(self.frame, text='COACHES', font=('Bahnschrift', 10, 'bold')).pack(anchor='w')
        self.coaches = self._table(COACH_COLUMNS, 8)
        ttk.Label(self.frame, text='SCOUTS DER ORGANISATION', font=('Bahnschrift', 10, 'bold')).pack(anchor='w', pady=(10, 0))
        self.scout_note = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.scout_note, wraplength=1000).pack(anchor='w')
        self.scouts = self._table(SCOUT_COLUMNS, 10)
        self.coaches.bind('<Double-1>', lambda event: self.begin_edit(event, 'coach'))
        self.scouts.bind('<Double-1>', lambda event: self.begin_edit(event, 'scout'))

    def _table(self, columns, height):
        holder = ttk.Frame(self.frame)
        holder.pack(fill='both', expand=True, pady=(4, 0))
        tree = ttk.Treeview(holder, columns=tuple(c[0] for c in columns), show='headings', selectmode='browse', height=height)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=40, stretch=key == 'name')
        bar = ttk.Scrollbar(holder, orient='vertical', command=tree.yview)
        bar.pack(side='right', fill='y')
        tree.pack(fill='both', expand=True)
        tree.configure(yscrollcommand=bar.set)
        tree.columns_spec = columns
        return tree

    @property
    def doc(self):
        return self.app.document

    def show(self, team):
        self.close_editor()
        self.team = team
        doc = self.doc
        for tree in (self.coaches, self.scouts):
            tree.delete(*tree.get_children())
        if doc is None or team is None:
            return
        staff = doc.staff
        farm = farm_link(doc, team)[0]
        teams = [t for t in (team, farm) if t is not None]
        shown = sorted((c for c in staff.coaches.values() if c.team in teams), key=lambda c: (teams.index(c.team), c.role))
        for coach in shown:
            self.coaches.insert('', 'end', iid=f'c{coach.id}', values=self.coach_row(coach))
        record = doc.team_records.get(team)
        own = record is not None and record.custom and record.league == 0
        if own and staff.scouts:
            for scout in sorted(staff.scouts.values(), key=lambda s: (-self.value('scout', s.id, 'grade'), s.last)):
                self.scouts.insert('', 'end', iid=f's{scout.id}', values=self.scout_row(scout))
            self.scout_note.set('Die Scout-Tabelle steht im Save nur einmal (deine Organisation). RE = Regionskenntnis '
                                'in der eingesetzten Region (wie im Spiel).')
        else:
            self.scout_note.set('Scouts werden beim erstellten NHL-Team angezeigt (im Save nur für deine Organisation vorhanden).'
                                if staff.scouts else 'In diesem Save wurde keine eindeutige Scout-Tabelle gefunden.')
        if not staff.coaches:
            self.totals.set('In diesem Save wurde keine eindeutige Coach-Tabelle gefunden.')
        else:
            coach_sum = sum(self.value('coach', c.id, 'salary') for c in shown)
            text = f'Coach-Gehälter (Team + Farmteam): {money(coach_sum)} $'
            if own and staff.scouts:
                text += f' · Scout-Gehälter: {money(sum(self.value("scout", s, "salary") for s in staff.scouts))} $'
            self.totals.set(text)
        self.set_busy(self.app.busy)

    def value(self, kind, number, field):
        return self.doc.staff_value(kind, number, field)

    def marked(self, kind, number, field):
        key = staff_mod.coach_key(number) if kind == 'coach' else staff_mod.scout_key(number)
        return (key, 'staff.'+field) in self.doc.pending

    def coach_row(self, coach):
        def cell(field, text):
            return text + (' *' if self.marked('coach', coach.id, field) else '')
        grade = self.value('coach', coach.id, 'grade')
        values = [self.name_text('coach', coach), self.doc.team_name(coach.team), staff_mod.ROLES.get(coach.role, '?'),
                  cell('focus', staff_mod.shown_text('coach', 'focus', self.value('coach', coach.id, 'focus'))),
                  cell('grade', f"{staff_mod.GRADE_LETTERS.get(grade, '?')} ({grade})"),
                  cell('age', str(self.value('coach', coach.id, 'age'))),
                  cell('years', str(self.value('coach', coach.id, 'years'))),
                  cell('salary', money(self.value('coach', coach.id, 'salary')))]
        for key in staff_mod.SKILLS:
            shown = self.value('coach', coach.id, 'skill.'+key)
            values.append(cell('skill.'+key, f'{money(shown)} {staff_mod.skill_grade(shown)}'))
        return values

    def name_text(self, kind, person):
        first, last = (self.value(kind, person.id, f) for f in ('first', 'last'))
        return f'{first} {last}'.strip() + (' *' if self.marked(kind, person.id, 'first')
                                             or self.marked(kind, person.id, 'last') else '')

    def scout_marked(self, scout):
        key = staff_mod.scout_key(scout.id)
        return any(k[0] == key and k[1].split('.')[1] in ('region', 'knowledge', 'eval', 'first', 'last')
                   for k in self.doc.pending)

    def scout_row(self, scout):
        grade = self.value('scout', scout.id, 'grade')
        region = self.value('scout', scout.id, 'region')
        name = staff_mod.REGIONS[region] if 0 <= region < len(staff_mod.REGIONS) else f'? ({region})'
        known = self.value('scout', scout.id, f'knowledge.{region}') if 0 <= region < len(staff_mod.REGIONS) else 0
        name = f"{self.value('scout', scout.id, 'first')} {self.value('scout', scout.id, 'last')}".strip()
        return [name + (' *' if self.scout_marked(scout) else ''), 'Profi' if scout.pro else 'Amateur',
                str(self.value('scout', scout.id, 'age')) + (' *' if self.marked('scout', scout.id, 'age') else ''),
                str(self.value('scout', scout.id, 'years')) + (' *' if self.marked('scout', scout.id, 'years') else ''),
                money(self.value('scout', scout.id, 'salary')) + (' *' if self.marked('scout', scout.id, 'salary') else ''),
                f"{staff_mod.GRADE_LETTERS.get(grade, '?')} ({grade})"
                + (' *' if self.marked('scout', scout.id, 'grade') else ''),
                name, staff_mod.GRADE_LETTERS.get(known, '?')]

    def begin_edit(self, event, kind):
        tree = self.coaches if kind == 'coach' else self.scouts
        row = tree.identify_row(event.y)
        column = tree.identify_column(event.x)
        if not row or not column or self.app.busy:
            return
        field = tree.columns_spec[int(column[1:])-1][0]
        if kind == 'scout' and field not in ('salary', 'grade', 'age', 'years'):
            self.open_scout_card(int(row[1:]))
            return
        if kind == 'coach' and field == 'name':
            self.open_rename(int(row[1:]))
            return
        allowed = staff_mod.COACH_FIELDS if kind == 'coach' else staff_mod.SCOUT_FIELDS
        if field not in allowed:
            self.app.status.set('Bearbeitbar sind Name, Schwerpunkt, Gesamtnote, Alter, Vertragsjahre, Gehalt und Fähigkeiten (Coaches) bzw. '
                                'Gesamtnote und Scout-Karte (Scouts).')
            return
        number = int(row[1:])
        self.close_editor()
        x, y, width, height = tree.bbox(row, column)
        if field == 'focus':
            self.edit_focus(tree, number, x, y, width, height)
            return
        text = tk.StringVar(value=str(self.value(kind, number, field)))
        editor = ttk.Entry(tree, textvariable=text)
        editor.place(x=x, y=y, width=max(width, 90), height=height)
        editor.focus_set()
        editor.selection_range(0, 'end')
        done = {'closed': False}

        def finish(commit):
            if done['closed']:
                return
            done['closed'] = True
            self.close_editor()
            if commit:
                self.commit(kind, number, field, text.get())
            tree.focus_set()
        editor.bind('<Return>', lambda _: finish(True))
        editor.bind('<KP_Enter>', lambda _: finish(True))
        editor.bind('<Escape>', lambda _: finish(False))
        editor.bind('<FocusOut>', lambda _: finish(True))
        self.cell_editor = editor

    def edit_focus(self, tree, number, x, y, width, height):
        """Training focus: pick one of the five game values (probe TR1 game-confirmed for free coaches, 21.12.2026)."""
        current = self.value('coach', number, 'focus')
        choice = tk.StringVar(value=staff_mod.FOCUS.get(current, ''))
        editor = ttk.Combobox(tree, textvariable=choice, values=list(staff_mod.FOCUS.values()), state='readonly')
        editor.place(x=x, y=y, width=max(width, 120), height=height)
        editor.focus_set()
        done = {'closed': False}

        def finish(commit):
            if done['closed']:
                return
            done['closed'] = True
            self.close_editor()
            value = next((k for k, v in staff_mod.FOCUS.items() if v == choice.get()), None)
            if commit and value is not None and value != current:
                try:
                    self.doc.stage_staff('coach', number, {'focus': value})
                except ValueError as error:
                    messagebox.showerror('Wert prüfen', str(error), parent=self.app.root)
                    return
                self.show(self.team)
                self.app.refresh_review()
                self.app.status.set('Trainingsschwerpunkt vorgemerkt (im Spiel bestätigt, Probe TR2). Der Paar-Export übernimmt ihn.')
            tree.focus_set()
        editor.bind('<<ComboboxSelected>>', lambda _: finish(True))
        editor.bind('<Escape>', lambda _: finish(False))
        editor.bind('<Return>', lambda _: finish(True))
        self.cell_editor = editor
        editor.after(50, lambda: editor.event_generate('<Button-1>'))

    def commit(self, kind, number, field, text):
        text = text.strip().replace('.', '')
        if text == str(self.value(kind, number, field)):
            return True
        try:
            if not text.lstrip('-').isdigit():
                raise ValueError('Bitte eine ganze Zahl eingeben.')
            self.doc.stage_staff(kind, number, {field: int(text)})
        except ValueError as error:
            messagebox.showerror('Wert prüfen', str(error), parent=self.app.root)
            return False
        self.show(self.team)
        self.app.refresh_review()
        self.app.status.set('Mitarbeiteränderung vorgemerkt (Spieltest offen). Der Paar-Export übernimmt sie.')
        return True

    def name_fields(self, parent, kind, number):
        """Two entries (first/last name); returns a function giving the changed values."""
        frame = ttk.Frame(parent)
        variables = {}
        for column, field in enumerate(('first', 'last')):
            ttk.Label(frame, text=staff_mod.PERSON_FIELDS[field]+':').grid(row=0, column=2*column, sticky='w',
                                                                           padx=(0 if column == 0 else 12, 4))
            variables[field] = tk.StringVar(value=self.value(kind, number, field))
            ttk.Entry(frame, textvariable=variables[field], width=22).grid(row=0, column=2*column+1, sticky='w')
        ttk.Label(frame, text='(Spieltest offen; ältere Spielberichte behalten den alten Namen)',
                  foreground='#ffb067').grid(row=1, column=0, columnspan=4, sticky='w', pady=(2, 0))

        def changed():
            values = {f: v.get().strip() for f, v in variables.items()}
            return {f: v for f, v in values.items() if v != self.value(kind, number, f)}
        frame.name_variables = variables
        return frame, changed

    def open_rename(self, number):
        """Dialog for a coach's first and last name."""
        self.close_editor()
        top = tk.Toplevel(self.app.root)
        top.title('Coach umbenennen')
        top.transient(self.app.root)
        body = ttk.Frame(top, padding=12)
        body.pack(fill='both', expand=True)
        fields, changed = self.name_fields(body, 'coach', number)
        fields.pack(anchor='w')

        def apply():
            values = changed()
            try:
                if values:
                    self.doc.stage_staff('coach', number, values)
            except ValueError as error:
                messagebox.showerror('Name prüfen', str(error), parent=top)
                return
            top.destroy()
            if values:
                self.show(self.team)
                self.app.refresh_review()
                self.app.status.set('Neuer Coach-Name vorgemerkt (Spieltest offen). Der Paar-Export übernimmt ihn.')

        bar = ttk.Frame(body)
        bar.pack(fill='x', pady=(12, 0))
        ttk.Button(bar, text='Übernehmen', command=apply).pack(side='right')
        ttk.Button(bar, text='Abbrechen', command=top.destroy).pack(side='right', padx=6)
        top.apply_card = apply   # for tests
        top.name_variables = fields.name_variables
        return top

    def open_scout_card(self, number):
        """Dialog like the game's scout card: assigned region, 23 region grades, 14 evaluation skills."""
        scout = self.doc.staff.scouts[number]
        self.close_editor()
        top = tk.Toplevel(self.app.root)
        top.title(f'Scout-Karte: {scout.name}')
        top.transient(self.app.root)
        body = ttk.Frame(top, padding=12)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Regionskenntnis, Bewertungsfähigkeiten und eingesetzte Region: Zuordnung belegt '
                  '(Spielkarten aller 18 Scouts), Schreiben NOCH NICHT im Spiel getestet.',
                  wraplength=760, foreground='#ffb067').pack(anchor='w', pady=(0, 8))
        names, changed_names = self.name_fields(body, 'scout', number)
        names.pack(anchor='w', pady=(0, 8))
        boxes = {}
        head = ttk.Frame(body)
        head.pack(fill='x')
        ttk.Label(head, text='Eingesetzte Region:').pack(side='left')
        region_names = [staff_mod.REGIONS[i] for i in staff_mod.REGION_GROUPS]
        current = self.value('scout', number, 'region')
        region = ttk.Combobox(head, values=region_names, state='readonly' if scout.region_consistent else 'disabled',
                              width=22)
        region.set(staff_mod.REGIONS[current] if 0 <= current < len(staff_mod.REGIONS) else f'? ({current})')
        region.pack(side='left', padx=6)
        if not scout.region_consistent:
            ttk.Label(head, text='(gespeicherte Gruppe unbekannt, nicht änderbar)').pack(side='left')
        else:
            ttk.Label(head, text='„Rest der Welt“ ist als Einsatzregion noch nicht zugeordnet.').pack(side='left')

        def grade_box(parent, field, row, column, label):
            ttk.Label(parent, text=label).grid(row=row, column=column, sticky='w', padx=(0, 6), pady=1)
            box = ttk.Combobox(parent, values=GRADE_CHOICES, state='readonly', width=7)
            value = self.value('scout', number, field)
            box.set(f'{staff_mod.GRADE_LETTERS[value]} ({value})' if value in staff_mod.GRADE_LETTERS else str(value))
            box.grid(row=row, column=column+1, sticky='w', padx=(0, 18), pady=1)
            boxes[field] = box

        ttk.Label(body, text='REGIONSKENNTNIS', font=('Bahnschrift', 10, 'bold')).pack(anchor='w', pady=(10, 2))
        grid = ttk.Frame(body)
        grid.pack(anchor='w')
        for block, (title, indices) in enumerate(REGION_CARD):
            column, top_row = (block % 4) * 2, (block // 4) * 6
            ttk.Label(grid, text=title, foreground='#7cc4ff').grid(row=top_row, column=column, sticky='w', pady=(4, 0))
            for line, index in enumerate(indices, 1):
                grade_box(grid, f'knowledge.{index}', top_row+line, column, staff_mod.REGIONS[index])
        ttk.Label(body, text='BEWERTUNGSFÄHIGKEITEN', font=('Bahnschrift', 10, 'bold')).pack(anchor='w', pady=(10, 2))
        skills = ttk.Frame(body)
        skills.pack(anchor='w')
        for position, index in enumerate(staff_mod.EVAL_CARD_ORDER):
            grade_box(skills, f'eval.{index}', position % 7, (position // 7) * 2, staff_mod.EVAL_SKILLS[index])

        def apply():
            values = {field: grade_value(box.get()) for field, box in boxes.items()}
            if scout.region_consistent and region.get() in staff_mod.REGIONS:
                values['region'] = staff_mod.REGIONS.index(region.get())
            changed = {f: v for f, v in values.items() if v != self.value('scout', number, f)}
            changed.update(changed_names())
            try:
                if changed:
                    self.doc.stage_staff('scout', number, changed)
            except ValueError as error:
                messagebox.showerror('Wert prüfen', str(error), parent=top)
                return
            top.destroy()
            if changed:
                self.show(self.team)
                self.app.refresh_review()
                self.app.status.set(f'{len(changed)} Scout-Wert(e) vorgemerkt (Spieltest offen). Der Paar-Export übernimmt sie.')

        bar = ttk.Frame(body)
        bar.pack(fill='x', pady=(12, 0))
        ttk.Button(bar, text='Übernehmen', command=apply).pack(side='right')
        ttk.Button(bar, text='Abbrechen', command=top.destroy).pack(side='right', padx=6)
        top.apply_card = apply   # for tests
        top.card_boxes, top.card_region = boxes, region
        top.name_variables = names.name_variables
        self.scout_card = top
        return top

    def reset(self):
        if self.team is None or self.app.busy:
            return
        for iid in self.coaches.get_children():
            self.doc.reset_staff('coach', int(iid[1:]))
        for iid in self.scouts.get_children():
            self.doc.reset_staff('scout', int(iid[1:]))
        self.show(self.team)
        self.app.refresh_review()

    def close_editor(self):
        if self.cell_editor is not None:
            editor, self.cell_editor = self.cell_editor, None
            editor.destroy()

    def set_busy(self, busy):
        self.reset_button.configure(state='disabled' if busy or self.team is None else 'normal')
        if busy:
            self.close_editor()
