"""Compact NHL27 forms with the game's attribute grouping and order."""
import tkinter as tk
from tkinter import ttk
from nhl27_fields import FORM_FIELDS,FIELD_MAP
from nhl27_relevance import LEVELS,relevance
from nhl27_commentary import TypeAhead
from nhl27_i18n import PlainVar

RATING_FIELDS=('position','secondary_position','player_type','potential','precision','fighting_tendency')   # above the attributes
# Info page of the own player, two columns of PRO_ROWS cells. Numbers: rows of the single column, None: one of RATING_FIELDS.
# Left the person, right the player; the draft stands below both.
PRO_ROWS=11
PRO_ORDER=(0,1,15,5,6,7,8,9,10,11,12, 2,3,4,None,None,None,None,None,None,13,14)
OWN_PLACES=dict(zip(RATING_FIELDS,(place for place,row in enumerate(PRO_ORDER) if row is None)))

SKATER_GROUPS = [
    ('Puckkontrolle',[('active_deking','Deking'),('active_hand_eye','Hand-Auge-Koord.'),('active_passing','Passen'),('active_puck_control','Puckkontrolle')]),
    ('Sinne',[('active_discipline','Disziplin'),('active_offensive_awareness','Off. Bewusstsein'),('active_poise','Fassung')]),
    ('Schuss',[('active_slap_shot_accuracy','Schlagschuss-Präz.'),('active_slap_shot_power','Schlagschuss-Kraft'),('active_wrist_shot_accuracy','Wristshot-Präzision'),('active_wrist_shot_power','Wristshot-Kraft')]),
    ('Verteidigung',[('active_defensive_awareness','Def. Bewusstsein'),('active_faceoffs','Bullys'),('active_shot_blocking','Schuss blocken'),('active_stick_checking','Schläger-Checking')]),
    ('Skating',[('active_acceleration','Beschleunigung'),('active_agility','Beweglichkeit'),('active_balance','Balance'),('active_endurance','Ausdauer'),('active_speed','Tempo')]),
    ('Physis',[('active_aggressiveness','Aggressivität'),('active_body_checking','Bodychecks'),('active_durability','Widerstandsfäh.'),('active_fighting_skill','Kampffähigkeit'),('active_strength','Stärke')]),
]
GOALIE_GROUPS = [
    ('Reflexe',[('active_fighting_skill','Winkel'),('active_balance','Breakaway'),('active_acceleration','Five Hole'),('active_durability','Handschuh hoch'),('active_deking','Handschuh tief'),('active_shot_blocking','Schläger hoch'),('active_slap_shot_accuracy','Schläger tief')]),
    ('Puckkontrolle',[('active_passing','Passen'),('active_poise','Fassung'),('active_faceoffs','Poke-Check'),('active_hand_eye','Puckspiel-Häufigkeit'),('active_offensive_awareness','Rebound-Kontrolle'),('active_puck_control','Erholung')]),
    ('Athletik',[('active_aggressiveness','Aggressivität'),('active_agility','Beweglichkeit'),('active_defensive_awareness','Widerstandsfäh.'),('active_endurance','Ausdauer'),('active_speed','Tempo'),('active_slap_shot_power','Übersicht')]),
]


class NHL27Forms:
    def __init__(self,app):
        self.app=app
        self.inputs={};self.attributes={};self.pages=[];self.old_children=[];self.canvases=[]
        self.legacy_inputs=dict(app.inputs)
        self.legacy_attributes=dict(app.attribute_widgets)
        self.legacy_birthday=app.birthday_entry
        self.legacy_birthday_grid=dict(app.birthday_grid)
        for field in FORM_FIELDS:
            if field.key not in app.variables:app.variables[field.key]=PlainVar() if field.kind=='place' else tk.StringVar()
        self.basic=self.page(app.root.nametowidget(app.legacy_tabs[0][0]))
        self.attribute_root=self.page(app.root.nametowidget(app.legacy_tabs[2][0]))
        self.basic.columnconfigure(1,weight=1)
        def basic_field(key,row):
            ttk.Label(self.basic,text=FIELD_MAP[key].label).grid(row=row,column=0,sticky='w',pady=5,padx=(0,12))
            widget=self.widget(key,self.basic)
            widget.grid(row=row,column=1,sticky='ew',pady=5)
        basic_field('first_name',0);basic_field('last_name',1)
        ttk.Label(self.basic,text='Teamzugehörigkeit').grid(row=2,column=0,sticky='w',pady=5,padx=(0,12))
        self.team=tk.StringVar()
        # Another club is a transfer (01.01.2027, user request: in both modes). Players who cannot be traded have nothing to choose.
        self.team_choice=ttk.Combobox(self.basic,textvariable=self.team,state='readonly',height=20)
        self.team_choice.grid(row=2,column=1,sticky='ew',pady=5)
        self.team_choice.bind('<<ComboboxSelected>>',app.club_chosen)
        ttk.Label(self.basic,text='Trikotnummer im Team').grid(row=3,column=0,sticky='w',pady=5,padx=(0,12))
        self.team_jersey=tk.StringVar()  # read-only: writing +0x176 has no in-game effect
        ttk.Entry(self.basic,textvariable=self.team_jersey,state='readonly').grid(row=3,column=1,sticky='ew',pady=5)
        basic_field('jersey',4);basic_field('nationality',5)
        ttk.Label(self.basic,text='Geburtstag (TT.MM.JJJJ)').grid(row=6,column=0,sticky='w',pady=5,padx=(0,12))
        self.birthday=ttk.Entry(self.basic,textvariable=app.birthday,width=30)
        self.birthday.grid(row=6,column=1,sticky='ew',pady=5)
        self.birthday_grid={k:v for k,v in self.birthday.grid_info().items() if k!='in'}
        self.widget('birth_year',self.basic)  # Backing value; only the full birthday is visible.
        basic_field('birthplace',7)
        for row,key in enumerate(('shoots','height','weight'),8):basic_field(key,row)
        for row,key in enumerate(('draft_year','draft_round','draft_pick','draft_team','commentary_name'),11):basic_field(key,row)
        self.name_search=TypeAhead(self.inputs['commentary_name'])
        self.name_note=ttk.Label(self.basic,foreground='#9db3c4',wraplength=620,justify='left',text=(
            'Kommentarname: Feld anklicken und Anfangsbuchstaben tippen springt zum Namen. ♪ = vom Kommentator aufgenommen, '
            '(♪) = nur in einzelnen Sätzen. Namen ohne Zeichen haben im Spiel keine Aufnahme (an den Spieldateien geprüft, '
            'nicht nachgehört).'))
        self.name_note.grid(row=16,column=0,columnspan=2,sticky='w',pady=(0,6))
        # The own player of Be a Pro: everything in two columns, together with the fields above the attributes (user 01.01.2027).
        # Widgets cannot move to another page, so these six exist twice; self.inputs names the ones in use (layout_info).
        self.own_labels=[];self.own_inputs={}
        for key in RATING_FIELDS:
            self.own_labels.append(ttk.Label(self.basic,text=FIELD_MAP[key].label))
            self.own_inputs[key]=self.widget(key,self.basic)
        self.own_inputs['position'].bind('<<ComboboxSelected>>',app.position_changed)
        self.two_columns=False
        meta=ttk.Frame(self.attribute_root)
        meta.grid(row=0,column=0,columnspan=3,sticky='ew',pady=(0,12))
        for col in range(3):
            self.attribute_root.columnconfigure(col,weight=1,uniform='attributes')
            meta.columnconfigure(col,weight=1,uniform='metadata')
        for row,keys in enumerate((('position','secondary_position','player_type'),('potential','precision','fighting_tendency'))):
            for col,key in enumerate(keys):
                field=FIELD_MAP[key]
                cell=ttk.Frame(meta,padding=(0,0,8,6));cell.grid(row=row,column=col,sticky='nw')
                ttk.Label(cell,text=field.label).pack(anchor='w',pady=(0,3))
                widget=self.widget(key,cell)
                widget.configure(width=20 if key=='potential' else 10 if 'position' in key else 22)
                widget.pack(anchor='w')
        self.inputs['position'].bind('<<ComboboxSelected>>',app.position_changed)
        self.list_inputs={key:self.inputs[key] for key in RATING_FIELDS}
        self.action_buttons=[]
        # User 18.12.2026: -/+ per attribute (step 1) and per block (whole group at once).
        ttk.Style(app.root).configure('Step.TButton',padding=(3,1),font=('Bahnschrift',11,'bold'))
        def step(parent,keys,delta):
            button=ttk.Button(parent,text='−' if delta<0 else '+',width=2,style='Step.TButton',takefocus=False,
                              command=lambda:app.step_attributes(keys() if callable(keys) else keys,delta))
            self.action_buttons.append(button)
            return button
        self.sections=[];self.section_titles=[];self.section_keys=[[] for _ in range(6)]
        for index in range(6):
            section=ttk.LabelFrame(self.attribute_root,padding=(8,5))
            header=ttk.Frame(self.attribute_root)  # created after the frame: a label widget must lie above it
            title=ttk.Label(header);title.pack(side='left',padx=(0,8))
            keys=lambda index=index:list(self.section_keys[index])
            step(header,keys,1).pack(side='right');step(header,keys,-1).pack(side='right',padx=(0,2))
            section.configure(labelwidget=header)
            self.sections.append(section);self.section_titles.append(title)
        self.steppers={}
        validator=(app.root.register(lambda text:text=='' or text.isascii() and text.isdecimal() and len(text)<=2),'%P')
        for field in FORM_FIELDS:
            if field.group!='Attribute':continue
            label=ttk.Label(self.attribute_root,text=field.label)
            widget=self.widget(field.key,self.attribute_root)
            widget.configure(width=3,justify='center',validate='key',validatecommand=validator)
            self.attributes[field.key]=(label,widget)
            self.steppers[field.key]=(step(self.attribute_root,[field.key],-1),step(self.attribute_root,[field.key],1))
        legend=ttk.Frame(self.attribute_root)
        legend.grid(row=3,column=0,columnspan=3,sticky='ew',pady=(4,4))
        style=ttk.Style(app.root)
        for index,(title,bg,fg) in enumerate(LEVELS):
            style.configure(f'Relevance{index}.TLabel',background=bg,foreground=fg,padding=(4,2))
            style.configure(f'Relevance{index}.TEntry',fieldbackground=bg,foreground=fg)
            style.map(f'Relevance{index}.TEntry',fieldbackground=[('!disabled',bg)],foreground=[('!disabled',fg)])
            ttk.Label(legend,text=title,style=f'Relevance{index}.TLabel').pack(side='left',padx=(0,5))
        self.relevance_note=tk.StringVar()
        ttk.Label(self.attribute_root,textvariable=self.relevance_note,wraplength=650).grid(row=4,column=0,columnspan=3,sticky='w',pady=(0,8))
        actions=ttk.Frame(self.attribute_root)
        actions.grid(row=5,column=0,columnspan=3,sticky='ew',pady=(4,8))
        self.bulk_value=tk.StringVar(value='85')
        self.random_min=tk.StringVar(value='36');self.random_max=tk.StringVar(value='99')
        self.target_overall=tk.StringVar(value='81');self.skating_gap=tk.StringVar(value='8')
        def action(row,title,mode):
            button=ttk.Button(actions,text=title,command=lambda:app.bulk_attributes(mode))
            button.grid(row=row,column=0,sticky='ew',pady=3,padx=(0,10))
            self.action_buttons.append(button)
        action(0,'Alle Attribute auf Wert …','all')
        ttk.Entry(actions,textvariable=self.bulk_value,width=4,justify='center').grid(row=0,column=1,sticky='w')
        action(1,'Alle Attribute zufällig','random')
        limits=ttk.Frame(actions);limits.grid(row=1,column=1,sticky='w')
        ttk.Entry(limits,textvariable=self.random_min,width=4,justify='center').pack(side='left')
        ttk.Label(limits,text=' bis ').pack(side='left')
        ttk.Entry(limits,textvariable=self.random_max,width=4,justify='center').pack(side='left')
        action(2,'Ziel-GES zufällig erzeugen','target')
        target=ttk.Frame(actions);target.grid(row=2,column=1,sticky='w')
        ttk.Label(target,text='GES ').pack(side='left')
        ttk.Entry(target,textvariable=self.target_overall,width=4,justify='center').pack(side='left')
        ttk.Label(target,text=' · Skating-Spanne ').pack(side='left')
        ttk.Entry(target,textvariable=self.skating_gap,width=4,justify='center').pack(side='left')
        ttk.Label(actions,text='Attribute: 36–99 · Ziel-GES: 0–99 nach NHL25-Modell.\n'
                  'Skating-Spanne = höchster minus niedrigster Wert innerhalb der Skating-Gruppe.',
                  wraplength=620).grid(row=3,column=0,columnspan=2,sticky='w',pady=4)
        ttk.Label(actions,text='− / + neben einem Attribut ändert es um 1, neben dem Blocknamen den ganzen Block (Grenzen 0–99).',
                  wraplength=620).grid(row=4,column=0,columnspan=2,sticky='w',pady=(0,4))
        # Contract controls remain in the existing contract tab.
        for key in ('salary','term','contract_type'):self.inputs[key]=self.legacy_inputs[key]
        for wrapper in self.pages:
            stack=[wrapper]
            while stack:
                widget=stack.pop();stack.extend(widget.winfo_children())
                widget.bind('<MouseWheel>',self.mousewheel)
                widget.bind('<Button-4>',self.mousewheel)
                widget.bind('<Button-5>',self.mousewheel)

    def page(self,parent):
        saved=[(w,dict(w.pack_info())) for w in parent.winfo_children() if w.winfo_manager()=='pack']
        wrapper=ttk.Frame(parent)
        canvas=tk.Canvas(wrapper,bg='#13283a',highlightthickness=0)
        bar=ttk.Scrollbar(wrapper,orient='vertical',command=canvas.yview)
        bar.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        canvas.configure(yscrollcommand=bar.set)
        content=ttk.Frame(canvas,padding=12)
        item=canvas.create_window((0,0),window=content,anchor='nw')
        content.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(item,width=e.width))
        self.pages.append(wrapper);self.old_children.append(saved)
        self.canvases.append(canvas)
        return content

    def mousewheel(self,event):
        for wrapper,canvas in zip(self.pages,self.canvases):
            widget=event.widget
            while widget is not None and widget!=wrapper:widget=getattr(widget,'master',None)
            if widget==wrapper:
                if canvas.yview()!=(0.0,1.0):
                    delta=(-1 if event.num==4 else 1) if getattr(event,'num',None) in (4,5) else -int(event.delta/120) or (-1 if event.delta>0 else 1)
                    canvas.yview_scroll(delta,'units')
                return 'break'

    def update_relevance(self):
        app=self.app
        if not app.is_nhl27 or app.current is None:return {}
        try:
            primary=app.combo_values['position'][app.variables['position'].get()]
            kind=app.combo_values['player_type'][app.variables['player_type'].get()]
        except KeyError:return {}
        levels,note=relevance(primary,kind)
        self.relevance_note.set(note)
        for key,(label,entry) in self.attributes.items():
            level=levels.get(key)
            label.configure(style=f'Relevance{level}.TLabel' if level is not None else 'TLabel')
            entry.configure(style=f'Relevance{level}.TEntry' if level is not None else 'TEntry')
        return levels

    def widget(self,key,parent):
        field=FIELD_MAP[key]
        combo=field.choices is not None or key in ('potential','commentary_name')
        widget=(ttk.Combobox(parent,textvariable=self.app.variables[key],state='readonly',width=32)
                if combo else ttk.Entry(parent,textvariable=self.app.variables[key],width=32))
        self.inputs[key]=widget
        return widget

    def activate(self,enabled):
        for wrapper,saved in zip(self.pages,self.old_children):
            if enabled:
                for widget,info in saved:widget.pack_forget()
                wrapper.pack(fill='both',expand=True)
            else:
                wrapper.pack_forget()
                for widget,info in saved:widget.pack(**{k:v for k,v in info.items() if k!='in'})
        app=self.app
        app.inputs=self.inputs if enabled else self.legacy_inputs
        app.attribute_widgets=self.attributes if enabled else self.legacy_attributes
        app.birthday_entry=self.birthday if enabled else self.legacy_birthday
        app.birthday_grid=self.birthday_grid if enabled else self.legacy_birthday_grid

    def layout_info(self,own):
        """own: the player of a Be a Pro career, with two columns and the position; otherwise one column."""
        if own==self.two_columns:return
        self.two_columns=own
        places={row:(place%PRO_ROWS,place//PRO_ROWS*2) for place,row in enumerate(PRO_ORDER) if row is not None}
        if not own:places={place:(row,0) for row,place in places.items()}
        # Whole cells move, with whatever else stands in them.
        moves=[(widget,target[0],target[1]+side) for source,target in places.items() for side in (0,1)
               for widget in self.basic.grid_slaves(*((source,side) if own else (source[0],source[1]+side)))]
        for widget,row,column in moves:widget.grid_configure(row=row,column=column)
        for label,(key,widget) in zip(self.own_labels,self.own_inputs.items()):
            if own:
                row,column=divmod(OWN_PLACES[key],PRO_ROWS)[::-1]
                label.grid(row=row,column=column*2,sticky='w',pady=5,padx=(0,12))
                widget.grid(row=row,column=column*2+1,sticky='ew',pady=5)
            else:label.grid_remove();widget.grid_remove()
        for column in (2,3):
            self.basic.columnconfigure(column,weight=column-2 if own else 0,uniform='info' if own and column==3 else '')
        self.basic.columnconfigure(1,uniform='info' if own else '')
        for row in range(PRO_ROWS):
            for widget in self.basic.grid_slaves(row,2):widget.grid_configure(padx=(32,12))
            for widget in self.basic.grid_slaves(row,0):widget.grid_configure(padx=(0,12))
        self.name_note.grid_configure(columnspan=4 if own else 2)
        self.name_note.configure(wraplength=1000 if own else 620)
        self.birthday_grid.update({k:v for k,v in self.birthday.grid_info().items() if k!='in'})
        self.inputs.update(self.own_inputs if own else self.list_inputs)

    def layout_attributes(self,goalie):
        for key,(label,widget) in self.attributes.items():
            label.grid_remove();widget.grid_remove()
            for button in self.steppers[key]:button.grid_remove()
        for section in self.sections:section.grid_remove()
        groups=GOALIE_GROUPS if goalie else SKATER_GROUPS
        for index,(title,fields) in enumerate(groups):
            section=self.sections[index]
            self.section_titles[index].configure(text=title)
            self.section_keys[index]=[key for key,_ in fields]
            section.grid(row=1+index//3,column=index%3,sticky='new',padx=(0,8),pady=(0,10))
            section.columnconfigure(0,weight=1)
            for row,(key,title) in enumerate(fields):
                label,widget=self.attributes[key]
                minus,plus=self.steppers[key]
                label.configure(text=title)
                label.grid(in_=section,row=row,column=0,sticky='w',pady=4,padx=0)
                minus.grid(in_=section,row=row,column=1,sticky='e',pady=4,padx=(6,2))
                widget.grid(in_=section,row=row,column=2,sticky='e',pady=4)
                plus.grid(in_=section,row=row,column=3,sticky='e',pady=4,padx=(2,0))
