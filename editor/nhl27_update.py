"""Looks for a newer release on GitHub and tells the user (27.12.2026). Never downloads or installs anything.

Only the version number of the newest release is read; nothing about the user, the PC or the saves is sent.
The check at the start runs at most once a day, only from main(), and can be switched off next to the button.
Faceoff installs and updates the editor itself, so the editor must not replace its own files.
"""
import datetime
import json
import queue
import re
import threading
import tkinter as tk
import urllib.request
import webbrowser
from tkinter import ttk

VERSION = '1.3.1'
REPOSITORY = 'Bobic1983/nhl27-savegame-editor'
API = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
PAGE = f'https://github.com/{REPOSITORY}/releases/latest'
SETTING = 'updates'
INTERVAL = datetime.timedelta(days=1)
IDLE = f'Version {VERSION} · Updates suchen'


def parse(version):
    """'v1.2.0' -> (1, 2, 0); None for anything else (drafts, previews, other texts)."""
    match = re.fullmatch(r'v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})', version) if isinstance(version, str) else None
    return tuple(map(int, match.groups())) if match else None


def is_newer(version, than=VERSION):
    found = parse(version)
    return found is not None and found > parse(than)


def fetch_latest(timeout=8):
    """Version of the newest release without the 'v'. Raises OSError or ValueError."""
    request = urllib.request.Request(API, headers={'Accept': 'application/vnd.github+json',
                                                   'User-Agent': 'nhl27-savegame-editor'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read(2_000_000))
    tag = data.get('tag_name') if isinstance(data, dict) else None
    if parse(tag) is None:
        raise ValueError('no version number in the answer')
    return tag.removeprefix('v')


def is_due(setting, now):
    """True if the automatic check is on and the last one is a day old (or lies in the future: clock changed)."""
    if setting.get('auto') is False:
        return False
    try:
        age = now - datetime.datetime.fromisoformat(setting['last'])
    except (KeyError, TypeError, ValueError):
        return True
    return not datetime.timedelta(0) <= age < INTERVAL


class UpdateCheck:
    """Button with the version plus the switch for the check at the start. The button itself shows the result."""

    def __init__(self, app, parent, fetch=None, open_page=webbrowser.open):
        self.app, self.root = app, app.root
        self.fetch, self.open_page = fetch or fetch_latest, open_page
        self.answers = queue.Queue()
        self.running = False
        self.available = None
        setting = self.setting()
        self.auto = tk.BooleanVar(self.root, value=setting.get('auto') is not False)
        self.auto_box = ttk.Checkbutton(parent, text='beim Start', variable=self.auto, command=self.store_auto)
        self.auto_box.pack(side='right', padx=(0, 12))
        self.button = ttk.Button(parent, text=IDLE, style='Compact.TButton', command=self.clicked)
        self.button.pack(side='right', padx=(0, 6))
        if self.auto.get() and is_newer(setting.get('latest')):
            self.offer(setting['latest'])

    def setting(self):
        value = self.app.read_settings().get(SETTING)
        return value if isinstance(value, dict) else {}

    def store(self, **values):
        self.app.store_setting(SETTING, {**self.setting(), **values})

    def store_auto(self):
        self.store(auto=self.auto.get())

    def at_start(self):
        """Called by main() only, so tests and tools never go online."""
        if is_due(self.setting(), datetime.datetime.now()):
            self.search(quiet=True)

    def clicked(self):
        if self.available:
            self.open_page(PAGE)
        else:
            self.search()

    def search(self, quiet=False):
        if self.running:
            return
        self.running = True
        if not quiet:
            self.button.configure(text='Suche Updates …')

        def run():
            try:
                self.answers.put((self.fetch(), quiet))
            except Exception:       # offline, blocked, GitHub down: never disturb the editor
                self.answers.put((None, quiet))
        threading.Thread(target=run, daemon=True).start()
        self.root.after(100, self.poll)

    def poll(self):
        try:
            version, quiet = self.answers.get_nowait()
        except queue.Empty:
            self.root.after(100, self.poll)
            return
        self.running = False
        if version is None:
            if not quiet:
                self.button.configure(text='GitHub nicht erreichbar')
            return
        self.store(last=datetime.datetime.now().isoformat(timespec='seconds'), latest=version)
        if is_newer(version):
            self.offer(version)
        elif not quiet:
            self.button.configure(text=f'Version {VERSION} ist aktuell')

    def offer(self, version):
        self.available = version
        self.button.configure(text=f'Version {version} ist da · Öffnen', style='Update.TButton')
