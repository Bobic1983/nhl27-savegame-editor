"""Team-centric franchise view using native save identities."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from nhl27_fields import POSITIONS
from nhl27_teams import TEAMS,LEAGUES,team_filter_sort_key
import re
from pathlib import Path
from nhl27_team_records import organisation, crest_info
from nhl27_profile import LOGO_FOLDER, CREATED_TEAM_AUDIO
from nhl27_staff_ui import StaffSection
from nhl27_strategy_ui import StrategySection
from nhl27_arena import read_facilities, FACILITY_FIELDS, facility_key, level_limits, LOCKED_LEVELS

UNAVAILABLE=(4,5,6,7)  # stored facilities the game does not offer (user-confirmed)


class TeamPage:
    def __init__(self,app,parent):
        self.app=app;self.current=None;self.baseline=None;self.updating=False
        self.frame=ttk.Frame(parent,padding=(18,0,18,8))
        panes=ttk.Panedwindow(self.frame,orient='horizontal');panes.pack(fill='both',expand=True);self.panes=panes
        left=ttk.Frame(panes,padding=(0,0,12,0));right=ttk.Frame(panes)
        panes.add(left,weight=1);panes.add(right,weight=4)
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
        self.stage_button=ttk.Button(actions,text='Teamänderungen vormerken',command=self.stage)
        self.stage_button.pack(side='left')
        self.reset_button=ttk.Button(actions,text='Team zurücksetzen',command=self.reset)
        self.reset_button.pack(side='left',padx=6)
        self.sections=ttk.Notebook(right,style='Editor.TNotebook');self.sections.pack(fill='both',expand=True)
        identity=ttk.Frame(self.sections,padding=14)
        self.arena_frame=ttk.Frame(self.sections,padding=14)
        roster=ttk.Frame(self.sections,padding=(10,10,10,4))
        self.sections.add(identity,text='Teamidentität')
        self.sections.add(self.arena_frame,text='Budget und Vereinsgelände')
        self.sections.add(roster,text='Kader')
        self.staff_section=StaffSection(app,self.sections)
        self.sections.add(self.staff_section.frame,text='Mitarbeiter')
        self.strategy_section=StrategySection(app,self.sections)
        self.sections.add(self.strategy_section.frame,text='Strategien')
        self.variables={};self.inputs={}
        for col,(key,title) in enumerate([('name','Teamname'),('city','Stadtname'),('nickname','Team-Spitzname')]):
            identity.columnconfigure(col,weight=1,uniform='identity')
            cell=ttk.Frame(identity);cell.grid(row=0,column=col,sticky='ew',padx=(0,8))
            ttk.Label(cell,text=title).pack(anchor='w')
            self.variables[key]=tk.StringVar()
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
        # Game-confirmed 08.11.2026 (probes J2/J3 from FM4): any change of a created team's RGbs row
        # (play-by-play or crest) makes the game reset that team's colours and jerseys on load.
        # Player data alone (J1) keeps them. The colours live in the same row and stay untouched by the
        # editor; the game's trigger is not mapped yet.
        self.row_warning=tk.StringVar()
        ttk.Label(cell,textvariable=self.row_warning,foreground='#ff7a6b',wraplength=420,justify='left').pack(anchor='w',pady=(4,0))
        # Crest (read-only): stock art from the exported game logos.
        crest=ttk.Frame(identity);crest.grid(row=0,column=3,rowspan=4,sticky='n',padx=(16,0))
        ttk.Label(crest,text='Vereinswappen').pack(anchor='w')
        self.crest_label=ttk.Label(crest,text='—',anchor='center',width=22,cursor='hand2')
        self.crest_label.pack(pady=(4,4))
        self.crest_label.bind('<Button-1>',lambda _:self.choose_crest())
        self.variables['crest_art']=tk.StringVar();self.variables['crest_render']=tk.StringVar()
        self.crest_note=tk.StringVar()
        ttk.Label(crest,textvariable=self.crest_note,wraplength=190,foreground='#9db3c4').pack(anchor='w')
        self.crest_image=None
        self.note=tk.StringVar()
        ttk.Label(identity,textvariable=self.note,wraplength=700).grid(row=3,column=0,columnspan=3,sticky='w',pady=(12,0))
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
        self.tables={};self.sorts={}
        self.tab_titles={'pro':'Aktueller Kader','farm':'Farmkader','rights':'Spielerrechte'}
        self.roster_menu=tk.Menu(self.frame,tearoff=False)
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
        ttk.Label(roster,text='Rechtsklick: hochholen oder ins Farmteam schicken. Doppelklick öffnet den Spieler. '
                  'Spielerrechte umfassen Jugendspieler und weitere Zuordnungen zum Pro-Team; '
                  'das Draftteam zeigt die Herkunft.',wraplength=900).pack(anchor='w',pady=6)

    def available(self):
        return self.app.is_nhl27 and self.app.document is not None and bool(getattr(self.app.document,'team_records',{}))

    def load(self):
        self.current=None;self.baseline=None
        if not self.available():return
        self.refresh_list()
        custom=[r.id for r in self.app.document.team_records.values() if r.custom and r.league==0]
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
            active={team for p in doc.players.values() for team in doc.team_ids(p.offset) if team>=0}
            records=[r for r in doc.team_records.values() if r.id in active or r.custom or r.league in (0,1)]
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
        self.current=team
        if self.teams.exists(str(team)):self.teams.selection_set(str(team))
        self.populate()

    def show_crest(self):
        from PIL import Image, ImageTk
        try:art,render=int(self.variables['crest_art'].get()),int(self.variables['crest_render'].get())
        except ValueError:art=render=0
        path,text=crest_info(art,render,LOGO_FOLDER)
        self.crest_image=None;self.crest_label.configure(image='',text='Kein Bild')
        if path is not None:
            try:
                with Image.open(path) as image:
                    image=image.convert('RGBA');image.thumbnail((150,150),Image.Resampling.LANCZOS)
                    self.crest_image=ImageTk.PhotoImage(image,master=self.frame)
                self.crest_label.configure(image=self.crest_image,text='')
            except (OSError,ValueError,tk.TclError):
                text='Wappendatei vorhanden, konnte aber nicht gelesen werden.'
        if self.crest_editable():text+='\nKlick auf das Wappen: anderes Logo wählen.'
        self.crest_note.set(text)

    def crest_editable(self):
        return (self.available() and self.current is not None and not self.app.busy
                and self.app.document.team_records[self.current].custom)

    def choose_crest(self,path=None):
        """Pick a game logo (t<Nr>.png) for a created team and stage it directly."""
        if not self.crest_editable():return False
        if path is None:
            path=filedialog.askopenfilename(parent=self.app.root,title='Vereinswappen wählen',initialdir=str(LOGO_FOLDER),
                                            filetypes=[('Spiel-Logos','t*.png'),('PNG','*.png')])
            if not path:return False
        path=Path(path);match=re.fullmatch(r't(\d+)\.png',path.name)
        if not match or path.resolve().parent!=LOGO_FOLDER.resolve():
            messagebox.showerror('Vereinswappen',
                'Bitte ein Logo aus teamlogos/png mit dem Namen t<Nummer>.png wählen.\n\n'
                'Der Save speichert nur die Logo-Nummer, kein Bild. Eigene Bilder kann das Spiel daher nicht anzeigen. '
                'Creation-Zone-Logos (cz…) sind noch nicht zugeordnet.',parent=self.app.root)
            return False
        number=str(int(match[1]))
        old=(self.variables['crest_art'].get(),self.variables['crest_render'].get())
        # 08.11.2026: replacing an own Creation-Zone crest (render >= 10000) loses it for good, and probe J2
        # confirmed that the game then resets the team's colours and jerseys (see row_warning).
        if old[1].strip().isdecimal() and int(old[1])>=10000 and not messagebox.askyesno('Eigenes Wappen ersetzen?',
                'Dieses Team hat ein eigenes Creation-Zone-Wappen. Wird es durch ein Spiel-Logo ersetzt, kann das '
                'eigene Wappen im Editor nicht wiederhergestellt werden (außer über „Zurücksetzen“ vor dem Speichern).\n\n'
                'Im Spiel bestätigt: Das Spiel setzt dann auch Teamfarben und Trikots dieses Teams zurück.\n\n'
                'Trotzdem ersetzen?',icon='warning',default='no',parent=self.app.root):
            return False
        self.variables['crest_art'].set(number);self.variables['crest_render'].set(number)
        if not self.stage():
            self.variables['crest_art'].set(old[0]);self.variables['crest_render'].set(old[1]);self.show_crest()
            return False
        return True

    def populate(self):
        if self.current is None or not self.available():return
        doc=self.app.document;team=self.current;r=doc.team_records[team];values=doc.team_values(team)
        self.title.set(doc.team_filter_label(team))
        self.row_warning.set('Achtung (im Spiel bestätigt): Eine Änderung von Kommentator oder Wappen setzt bei diesem '
                             'erstellten Team im Spiel die Teamfarben und Trikots zurück.' if r.custom else '')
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
        farm,source,groups=organisation(doc,team)
        counts=' · '.join(f'{self.tab_titles[k]}: {len(rows)}' for k,rows in groups.items())
        self.summary.set((f'Farmteam: {doc.team_name(farm)} · {source}\n' if farm is not None else '')+counts)
        self.note.set('Name, Stadt, Spitzname und Abkürzung sind getrennt. Play-by-Play-Vorlagen benötigen einen Spieltest. '
                      'Arena- und Trikotgestaltung bleiben im Editor des Spiels während der Preseason.' if r.custom else
                      'Die Identitätsbearbeitung ist zunächst für die erstellten Teams freigegeben.')
        for key,tree in self.tables.items():
            tree.delete(*tree.get_children())
            for offset in sorted(groups[key],key=lambda o:doc.player(o).full_name.casefold()):
                p=doc.player(offset);v=doc.values(offset);current,owner=doc.team_ids(offset)
                draft=(doc.team_name(v['draft_team']) if v['draft_team'] in doc.franchise_teams
                       else TEAMS.get(v['draft_team'],{}).get('name','Keine Angabe'))
                tree.insert('','end',iid=str(offset),values=(p.full_name,POSITIONS.get(v['position'],'?'),v['active_overall'],
                            doc.team_name(current),doc.team_name(owner),v['term'],f"{v['salary']:,}".replace(',','.'),draft))
            self.tabs.tab(tree.master,text=f'{self.tab_titles[key]} ({len(groups[key])})')
            if key in self.sorts:self.sort_table(key,self.sorts[key][0],toggle=False)
        self.staff_section.show(team)
        self.strategy_section.show(team)
        self.set_busy(self.app.busy)

    def stage(self):
        if self.current is None or self.baseline is None or not self.available():return True
        changed={key:var.get() for key,var in self.variables.items() if var.get()!=self.baseline.get(key)}
        if not changed:return True
        try:
            values={key:self.audio_options[value] if key=='audio' else
                    int(value.strip()) if key in ('arena_budget','crest_art','crest_render') or key in FACILITY_FIELDS else value.strip()
                    for key,value in changed.items()}
            self.app.document.stage_team(self.current,values)
        except (ValueError,KeyError) as error:
            messagebox.showerror('Teamangaben prüfen',str(error),parent=self.app.root);return False
        self.populate();self.refresh_list();self.app.refresh_review()
        self.app.status.set('Teamänderungen vorgemerkt. Der Paar-Export übernimmt Spieler- und Teamänderungen.')
        return True

    def reset(self):
        if self.current is None or self.app.busy:return
        doc=self.app.document
        try:parent,farm=doc.roster_system(self.current)
        except ValueError:parent=farm=None
        doc.pending={key:value for key,value in doc.pending.items() if key[0]!=-self.current-1
                     and not (key[1]=='roster_team' and value in (parent,farm))}
        self.populate();self.refresh_list();self.app.refresh_review()

    def set_busy(self,busy):
        ready=self.available() and self.current is not None and not busy
        enabled=ready and self.app.document.team_records[self.current].custom
        for key,widget in self.inputs.items():widget.configure(state=('readonly' if key=='audio' else 'normal') if enabled else 'disabled')
        arena=self.app.document.arenas.get(self.current) if self.available() else None
        self.inputs['arena_budget'].configure(state='normal' if ready and arena is not None else 'disabled')
        for button in (self.stage_button,self.reset_button):button.configure(state='normal' if ready and (enabled or arena is not None) else 'disabled')
        if busy:self.close_cell_editor()
        self.staff_section.set_busy(busy or not ready)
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
            if done['closed']:return
            done['closed']=True;self.close_cell_editor()
            if commit:self.commit_facility(number,kind,value.get())
            table.focus_set()
        editor.bind('<Return>',lambda _:finish(True));editor.bind('<KP_Enter>',lambda _:finish(True))
        editor.bind('<Escape>',lambda _:finish(False));editor.bind('<FocusOut>',lambda _:finish(True))
        self.cell_editor=editor

    def close_cell_editor(self):
        if self.cell_editor is not None:
            editor,self.cell_editor=self.cell_editor,None
            editor.destroy()

    def commit_facility(self,number,kind,text):
        """Apply one facility value immediately (no separate staging step)."""
        if not self.facility_editable(number,kind):return False
        key=facility_key(number,kind);old=self.variables[key].get();text=text.strip()
        if text==old:return True
        low,high=level_limits(number) if kind=='level' else (0,100)
        if not text.isdigit() or not low<=int(text)<=high:
            messagebox.showerror('Wert prüfen',f'Bitte eine ganze Zahl von {low} bis {high} eingeben.',parent=self.app.root)
            return False
        self.variables[key].set(text)
        if self.stage():return True
        self.variables[key].set(old);return False

    def sort_table(self,key,column,toggle=True):
        tree=self.tables[key];previous=self.sorts.get(key)
        reverse=not previous[1] if toggle and previous and previous[0]==column else previous[1] if not toggle and previous else False
        self.sorts[key]=(column,reverse)
        def value(row):
            text=tree.set(row,column)
            return int(text.replace('.','')) if column in ('overall','term','salary') else text.casefold()
        for index,row in enumerate(sorted(tree.get_children(),key=value,reverse=reverse)):tree.move(row,'',index)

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
        if (offset,'roster_team') in self.app.document.pending:
            menu.add_command(label='Kaderwechsel zurücksetzen',command=lambda o=offset:self.undo_move(o))
        if menu.index('end') is not None:menu.add_separator()
        menu.add_command(label='Spieler öffnen',command=lambda:self.open_player(tree))
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()

    def refresh_roster_move(self,offset):
        self.populate();self.refresh_list();self.app.refresh_review();self.app.filter_players()
        for key,tree in self.tables.items():
            if tree.exists(str(offset)):
                self.tabs.select(tree.master);tree.selection_set(str(offset));tree.see(str(offset))
                break

    def move_player(self,offset,destination):
        if self.app.busy or destination not in [target for label,target in self.roster_actions(offset)]:return False
        if not self.stage():return False
        doc=self.app.document
        activating=doc.contract_status(offset)!=0 or doc.team_ids(offset)[1]==-1
        try:doc.stage_roster_move(offset,destination)
        except ValueError as error:
            messagebox.showerror('Kaderwechsel',str(error),parent=self.app.root);return False
        self.refresh_roster_move(offset)
        values=doc.values(offset)
        money=f"{values['salary']:,}".replace(',','.')
        contract=(f" Profivertrag: {values['term']} Jahre · {money} $ · "
                  f"{'Zweiweg' if values['contract_type'] else 'Einweg'}.") if activating else ''
        self.app.status.set(f'{doc.player(offset).full_name} → {doc.team_name(destination)} vorgemerkt.'
                            +contract+' Über Speichern als DATA/INDEX-Paar exportieren.')
        return True

    def undo_move(self,offset):
        if self.app.busy or not self.stage():return False
        try:self.app.document.reset_roster_move(offset)
        except ValueError as error:
            messagebox.showerror('Kaderwechsel',str(error),parent=self.app.root);return False
        self.refresh_roster_move(offset)
        self.app.status.set('Kaderwechsel zurückgesetzt.')
        return True
