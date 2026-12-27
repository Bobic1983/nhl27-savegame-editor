"""Look of the editor in the direction of the NHL 27 menus (06.12.2026, user: "sieht aus wie Windows XP",
"Farben und Texte aus dem Spiel ... nicht 1 zu 1, aber die Richtung").

Dark petrol-blue background, white text, Bahnschrift (DIN-like, close to the game's type), and the game's
selection style: a light grey bar with dark text. Applied once at the end of the editor start-up, so it
covers every page. The clam 3D bevels are removed by painting light/dark edges in the widget's own colour.
"""
import tkinter as tk
from tkinter import ttk

BG = '#13283a'           # page background (game: dark petrol blue)
HEADER = '#0b1b29'       # title bar
SURFACE = '#1a3449'      # tables, cards
FIELD = '#0f2131'        # entry fields
RAISED = '#284b64'       # buttons, unselected tabs (game: translucent grey-blue boxes)
RAISED_HOVER = '#36607d'
LINE = '#2f5470'
LINE_STRONG = '#4d7591'
TEXT = '#eef3f6'
MUTED = '#9db3c4'
SELECT = '#e4e8eb'       # game selection bar
SELECT_TEXT = '#0f1e2b'
ACCENT = '#4fb3e8'       # ice blue for focus and active filters
ACCENT_DARK = '#2d6a8a'
DISABLED_BG = '#1d3345'
DISABLED_FG = '#5f7789'
FONT_FAMILY = 'Bahnschrift'
FONT = (FONT_FAMILY, 10)
FONT_BOLD = (FONT_FAMILY, 10, 'bold')
HEADING = ('Bahnschrift SemiBold SemiConden', 11)

# Old light palette kept for modules that still import these names.
TEAL = ACCENT
TEAL_LIGHT = ACCENT_DARK
INK = TEXT


def fit_text(label, limit):
    """Break a note at the width the window leaves it (at most limit pixels) instead of cutting it off.
    The label must be packed with fill='x', so that its width follows the window and not its text."""
    def fit(event):
        width = max(120, min(limit, event.width))
        if str(label.cget('wraplength')) != str(width):
            label.configure(wraplength=width)
    label.bind('<Configure>', fit, add='+')
    return label


def flat(style, name, colour, border=LINE, **options):
    style.configure(name, background=colour, bordercolor=border, lightcolor=colour, darkcolor=colour, **options)


def button_map(style, name, normal, hover, pressed=SELECT, pressed_text=SELECT_TEXT, text=TEXT):
    style.map(name,
              background=[('disabled', DISABLED_BG), ('pressed', pressed), ('active', hover), ('!disabled', normal)],
              lightcolor=[('disabled', DISABLED_BG), ('pressed', pressed), ('active', hover)],
              darkcolor=[('disabled', DISABLED_BG), ('pressed', pressed), ('active', hover)],
              bordercolor=[('disabled', LINE), ('focus', ACCENT), ('active', LINE_STRONG)],
              foreground=[('disabled', DISABLED_FG), ('pressed', pressed_text), ('!disabled', text)])


def apply_theme(root):
    style = ttk.Style(root)
    root.configure(bg=BG)
    style.configure('.', background=BG, foreground=TEXT, font=FONT, troughcolor=FIELD, fieldbackground=FIELD,
                    selectbackground=SELECT, selectforeground=SELECT_TEXT, focuscolor=ACCENT,
                    insertcolor=TEXT, bordercolor=LINE, lightcolor=BG, darkcolor=BG)
    style.configure('TFrame', background=BG)
    style.configure('TLabel', background=BG, foreground=TEXT)

    # Buttons: grey-blue boxes like the game's menu tiles; pressed = light selection bar.
    for name in ('TButton', 'Compact.TButton'):
        flat(style, name, RAISED, relief='flat', borderwidth=1, foreground=TEXT, focusthickness=0)
        button_map(style, name, RAISED, RAISED_HOVER)
    style.configure('TButton', padding=(12, 6))
    # Primary action (Speichern): ice blue, so it is not mistaken for the selected section (light grey).
    flat(style, 'Accent.TButton', ACCENT, border=ACCENT, relief='flat', foreground=SELECT_TEXT,
         focusthickness=0, font=FONT_BOLD)
    button_map(style, 'Accent.TButton', ACCENT, '#7cc8f0', pressed=SELECT, text=SELECT_TEXT)
    # Small button in the same colour: a newer version of the editor is out.
    flat(style, 'Update.TButton', ACCENT, border=ACCENT, relief='flat', foreground=SELECT_TEXT,
         focusthickness=0, font=('Bahnschrift', 10), padding=(8, 3))
    button_map(style, 'Update.TButton', ACCENT, '#7cc8f0', pressed=SELECT, text=SELECT_TEXT)

    # Entry fields, comboboxes, spinboxes: dark fields, ice-blue border when focused.
    for name in ('TEntry', 'TCombobox', 'TSpinbox', 'Filter.TCombobox'):
        style.configure(name, fieldbackground=FIELD, background=RAISED, foreground=TEXT, bordercolor=LINE,
                        lightcolor=FIELD, darkcolor=FIELD, arrowcolor=TEXT, insertcolor=TEXT, padding=(5, 3),
                        selectbackground=ACCENT_DARK, selectforeground=TEXT)
        style.map(name,
                  fieldbackground=[('disabled', DISABLED_BG), ('readonly', FIELD)],
                  foreground=[('disabled', DISABLED_FG), ('readonly', TEXT)],
                  bordercolor=[('focus', ACCENT), ('hover', LINE_STRONG)],
                  lightcolor=[('focus', FIELD)], darkcolor=[('focus', FIELD)],
                  background=[('disabled', DISABLED_BG), ('pressed', SELECT), ('active', RAISED_HOVER)],
                  arrowcolor=[('disabled', DISABLED_FG), ('pressed', SELECT_TEXT)],
                  selectbackground=[('readonly !focus', FIELD), ('readonly', ACCENT_DARK)],
                  selectforeground=[('readonly', TEXT)])
    # Active player filter (not "Alle"): ice-blue field, visible at a glance.
    style.configure('ActiveFilter.TCombobox', fieldbackground=ACCENT_DARK, background=RAISED, foreground=TEXT,
                    bordercolor=ACCENT, lightcolor=ACCENT_DARK, darkcolor=ACCENT_DARK, arrowcolor=TEXT,
                    padding=(5, 3))
    style.map('ActiveFilter.TCombobox', fieldbackground=[('disabled', DISABLED_BG), ('readonly', ACCENT_DARK)],
              foreground=[('disabled', DISABLED_FG), ('readonly', TEXT)],
              background=[('pressed', SELECT), ('active', RAISED_HOVER)],
              selectbackground=[('readonly', ACCENT_DARK)], selectforeground=[('readonly', TEXT)])
    style.configure('Filter.TLabel', foreground=MUTED, background=BG)
    for option, value in (('*TCombobox*Listbox.background', SURFACE), ('*TCombobox*Listbox.foreground', TEXT),
                          ('*TCombobox*Listbox.selectBackground', SELECT),
                          ('*TCombobox*Listbox.selectForeground', SELECT_TEXT),
                          ('*TCombobox*Listbox.font', FONT), ('*TCombobox*Listbox.relief', 'flat')):
        root.option_add(option, value)

    # Check and radio buttons.
    for name in ('TCheckbutton', 'TRadiobutton'):
        style.configure(name, background=BG, foreground=TEXT, indicatorbackground=FIELD,
                        indicatorforeground=SELECT, upperbordercolor=LINE_STRONG, lowerbordercolor=LINE_STRONG,
                        focusthickness=0)
        style.map(name, background=[('active', BG)],
                  indicatorbackground=[('disabled', DISABLED_BG), ('pressed', ACCENT_DARK), ('selected', FIELD)],
                  indicatorforeground=[('disabled', DISABLED_FG)],
                  foreground=[('disabled', DISABLED_FG)])

    # Group frames: thin line, heading in the game's condensed caps style.
    flat(style, 'TLabelframe', BG, relief='solid', borderwidth=1)
    style.configure('TLabelframe.Label', background=BG, foreground=MUTED, font=HEADING)

    # Tables: dark rows, header like the game's column titles, light selection bar.
    style.configure('Treeview', background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, bordercolor=LINE,
                    lightcolor=SURFACE, darkcolor=SURFACE, borderwidth=0, font=FONT)
    style.map('Treeview', background=[('selected', SELECT)], foreground=[('selected', SELECT_TEXT)])
    flat(style, 'Treeview.Heading', BG, border=LINE, relief='flat', foreground=TEXT, font=HEADING, padding=6)
    style.map('Treeview.Heading', background=[('active', RAISED)],
              lightcolor=[('active', RAISED)], darkcolor=[('active', RAISED)])

    # Scrollbars: slim, no bevel.
    for name in ('Vertical.TScrollbar', 'Horizontal.TScrollbar'):
        flat(style, name, RAISED, border=FIELD, relief='flat', arrowcolor=MUTED, gripcount=0,
             troughcolor=FIELD, arrowsize=13)
        style.map(name, background=[('pressed', SELECT), ('active', RAISED_HOVER)],
                  lightcolor=[('pressed', SELECT), ('active', RAISED_HOVER)],
                  darkcolor=[('pressed', SELECT), ('active', RAISED_HOVER)],
                  arrowcolor=[('disabled', DISABLED_FG)])

    # Tabs and the section switch (Spieler/Teams/Liga): grey-blue tiles, selected = light bar.
    for name in ('TNotebook.Tab', 'Editor.TNotebook.Tab', 'Section.TRadiobutton'):
        style.configure(name, background=RAISED, foreground=TEXT, bordercolor=LINE, lightcolor=RAISED,
                        darkcolor=RAISED, relief='flat', focusthickness=0)
        style.map(name,
                  background=[('disabled', DISABLED_BG), ('selected', SELECT), ('active', RAISED_HOVER)],
                  foreground=[('disabled', DISABLED_FG), ('selected', SELECT_TEXT)],
                  lightcolor=[('selected', SELECT), ('active', RAISED_HOVER)],
                  darkcolor=[('selected', SELECT), ('active', RAISED_HOVER)],
                  bordercolor=[('selected', SELECT)], relief=[('selected', 'flat')])
    style.configure('Editor.TNotebook.Tab', font=FONT_BOLD)
    style.configure('Section.TRadiobutton', font=FONT_BOLD)
    style.configure('TNotebook', background=BG, bordercolor=LINE, lightcolor=BG, darkcolor=BG)
    style.configure('TPanedwindow', background=BG)
    style.configure('Sash', sashthickness=6, gripcount=0, background=BG, lightcolor=BG, bordercolor=BG)
    style.configure('TSeparator', background=LINE)
    style.configure('TProgressbar', background=ACCENT, troughcolor=FIELD, bordercolor=LINE,
                    lightcolor=ACCENT, darkcolor=ACCENT)

    # Plain tk widgets (lists, text areas, menus, canvases) in the same colours.
    for option, value in (('*Listbox.background', SURFACE), ('*Listbox.foreground', TEXT),
                          ('*Listbox.selectBackground', SELECT), ('*Listbox.selectForeground', SELECT_TEXT),
                          ('*Listbox.relief', 'flat'), ('*Listbox.highlightColor', ACCENT),
                          ('*Listbox.highlightBackground', LINE), ('*Text.background', FIELD),
                          ('*Text.foreground', TEXT), ('*Text.insertBackground', TEXT), ('*Text.relief', 'flat'),
                          ('*Text.selectBackground', SELECT), ('*Text.selectForeground', SELECT_TEXT),
                          ('*Menu.background', SURFACE), ('*Menu.foreground', TEXT),
                          ('*Menu.activeBackground', SELECT), ('*Menu.activeForeground', SELECT_TEXT),
                          ('*Menu.relief', 'flat'), ('*Canvas.background', BG),
                          ('*Toplevel.background', BG)):
        root.option_add(option, value)
    _restyle_plain_widgets(root)
    return style


def _restyle_plain_widgets(root):
    """option_add only reaches widgets created later; existing tk widgets are recoloured directly."""
    stack = [root]
    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())
        try:
            if isinstance(widget, tk.Listbox):
                widget.configure(bg=SURFACE, fg=TEXT, selectbackground=SELECT, selectforeground=SELECT_TEXT,
                                 relief='flat', highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
            elif isinstance(widget, tk.Text):
                widget.configure(bg=FIELD, fg=TEXT, insertbackground=TEXT, relief='flat', highlightthickness=1,
                                 highlightbackground=LINE, highlightcolor=ACCENT,
                                 selectbackground=SELECT, selectforeground=SELECT_TEXT)
            elif isinstance(widget, tk.Canvas) and widget.cget('bg') in ('#edf1f5', '#13283a', 'SystemButtonFace'):
                widget.configure(bg=BG)
        except tk.TclError:
            pass
