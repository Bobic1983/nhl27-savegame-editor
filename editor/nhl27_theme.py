"""Look of the editor in the direction of the NHL 27 menus (06.12.2026, user: "sieht aus wie Windows XP",
"Farben und Texte aus dem Spiel ... nicht 1 zu 1, aber die Richtung").

Dark petrol-blue background, white text, Bahnschrift (DIN-like, close to the game's type), and the game's
selection style: a light grey bar with dark text. Applied once at the end of the editor start-up, so it
covers every page. The clam 3D bevels are removed by painting light/dark edges in the widget's own colour.

Two looks (user, 30.12.2026: "Franchise blau, Be a Pro braun"): all modules name the blue colours, `use` switches the window. In
the brown look every blue background is translated on its way to Tk (new widgets, settings, styles, canvas items, table rows), and
`use` repaints what is already there. The accents stay ice blue: the brown menus of the game have them too.
"""
import functools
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
CAPTAIN = '#ffd23f'      # (C) behind the name, on the light selection bar the darker one
CAPTAIN_DARK = '#7d5c00'
ASSISTANT = '#ff9b3d'    # (A)
ASSISTANT_DARK = '#a84300'
DISABLED_BG = '#1d3345'
DISABLED_FG = '#5f7789'
FONT_FAMILY = 'Bahnschrift'
FONT = (FONT_FAMILY, 10)
FONT_BOLD = (FONT_FAMILY, 10, 'bold')
HEADING = ('Bahnschrift SemiBold SemiConden', 11)

FRANCHISE, BE_A_PRO = 'franchise', 'be a pro'
# Blue -> brown, taken from the Be a Pro menus of the game (hue 18 degrees). Both sides are unique, so that the way back is clear.
BROWN = {
    BG: '#2b1a12', HEADER: '#1b0f09', SURFACE: '#3a2418', FIELD: '#21130d', RAISED: '#553625', RAISED_HOVER: '#6f4a34',
    LINE: '#644230', LINE_STRONG: '#8d664d', TEXT: '#f6f1ee', MUTED: '#cbb5a6', SELECT: '#ebe6e2', SELECT_TEXT: '#28170f',
    DISABLED_BG: '#38261c', DISABLED_FG: '#8b7364',
    '#1c3a52': '#42291c',       # card with the overall
    '#21425a': '#4a2f20',       # group rows of the page of changes
    '#24435a': '#4b3021',       # total rows of the statistics
    '#3b6580': '#7b563f', '#2d5069': '#5d3f2d',     # drawings of nhl27_placeholder
}
_current = FRANCHISE
_styles = {}                # (kind, style name) -> settings in the blue look, to repeat them after a switch


def colour(value):
    """A colour of the blue look as it is shown now."""
    return BROWN.get(value.lower(), value) if _current == BE_A_PRO and isinstance(value, str) else value


def current():
    return _current


def _shown(value):
    if isinstance(value, (tuple, list)):
        return type(value)(_shown(part) for part in value)
    return colour(value)


def _translated(options):
    return {key: _shown(value) for key, value in options.items()} if options and _current != FRANCHISE else options


def _install():
    """Once, when this module is loaded: colours pass through `colour` on their way to Tk."""
    misc_options, format_optdict = tk.Misc._options, ttk._format_optdict

    @functools.wraps(misc_options)
    def _options(self, cnf, kw=None):
        if _current != FRANCHISE:
            cnf, kw = _translated(cnf) if isinstance(cnf, dict) else cnf, _translated(kw)
        return misc_options(self, cnf, kw)
    tk.Misc._options = _options

    @functools.wraps(format_optdict)
    def _format_optdict(optdict, script=False, ignore=None):
        return format_optdict(_translated(optdict), script, ignore)
    ttk._format_optdict = _format_optdict

    for kind in ('configure', 'map'):
        original = getattr(ttk.Style, kind)

        def setting(self, style, query_opt=None, *, _kind=kind, _original=original, **options):
            if not options:
                return _original(self, style, query_opt)
            _styles.setdefault((_kind, style), {}).update(options)
            return _original(self, style, query_opt, **_translated(options))
        setattr(ttk.Style, kind, setting)


_install()


def _repaint(tk_app, path, step):
    """Every colour of a window part, of its canvas items and of its row and text marks."""
    def settings(*command):
        for option in tk_app.splitlist(tk_app.call(*command)):
            parts = tk_app.splitlist(option)
            if len(parts) == 5 and str(parts[4]).lower() in step:
                yield str(parts[0]), step[str(parts[4]).lower()]
    try:
        for option, value in list(settings(path, 'configure')):
            tk_app.call(path, 'configure', option, value)
        kind = str(tk_app.call('winfo', 'class', path))
        if kind == 'Canvas':
            for item in tk_app.splitlist(tk_app.call(path, 'find', 'all')):
                for option, value in list(settings(path, 'itemconfigure', item)):
                    tk_app.call(path, 'itemconfigure', item, option, value)
        elif kind == 'Treeview':
            for tag in tk_app.splitlist(tk_app.call(path, 'tag', 'names')):
                pairs = [str(part) for part in tk_app.splitlist(tk_app.call(path, 'tag', 'configure', tag))]
                for option, value in zip(pairs[::2], pairs[1::2]):
                    if value.lower() in step:
                        tk_app.call(path, 'tag', 'configure', tag, option, step[value.lower()])
        elif kind == 'Text':
            for tag in tk_app.splitlist(tk_app.call(path, 'tag', 'names')):
                for option, value in list(settings(path, 'tag', 'configure', tag)):
                    tk_app.call(path, 'tag', 'configure', tag, option, value)
    except tk.TclError:
        pass                    # closed in the meantime
    for child in tk_app.splitlist(tk_app.call('winfo', 'children', path)):
        _repaint(tk_app, child, step)


def use(root, look):
    """Show the whole window in one of the two looks. The names of the parts come from Tk, so lists of open choices are included."""
    global _current
    if look == _current:
        return
    _current = look
    step = BROWN if look == BE_A_PRO else {brown: blue for blue, brown in BROWN.items()}
    style = ttk.Style(root)
    for (kind, name), options in list(_styles.items()):
        getattr(style, kind)(name, **options)
    for option, value in _defaults():
        root.option_add(option, colour(value))
    _repaint(root.tk, '.', step)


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

    # Plain tk widgets (lists, text areas, canvases) in the same colours. Context menus: nhl27_menu.
    for option, value in _defaults():
        root.option_add(option, colour(value))
    _restyle_plain_widgets(root)
    return style


def _defaults():
    """Colours of the plain tk widgets created later, also of the lists that Tk opens for a choice."""
    return (('*TCombobox*Listbox.background', SURFACE), ('*TCombobox*Listbox.foreground', TEXT),
            ('*TCombobox*Listbox.selectBackground', SELECT), ('*TCombobox*Listbox.selectForeground', SELECT_TEXT),
            ('*TCombobox*Listbox.font', FONT), ('*TCombobox*Listbox.relief', 'flat'),
            ('*Listbox.background', SURFACE), ('*Listbox.foreground', TEXT),
            ('*Listbox.selectBackground', SELECT), ('*Listbox.selectForeground', SELECT_TEXT),
            ('*Listbox.relief', 'flat'), ('*Listbox.highlightColor', ACCENT), ('*Listbox.highlightBackground', LINE),
            ('*Text.background', FIELD), ('*Text.foreground', TEXT), ('*Text.insertBackground', TEXT), ('*Text.relief', 'flat'),
            ('*Text.selectBackground', SELECT), ('*Text.selectForeground', SELECT_TEXT),
            ('*Canvas.background', BG), ('*Toplevel.background', BG))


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
