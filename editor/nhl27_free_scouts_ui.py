"""Section "Personal", view "Freie Scouts" (27.12.2026, user request): the scouts without a contract, built like the coaches next to it.

Only to look at: name, grades and region knowledge are not in the save, the game works them out (nhl27_scouts).
GAME-CONFIRMED 27.12.2026 (user, BeAGM0): names and values are those of the list in the game.
"""
import tkinter as tk
from tkinter import ttk

import nhl27_scouts as scouts_mod
import nhl27_staff as staff_mod
from nhl27_i18n import PlainVar
from nhl27_staff_ui import EVAL_COLUMNS, GRADES, REGION_COLUMNS, ScrollBody, grade_text
from nhl27_theme import ACCENT, BG, fit_text, FONT_FAMILY, MUTED, TEXT

ALL = 'Alle'
HEADING = '#7cc4ff'
# All 14 skills in the order of the card; what the short headings mean is shown when the mouse is over them.
SHORT = ('SCH', 'PBH', 'SIN', 'SKA', 'KÖR', 'VER', 'REF', 'PKO', 'ATH', 'CHA', 'TST', 'EFF', 'TAL', 'XF')    # as nhl27_staff.EVAL_SKILLS
SKILLS = {f'skill{index}': index for index in staff_mod.EVAL_CARD_ORDER}
COLUMNS = (('name', 'Scout', 160), ('grade', 'GES', 54), ('age', 'Alter', 50), ('group', 'Region', 76),
           *((key, SHORT[index], 53) for key, index in SKILLS.items()))
NOTE = ('Nur zum Ansehen. Name und Noten stehen nicht im Save, der Editor berechnet sie wie das Spiel. '
        'Verpflichtet wird im Spiel.')


class HeadingTip:
    """Small text below the mouse while it is over a short column heading."""

    def __init__(self, tree, texts):
        self.tree, self.texts, self.column, self.window = tree, texts, None, None
        tree.bind('<Motion>', self.moved, add='+')
        for event in ('<Leave>', '<ButtonPress>', '<Unmap>', '<Destroy>'):
            tree.bind(event, lambda _event: self.hide(), add='+')

    def moved(self, event):
        column = None
        if self.tree.identify_region(event.x, event.y) == 'heading':
            column = self.tree.column(self.tree.identify_column(event.x), 'id')
        if column == self.column:
            return
        self.hide()
        if column in self.texts:
            self.column, self.window = column, tk.Toplevel(self.tree)
            self.window.overrideredirect(True)
            tk.Label(self.window, text=self.texts[column], bg=TEXT, fg=BG, font=(FONT_FAMILY, 10), padx=8, pady=3).pack()
            self.window.geometry(f'+{event.x_root+12}+{event.y_root+18}')

    def hide(self):
        if self.window is not None:
            self.window.destroy()
        self.column = self.window = None


class FreeScoutView:
    def __init__(self, page, parent):
        self.page = page
        self.known = None               # document whose scouts are shown
        self.people_by_id, self.reason, self.person = {}, '', None
        self.order, self.falling = 'grade', True
        self.divided = False
        self.panes = ttk.Panedwindow(parent, orient='horizontal')
        left, right = ttk.Frame(self.panes, padding=(0, 0, 14, 0)), ttk.Frame(self.panes)
        self.panes.add(left, weight=2)
        self.panes.add(right, weight=4)
        self.build_list(left)
        self.build_card(right)

    # ------------------------------------------------------------------ building
    def build_list(self, parent):
        self.page.make_switch(parent)
        self.search = tk.StringVar()
        self.search_entry = ttk.Entry(parent, textvariable=self.search, font=(FONT_FAMILY, 11))
        self.search_entry.pack(fill='x', pady=(0, 8))
        box = ttk.LabelFrame(parent, text='Filter', padding=(7, 4))
        box.pack(fill='x', pady=(0, 8))
        self.filters, self.filter_boxes = {}, {}
        for column, (key, title, choices) in enumerate((('group', 'Region', scouts_mod.GROUP_NAMES), ('grade', 'GES ab', reversed(GRADES)))):
            cell = ttk.Frame(box)
            cell.grid(row=0, column=column, sticky='ew', padx=(0, 7), pady=2)
            box.columnconfigure(column, weight=1, uniform='filters')
            ttk.Label(cell, text=title, style='Filter.TLabel').pack(anchor='w')
            variable = self.filters[key] = tk.StringVar(value=ALL)
            entry = self.filter_boxes[key] = ttk.Combobox(cell, textvariable=variable, values=(ALL, *choices), state='readonly',
                                                          style='Filter.TCombobox', width=16, height=20)
            entry.pack(fill='x')
            variable.trace_add('write', lambda *_, v=variable, e=entry: e.configure(
                style='Filter.TCombobox' if v.get() == ALL else 'ActiveFilter.TCombobox'))
        self.clear_button = ttk.Button(box, text='Filter zurücksetzen', command=self.clear_filters)
        self.clear_button.grid(row=1, column=1, sticky='sw', pady=2)
        self.counter = tk.StringVar()
        ttk.Label(parent, textvariable=self.counter).pack(side='bottom', anchor='w', pady=7)
        across = ttk.Scrollbar(parent, orient='horizontal')
        across.pack(side='bottom', fill='x')
        holder = ttk.Frame(parent)
        holder.pack(fill='both', expand=True)
        self.people = ttk.Treeview(holder, columns=[key for key, *_ in COLUMNS], show='headings', selectmode='browse', height=4)
        for key, title, width in COLUMNS:
            self.people.heading(key, text=title, anchor='center', command=lambda key=key: self.heading_clicked(key))
            self.people.column(key, width=width, minwidth=140 if key == 'name' else 40, stretch=key == 'name')
        bar = self.bar = ttk.Scrollbar(holder, orient='vertical', command=self.people.yview)
        bar.pack(side='right', fill='y')
        across.configure(command=self.people.xview)
        self.people.configure(yscrollcommand=bar.set, xscrollcommand=across.set)
        self.people.pack(fill='both', expand=True)
        self.tip = HeadingTip(self.people, {key: staff_mod.EVAL_SKILLS[index] for key, index in SKILLS.items()})
        self.people.bind('<<TreeviewSelect>>', lambda _event: self.chosen())
        for variable in (self.search, *self.filters.values()):
            variable.trace_add('write', lambda *_: self.fill())

    def build_card(self, parent):
        self.title, self.subtitle, self.note = PlainVar(), tk.StringVar(), tk.StringVar(value=NOTE)
        ttk.Label(parent, textvariable=self.title, font=(FONT_FAMILY, 18, 'bold')).pack(anchor='w', pady=(0, 4))
        fit_text(ttk.Label(parent, textvariable=self.subtitle, justify='left', wraplength=700), 1200).pack(fill='x', pady=(0, 10))
        self.card = ScrollBody(parent, self.arrange)
        self.card.frame.pack(fill='both', expand=True)
        body, self.values, self.labels = self.card.body, {}, {}
        self.boxes = tuple(ttk.LabelFrame(body, text=title, padding=(10, 4, 10, 8)) for title in ('Regionskenntnis', 'Bewertungsfähigkeiten'))
        self.grades(self.boxes[0], REGION_COLUMNS, 'knowledge', staff_mod.REGIONS)
        self.grades(self.boxes[1], EVAL_COLUMNS, 'evaluation', [name.rsplit(' - ', 1)[-1] for name in staff_mod.EVAL_SKILLS])
        self.note_label = fit_text(ttk.Label(body, textvariable=self.note, foreground=MUTED, justify='left', wraplength=700), 1200)
        self.wide = None
        self.card.watch()
        self.card.follow_wheel(body)

    def grades(self, box, columns, kind, names):
        for column, blocks in enumerate(columns):
            stack = ttk.Frame(box)
            stack.grid(row=0, column=column, sticky='n', padx=(0 if column == 0 else 18, 0))
            row = 0
            for title, indices in blocks:
                ttk.Label(stack, text=title.upper(), foreground=HEADING).grid(row=row, column=0, columnspan=2, sticky='w',
                                                                             pady=(8 if row else 0, 1))
                for row, index in enumerate(indices, row+1):
                    label = self.labels[kind, index] = ttk.Label(stack, text=names[index])
                    label.grid(row=row, column=0, sticky='w', padx=(0, 10), pady=3)
                    variable = self.values[kind, index] = tk.StringVar()
                    ttk.Label(stack, textvariable=variable, font=(FONT_FAMILY, 10, 'bold'), width=3).grid(row=row, column=1, sticky='w')
                row += 1

    def arrange(self, width):
        """Both boxes side by side; in a narrow window one below the other."""
        regions, skills = self.boxes
        wide = width >= regions.winfo_reqwidth()+skills.winfo_reqwidth()+10
        if wide != self.wide:
            self.wide = wide
            regions.grid(row=0, column=0, sticky='nsew', padx=(0, 10 if wide else 0))
            skills.grid(row=0 if wide else 1, column=1 if wide else 0, sticky='nsew', pady=(0 if wide else 8, 0))
            self.note_label.grid(row=2, column=0, columnspan=2, sticky='ew', pady=(6, 0))
            for column, weight in ((0, 1), (1, int(wide))):             # so that the note wraps instead of widening the card
                self.card.body.columnconfigure(column, weight=weight)

    def place_divider(self):
        """The first time: room for every column of the list, but never so much that the card on the right is cut off."""
        self.panes.update_idletasks()
        if self.divided or not self.panes.winfo_ismapped():
            return
        self.divided = True
        table = sum(width for *_, width in COLUMNS)+self.bar.winfo_reqwidth()+20
        card = max(box.winfo_reqwidth() for box in self.boxes)+self.card.bar.winfo_reqwidth()+20
        self.panes.sashpos(0, max(200, min(table, self.panes.winfo_width()-card)))

    # ------------------------------------------------------------------ list
    def refresh(self):
        """The view was opened, or another save."""
        if self.page.doc is not self.known:
            self.known, self.person = self.page.doc, None
            self.people_by_id, self.reason = self.known.free_scouts if self.known is not None else ({}, '')
        self.fill()

    def discard(self):
        """Another save is being loaded."""
        self.known, self.people_by_id, self.reason, self.person = None, {}, '', None

    def rank(self, scout):
        names = scout.last.casefold(), scout.first.casefold()
        if self.order == 'name':
            return names
        if self.order == 'group':
            return scouts_mod.GROUP_NAMES[scout.group].casefold()
        return scout.evaluation[SKILLS[self.order]] if self.order in SKILLS else getattr(scout, self.order)

    def fits(self, scout):
        group, grade = self.filters['group'].get(), self.filters['grade'].get()
        name = scout.name.casefold()
        return (group in (ALL, scouts_mod.GROUP_NAMES[scout.group]) and (grade == ALL or scout.grade >= GRADES[grade])
                and all(word in name for word in self.search.get().casefold().split()))

    def cells(self, scout):
        return (scout.name, grade_text(scout.grade), scout.age, scouts_mod.GROUP_NAMES[scout.group],
                *(grade_text(scout.evaluation[index]) for index in SKILLS.values()))

    def fill(self):
        self.people.delete(*self.people.get_children())
        shown = sorted(filter(self.fits, self.people_by_id.values()), key=lambda s: (s.last.casefold(), s.first.casefold(), s.id))
        shown.sort(key=self.rank, reverse=self.falling)
        for scout in shown:
            self.people.insert('', 'end', iid=str(scout.id), values=self.cells(scout))
        for key, title, _ in COLUMNS:
            self.people.heading(key, text=title+(('' if key in SKILLS else ' ')+('▼' if self.falling else '▲') if key == self.order else ''))
        self.counter.set(f'{len(shown)} / {len(self.people_by_id)} Scouts')
        if shown and not self.people.exists(str(self.person)):
            self.person = shown[0].id
        elif not shown:
            self.person = None
        if self.person is not None:
            self.people.selection_set(str(self.person))
            self.people.see(str(self.person))
        self.show()

    def heading_clicked(self, column):
        """Sort by a column, a second click turns it around. Grades begin with the best."""
        self.falling = not self.falling if column == self.order else column not in ('name', 'age', 'group')
        self.order = column
        self.fill()

    def clear_filters(self):
        self.search.set('')
        for variable in self.filters.values():
            variable.set(ALL)

    def chosen(self):
        rows = self.people.selection()
        if rows and int(rows[0]) != self.person:
            self.person = int(rows[0])
            self.show()

    # ------------------------------------------------------------------ card
    def show(self):
        scout = self.people_by_id.get(self.person)
        self.title.set(scout.name if scout else '')
        if scout:
            self.subtitle.set(' · '.join(('Ehemaliger Spieler' if scout.player else 'Scout', scouts_mod.GROUP_NAMES[scout.group],
                                          'Ohne Vertrag', f'GES {grade_text(scout.grade)}', f'Alter {scout.age}')))
        else:
            self.subtitle.set(self.reason or ('Kein Scout passt zu Suche und Filtern.' if self.people_by_id else ''))
        for (kind, index), variable in self.values.items():
            variable.set(grade_text(getattr(scout, kind)[index]) if scout else '')
        for region, group in staff_mod.REGION_GROUPS.items():
            self.labels['knowledge', region].configure(foreground=ACCENT if scout and group == scout.group else TEXT)
        self.note.set(NOTE+(f'\nHeißt nach der Verpflichtung {scout.signed}.' if scout and scout.signed else ''))

    def set_busy(self, busy):
        self.search_entry.configure(state='disabled' if busy else 'normal')
        for box in self.filter_boxes.values():
            box.configure(state='disabled' if busy else 'readonly')
        self.clear_button.configure(state='disabled' if busy else 'normal')
