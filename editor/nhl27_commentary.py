"""The game's complete list of commentary names (player record +0x90) and type-to-jump for its long dropdown.

nhl27_commentary_names.csv (23.12.2026, exported by klod): nhl_game.db, table playernames (BGwe), surnameid;name,
16,309 names, highest id 16353. 0 = no name. 44 ids in between have no name and are not offered. "Roy" and "Simon"
exist twice, so the id counts, never the text. Backed: id and shown name (game-confirmed 6892 MacKinnon, 9372
Reichert). Column "recorded" (27.12.2026, tools/extract_commentary_recorded.py): only 1,893 names are recorded at all
four levels of the play-by-play voice (2), 211 more in single banks (1). Read from the game files, not checked by ear.
"""
import csv
import time
import unicodedata
from functools import lru_cache
from pathlib import Path

NAMES_FILE = Path(__file__).resolve().parent/'nhl27_commentary_names.csv'
MARKS = {'2': ' ♪', '1': ' (♪)'}      # shown after the name in the dropdown
_PLAIN = str.maketrans({'ø': 'o', 'ł': 'l', 'đ': 'd', 'ð': 'd', 'æ': 'ae', 'œ': 'oe', 'þ': 'th', 'ı': 'i'})


def sort_name(text):
    """Accents and case ignored: 'Åberg' sorts and is found like 'aberg'."""
    text = unicodedata.normalize('NFKD', text.casefold())
    return ''.join(c for c in text if not unicodedata.combining(c)).translate(_PLAIN)


@lru_cache(maxsize=1)
def commentary_name_list(path=NAMES_FILE):
    """{id: name}, alphabetical; empty when the file is missing or broken."""
    try:
        with open(path, encoding='utf-8-sig', newline='') as handle:
            names = {int(row['id']): row['name'] for row in csv.DictReader(handle, delimiter=';')}
    except (OSError, KeyError, ValueError, TypeError):
        return {}
    return dict(sorted(((n, name) for n, name in names.items() if 0 < n < 1 << 14 and name),
                       key=lambda item: (sort_name(item[1]), item[0])))


@lru_cache(maxsize=1)
def recorded_marks(path=NAMES_FILE):
    """{id: mark} of the names with a recording; empty when the file or its column is missing."""
    try:
        with open(path, encoding='utf-8-sig', newline='') as handle:
            return {int(row['id']): MARKS[row['recorded']] for row in csv.DictReader(handle, delimiter=';')
                    if row.get('recorded') in MARKS}
    except (OSError, KeyError, ValueError, TypeError):
        return {}


class TypeAhead:
    """Typing letters jumps to the first matching entry, in the closed field and in the open list."""
    PAUSE = 1.5     # seconds after which typing starts a new word

    def __init__(self, combo):
        self.combo = combo
        self.typed, self.last = '', 0.0
        combo.bind('<KeyPress>', lambda event: self.key(event.char, event.keysym), add='+')
        self.listbox = str(combo.tk.eval(f'ttk::combobox::PopdownWindow {combo}')) + '.f.l'
        combo.tk.call('bind', self.listbox, '<KeyPress>', '+' + combo.register(self.list_key) + ' %A %K')

    def find(self, char, keysym):
        """Index of the first entry for the typed letters, or None (other keys, nothing found)."""
        now = time.monotonic()
        if now - self.last > self.PAUSE:
            self.typed = ''
        if keysym == 'BackSpace':
            self.typed = self.typed[:-1]
        elif len(char) == 1 and char.isprintable():
            self.typed += sort_name(char)
        else:
            return None
        self.last = now
        if not self.typed.strip():
            return None
        entries = self.combo.tk.splitlist(self.combo.tk.call(self.combo, 'cget', '-values'))
        return next((i for i, entry in enumerate(entries) if sort_name(entry).startswith(self.typed)), None)

    def key(self, char, keysym):
        if str(self.combo.cget('state')) == 'disabled':
            return
        index = self.find(char, keysym)
        if index is not None:
            self.combo.current(index)

    def list_key(self, char, keysym):
        index = self.find(char, keysym)
        if index is not None:
            call = self.combo.tk.call
            call(self.listbox, 'selection', 'clear', 0, 'end')
            call(self.listbox, 'selection', 'set', index)
            call(self.listbox, 'activate', index)
            call(self.listbox, 'see', index)
