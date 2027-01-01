"""Edit values directly in a table (23.12.2026, user request: no extra windows, no staging buttons).

CellEditor lays an input field over the double-clicked cell of a Treeview. The page decides what a cell offers:

cell(row, column)          None = nothing to edit, a text = why not (shown as note),
                           dict(text=..., choices=None, width=60, justify='left') = the field to open
commit(row, column, text)  takes the new text over and refreshes the table; only called when the text changed
"""
import tkinter as tk
from tkinter import font as tkfont, ttk

WHEEL = ('<MouseWheel>', '<Button-4>', '<Button-5>')


def no_wheel(*widgets):
    """Values apply at once, so the mouse wheel over a closed list or a number field must not change them."""
    for widget in widgets:
        for event in WHEEL:
            widget.bind(event, lambda _event: 'break')


class NameMarks:
    """Small coloured marks behind the text of one column, for example (C) and (A) behind the player names.

    A Treeview only knows one colour per row, so each mark is a label laid over its cell. It follows scrolling, sorting,
    selection and column width and hands the mouse on to the table."""

    def __init__(self, tree, column, bars=(), normal=('#1a3449', '#eef3f6'), selected=('#e4e8eb', '#0f1e2b'), font=None):
        """bars: (vertical, horizontal) scrollbar; normal, selected: background and text colour of the rows."""
        self.tree, self.column, self.normal, self.selected = tree, column, normal, selected
        self.root = tree.nametowidget('.')      # jobs belong to the window, which cancels them when it closes
        self.font = tkfont.Font(root=tree, font=font or 'TkDefaultFont')
        self.marks = {}         # row -> (text, colour, colour on a selected row)
        self.labels = {}        # row -> label
        self.waiting = None
        for event in ('<<TreeviewSelect>>', '<Configure>', '<Map>', '<B1-Motion>', '<ButtonRelease-1>'):
            tree.bind(event, lambda _event: self.later(), add='+')
        tree.bind('<Destroy>', lambda _event: self.forget(), add='+')
        for option, bar in zip(('yscrollcommand', 'xscrollcommand'), bars):
            tree.configure(**{option: lambda first, last, bar=bar: (bar.set(first, last), self.later())})

    def show(self, marks):
        self.marks = dict(marks)
        for row in set(self.labels)-set(self.marks):
            self.labels.pop(row).destroy()
        self.later()

    def forget(self):
        if self.waiting is not None:
            self.root.after_cancel(self.waiting)
            self.waiting = None

    def later(self):
        if self.waiting is None and (self.marks or self.labels):
            self.waiting = self.root.after_idle(self.place)

    def place(self):
        self.waiting = None
        chosen = self.tree.selection()
        for row, (text, colour, dark) in self.marks.items():
            box = self.tree.bbox(row, self.column) if self.tree.exists(row) else ''
            label = self.labels.get(row)
            if not box:
                if label is not None:
                    label.place_forget()
                continue
            if label is None:
                label = self.labels[row] = tk.Label(self.tree, bd=0, padx=0, pady=0, font=self.font)
                for event in ('<Button-1>', '<Double-1>', '<Button-3>', *WHEEL):
                    label.bind(event, lambda e, name=event: self.pass_on(e, name))
            back = (self.selected if row in chosen else self.normal)[0]
            label.configure(text=text, background=back, foreground=dark if row in chosen else colour)
            x, y, width, height = box
            size = self.font.measure(text)
            at = min(4+self.font.measure(self.tree.set(row, self.column))+6, width-size-2)     # 4 = inner margin of a cell
            label.place(x=x+max(0, at), y=y+1, width=size, height=height-2)

    def pass_on(self, event, name):
        x, y = event.x+event.widget.winfo_x(), event.y+event.widget.winfo_y()
        options = {'x': x, 'y': y, 'rootx': event.x_root, 'rooty': event.y_root}
        if name == '<MouseWheel>':
            options['delta'] = event.delta
        self.tree.event_generate(name, **options)
        return 'break'


class CellEditor:
    def __init__(self, tree, cell, commit, note, ready=lambda: True, bars=()):
        """bars: (vertical, horizontal) scrollbar of the table, so that the open field follows the scrolling."""
        self.tree, self.cell, self.commit, self.note, self.ready = tree, cell, commit, note, ready
        self.widget = None        # open field (ttk.Entry or ttk.Combobox)
        self.variable = None      # its StringVar (Combobox only: a free text must not pass the translation)
        self.position = None      # (row, column) of the open field
        self.before = ''          # text when the field was opened
        self.minimum = 60
        self.waiting = None       # after_idle job that moves the field
        tree.bind('<Double-1>', self.double_click)
        for event in WHEEL:
            tree.bind(event, lambda _event: self.finish(True) and None, add='+')
        tree.bind('<Configure>', lambda _event: self.later(), add='+')
        tree.bind('<Destroy>', lambda _event: self.forget(), add='+')
        for option, bar in zip(('yscrollcommand', 'xscrollcommand'), bars):
            tree.configure(**{option: lambda first, last, bar=bar: self.scrolled(bar, first, last)})

    # ------------------------------------------------------------------ table geometry
    def columns(self):
        shown = self.tree.cget('displaycolumns')
        shown = (shown,) if isinstance(shown, str) else tuple(str(c) for c in shown)
        return tuple(str(c) for c in self.tree.cget('columns')) if shown == ('#all',) else shown

    def scrolled(self, bar, first, last):
        bar.set(first, last)
        self.later()

    def later(self):
        if self.widget is not None and self.waiting is None:
            self.waiting = self.tree.after_idle(self.follow)

    def follow(self):
        """Keep the open field over its cell; a cell that is no longer visible ends the input."""
        self.waiting = None
        if self.widget is None:
            return
        box = self.box()
        if box:
            self.place(box)
        else:
            self.finish(True)

    def box(self):
        row, column = self.position
        return self.tree.bbox(row, column) if self.tree.exists(row) else ''

    def show(self, row, column):
        """Scroll the cell into view."""
        tree = self.tree
        tree.see(row)
        columns = self.columns()
        widths = [int(tree.column(c, 'width')) for c in columns]
        start = sum(widths[:columns.index(column)])
        if 'tree' in str(tree.cget('show')):
            start += int(tree.column('#0', 'width'))
            widths.append(int(tree.column('#0', 'width')))
        total, visible = sum(widths), tree.winfo_width()
        left, width = tree.xview()[0]*total, int(tree.column(column, 'width'))
        if start < left or width > visible:
            tree.xview_moveto(start/total)
        elif start+width > left+visible:
            tree.xview_moveto((start+width-visible)/total)
        tree.update_idletasks()

    def place(self, box):
        x, y, width, height = box
        width = max(width, self.minimum)
        x = max(0, min(x, self.tree.winfo_width()-width))
        self.widget.place(x=x, y=y-1, width=width, height=height+2)

    # ------------------------------------------------------------------ opening and closing
    def double_click(self, event):
        if self.tree.identify_region(event.x, event.y) != 'cell':
            return None
        row, number = self.tree.identify_row(event.y), int(self.tree.identify_column(event.x)[1:])
        if row and number:
            self.begin(row, self.columns()[number-1])
        return 'break'

    def offer(self, row, column):
        return self.cell(row, column) if self.ready() and self.tree.exists(row) else None

    def begin(self, row, column):
        """Open the field of one cell; True when it is open."""
        self.finish(True)
        offer = self.offer(row, column)
        if not isinstance(offer, dict):
            if offer:
                self.note(offer)
            return False
        self.show(row, column)
        self.position = row, column
        box = self.box()
        if not box:
            self.position = None
            return False
        self.tree.selection_set(row)
        self.before, self.minimum = str(offer['text']), offer.get('width', 60)
        choices, justify = offer.get('choices'), offer.get('justify', 'left')
        if choices:
            self.variable = tk.StringVar(master=self.tree, value=self.before)
            widget = ttk.Combobox(self.tree, textvariable=self.variable, values=list(choices), state='readonly',
                                  height=min(20, len(choices)))
            widget.bind('<<ComboboxSelected>>', lambda _event: self.finish(True))
            widget.after(60, self.drop_down, widget)
        else:
            self.variable = None
            widget = ttk.Entry(self.tree, justify=justify)
            widget.insert(0, self.before)
            widget.selection_range(0, 'end')
        self.widget = widget
        no_wheel(widget)
        for event, action in (('<Return>', lambda _event: self.key(True)), ('<KP_Enter>', lambda _event: self.key(True)),
                              ('<Escape>', lambda _event: self.key(False)), ('<Tab>', lambda _event: self.step(1)),
                              ('<Shift-Tab>', lambda _event: self.step(-1)),
                              ('<FocusOut>', lambda _event: widget.after_idle(self.left, widget))):
            widget.bind(event, action)
        self.place(box)
        widget.focus_set()
        return True

    def drop_down(self, widget):
        """Open the list right away, so that one double click is enough to choose."""
        if self.widget is widget and widget.winfo_viewable():
            try:
                widget.tk.call('ttk::combobox::Post', widget)
            except tk.TclError:
                pass              # the list still opens with a click

    def key(self, commit):
        self.finish(commit)
        return 'break'

    def left(self, widget):
        """The field lost the focus: take the text over, except while its own list is open or another program is used."""
        if self.widget is not widget:
            return
        focus = str(self.tree.tk.call('focus'))
        if focus and focus != str(widget) and not focus.startswith(f'{widget}.'):
            self.finish(True)

    def finish(self, commit):
        """Close the open field. False when its text could not be taken over."""
        widget, self.widget = self.widget, None
        if widget is None:
            return True
        row, column = self.position
        self.position = None
        text = self.variable.get() if self.variable is not None else widget.get()
        focused = str(self.tree.tk.call('focus')).startswith(str(widget))
        if self.variable is not None:       # close an open list first, else the window loses the focus with it
            try:
                widget.tk.call('ttk::combobox::Unpost', widget)
            except tk.TclError:
                pass
        self.variable = None
        widget.destroy()
        if focused:
            self.tree.focus_set()
        if commit and text != self.before:
            return bool(self.commit(row, column, text))
        return True

    def forget(self):
        """The table is being destroyed: nothing may be committed any more."""
        self.widget = self.variable = self.position = None

    def step(self, direction):
        """Tab / Shift+Tab: next or previous editable cell of the same row."""
        row, column = self.position
        columns = self.columns()
        self.finish(True)
        at = columns.index(column)+direction
        while 0 <= at < len(columns):
            if isinstance(self.offer(row, columns[at]), dict):
                self.begin(row, columns[at])
                break
            at += direction
        return 'break'
