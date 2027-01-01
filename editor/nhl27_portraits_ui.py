"""More portraits in the game (01.01.2027): league tab "Porträts" with the portrait pack and the pictures of the user, and the button
"Eigenes Bild …" of the player tab "Aussehen". The files of the game are changed by nhl27_portraits in a process of its own."""
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import nhl27_portraits as portraits

PACK_PAGE = 'https://github.com/Bobic1983/nhl27-portraits/releases/latest'
PICTURES = [('Bilder', '*.png *.jpg *.jpeg *.webp *.bmp')]


def pictures(number):
    return '1 eigenes Bild' if number == 1 else f'{number} eigene Bilder'


REGIONS = {'nordamerika': 'Nordamerika', 'skandinavien': 'Skandinavien', 'finnland_baltikum': 'Finnland und Baltikum',
           'osteuropa': 'Osteuropa', 'mitteleuropa': 'Mitteleuropa', portraits.OWN: 'Eigene Bilder'}


def number_ranges(faces):
    """'Porträt-IDs · Nordamerika 40000–40724 · …' for {number: (group, place)}, to type a number in by hand"""
    groups = {}
    for number in sorted(faces):
        groups.setdefault(faces[number][0], []).append(number)
    return ' · '.join(('Porträt-IDs', *(f'{REGIONS.get(group, group)} {numbers[0]}–{numbers[-1]}' for group, numbers in groups.items())))


class PortraitPage:
    NO_GAME = 'Noch kein Spielordner bekannt. Bitte oben auf „eboot.bin auswählen …“ klicken.'
    NOTHING = 'Im Spiel sind keine zusätzlichen Porträts.'
    BROKEN = 'Der letzte Einbau wurde unterbrochen. Bitte noch einmal einbauen oder alle entfernen.'

    def __init__(self, app, parent, open_page=webbrowser.open):
        self.app, self.state, self.image, self.busy = app, None, None, False
        self.frame = ttk.Frame(parent, padding=(0, 6, 0, 0))
        ttk.Label(self.frame, text='Liga · Zusätzliche Porträts', font=('Bahnschrift', 18, 'bold')).pack(anchor='w')
        self.summary = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.summary, wraplength=980, justify='left').pack(anchor='w', pady=(6, 2))
        self.ranges = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.ranges, wraplength=1100, justify='left').pack(anchor='w', pady=(0, 8))
        actions = ttk.Frame(self.frame)
        actions.pack(fill='x', pady=(0, 8))
        self.page_button = ttk.Button(actions, text='Paket herunterladen', command=lambda: open_page(PACK_PAGE))
        self.pack_button = ttk.Button(actions, text='Porträtpaket einbauen …', command=self.install)
        self.add_button = ttk.Button(actions, text='Eigene Bilder einbauen …', command=self.add)
        self.remove_button = ttk.Button(actions, text='Alle entfernen', command=self.remove)
        for button, space in ((self.page_button, 0), (self.pack_button, 6), (self.add_button, 0), (self.remove_button, (18, 0))):
            button.pack(side='left', padx=space)
        ttk.Label(self.frame, wraplength=980, justify='left', foreground='#9db3c4', text=(
            'Das Paket enthält 1525 erfundene Gesichter für generierte Spieler. Danach verteilt die Seite „Rookies“ sie passend zur Nation. '
            'Eigene Bilder wirken am besten als PNG mit durchsichtigem Hintergrund, der Editor bringt sie auf die richtige Größe. '
            'Kein Bild des Spiels wird ersetzt, und die Originaldateien werden aufgehoben. Das Spiel muss dabei geschlossen sein. '
            'Nach einem Update oder einer neuen Kopie des Spiels bitte noch einmal einbauen. '
            'Eigene Bilder bekommen die Porträt-IDs 45000 bis 49999.')).pack(side='bottom', anchor='w', pady=(6, 0))
        self.credits = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.credits, wraplength=980, justify='left').pack(side='bottom', anchor='w', pady=(6, 0))
        body = ttk.Frame(self.frame)
        body.pack(fill='both', expand=True)
        side = ttk.Frame(body, width=270)
        side.pack(side='right', fill='y', padx=(10, 0))
        self.picture = ttk.Label(side, anchor='center', width=36)
        self.picture.pack(anchor='n', pady=(4, 6))
        self.drop_button = ttk.Button(side, text='Ausgewählte Bilder entfernen', command=self.drop)
        self.drop_button.pack(anchor='n')
        table = ttk.Frame(body)
        table.pack(side='left', fill='both', expand=True)
        self.table = ttk.Treeview(table, columns=('number', 'name', 'users'), show='headings', height=8)
        for key, title, width in (('number', 'Porträt-ID', 90), ('name', 'Eigenes Bild', 260), ('users', 'Spieler in diesem Spielstand', 360)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=60, anchor='e' if key == 'number' else 'w', stretch=key == 'users')
        bar = ttk.Scrollbar(table, orient='vertical', command=self.table.yview)
        bar.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.configure(yscrollcommand=bar.set)
        self.table.bind('<<TreeviewSelect>>', lambda _: self.show_picture())
        self.frame.bind('<Map>', lambda _: self.load())
        self.stale = True

    # ----------------------------------------------------------------- state
    def game(self):
        """(game folder, folder of the PC port), each None if not known"""
        return self.app.head_tab.known_folder(), self.app.head_tab.port_folder()

    def reload(self):
        """Something changed; read again as soon as the page is visible."""
        if self.frame.winfo_ismapped():
            self.load()

    def load(self):
        game, port = self.game()
        self.state, problem = None, self.NO_GAME
        if game:
            try:
                self.state = portraits.State(game, port)
            except (OSError, ValueError) as error:
                problem = str(error)
        self.table.delete(*self.table.get_children())
        self.credits.set('')
        self.ranges.set('')
        if self.state is None:
            self.summary.set(problem)
        else:
            self.fill()
        self.show_picture()
        self.set_busy(self.busy)

    def fill(self):
        state, own = self.state, self.state.own()
        faces = sum(group != portraits.OWN for group, _ in state.faces.values())
        parts = []
        if faces:
            parts.append(f'{faces} Gesichter aus dem Porträtpaket {state.version}')
        if len(state.faces) > faces:
            parts.append(pictures(len(state.faces)-faces))
        others = [number for number in self.app.images.index.get('portrait', ())
                  if number not in state.faces and (number in portraits.NUMBERS or number in portraits.OWN_NUMBERS)]
        if others and not state.faces:
            parts.append(f'{len(others)} Gesichter aus einem anderen Mod')
        if state.foreign:
            parts.append('Achtung, Spieldateien wurden danach von etwas anderem geändert')
        self.summary.set(self.BROKEN if state.broken else ' · '.join(('Im Spiel', *parts)) if parts else self.NOTHING)
        self.credits.set('\n'.join(state.credits if faces else ()))
        self.ranges.set(number_ranges(state.faces) if state.faces else '')
        users = self.users()
        for number, path in own.items():
            self.table.insert('', 'end', iid=str(number), values=(
                number, path.stem[5:].strip() or '—', ', '.join(users.get(number, ())) if number in state.faces else 'nicht im Spiel eingebaut'))

    def users(self):
        """{portrait: names of the players of this save who have it}"""
        doc, found = self.app.document, {}
        for offset in doc.players if doc else ():
            number = doc.pending.get((offset, 'portrait_id'), doc.player(offset).portrait_id)
            if number in portraits.OWN_NUMBERS or number in portraits.NUMBERS:
                found.setdefault(number, []).append(doc.player(offset).full_name)
        return found

    def show_picture(self):
        selected, self.image = self.table.selection(), None
        self.picture.configure(image='', text='Bild auswählen' if self.table.get_children() else 'Noch keine eigenen Bilder')
        path = self.state.own().get(int(selected[0])) if selected and self.state else None
        if path:
            try:
                from PIL import Image, ImageTk
                with Image.open(path) as source:
                    image = source.convert('RGBA')
                image.thumbnail((256, 170), Image.Resampling.LANCZOS)
                self.image = ImageTk.PhotoImage(image, master=self.frame)
                self.picture.configure(image=self.image, text='')
            except (OSError, ValueError, tk.TclError, ImportError):
                self.picture.configure(text='Porträtbild nicht lesbar')
        self.drop_button.configure(state='normal' if selected and not self.busy else 'disabled')

    def set_busy(self, busy):
        self.busy = busy
        ready = not busy and self.state is not None
        for button in (self.pack_button, self.add_button):
            button.configure(state='normal' if ready else 'disabled')
        self.remove_button.configure(state='normal' if ready and (self.state.faces or self.state.broken) else 'disabled')
        self.drop_button.configure(state='normal' if ready and self.table.selection() else 'disabled')

    # ----------------------------------------------------------------- changes
    def start(self, arguments, done):
        """Let the process change the game files, then read the pictures again. done(result) is called in between."""
        app, (game, port) = self.app, self.game()
        if game is None:
            messagebox.showinfo('Spielordner fehlt', self.NO_GAME, parent=app.root)
            return
        if app.head_tab.child:
            app.status.set('Die Bilder werden gerade gelesen. Bitte danach noch einmal.')
            return
        arguments = ['--game', game, *(['--port', port] if port else []), *arguments]

        def finished(result):
            done(result)
            self.reload()
            app.head_tab.read_folder(game)
        app.work(lambda: portraits.run(arguments, lambda text: app.events.put(('status', text))), finished)

    def first_time(self):
        """Ask once before files of the game are changed for the first time."""
        game, port = self.game()
        try:
            known = game is None or portraits.State(game, port).files
        except (OSError, ValueError):
            known = True                    # the process gives the reason
        return bool(known) or messagebox.askokcancel(
            'Spieldateien ändern', 'Dafür ändert der Editor sechs Dateien in deinem Spielordner. Die Originale hebt er auf, „Alle entfernen“ unter '
            'Liga → Porträts holt sie zurück.\n\nBitte vorher das Spiel schließen.', parent=self.app.root)

    def install(self):
        path = filedialog.askopenfilename(title='Porträtpaket auswählen (nicht entpacken)', parent=self.app.root,
                                          filetypes=[('Porträtpaket', 'NHL27-Portraits-*.zip'), ('ZIP', '*.zip')])
        if path and self.first_time():
            self.start(['--pack', path], lambda result: messagebox.showinfo(
                'Porträts eingebaut', f"{result['ok']} Gesichter sind im Spiel. Generierte Spieler bekommen sie unter Liga → Rookies.",
                parent=self.app.root))

    def add(self):
        paths = filedialog.askopenfilenames(title='Eigene Bilder auswählen', parent=self.app.root, filetypes=PICTURES)
        if paths and self.first_time():
            self.start([part for path in paths for part in ('--add', path)], lambda result: self.app.status.set(
                pictures(len(result['numbers']))+' · Zuweisen unter Spieler, Aussehen, Porträt'))

    def add_for(self, offset):
        """One picture for this player: put it into the game and assign it."""
        app = self.app
        path = filedialog.askopenfilename(title='Eigenes Bild auswählen', parent=app.root, filetypes=PICTURES)
        if not path or not self.first_time():
            return
        document = app.document

        def done(result):
            if app.document is document and app.current == offset:
                app.assign_portrait(result['numbers'][0])
        self.start(['--add', path], done)

    def warn(self, numbers):
        """True if nobody in this save has one of these pictures, or the user wants it all the same."""
        names = [name for number, names in self.users().items() if number in numbers for name in names]
        return not names or messagebox.askyesno(
            'Porträts entfernen', f'{len(names)} Spieler in diesem Spielstand haben eines dieser Bilder ({", ".join(names[:3])}'
            f'{" …" if len(names) > 3 else ""}). Danach zeigt das Spiel bei ihnen kein Bild. Trotzdem entfernen?', parent=self.app.root)

    def drop(self):
        numbers = [int(row) for row in self.table.selection()]
        if numbers and self.warn(numbers):
            self.start([part for number in numbers for part in ('--drop', number)],
                       lambda _: self.app.status.set(pictures(len(numbers))+' · entfernt'))

    def remove(self):
        if self.warn(self.state.faces):
            self.start(['--remove'], lambda _: self.app.status.set('Die Originaldateien des Spiels sind zurück.'))
