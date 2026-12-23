"""Existing NHL25 editor plus NHL27 player/portrait view."""
from pathlib import Path
import json
import re
import queue
import random
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / 'tools/portrait-python'))
from PIL import Image, ImageTk
from nhl25_editor import EditorApp as ExistingEditor
from nhl25_editor_core import EditorDocument
from nhl27_profile import NHL27Document, PORTRAIT_FIELDS, portrait_info, ExportCancelled
from nhl27_fields import FORM_FIELDS as NHL27_FORM_FIELDS, FIELD_MAP as NHL27_FIELD_MAP, BIRTH_DAY_OFFSET, BIRTH_MONTH_OFFSET, POSITION_GROUP, TEAM_JERSEY_OFFSET
from nhl27_ratings import calculate as calculate_overall
from nhl27_forms import NHL27Forms
from nhl27_filters import PlayerFilters
from nhl27_theme import apply_theme
from nhl27_generator import generate as generate_ratings
from nhl27_team_ui import TeamPage
from nhl27_league_ui import LeaguePage
from nhl27_stats_ui import PlayerStatsTabs
import nhl27_pending
import nhl27_staff
import nhl27_strategy
import nhl27_i18n as i18n


class EditorApp(ExistingEditor):
    def __init__(self, root):
        self.is_nhl27 = False
        self.preview_image = None
        self.preview_info = None
        self.portrait_baseline = None
        self.updating_portrait = False
        self.sort_column = None
        self.sort_descending = False
        self.column_titles = {}
        self.birthday_baseline = None
        self.updating_ratings = True
        self.portrait_folder = HERE.parent / 'portraits/png'
        # A folder saved on another computer (project moved) falls back to the project's own portraits.
        chosen = self.setting_folder('portrait_folder')
        if chosen:
            self.portrait_folder = chosen
        super().__init__(root)
        style = ttk.Style(root)
        style.configure('Compact.TButton', padding=(8, 3), font=('Bahnschrift', 10))
        style.configure('Editor.TNotebook', tabmargins=(0, 0, 0, 0))
        style.configure('Editor.TNotebook.Tab', padding=(16, 10), font=('Bahnschrift', 10), anchor='center')
        style.map('Editor.TNotebook.Tab',
                  expand=[('selected', (0, 0, 0, 0)), ('!selected', (0, 0, 0, 0))],
                  padding=[('selected', (16, 10)), ('!selected', (16, 10))],
                  background=[('selected', '#007c80'), ('active', '#d2eeed'), ('!selected', '#dde5eb')],
                  foreground=[('selected', 'white'), ('!selected', '#243449')])
        self.tabs.configure(style='Editor.TNotebook')
        self.horizontal_scroll = ttk.Scrollbar(self.players.master.master, orient='horizontal', command=self.players.xview)
        self.horizontal_scroll.pack(fill='x', after=self.players.master)
        self.players.configure(xscrollcommand=self.horizontal_scroll.set)
        root.title('NHL Savegame Editor')
        # Compact header: one line "NHL Savegame Editor", no version tag, no description.
        for frame in root.winfo_children():
            if isinstance(frame, tk.Frame) and frame.cget('bg') == '#0b1b29':
                frame.configure(pady=10)
                for widget in frame.winfo_children():
                    text = widget.cget('text') if isinstance(widget, tk.Label) else None
                    if text == 'Savegame Editor':
                        widget.configure(text='NHL SAVEGAME EDITOR', font=('Bahnschrift SemiBold Condensed', 22))
                    elif text is not None:
                        widget.destroy()
        self.legacy_tabs = [(tab, self.tabs.tab(tab, 'text')) for tab in self.tabs.tabs()]
        # Statistik / Karriere / Verletzung (27.11.2026); only shown for NHL 27.
        self.stats_tabs = PlayerStatsTabs(self, self.tabs)
        self.attribute_widgets = {}
        for field in NHL27_FORM_FIELDS:
            if field.group == 'Attribute':
                widget = self.inputs[field.key]
                grid = widget.grid_info()
                label, = widget.master.grid_slaves(row=grid['row'], column=grid['column']-1)
                self.attribute_widgets[field.key] = (label, widget)
        self.field_notes = []
        self.potential_label = None
        self.birthday_label = None
        stack = list(root.winfo_children())
        while stack:
            widget = stack.pop()
            stack.extend(widget.winfo_children())
            if isinstance(widget, ttk.Label):
                text = widget.cget('text')
                if text == 'Potentialspanne':
                    self.potential_label = widget
                if text == 'Geburtsjahr':
                    self.birthday_label = widget
                if text.startswith('Ab 27 Jahren') or text.startswith('Gehalt als ganzen Betrag'):
                    self.field_notes.append((widget, text))
        self.profile_page = ttk.Frame(self.tabs, padding=20)
        ttk.Label(self.profile_page, text='Spielerporträt', font=('Bahnschrift', 15, 'bold')).pack(anchor='w')
        ttk.Label(self.profile_page, text='Porträt-ID und Bildvorschau stehen oben in der Spieleransicht.\n'
                  'Suche links nach Spielernamen, Geburtsort oder Porträt-ID.\n\n'
                  'Porträt-ID ändern und das Kästchen „Bild“ setzen. Änderungen vormerken;\n'
                  'der Export erstellt DATA und INDEX zusammen mit dem Originalpaar.',
                  wraplength=610).pack(anchor='w', pady=12)
        right = self.tabs.master
        portrait_area = ttk.Frame(right, padding=(10, 6))
        portrait_area.pack(fill='x', before=self.tabs, pady=(0, 8))
        image_area = ttk.Frame(portrait_area, width=256, height=170)
        image_area.grid(row=0, column=0, sticky='nw', padx=(0, 16))
        image_area.pack_propagate(False)
        self.preview_label = ttk.Label(image_area, anchor='center', text='Spieler auswählen')
        self.preview_label.pack(fill='both', expand=True)
        panel = ttk.Frame(portrait_area, width=400, height=170)
        panel.grid(row=0, column=1, sticky='nw')
        panel.grid_propagate(False)
        panel.columnconfigure(1, minsize=100)
        panel.columnconfigure(2, minsize=280)
        for row, height in enumerate((30, 30, 25, 45, 40)):
            panel.rowconfigure(row, minsize=height)
        ttk.Label(panel, text='Porträt-ID').grid(row=0, column=1, sticky='w')
        self.portrait_id = tk.StringVar(value='—')
        self.portrait_entry = ttk.Entry(panel, textvariable=self.portrait_id, state='disabled', width=12)
        self.portrait_entry.grid(row=0, column=2, sticky='w')
        self.choose_portrait_button = ttk.Button(panel, text='Bild auswählen …', style='Compact.TButton',
                                                 command=self.choose_portrait, state='disabled')
        self.choose_portrait_button.grid(row=0, column=2, sticky='w', padx=(90, 0))
        self.portrait_enabled = tk.BooleanVar(value=False)
        ttk.Label(panel, text='Bild:').grid(row=1, column=1, sticky='w', pady=4)
        self.portrait_check = ttk.Checkbutton(panel, variable=self.portrait_enabled, state='disabled')
        self.portrait_check.grid(row=1, column=2, sticky='w')
        self.portrait_flag = tk.StringVar(value='Bild aktiviert: —')
        self.asset_status = tk.StringVar(value='Bild im Katalog: —')
        ttk.Label(panel, textvariable=self.asset_status).grid(row=2, column=1, columnspan=2, sticky='w')
        self.preview_status = tk.StringVar()
        caption_area = ttk.Frame(panel, width=225, height=45)
        caption_area.grid(row=3, column=1, columnspan=2, sticky='nw')
        caption_area.pack_propagate(False)
        ttk.Label(caption_area, textvariable=self.preview_status, wraplength=220, anchor='nw').pack(fill='both', expand=True, pady=4)
        ttk.Button(panel, text='Bilderordner wählen …', command=self.choose_portrait_folder).grid(row=4, column=1, columnspan=2, sticky='w')
        self.overall_card = tk.Frame(panel, bg='#1c3a52', highlightbackground='#2f5470', highlightthickness=1)
        self.overall_card.place(x=245, y=65, width=140, height=102)
        tk.Label(self.overall_card, text='GESAMTSTÄRKE', bg='#1c3a52', fg='#9db3c4', font=('Bahnschrift', 9, 'bold')).pack(pady=(5, 0))
        self.overall_text = tk.StringVar(value='—')
        tk.Label(self.overall_card, textvariable=self.overall_text, bg='#1c3a52', fg='#ffffff', font=('Bahnschrift', 30, 'bold')).pack()
        self.overall_origin = tk.StringVar()
        tk.Label(self.overall_card, textvariable=self.overall_origin, bg='#1c3a52', fg='#9db3c4', font=('Bahnschrift', 8), wraplength=132).pack()
        # NHL 25 is no longer offered in the UI (user, 05.11.2026); its code remains the
        # foundation the NHL 27 editor builds on.
        self.version = tk.StringVar(value='NHL 27')
        year_widget = self.inputs['birth_year']
        self.birthday = tk.StringVar()
        self.birthday_entry = ttk.Entry(year_widget.master, textvariable=self.birthday, width=30, state='disabled')
        self.birthday_grid = {k: v for k, v in year_widget.grid_info().items() if k != 'in'}
        self.variables['active_overall'].trace_add('write', self.refresh_overall_card)
        for field in NHL27_FORM_FIELDS:
            if (field.group == 'Attribute' and field.key != 'active_overall') or field.key == 'player_type':
                self.variables[field.key].trace_add('write', self.recalculate_overall)
        self.updating_ratings = False
        self.portrait_id.trace_add('write', self.portrait_edited)
        self.portrait_enabled.trace_add('write', self.portrait_edited)
        self.forms = NHL27Forms(self)
        self.player_filters=PlayerFilters(self)
        self.player_body=self.players.master.master.master
        self.active_section='players';self.section=tk.StringVar(value='players')
        # Section switch lives in the toolbar row: Spieler · Teams · Liga · Speichern,
        # shaped like the Speichern button; the active section is shown in teal.
        style=ttk.Style(root)
        style.layout('Section.TRadiobutton',style.layout('Toolbutton'))
        style.configure('Section.TRadiobutton',padding=style.lookup('TButton','padding'),anchor='center',
                        background='#dde5eb',foreground='#243449',relief='raised',borderwidth=1)
        style.map('Section.TRadiobutton',
                  background=[('disabled','#e4e9ec'),('selected','#007c80'),('active','#d2eeed')],
                  foreground=[('disabled','#9aa8b0'),('selected','white')],
                  relief=[('selected','sunken')])
        self.section_buttons={}
        toolbar=self.export_button.master
        for key,title in reversed([('players','Spieler'),('teams','Teams'),('league','Liga')]):
            button=ttk.Radiobutton(toolbar,text=title,value=key,variable=self.section,command=self.change_section,
                                   style='Section.TRadiobutton',width=9)
            button.pack(side='right',padx=(0,6));self.section_buttons[key]=button
        # 29.11.2026: free space right after opening; staged edits can be kept in a file.
        space_bar=ttk.Frame(root,padding=(18,0,18,6))
        space_bar.pack(fill='x',after=toolbar)
        self.space_text=tk.StringVar(value='Freier Platz: —')
        self.load_pending_button=ttk.Button(space_bar,text='Vorgemerkte laden …',style='Compact.TButton',command=self.load_pending)
        self.load_pending_button.pack(side='right')
        self.save_pending_button=ttk.Button(space_bar,text='Vorgemerkte sichern …',style='Compact.TButton',command=self.save_pending)
        self.save_pending_button.pack(side='right',padx=6)
        # 08.12.2026: display language for the public version (German stays the internal language).
        other='de' if i18n.current()=='en' else 'en'
        self.language_button=ttk.Button(space_bar,text=i18n.LANGUAGES[other],style='Compact.TButton',
                                        command=lambda:self.switch_language(other))
        self.language_button.pack(side='right',padx=(0,6))
        self.space_label=ttk.Label(space_bar,textvariable=self.space_text,font=('Bahnschrift',10,'bold'))
        self.space_label.pack(side='left')
        self.team_page=TeamPage(self,root)
        self.league_page=LeaguePage(self,root)
        self.restore_layout()
        self.set_busy(False)
        for key in ('player_type','position'):
            self.variables[key].trace_add('write',lambda *_:self.forms.update_relevance() if not self.updating_ratings else None)
        self.status.set('NHL 27: DATA mit zugehöriger INDEX oder vollständiges Save-ZIP öffnen.')
        # Show the NHL 27 layout right away, not only after a save is loaded.
        self.apply_layout(True)
        self.questions = queue.Queue()
        self.root.after(150, self.poll_questions)
        # 06.12.2026: flat modern look for every page (user: "sieht aus wie Windows XP").
        apply_theme(root)

    def set_busy(self, busy):
        if not self.is_nhl27:
            super().set_busy(busy)
        else:
            self.busy=busy
            for button in (self.open_button,self.stage_button,self.reset_button):
                button.configure(state='disabled' if busy else 'normal')
            self.export_button.configure(state='normal' if not busy and self.document else 'disabled')
            self.search_entry.configure(state='disabled' if busy else 'normal')
            if busy:self.progress.start(12)
            else:self.progress.stop()
        if self.is_nhl27:
            for key, widget in self.inputs.items():
                field = self.document.field_for(self.current,key) if self.current is not None else NHL27_FIELD_MAP[key]
                widget.configure(state='disabled' if busy or self.current is None
                                 or not self.document.field_enabled(self.current,key)
                                 else 'readonly' if field.choices is not None or key == 'potential' else 'normal')
        if hasattr(self, 'birthday_entry'):
            self.birthday_entry.configure(state='normal' if self.is_nhl27 and self.current is not None and not busy else 'disabled')
        if hasattr(self, 'portrait_entry'):
            state = 'normal' if self.is_nhl27 and self.current is not None and not busy else 'disabled'
            self.portrait_entry.configure(state=state)
            self.portrait_check.configure(state=state)
            self.choose_portrait_button.configure(state=state)
        if hasattr(self,'forms'):
            for button in self.forms.action_buttons:
                button.configure(state='normal' if self.is_nhl27 and self.current is not None and not busy else 'disabled')
        if hasattr(self,'save_pending_button'):
            state='normal' if self.is_nhl27 and self.document and not busy else 'disabled'
            for button in (self.save_pending_button,self.load_pending_button):button.configure(state=state)
        if hasattr(self,'player_filters'):self.player_filters.set_busy(busy)
        if hasattr(self,'team_page'):
            self.team_page.set_busy(busy)
            self.section_buttons['players'].configure(state='disabled' if busy else 'normal')
            self.section_buttons['teams'].configure(state='normal' if self.team_page.available() and not busy else 'disabled')
        if hasattr(self,'league_page'):
            self.league_page.set_busy(busy)
            self.section_buttons['league'].configure(state='normal' if self.league_page.available() and not busy else 'disabled')

    def change_section(self):
        desired=self.section.get()
        if (self.busy or desired=='teams' and not self.team_page.available()
                or desired=='league' and not self.league_page.available() or not self.stage()):
            self.section.set(self.active_section);return False
        self.player_body.pack_forget();self.team_page.frame.pack_forget();self.league_page.frame.pack_forget()
        target={'players':self.player_body,'teams':self.team_page.frame}.get(desired,self.league_page.frame)
        target.pack(fill='both',expand=True,padx=18 if desired=='players' else 0,before=self.progress.master)
        self.active_section=desired
        if desired=='teams':
            self.team_page.refresh_list();self.team_page.populate()
        else:self.filter_players()
        return True

    def show_player(self,offset):
        self.section.set('players')
        if not self.change_section():return
        for variable in self.player_filters.variables.values():variable.set('Alle')
        self.search.set('');self.filter_players()
        if self.players.exists(str(offset)):
            self.players.selection_set(str(offset));self.players.see(str(offset));self.select_player()

    def open_file(self):
        if self.busy or (self.document and not self.stage()):
            return
        if self.document and self.document.pending and not messagebox.askyesno(
                'Andere Datei öffnen', 'Vorgemerkte Änderungen verwerfen?', parent=self.root):
            return
        start = self.setting_folder('last_open_folder') or HERE.parent
        path = filedialog.askopenfilename(title='NHL 27 DATA oder Save-ZIP öffnen', initialdir=str(start),
                                         filetypes=[('DATA und ZIP', 'DATA *.zip'), ('Alle Dateien', '*')])
        if path:
            self.remember_setting('last_open_folder', Path(path).parent)
            self.load_source(path)

    def switch_language(self, language):
        """Store the language and restart the editor (asks first when something is staged)."""
        try:
            i18n.save_language(language, self.SETTINGS_FILE)
        except OSError as error:
            messagebox.showerror('Editor', str(error), parent=self.root)
            return
        restart = 'Neu starten?' if language == 'de' else 'Restart now?'
        note = ('Die Sprache gilt ab dem nächsten Start.' if language == 'de'
                else 'The language applies from the next start.')
        if self.busy or (self.document and self.document.pending):
            messagebox.showinfo('Editor', note, parent=self.root)
            return
        if messagebox.askyesno('Editor', note + '\n\n' + restart, parent=self.root):
            import subprocess
            subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve())], cwd=str(HERE.parent))
            self.root.destroy()

    SETTINGS_FILE = HERE / 'settings.json'

    def read_settings(self):
        try:
            data = json.loads(self.SETTINGS_FILE.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def setting_folder(self, key):
        """Stored folder, or None if missing or no longer present (e.g. other computer, drive not attached)."""
        value = self.read_settings().get(key)
        if isinstance(value, str) and value:
            folder = Path(value)
            if folder.is_dir():
                return folder
            # Remembered save folder may have been deleted: fall back to the nearest existing parent.
            for parent in folder.parents:
                if key != 'portrait_folder' and parent.is_dir() and parent != Path(parent.anchor):
                    return parent
        return None

    # Window size/position and divider positions (user 20.12.2026): stored in settings.json on close, restored on start.
    def layout_panes(self):
        return {'players': self.player_body, 'teams': self.team_page.panes}

    def restore_layout(self):
        self._normal_geometry = None
        self._panes_seen = set()
        layout = self.read_settings().get('layout')
        layout = layout if isinstance(layout, dict) else {}
        geometry = layout.get('geometry')
        match = re.fullmatch(r'(\d+)x(\d+)\+(-?\d+)\+(-?\d+)', geometry) if isinstance(geometry, str) else None
        if match:
            width, height, x, y = map(int, match.groups())
            left, top, screen_w, screen_h = self.desktop_area()
            width, height = min(width, screen_w), min(height, screen_h)
            # Keep the title bar reachable if a monitor was removed since the last start.
            x = min(max(x, left), left + max(0, screen_w - 200))
            y = min(max(y, top), top + max(0, screen_h - 100))
            self._normal_geometry = f'{width}x{height}+{x}+{y}'
            self.root.geometry(self._normal_geometry)
        if layout.get('zoomed') is True:
            self.root.after(50, lambda: self.root.state('zoomed'))
        self.root.bind('<Configure>', self.track_geometry, add='+')
        sashes = layout.get('sashes') if isinstance(layout.get('sashes'), dict) else {}
        for key, panes in self.layout_panes().items():
            def mapped(_event, key=key, panes=panes):
                if key in self._panes_seen:
                    return
                self._panes_seen.add(key)
                position = sashes.get(key)
                if isinstance(position, int) and position > 0:
                    # After the window got its final size; a position beyond the width is clamped by Tk.
                    self.root.after(120, lambda: panes.sashpos(0, position))
            panes.bind('<Map>', mapped, add='+')

    def desktop_area(self):
        """Whole desktop over all monitors (x, y, width, height), so a window on a second monitor stays there."""
        if sys.platform == 'win32':
            try:
                import ctypes
                metric = ctypes.windll.user32.GetSystemMetrics
                area = metric(76), metric(77), metric(78), metric(79)  # SM_X/Y/CX/CYVIRTUALSCREEN
                if area[2] > 0 and area[3] > 0:
                    return area
            except (AttributeError, OSError):
                pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def track_geometry(self, event):
        if event.widget is self.root and self.root.state() == 'normal':
            self._normal_geometry = self.root.geometry()

    def save_layout(self):
        data = self.read_settings()
        old = data.get('layout') if isinstance(data.get('layout'), dict) else {}
        sashes = dict(old.get('sashes') or {})
        for key, panes in self.layout_panes().items():
            if key in self._panes_seen:  # never shown this session -> keep the stored position
                try:
                    sashes[key] = int(panes.sashpos(0))
                except tk.TclError:
                    pass
        layout = {'zoomed': self.root.state() == 'zoomed', 'sashes': sashes,
                  'geometry': self._normal_geometry or old.get('geometry') or self.root.geometry()}
        data['layout'] = layout
        try:
            self.SETTINGS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass  # Convenience only.

    def remember_setting(self, key, folder):
        data = self.read_settings()
        data[key] = str(folder)
        try:
            self.SETTINGS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass  # Convenience only; never block loading or exporting.

    def load_source(self, path, version='NHL 27'):
        self.status.set('Spielstand wird dekodiert …')
        cls = NHL27Document if version == 'NHL 27' else EditorDocument
        self.work(lambda: cls(Path(path)), self.loaded)

    def loaded(self, document):
        self.updating_ratings=True
        self.current=None
        self.team_page.current=None;self.team_page.baseline=None
        if self.active_section!='players':
            self.team_page.frame.pack_forget();self.league_page.frame.pack_forget()
            self.player_body.pack(fill='both',expand=True,padx=18,before=self.progress.master)
        self.active_section='players';self.section.set('players')
        self.apply_layout(isinstance(document, NHL27Document))
        for var in self.variables.values():
            var.set('')
        self.form_baseline = {key: var.get() for key, var in self.variables.items()}
        self.stats_tabs.load(document if isinstance(document, NHL27Document) else None)
        super().loaded(document)
        self.root.title('NHL Savegame Editor')
        if self.is_nhl27:
            self.status.set(f'{len(document.players):,} Spieler geladen · NHL 27 · Stammdaten, Vertrag, Attribute und Porträts')
        self.show_free_space()
        self.updating_ratings=False
        self.team_page.load();self.league_page.load();self.set_busy(False)

    LOW_SPACE = 1000  # bytes; below this the label turns red when DATA cannot grow

    def show_free_space(self):
        if not self.is_nhl27 or not self.document:
            self.space_text.set('Freier Platz: —')
            self.space_label.configure(foreground='#eef3f6')
            return
        free, locked = nhl27_pending.free_space(self.document)
        number = f'{free:,}'.replace(',', '.')
        low = locked and free < self.LOW_SPACE
        note = ('wenig Platz, Speichern kann scheitern' if low else
                'DATA kann nicht wachsen' if locked else 'DATA-Kopie darf bei Bedarf wachsen')
        self.space_text.set(f'Freier Platz: {number} Byte · {note}')
        self.space_label.configure(foreground='#ff7a6b' if low else '#eef3f6')

    def save_pending(self):
        if self.busy or not self.is_nhl27 or not self.document or not self.stage():
            return
        if not self.document.pending:
            messagebox.showinfo('Keine Änderungen', 'Es ist nichts vorgemerkt.', parent=self.root)
            return
        from datetime import datetime
        start = self.setting_folder('last_pending_folder') or HERE.parent / 'saves'
        path = filedialog.asksaveasfilename(
            title='Vorgemerkte Änderungen sichern', initialdir=str(start), parent=self.root, defaultextension='.json',
            initialfile=f'Vorgemerkt-{self.document.slot_name}-{datetime.now():%Y%m%d-%H%M%S}.json',
            filetypes=[('Vorgemerkte Änderungen', '*.json')])
        if not path:
            return
        try:
            content = nhl27_pending.write(self.document, path)
        except (OSError, ValueError) as error:
            messagebox.showerror('Nicht gesichert', str(error), parent=self.root)
            return
        self.remember_setting('last_pending_folder', Path(path).parent)
        self.status.set(f"{len(content['units'])} Einträge gesichert: {path}. Der Spielstand wurde nicht verändert.")

    def load_pending(self):
        if self.busy or not self.is_nhl27 or not self.document or not self.stage():
            return
        start = self.setting_folder('last_pending_folder') or HERE.parent / 'saves'
        path = filedialog.askopenfilename(title='Vorgemerkte Änderungen laden', initialdir=str(start), parent=self.root,
                                         filetypes=[('Vorgemerkte Änderungen', '*.json')])
        if not path:
            return
        doc = self.document
        try:
            plan = nhl27_pending.read(doc, path)
        except (OSError, ValueError) as error:
            messagebox.showerror('Nicht geladen', str(error), parent=self.root)
            return
        self.remember_setting('last_pending_folder', Path(path).parent)

        def listing(lines):
            return '\n'.join(lines[:12]) + (f'\n… und {len(lines)-12} weitere' if len(lines) > 12 else '')
        rejected = [f'{name}: {reason}' for name, reason in plan.rejected]
        if not plan.units and not plan.conflicts:
            text = 'Es gibt nichts zu übernehmen.'
            if plan.already:
                text += f'\n{len(plan.already)} Einträge stehen schon so im Save.'
            if rejected:
                text += '\n\nNicht übernehmbar:\n' + listing(rejected)
            messagebox.showinfo('Vorgemerkte laden', text, parent=self.root)
            return
        text = f'Gefunden: {nhl27_pending.summary(plan)}.'
        if plan.slot != doc.slot_name:
            text += f'\nDie Datei stammt aus Slot {plan.slot}, geladen ist {doc.slot_name}.'
        if doc.pending:
            text += '\nBisher Vorgemerktes wird dabei ersetzt.'
        with_conflicts = False
        if plan.conflicts:
            text += ('\n\nBei diesen Einträgen steht im geladenen Save inzwischen ein anderer Wert als beim Sichern:\n'
                     + listing([f'{unit.name}: {len(unit.conflicts)} Werte' for unit in plan.conflicts])
                     + '\n\nJa = auch diese übernehmen\nNein = diese auslassen\nAbbrechen = nichts ändern')
            with_conflicts = messagebox.askyesnocancel('Vorgemerkte laden', text, icon='warning', default='no',
                                                       parent=self.root)
            if with_conflicts is None:
                return
        elif not messagebox.askyesno('Vorgemerkte laden', text + '\n\nÜbernehmen?', parent=self.root):
            return
        if self.active_section != 'players':
            self.section.set('players')
            if not self.change_section():
                return
        done, errors = nhl27_pending.apply(doc, plan, with_conflicts)
        # Redraw the open form first: its new baseline keeps the old inputs from being staged over the file.
        if self.current is not None:
            self.populate()
        self.team_page.load()
        self.league_page.load()
        self.refresh_review()
        self.filter_players()
        notes = rejected + [f'{name}: {reason}' for name, reason in errors]
        self.status.set(f'{len(done)} Einträge vorgemerkt, {len(notes)} nicht übernehmbar. Mit „Speichern …“ exportieren.')
        if notes:
            messagebox.showwarning('Nicht alles übernommen', listing(notes), parent=self.root)

    def apply_layout(self, nhl27):
        """Switch the player view between the NHL 27 and NHL 25 layouts (also used before any save is loaded)."""
        self.is_nhl27 = nhl27
        self.forms.activate(self.is_nhl27)
        self.player_filters.activate(self.is_nhl27)
        if self.potential_label:
            self.potential_label.configure(text='Potential (1–10)' if self.is_nhl27 else 'Potentialspanne')
        if self.birthday_label:
            self.birthday_label.configure(text='Geburtstag (TT.MM.JJJJ)' if self.is_nhl27 else 'Geburtsjahr')
        if self.is_nhl27:
            self.inputs['birth_year'].grid_remove()
            self.birthday_entry.grid(**self.birthday_grid)
        else:
            self.birthday_entry.grid_remove()
            self.inputs['birth_year'].grid()
        self.birthday_baseline = None
        for widget, original in self.field_notes:
            if not self.is_nhl27:
                widget.configure(text=original)
            elif original.startswith('Gehalt'):
                widget.configure(text='Gehalt als ganzen Betrag eingeben, z. B. 3.000.000.\n'
                                 'Schrittweite: 5.000. Restlaufzeit: 0–8 Jahre.\n'
                                 '1-Way und 2-Way sind getrennt wählbar.')
            else:
                widget.configure(text='Potential: 1–10, Name wie im Spiel je nach Position.\n'
                                 'Ab ca. 27 Jahren zeigt das Spiel Präzision „Exakt“ und\n'
                                 'das Potential nach der aktuellen Gesamtstärke.\n'
                                 'Unbekannte bestehende Werte werden nicht automatisch ersetzt.\n'
                                 'Draftposition: 0–255.')
        self.export_button.configure(text='Speichern …' if self.is_nhl27 else 'Neue DATA exportieren …')
        self.version.set('NHL 27' if self.is_nhl27 else 'NHL 25')
        for tab in self.tabs.tabs():
            self.tabs.forget(tab)
        if self.is_nhl27:
            # NHL 27 shows only Stammdaten, Vertrag and Attribute (user request 05.11.2026).
            # The review list stays alive off-screen; refresh_review keeps filling it.
            for tab, title in self.legacy_tabs[:3]:
                self.tabs.add(tab, text=title)
            for tab, title in self.stats_tabs.frames():
                self.tabs.add(tab, text=title)
            columns = [('name','Spieler',180),('nation','Nationalität',110),('ovr','GES',45),('age','Alter',45),
                       ('position','Position',65),('team','Aktuelle Mannschaft',180),('pro_team','Pro-Team',180),
                       ('draft_year','Draftjahr',75),('draft_pick','Draftposition',85),('portrait','Porträt-ID',78),('flag','Aktiv',50),('asset','Bild',60)]
            self.players.configure(columns=tuple(key for key,_,_ in columns))
        else:
            attributes = [f for f in NHL27_FORM_FIELDS if f.group=='Attribute']
            for index, field in enumerate(attributes):
                label,widget = self.attribute_widgets[field.key]
                label.configure(text=field.label)
                row,col = index % 13,index // 13*2
                label.grid(row=row,column=col)
                widget.grid(row=row,column=col+1)
            for tab, title in self.legacy_tabs:
                self.tabs.add(tab, text=title)
            self.players.configure(columns=('name', 'ovr', 'term'))
            columns = [('name', 'Spieler', 245), ('ovr', 'GES', 48), ('term', 'Jahre', 55)]
        for key, title, width in columns:
            self.players.heading(key, text=title, command=lambda k=key: self.sort_players(k))
            self.players.column(key, width=width, minwidth=150 if key == 'name' else 40, stretch=key == 'name')
        self.column_titles = {key: title for key, title, width in columns}
        if self.sort_column not in self.column_titles:
            self.sort_column = None

    def filter_players(self, *_):
        if not self.is_nhl27:
            super().filter_players()
            self.apply_sort()
            return
        if not self.document or self.busy:
            return
        if not self.stage():
            return
        query = self.search.get().casefold().split()
        metadata={offset:self.player_filters.metadata(self.document,offset) for offset in self.document.players}
        self.player_filters.update_options(metadata.values())
        self.players.delete(*self.players.get_children())
        for original in sorted(self.document.players.values(), key=lambda p: (p.last_name.casefold(), p.first_name.casefold(), p.offset)):
            p = self.document.player(original.offset)
            birthplace = self.document.pending.get((p.offset, 'birthplace'), original.city)
            haystack = f'{p.full_name} {p.portrait_id} {birthplace}'.casefold()
            if all(word in haystack for word in query) and self.player_filters.matches(metadata[p.offset]):
                values = self.document.values(p.offset)
                self.players.insert('', 'end', iid=str(p.offset), values=self.player_row(p.offset,values))
        self.counter.set(f'{len(self.players.get_children())} / {len(self.document.players)} Spieler')
        if not self.players.get_children() and any(self.player_filters.variables[key].get()!='Alle' for key in ('team','pro_team')):
            self.status.set('Team im Katalog vorhanden; keine passende gespeicherte Spielerzuordnung für diese Filter gefunden.')
        elif self.status.get().startswith('Team im Katalog vorhanden;'):
            self.status.set('Spielerliste aktualisiert.')
        self.apply_sort()
        if self.current is not None and self.players.exists(str(self.current)):
            self.players.selection_set(str(self.current))

    def sort_players(self, column):
        if self.busy or not self.document or not self.stage():
            return
        self.sort_descending = not self.sort_descending if self.sort_column == column else False
        self.sort_column = column
        self.apply_sort()

    def apply_sort(self):
        column = self.sort_column
        if column in self.column_titles:
            def key(item):
                text = self.players.set(item, column)
                if column in ('ovr', 'age', 'term', 'portrait','draft_year','draft_pick'):
                    if text=='—':return 2155 if column=='draft_year' else 999
                    return int(text)
                if column in ('flag', 'asset'):
                    return text == 'Ja'
                if column!='name':return text.casefold()
                values = self.document.values(int(item))
                return values['last_name'].casefold(), values['first_name'].casefold()
            rows = sorted(self.players.get_children(), key=key, reverse=self.sort_descending)
            for position, row in enumerate(rows):
                self.players.move(row, '', position)
        for name, title in self.column_titles.items():
            suffix = (' ▼' if self.sort_descending else ' ▲') if name == column else ''
            self.players.heading(name, text=title+suffix)

    def refresh_player_details(self, values):
        self.player_details.configure(text=f"Geburtstag: {values['birth_day']:02d}."
                                      f"{values['birth_month']:02d}.{values['birth_year']}"
                                      f" · GES {values['active_overall']} · Geburtsort: {values['birthplace'] or '—'}")

    @staticmethod
    def player_age(values, today=None):
        # Age on the save's approximate game date (newest event, nhl27_gamedate, 21.12.2026); the computer's
        # date only when the save has none.
        from datetime import date
        today = today or date.today()
        born = (values['birth_month'], values['birth_day'])
        return today.year - values['birth_year'] - ((today.month, today.day) < born)

    def player_row(self,offset,values=None):
        doc=self.document
        p=doc.player(offset);values=values if values is not None else doc.values(offset)
        team,pro=doc.team_ids(offset)
        nation=NHL27_FIELD_MAP['nationality'].choices.get(values['nationality'],f"Unbekannt [{values['nationality']}]")
        position=NHL27_FIELD_MAP['position'].choices.get(values['position'],f"Unbekannt [{values['position']}]")
        marker=' *' if any(record==offset for record,key in doc.pending) else ''
        found=(self.portrait_folder/f'{p.portrait_id}.png').is_file()
        return (p.full_name+marker,nation,values['active_overall'],self.player_age(values,doc.game_date),position,doc.team_name(team),doc.team_name(pro),
                '—' if values['draft_year']==2155 else values['draft_year'],
                '—' if values['draft_year']==2155 or not values['draft_pick'] else values['draft_pick'],p.portrait_id,
                'Ja' if p.portrait_flag else 'Nein','Ja' if found else 'Fehlt')

    def populate(self):
        if not self.is_nhl27:
            super().populate()
            self.clear_preview('Porträtfelder sind bisher für NHL 27 zugeordnet.')
            self.overall_origin.set('NHL25')
            return
        self.updating_ratings = True
        try:
            self.populate_nhl27()
        finally:
            self.updating_ratings = False

    def populate_nhl27(self):
        player = self.document.player(self.current)
        values = self.document.values(self.current)
        self.player_title.configure(text=player.full_name)
        self.refresh_player_details(values)
        self.forms.team.set(self.document.team_membership(self.current))
        team_number=self.document.roster_number(self.current)
        self.forms.team_jersey.set(str(team_number) if team_number else '–')
        self.forms.layout_attributes(self.document.position(self.current)==4)
        for original_field in NHL27_FORM_FIELDS:
            field = self.document.field_for(self.current,original_field.key)
            value = values[field.key]
            if field.choices is not None:
                options = {(label if field.key in ('position','secondary_position','draft_team','fighting_tendency','shoots','height','weight','potential','precision') else f'{label} [{raw}]'): raw for raw, label in field.choices.items()}
                if value not in options.values():
                    options[f'Unbekannt [{value}] – unverändert erhalten'] = value
                self.combo_values[field.key] = options
                self.inputs[field.key].configure(values=list(options))
                shown = next(label for label, raw in options.items() if raw == value)
            elif field.kind == 'salary':
                shown = f'{value:,}'.replace(',', '.')
            elif field.key == 'draft_year' and value == 2155:
                shown = 'Keine Angabe'
            else:
                shown = str(value)
            if field.key == 'potential':
                self.inputs['potential'].configure(height=10)
            self.variables[field.key].set(shown)
        self.birthday.set(f"{values['birth_day']:02d}.{values['birth_month']:02d}.{values['birth_year']}")
        self.birthday_baseline = self.birthday.get()
        self.form_baseline = {key: var.get() for key, var in self.variables.items()}
        self.updating_portrait = True
        try:
            self.portrait_id.set(str(player.portrait_id))
            self.portrait_enabled.set(bool(player.portrait_flag))
        finally:
            self.updating_portrait = False
        self.portrait_baseline = (self.portrait_id.get(), self.portrait_enabled.get())
        self.update_portrait(player)
        self.overall_origin.set('Vorgemerkt' if (self.current,'active_overall') in self.document.pending else 'Gespeichert')
        self.stats_tabs.show(self.current)
        self.set_busy(False)
        self.forms.update_relevance()

    def clear_preview(self, text):
        self.preview_image = None
        self.preview_info = None
        self.preview_label.configure(image='', text='Keine Vorschau')
        self.portrait_id.set('—')
        self.portrait_enabled.set(False)
        self.portrait_flag.set('Bild aktiviert: —')
        self.asset_status.set('Bild im Katalog: —')
        self.preview_status.set(text)
        self.portrait_baseline = None

    def update_portrait(self, player):
        info = portrait_info(player, self.portrait_folder)
        self.preview_info = info
        self.portrait_flag.set('Bild aktiviert: ' + ('Ja' if info['enabled'] else 'Nein'))
        self.asset_status.set('Bild im Katalog: ' + ('Vorhanden' if info['found'] else 'Fehlt'))
        self.preview_status.set(info['status'])
        self.preview_image = None
        self.preview_label.configure(image='', text='Kein Bild zu dieser ID')
        if info['preview'] and info['preview'].is_file():
            try:
                with Image.open(info['preview']) as image:
                    image = image.convert('RGBA')
                    image.thumbnail((256, 170), Image.Resampling.LANCZOS)
                    self.preview_image = ImageTk.PhotoImage(image, master=self.root)
                self.preview_label.configure(image=self.preview_image, text='')
            except (OSError, ValueError, tk.TclError):
                self.preview_status.set('Bilddatei vorhanden, konnte aber nicht gelesen werden.')

    def refresh_overall_card(self, *_):
        text = self.variables['active_overall'].get().strip()
        self.overall_text.set(text if text.isdecimal() and 0 <= int(text) <= 99 else '—')
        if self.is_nhl27 and not self.updating_ratings:
            self.overall_origin.set('Manuell')

    def recalculate_overall(self, *_):
        if self.updating_ratings or not self.is_nhl27 or self.current is None or self.busy:
            return
        values = self.document.values(self.current)
        try:
            for field in NHL27_FORM_FIELDS:
                if field.group == 'Attribute' and field.key != 'active_overall' and self.document.field_enabled(self.current,field.key):
                    text = self.variables[field.key].get().strip()
                    if not text.isascii() or not text.isdecimal():
                        raise ValueError()
                    values[field.key] = int(text)
            values['player_type'] = self.combo_values['player_type'][self.variables['player_type'].get()]
        except (ValueError,KeyError):
            self.overall_origin.set('Attribute unvollständig')
            return
        position=self.document.position(self.current)
        if 'position' in self.combo_values:
            primary=self.combo_values['position'].get(self.variables['position'].get())
            if primary in POSITION_GROUP and primary!=self.document.values(self.current)['position']:
                position=POSITION_GROUP[primary]
        score,code = calculate_overall(position,values['player_type'],values)
        if score is None:
            self.overall_origin.set('Keine Formel für Typ' if code is None else 'Attribute prüfen')
            return
        self.variables['active_overall'].set(str(score))
        self.overall_origin.set(f'NHL27-Formel · {code}')

    def position_changed(self, _=None):
        if not self.updating_ratings and self.is_nhl27 and self.current is not None:
            self.stage()

    def choose_portrait(self):
        if self.busy or not self.is_nhl27 or self.current is None:
            return
        if not self.portrait_folder.is_dir():
            messagebox.showerror('Bilderordner fehlt', 'Bitte zuerst den Bilderordner mit den exportierten Porträts wählen.', parent=self.root)
            return
        selected = filedialog.askopenfilename(parent=self.root, title='Spielerporträt auswählen',
                                              initialdir=str(self.portrait_folder), filetypes=[('Spielerporträts', '*.png')])
        if not selected:
            return
        try:
            path = Path(selected).resolve()
            if path.parent != self.portrait_folder.resolve() or path.suffix.lower() != '.png':
                raise ValueError('Bitte ein PNG aus dem eingestellten Spielerbilderordner auswählen.')
            try:
                pid = self.parse_portrait_id(path.stem)
            except ValueError:
                raise ValueError('Der Bildname muss eine Porträt-ID von 0 bis 65535 sein, z. B. 1082.png.') from None
            with Image.open(path) as image:
                image.verify()
        except (ValueError, OSError) as error:
            messagebox.showerror('Bild nicht zuweisbar', str(error), parent=self.root)
            return
        self.portrait_id.set(str(pid))
        self.portrait_enabled.set(pid != 0)
        self.status.set(f'Porträt {pid} ausgewählt. Änderungen vormerken, um die Zuweisung zu übernehmen.')

    def choose_portrait_folder(self):
        path = filedialog.askdirectory(title='Ordner mit <Porträt-ID>.png auswählen', initialdir=self.portrait_folder)
        if path:
            self.portrait_folder = Path(path)
            self.remember_setting('portrait_folder', self.portrait_folder)
            self.filter_players()
            if self.is_nhl27 and self.current is not None:
                self.portrait_edited()

    def stage(self):
        if getattr(self,'active_section','players')=='teams':return self.team_page.stage()
        if not self.is_nhl27:
            return super().stage()
        if not self.document or self.current is None or self.portrait_baseline is None:
            return True
        form = (self.portrait_id.get(), self.portrait_enabled.get())
        changed = {key: var.get() for key, var in self.variables.items() if var.get() != self.form_baseline.get(key)}
        birthday_changed = self.birthday_baseline is not None and self.birthday.get() != self.birthday_baseline
        if form == self.portrait_baseline and not changed and not birthday_changed:
            return True
        try:
            pid = self.parse_portrait_id(form[0])
            values = {}
            if form != self.portrait_baseline:
                values.update(portrait_id=pid, portrait_flag=int(form[1]))
            for key, text in changed.items():
                field = self.document.field_for(self.current,key)
                if field.choices is not None:
                    values[key] = self.combo_values[key][text]
                elif field.kind in ('name', 'place'):
                    # The game stores birthplaces in capitals.
                    values[key] = text.strip().upper() if field.kind == 'place' else text.strip()
                else:
                    try:
                        values[key] = int(text.replace('.', '').replace(' ', '') if field.kind == 'salary' else text)
                    except ValueError:
                        raise ValueError(f'{field.label}: ganze Zahl eingeben.') from None
            if birthday_changed:
                from datetime import date
                parts = self.birthday.get().strip().split('.')
                if len(parts) != 3 or any(not p.isascii() or not p.isdecimal() for p in parts) or len(parts[2]) != 4:
                    raise ValueError('Geburtstag im Format TT.MM.JJJJ eingeben.')
                day, month, year = map(int, parts)
                try:
                    date(year, month, day)
                except ValueError:
                    raise ValueError('Dieses Geburtsdatum gibt es nicht.') from None
                values.update(birth_day=day, birth_month=month, birth_year=year)
            triggers = {f.key for f in NHL27_FORM_FIELDS if f.group=='Attribute' and f.key!='active_overall'} | {'player_type','position'}
            if values.keys() & triggers:
                current_values = self.document.values(self.current)
                current_values.update(values)
                position=POSITION_GROUP[current_values['position']] if 'position' in values else self.document.position(self.current)
                score,code = calculate_overall(position,current_values['player_type'],current_values)
                if code is not None and score is None:
                    raise ValueError('Die GES-Berechnung benötigt gültige Attribute von 0 bis 99.')
                if score is not None:
                    values['active_overall']=score
                    self.variables['active_overall'].set(str(score))
            self.document.stage(self.current, values)
        except (ValueError, KeyError) as error:
            messagebox.showerror('Eingabe prüfen', str(error), parent=self.root)
            return False
        self.portrait_baseline = form
        values = self.document.values(self.current)
        self.variables['birth_year'].set(str(values['birth_year']))
        self.birthday.set(f"{values['birth_day']:02d}.{values['birth_month']:02d}.{values['birth_year']}")
        self.birthday_baseline = self.birthday.get()
        self.form_baseline = {key: var.get() for key, var in self.variables.items()}
        self.refresh_review()
        p = self.document.player(self.current)
        values = self.document.values(self.current)
        if self.players.exists(str(p.offset)):
            self.players.item(str(p.offset), values=self.player_row(p.offset,values))
        self.player_title.configure(text=p.full_name)
        self.refresh_player_details(values)
        self.apply_sort()
        self.status.set('Spieleränderungen vorgemerkt. Export erstellt DATA und INDEX als Paar.')
        if 'position' in values:self.populate()
        return True

    @staticmethod
    def parse_portrait_id(text):
        text = text.strip()
        if not text.isascii() or not text.isdecimal() or not 0 <= int(text) <= 65535:
            raise ValueError('Porträt-ID: ganze Zahl von 0 bis 65535 eingeben.')
        return int(text)

    def portrait_edited(self, *_):
        if self.updating_portrait or not self.is_nhl27 or self.current is None:
            return
        from dataclasses import replace
        try:
            pid = self.parse_portrait_id(self.portrait_id.get())
        except ValueError:
            self.preview_info = None
            self.preview_image = None
            self.preview_label.configure(image='', text='Ungültige Porträt-ID')
            self.asset_status.set('Bild im Katalog: —')
            self.preview_status.set('Eine ganze Zahl von 0 bis 65535 eingeben.')
            return
        p = replace(self.document.player(self.current), portrait_id=pid, portrait_flag=int(self.portrait_enabled.get()))
        self.update_portrait(p)

    def refresh_review(self):
        if not self.is_nhl27:
            return super().refresh_review()
        self.review.delete(*self.review.get_children())
        changes = self.document.changes() if self.document else []
        for c in changes:
            if c.get('kind') in ('team','stat','draft','league'):
                self.review.insert('','end',values=(c['player'],c['label'],str(c['before']),str(c['after'])))
                continue
            if c.get('kind') in ('coach','scout'):
                shown = lambda v: nhl27_staff.shown_text(c['kind'], c['field'], v)
                self.review.insert('','end',values=(c['player'],c['label'],shown(c['before']),shown(c['after'])))
                continue
            if c.get('kind') == 'strategy':
                shown = lambda v: nhl27_strategy.shown_text(c['field'], v)
                self.review.insert('','end',values=(c['player'],c['label'],shown(c['before']),shown(c['after'])))
                continue
            field =self.document.field_for(int(c['record_offset'],16),c['field'])
            def display(value):
                if field.choices:
                    return field.choices.get(value, f'Rohwert {value}')
                return f'{value:,}'.replace(',', '.') if field.kind == 'salary' else str(value)
            self.review.insert('', 'end', values=(c['player'], c['label'], display(c['before']), display(c['after'])))
        players={c['record_offset'] for c in changes if c.get('kind') not in ('team','strategy','draft','league')}
        teams={c['team_id'] for c in changes if c.get('kind') in ('team','strategy')}
        self.change_count.set(f'{len(changes)} Felder · {len(players)} Spieler · {len(teams)} Teams')

    def all_99(self):
        if not self.is_nhl27:
            return super().all_99()
        if self.busy or self.current is None:
            return
        self.updating_ratings = True
        try:
            for field in NHL27_FORM_FIELDS:
                if field.group=='Attribute' and self.document.field_enabled(self.current,field.key):
                    self.variables[field.key].set('99')
        finally:
            self.updating_ratings = False
        self.recalculate_overall()

    def bulk_attributes(self,mode):
        if not self.is_nhl27 or self.busy or self.current is None:return
        try:
            if mode=='target':
                primary=self.combo_values['position'][self.variables['position'].get()]
                kind=self.combo_values['player_type'][self.variables['player_type'].get()]
                try:
                    target=int(self.forms.target_overall.get());gap=int(self.forms.skating_gap.get())
                except ValueError:
                    raise ValueError('Ziel-GES und Skating-Spanne als ganze Zahlen eingeben.') from None
                changes,model=generate_ratings(primary,kind,target,gap)
            elif mode=='random':
                low,high=int(self.forms.random_min.get()),int(self.forms.random_max.get())
                if not 36<=low<=high<=99:raise ValueError('Zufallsbereich: 36 bis 99, Minimum nicht größer als Maximum.')
            elif mode=='all':
                value=int(self.forms.bulk_value.get())
                if not 36<=value<=99:raise ValueError('Attributwert: ganze Zahl von 36 bis 99 eingeben.')
            else:raise ValueError('Unbekannte Attributaktion.')
            if mode!='target':
                changes={field.key:(random.randint(low,high) if mode=='random' else value)
                         for field in NHL27_FORM_FIELDS if field.group=='Attribute' and field.key!='active_overall'
                         and self.document.field_enabled(self.current,field.key)}
        except (ValueError,KeyError) as error:
            messagebox.showerror('Attributwerte prüfen',str(error),parent=self.root)
            return False
        self.updating_ratings=True
        try:
            for key,value in changes.items():self.variables[key].set(str(value))
        finally:self.updating_ratings=False
        self.recalculate_overall()
        self.status.set((f'Ziel-GES {target} erzeugt · {model} · Skating-Spanne höchstens {gap}. ' if mode=='target'
                        else f'{len(changes)} Attribute angepasst. ')+'Änderungen vormerken und exportieren.')
        return True

    def step_attributes(self,keys,delta):
        """-/+ buttons (user 18.12.2026): shift the given attributes by delta, clamped to the field range 0–99.
        Empty or invalid entries stay untouched; only the form changes, staging works as before."""
        if not self.is_nhl27 or self.busy or self.current is None:return 0
        changed=0
        self.updating_ratings=True
        try:
            for key in keys:
                field=NHL27_FIELD_MAP[key]
                if not self.document.field_enabled(self.current,key):continue
                text=self.variables[key].get().strip()
                if not text.isascii() or not text.isdecimal():continue
                value=min(field.maximum,max(field.minimum,int(text)+delta))
                if value!=int(text):self.variables[key].set(str(value));changed+=1
        finally:self.updating_ratings=False
        self.recalculate_overall();self.forms.update_relevance()
        return changed

    def reset_player(self):
        if not self.is_nhl27:
            return super().reset_player()
        if self.busy or self.current is None:
            return
        self.document.pending = {key: value for key, value in self.document.pending.items() if key[0] != self.current}
        self.league_page.injury_page.load()
        self.populate()
        self.refresh_review()
        self.filter_players()

    def export(self):
        if not self.is_nhl27:
            return super().export()
        if self.busy or not self.document or not self.stage():
            return
        if not self.document.pending:
            messagebox.showinfo('Keine Änderungen', 'Zuerst ein Spielerfeld ändern.', parent=self.root)
            return
        if self.active_section=='teams':
            self.section.set('players');self.change_section()
        from datetime import datetime
        start = self.setting_folder('last_export_folder') or HERE.parent / 'saves' / 'exporte'
        path = filedialog.asksaveasfilename(title='Neuen Ausgabeordner benennen', initialdir=str(start),
                                           initialfile=f'NHL27-Edit-{datetime.now():%Y%m%d-%H%M%S}',
                                           filetypes=[('Ausgabeordner', '*')], confirmoverwrite=False)
        if not path:
            return
        self.remember_setting('last_export_folder', Path(path).parent)
        document = self.document
        def task():
            try:
                return document.export(Path(path), lambda msg: self.events.put(('status', msg)), self.confirm_expand)
            except ExportCancelled as cancelled:
                return cancelled
        self.work(task, self.exported)

    def confirm_expand(self, growth):
        """Called from the export thread; asks on the Tk thread and waits for the answer."""
        answer = {'ok': False}
        ready = threading.Event()
        self.questions.put((growth, answer, ready))
        ready.wait()
        return answer['ok']

    def poll_questions(self):
        try:
            while True:
                growth, answer, ready = self.questions.get_nowait()
                try:
                    answer['ok'] = messagebox.askyesno(
                        'Dateivergrößerung nötig',
                        'Diese Änderungen passen komprimiert nicht in den vorhandenen Platz.\n'
                        f'Zum Speichern müsste die DATA-Kopie um {growth} Byte vergrößert werden.\n\n'
                        'Dieser Weg ist im Spiel nicht bestätigt: Die fehlgeschlagene BeAGM4-Kopie '
                        'entstand genau so.\n\n'
                        'Trotzdem speichern? (Bei „Nein“ wird nichts geschrieben. Weniger Änderungen '
                        'auf einmal speichern kann die Vergrößerung vermeiden.)',
                        icon='warning', default='no', parent=self.root)
                finally:
                    ready.set()
        except queue.Empty:
            pass
        self.root.after(150, self.poll_questions)

    def exported(self, result):
        if not self.is_nhl27:
            return super().exported(result)
        if isinstance(result, ExportCancelled):
            self.status.set(str(result))
            messagebox.showinfo('Nicht gespeichert', str(result), parent=self.root)
            return
        path, report = result
        self.status.set(f'Geprüftes Paar exportiert: {path.parent}')
        messagebox.showinfo('Änderungen exportiert', f'{path.parent}\n\n'
                            'DATA und INDEX gemeinsam in denselben Franchise-Slot einsetzen.\n'
                            'Das unveränderte Originalpaar liegt im Unterordner original/.\n'
                            f"Alle {len(report['decoded_byte_differences_per_stream'])} Streams wurden geprüft; "
                            'im Spiel anschließend kontrollieren.', parent=self.root)

    def close(self):
        if self.active_section=='teams' and not self.team_page.stage():return
        if self.is_nhl27 and self.portrait_baseline is not None:
            dirty = (self.portrait_id.get(), self.portrait_enabled.get()) != self.portrait_baseline
            dirty = dirty or (self.birthday_baseline is not None and self.birthday.get() != self.birthday_baseline)
            if dirty and not self.stage():
                return
        self.save_layout()
        return super().close()


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path)
    parser.add_argument('--language', choices=sorted(i18n.LANGUAGES))
    args = parser.parse_args()
    i18n.setup(args.language)
    root = tk.Tk()
    app = EditorApp(root)
    if args.source:
        root.after(100, lambda: app.load_source(args.source))
    root.mainloop()


if __name__ == '__main__':
    main()
