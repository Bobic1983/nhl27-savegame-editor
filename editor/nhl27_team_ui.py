"""Team-centric franchise view using native save identities."""
import tkinter as tk
from tkinter import ttk,messagebox
import nhl27_captains as captains
import nhl27_logos as logos
import nhl27_placeholder as placeholder
from nhl27_fields import POSITIONS
from nhl27_teams import TEAMS,LEAGUES,team_filter_sort_key
from nhl27_team_records import club_records, organisation, crest_info
from nhl27_rosters import rights_only, squads, transfer_targets
from nhl27_profile import CREATED_TEAM_AUDIO
from nhl27_head_ui import Gallery
from nhl27_staff_ui import CoachSection, ScoutSection
from nhl27_strategy_ui import StrategySection
from nhl27_arena import read_facilities, FACILITY_FIELDS, facility_key, level_limits, LOCKED_LEVELS
from nhl27_cells import NameMarks, no_wheel
from nhl27_i18n import PlainVar
from nhl27_menu import Menu
from nhl27_theme import fit_text, MUTED, FONT, SURFACE, TEXT, SELECT, SELECT_TEXT, CAPTAIN, CAPTAIN_DARK, ASSISTANT, ASSISTANT_DARK

UNAVAILABLE=(4,5,6,7)  # stored facilities the game does not offer (user-confirmed)
GAME_CRESTS='Wappen des Spiels'      # last group of the logo list: finished crests of real teams
OFFICE_COLOURS={captains.CAPTAIN:(CAPTAIN,CAPTAIN_DARK),captains.ASSISTANT:(ASSISTANT,ASSISTANT_DARK)}
FORM=('name','city','nickname','abbreviation','audio','arena_budget')   # inputs of the page; all other values have their own way in


class TeamPage:
    def __init__(self,app,parent):
        self.app=app;self.current=None;self.baseline=None;self.updating=False
        self.loading=False      # the page fills its own inputs
        self.apply_job=None     # after() job that takes the inputs over
        self.outdated=False     # an input was taken over, tables and headings still show the old text
        self.frame=ttk.Frame(parent,padding=(18,0,18,8))
        panes=ttk.Panedwindow(self.frame,orient='horizontal');panes.pack(fill='both',expand=True);self.panes=panes
        left=ttk.Frame(panes,padding=(0,0,12,0));right=ttk.Frame(panes)
        panes.add(left,weight=0);panes.add(right,weight=1)
        ttk.Label(left,text='MANNSCHAFTEN',font=('Bahnschrift',11,'bold')).pack(anchor='w')
        self.search=tk.StringVar()
        entry=ttk.Entry(left,textvariable=self.search);entry.pack(fill='x',pady=7)
        self.search.trace_add('write',lambda *_:self.refresh_list())
        table=ttk.Frame(left);table.pack(fill='both',expand=True)
        self.teams=ttk.Treeview(table,columns=('league','name'),show='headings',selectmode='browse')
        for key,title,width in [('league','Liga',65),('name','Mannschaft',220)]:
            self.teams.heading(key,text=title);self.teams.column(key,width=width,minwidth=50)
        bar=ttk.Scrollbar(table,orient='vertical',command=self.teams.yview)
        bar.pack(side='right',fill='y');self.teams.pack(fill='both',expand=True)
        self.teams.configure(yscrollcommand=bar.set);self.teams.bind('<<TreeviewSelect>>',self.select)
        self.title=tk.StringVar(value='Team auswählen')
        ttk.Label(right,textvariable=self.title,font=('Bahnschrift',18,'bold')).pack(anchor='w')
        self.summary=tk.StringVar()
        ttk.Label(right,textvariable=self.summary,wraplength=900).pack(anchor='w',pady=(3,8))
        # Three main areas, styled like the player tabs (Editor.TNotebook).
        actions=ttk.Frame(right);actions.pack(side='bottom',fill='x',pady=(8,0))
        self.reset_button=ttk.Button(actions,text='Team zurücksetzen',command=self.reset)
        self.reset_button.pack(side='left')
        self.form_note=tk.StringVar(value=app.FORM_HINT)
        self.form_note_label=ttk.Label(actions,textvariable=self.form_note,foreground=MUTED,wraplength=760,justify='left')
        self.form_note_label.pack(side='left',fill='x',expand=True,padx=(12,8));fit_text(self.form_note_label,760)
        self.sections=ttk.Notebook(right,style='Editor.TNotebook');self.sections.pack(fill='both',expand=True)
        identity=ttk.Frame(self.sections,padding=14)
        self.arena_frame=ttk.Frame(self.sections,padding=14)
        roster=ttk.Frame(self.sections,padding=(10,10,10,4))
        self.sections.add(identity,text='Teamidentität')
        self.sections.add(roster,text='Kader');self.roster_section=roster
        self.coach_section=CoachSection(app,self.sections)
        self.sections.add(self.coach_section.frame,text='Coaches')
        self.scout_section=ScoutSection(app,self.sections)
        self.sections.add(self.scout_section.frame,text='Scouts')
        self.staff_pages={'coach':self.coach_section,'scout':self.scout_section}
        self.strategy_section=StrategySection(app,self.sections)
        self.sections.add(self.strategy_section.frame,text='Strategien')
        self.sections.add(self.arena_frame,text='Budget und Vereinsgelände')      # last place: user wish 01.01.2027
        self.variables={};self.inputs={}
        for col,(key,title) in enumerate([('name','Teamname'),('city','Stadtname'),('nickname','Team-Spitzname')]):
            identity.columnconfigure(col,weight=1,uniform='identity')
            cell=ttk.Frame(identity);cell.grid(row=0,column=col,sticky='ew',padx=(0,8))
            ttk.Label(cell,text=title).pack(anchor='w')
            self.variables[key]=PlainVar()
            self.inputs[key]=ttk.Entry(cell,textvariable=self.variables[key],width=24)
            self.inputs[key].pack(fill='x')
        self.variables['abbreviation']=tk.StringVar()
        cell=ttk.Frame(identity);cell.grid(row=1,column=0,sticky='w',pady=7)
        ttk.Label(cell,text='Abkürzung').pack(anchor='w')
        self.inputs['abbreviation']=ttk.Entry(cell,textvariable=self.variables['abbreviation'],width=8)
        self.inputs['abbreviation'].pack(anchor='w')
        cell=ttk.Frame(identity);cell.grid(row=1,column=1,columnspan=2,sticky='ew',pady=7)
        ttk.Label(cell,text='Play-by-Play · nur im Spiel geprüfte Werte').pack(anchor='w')
        self.variables['audio']=tk.StringVar()
        self.inputs['audio']=ttk.Combobox(cell,textvariable=self.variables['audio'],state='readonly',height=18,width=48)
        self.inputs['audio'].pack(fill='x')
        # 24.12.2026: the red warning "resets colours and jerseys" (J2/J3, 08.11.) is gone. Its cause was the stale table CRC
        # (fixed 28.11.); since then colours and jerseys stayed in game after a new name (P1, P2), crest (L1) and logo (L2, L3).
        # Crest: a click opens the logos in the place of the other fields (24.12.2026, like the coach pictures).
        crest=ttk.Frame(identity);crest.grid(row=0,column=3,rowspan=4,sticky='n',padx=(16,0))
        ttk.Label(crest,text='Vereinswappen').pack(anchor='w')
        self.crest_label=ttk.Label(crest,text='—',anchor='center',width=22,cursor='hand2')
        self.crest_label.pack(pady=(4,4))
        self.crest_label.bind('<Button-1>',lambda _:self.crest_clicked())
        for key in ('logo','crest_art','crest_render'):self.variables[key]=tk.StringVar()
        self.crest_note=tk.StringVar()
        ttk.Label(crest,textvariable=self.crest_note,wraplength=190,foreground='#9db3c4').pack(anchor='w')
        self.crest_image=None;self.crest_hint=False
        app.head_tab.watchers.append(self.show_hint)
        self.crest_box=ttk.LabelFrame(identity,text='Logo wählen',padding=(10,4,10,8))
        bar=ttk.Frame(self.crest_box);bar.pack(fill='x',pady=(0,6))
        self.crest_group=tk.StringVar(value=logos.EVERY)
        self.crest_group_box=ttk.Combobox(bar,textvariable=self.crest_group,state='readonly',width=18,
                                          values=(logos.EVERY,logos.FIXED,*logos.GROUPS,GAME_CRESTS))
        self.crest_group_box.pack(side='left');no_wheel(self.crest_group_box)
        self.crest_group_box.bind('<<ComboboxSelected>>',lambda _event:self.show_crests(True))
        ttk.Label(bar,text='Suche',style='Filter.TLabel').pack(side='left',padx=(12,6))
        self.crest_search=tk.StringVar()
        self.crest_entry=ttk.Entry(bar,textvariable=self.crest_search,width=24);self.crest_entry.pack(side='left')
        ttk.Button(bar,text='Schließen',style='Compact.TButton',command=self.close_crests).pack(side='right')
        self.crest_gallery=Gallery(self.crest_box,app.head_tab.pictures,lambda key,number:self.choose_logo(number) if key=='logo' else self.choose_crest(number))
        self.crest_gallery.canvas.configure(width=300,height=90)
        self.crest_help=tk.StringVar()
        fit_text(ttk.Label(self.crest_box,textvariable=self.crest_help,foreground=MUTED,wraplength=900,justify='left'),900).pack(side='bottom',fill='x',pady=(6,0))
        self.crest_gallery.box.pack(fill='both',expand=True)
        self.crest_search.trace_add('write',lambda *_:self.show_crests(True))
        self.crest_entry.bind('<Escape>',lambda _event:self.close_crests())
        identity.rowconfigure(4,weight=1)
        self.note=tk.StringVar()
        fit_text(ttk.Label(identity,textvariable=self.note,wraplength=700),700).grid(row=3,column=0,columnspan=3,sticky='ew',pady=(12,0))
        self.identity_cells=[w for w in identity.grid_slaves() if w is not crest]      # make room for the logos
        # Budget and facilities: budget on top, the facility list below.
        # Budget, expenses and order state in one row.
        budget=ttk.Frame(self.arena_frame);budget.pack(fill='x',pady=(0,12))
        ttk.Label(budget,text='Verfügbares Arena-Budget ($)').pack(side='left',padx=(0,8))
        self.variables['arena_budget']=tk.StringVar()
        self.inputs['arena_budget']=ttk.Entry(budget,textvariable=self.variables['arena_budget'],width=16)
        self.inputs['arena_budget'].pack(side='left',padx=(0,20))
        self.arena_note=tk.StringVar()
        ttk.Label(budget,textvariable=self.arena_note).pack(side='left')
        ttk.Label(self.arena_frame,text='VEREINSGELÄNDE',font=('Bahnschrift',10,'bold')).pack(anchor='w')
        facilities=ttk.Frame(self.arena_frame);facilities.pack(fill='both',expand=True,pady=(4,0))
        self.tabs=ttk.Notebook(roster,style='Editor.TNotebook');self.tabs.pack(fill='both',expand=True)
        self.tables={};self.sorts={};self.marks={}
        self.tab_titles={'pro':'Aktueller Kader','farm':'Farmkader','rights':'Spielerrechte'}
        self.roster_menu=Menu(self.frame)
        for key,title in self.tab_titles.items():
            page=ttk.Frame(self.tabs);self.tabs.add(page,text=title)
            columns=[('name','Spieler',180),('position','Pos.',50),('overall','GES',50),
                     ('current','Aktuelles Team',180),('owner','Pro-Team',170),('term','Jahre',50),
                     ('salary','Gehalt',100),('draft','Draftteam',170)]
            tree=ttk.Treeview(page,columns=tuple(c[0] for c in columns),show='headings',selectmode='browse')
            for column,label,width in columns:
                tree.heading(column,text=label,command=lambda k=key,c=column:self.sort_table(k,c))
                tree.column(column,width=width,minwidth=40,stretch=column=='name')
            bar=ttk.Scrollbar(page,orient='vertical',command=tree.yview)
            bar.pack(side='right',fill='y')
            bottom=ttk.Scrollbar(page,orient='horizontal',command=tree.xview)
            bottom.pack(side='bottom',fill='x')
            tree.pack(fill='both',expand=True);tree.configure(yscrollcommand=bar.set,xscrollcommand=bottom.set)
            tree.bind('<Double-1>',lambda event,t=tree:self.open_player(t))
            tree.bind('<Button-3>',lambda event,t=tree:self.roster_context(event,t))
            self.tables[key]=tree
            self.marks[key]=NameMarks(tree,'name',(bar,bottom),(SURFACE,TEXT),(SELECT,SELECT_TEXT),FONT)
        page=facilities
        self.facility_table=ttk.Treeview(page,columns=('name','level','condition','availability'),show='headings',selectmode='browse')
        for column,title,width in [('name','Einrichtung',220),('level','Stufe / Sterne',140),('condition','Zustand (%)',100),('availability','Hinweis',220)]:
            self.facility_table.heading(column,text=title)
            self.facility_table.column(column,width=width,minwidth=90,stretch=column=='name')
        scrollbar=ttk.Scrollbar(page,orient='vertical',command=self.facility_table.yview)
        scrollbar.pack(side='right',fill='y')
        self.facility_table.configure(yscrollcommand=scrollbar.set)
        self.facility_table.pack(fill='both',expand=True)
        for key in FACILITY_FIELDS:
            if key not in self.variables:self.variables[key]=tk.StringVar()
        self.cell_editor=None
        self.facility_table.bind('<Double-1>',self.begin_facility_edit)
        help_text=ttk.Label(page,text='Doppelklick auf Stufe oder Zustand ändert den Wert direkt in der Tabelle; '
                  'Enter oder Klick daneben übernimmt ihn sofort, Esc bricht ab. Ein Strich bedeutet: keine eigene Ausbaustufe. '
                  'Direkte Änderungen lösen keinen bezahlten Auftrag aus. '
                  'Bei im Spiel nicht verfügbaren Einrichtungen ist die Wirkung ungeklärt.',
                  wraplength=900)
        help_text.pack(anchor='w',side='bottom',pady=5,before=self.facility_table)
        self.roster_help=ttk.Label(roster,text=self.ROSTER_HELP,wraplength=900)
        self.roster_help.pack(anchor='w',pady=6)
        # 23.12.2026 (user request): inputs count at once, no staging button.
        for key in FORM:
            self.variables[key].trace_add('write',self.schedule_apply)
            for event in ('<FocusOut>','<Return>','<KP_Enter>'):
                self.inputs[key].bind(event,lambda _event:self.tidy_inputs(),add='+')
        no_wheel(self.inputs['audio'])

    ROSTER_HELP=('Rechtsklick: hochholen, ins Farmteam schicken oder Kapitän (C) und Assistenten (A) bestimmen. '
                 'Doppelklick öffnet den Spieler. '
                 'Spielerrechte umfassen Jugendspieler und weitere Zuordnungen zum Pro-Team; '
                 'das Draftteam zeigt die Herkunft.')
    CAREER_HELP=('Rechtsklick: hochholen, ins Farmteam schicken oder zu einem anderen Verein transferieren. '
                 'Doppelklick öffnet den Spieler. '
                 'Spielerrechte sind Talente, die der Verein gezogen, aber noch nicht geholt hat.')

    def available(self):
        return self.app.is_nhl27 and self.app.document is not None and bool(club_records(self.app.document))

    @property
    def career(self):
        """Be a Pro (01.01.2027, user request): rosters only, the save has no finances, staff or crests of the clubs."""
        return self.app.document.be_a_pro

    def close(self):
        """No team is open any more (another save is being loaded)."""
        self.cancel_apply();self.close_cell_editor();self.close_crests()
        for page in self.staff_pages.values():page.discard()
        self.current=None;self.baseline=None

    def load(self):
        self.close()
        if not self.available():return
        for tab in self.sections.tabs():
            self.sections.tab(tab,state='hidden' if self.career and tab!=str(self.roster_section) else 'normal')
        self.sections.select(self.roster_section if self.career else 0)
        self.roster_help.configure(text=self.CAREER_HELP if self.career else self.ROSTER_HELP)
        self.refresh_list()
        doc=self.app.document
        custom=([doc.team_ids(doc.career.player)[0]] if doc.career else [r.id for r in club_records(doc).values() if r.custom and r.league==0])
        items=self.teams.get_children()
        if items:
            chosen=str(custom[0]) if custom and str(custom[0]) in items else items[0]
            self.teams.selection_set(chosen);self.select()

    def refresh_list(self):
        if not self.available() or self.updating:return
        doc=self.app.document;query=self.search.get().casefold().split()
        self.updating=True
        try:
            self.teams.delete(*self.teams.get_children())
            active=(squads(doc) if self.career else
                    {team for p in doc.players.values() for team in doc.team_ids(p.offset) if team>=0})
            records=[r for r in club_records(doc).values() if r.id in active or r.custom]      # leaves out the All-Star teams, they have no players
            for r in sorted(records,key=lambda r:team_filter_sort_key(doc.team_filter_label(r.id))):
                name=doc.team_name(r.id);league=LEAGUES.get(r.league,'Weitere')
                if all(word in f'{league} {name}'.casefold() for word in query):
                    self.teams.insert('','end',iid=str(r.id),values=(league,name))
            if self.current is not None and self.teams.exists(str(self.current)):
                self.teams.selection_set(str(self.current))
        finally:self.updating=False

    def select(self,_=None):
        if self.updating or not self.teams.selection() or self.app.busy:return
        team=int(self.teams.selection()[0])
        if team==self.current:return
        if not self.stage():
            if self.current is not None and self.teams.exists(str(self.current)):self.teams.selection_set(str(self.current))
            return
        self.current=team;self.close_crests()
        if self.teams.exists(str(team)):self.teams.selection_set(str(team))
        self.populate()

    def show_team(self,team):
        """Select a team from another page."""
        if self.search.get():self.search.set('')
        if self.teams.exists(str(team)):
            self.teams.selection_set(str(team));self.teams.see(str(team));self.select()

    def show_crest(self):
        from PIL import Image, ImageTk
        try:art,render=int(self.variables['crest_art'].get()),int(self.variables['crest_render'].get())
        except ValueError:art=render=0
        source,text=crest_info(art,render,int(self.variables['logo'].get() or 0),self.app.images)
        image=self.app.images.open(*source) if source else None
        hint=None if image is not None else self.app.head_tab.picture_hint('logo')
        self.crest_hint=hint is not None
        self.crest_image=None;self.crest_label.configure(image='',text='')
        if image is not None:
            image.thumbnail((150,150),Image.Resampling.LANCZOS)
            self.crest_image=ImageTk.PhotoImage(image,master=self.frame)
            self.crest_label.configure(image=self.crest_image,text='')
        else:self.crest_image=placeholder.show(self.crest_label,'logo',110,*(hint or ('Kein Bild','#9db3c4')),145)
        if self.crest_editable() and not hint:text+='\nKlick auf das Wappen: anderes Logo wählen.'
        self.crest_note.set(text)

    def show_hint(self,_=None):
        """The state of the pictures changed: only a crest without a picture says something about it."""
        if self.crest_hint and self.available() and self.current is not None and not self.career:self.show_crest()

    def crest_clicked(self):
        if self.crest_box.winfo_manager():self.close_crests()
        elif self.crest_hint:self.app.head_tab.choose_folder()
        else:self.open_crests()

    def crest_editable(self):
        return (self.available() and self.current is not None and not self.app.busy
                and club_records(self.app.document)[self.current].custom)

    def open_crests(self):
        """The logos as pictures, in the place of the other fields."""
        if not self.crest_editable():return
        own=self.app.document.team_values(self.current)['crest_render']>=10000
        self.crest_search.set('');self.crest_group.set(logos.EVERY if own else GAME_CRESTS)
        for cell in self.identity_cells:cell.grid_remove()
        self.crest_box.grid(row=0,column=0,columnspan=3,rowspan=5,sticky='nsew')
        self.show_crests(True);self.crest_entry.focus_set()

    def close_crests(self):
        self.crest_box.grid_remove()
        for cell in self.identity_cells:cell.grid()

    def show_crests(self,jump=False):
        if not self.crest_box.winfo_manager() or not self.crest_editable():return
        self.crest_help.set(self.crest_text())
        if self.crest_group.get()!=GAME_CRESTS:
            found=[(n,text) for n,text in logos.choices(self.crest_group.get(),self.crest_search.get()) if self.app.images.has('logo',logos.picture(n))]
            self.crest_gallery.show('logo',None,found,self.app.document.team_values(self.current)['logo'],jump);return
        names={}
        for team in sorted(TEAMS.values(),key=lambda team:team['name'].endswith('Alumni')):names.setdefault(team.get('art'),team['name'])
        names.update({r.art:r.name for r in self.app.document.team_records.values() if not r.custom})
        names.pop(1000,None)            # sign of the maker, stored for created teams
        words=self.crest_search.get().casefold().split()
        found=[(number,names.get(number) or str(number)) for number in self.app.images.numbers('team') if number]
        found=[(n,text) for n,text in found if all(word in f'{text} {n}'.casefold() for word in words)]
        found.sort(key=lambda entry:(entry[1].isdigit(),'' if entry[1].isdigit() else entry[1].casefold(),entry[0]))      # names first
        values=self.app.document.team_values(self.current)
        self.crest_gallery.show('crest',None,found,values['crest_art'] if values['crest_render']<10000 else None,jump)

    def crest_text(self):
        """Line below the pictures: where the logo is seen in game and in which colours."""
        original=self.app.document.original_team_values(self.current)
        if self.crest_group.get()==GAME_CRESTS:
            return ('Ersetzt nur das Bild in den Menüs. Das Trikot behält das bisherige Logo, das eigene Logo auf dem Eis geht verloren '
                    '(im Spiel bestätigt).')
        text=('Erscheint auf Trikot und Eis und in den Menüs (im Spiel bestätigt). Fest farbige Logos behalten ihre eigenen Farben, '
              'alle anderen malt das Spiel in den bisherigen Logofarben des Teams.')
        if original['logo2']!=original['logo']:text+='\nDas Zweitlogo ist ein anderes und bleibt, wie es ist.'
        return text

    def choose_logo(self,number):
        """A logo of the Creation Zone for a created team; it counts at once."""
        if not self.crest_editable():return False
        values,original={'logo':str(number)},self.app.document.original_team_values(self.current)
        if int(self.variables['crest_render'].get())<10000<=original['crest_render']:   # the menus show it only with the own crest
            values.update({key:str(original[key]) for key in ('crest_art','crest_render')})
        done=self.commit_values(values)
        if done:self.close_crests()
        return done

    def choose_crest(self,number):
        """A crest of a real team for a created team; it counts at once."""
        if not self.crest_editable():return False
        number=str(number)
        old=(self.variables['crest_art'].get(),self.variables['crest_render'].get())
        # Replacing an own Creation-Zone crest (render >= 10000) loses it for good. Probe L1 (23.12.2026): colours and jerseys
        # stay, but the ice shows a general logo instead of the own one.
        if old[1].strip().isdecimal() and int(old[1])>=10000 and not messagebox.askyesno('Eigenes Wappen ersetzen?',
                'Dieses Team hat ein eigenes Creation-Zone-Wappen. Wird es durch ein Spiel-Logo ersetzt, kann das '
                'eigene Wappen im Editor nicht wiederhergestellt werden (außer über „Zurücksetzen“ vor dem Speichern).\n\n'
                'Im Spiel bestätigt: Das neue Wappen erscheint nur in den Menüs, und auf dem Eis liegt dann ein allgemeines Logo.\n\n'
                'Trotzdem ersetzen?',icon='warning',default='no',parent=self.app.root):
            return False
        done=self.commit_values({'crest_art':number,'crest_render':number})
        if done:self.close_crests()
        return done

    def populate(self):
        self.cancel_apply()
        if self.current is None or not self.available():return
        self.loading=True
        try:self.fill()
        finally:self.loading=False
        self.outdated=False
        self.show_note([])

    def redraw(self):
        """The same team again; inputs that could not be taken over stay in their fields."""
        kept={key:self.variables[key].get() for key in self.form_changes()}
        self.populate()
        self.loading=True
        try:
            for key,text in kept.items():self.variables[key].set(text)
        finally:self.loading=False

    def fill(self):
        self.title.set(self.app.document.team_filter_label(self.current))
        if not self.career:self.fill_franchise()
        self.fill_rosters()
        self.set_busy(self.app.busy)

    def fill_franchise(self):
        doc=self.app.document;team=self.current;r=doc.team_records[team];values=doc.team_values(team)
        # Created teams only: CREATED_TEAM_AUDIO (game-confirmed 2000/2331/633 first, then the game's
        # complete created-team name list alphabetically; unlocked 08.11.2026 on user request).
        confirmed=(2000,2331,633)
        ordered=[n for n in confirmed if n in CREATED_TEAM_AUDIO]+sorted(
            (n for n in CREATED_TEAM_AUDIO if n not in confirmed),key=lambda n:(CREATED_TEAM_AUDIO[n].casefold(),n))
        self.audio_options={}
        for number in ordered:
            label=f'Kommentator · {CREATED_TEAM_AUDIO[number]}'
            self.audio_options[label if label not in self.audio_options else f'{label} [{number}]']=number
        for number in {values['audio'],doc.original_team_values(team)['audio']}:
            if number not in self.audio_options.values():
                self.audio_options[f'Gespeicherte Auswahl [{number}]']=number
        for key,value in values.items():
            if key not in self.variables:continue  # city_audio follows the commentator choice
            shown=next(label for label,number in self.audio_options.items() if number==value) if key=='audio' else str(value)
            self.variables[key].set(shown)
        self.show_crest()
        arena=doc.arenas.get(team)
        self.close_cell_editor()
        selected=self.facility_table.selection()
        self.facility_table.delete(*self.facility_table.get_children())
        if arena:
            # Facilities the game does not offer (ids 4-7) go to the end of the list.
            for facility in sorted(read_facilities(doc.inner[doc.core_frame].decoded,arena),key=lambda f:(f.id in UNAVAILABLE,f.id)):
                level=values[facility_key(facility.id,'level')] if facility.level is not None else None
                condition=values[facility_key(facility.id,'condition')]
                self.facility_table.insert('', 'end', iid=str(facility.id),
                    values=(facility.name, '—' if level is None else level, condition,
                            ('Im Spiel nicht verfügbar' if facility.id in UNAVAILABLE else '')+
                            (' · Auftrag läuft' if facility.busy else '')))
            self.facility_table.selection_set(selected[0] if selected and self.facility_table.exists(selected[0]) else '0')
        for key in {'arena_budget'}|FACILITY_FIELDS.keys():
            if key not in values:self.variables[key].set('')
        if arena:
            money=lambda v:f'{v:,}'.replace(',','.')
            order='Ausbau läuft' if arena.upgrading else 'Reparatur läuft' if arena.busy else 'kein aktiver Auftrag'
            self.arena_note.set(f'Bisherige Arena-Ausgaben: {money(arena.expenses)} $ · Imbiss: {order}')
        else:self.arena_note.set('Für dieses Team enthält der geladene Save keinen zugeordneten Einrichtungsdatensatz. '
                                'AHL-Teams haben in den bisherigen Saves keine eigenen Einrichtungswerte.')
        self.inputs['audio'].configure(values=sorted(self.audio_options,key=str.casefold))
        self.baseline={key:var.get() for key,var in self.variables.items()}
        self.note.set('Name, Stadt, Spitzname und Abkürzung sind getrennt. Play-by-Play-Vorlagen benötigen einen Spieltest. '
                      'Arena- und Trikotgestaltung bleiben im Editor des Spiels während der Preseason.' if r.custom else
                      'Die Identitätsbearbeitung ist zunächst für die erstellten Teams freigegeben.')
        for page in self.staff_pages.values():page.show(team)
        self.strategy_section.show(team)

    def fill_rosters(self):
        doc=self.app.document;team=self.current
        farm,source,groups=organisation(doc,team)
        counts=' · '.join(f'{self.tab_titles[k]}: {len(rows)}' for k,rows in groups.items())
        self.summary.set((f'Farmteam: {doc.team_name(farm)} · {source}\n' if farm is not None else '')+counts)
        for key,tree in self.tables.items():
            tree.delete(*tree.get_children());offices={}
            for offset in sorted(groups[key],key=lambda o:doc.player(o).full_name.casefold()):
                p=doc.player(offset);v=doc.values(offset);current,owner=doc.team_ids(offset)
                draft=doc.field_for(offset,'draft_team').choices.get(v['draft_team'],'Keine Angabe')
                tree.insert('','end',iid=str(offset),values=(p.full_name,POSITIONS.get(v['position'],'?'),v['active_overall'],
                            doc.team_name(current),doc.team_name(owner),v['term'],f"{v['salary']:,}".replace(',','.'),draft))
                office=captains.role(doc,offset)
                if office:offices[str(offset)]=(f'({captains.MARKS[office]})',*OFFICE_COLOURS[office])
            self.marks[key].show(offices)
            self.tabs.tab(tree.master,text=f'{self.tab_titles[key]} ({len(groups[key])})')
            if key in self.sorts:self.sort_table(key,self.sorts[key][0],toggle=False)

    # ------------------------------------------------------------------ inputs count at once (23.12.2026)
    def schedule_apply(self,*_):
        if self.loading or self.app.busy or self.current is None or self.baseline is None:return
        self.cancel_apply()
        self.apply_job=self.app.root.after(self.app.APPLY_DELAY,self.apply_form)

    def cancel_apply(self):
        if self.apply_job is not None:
            self.app.root.after_cancel(self.apply_job);self.apply_job=None

    def form_changes(self):
        """Inputs that differ from what was last taken over."""
        if self.current is None or self.baseline is None or not self.available():return []
        return [key for key,var in self.variables.items() if var.get()!=self.baseline.get(key)]

    def parse_input(self,key):
        text=self.variables[key].get()
        if key=='audio':
            if text not in self.audio_options:raise ValueError('Play-by-Play: bitte einen Eintrag der Liste wählen.')
            return self.audio_options[text]
        if key=='abbreviation':return text.strip().upper()
        if key in ('arena_budget','logo','crest_art','crest_render') or key in FACILITY_FIELDS:
            digits=text.strip().replace('.','').replace(' ','') if key=='arena_budget' else text.strip()
            if not digits.isascii() or not digits.isdecimal():
                raise ValueError('Arena-Budget: ganze Zahl eingeben.' if key=='arena_budget' else 'Bitte eine ganze Zahl eingeben.')
            return int(digits)
        return text.strip()

    def apply_form(self):
        """Take over every valid input; returns the reasons for those that are not. The tables follow with redraw()."""
        self.cancel_apply()
        if self.app.busy:return []
        changed=self.form_changes()
        if not changed:
            self.show_note([]);return []
        parsed,errors,taken={},[],[]
        for key in changed:
            try:parsed[key]=self.parse_input(key)
            except ValueError as error:errors.append(str(error))
        def take(keys):
            try:self.app.document.stage_team(self.current,{key:parsed[key] for key in keys})
            except ValueError as error:return str(error)
            taken.extend(keys)
        crest=[key for key in parsed if key.startswith('crest_')]       # both numbers only count together
        parts=[[key] for key in parsed if key not in crest]+([crest] if crest else [])
        problem=take(list(parsed)) if parsed else None
        if problem and len(parts)>1:errors+=filter(None,[take(part) for part in parts])
        elif problem:errors.append(problem)
        if taken:
            for key in taken:self.baseline[key]=self.variables[key].get()
            self.outdated=True
            self.title.set(self.app.document.team_filter_label(self.current))
            self.app.refresh_review()
            self.app.status.set('Teamänderung übernommen. „Speichern …“ erstellt DATA und INDEX als Paar.')
        self.show_note(errors)
        return list(dict.fromkeys(errors))

    def show_note(self,errors):
        """Line below the tabs: which inputs are not taken over yet and why."""
        self.form_note.set('Noch nicht übernommen: '+'\n'.join(dict.fromkeys(errors)) if errors else self.app.FORM_HINT)
        self.form_note_label.configure(foreground='#ffb067' if errors else MUTED)

    def tidy_inputs(self):
        """An input field was left: take it over and let tables, list and headings follow."""
        if self.loading or self.app.busy or self.current is None:return
        self.apply_form()
        if self.outdated:
            self.redraw();self.refresh_list()

    def commit_values(self,values):
        """Values from the facility table or the crest. A value that does not fit is explained and put back."""
        old={key:self.variables[key].get() for key in values}
        for key,text in values.items():self.variables[key].set(text)
        errors=self.apply_form()
        if set(values)&set(self.form_changes()):
            messagebox.showerror('Teamangaben prüfen','\n'.join(errors),parent=self.app.root)
            for key,text in old.items():self.variables[key].set(text)
            self.show_crest();self.apply_form()
            return False
        self.redraw();self.refresh_list()
        return True

    def finish_cells(self):
        """End a table input that is still open; False when its value did not fit (already explained)."""
        fits=[self.finish_cell(True) if self.cell_editor is not None else True,
              *(page.finish() for page in self.staff_pages.values()),self.strategy_section.finish_inputs()]
        return all(fits)

    def stage(self):
        """Take everything over before the page is left; False (after a message) if an input does not fit."""
        if not self.finish_cells():return False
        errors=self.apply_form()
        if errors:
            messagebox.showerror('Teamangaben prüfen','\n'.join(errors),parent=self.app.root);return False
        if self.outdated:
            self.populate();self.refresh_list()
        return True

    def reset(self):
        if self.current is None or self.app.busy:return
        doc=self.app.document
        try:parent,farm=doc.roster_system(self.current)
        except ValueError:parent=farm=None
        try:
            doc._set_pending({key:value for key,value in doc.pending.items() if key[0]!=-self.current-1
                              and not (key[1]=='roster_team' and value in (parent,farm))
                              and key not in [captains.pending_key(team) for team in (parent,farm) if team is not None]})
        except ValueError as error:
            messagebox.showerror('Nicht zurückgesetzt',str(error),parent=self.app.root);return
        self.populate();self.refresh_list();self.app.refresh_review()
        self.app.status.set('Änderungen dieses Teams zurückgesetzt.')

    def set_busy(self,busy):
        ready=self.available() and self.current is not None and not busy
        if ready and self.career:
            try:teams=self.app.document.roster_system(self.current)
            except ValueError:teams=()
            moved=any(key[1]=='roster_team' and value in teams for key,value in self.app.document.pending.items())
            self.reset_button.configure(state='normal' if moved else 'disabled')
            return
        enabled=ready and self.app.document.team_records[self.current].custom
        for key,widget in self.inputs.items():widget.configure(state=('readonly' if key=='audio' else 'normal') if enabled else 'disabled')
        arena=self.app.document.arenas.get(self.current) if self.available() else None
        self.inputs['arena_budget'].configure(state='normal' if ready and arena is not None else 'disabled')
        office=ready and captains.pending_key(self.current) in self.app.document.pending       # farm teams have nothing else
        self.reset_button.configure(state='normal' if ready and (enabled or arena is not None or office) else 'disabled')
        if busy:self.close_cell_editor();self.close_crests()
        for page in self.staff_pages.values():page.set_busy(busy or not ready)
        self.strategy_section.set_busy(busy or not ready)

    def facility_editable(self,number,kind):
        """Whether a facility cell may be edited in place right now."""
        if not self.available() or self.current is None or self.app.busy:return False
        arena=self.app.document.arenas.get(self.current)
        if arena is None:return False
        facility=read_facilities(self.app.document.inner[self.app.document.core_frame].decoded,arena)[number]
        if kind=='level' and number in LOCKED_LEVELS:return False
        return not facility.busy and (kind=='condition' or facility.level is not None)

    def begin_facility_edit(self,event):
        table=self.facility_table
        row=table.identify_row(event.y);kind={'#2':'level','#3':'condition'}.get(table.identify_column(event.x))
        if not row or not kind:return
        number=int(row)
        if not self.facility_editable(number,kind):
            self.app.status.set(LOCKED_LEVELS[number] if kind=='level' and number in LOCKED_LEVELS else
                                'Dieser Wert ist nicht bearbeitbar (laufender Auftrag oder keine eigene Stufe).');return
        self.close_cell_editor()
        x,y,width,height=table.bbox(row,'#2' if kind=='level' else '#3')
        low,high=level_limits(number) if kind=='level' else (0,100)
        value=tk.StringVar(value=self.variables[facility_key(number,kind)].get())
        editor=ttk.Spinbox(table,from_=low,to=high,textvariable=value,justify='left')
        editor.place(x=x,y=y,width=width,height=height)
        editor.focus_set();editor.selection_range(0,'end')
        done={'closed':False}
        def finish(commit):
            if done['closed']:return True
            done['closed']=True;self.close_cell_editor()
            fits=self.commit_facility(number,kind,value.get()) if commit else True
            table.focus_set()
            return fits
        editor.bind('<Return>',lambda _:finish(True));editor.bind('<KP_Enter>',lambda _:finish(True))
        editor.bind('<Escape>',lambda _:finish(False));editor.bind('<FocusOut>',lambda _:finish(True))
        no_wheel(editor)
        self.cell_editor=editor;self.finish_cell=finish

    def close_cell_editor(self):
        if self.cell_editor is not None:
            editor,self.cell_editor=self.cell_editor,None
            editor.destroy()

    def commit_facility(self,number,kind,text):
        """Take one facility value over."""
        if not self.facility_editable(number,kind):return False
        key=facility_key(number,kind);old=self.variables[key].get();text=text.strip()
        if text==old:return True
        low,high=level_limits(number) if kind=='level' else (0,100)
        if not text.isdigit() or not low<=int(text)<=high:
            messagebox.showerror('Wert prüfen',f'Bitte eine ganze Zahl von {low} bis {high} eingeben.',parent=self.app.root)
            return False
        return self.commit_values({key:text})

    def sort_table(self,key,column,toggle=True):
        tree=self.tables[key];previous=self.sorts.get(key)
        reverse=not previous[1] if toggle and previous and previous[0]==column else previous[1] if not toggle and previous else False
        self.sorts[key]=(column,reverse)
        def value(row):
            text=tree.set(row,column)
            return int(text.replace('.','')) if column in ('overall','term','salary') else text.casefold()
        for index,row in enumerate(sorted(tree.get_children(),key=value,reverse=reverse)):tree.move(row,'',index)
        self.marks[key].later()

    def open_player(self,tree):
        if not tree.selection():return
        offset=int(tree.selection()[0])
        if self.stage():self.app.show_player(offset)

    def roster_actions(self,offset):
        if not self.available() or self.current is None or self.app.busy:return []
        doc=self.app.document
        try:parent,farm=doc.roster_system(self.current)
        except ValueError:return []
        current,owner=doc.team_ids(offset)
        if owner not in (-1,parent) or (current not in (parent,farm) and owner!=parent):return []
        active=doc.contract_status(offset)!=1 and doc.registered_team(offset)==current
        suffix=' · Profivertrag anlegen' if doc.contract_status(offset)!=0 or owner==-1 else ''
        actions=[]
        if current!=parent or not active:actions.append((f'Hochholen nach {doc.team_name(parent)}'+suffix,parent))
        if current!=farm or not active:actions.append((f'Herunterschicken nach {doc.team_name(farm)}'+suffix,farm))
        return actions

    def roster_context(self,event,tree):
        if self.app.busy:return
        row=tree.identify_row(event.y)
        if not row:return
        tree.selection_set(row);tree.focus(row)
        offset=int(row);menu=self.roster_menu
        menu.delete(0,'end')
        for label,target in self.roster_actions(offset):
            menu.add_command(label=label,command=lambda o=offset,t=target:self.move_player(o,t))
        if transfer_targets(self.app.document,offset) or tree is self.tables.get('rights') and rights_only(self.app.document,offset):
            menu.add_command(label='Transfer zu einem anderen Verein …',command=lambda o=offset:self.app.offer_transfer(o))
        if (offset,'roster_team') in self.app.document.pending:
            menu.add_command(label='Kaderwechsel zurücksetzen',command=lambda o=offset:self.undo_move(o))
        self.add_offices(menu,offset)
        if menu.index('end') is not None:menu.add_separator()
        menu.add_command(label='Spieler öffnen',command=lambda:self.open_player(tree))
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()

    def add_offices(self,menu,offset):
        """Captain and assistants (30.12.2026, user request), also for the farm team."""
        doc=self.app.document;team=doc.registered_team(offset)
        if team is None or self.career:return
        offers=captains.choices(doc,offset);changed=captains.pending_key(team) in doc.pending
        if not offers and not changed:return
        if menu.index('end') is not None:menu.add_separator()
        for label,_office,roles in offers:
            menu.add_command(label=label,command=lambda t=team,r=roles,o=offset:self.set_offices(t,r,o),
                             marks={f'({captains.MARKS[kind]})':colours for kind,colours in OFFICE_COLOURS.items()})
        if changed:menu.add_command(label='Kapitän und Assistenten zurücksetzen',command=lambda t=team,o=offset:self.set_offices(t,None,o))

    def set_offices(self,team,roles,offset):
        """roles None = as in the save."""
        if self.app.busy or not self.stage():return False
        doc=self.app.document
        try:captains.reset(doc,team) if roles is None else captains.stage(doc,team,roles)
        except ValueError as error:
            messagebox.showerror('Kapitän und Assistenten',str(error),parent=self.app.root);return False
        self.populate();self.app.refresh_review()
        for tree in self.tables.values():
            if tree.exists(str(offset)):
                tree.selection_set(str(offset));tree.see(str(offset))
        self.app.status.set(f'{doc.team_name(team)}: {captains.text(doc,captains.current(doc,team))}')
        return True

    def refresh_roster_move(self,offset):
        self.populate();self.refresh_list();self.app.refresh_review();self.app.refresh_row(offset)
        for key,tree in self.tables.items():
            if tree.exists(str(offset)):
                self.tabs.select(tree.master);tree.selection_set(str(offset));tree.see(str(offset))
                break

    def move_player(self,offset,destination):
        if self.app.busy:return False
        doc=self.app.document
        if destination not in [target for label,target in self.roster_actions(offset)]:return False
        if not self.stage():return False
        activating=doc.contract_status(offset)!=0 or doc.team_ids(offset)[1]==-1
        try:doc.stage_roster_move(offset,destination)
        except ValueError as error:
            messagebox.showerror('Kaderwechsel',str(error),parent=self.app.root);return False
        self.refresh_roster_move(offset)
        values=doc.values(offset)
        money=f"{values['salary']:,}".replace(',','.')
        contract=(f" Profivertrag: {values['term']} Jahre · {money} $ · "
                  f"{'Zweiweg' if values['contract_type'] else 'Einweg'}.") if activating else ''
        self.app.status.set(f'{doc.player(offset).full_name} → {doc.team_name(destination)} übernommen.'
                            +contract+(' Noch nicht im Spiel geprüft.' if self.career else ' Über Speichern als DATA/INDEX-Paar exportieren.'))
        return True

    def undo_move(self,offset):
        if self.app.busy or not self.stage():return False
        try:self.app.document.reset_roster_move(offset)
        except ValueError as error:
            messagebox.showerror('Kaderwechsel',str(error),parent=self.app.root);return False
        self.refresh_roster_move(offset)
        self.app.status.set('Kaderwechsel zurückgesetzt.')
        return True
