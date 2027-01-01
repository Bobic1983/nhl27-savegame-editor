"""Section "Personal" (27.12.2026, user request): every coach of the save, built like the player page.

Search, filters and list on the left, the selected coach on the right. Coaches with a contract have skill points (EP) and contract
years, those without one only grades and the salary they ask for (nhl27_staff, kinds 'coach' and 'free'); the ids are one common range.
A switch above the list shows the scouts without a contract instead (nhl27_free_scouts_ui, only to look at).
"""
import tkinter as tk
from tkinter import ttk

import nhl27_staff as staff_mod
from nhl27_coach_ui import CoachPanel
from nhl27_free_scouts_ui import FreeScoutView
from nhl27_i18n import PlainVar
from nhl27_staff_ui import CoachSection, GRADES, WARNING, grade_text, money
from nhl27_teams import team_filter_sort_key
from nhl27_theme import fit_text, FONT_FAMILY, MUTED

ALL = 'Alle'
EVERYONE = 'all'        # stands where the other pages have a team
FREE, HIRED = 'Ohne Vertrag', 'Unter Vertrag'
SKATER_COACH = 'Feldspieler-Coach'      # without a contract a coach is only this or a goalie coach
SHORT = {'offense': 'ANG', 'defense': 'VER', 'powerplay': 'PP', 'penalty_kill': 'PK', 'teaching': 'LEH', 'influence': 'EIN'}
FILTERS = (('contract', 'Vertrag'), ('team', 'Aktuelle Mannschaft'), ('role', 'Rolle'), ('focus', 'Schwerpunkt'), ('style', 'Stil'),
           ('grade', 'GES ab'))
TEXTS = 'name', 'team', 'role', 'focus', 'style'       # columns sorted by their text


class CoachEditor(CoachSection):
    RESET_ONE = 'Coach zurücksetzen'
    HINT = 'Eingaben gelten sofort. Einzeln zurücksetzen: oben auf „Geändert“.'
    NOTE_FREE = ('Bild anklicken zum Ändern. Verpflichtet wird im Spiel. '
                 'Dabei kann eine Note eine Stufe höher ausfallen, das macht das Spiel bei allen Coaches so.')
    PADDING = (18, 0, 18, 0)
    COLUMNS = (('name', 'Coach', 180), ('grade', 'GES', 62), ('age', 'Alter', 62), ('team', 'Aktuelle Mannschaft', 180),
               ('role', 'Rolle', 125), ('focus', 'Schwerpunkt', 100), ('style', 'Stil', 100),
               *((skill, short, 60) for skill, short in SHORT.items()),
               ('salary', 'Gehalt ($)', 100), ('years', 'Jahre', 62))

    def __init__(self, app, parent):
        self.order, self.falling = None, False          # without a chosen column: by last name, as the players
        self.held = None                                # stays in the list although the filters leave it out
        super().__init__(app, parent)

    # ------------------------------------------------------------------ building
    def build_page(self):
        self.view, self.switches = tk.StringVar(value='coach'), []      # or 'scout'
        self.panes = ttk.Panedwindow(self.frame, orient='horizontal')
        self.panes.pack(fill='both', expand=True)
        left, right = ttk.Frame(self.panes, padding=(0, 0, 14, 0)), ttk.Frame(self.panes)
        self.panes.add(left, weight=0)
        self.panes.add(right, weight=1)
        self.make_filters(left)
        self.counter = tk.StringVar()
        ttk.Label(left, textvariable=self.counter).pack(side='bottom', anchor='w', pady=7)
        holder = self.make_list(left)
        across = ttk.Scrollbar(left, orient='horizontal', command=self.people.xview)
        across.pack(side='bottom', fill='x')
        self.people.configure(xscrollcommand=across.set)
        holder.pack(fill='both', expand=True)
        for key, _, width in self.COLUMNS:              # as in the list of the players
            self.people.heading(key, anchor='center')
            self.people.column(key, minwidth=150 if key == 'name' else 40, width=width, stretch=key == 'name')
        self.make_head(right)
        self.make_actions(right)
        self.make_card(right)
        self.free_scouts = FreeScoutView(self, self.frame)

    def make_switch(self, parent):
        """Coaches or free scouts; stands above both lists."""
        line = ttk.Frame(parent)
        line.pack(fill='x', pady=(0, 7))
        for key, title in (('coach', 'Coaches'), ('scout', 'Freie Scouts')):
            button = ttk.Radiobutton(line, text=title, value=key, variable=self.view, command=self.change_view,
                                     style='Section.TRadiobutton', width=12)
            button.pack(side='left', padx=(0, 6))
            self.switches.append(button)

    def change_view(self):
        """Show the chosen list; an input of a coach that does not fit keeps the coaches in front."""
        scouts = self.view.get() == 'scout'
        new, old = (self.free_scouts.panes, self.panes) if scouts else (self.panes, self.free_scouts.panes)
        if new.winfo_manager():
            return
        if scouts and not self.finish():
            self.view.set('coach')
            return
        old.pack_forget()
        new.pack(fill='both', expand=True)
        if scouts:
            self.free_scouts.refresh()
            self.free_scouts.place_divider()

    def make_filters(self, parent):
        self.make_switch(parent)
        self.search = tk.StringVar()
        self.search_entry = ttk.Entry(parent, textvariable=self.search, font=(FONT_FAMILY, 11))
        self.search_entry.pack(fill='x', pady=(0, 8))
        box = ttk.LabelFrame(parent, text='Filter', padding=(7, 4))
        box.pack(fill='x', pady=(0, 8))
        self.filters, self.filter_boxes = {}, {}
        choices = {'contract': (FREE, HIRED), 'role': (*staff_mod.ROLES.values(), SKATER_COACH), 'focus': staff_mod.FOCUS.values(),
                   'style': staff_mod.STYLE.values(), 'grade': reversed(GRADES), 'team': ()}
        for index, (key, title) in enumerate(FILTERS):
            cell = ttk.Frame(box)
            cell.grid(row=index//2, column=index % 2, sticky='ew', padx=(0, 7), pady=2)
            ttk.Label(cell, text=title, style='Filter.TLabel').pack(anchor='w')
            variable = self.filters[key] = tk.StringVar(value=ALL)
            entry = self.filter_boxes[key] = ttk.Combobox(cell, textvariable=variable, values=(ALL, *choices[key]), state='readonly',
                                                          style='Filter.TCombobox', width=16, height=20)
            entry.pack(fill='x')
            variable.trace_add('write', lambda *_, v=variable, e=entry: e.configure(
                style='Filter.TCombobox' if v.get() == ALL else 'ActiveFilter.TCombobox'))
        for column in (0, 1):
            box.columnconfigure(column, weight=1, uniform='filters')
        self.clear_button = ttk.Button(box, text='Filter zurücksetzen', command=self.clear_filters)
        self.clear_button.grid(row=len(FILTERS)//2, column=1, sticky='sw', pady=2)
        for variable in (self.search, *self.filters.values()):
            variable.trace_add('write', lambda *_: self.refilter())

    def make_head(self, parent):
        self.title, self.subtitle, self.problem = PlainVar(), tk.StringVar(), tk.StringVar(value=self.HINT)
        ttk.Label(parent, textvariable=self.title, font=(FONT_FAMILY, 18, 'bold')).pack(anchor='w', pady=(0, 4))
        ttk.Label(parent, textvariable=self.subtitle).pack(anchor='w', pady=(0, 10))

    def make_actions(self, parent):
        self.actions = ttk.Frame(parent, padding=(0, 12))
        self.actions.pack(side='bottom', fill='x')
        self.reset_button = ttk.Button(self.actions, text=self.RESET_ONE, command=self.reset_person)
        self.reset_button.pack(side='left')
        self.hint_label = ttk.Label(self.actions, textvariable=self.problem, foreground=MUTED, wraplength=560, justify='left')
        fit_text(self.hint_label, 900).pack(side='left', fill='x', expand=True, padx=(12, 8))

    def build(self, body):
        """Pictures on top, below them the values; a picture choice takes the place of the values."""
        self.placed = None
        self.panel = CoachPanel(self, body)
        self.info, self.skills = self.box(body, 'Info'), self.box(body, 'Fähigkeiten')
        self.person_fields(self.info, *self.TRAINING, skip=('grade',))
        self.add(self.skills, 0, 0, 'grade', 'Gesamtnote', GRADES, 8)
        # Points or grades: both sets lie in the same place, only the one of the person is shown.
        self.points, self.grades = ttk.Frame(self.skills), ttk.Frame(self.skills)
        self.skill_points(self.points, 0)
        for row, skill in enumerate(staff_mod.SKILLS):
            self.add(self.grades, row, 0, 'rating.'+skill, staff_mod.SKILL_LABELS[skill], GRADES, 8)
        label = max(self.inputs[field].label.winfo_reqwidth() for field in self.inputs if field == 'grade' or '.' in field)+8
        for box in (self.skills, self.points, self.grades):
            box.columnconfigure(0, minsize=label)
        self.info.columnconfigure(1, weight=1)
        for item in (self.inputs[field] for field in ('first', 'last', 'age', 'focus', 'style', 'years', 'salary')):
            item.widget.grid_configure(sticky='ew')
        self.note = tk.StringVar()
        self.note_label = fit_text(ttk.Label(body, textvariable=self.note, foreground=MUTED, justify='left', wraplength=700), 1200)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)

    def arrange(self):
        """The list has the whole height here."""

    def place_card(self, width=None):
        width, height = width or self.card.width(), self.card.canvas.winfo_height()
        below = max(self.info.winfo_reqheight(), self.skills.winfo_reqheight())+self.note_label.winfo_reqheight()+20
        fits = lambda size: width >= self.panel.width(size)+26 and size+self.panel.CAPTION+30+below <= height
        size, chosen = next(filter(fits, (300, 240, 180)), 130), self.panel.field is not None
        if (size, chosen) == self.placed:
            return
        self.placed = size, chosen
        if size != self.panel.size:
            self.panel.resize(size)
        for box in (self.info, self.skills, self.panel.chooser, self.note_label):
            box.grid_remove()
        self.panel.frame.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, 8))
        if chosen:
            self.panel.chooser.grid(row=1, column=0, columnspan=2, sticky='nsew')
        else:
            self.info.grid(row=1, column=0, sticky='nsew', padx=(0, 10))
            self.skills.grid(row=1, column=1, sticky='nsew')
            self.note_label.grid(row=2, column=0, columnspan=2, sticky='ew', pady=(6, 0))
        self.card.body.rowconfigure(1, weight=int(chosen))

    # ------------------------------------------------------------------ people
    def group(self):
        return {**self.doc.staff.coaches, **self.doc.staff.free}

    def kind_of(self, number):
        return 'free' if number in self.doc.staff.free else 'coach'

    def is_free(self, person):
        return person.id in self.doc.staff.free

    def role(self, person):
        if self.is_free(person):
            return staff_mod.ROLES[3] if person.goalie else SKATER_COACH
        return super().role(person)

    def team_name(self, person):
        return FREE if self.is_free(person) else self.doc.team_name(person.team)

    def skill(self, person, skill):
        """(grade, points): points only with a contract."""
        if self.is_free(person):
            return self.value('rating.'+skill, person.id), 0
        points = self.value('skill.'+skill, person.id)
        return GRADES[staff_mod.skill_grade(points)], points

    def describe(self, person):
        return (f"{self.role(person)} · {self.team_name(person)} · GES {grade_text(self.value('grade', person.id))} · "
                f"Alter {self.value('age', person.id)}")

    def cell(self, person, column):
        if column == 'name':
            return self.name(person.id)
        if column == 'role':
            return self.role(person)
        if column == 'team':
            return self.team_name(person)
        if column in SHORT:
            return grade_text(self.skill(person, column)[0])
        if column == 'years' and self.is_free(person):
            return '—'
        value = self.value(column, person.id)
        if column == 'focus':
            return staff_mod.FOCUS.get(value, '?')
        if column == 'style':
            return staff_mod.STYLE.get(value, '?')
        return grade_text(value) if column == 'grade' else money(value) if column == 'salary' else value

    def rank(self, person):
        column = self.order
        if column == 'name':
            return self.value('last', person.id).casefold(), self.value('first', person.id).casefold()
        if column in TEXTS:
            return str(self.cell(person, column)).casefold()
        if column in SHORT:
            return self.skill(person, column)
        return -1 if column == 'years' and self.is_free(person) else self.value(column, person.id)

    def fits(self, person):
        if person.id == self.held:
            return True
        now = {key: variable.get() for key, variable in self.filters.items()}
        free = self.is_free(person)
        words = self.search.get().casefold().split()
        return (now['contract'] in (ALL, FREE if free else HIRED)
                and (now['team'] == ALL or not free and self.doc.team_filter_label(person.team) == now['team'])
                and now['role'] in (ALL, self.role(person))
                and now['focus'] in (ALL, staff_mod.FOCUS.get(self.value('focus', person.id)))
                and now['style'] in (ALL, staff_mod.STYLE.get(self.value('style', person.id)))
                and (now['grade'] == ALL or self.value('grade', person.id) >= GRADES[now['grade']])
                and all(word in self.name(person.id).casefold() for word in words))

    def shown(self):
        teams = {self.doc.team_filter_label(coach.team) for coach in self.doc.staff.coaches.values()}
        self.filter_boxes['team'].configure(values=(ALL, *sorted(teams, key=team_filter_sort_key)))
        people = sorted(filter(self.fits, self.group().values()), key=lambda p: (p.last.casefold(), p.first.casefold(), p.id))
        if self.order:
            people.sort(key=self.rank, reverse=self.falling)
        return people

    def missing(self):
        return ('Kein Coach passt zu Suche und Filtern.' if self.group() else
                'In diesem Save wurde keine eindeutige Coach-Tabelle gefunden.')

    def heading_clicked(self, column):
        """Sort by a column, a second click turns it around (as in the list of the players)."""
        self.falling = column == self.order and not self.falling
        self.order = column
        self.refilter()

    def refilter(self):
        """Search, filter or order changed. An input that does not fit keeps its coach in the list."""
        if self.team is None or self.app.busy:
            return
        self.held = self.person if self.apply() else None
        self.show(EVERYONE)

    def clear_filters(self):
        self.team, team = None, self.team           # one refresh for all of them
        self.search.set('')
        for variable in self.filters.values():
            variable.set(ALL)
        self.team = team
        self.refilter()

    def show_person(self, number):
        self.view.set('coach')
        self.change_view()
        if not self.people.exists(str(number)):
            self.clear_filters()
        super().show_person(number)

    # ------------------------------------------------------------------ what the page shows
    def show_totals(self):
        for key, title, _ in self.COLUMNS:
            self.people.heading(key, text=title+((' ▼' if self.falling else ' ▲') if key == self.order else ''))
        self.counter.set(f'{len(self.people.get_children())} / {len(self.group())} Coaches' if self.doc is not None else '')

    def show_marks(self):
        free = self.person is not None and self.kind_of(self.person) == 'free'
        self.skills.configure(text='Fähigkeiten' if free else 'Fähigkeiten (EP)')
        for frame, on in ((self.points, not free), (self.grades, free)):
            frame.grid(row=1, column=0, columnspan=4, sticky='w') if on else frame.grid_remove()
        salary, years = self.inputs['salary'], self.inputs['years']
        salary.title = 'Forderung ($)' if free else 'Gehalt ($)'
        salary.label.configure(text=salary.title)
        for widget in (years.label, years.widget):
            widget.grid_remove() if free else widget.grid()
        self.note.set(self.NOTE_FREE if free else self.NOTE)
        super().show_marks()

    def show_problems(self, errors):
        super().show_problems(errors)
        if not errors:
            self.problem.set(self.HINT)
        self.hint_label.configure(foreground=WARNING if errors else MUTED)

    def bring_forward(self):
        """Leaving the page asks first, so it is still in front."""

    def set_busy(self, busy):
        on = not busy and self.person is not None
        self.reset_button.configure(state='normal' if on else 'disabled')
        self.set_inputs(on)
        self.panel.set_busy(busy)
        self.search_entry.configure(state='disabled' if busy else 'normal')
        for box in self.filter_boxes.values():
            box.configure(state='disabled' if busy else 'readonly')
        self.clear_button.configure(state='disabled' if busy else 'normal')
        for button in self.switches:
            button.configure(state='disabled' if busy else 'normal')
        self.free_scouts.set_busy(busy)

    # ------------------------------------------------------------------ the section of the window
    def available(self):
        return self.app.is_nhl27 and self.app.document is not None and not self.app.document.be_a_pro     # no staff in Be a Pro

    def refresh(self):
        """The section was opened, or values were changed elsewhere."""
        self.held = None
        self.show(EVERYONE)
        if self.view.get() == 'scout':
            self.free_scouts.refresh()

    def discard(self):
        super().discard()
        self.free_scouts.discard()

    def stage_inputs(self):
        """Before the section is left or the save is written; False (after a message) if an input does not fit."""
        return self.finish()
