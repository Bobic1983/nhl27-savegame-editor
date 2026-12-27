"""Team page tabs "Coaches" and "Scouts" (24.12.2026, user request: two tabs, one card per person like the player's).

On top the list with name, team and role, below it the card of the selected person with every value that can be changed.
Inputs count at once like everywhere else; one that does not fit stays in its field and the reason stands next to the name.
Values are shown as in the game (EP, $). Salary, coach skills and scout grade are game-confirmed (probes M1-M4, 04./05.12.2026),
the rest is not (see NOTE of the two classes).
"""
import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk, messagebox

import nhl27_staff as staff_mod
from nhl27_cells import WHEEL
from nhl27_coach_ui import CoachPanel
from nhl27_i18n import PlainVar
from nhl27_team_records import farm_link
from nhl27_theme import fit_text, ACCENT, BG, FONT_FAMILY, MUTED, TEXT

WARNING = '#ffb067'
GRADES = {letter: value for value, letter in staff_mod.GRADE_LETTERS.items()}      # as in the game, E … A+
GRADED = 'knowledge.', 'eval.', 'rating.'       # fields shown as a grade
# Region card of the game in three columns of about the same height: (heading, region indices).
REGION_COLUMNS = ((('NHL', (0, 1, 2, 3)), ('AHL', (4, 5, 6, 7))),
                  (('CHL', (8, 9, 10)), ('USA', (11, 12, 13)), ('Russland', (21, 22))),
                  (('Europa', (14, 15, 16, 17)), ('Nordisch', (18, 19, 20))))
EVAL_COLUMNS = ((('Feldprofi', staff_mod.EVAL_CARD_ORDER[:6]),),
                (('Goalie', staff_mod.EVAL_CARD_ORDER[6:9]), ('Weitere', staff_mod.EVAL_CARD_ORDER[9:])))


def money(value):
    return f'{value:,}'.replace(',', '.')


def grade_text(value):
    return staff_mod.GRADE_LETTERS.get(value, f'? ({value})')


@dataclass
class Input:
    title: str
    label: ttk.Label
    widget: ttk.Widget
    variable: tk.StringVar
    mark: tk.StringVar          # '*' next to a changed value
    letter: tk.StringVar = None     # grade of a coach skill
    baseline: str = ''          # text as last filled in or taken over


class ScrollBody:
    """Card area: fills its place, scrolls only when the window is too low for the content."""

    def __init__(self, parent, resized):
        self.frame = ttk.Frame(parent)
        self.canvas = tk.Canvas(self.frame, bg=BG, highlightthickness=0, width=1, height=1)
        self.bar = ttk.Scrollbar(self.frame, orient='vertical', command=self.canvas.yview)
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.body = ttk.Frame(self.canvas)
        self.item = self.canvas.create_window(0, 0, anchor='nw', window=self.body)
        self.resized = resized
        self.canvas.bind('<Configure>', lambda _event: self.fit())
        self.body.bind('<Configure>', lambda _event: self.fit())

    def width(self):
        """Width the content can count on; the same with and without the bar, so that the layout never flickers."""
        return self.frame.winfo_width()-self.bar.winfo_reqwidth()

    def watch(self):
        """The content is built: its boxes tell when they get another size (the body keeps the height set in fit)."""
        for box in self.body.winfo_children():
            box.bind('<Configure>', lambda _event: self.fit(), add='+')

    def fit(self):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width < 50:
            return
        self.resized(self.width())
        natural = self.body.winfo_reqheight()
        self.canvas.itemconfigure(self.item, width=width, height=max(natural, height))
        self.canvas.configure(scrollregion=(0, 0, width, max(natural, height)))
        if (natural > height) != bool(self.bar.winfo_manager()):
            self.bar.pack(side='right', fill='y', before=self.canvas) if natural > height else self.bar.pack_forget()

    def wheel(self, event):
        """Also over lists and number fields: the wheel moves the card and never changes a value."""
        if self.body.winfo_reqheight() > self.canvas.winfo_height():
            up = event.num == 4 if getattr(event, 'num', None) in (4, 5) else event.delta > 0
            self.canvas.yview_scroll(-2 if up else 2, 'units')
        return 'break'

    def follow_wheel(self, widget, skip=()):
        if widget in skip:
            return
        for event in WHEEL:
            widget.bind(event, self.wheel)
        for child in widget.winfo_children():
            self.follow_wheel(child, skip)


class PersonPage:
    """List of people and the card of the selected one; the two subclasses add their fields."""
    KIND = ''
    NOTE = RESET_ONE = RESET_ALL = ''
    PADDING = (10, 10, 10, 4)
    COLUMNS = (('name', 'Name', 200), ('team', 'Team', 200), ('role', 'Rolle', 200))

    def __init__(self, app, parent):
        self.app = app
        self.team = self.person = None
        self.loading = False        # the page fills its own inputs
        self.job = None             # after() job that takes the inputs over
        self.inputs = {}
        self.records = set()        # records with changes, for the '*' in the list
        self.frame = ttk.Frame(parent, padding=self.PADDING)
        self.build_page()

    def build_page(self):
        """The list above, the card of the selected person below."""
        self.make_actions(self.frame)
        self.make_list(self.frame).pack(fill='x')
        self.make_head(self.frame)
        self.make_card(self.frame)
        self.frame.bind('<Configure>', lambda _event: self.arrange())
        self.card.body.bind('<Configure>', lambda _event: self.arrange(), add='+')

    def make_actions(self, parent):
        self.actions = ttk.Frame(parent)
        self.actions.pack(side='bottom', fill='x', pady=(6, 0))
        self.reset_button = ttk.Button(self.actions, text=self.RESET_ONE, command=self.reset_person)
        self.reset_button.pack(side='left')
        self.reset_all_button = ttk.Button(self.actions, text=self.RESET_ALL, command=self.reset)
        self.reset_all_button.pack(side='left', padx=(6, 0))
        self.totals = tk.StringVar()
        ttk.Label(self.actions, textvariable=self.totals).pack(side='left', padx=12)

    def make_list(self, parent):
        holder = ttk.Frame(parent)
        self.people = ttk.Treeview(holder, columns=[key for key, *_ in self.COLUMNS], show='headings', selectmode='browse', height=4)
        for key, title, width in self.COLUMNS:
            self.people.heading(key, text=title, anchor='w', command=lambda key=key: self.heading_clicked(key))
            self.people.column(key, width=width, minwidth=min(width, 90), stretch=True)
        bar = ttk.Scrollbar(holder, orient='vertical', command=self.people.yview)
        bar.pack(side='right', fill='y')
        self.people.configure(yscrollcommand=bar.set)
        self.people.pack(fill='both', expand=True)
        self.people.bind('<<TreeviewSelect>>', self.chosen)
        return holder

    def make_head(self, parent):
        self.head = ttk.Frame(parent)
        self.head.pack(fill='x', pady=(10, 4))
        self.title, self.subtitle, self.problem = PlainVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(self.head, textvariable=self.title, font=(FONT_FAMILY, 15, 'bold')).pack(side='left')
        ttk.Label(self.head, textvariable=self.subtitle, foreground=MUTED).pack(side='left', padx=(10, 0), pady=(4, 0))
        fit_text(ttk.Label(self.head, textvariable=self.problem, foreground=WARNING, wraplength=600, justify='left'), 900).pack(
            side='left', fill='x', expand=True, padx=(16, 0), pady=(4, 0))

    def make_card(self, parent):
        self.card = ScrollBody(parent, self.arrange_card)
        self.card.frame.pack(fill='both', expand=True)
        self.build(self.card.body)
        self.card.watch()
        self.card.follow_wheel(self.card.body, self.own_wheel())

    # ------------------------------------------------------------------ building
    def heading_clicked(self, column):
        """A few people in a fixed order: nothing to sort."""

    def build(self, body):
        raise NotImplementedError

    def own_wheel(self):
        """Widgets that scroll themselves."""
        return ()

    def arrange_card(self, width):
        """Another width: place the boxes of the card."""

    def box(self, parent, title):
        return ttk.LabelFrame(parent, text=title, padding=(10, 4, 10, 8))

    def add(self, parent, row, column, field, title, choices=None, width=22, plain=False):
        """One value: label, input, and '*' once it is changed."""
        label = ttk.Label(parent, text=title)
        label.grid(row=row, column=column, sticky='w', padx=(0, 8), pady=2)
        variable = PlainVar() if plain else tk.StringVar()
        if choices is None:
            widget = ttk.Entry(parent, textvariable=variable, width=width)
            for event in ('<Return>', '<KP_Enter>', '<FocusOut>'):
                widget.bind(event, lambda _event: self.tidy())
        else:
            widget = ttk.Combobox(parent, textvariable=variable, values=list(choices), state='readonly', width=width,
                                  height=min(20, len(choices)))
            widget.bind('<<ComboboxSelected>>', lambda _event: self.apply())
        widget.grid(row=row, column=column+1, sticky='ew' if plain or width > 10 else 'w', pady=2)
        mark = tk.StringVar()
        ttk.Label(parent, textvariable=mark, foreground=WARNING, width=2).grid(row=row, column=column+2, sticky='w', padx=(2, 0))
        self.inputs[field] = Input(title, label, widget, variable, mark)
        variable.trace_add('write', self.schedule)
        return self.inputs[field]

    def person_fields(self, box, *special, skip=()):
        """The fields coaches and scouts share; special: (field, title, choices) of the lines after the age."""
        lines = (('first', 'Vorname', None, 18), ('last', 'Nachname', None, 18), ('age', 'Alter', None, 6),
                 *((*line, 16) for line in special),
                 ('grade', 'Gesamtnote', GRADES, 5), ('salary', 'Gehalt ($)', None, 12), ('years', 'Vertragsjahre', None, 6))
        for row, (field, title, choices, width) in enumerate(line for line in lines if line[0] not in skip):
            self.add(box, row, 0, field, title, choices, width, plain=field in ('first', 'last'))
            self.inputs[field].widget.grid_configure(sticky='ew' if width > 12 else 'w')

    def arrange(self):
        """Rows of the list: all people if the card still fits below them, otherwise fewer (the list scrolls)."""
        height = self.frame.winfo_height()
        if height < 50:
            return
        row = int(ttk.Style().lookup('Treeview', 'rowheight') or 24)
        rest = height-self.actions.winfo_reqheight()-self.head.winfo_reqheight()-self.card.body.winfo_reqheight()-34-40
        rows = max(3 if height < 480 else 4, min(len(self.people.get_children()), rest//row))
        if rows != int(str(self.people.cget('height'))):
            self.people.configure(height=rows)

    # ------------------------------------------------------------------ people
    @property
    def doc(self):
        return self.app.document

    def group(self):
        """{id: person} of the save."""
        return {}

    def shown(self):
        """People of the current team in the order of the list."""
        return []

    def role(self, person):
        return ''

    def team_of(self, person):
        return self.team

    def missing(self):
        """Why the list is empty."""
        return ''

    def kind_of(self, number):
        return self.KIND

    def has(self, field):
        """Whether the save holds this value for the shown person."""
        return self.person is not None and field in staff_mod.FIELDS_OF[self.kind_of(self.person)]

    def value(self, field, number=None):
        number = self.person if number is None else number
        return self.doc.staff_value(self.kind_of(number), number, field)

    def key(self, number):
        return staff_mod.staff_key(self.kind_of(number), number)

    def marked(self, field):
        return self.person is not None and (self.key(self.person), 'staff.'+field) in self.doc.pending

    def name(self, number):
        return ' '.join(self.value(field, number) for field in ('first', 'last')).strip()

    def row(self, person):
        mark = ' *' if self.key(person.id) in self.records else ''
        return [self.cell(person, key)+mark if key == 'name' else self.cell(person, key) for key, *_ in self.COLUMNS]

    def cell(self, person, column):
        """Text of a person in one column of the list."""
        return {'name': self.name(person.id), 'team': self.doc.team_name(self.team_of(person)), 'role': self.role(person)}[column]

    def describe(self, person):
        """Line next to the name."""
        return f'{self.role(person)} · {self.doc.team_name(self.team_of(person))}'

    def selected(self):
        rows = self.people.selection()
        return int(rows[0]) if rows else None

    def show(self, team):
        """People of a team. The same team again keeps the person and inputs that could not be taken over."""
        same = team is not None and team == self.team
        before = self.person if same else None
        kept = {field: (self.inputs[field].baseline, self.inputs[field].variable.get()) for field in self.changed()} if same else {}
        self.cancel()
        self.team, self.person = team, None
        self.people.delete(*self.people.get_children())
        people = self.shown() if self.doc is not None and team is not None else []
        self.records = {record for record, _ in self.doc.pending} if people else set()
        for person in people:
            self.people.insert('', 'end', iid=str(person.id), values=self.row(person))
        if people:
            self.person = before if self.people.exists(str(before)) else people[0].id
            self.people.selection_set(str(self.person))
            self.people.see(str(self.person))
        self.fill()
        if kept and self.person == before:
            self.loading = True
            for field, (baseline, text) in kept.items():
                if self.inputs[field].baseline == baseline:
                    self.inputs[field].variable.set(text)
            self.loading = False
            self.apply()
        self.show_totals()
        self.arrange()
        self.set_busy(self.app.busy)

    def show_person(self, number):
        """Select a person from another page."""
        if self.people.exists(str(number)):
            self.people.selection_set(str(number))
            self.people.see(str(number))
            self.chosen()

    def chosen(self, _event=None):
        number = self.selected()
        if number is None or number == self.person or self.app.busy:
            return
        if not self.finish():
            self.people.selection_set(str(self.person))
            return
        self.person = number
        self.fill()
        self.set_busy(self.app.busy)

    def show_totals(self):
        numbers = [int(row) for row in self.people.get_children()]
        self.totals.set(self.total_text(money(sum(self.value('salary', number) for number in numbers))) if numbers else '')

    def total_text(self, total):
        return total

    # ------------------------------------------------------------------ card
    def text(self, field):
        value = self.value(field)
        if field == 'focus':
            return staff_mod.FOCUS.get(value, '')
        if field == 'style':
            return staff_mod.STYLE.get(value, '')
        if field == 'region':
            return staff_mod.REGIONS[value] if 0 <= value < len(staff_mod.REGIONS) else f'? ({value})'
        if field == 'grade' or field.startswith(GRADED):
            return grade_text(value)
        return money(value) if field == 'salary' or field.startswith('skill.') else str(value)

    def parse(self, field):
        text = self.inputs[field].variable.get().strip()
        if field in ('first', 'last'):
            return text
        if field in staff_mod.TRAINING:
            names = staff_mod.FOCUS if field == 'focus' else staff_mod.STYLE
            return next((number for number, name in names.items() if name == text), None)
        if field == 'region':
            return staff_mod.REGIONS.index(text)
        if field == 'grade' or field.startswith(GRADED):
            return GRADES[text]
        digits = text.replace('.', '').replace(' ', '')
        if not digits.isascii() or not digits.isdecimal():
            raise ValueError(f'{self.inputs[field].title}: ganze Zahl eingeben.')
        return int(digits)

    def fill(self):
        """Card of the selected person."""
        self.cancel()
        self.loading = True
        try:
            for field, item in self.inputs.items():
                item.baseline = self.text(field) if self.has(field) else ''
                item.variable.set(item.baseline)
        finally:
            self.loading = False
        self.show_problems([])
        self.show_marks()

    def show_marks(self):
        """Everything that only shows values: heading, '*', grades."""
        person = self.group().get(self.person) if self.person is not None else None
        self.title.set(self.name(person.id) if person else '')
        self.subtitle.set(self.describe(person) if person else
                          self.missing() if self.doc is not None and self.team is not None else '')
        for field, item in self.inputs.items():
            item.mark.set('*' if self.marked(field) else '')
            if item.letter is not None:
                item.letter.set(staff_mod.skill_grade(self.value(field)) if self.has(field) else '')

    def show_problems(self, errors):
        self.problem.set('Noch nicht übernommen: '+' '.join(dict.fromkeys(errors)) if errors else '')

    # ------------------------------------------------------------------ inputs count at once
    def changed(self):
        """Inputs that differ from what was last taken over."""
        if self.person is None or self.doc is None:
            return []
        return [field for field, item in self.inputs.items() if item.variable.get() != item.baseline]

    def schedule(self, *_):
        if self.loading or self.app.busy or self.person is None:
            return
        self.cancel()
        self.job = self.app.root.after(self.app.APPLY_DELAY, self.apply)

    def cancel(self):
        if self.job is not None:
            self.app.root.after_cancel(self.job)
            self.job = None

    def apply(self):
        """Take over every valid input; returns the reasons for those that are not."""
        self.cancel()
        if self.app.busy:
            return []
        errors, taken = [], False
        for field in self.changed():
            item = self.inputs[field]
            try:
                value = self.parse(field)
                if value != self.value(field):
                    self.doc.stage_staff(self.kind_of(self.person), self.person, {field: value})
                    taken = True
                item.baseline = item.variable.get()
            except ValueError as error:
                errors.append(str(error).replace('Fähigkeit:', f'{item.title}:'))
        if taken:
            self.follow()
            self.person_changed()
            self.app.status.set('Mitarbeiteränderung übernommen. Mit „Speichern …“ exportieren.')
        self.show_problems(errors)
        return errors

    def follow(self):
        """The training focus can bring the style along: show it, unless another one was just chosen there."""
        item = self.inputs.get('style')
        if item is not None and self.has('style') and item.variable.get() == item.baseline != self.text('style'):
            self.loading = True
            item.baseline = self.text('style')
            item.variable.set(item.baseline)
            self.loading = False

    def tidy(self):
        """A field was left: take it over and show the value the usual way (1000000 becomes 1.000.000)."""
        if self.loading or self.app.busy or self.person is None:
            return
        self.apply()
        self.loading = True
        for field, item in self.inputs.items():
            if item.variable.get() == item.baseline and self.has(field):
                item.baseline = self.text(field)
                if item.variable.get() != item.baseline:
                    item.variable.set(item.baseline)
        self.loading = False

    def finish(self):
        """Take everything over before the person or the page is left; False (after a message) if a value does not fit."""
        errors = self.apply()
        if errors:
            self.bring_forward()
            messagebox.showerror('Wert prüfen', '\n'.join(errors), parent=self.app.root)
        return not errors

    def bring_forward(self):
        if self.frame.master.select() != str(self.frame):
            self.frame.master.select(self.frame)

    def discard(self):
        """Another save is being loaded: no person is open any more."""
        self.cancel()
        self.team = self.person = None

    def person_changed(self):
        """Values of the shown person changed: list, marks, sums and the change list follow."""
        self.records = {record for record, _ in self.doc.pending}
        self.people.item(str(self.person), values=self.row(self.group()[self.person]))
        self.show_marks()
        self.show_totals()
        self.app.refresh_review()

    def reset_people(self, numbers, message):
        self.cancel()
        for number in numbers:
            self.doc.reset_staff(self.kind_of(number), number)
        self.fill()         # drops inputs that were not taken over
        self.show(self.team)
        self.app.refresh_review()
        self.app.status.set(message)

    def reset_person(self):
        if self.person is not None and not self.app.busy:
            self.reset_people([self.person], f'Änderungen zurückgesetzt: {self.name(self.person)}')

    def reset(self):
        if self.person is not None and not self.app.busy:
            self.reset_people([int(row) for row in self.people.get_children()], 'Mitarbeiter dieses Teams zurückgesetzt.')

    def usable(self, field):
        """Whether an input of the shown person may be changed."""
        return True

    def set_busy(self, busy):
        on = not busy and self.person is not None
        for button in (self.reset_button, self.reset_all_button):
            button.configure(state='normal' if on else 'disabled')
        self.set_inputs(on)

    def set_inputs(self, on):
        for field, item in self.inputs.items():
            state = ('readonly' if isinstance(item.widget, ttk.Combobox) else 'normal') if on and self.has(field) and self.usable(field) else 'disabled'
            if str(item.widget.cget('state')) != state:
                item.widget.configure(state=state)


class CoachSection(PersonPage):
    KIND = 'coach'
    RESET_ONE, RESET_ALL = 'Coach zurücksetzen', 'Alle Coaches dieses Teams zurücksetzen'
    TRAINING = ('focus', 'Schwerpunkt', staff_mod.FOCUS.values()), ('style', 'Stil', staff_mod.STYLE.values())
    NOTE = ('Bild anklicken zum Ändern. Im Spiel noch nicht geprüft: Name, Alter, Vertragsjahre und Gesamtnote. '
            'Ältere Spielberichte behalten den alten Namen.')

    def build(self, body):
        self.placed = None
        self.panel = CoachPanel(self, body)
        self.info, self.skills = self.box(body, 'Info'), self.box(body, 'Fähigkeiten (EP)')
        self.build_fields()
        self.note_label = fit_text(ttk.Label(body, text=self.NOTE, foreground=MUTED, justify='left', wraplength=700), 1200)

    def build_fields(self):
        self.person_fields(self.info, *self.TRAINING, skip=('grade',))
        self.add(self.skills, 0, 0, 'grade', 'Gesamtnote', GRADES, 5)       # belongs to the skills (user, 27.12.2026)
        self.skill_points(self.skills, 1)

    def skill_points(self, box, first):
        """The six skills of a coach under contract: points as in the game, next to them the grade."""
        for row, skill in enumerate(staff_mod.SKILLS, first):
            item = self.add(box, row, 0, 'skill.'+skill, staff_mod.SKILL_LABELS[skill], width=8)
            item.letter = tk.StringVar()
            ttk.Label(box, textvariable=item.letter, width=3).grid(row=row, column=3, sticky='w')

    def arrange_card(self, width):
        self.place_card(width)

    def place_card(self, width=None):
        """Pictures, info and skills side by side; while a picture is chosen, the choice takes the place of the fields."""
        width = width or self.card.width()
        fields = self.info.winfo_reqwidth()+self.skills.winfo_reqwidth()+20
        frame = lambda size: self.panel.width(size)+26          # border and padding of the box
        row = int(ttk.Style().lookup('Treeview', 'rowheight') or 24)
        # Large pictures when all coaches and the card still fit below each other.
        spare = self.frame.winfo_height()-self.actions.winfo_reqheight()-self.head.winfo_reqheight()-34-40-8*row-100
        size = next((size for size in (300, 240, 180) if width >= frame(size)+fields and (size == 180 or size <= spare)), 130)
        wide, chosen = size > 130, self.panel.field is not None
        if (size, wide, chosen) == self.placed:
            return
        self.placed = size, wide, chosen
        if size != self.panel.size:
            self.panel.resize(size)
        for box in (self.info, self.skills, self.panel.chooser, self.note_label):
            box.grid_remove()
        self.panel.frame.grid(row=0, column=0, sticky='new' if chosen else 'nsew', padx=(0, 10))
        if chosen:
            self.panel.chooser.grid(row=0, column=1, columnspan=2, sticky='nsew')
        else:
            self.info.grid(row=0, column=1, sticky='nsew', padx=(0, 10 if wide else 0))
            self.skills.grid(row=0 if wide else 1, column=2 if wide else 0, sticky='nsew', padx=(0, 0 if wide else 10), pady=(0 if wide else 8, 0))
            self.note_label.grid(row=2, column=0, columnspan=3, sticky='ew', pady=(6, 0))
        self.card.body.rowconfigure(0, weight=int(chosen))
        self.card.body.columnconfigure(2, weight=int(chosen))

    def own_wheel(self):
        return (self.panel.gallery.canvas,)

    def group(self):
        return self.doc.staff.coaches

    def shown(self):
        teams = [team for team in (self.team, farm_link(self.doc, self.team)[0]) if team is not None]
        return sorted((c for c in self.group().values() if c.team in teams), key=lambda c: (teams.index(c.team), c.role))

    def role(self, person):
        return staff_mod.ROLES.get(person.role, '?')

    def team_of(self, person):
        return person.team

    def missing(self):
        return ('Dieses Team hat im Save keine Coaches.' if self.group() else
                'In diesem Save wurde keine eindeutige Coach-Tabelle gefunden.')

    def total_text(self, total):
        return f'Coach-Gehälter (Team + Farmteam): {total} $'

    def show_marks(self):
        super().show_marks()
        self.panel.show(self.person)

    def set_busy(self, busy):
        super().set_busy(busy)
        self.panel.set_busy(busy)


class ScoutSection(PersonPage):
    KIND = 'scout'
    RESET_ONE, RESET_ALL = 'Scout zurücksetzen', 'Alle Scouts zurücksetzen'
    NOTE = ('Blau: eingesetzte Region. „Rest der Welt“ ist als Einsatzregion noch nicht zugeordnet. '
            'Im Spiel noch nicht geprüft: Name, Alter, Vertragsjahre, Region, Regionskenntnis und Bewertungsfähigkeiten.')

    def build(self, body):
        self.boxes = info, regions, skills = (self.box(body, 'Info'), self.box(body, 'Regionskenntnis'),
                                              self.box(body, 'Bewertungsfähigkeiten'))
        self.person_fields(info, ('region', 'Eingesetzt', [staff_mod.REGIONS[index] for index in staff_mod.REGION_GROUPS]))
        self.grades(regions, REGION_COLUMNS, 'knowledge.', staff_mod.REGIONS)
        self.grades(skills, EVAL_COLUMNS, 'eval.', [name.rsplit(' - ', 1)[-1] for name in staff_mod.EVAL_SKILLS])
        self.note_label = fit_text(ttk.Label(body, text=self.NOTE, foreground=MUTED, justify='left', wraplength=700), 1200)
        self.wide = None

    def grades(self, box, columns, prefix, names):
        """Blocks of grades side by side, each with its heading."""
        for column, blocks in enumerate(columns):
            stack = ttk.Frame(box)
            stack.grid(row=0, column=column, sticky='n', padx=(0 if column == 0 else 10, 0))
            row = 0
            for title, indices in blocks:
                ttk.Label(stack, text=title.upper(), foreground='#7cc4ff').grid(row=row, column=0, columnspan=3, sticky='w',
                                                                             pady=(8 if row else 0, 1))
                for row, index in enumerate(indices, row+1):
                    self.add(stack, row, 0, f'{prefix}{index}', names[index], GRADES, 4)
                row += 1

    def arrange_card(self, width):
        """Three boxes side by side; in a narrow window the regions go below the other two."""
        info, regions, skills = self.boxes
        wide = width >= sum(box.winfo_reqwidth() for box in self.boxes)+20
        if wide == self.wide:
            return
        self.wide = wide
        info.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        skills.grid(row=0, column=2 if wide else 1, sticky='nsew')
        regions.grid(row=0 if wide else 1, column=1 if wide else 0, columnspan=1 if wide else 2, sticky='nsew',
                     padx=(0, 10 if wide else 0), pady=(0 if wide else 8, 0))
        self.note_label.grid(row=2, column=0, columnspan=3, sticky='ew', pady=(6, 0))

    def group(self):
        return self.doc.staff.scouts

    def own(self):
        record = self.doc.team_records.get(self.team)
        return record is not None and record.custom and record.league == 0

    def shown(self):
        return sorted(self.group().values(), key=lambda s: (s.last.casefold(), s.first.casefold())) if self.own() else []

    def role(self, person):
        return 'Profi-Scout' if person.pro else 'Amateur-Scout'

    def missing(self):
        return ('Scouts werden beim erstellten NHL-Team angezeigt (im Save nur für deine Organisation vorhanden).'
                if self.group() else 'In diesem Save wurde keine eindeutige Scout-Tabelle gefunden.')

    def total_text(self, total):
        return f'Scout-Gehälter: {total} $'

    def show_marks(self):
        super().show_marks()
        region = self.value('region') if self.person is not None else None
        for index in range(len(staff_mod.REGIONS)):
            self.inputs[f'knowledge.{index}'].label.configure(foreground=ACCENT if index == region else TEXT)

    def usable(self, field):
        return field != 'region' or self.group()[self.person].region_consistent
