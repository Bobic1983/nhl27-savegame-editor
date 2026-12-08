"""Combined player-list filters; values follow staged edits."""
import tkinter as tk
from tkinter import ttk
from nhl27_teams import TEAMS,team_filter_label,team_filter_sort_key

FILTERS=(('nation','Nationalität'),('team','Aktuelle Mannschaft'),('pro_team','Pro-Team'),
         ('position','Position'),('player_type','Spielertyp'),('draft_year','Draftjahr'))


TEAL='#007c80';TEAL_LIGHT='#d2eeed';TAB_BLUE='#dde5eb';INK='#243449'


def filter_styles(widget):
    """Dropdowns in the colours of the section tabs: white field, teal arrow, active filter in light teal.
    (The clam theme paints read-only comboboxes grey, so they looked disabled.)"""
    style=ttk.Style(widget)
    for name,field in (('Filter.TCombobox','white'),('ActiveFilter.TCombobox',TEAL_LIGHT)):
        style.configure(name,fieldbackground=field,background=TAB_BLUE,foreground=INK,arrowcolor=TEAL,
                        bordercolor='#9fb4c4',lightcolor=field,darkcolor='#c9d4dc',padding=(5,2))
        style.map(name,fieldbackground=[('disabled','#e4e9ec'),('readonly',field)],
                  foreground=[('disabled','#9aa8b0'),('readonly',INK)],
                  background=[('disabled','#e4e9ec'),('pressed',TEAL),('active',TEAL_LIGHT),('readonly',TAB_BLUE)],
                  arrowcolor=[('disabled','#9aa8b0'),('pressed','white')],
                  bordercolor=[('focus',TEAL),('hover',TEAL)],
                  selectbackground=[('readonly',field)],selectforeground=[('readonly',INK)])
    style.configure('Filter.TLabel',foreground=INK)
    widget.option_add('*TCombobox*Listbox.selectBackground',TEAL)
    widget.option_add('*TCombobox*Listbox.selectForeground','white')


class PlayerFilters:
    def __init__(self,app):
        self.app=app
        self.frame=ttk.LabelFrame(app.players.master.master,text='Filter',padding=(7,4))
        filter_styles(self.frame)
        self.variables={};self.inputs={}
        for index,(key,title) in enumerate(FILTERS):
            cell=ttk.Frame(self.frame)
            cell.grid(row=index//2,column=index%2,sticky='ew',padx=(0,7),pady=2)
            self.frame.columnconfigure(index%2,weight=1,uniform='filters')
            ttk.Label(cell,text=title,style='Filter.TLabel').pack(anchor='w')
            variable=tk.StringVar(value='Alle')
            entry=ttk.Combobox(cell,textvariable=variable,values=['Alle'],state='readonly',style='Filter.TCombobox',
                               width=22 if key in ('team','pro_team') else 16,height=20)
            entry.pack(fill='x')
            entry.bind('<<ComboboxSelected>>',app.filter_players)
            # An active filter (not "Alle") is tinted light teal, so it is visible at a glance.
            variable.trace_add('write',lambda *_,v=variable,e=entry:
                               e.configure(style='Filter.TCombobox' if v.get()=='Alle' else 'ActiveFilter.TCombobox'))
            self.variables[key]=variable;self.inputs[key]=entry
        self.reset_button=ttk.Button(self.frame,text='Filter zurücksetzen',command=self.reset)
        self.reset_button.grid(row=3,column=0,columnspan=2,sticky='w',pady=(5,3))

    def activate(self,enabled):
        for variable in self.variables.values():variable.set('Alle')
        if enabled:self.frame.pack(fill='x',before=self.app.players.master,pady=(0,8))
        else:self.frame.pack_forget()

    def metadata(self,doc,offset):
        def value(key):return doc.pending.get((offset,key),doc.original(offset,key))
        team,pro=doc.team_ids(offset)
        nation=value('nationality');primary=value('position');kind=value('player_type')
        countries=doc.field_for(offset,'nationality').choices
        positions=doc.field_for(offset,'position').choices
        types=doc.field_for(offset,'player_type').choices
        year=value('draft_year')
        return dict(nation=countries.get(nation,f'Unbekannt [{nation}]'),
                    team=doc.team_filter_label(team),pro_team=doc.team_filter_label(pro),
                    position=positions.get(primary,f'Unbekannt [{primary}]'),
                    player_type=types.get(kind,f'Unbekannt [{kind}]')+(' (G)' if doc.position(offset)==4 else ''),
                    draft_year='Keine Angabe' if year==2155 else str(year))

    def matches(self,metadata):
        return all(var.get()=='Alle' or var.get()==metadata[key] for key,var in self.variables.items())

    def update_options(self,rows):
        for key,_ in FILTERS:
            options={row[key] for row in rows}
            if key in ('team','pro_team'):
                doc=self.app.document
                options.update(team_filter_label(team,entry['name']) for team,entry in TEAMS.items())
                options.update(doc.team_filter_label(team) for team in doc.team_records.keys() | doc.franchise_teams.keys())
            selected=self.variables[key].get()
            if selected!='Alle':options.add(selected)
            if key=='draft_year':
                options=sorted(options,key=lambda year:int(year) if year.isdecimal() else 0,reverse=True)
            elif key in ('team','pro_team'):
                options=sorted(options,key=team_filter_sort_key)
            else:options=sorted(options,key=str.casefold)
            self.inputs[key].configure(values=['Alle',*options])

    def set_busy(self,busy):
        for entry in self.inputs.values():entry.configure(state='disabled' if busy else 'readonly')
        self.reset_button.configure(state='disabled' if busy else 'normal')

    def reset(self):
        if self.app.busy:return
        for variable in self.variables.values():variable.set('Alle')
        self.app.filter_players()
