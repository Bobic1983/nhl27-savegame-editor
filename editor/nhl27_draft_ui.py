"""League tab "Draft-Reihenfolge": reorder the picks of one round of the coming draft after the lottery.

Mapping and probe L1 (05.12.2026): the lottery result is the pick number (pickoverall) in leaguedraftpick; a swap of
two first-round picks was shown by the game (Quebec on pick 1, "NHL lebt"). The draft itself is not confirmed yet.
"""
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_draft as draft_mod


class DraftPage:
    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent, padding=(0, 6, 0, 0))
        ttk.Label(self.frame, text='Liga · Draft-Reihenfolge', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        ttk.Label(self.frame, text='Die Draft-Lotterie legt die Reihenfolge fest und speichert sie im Save. Danach kannst du '
                  'hier die Picks einer Runde umsortieren: Die Picknummern bleiben, nur die Teams darauf tauschen. Erst nach '
                  'der Lotterie und vor dem ersten Pick der Runde. Im Spiel bestätigt: Anzeige der Reihenfolge (Probe L1); '
                  'der Draft selbst ist noch nicht getestet.', wraplength=980).pack(anchor='w', pady=(4, 6))
        bar = ttk.Frame(self.frame)
        bar.pack(fill='x', pady=(0, 6))
        ttk.Label(bar, text='Runde').pack(side='left')
        self.round_choice = tk.StringVar()
        self.round_box = ttk.Combobox(bar, textvariable=self.round_choice, state='readonly', width=5)
        self.round_box.pack(side='left', padx=(6, 12))
        self.round_box.bind('<<ComboboxSelected>>', lambda _: self.fill())
        self.buttons = {}
        for key, text, command in [('standings', 'Ohne Lotterie (Schlechtester zuerst)', self.without_lottery),
                                   ('first', 'Auf Pick 1', lambda: self.move('first')),
                                   ('up', 'Nach oben', lambda: self.move(-1)),
                                   ('down', 'Nach unten', lambda: self.move(1)),
                                   ('reset', 'Alle Draft-Änderungen verwerfen', self.reset)]:
            button = ttk.Button(bar, text=text, command=command)
            button.pack(side='left', padx=(0, 6))
            self.buttons[key] = button
        self.note = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.note, wraplength=980).pack(anchor='w', pady=(0, 6))
        holder = ttk.Frame(self.frame)
        holder.pack(fill='both', expand=True)
        columns = [('pick', 'Pick', 60), ('round_pick', 'In Runde', 70), ('team', 'Ursprungsteam', 220),
                   ('owner', 'Besitzer', 220), ('before', 'Vorher', 80)]
        self.table = ttk.Treeview(holder, columns=tuple(c[0] for c in columns), show='headings', selectmode='browse')
        for key, title, width in columns:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=40, stretch=key in ('team', 'owner'))
        scroll = ttk.Scrollbar(holder, orient='vertical', command=self.table.yview)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.configure(yscrollcommand=scroll.set)

    @property
    def doc(self):
        return self.app.document

    @property
    def draft(self):
        doc = self.doc
        return getattr(doc, 'draft', None) if doc is not None and getattr(self.app, 'is_nhl27', False) else None

    def load(self):
        draft = self.draft
        rounds = draft.rounds(draft.year) if draft is not None and draft.year is not None else []
        self.round_box.configure(values=[str(r) for r in rounds])
        if self.round_choice.get() not in {str(r) for r in rounds}:
            self.round_choice.set(str(rounds[0]) if rounds else '')
        self.fill()

    def current_round(self):
        text = self.round_choice.get()
        return int(text) if text.isdigit() else None

    def order(self):
        """Rows of the shown round in the staged order."""
        draft, rnd = self.draft, self.current_round()
        picks = draft.round_picks(draft.year, rnd)
        return [p.row for p in sorted(picks, key=lambda p: self.doc.draft_overall(p.row))]

    def editable(self):
        draft, rnd = self.draft, self.current_round()
        return (draft is not None and rnd is not None and not self.app.busy
                and self.doc.draft_round_editable(draft.year, rnd))

    def fill(self, select=None):
        selected = select if select is not None else (self.table.selection() or (None,))[0]
        self.table.delete(*self.table.get_children())
        draft, rnd = self.draft, self.current_round()
        if draft is None:
            self.note.set('In diesem Save wurde keine eindeutige Draft-Tabelle gefunden.' if self.doc is not None else '')
            self.set_busy(self.app.busy)
            return
        if rnd is None:
            self.note.set('Keine Draft-Picks im Save.')
            self.set_busy(self.app.busy)
            return
        doc = self.doc
        first = min(p.overall for p in draft.round_picks(draft.year, rnd))
        for row in self.order():
            pick = draft.picks[row]
            now = doc.draft_overall(row)
            self.table.insert('', 'end', iid=str(row), values=(
                now+1, now-first+1, doc.team_name(pick.orig) + (' *' if now != pick.overall else ''),
                doc.team_name(doc.pick_owner(row)), pick.overall+1 if now != pick.overall else ''))
        if selected is not None and self.table.exists(str(selected)):
            self.table.selection_set(str(selected))
            self.table.see(str(selected))
        title = f'Draft {draft_mod.season(draft.year)}, Runde {rnd}. '
        if not draft.lottery_done():
            self.note.set(title + 'Die Lotterie hat in diesem Save noch nicht stattgefunden (Reihenfolge ist ein Platzhalter). '
                          'Bitte im Spiel bis nach der Lotterie spielen und speichern.')
        elif not doc.draft_round_editable(draft.year, rnd):
            self.note.set(title + 'In dieser Runde wurde schon gewählt, die Reihenfolge bleibt.')
        else:
            self.note.set(title + 'Pick auswählen und verschieben. * = geändert, „Vorher“ = Pick laut Lotterie.')
        self.set_busy(self.app.busy)

    def move(self, step):
        if not self.editable() or not self.table.selection():
            return False
        row = int(self.table.selection()[0])
        rows = self.order()
        position = rows.index(row)
        target = 0 if step == 'first' else position+step
        if not 0 <= target < len(rows) or target == position:
            return False
        rows.insert(target, rows.pop(position))
        try:
            self.doc.stage_draft_order(self.draft.year, self.current_round(), rows)
        except ValueError as error:
            messagebox.showerror('Draft-Reihenfolge', str(error), parent=self.app.root)
            return False
        self.fill(select=row)
        self.app.refresh_review()
        self.app.status.set('Draft-Reihenfolge geändert. Mit „Speichern …“ exportieren.')
        return True

    def without_lottery(self):
        """Round 1 like the standings (worst team first); later rounds already follow the standings."""
        draft = self.draft
        if draft is None or self.app.busy or not self.doc.draft_round_editable(draft.year, 1):
            return False
        try:
            self.doc.stage_draft_without_lottery()
        except ValueError as error:
            messagebox.showerror('Draft-Reihenfolge', str(error), parent=self.app.root)
            return False
        self.round_choice.set('1')
        self.fill()
        self.app.refresh_review()
        self.app.status.set('Runde 1 nach Tabelle geändert (ohne Lotterie). Mit „Speichern …“ exportieren.')
        return True

    def reset(self):
        if self.doc is None or self.app.busy or self.draft is None:
            return
        self.doc.reset_draft()
        self.fill()
        self.app.refresh_review()

    def set_busy(self, busy):
        enabled = not busy and self.editable()
        for key, button in self.buttons.items():
            if key == 'reset':
                button.configure(state='normal' if not busy and self.draft is not None else 'disabled')
            elif key == 'standings':
                draft = self.draft
                ok = not busy and draft is not None and self.doc.draft_round_editable(draft.year, 1)
                button.configure(state='normal' if ok else 'disabled')
            else:
                button.configure(state='normal' if enabled else 'disabled')
        self.round_box.configure(state='disabled' if busy or self.draft is None else 'readonly')
