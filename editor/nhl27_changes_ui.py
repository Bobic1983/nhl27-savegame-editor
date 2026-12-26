"""Section "Geändert" (23.12.2026, user request): every change with old and new value, to be undone one by one."""
import time
import tkinter as tk
from tkinter import ttk, messagebox

import nhl27_changes as C
import nhl27_i18n as i18n
from nhl27_theme import fit_text, MUTED

UNDO, UNDO_GROUP = '↩ zurücksetzen', '↩ alle zurücksetzen'
DOUBLE_CLICK = 0.5      # s; after an undo the next row moves up, a second click must not hit it


class ChangesPage:
    HINT = ('Klick auf „↩ zurücksetzen“ stellt den alten Wert wieder her, in der Zeile eines Spielers oder Teams alle '
            'seine Werte. Doppelklick öffnet die Stelle, an der der Wert steht.')
    EMPTY = 'Noch nichts geändert. Alles, was du im Editor änderst, steht danach hier und lässt sich einzeln zurücksetzen.'

    def __init__(self, app, parent):
        self.app = app
        self.rows = {}           # tree item -> Entry
        self.groups = {}         # tree item -> [Entry]
        self.closed = set()      # collapsed groups (tree items)
        self.shown = None        # entries currently drawn
        self.pressed = None      # (row, column) of the mouse button press
        self.blocked = 0         # time until which clicks are ignored
        self.undone = None       # (changes before, changes after) of the last undo
        self.frame = ttk.Frame(parent, padding=(18, 0, 18, 8))
        head = ttk.Frame(self.frame)
        head.pack(fill='x')
        ttk.Label(head, text='Geändert', font=('Bahnschrift', 18, 'bold')).pack(side='left')
        self.summary = tk.StringVar()
        ttk.Label(head, textvariable=self.summary, foreground=MUTED).pack(side='left', padx=(14, 0), pady=(6, 0))
        bar = ttk.Frame(self.frame)
        bar.pack(fill='x', pady=(8, 6))
        ttk.Label(bar, text='Suche').pack(side='left')
        self.search = tk.StringVar()
        self.search_entry = ttk.Entry(bar, textvariable=self.search, width=28)
        self.search_entry.pack(side='left', padx=(8, 0))
        self.search.trace_add('write', lambda *_: self.refresh())
        self.all_button = ttk.Button(bar, text='Alles zurücksetzen …', style='Compact.TButton', command=self.undo_all)
        self.all_button.pack(side='right')
        self.selected_button = ttk.Button(bar, text='Ausgewählte zurücksetzen', style='Compact.TButton',
                                          command=self.undo_selected)
        self.selected_button.pack(side='right', padx=6)
        self.redo_button = ttk.Button(bar, text='Rückgängig', style='Compact.TButton', command=self.redo)
        self.redo_button.pack(side='right')
        self.note = tk.StringVar(value=self.HINT)
        fit_text(ttk.Label(self.frame, textvariable=self.note, wraplength=1000, foreground=MUTED, justify='left'), 1000).pack(
            side='bottom', fill='x', pady=(6, 0))
        table = ttk.Frame(self.frame)
        table.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(table, columns=('before', 'after', 'undo'), show='tree headings', selectmode='extended')
        self.tree.heading('#0', text='Was', anchor='w')
        self.tree.column('#0', width=430, minwidth=200)
        for key, title, width in (('before', 'Vorher', 230), ('after', 'Nachher', 230), ('undo', '', 170)):
            self.tree.heading(key, text=title, anchor='w')
            self.tree.column(key, width=width, minwidth=90, anchor='w', stretch=key != 'undo')
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        scroll.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.tag_configure('group', font=('Bahnschrift', 11, 'bold'), background='#21425a')
        self.tree.tag_configure('follows', foreground=MUTED)
        self.tree.bind('<ButtonPress-1>', self.press, add='+')
        self.tree.bind('<ButtonRelease-1>', self.release, add='+')
        self.tree.bind('<Double-1>', self.double_click)
        self.tree.bind('<Return>', lambda _event: self.open(self.tree.focus()))
        self.tree.bind('<Delete>', lambda _event: self.undo_selected())
        self.tree.bind('<Motion>', self.motion)
        self.tree.bind('<<TreeviewOpen>>', lambda _event: self.closed.discard(self.tree.focus()))
        self.tree.bind('<<TreeviewClose>>', lambda _event: self.closed.add(self.tree.focus()))
        self.tree.bind('<<TreeviewSelect>>', lambda _event: self.set_busy(self.app.busy))

    # ------------------------------------------------------------------ table
    def available(self):
        return self.app.is_nhl27 and self.app.document is not None

    def visible(self):
        return self.app.active_section == 'changes'

    def load(self):
        """A new save is open."""
        self.closed.clear()
        self.undone = None
        self.search.set('')
        self.note.set(self.HINT)
        self.refresh()

    def matching(self, entries):
        words = self.search.get().casefold().split()
        if not words:
            return entries

        def text(entry):
            parts = (entry.title, C.KIND_NAMES[entry.group[0]], entry.label, entry.before, entry.after)
            return ' '.join((*parts, *map(i18n.tr, parts))).casefold()
        return [entry for entry in entries if all(word in text(entry) for word in words)]

    def refresh(self):
        """Draw the current changes; open groups, selection and scroll position stay as they are."""
        entries = self.app.change_entries if self.available() else []
        number = C.count(entries)
        self.summary.set('' if not number else C.count_text(number))
        if not entries and self.available():
            self.note.set(self.EMPTY)
        elif self.note.get() == self.EMPTY:
            self.note.set(self.HINT)
        tree, selection, top = self.tree, set(self.tree.selection()), self.tree.yview()[0]
        tree.delete(*tree.get_children())
        self.rows, self.groups = {}, {}
        for entry in self.matching(entries):
            head = 'g|' + '|'.join(map(str, entry.group))
            if head not in self.groups:
                self.groups[head] = []
                tree.insert('', 'end', iid=head, open=head not in self.closed, tags=('group',))
            self.groups[head].append(entry)
            self.rows[entry.id] = entry
            tree.insert(head, 'end', iid=entry.id, text=entry.label, tags=() if entry.keys else ('follows',),
                        values=(entry.before, entry.after, UNDO if entry.keys else entry.automatic))
        for head, members in self.groups.items():
            own = C.count(members)
            kind = C.KIND_NAMES[members[0].group[0]]
            title = members[0].title if members[0].group[0] in ('draft', 'league') else f'{members[0].title} · {kind}'
            tree.item(head, text=f'{title} · {C.count_text(own)}', values=('', '', UNDO_GROUP if own > 1 else UNDO))
        tree.selection_set([row for row in selection if tree.exists(row)])
        tree.yview_moveto(top)
        self.set_busy(self.app.busy)

    def set_busy(self, busy):
        ready = self.available() and not busy
        changes = ready and bool(self.app.document.pending)
        self.search_entry.configure(state='normal' if ready else 'disabled')
        self.all_button.configure(state='normal' if changes else 'disabled')
        self.selected_button.configure(state='normal' if ready and self.chosen(self.tree.selection()) else 'disabled')
        self.redo_button.configure(state='normal' if ready and self.undone
                                   and self.app.document.pending == self.undone[1] else 'disabled')

    # ------------------------------------------------------------------ mouse
    def press(self, event):
        self.pressed = self.tree.identify_row(event.y), self.tree.identify_column(event.x)

    def release(self, event):
        row, column = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
        if (row, column) != self.pressed or column != '#3' or not row or self.tree.identify_region(event.x, event.y) != 'cell':
            return
        if time.monotonic() >= self.blocked:
            self.undo(self.chosen([row]))

    def double_click(self, event):
        row, column = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
        if row in self.rows and column != '#3':
            self.open(row)
        return 'break' if row in self.rows or column == '#3' else None

    def motion(self, event):
        row, column = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
        hand = column == '#3' and (row in self.groups or row in self.rows and self.rows[row].keys)
        self.tree.configure(cursor='hand2' if hand else '')

    def open(self, row):
        """Show the place in the editor where the value of this row stands."""
        if row in self.rows and not self.app.busy:
            self.app.show_change(self.rows[row])

    # ------------------------------------------------------------------ undo
    def chosen(self, rows):
        """Entries behind the given table rows; a group stands for the entries drawn below it (the search may hide some)."""
        entries = []
        for row in rows:
            entries += self.groups.get(row) or ([self.rows[row]] if row in self.rows else [])
        return list({entry.id: entry for entry in entries if entry.keys}.values())

    def undo(self, entries):
        if not entries or self.app.busy or not self.available():
            return False
        doc, before = self.app.document, dict(self.app.document.pending)
        try:
            C.reset(doc, entries)
        except ValueError as error:
            messagebox.showerror('Nicht zurückgesetzt', f'{error}\n\nSetze die zugehörigen Werte zusammen zurück '
                                 '(mehrere Zeilen mit Strg auswählen oder die ganze Gruppe).', parent=self.app.root)
            return False
        first = entries[0]
        self.done(before, f'Zurückgesetzt: {first.title}, {first.label}.' if len(entries) == 1
                  else f'{len(entries)} Änderungen zurückgesetzt.')
        return True

    def undo_selected(self):
        return self.undo(self.chosen(self.tree.selection()))

    def undo_all(self):
        if self.app.busy or not self.available() or not self.app.document.pending:
            return False
        if not messagebox.askyesno('Alles zurücksetzen', 'Wirklich alle Änderungen zurücksetzen? '
                                   'Bereits gespeicherte Ordner bleiben erhalten.', parent=self.app.root):
            return False
        before = dict(self.app.document.pending)
        C.reset_all(self.app.document)
        self.done(before, 'Alle Änderungen zurückgesetzt.')
        return True

    def redo(self):
        """Take the last undo back, as long as nothing else was changed since."""
        doc = self.app.document
        if self.app.busy or not self.available() or not self.undone or doc.pending != self.undone[1]:
            return False
        doc._set_pending(dict(self.undone[0]))
        self.undone = None
        self.app.after_reset()
        self.note.set('Die zurückgesetzten Änderungen gelten wieder.')
        self.app.status.set(self.note.get())
        return True

    def done(self, before, message):
        self.undone = before, dict(self.app.document.pending)
        self.blocked = time.monotonic()+DOUBLE_CLICK
        self.app.after_reset()
        self.note.set(message + ' „Rückgängig“ holt es zurück.')
        self.app.status.set(message)
