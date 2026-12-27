"""Display language German/English (08.12.2026, for the public GitHub version).

The editor code and all internal values stay German. With English switched on, texts are translated only where
Tk shows them (widget text, tabs, table headings and cells, combobox choices, dialogs, window title) and turned
back into the original German where the code reads them (StringVar.get, Combobox.get, Treeview.item/set, cget,
Notebook.tab). Texts without a translation stay as they are. German = nothing is patched at all.
"""
import json
import re
import tkinter as tk
from tkinter import ttk
from pathlib import Path

LANGUAGES = {'de': 'Deutsch', 'en': 'English'}
SETTINGS_FILE = Path(__file__).resolve().parent/'settings.json'
TEXT_KEYS = ('text', 'label', 'title', 'message', 'detail')
SEPARATORS = ('\n', ' · ', ' – ', ' | ', '; ', ' → ', ': ', ' (', ', ')

_active = False
_exact = {}
_patterns = []          # (anchor, compiled regex, english template)
_long = []              # (german, english) of long sentences, longest first
_upper = {}             # GERMAN IN CAPITALS -> ENGLISH IN CAPITALS (headings written with .upper())
_counted = {}           # word after a number: '{0} Änderungen' -> 'changes' (the heading 'Änderungen' is 'Changes')
_cache = {}
_shown = {}             # english -> german, everything translated so far (for read-back)
_choices = {}           # english -> german, combobox choices only


def system_language():
    """'de' for a German Windows display language, otherwise 'en'."""
    try:
        import ctypes
        return 'de' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07 else 'en'
    except (AttributeError, OSError):
        import locale
        return 'de' if (locale.getlocale()[0] or '').lower().startswith(('de', 'german')) else 'en'


def configured_language(settings_file=SETTINGS_FILE):
    try:
        value = json.loads(Path(settings_file).read_text(encoding='utf-8')).get('language')
    except (OSError, ValueError, AttributeError):
        value = None
    return value if value in LANGUAGES else system_language()


def save_language(language, settings_file=SETTINGS_FILE):
    try:
        data = json.loads(Path(settings_file).read_text(encoding='utf-8'))
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    data['language'] = language
    Path(settings_file).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')


def current():
    return 'en' if _active else 'de'


# ---------------------------------------------------------------- translation
def _build(table):
    _exact.clear(); _patterns.clear(); _cache.clear(); _long.clear(); _upper.clear(); _counted.clear()
    table = dict(table)
    for german, english in list(table.items()):
        # Pieces the code glues on with a leading ' · ', ' ' or '\n' also count on their own.
        bare = german.strip(' \n·')
        if bare != german and bare and bare not in table:
            table[bare] = english.strip(' \n·')
    for german, english in table.items():
        if re.search(r'\{\d+\}', german):
            if german.count('{') == 1 and german.startswith('{0} ') and english.startswith('{0} '):
                _counted[german[4:]] = english[4:]
            pieces = re.split(r'(\{\d+\})', german)
            regex = ''.join('(?P<g%s>.*?)' % p[1:-1] if re.fullmatch(r'\{\d+\}', p) else re.escape(p) for p in pieces)
            literals = [p for p in pieces if p and not re.fullmatch(r'\{\d+\}', p)]
            anchor = max(literals, key=len) if literals else ''
            if len(anchor.strip()) < 2:
                continue   # nothing reliable to recognise it by
            _patterns.append((anchor, re.compile('^' + regex + r'\Z', re.DOTALL), english))
            if anchor.upper() != anchor:   # headings written in capitals, e.g. ANGRIFFSREIHE 1
                upper = ''.join('(?P<g%s>.*?)' % p[1:-1] if re.fullmatch(r'\{\d+\}', p) else re.escape(p.upper())
                                for p in pieces)
                _patterns.append((anchor.upper(), re.compile('^' + upper + r'\Z', re.DOTALL), english.upper()))
        else:
            _exact[german] = english
            _upper.setdefault(german.upper(), english.upper())
            if len(german.strip()) >= 25:
                _long.append((german.strip(), english.strip()))
    _patterns.sort(key=lambda item: -len(item[0]))
    _long.sort(key=lambda item: -len(item[0]))


_GERMAN_LEFT = re.compile(r'[äöüÄÖÜß]|\b(der|die|das|den|dem|und|oder|nicht|kein|keine|ist|wird|mit|für|von|bei|'
                          r'auf|aus|nur|noch|bitte|Bitte|Spieler|Runde|Gehälter|Stufe|Zeile|Wert)\b')


def _german_left(text):
    return len(_GERMAN_LEFT.findall(text))


def _translate(text, depth=0):
    if text in _exact:
        return _exact[text]
    m = re.fullmatch(r'(.*?)( \[[-\d]+\])', text, re.DOTALL)
    if m and m.group(1) in _exact:
        return _exact[m.group(1)] + m.group(2)
    m = re.fullmatch(r'([-\d]+ )(.+)', text, re.DOTALL)   # '1 leicht', '3 fällt aus'
    if m and m.group(2) in _exact:
        return m.group(1) + _counted.get(m.group(2), _exact[m.group(2)])
    m = re.fullmatch(r'(.+?)( ?[▼▲])', text, re.DOTALL)     # heading of the sorted column, narrow ones without a space
    if m:
        return _translate(m.group(1), depth + 1) + m.group(2)
    if text.isupper() and text in _upper:
        return _upper[text]
    stripped = text.strip()
    if stripped and stripped != text and stripped in _exact:
        return text.replace(stripped, _exact[stripped])
    # Several ways to read a glued-together text; keep the one that leaves the least German.
    candidates = []
    for anchor, regex, english in _patterns:
        if anchor in text:
            m = regex.match(text)
            if m:
                values = {k[1:]: _translate(v, depth + 1) if depth < 5 else v for k, v in m.groupdict().items()}
                candidates.append(english.format(*[values[str(i)] for i in range(len(values))]))
                break
    if depth < 5 and len(text) > 40:
        for german, english in _long:
            if german in text:
                head, _, tail = text.partition(german)
                candidates.append(_translate(head, depth + 1) + english + _translate(tail, depth + 1))
                break
    if depth < 5 and (not candidates or _german_left(candidates[0])):
        for sep in SEPARATORS:
            if sep in text:
                parts = text.split(sep)
                done = [_translate(p, depth + 1) for p in parts]
                if done != parts:
                    candidates.append(sep.join(done))
                    break
    if not candidates:
        return text
    return min(candidates, key=_german_left)   # min keeps the first (pattern) on a tie


def tr(text):
    """English display text for a German text (unchanged when German is active or no translation exists)."""
    if not _active or type(text) is not str or not text or text.isdigit():
        return text
    result = _cache.get(text)
    if result is None:
        result = _translate(text)
        if len(_cache) < 200000:
            _cache[text] = result
    if result != text:
        _shown[result] = text
    return result


def back(text):
    """Original German text for something read back from a widget."""
    if not _active or type(text) is not str:
        return text
    return _shown.get(text, text)


def _tr_value(value, choices=False):
    if isinstance(value, str):
        result = tr(value)
        if choices and result != value:
            _choices[result] = value
        return result
    if isinstance(value, (tuple, list)):
        if choices and len(value) > 1000:   # data, not UI text (16,309 commentary names): only the "none" entry on top
            return type(value)([_tr_value(value[0], choices), *value[1:]])
        return type(value)(_tr_value(v, choices) for v in value)
    return value


def _tr_options(options, ignore=()):
    if not options:
        return options
    changed = None
    for key, value in options.items():
        name = key.lstrip('-')
        if name in ignore:
            continue
        if name in TEXT_KEYS and isinstance(value, str):
            new = tr(value)
        elif name == 'values' and isinstance(value, (tuple, list)):
            new = _tr_value(value, choices=True)
        elif name == 'filetypes' and isinstance(value, (tuple, list)):
            new = [(tr(entry[0]),) + tuple(entry[1:]) if isinstance(entry, (tuple, list)) and entry else entry for entry in value]
        else:
            continue
        if new is not value:
            changed = changed if changed is not None else dict(options)
            changed[key] = new
    return changed if changed is not None else options


class PlainVar(tk.StringVar):
    """Variable of a free text (names, places): shown and read exactly as typed, in English as well.
    A last name like "Hoch" is also the German text of a choice and would come out as "High"."""
    set = initialize = tk.Variable.set

    def get(self):
        return str(self._tk.globalgetvar(self._name))


# ---------------------------------------------------------------- Tk patches
def _install():
    misc_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        if isinstance(cnf, dict):
            cnf = _tr_options(cnf)
        return misc_options(self, cnf, _tr_options(kw) if kw else kw)
    tk.Misc._options = _options

    format_optdict = ttk._format_optdict

    def _format_optdict(optdict, script=False, ignore=None):
        return format_optdict(_tr_options(optdict, ignore or ()), script, ignore)
    ttk._format_optdict = _format_optdict

    wm_title = tk.Wm.wm_title

    def title(self, string=None):
        return back(wm_title(self, tr(string) if string is not None else None))
    tk.Wm.wm_title = tk.Wm.title = title

    string_set, string_get = tk.StringVar.set, tk.StringVar.get

    def var_set(self, value):
        shown = tr(value) if isinstance(value, str) else value
        self._i18n = (shown, value) if shown is not value else None
        return string_set(self, shown)

    def var_get(self):
        value = string_get(self)
        last = getattr(self, '_i18n', None)
        if last and value == last[0]:
            return last[1]
        return _choices.get(value, value)
    tk.StringVar.set, tk.StringVar.get = var_set, var_get
    # StringVar(value=...) goes through Variable.initialize (= the unpatched Variable.set): start texts such as
    # "Noch keine Datei geöffnet" stayed German (user screenshot 15.12.2026).
    tk.StringVar.initialize = var_set

    combo_get, combo_set = ttk.Combobox.get, ttk.Combobox.set

    def combobox_get(self):
        value = combo_get(self)
        return _choices.get(value, value)
    ttk.Combobox.get = combobox_get
    ttk.Combobox.set = lambda self, value: combo_set(self, tr(value) if isinstance(value, str) else value)

    misc_cget = tk.Misc.cget

    def cget(self, key):
        value = misc_cget(self, key)
        name = key.lstrip('-')
        if name in TEXT_KEYS:
            return back(value)
        if name == 'values' and isinstance(value, (tuple, list)):
            return tuple(_choices.get(v, back(v)) if isinstance(v, str) else v for v in value)
        return value
    tk.Misc.cget = cget
    tk.Misc.__getitem__ = cget

    tree_item, tree_set, tree_heading = ttk.Treeview.item, ttk.Treeview.set, ttk.Treeview.heading

    def _back_values(values):
        return tuple(back(v) if isinstance(v, str) else v for v in values)

    def item(self, item, option=None, **kw):
        result = tree_item(self, item, option, **kw)
        if option in ('values', '-values') and isinstance(result, (tuple, list)):
            return _back_values(result)
        if option in ('text', '-text'):
            return back(result)
        if option is None and not kw and isinstance(result, dict):
            result = dict(result)
            if isinstance(result.get('values'), (tuple, list)):
                result['values'] = _back_values(result['values'])
            if 'text' in result:
                result['text'] = back(result['text'])
        return result
    ttk.Treeview.item = item

    def tree_set_patched(self, item, column=None, value=None):
        if value is not None:
            return tree_set(self, item, column, tr(value) if isinstance(value, str) else value)
        result = tree_set(self, item, column)
        if isinstance(result, dict):
            return {k: back(v) if isinstance(v, str) else v for k, v in result.items()}
        return back(result) if isinstance(result, str) else result
    ttk.Treeview.set = tree_set_patched

    def heading(self, column, option=None, **kw):
        result = tree_heading(self, column, option, **kw)
        return back(result) if option in ('text', '-text') else result
    ttk.Treeview.heading = heading

    notebook_tab = ttk.Notebook.tab

    def tab(self, tab_id, option=None, **kw):
        result = notebook_tab(self, tab_id, option, **kw)
        if option in ('text', '-text'):
            return back(result)
        if option is None and not kw and isinstance(result, dict) and 'text' in result:
            result = dict(result); result['text'] = back(result['text'])
        return result
    ttk.Notebook.tab = tab


def setup(language=None):
    """Switch the display language once, before the first window is created."""
    global _active
    language = language or configured_language()
    if language == 'en' and not _active:
        from nhl27_lang_en import EN
        _build(EN)
        _install()
        _active = True
    return current()
