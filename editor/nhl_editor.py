"""Existing NHL25 editor plus NHL27 player/portrait view."""
from pathlib import Path
import json
import re
import random
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / 'tools/portrait-python'))
from PIL import Image, ImageTk
from nhl25_editor import EditorApp as ExistingEditor
from nhl25_editor_core import EditorDocument
from nhl27_profile import NHL27Document, PORTRAIT_FIELDS, portrait_info
from nhl27_fields import FORM_FIELDS as NHL27_FORM_FIELDS, FIELD_MAP as NHL27_FIELD_MAP, BIRTH_DAY_OFFSET, BIRTH_MONTH_OFFSET, POSITION_GROUP, TEAM_JERSEY_OFFSET
from nhl27_forms import NHL27Forms
from nhl27_filters import PlayerFilters
from nhl27_theme import apply_theme, fit_text, MUTED, use as use_look, FRANCHISE, BE_A_PRO
from nhl27_generator import generate as generate_ratings
from nhl27_rosters import transfer_targets
from nhl27_team_ui import TeamPage
from nhl27_transfer_ui import TransferPage
from nhl27_league_ui import LeaguePage
from nhl27_personnel_ui import CoachEditor
from nhl27_stats_ui import PlayerStatsTabs
from nhl27_head_ui import HeadTab
from nhl27_xfactor_ui import XFactorTab
from nhl27_pro_ui import ProPage
from nhl27_changes_ui import ChangesPage
from nhl27_cells import no_wheel
import nhl27_career as career_mod
import nhl27_changes
import nhl27_gamefiles
import nhl27_install
import nhl27_pending
import nhl27_placeholder as placeholder
import nhl27_records as records_mod
import nhl27_staff
import nhl27_strategy
import nhl27_i18n as i18n
from nhl27_update import UpdateCheck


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
        self.apply_job = None       # after() job that takes the form over, see schedule_apply
        self.hold_filter = False    # several list filters are being set at once
        self.listed = None          # state the player list was built with
        self.change_entries = []    # rows of the page "Geändert" (nhl27_changes.Entry)
        self.saved_pending = {}     # changes as of the last export or backup file
        # Pictures come from the game folder; PNG files exported before only fill in when it is not known.
        self.images = nhl27_gamefiles.images()
        self.portrait_folder = HERE.parent / 'portraits/png'
        # A folder saved on another computer (project moved) falls back to the project's own portraits.
        chosen = self.setting_folder('portrait_folder')
        if chosen:
            self.portrait_folder = chosen
        self.images.use_folder('portrait', self.portrait_folder)
        super().__init__(root)
        style = ttk.Style(root)
        style.configure('Compact.TButton', padding=(8, 3), font=('Bahnschrift', 10))
        style.configure('Editor.TNotebook', tabmargins=(0, 0, 0, 0))
        style.configure('Editor.TNotebook.Tab', padding=(11, 10), font=('Bahnschrift', 10), anchor='center')
        style.map('Editor.TNotebook.Tab',
                  expand=[('selected', (0, 0, 0, 0)), ('!selected', (0, 0, 0, 0))],
                  padding=[('selected', (11, 10)), ('!selected', (11, 10))],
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
        self.head_tab = HeadTab(self, self.tabs)       # 24.12.2026: 3D head, eyes, hair, beard
        self.xfactor_tab = XFactorTab(self, self.tabs)
        self.pro_page = ProPage(self, self.tabs)       # 30.12.2026: the own player of a Be a Pro career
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
        right = self.tabs.master
        portrait_area = ttk.Frame(right, padding=(10, 6))
        portrait_area.pack(fill='x', before=self.tabs, pady=(0, 8))
        image_area = ttk.Frame(portrait_area, width=256, height=170)
        image_area.grid(row=0, column=0, sticky='nw', padx=(0, 16))
        image_area.pack_propagate(False)
        self.preview_label = ttk.Label(image_area, anchor='center', cursor='hand2')
        self.preview_label.bind('<Button-1>', lambda _event: self.preview_clicked())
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
        self.asset_status = tk.StringVar(value='Bild im Spiel: —')
        ttk.Label(panel, textvariable=self.asset_status).grid(row=2, column=1, columnspan=2, sticky='w')
        self.preview_status = tk.StringVar()
        caption_area = ttk.Frame(panel, width=225, height=45)
        caption_area.grid(row=3, column=1, columnspan=2, sticky='nw')
        caption_area.pack_propagate(False)
        ttk.Label(caption_area, textvariable=self.preview_status, wraplength=220, anchor='nw').pack(fill='both', expand=True, pady=4)
        # User 26.12.2026: next to "Datei öffnen …", so that it is there on every page.
        self.folder_button = ttk.Button(self.open_button.master, text='eboot.bin auswählen …', command=lambda: self.head_tab.choose_folder())
        self.folder_button.pack(side='left', padx=(6, 0), after=self.open_button)
        self.show_silhouette('Spieler auswählen')
        self.head_tab.watchers.append(self.show_hint)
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
        # 23.12.2026 (user request): every input counts at once, there is no staging button for NHL 27 any more.
        for variable in (*self.variables.values(), self.birthday, self.portrait_id, self.portrait_enabled):
            variable.trace_add('write', self.schedule_apply)
        for key, widget in {**self.forms.inputs, 'birthday': self.forms.birthday, 'portrait': self.portrait_entry}.items():
            for event in ('<FocusOut>', '<Return>', '<KP_Enter>'):
                widget.bind(event, lambda _event, key=key: self.tidy_input(key), add='+')
        no_wheel(self.forms.inputs['contract_type'])
        self.form_note = tk.StringVar(value=self.FORM_HINT)
        self.form_note_label = ttk.Label(self.reset_button.master, textvariable=self.form_note, foreground=MUTED,
                                         wraplength=560, justify='left')
        fit_text(self.form_note_label, 560)
        self.player_filters=PlayerFilters(self)
        self.player_body=self.players.master.master.master
        # Small windows shrink the forms and tables, never the lines below them (note on open inputs, status).
        self.progress.master.pack_configure(side='bottom',before=self.player_body)
        self.reset_button.master.pack_configure(side='bottom',before=self.tabs)
        self.active_section='players';self.section=tk.StringVar(value='players')
        # Section switch lives in the toolbar row: Spieler · Teams · Personal · Liga · Geändert · Speichern,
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
        for key,title in reversed([('pro','Pro'),('players','Spieler'),('teams','Teams'),('staff','Personal'),('transfers','Transfers'),('league','Liga'),('changes','Geändert')]):
            button=ttk.Radiobutton(toolbar,text=title,value=key,variable=self.section,command=self.change_section,
                                   style='Section.TRadiobutton',width=14 if key=='changes' else 9)
            button.pack(side='right',padx=(0,6));self.section_buttons[key]=button
        self.section_buttons['pro'].pack_forget()       # only for Be a Pro, see loaded
        # The path gets what the buttons leave; packed first, it pushed "Spieler" out of a narrow window.
        self.source_label.pack_forget();self.source_label.pack(side='left',fill='x',expand=True,padx=15)
        fit_text(self.source_label,720)
        # 29.11.2026: free space right after opening; changes can be kept in a file.
        space_bar=ttk.Frame(root,padding=(18,0,18,6))
        space_bar.pack(fill='x',after=toolbar)
        self.space_text=tk.StringVar(value='Freier Platz: —')
        self.load_pending_button=ttk.Button(space_bar,text='Änderungen laden …',style='Compact.TButton',command=self.load_pending)
        self.load_pending_button.pack(side='right')
        self.save_pending_button=ttk.Button(space_bar,text='Änderungen sichern …',style='Compact.TButton',command=self.save_pending)
        self.save_pending_button.pack(side='right',padx=6)
        # 08.12.2026: display language for the public version (German stays the internal language).
        other='de' if i18n.current()=='en' else 'en'
        self.language_button=ttk.Button(space_bar,text=i18n.LANGUAGES[other],style='Compact.TButton',
                                        command=lambda:self.switch_language(other))
        self.language_button.pack(side='right',padx=(0,6))
        self.updates=UpdateCheck(self,space_bar)
        self.space_label=ttk.Label(space_bar,textvariable=self.space_text,font=('Bahnschrift',10,'bold'))
        self.space_label.pack(side='left')
        self.team_page=TeamPage(self,root)
        self.staff_page=CoachEditor(self,root)
        self.transfer_page=TransferPage(self,root)
        root.minsize(1200,780)      # six sections next to the path of the file
        self.league_page=LeaguePage(self,root)
        self.changes_page=ChangesPage(self,root)
        self.restore_layout()
        self.set_busy(False)
        for key in ('player_type','position'):
            self.variables[key].trace_add('write',lambda *_:self.forms.update_relevance() if not self.updating_ratings else None)
        self.status.set('NHL 27: DATA mit zugehöriger INDEX oder vollständiges Save-ZIP öffnen.')
        # Show the NHL 27 layout right away, not only after a save is loaded.
        self.apply_layout(True)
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
                button.configure(state='normal' if self.is_nhl27 and self.current is not None and not busy
                                 and not self.document.own_player(self.current) else 'disabled')
        if hasattr(self,'save_pending_button'):
            state='normal' if self.is_nhl27 and self.document and not busy else 'disabled'
            for button in (self.save_pending_button,self.load_pending_button):button.configure(state=state)
        if hasattr(self,'player_filters'):self.player_filters.set_busy(busy)
        if hasattr(self,'head_tab'):self.head_tab.set_busy(busy)
        if hasattr(self,'xfactor_tab'):self.xfactor_tab.set_busy(busy)
        if hasattr(self,'section_buttons'):
            self.pro_page.set_busy(busy)
            self.section_buttons['pro'].configure(state='normal' if self.pro_page.available() and not busy else 'disabled')
        if hasattr(self,'team_page'):
            self.team_page.set_busy(busy)
            self.section_buttons['players'].configure(state='disabled' if busy else 'normal')
            self.section_buttons['teams'].configure(state='normal' if self.team_page.available() and not busy else 'disabled')
        if hasattr(self,'staff_page'):
            self.staff_page.set_busy(busy)
            self.section_buttons['staff'].configure(state='normal' if self.staff_page.available() and not busy else 'disabled')
        if hasattr(self,'transfer_page'):
            self.transfer_page.set_busy(busy)
            self.section_buttons['transfers'].configure(state='normal' if self.transfer_page.available() and not busy else 'disabled')
        if hasattr(self,'league_page'):
            self.league_page.set_busy(busy)
            self.section_buttons['league'].configure(state='normal' if self.league_page.available() and not busy else 'disabled')
        if hasattr(self,'changes_page'):
            self.changes_page.set_busy(busy)
            self.section_buttons['changes'].configure(state='normal' if self.changes_page.available() and not busy else 'disabled')

    def show_section(self,name):
        """Put the page of one section into the window."""
        frames={'players':self.player_body,'pro':self.player_body,'teams':self.team_page.frame,'staff':self.staff_page.frame,
                'transfers':self.transfer_page.frame,'league':self.league_page.frame,'changes':self.changes_page.frame}
        for frame in frames.values():frame.pack_forget()
        if name in ('players','pro'):self.pro_page.place(name=='pro')
        frames[name].pack(fill='both',expand=True,padx=18 if name in ('players','pro') else 0,after=self.progress.master)
        self.active_section=name;self.section.set(name)

    def change_section(self):
        desired=self.section.get()
        page={'pro':self.pro_page,'teams':self.team_page,'staff':self.staff_page,'transfers':self.transfer_page,'league':self.league_page,'changes':self.changes_page}.get(desired)
        if self.busy or page is not None and not page.available() or not self.stage():
            self.section.set(self.active_section);return False
        self.show_section(desired)
        own=self.pro_page.own if self.pro_page.available() else None
        if desired=='pro':
            if self.current!=own:self.pro_page.other=self.current
            self.current=own;self.populate()
        elif desired=='teams':
            self.team_page.refresh_list();self.team_page.populate()
        elif desired=='staff':self.staff_page.refresh()
        elif desired=='transfers':self.transfer_page.refresh()
        elif desired=='changes':self.changes_page.refresh()
        elif desired=='league':self.league_page.reload_values()     # names, teams or injuries may have changed
        elif desired=='players':
            # The other sections may have changed this player or the names and teams in the list.
            if own is not None and self.current==own:self.current=self.pro_page.other       # the own player has a page of its own
            self.filter_players()
            if self.current is not None:self.populate()
            elif own is not None and self.players.get_children():
                self.players.selection_set(self.players.get_children()[0]);self.select_player()
        return True

    def select_player(self,_=None):
        # Tk reports a selection later, also when the page "Pro" has taken the list away: that must not change the open player.
        if not self.pro_page.placed:super().select_player(_)

    def show_player(self,offset):
        if self.pro_page.available() and offset==self.pro_page.own:
            self.section.set('pro');self.change_section()
            return
        self.hold_filter=True
        try:
            self.section.set('players')
            if not self.change_section():return
            for variable in self.player_filters.variables.values():variable.set('Alle')
            self.search.set('')
        finally:self.hold_filter=False
        self.filter_players()
        if self.players.exists(str(offset)):
            self.players.selection_set(str(offset));self.players.see(str(offset));self.select_player()

    def offer_transfer(self,offset):
        """A player of the page "Teams" goes to another club: he waits in the offer of his own one."""
        self.section.set('transfers')
        if self.change_section():self.transfer_page.offer(offset)

    def show_change(self,entry):
        """Open the page and the tab on which a changed value stands (page "Geändert")."""
        def select_tab(notebook,place=entry.place):
            for tab in notebook.tabs():
                if notebook.tab(tab,'text')==place:notebook.select(tab)
        kind,doc=entry.group[0],self.document
        if kind=='player':
            self.show_player(entry.group[1])
            select_tab(self.tabs,'Info' if self.active_section=='pro' and entry.place=='Attribute' else entry.place)
            if self.active_section=='pro':self.pro_page.show_entry(entry)
            return
        if entry.place=='Transfers':
            self.section.set('transfers')
            if self.change_section():self.transfer_page.show_pick(entry.keys[0][0])
            return
        self.section.set('league' if kind in ('league','draft') else 'staff' if kind=='free' else 'teams')
        if not self.change_section():return
        if kind=='free':
            self.staff_page.show_person(entry.group[1])
            return
        if kind in ('league','draft'):
            select_tab(self.league_page.tabs)
            if entry.place=='Rekorde':
                self.root.update_idletasks()        # the list is only drawn when it can be seen
                self.league_page.records_page.show_entry(records_mod.parse_key(entry.keys[0][0]))
            return
        if kind=='scout':team=next((r.id for r in doc.team_records.values() if r.custom and r.league==0),None)
        else:team=entry.group[1] if kind=='team' else doc.staff.coaches[entry.group[1]].team
        self.team_page.show_team(team);select_tab(self.team_page.sections)
        if kind in ('coach','scout'):self.team_page.staff_pages[kind].show_person(entry.group[1])

    def unsaved(self):
        """Changes that are neither exported nor kept in a file."""
        return bool(self.document and self.document.pending and self.document.pending!=self.saved_pending)

    def open_file(self):
        if self.busy or (self.document and not self.stage()):
            return
        if self.unsaved() and not messagebox.askyesno(
                'Andere Datei öffnen', 'Nicht gespeicherte Änderungen verwerfen?', parent=self.root):
            return
        start = self.setting_folder('last_open_folder') or HERE.parent
        path = filedialog.askopenfilename(title='NHL 27 DATA oder Save-ZIP öffnen', initialdir=str(start),
                                         filetypes=[('DATA und ZIP', 'DATA *.zip'), ('Alle Dateien', '*')])
        if path:
            self.remember_setting('last_open_folder', Path(path).parent)
            self.load_source(path)

    def switch_language(self, language):
        """Store the language and restart the editor (asks first when something is not saved yet)."""
        try:
            i18n.save_language(language, self.SETTINGS_FILE)
        except OSError as error:
            messagebox.showerror('Editor', str(error), parent=self.root)
            return
        restart = 'Neu starten?' if language == 'de' else 'Restart now?'
        note = ('Die Sprache gilt ab dem nächsten Start.' if language == 'de'
                else 'The language applies from the next start.')
        if self.busy or self.unsaved():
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
        return {'players': self.player_body, 'teams': self.team_page.panes, 'staff': self.staff_page.panes}

    def list_width(self):
        """Width of the list of players: as stored, at the first start so that most of the window is for the card.
        Up to 1.3.1 the list began with two thirds of the window, which was stored on closing; that is not kept."""
        layout = self.read_settings().get('layout')
        sashes = layout.get('sashes') if isinstance(layout, dict) else None
        stored = sashes.get('players') if isinstance(sashes, dict) else None
        width = self.root.winfo_width()
        return stored if isinstance(stored, int) and 0 < stored <= width*60//100 else width*38//100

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
                # The coaches begin with the divider of the players.
                shown = self.player_body.sashpos(0) if key == 'staff' and len(self.player_body.panes()) > 1 else 0

                def place():
                    position = self.list_width() if key == 'players' else sashes.get(key) or key == 'staff' and (shown or self.list_width())
                    if isinstance(position, int) and position > 0 and len(panes.panes()) > 1:
                        panes.sashpos(0, position)
                # After the window got its final size; a position beyond the width is clamped by Tk.
                self.root.after(120, place)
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
                    # The page "Pro" has no list; it knows how wide the list was.
                    sashes[key] = int(self.pro_page.sash or sashes[key] if key == 'players' and self.pro_page.placed else panes.sashpos(0))
                except (tk.TclError, KeyError):
                    pass
        layout = {'zoomed': self.root.state() == 'zoomed', 'sashes': sashes,
                  'geometry': self._normal_geometry or old.get('geometry') or self.root.geometry()}
        data['layout'] = layout
        try:
            self.SETTINGS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass  # Convenience only.

    def remember_setting(self, key, folder):
        self.store_setting(key, str(folder))

    def store_setting(self, key, value):
        data = self.read_settings()
        data[key] = value
        try:
            self.SETTINGS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass  # Convenience only; never block loading or exporting.

    def load_source(self, path, version='NHL 27', note=''):
        self.status.set('Spielstand wird dekodiert …')
        cls = NHL27Document if version == 'NHL 27' else EditorDocument

        def done(document):
            self.loaded(document)
            if note:
                self.status.set(note)
        self.work(lambda: cls(Path(path)), done)

    def loaded(self, document):
        self.cancel_apply()
        self.updating_ratings=True
        self.current=self.pro_page.other=None
        self.listed=None
        self.saved_pending={}
        self.team_page.close();self.staff_page.discard()
        if self.active_section!='players':self.show_section('players')
        be_a_pro=getattr(document,'be_a_pro',False)
        use_look(self.root,BE_A_PRO if be_a_pro else FRANCHISE)     # brown or blue like the menus of the game (user, 30.12.2026)
        self.career_mode=be_a_pro
        self.apply_layout(isinstance(document, NHL27Document))
        for var in self.variables.values():
            var.set('')
        self.form_baseline = {key: var.get() for key, var in self.variables.items()}
        self.stats_tabs.load(document if isinstance(document, NHL27Document) else None)
        super().loaded(document)
        self.head_tab.show(None)
        self.xfactor_tab.show(None)
        self.root.title('NHL Savegame Editor')
        if self.is_nhl27:
            self.status.set(f'{len(document.players):,}'.replace(',', '.')+' Spieler geladen · '+('Be a Pro' if be_a_pro else 'NHL 27'))
        self.show_free_space()
        self.updating_ratings=False
        # Be a Pro has no staff or league to edit, a franchise no own player: only the sections with content are shown.
        for button in self.section_buttons.values():button.pack_forget()
        for key in ('changes',*(('transfers',) if be_a_pro else ('league','transfers','staff')),'teams','players',*(('pro',) if self.pro_page.available() else ())):
            self.section_buttons[key].pack(side='right',padx=(0,6),before=self.source_label)
        self.team_page.load();self.transfer_page.load();self.league_page.load();self.changes_page.load();self.set_busy(False)
        if self.is_nhl27:self.head_tab.read_if_needed()
        if be_a_pro and document.career:self.show_player(document.career.player)      # the own player first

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
            messagebox.showinfo('Keine Änderungen', 'Es ist nichts geändert.', parent=self.root)
            return
        from datetime import datetime
        start = self.setting_folder('last_pending_folder') or HERE.parent / 'saves'
        path = filedialog.asksaveasfilename(
            title='Änderungen sichern', initialdir=str(start), parent=self.root, defaultextension='.json',
            initialfile=f'Aenderungen-{self.document.slot_name}-{datetime.now():%Y%m%d-%H%M%S}.json',
            filetypes=[('Gesicherte Änderungen', '*.json')])
        if not path:
            return
        try:
            content = nhl27_pending.write(self.document, path)
        except (OSError, ValueError) as error:
            messagebox.showerror('Nicht gesichert', str(error), parent=self.root)
            return
        self.saved_pending = dict(self.document.pending)
        self.remember_setting('last_pending_folder', Path(path).parent)
        self.status.set(f"{len(content['units'])} Einträge gesichert: {path}. Der Spielstand wurde nicht verändert.")

    def load_pending(self):
        if self.busy or not self.is_nhl27 or not self.document or not self.stage():
            return
        start = self.setting_folder('last_pending_folder') or HERE.parent / 'saves'
        path = filedialog.askopenfilename(title='Änderungen laden', initialdir=str(start), parent=self.root,
                                         filetypes=[('Gesicherte Änderungen', '*.json')])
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
            messagebox.showinfo('Änderungen laden', text, parent=self.root)
            return
        text = f'Gefunden: {nhl27_pending.summary(plan)}.'
        if plan.slot != doc.slot_name:
            text += f'\nDie Datei stammt aus Slot {plan.slot}, geladen ist {doc.slot_name}.'
        if doc.pending:
            text += '\nBisherige Änderungen werden dabei ersetzt.'
        with_conflicts = False
        if plan.conflicts:
            text += ('\n\nBei diesen Einträgen steht im geladenen Save inzwischen ein anderer Wert als beim Sichern:\n'
                     + listing([f'{unit.name}: {len(unit.conflicts)} Werte' for unit in plan.conflicts])
                     + '\n\nJa = auch diese übernehmen\nNein = diese auslassen\nAbbrechen = nichts ändern')
            with_conflicts = messagebox.askyesnocancel('Änderungen laden', text, icon='warning', default='no',
                                                       parent=self.root)
            if with_conflicts is None:
                return
        elif not messagebox.askyesno('Änderungen laden', text + '\n\nÜbernehmen?', parent=self.root):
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
        if not notes:
            self.saved_pending = dict(doc.pending)      # everything there is also stands in the file
        self.status.set(f'{len(done)} Einträge übernommen, {len(notes)} nicht übernehmbar. Mit „Speichern …“ exportieren.')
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
        if self.is_nhl27:
            self.stage_button.pack_forget()
            self.form_note_label.pack(side='left', fill='x', expand=True, padx=(12, 8))
        else:
            self.form_note_label.pack_forget()
            self.stage_button.pack(side='left', before=self.reset_button)
        self.version.set('NHL 27' if self.is_nhl27 else 'NHL 25')
        for tab in self.tabs.tabs():
            self.tabs.forget(tab)
        if self.is_nhl27:
            self.layout_tabs(False)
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

    career_mode = False         # a Be a Pro career is open

    def layout_tabs(self, pro):
        """Tabs of the player page; pro: the own player of a Be a Pro career (order and contents: user 01.01.2027)."""
        chosen = self.tabs.select()
        for tab in self.tabs.tabs():
            self.tabs.forget(tab)
        # Names and order: user 24.12.2026.
        # The review list stays alive off-screen; refresh_review keeps filling it.
        info, contract, attributes = (tab for tab, _ in self.legacy_tabs[:3])
        stats = {title: tab for tab, title in self.stats_tabs.frames()}
        head, special = (self.head_tab.frame, 'Aussehen'), (self.xfactor_tab.frame, 'X-Factor')
        values, traits, *others = self.pro_page.pages        # activities, likings, purchases
        skills = (values, traits) if self.pro_page.has_points() else ((attributes, 'Attribute'),)
        first = ((info, 'Info'), head, *((*skills, special, *others) if pro else ((attributes, 'Attribute'), special)))
        last = ('Statistik', 'Karriere', *(() if self.career_mode else ('Moral',)), 'Verletzung')      # morale does nothing in Be a Pro (user)
        for tab, title in (*first, (contract, 'Vertrag'), *((stats[title], title) for title in last)):
            self.tabs.add(tab, text=title)
        self.tabs.select(chosen if not pro and chosen in self.tabs.tabs() else self.tabs.tabs()[0])

    def filter_players(self, *_):
        if not self.is_nhl27:
            super().filter_players()
            self.apply_sort()
            return
        if not self.document or self.busy or self.hold_filter:
            return
        self.apply_form()
        # Rebuilding takes most of a second: skipped while neither the filters nor the changes differ from last time.
        state = (self.document, self.search.get(), str(self.portrait_folder), dict(self.document.pending),
                 {key: variable.get() for key, variable in self.player_filters.variables.items()})
        if state == self.listed:
            return
        self.listed = state
        query = self.search.get().casefold().split()
        edited = {record for record, _ in self.document.pending}
        metadata={offset:self.player_filters.metadata(self.document,offset) for offset in self.document.players}
        self.player_filters.update_options(metadata.values())
        self.players.delete(*self.players.get_children())
        listed = [player for player in self.document.players.values() if not self.document.own_player(player.offset)]    # that one has the page "Pro"
        for original in sorted(listed, key=lambda p: (p.last_name.casefold(), p.first_name.casefold(), p.offset)):
            p = self.document.player(original.offset)
            birthplace = self.document.pending.get((p.offset, 'birthplace'), original.city)
            haystack = f'{p.full_name} {p.portrait_id} {birthplace}'.casefold()
            if all(word in haystack for word in query) and self.player_filters.matches(metadata[p.offset]):
                values = self.document.values(p.offset)
                self.players.insert('', 'end', iid=str(p.offset), values=self.player_row(p.offset,values,edited))
        self.counter.set(f'{len(self.players.get_children())} / {len(listed)} Spieler')
        if not self.players.get_children() and any(variable.get()!='Alle' for variable in self.player_filters.variables.values()):
            self.status.set('Keine Spieler für diese Filter gefunden.')
        elif self.status.get().startswith('Keine Spieler für diese Filter'):
            self.status.set('Spielerliste aktualisiert.')
        self.apply_sort()
        if self.current is not None and self.players.exists(str(self.current)):
            self.players.selection_set(str(self.current))

    def sort_players(self, column):
        if self.busy or not self.document or not self.is_nhl27 and not self.stage():
            return
        if self.is_nhl27:
            self.apply_form()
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

    def refresh_row(self, offset, values=None):
        """Redraw one player of the list; filters and order follow with the next rebuild of the list."""
        if self.players.exists(str(offset)):
            self.players.item(str(offset), values=self.player_row(offset, values))

    def player_changed(self, offset, message):
        """A value of this player was changed outside the form (statistics, morale, injury, roster move)."""
        self.refresh_row(offset)
        self.refresh_review()
        self.status.set(message)

    def player_row(self,offset,values=None,edited=None):
        """edited: records with changes, if the caller already has them (long lists)."""
        doc=self.document
        p=doc.player(offset);values=values if values is not None else doc.values(offset)
        team,pro=doc.team_ids(offset)
        nation=NHL27_FIELD_MAP['nationality'].choices.get(values['nationality'],f"Unbekannt [{values['nationality']}]")
        position=NHL27_FIELD_MAP['position'].choices.get(values['position'],f"Unbekannt [{values['position']}]")
        marker=' *' if (offset in edited if edited is not None else any(record==offset for record,_ in doc.pending)) else ''
        found=self.images.has('portrait',p.portrait_id)
        return (p.full_name+marker,nation,values['active_overall'],self.player_age(values,doc.game_date),position,doc.team_name(team),doc.team_name(pro),
                '—' if values['draft_year']==2155 else values['draft_year'],
                '—' if values['draft_year']==2155 or not values['draft_pick'] else values['draft_pick'],p.portrait_id,
                'Ja' if p.portrait_flag else 'Nein','Ja' if found else 'Fehlt' if self.images.game else '—')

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
        self.show_form_note([])
        self.show_player_count()

    def repopulate(self):
        """Draw the open player again; inputs that could not be taken over stay in their fields."""
        kept = [(self.variables[key], self.variables[key].get()) for key in self.form_changes() if key in self.variables]
        if self.birthday.get() != self.birthday_baseline:
            kept.append((self.birthday, self.birthday.get()))
        if self.portrait_id.get() != self.portrait_baseline[0]:
            kept.append((self.portrait_id, self.portrait_id.get()))
        self.populate()
        self.updating_ratings = True
        try:
            for variable, text in kept:
                variable.set(text)
        finally:
            self.updating_ratings = False

    def shown_text(self, field, value):
        """Form text of a field value (the choices of a list field have to be in combo_values already)."""
        if field.choices is not None:
            return next(label for label, raw in self.combo_values[field.key].items() if raw == value)
        if field.kind == 'salary':
            return f'{value:,}'.replace(',', '.')
        if field.key == 'draft_year' and value == 2155:
            return 'Keine Angabe'
        return str(value)

    @staticmethod
    def birthday_text(values):
        return f"{values['birth_day']:02d}.{values['birth_month']:02d}.{values['birth_year']}"

    def populate_nhl27(self):
        player = self.document.player(self.current)
        values = self.document.values(self.current)
        self.player_title.configure(text=player.full_name)
        self.refresh_player_details(values)
        self.show_club()
        team_number=self.document.roster_number(self.current)
        self.forms.team_jersey.set(str(team_number) if team_number else '–')
        self.forms.layout_info(self.pro_page.placed)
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
            if field.key == 'potential':
                self.inputs['potential'].configure(height=10)
            self.variables[field.key].set(self.shown_text(field, value))
        self.birthday.set(self.birthday_text(values))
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
        self.overall_origin.set('Geändert' if (self.current,'active_overall') in self.document.pending else 'Gespeichert')
        self.stats_tabs.show(self.current)
        self.head_tab.show(self.current)
        self.xfactor_tab.show(self.current)
        self.set_busy(False)
        self.forms.update_relevance()
        if self.pro_page.placed:self.pro_page.refresh()

    def clear_preview(self, text):
        self.preview_info = None
        self.show_silhouette('Spieler auswählen' if self.is_nhl27 else 'Keine Vorschau')
        self.portrait_id.set('—')
        self.portrait_enabled.set(False)
        self.portrait_flag.set('Bild aktiviert: —')
        self.asset_status.set('Bild im Spiel: —')
        self.preview_status.set(text)
        self.portrait_baseline = None

    def update_portrait(self, player):
        info = portrait_info(player, self.images)
        self.preview_info = info
        self.portrait_flag.set('Bild aktiviert: ' + ('Ja' if info['enabled'] else 'Nein'))
        unknown = not info['found'] and self.images.game is None
        self.asset_status.set('Bild im Spiel: ' + ('Vorhanden' if info['found'] else '—' if unknown else 'Fehlt'))
        self.preview_status.set('Noch kein Spiel ausgewählt' if unknown else info['status'])
        image = None if info['preview'] is None else self.images.open('portrait', info['preview'])
        if image is not None:
            image.thumbnail((256, 170), Image.Resampling.LANCZOS)
            self.preview_image = ImageTk.PhotoImage(image, master=self.root)
            self.preview_label.configure(image=self.preview_image, text='')
            self.preview_missing, self.preview_hint = None, False
            return
        self.show_silhouette('Kein Bild zu dieser ID')
        if info['found']:
            self.preview_status.set('Bild vorhanden, konnte aber nicht gelesen werden.')

    def show_silhouette(self, text):
        """No portrait to show: a silhouette, below it the way to the pictures of the game or else this text."""
        hint = self.head_tab.picture_hint('player') if self.is_nhl27 or self.document is None else None
        self.preview_missing, self.preview_hint = text, hint is not None
        self.preview_image = placeholder.show(self.preview_label, 'player', 108, *(hint or (text, MUTED)), 240)

    def show_hint(self, _pictures=None):
        """The state of the pictures changed: only a place without a picture says something about it."""
        if self.preview_missing is not None:
            self.show_silhouette(self.preview_missing)

    def preview_clicked(self):
        if self.preview_hint:
            self.head_tab.choose_folder()
        else:
            self.choose_portrait()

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
        primary=self.combo_values.get('position',{}).get(self.variables['position'].get())
        if primary in POSITION_GROUP and primary!=values['position']:
            values['position_group']=POSITION_GROUP[primary]
        score,code = self.document.overall_for(self.current,values)
        if score is None:
            self.overall_origin.set('Keine Formel für Typ' if code is None else 'Attribute prüfen')
            return
        self.variables['active_overall'].set(str(score))
        self.overall_origin.set(f'NHL27-Formel · {code}' if code else 'Gespeichert')

    def show_club(self):
        """The club of the open player; the list holds the clubs he can be traded to."""
        doc, offset = self.document, self.current
        clubs = transfer_targets(doc, offset)
        if (offset, 'roster_team') in doc.pending:
            clubs.insert(0, doc.original(offset, 'roster_team'))         # back again
        self.forms.clubs = clubs
        self.forms.team_choice.configure(values=[doc.team_name(team) for team in clubs], state='readonly' if clubs else 'disabled')
        self.forms.team.set(doc.team_membership(offset))

    def club_chosen(self, _=None):
        """Another club on the page "Info": a transfer, or the way back."""
        doc, offset, place = self.document, self.current, self.forms.team_choice.current()
        if self.busy or not self.is_nhl27 or offset is None or place < 0:
            return
        errors, team = self.apply_form(), self.forms.clubs[place]
        try:
            doc.stage_roster_move(offset, team)
        except ValueError as error:
            messagebox.showerror('Transfer', str(error), parent=self.root)
        self.repopulate()
        self.show_form_note(errors)
        moved = (offset, 'roster_team') in doc.pending
        self.player_changed(offset, f'Transfer: {doc.player(offset).full_name} → {doc.team_name(team)}.' if moved else
                            'Transfer zurückgesetzt.')

    def position_changed(self, _=None):
        """Another position brings other player types and potential names: take it over and fill the lists again."""
        if not self.updating_ratings and self.is_nhl27 and self.current is not None:
            errors = self.apply_form()
            self.repopulate()
            self.show_form_note(errors)

    def choose_portrait(self):
        """All portraits as pictures: tab "Aussehen", first tile."""
        if self.busy or not self.is_nhl27 or self.current is None:
            return
        self.tabs.select(self.head_tab.frame)
        self.head_tab.select('portrait_id')

    def assign_portrait(self, number):
        """A picture was clicked. Number and tick are inputs of the form, so it counts the same way as typing."""
        self.portrait_id.set(str(number))
        self.portrait_enabled.set(number != 0)
        self.apply_form()
        self.status.set(f'Porträt {number} zugewiesen. Mit „Speichern …“ exportieren.')

    def use_portrait_folder(self, folder):
        """True if this folder holds exported portraits (<ID>.png); they are shown where the game has no picture."""
        if not any(path.stem.isdigit() for path in Path(folder).glob('*.png')):
            return False
        self.portrait_folder = Path(folder)
        self.remember_setting('portrait_folder', self.portrait_folder)
        self.images.use_folder('portrait', folder)
        self.pictures_changed()
        return True

    def pictures_changed(self):
        """There are other pictures now: draw everything again that shows one."""
        self.head_tab.pictures.known.clear()
        self.xfactor_tab.changed()
        self.listed = None
        self.filter_players()
        if self.is_nhl27 and self.current is not None:
            self.portrait_edited()
        if self.team_page.available() and self.team_page.current is not None and not self.team_page.career:
            self.team_page.show_crest()

    # ------------------------------------------------------------------ inputs count at once (23.12.2026)
    FORM_HINT = 'Eingaben gelten sofort. Einzeln zurücksetzen: oben auf „Geändert“.'
    OWN_HINT = ('Eingaben gelten sofort. Einzeln zurücksetzen: oben auf „Geändert“. Im Spiel bestätigt: Geld, '
                'Erfahrungspunkte, Merkmale, X-Factors, Punkte, Energie, Sympathien und Käufe, alles andere hier bisher nur für die Franchise.')
    PRO_HINT = 'Eingaben gelten sofort. „Im Spiel bestätigt“ gilt bisher nur für die Franchise, nicht für Be a Pro.'
    APPLY_DELAY = 350   # ms after the last keystroke

    def schedule_apply(self, *_):
        """Something in the player form changed: take it over shortly after the last keystroke."""
        if (self.updating_ratings or self.updating_portrait or self.busy or not self.is_nhl27
                or self.current is None or self.portrait_baseline is None):
            return
        self.cancel_apply()
        self.apply_job = self.root.after(self.APPLY_DELAY, self.apply_form)

    def cancel_apply(self):
        if self.apply_job is not None:
            self.root.after_cancel(self.apply_job)
            self.apply_job = None

    def form_changes(self):
        """Inputs of the player form that differ from what was last taken over."""
        if not self.is_nhl27 or not self.document or self.current is None or self.portrait_baseline is None:
            return []
        changed = [key for key, var in self.variables.items() if var.get() != self.form_baseline.get(key)]
        if (self.portrait_id.get(), self.portrait_enabled.get()) != self.portrait_baseline:
            changed.append('portrait')
        if self.birthday_baseline is not None and self.birthday.get() != self.birthday_baseline:
            changed.append('birthday')
        return changed

    def parse_input(self, key):
        """Field values of one input of the player form; ValueError tells why it does not fit."""
        if key == 'portrait':
            return dict(portrait_id=self.parse_portrait_id(self.portrait_id.get()), portrait_flag=int(self.portrait_enabled.get()))
        if key == 'birthday':
            from datetime import date
            parts = self.birthday.get().strip().split('.')
            if len(parts) != 3 or any(not p.isascii() or not p.isdecimal() for p in parts) or len(parts[2]) != 4:
                raise ValueError('Geburtstag im Format TT.MM.JJJJ eingeben.')
            day, month, year = map(int, parts)
            try:
                date(year, month, day)
            except ValueError:
                raise ValueError('Dieses Geburtsdatum gibt es nicht.') from None
            return dict(birth_day=day, birth_month=month, birth_year=year)
        field, text = self.document.field_for(self.current, key), self.variables[key].get()
        if field.choices is not None:
            if text not in self.combo_values[key]:
                raise ValueError(f'{field.label}: bitte einen Eintrag der Liste wählen.')
            return {key: self.combo_values[key][text]}
        if field.kind in ('name', 'place'):
            # The game stores birthplaces in capitals.
            return {key: text.strip().upper() if field.kind == 'place' else text.strip()}
        if key == 'draft_year' and text.strip() == 'Keine Angabe':
            return {key: 2155}
        try:
            return {key: int(text.replace('.', '').replace(' ', '') if field.kind == 'salary' else text)}
        except ValueError:
            raise ValueError(f'{field.label}: ganze Zahl eingeben.') from None

    def stage_values(self, values):
        """Stage field values of the open player; the overall follows the attributes, the type and the position."""
        doc, offset, values = self.document, self.current, dict(values)
        if values.keys() & {*doc.rating_keys(offset), 'position'} and not doc.own_player(offset):      # that one: nhl27_career.settle
            full = {**doc.values(offset), **values}
            if 'position' in values:
                full['position_group'] = POSITION_GROUP.get(values['position'], full['position_group'])
            overall, model = doc.overall_for(offset, full)
            if overall is not None:
                values['active_overall'] = overall
            elif model is not None:
                raise ValueError('Die GES-Berechnung benötigt gültige Attribute von 0 bis 99.')
        doc.stage(offset, values)

    def apply_form(self):
        """Take over every valid input of the open player; returns the reasons for those that are not.
        Text fields, list order and scroll position stay as they are, so that typing is not disturbed."""
        self.cancel_apply()
        if self.busy:
            return []
        changed, parsed, errors, taken = self.form_changes(), {}, [], []
        if not changed:
            self.show_form_note([])
            return []
        for key in changed:
            try:
                parsed[key] = self.parse_input(key)
            except ValueError as error:
                errors.append(str(error))
        if parsed.keys() & {*self.document.rating_keys(self.current), 'position'}:
            parsed.pop('active_overall', None)      # only shown by the calculator, stage_values sets it

        def take(part):
            """Stage some inputs together; returns the reason if they do not fit."""
            try:
                self.stage_values({key: value for values in part.values() for key, value in values.items()})
            except ValueError as error:
                return str(error)
            taken.extend(part)
        problem = take(parsed) if parsed else None
        if problem and len(parsed) > 1:         # something does not fit: the other inputs still count
            errors += filter(None, [take({key: values}) for key, values in parsed.items()])
        elif problem:
            errors.append(problem)
        if taken:
            self.form_taken(taken)
        self.show_form_note(errors)
        return list(dict.fromkeys(errors))

    def form_taken(self, keys):
        """The given inputs are staged: remember their texts and refresh what shows them elsewhere."""
        doc, offset = self.document, self.current
        for key in keys:
            if key == 'portrait':
                self.portrait_baseline = (self.portrait_id.get(), self.portrait_enabled.get())
                self.head_tab.show(offset)
            elif key == 'birthday':
                self.birthday_baseline = self.birthday.get()
            else:
                self.form_baseline[key] = self.variables[key].get()
        values = doc.values(offset)
        self.updating_ratings = True
        try:
            for key in ('active_overall', 'birth_year'):      # follow other inputs
                self.variables[key].set(str(values[key]))
                self.form_baseline[key] = self.variables[key].get()
        finally:
            self.updating_ratings = False
        self.player_title.configure(text=doc.player(offset).full_name)
        self.refresh_player_details(values)
        self.refresh_row(offset, values)
        if self.pro_page.placed:self.pro_page.refresh()
        self.refresh_review()
        self.status.set('Änderung übernommen. „Speichern …“ erstellt DATA und INDEX als Paar.')

    def career_changed(self, message):
        """The experience points of the own player were changed (page "Pro"): the attributes of the form follow."""
        values = self.document.values(self.current)
        self.updating_ratings = True
        try:
            for field in NHL27_FORM_FIELDS:
                if field.group == 'Attribute':
                    self.variables[field.key].set(self.shown_text(field, values[field.key]))
                    self.form_baseline[field.key] = self.variables[field.key].get()
        finally:
            self.updating_ratings = False
        self.refresh_player_details(values)
        self.refresh_review()
        self.status.set(message)

    def tidy_input(self, key):
        """Leaving a field: take it over and show it the way it is stored (3000000 -> 3.000.000)."""
        if self.updating_ratings or self.busy or not self.is_nhl27 or self.current is None or self.portrait_baseline is None:
            return
        self.apply_form()
        if key in self.form_changes():
            return
        values = self.document.values(self.current)
        self.updating_ratings = self.updating_portrait = True
        try:
            if key == 'portrait':
                self.portrait_id.set(str(values['portrait_id']))
                self.portrait_baseline = (self.portrait_id.get(), self.portrait_enabled.get())
            elif key == 'birthday':
                self.birthday.set(self.birthday_text(values))
                self.birthday_baseline = self.birthday.get()
            elif self.document.field_for(self.current, key).choices is None:
                self.variables[key].set(self.shown_text(self.document.field_for(self.current, key), values[key]))
                self.form_baseline[key] = self.variables[key].get()
        finally:
            self.updating_ratings = self.updating_portrait = False

    def show_form_note(self, errors):
        """Line below the tabs: which inputs are not taken over yet and why."""
        errors = list(dict.fromkeys(errors))
        if errors:
            text = 'Noch nicht übernommen: ' + '\n'.join(errors)
        elif self.wrong_type():
            text = f'Zur neuen Position bitte noch einen passenden Spielertyp wählen ({"Info" if self.pro_page.placed else "Attribute"}).'
        elif self.is_nhl27 and self.document is not None and self.document.own_player(self.current):
            text = self.OWN_HINT
        elif self.is_nhl27 and self.document is not None and self.document.be_a_pro:
            text = self.PRO_HINT
        else:
            text = self.FORM_HINT
        self.form_note.set(text)
        self.form_note_label.configure(foreground=MUTED if text in (self.FORM_HINT, self.OWN_HINT, self.PRO_HINT) else '#ffb067')

    def wrong_type(self):
        """Forwards and defenders have different player types; the export refuses a leftover one."""
        doc, offset = self.document, self.current
        return (self.is_nhl27 and doc is not None and offset is not None and (offset, 'position') in doc.pending
                and doc.values(offset)['player_type'] not in doc.field_for(offset, 'player_type').choices)

    def stage(self):
        """Take over whatever is still open in the visible section; False (after a message) if something does not fit."""
        section = getattr(self, 'active_section', 'players')
        if section == 'teams':
            return self.team_page.stage()
        if not self.is_nhl27:
            return super().stage()
        page = {'staff': self.staff_page, 'league': self.league_page}.get(section) if section != 'players' else None
        if page is not None and not page.stage_inputs():
            return False
        errors = list(dict.fromkeys(self.apply_form() + self.stats_tabs.apply_inputs() + self.pro_page.apply_inputs(typing=False)))
        if errors:
            messagebox.showerror('Eingabe prüfen', '\n'.join(errors), parent=self.root)
        return not errors

    def after_reset(self):
        """Changes were undone or came back (page "Geändert"): draw everything that shows values again."""
        self.stats_tabs.drop_inputs()
        if self.current is not None:
            self.populate()
        self.team_page.populate()
        if self.active_section == 'staff':
            self.staff_page.refresh()
        elif self.active_section == 'transfers':
            self.transfer_page.refresh()
        self.league_page.reload_values()
        self.refresh_review()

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
            self.preview_image, self.preview_missing, self.preview_hint = None, None, False
            self.preview_label.configure(image='', text='Ungültige Porträt-ID', foreground=MUTED)
            self.asset_status.set('Bild im Spiel: —')
            self.preview_status.set('Eine ganze Zahl von 0 bis 65535 eingeben.')
            return
        p = replace(self.document.player(self.current), portrait_id=pid, portrait_flag=int(self.portrait_enabled.get()))
        self.update_portrait(p)

    def show_player_count(self):
        """Next to "Spieler zurücksetzen": how many changes that button would undo."""
        number = nhl27_changes.count(entry for entry in self.change_entries if entry.group == ('player', self.current))
        self.change_count.set(f'Dieser Spieler: {nhl27_changes.count_text(number)}' if number else '')

    def refresh_review(self):
        if not self.is_nhl27:
            return super().refresh_review()
        self.review.delete(*self.review.get_children())
        changes = self.document.changes() if self.document else []
        for c in changes:
            if c.get('kind') in ('team','stat','draft','league','record','career'):
                self.review.insert('','end',values=(c['player'],c['label'],str(c['before']),str(c['after'])))
                continue
            if c.get('kind') in nhl27_staff.FIELDS_OF:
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
        self.change_entries=nhl27_changes.entries(self.document) if self.document else []
        self.show_player_count()
        number=nhl27_changes.count(self.change_entries)
        self.section_buttons['changes'].configure(text=f'Geändert ({number})' if number else 'Geändert')
        if self.changes_page.visible():self.changes_page.refresh()
        else:self.changes_page.set_busy(self.busy)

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
        self.apply_form()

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
        self.apply_form()
        self.status.set((f'Ziel-GES {target} erzeugt · {model} · Skating-Spanne höchstens {gap}. ' if mode=='target'
                        else f'{len(changes)} Attribute angepasst. ')+'Mit „Speichern …“ exportieren.')
        return True

    def step_attributes(self,keys,delta):
        """-/+ buttons (user 18.12.2026): shift the given attributes by delta, clamped to the field range 0–99.
        Empty or invalid entries stay untouched. Several quick clicks are taken over together."""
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
        if changed:self.schedule_apply()
        return changed

    def reset_player(self):
        if not self.is_nhl27:
            return super().reset_player()
        if self.busy or self.current is None:
            return
        self.cancel_apply()
        try:
            self.document._set_pending({key: value for key, value in self.document.pending.items() if key[0] != self.current})
        except ValueError as error:
            messagebox.showerror('Nicht zurückgesetzt', str(error), parent=self.root)
            return
        self.stats_tabs.drop_inputs()
        self.league_page.injury_page.load()
        self.populate()
        self.player_changed(self.current, 'Änderungen für diesen Spieler zurückgesetzt.')

    def export(self):
        if not self.is_nhl27:
            return super().export()
        if self.busy or not self.document or not self.stage():
            return
        if not self.document.pending:
            messagebox.showinfo('Keine Änderungen', 'Es ist nichts geändert.', parent=self.root)
            return
        if self.active_section=='teams':
            self.section.set('players');self.change_section()
        slot = nhl27_install.save_folder(self.document.source)
        into_game = slot is not None and self.ask_install(slot)
        if into_game is None:
            return
        from datetime import datetime
        start, name = self.setting_folder('last_export_folder') or HERE.parent / 'saves' / 'exporte', f'NHL27-Edit-{datetime.now():%Y%m%d-%H%M%S}'
        if into_game:
            start.mkdir(parents=True, exist_ok=True)
            path = start/name
        else:
            path = filedialog.asksaveasfilename(title='Neuen Ausgabeordner benennen', initialdir=str(start), initialfile=name,
                                                filetypes=[('Ausgabeordner', '*')], confirmoverwrite=False)
            if not path:
                return
            self.remember_setting('last_export_folder', Path(path).parent)
        document = self.document
        self.exporting = dict(document.pending)
        self.work(lambda: document.export(Path(path), lambda msg: self.events.put(('status', msg))),
                  lambda result: self.exported(result, slot, into_game))

    def ask_install(self, slot):
        """The only question when saving (user 01.01.2027: four windows in a row were too many). True: into the game, False: only a folder."""
        return messagebox.askyesnocancel(
            'Speichern', f'Gleich ins Spiel übernehmen?\nErsetzt wird: {nhl27_install.game_name(slot)}\n\n'
            'Ja: speichern und ins Spiel. Danach im Spiel neu laden.\nNein: nur in einen Ordner speichern.\n\n'
            'Der bisherige Stand bleibt im Unterordner original/ erhalten.', parent=self.root)

    def exported(self, result, slot=None, into_game=False):
        if not self.is_nhl27:
            return super().exported(result)
        path, report = result
        self.saved_pending = self.exporting
        self.status.set(f'Geprüftes Paar exportiert: {path.parent}')
        if into_game:
            self.install(path.parent, slot)
        elif slot is None:          # from a console or a copy: what to do with the two files
            messagebox.showinfo('Änderungen exportiert', f'{path.parent}\n\n'
                                'DATA und INDEX gemeinsam in denselben Speicherplatz einsetzen.\n'
                                'Das unveränderte Originalpaar liegt im Unterordner original/.\n'
                                f"Alle {len(report['decoded_byte_differences_per_stream'])} Streams wurden geprüft; "
                                'im Spiel anschließend kontrollieren.', parent=self.root)

    def install(self, folder, slot):
        """Opened straight from the PC port: the saved pair goes back into the game."""
        try:
            nhl27_install.install(folder, slot)
        except (OSError, ValueError, KeyError) as error:
            self.status.set(f'Nicht ins Spiel übernommen. Der geprüfte Stand liegt in {folder}')
            messagebox.showerror('Nicht ins Spiel übernommen', str(error), parent=self.root)
            return
        # The save now holds the changes, go on from there.
        self.load_source(slot/'DATA', note=f'Im Spiel: {nhl27_install.game_name(slot)}. Beim Laden den Eintrag ohne „Backup“ wählen.')

    def close(self):
        if self.busy or not self.is_nhl27:
            if not self.busy:
                self.save_layout()
            return super().close()
        # Inputs that fit still count for the question; one that does not must not keep the window open.
        self.apply_form()
        self.stats_tabs.apply_inputs()
        self.team_page.finish_cells()
        self.team_page.apply_form()
        self.staff_page.apply()
        if self.unsaved() and not messagebox.askyesno(
                'Editor schließen', 'Nicht gespeicherte Änderungen verwerfen?\n'
                'Bereits gespeicherte Ordner bleiben erhalten.', parent=self.root):
            return
        self.save_layout()
        self.root.destroy()


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path)
    parser.add_argument('--language', choices=sorted(i18n.LANGUAGES))
    args = parser.parse_args()
    i18n.setup(args.language)
    HeadTab.auto_read = True
    root = tk.Tk()
    app = EditorApp(root)
    root.after(1500, app.updates.at_start)
    if args.source:
        root.after(100, lambda: app.load_source(args.source))
    root.mainloop()


if __name__ == '__main__':
    main()
