"""Context menu in the look of the editor (30.12.2026, user: the grey Windows menu was "wie ein Fremdkörper").

Windows draws the frame and the lines of a tk.Menu itself, always light. This one is a small window of our own: grey-blue box,
the light selection bar of the tables, and marks such as (C) in their own colour. It takes the same calls as tk.Menu, as far
as the editor needs them."""
import ctypes
import re
import sys
import tkinter as tk
from ctypes import wintypes

from nhl27_i18n import tr
from nhl27_theme import FONT, LINE_STRONG, RAISED, SELECT, SELECT_TEXT, TEXT


def screen_at(widget, x, y):
    """Left, top, right, bottom of the usable screen that shows this point."""
    if sys.platform == 'win32':
        class Info(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('whole', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
        user, info = ctypes.WinDLL('user32'), Info(size=ctypes.sizeof(Info))
        user.MonitorFromPoint.argtypes, user.MonitorFromPoint.restype = [wintypes.POINT, wintypes.DWORD], wintypes.HANDLE
        user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Info)]
        if user.GetMonitorInfoW(user.MonitorFromPoint(wintypes.POINT(x, y), 2), ctypes.byref(info)):      # 2 = the nearest one
            return info.work.left, info.work.top, info.work.right, info.work.bottom
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


class Menu:
    COLUMN = 17                     # a longer menu stands in columns (the clubs for a transfer)

    def __init__(self, parent):
        self.parent, self.root = parent, parent.nametowidget('.')
        self.entries = []           # (label, command, marks), None = line
        self.window, self.rows, self.owner, self.active = None, {}, {}, None
        self.armed = self.waiting = None
        self.root.bind('<Button>', lambda _event: self.close() if self.armed else None, add='+')
        parent.bind('<Destroy>', lambda event: self.close() if event.widget is parent else None, add='+')

    # ------------------------------------------------------- the calls of tk.Menu
    def delete(self, _first=0, _last='end'):
        """Always the whole menu."""
        self.close()
        self.entries = []

    def add_command(self, label, command, marks=None):
        """marks: {text in the label: (colour, colour on the selection bar)}."""
        self.entries.append((label, command, marks or {}))

    def add_separator(self):
        self.entries.append(None)

    def index(self, _end='end'):
        return len(self.entries)-1 if self.entries else None

    def type(self, index):
        return 'command' if self.entries[index] else 'separator'

    def entrycget(self, index, option):
        return {'label': self.entries[index][0]}[option]

    def invoke(self, index):
        command = self.entries[index][1]
        self.close(back=True)
        return command()

    def grab_release(self):
        """Nothing is grabbed: a click anywhere else takes the focus away, and that closes the menu."""

    # ------------------------------------------------------------------ the window
    def tk_popup(self, x, y):
        self.close()
        window = self.window = tk.Toplevel(self.parent, bg=LINE_STRONG)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes('-topmost', True)
        body = tk.Frame(window, bg=RAISED, pady=4)
        body.pack(padx=1, pady=1)
        column = body
        for index, entry in enumerate(self.entries):
            if len(self.entries) > self.COLUMN and index % self.COLUMN == 0:
                column = tk.Frame(body, bg=RAISED)
                column.pack(side='left', anchor='n')
            if entry is None:
                tk.Frame(column, bg=LINE_STRONG, height=1).pack(fill='x', padx=10, pady=4)
            else:
                self.add_row(column, index, *entry)
        window.update_idletasks()
        width, height = window.winfo_reqwidth(), window.winfo_reqheight()
        left, top, right, bottom = screen_at(window, x, y)
        x, y = x if x+width <= right else x-width, y if y+height <= bottom else y-height
        window.geometry(f'+{max(left, x)}+{max(top, y)}')
        window.bind('<Motion>', lambda event: self.select(self.owner.get(event.widget)))
        window.bind('<Leave>', lambda event: self.select(self.row_at(event)))
        window.bind('<ButtonRelease-1>', self.clicked)
        window.bind('<Key>', self.pressed)
        window.bind('<FocusOut>', lambda _event: self.close())
        window.deiconify()
        window.lift()
        window.focus_force()
        self.waiting = self.root.after_idle(self.arm)       # not yet for the click that opens the menu

    def add_row(self, body, index, label, _command, marks):
        row = tk.Frame(body, bg=RAISED, padx=16, pady=5)
        row.pack(fill='x')
        parts = re.split('('+'|'.join(map(re.escape, marks))+')', tr(label)) if marks else [tr(label)]
        self.rows[index] = row, [(tk.Label(row, text=part, font=FONT, bg=RAISED, bd=0, padx=0, pady=0), *marks.get(part, (TEXT, SELECT_TEXT)))
                                 for part in parts if part]
        self.owner[row] = index
        for text, colour, _dark in self.rows[index][1]:
            text.configure(fg=colour)
            text.pack(side='left')
            self.owner[text] = index

    def arm(self):
        self.armed, self.waiting = True, None

    def close(self, back=False):
        """back: return the focus to the editor; not after a click elsewhere, which has already moved it."""
        window, self.window = self.window, None
        if self.waiting is not None:
            self.root.after_cancel(self.waiting)
        self.armed = self.waiting = self.active = None
        self.rows, self.owner = {}, {}
        if window is not None:
            if back:
                self.root.focus_lastfor().focus_force()
            window.destroy()

    def select(self, index):
        if index == self.active:
            return
        for number, chosen in ((self.active, False), (index, True)):
            if number is not None:
                row, parts = self.rows[number]
                row.configure(bg=SELECT if chosen else RAISED)
                for text, colour, dark in parts:
                    text.configure(bg=SELECT if chosen else RAISED, fg=dark if chosen else colour)
        self.active = index

    def step(self, way):
        numbers = list(self.rows)
        at = numbers.index(self.active)+way if self.active is not None else 0 if way > 0 else -1
        self.select(numbers[at % len(numbers)])

    def pressed(self, event):
        if event.keysym in ('Up', 'Down'):
            self.step(1 if event.keysym == 'Down' else -1)
        elif event.keysym == 'Escape':
            self.close(back=True)
        elif event.keysym in ('Return', 'KP_Enter') and self.active is not None:
            self.invoke(self.active)

    def row_at(self, event):
        for index, (row, _parts) in self.rows.items():
            if 0 <= event.x_root-row.winfo_rootx() < row.winfo_width() and 0 <= event.y_root-row.winfo_rooty() < row.winfo_height():
                return index
        return None

    def clicked(self, event):
        index = self.row_at(event)
        if index is not None:
            self.invoke(index)
