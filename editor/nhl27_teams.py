import json
from pathlib import Path
import re
import struct
import unicodedata

TEAMS = {int(k):v for k,v in json.loads(Path(__file__).with_name('teams.json').read_text(encoding='utf-8')).items()}

LEAGUES={0:'NHL',1:'AHL',2:'SHL',3:'Liiga',4:'DEL',5:'Extraliga',6:'National League',
         7:'ICE Hockey League',8:'HockeyAllsvenskan',9:'Champions Hockey League',
         10:'Nationalteams',11:'OHL',12:'QMJHL',13:'WHL',14:'Top Prospects',15:'ECHL',
         20:'Spengler Cup',21:'Alumni',22:'All-Time',24:'U20-Nationalteams',27:'PWHL'}


def team_filter_label(team,name):
    if team<0:return 'Ohne Team'
    league=TEAMS.get(team,{}).get('league')
    label=LEAGUES.get(league,f'Liga {league}') if league is not None else 'Weitere Teams'
    return f'{label} · {name}'


def team_filter_sort_key(label):
    league,separator,name=label.partition(' · ')
    if not separator:return (5,'',label.casefold())
    priority={'NHL':0,'AHL':1,'ECHL':2}.get(league,4 if league=='Weitere Teams' else 3)
    def alphabetical(text):
        return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
    return priority,alphabetical(league),alphabetical(name)

def save_team_names(stream):
    """Read the save's 40/40/40-byte team-name records followed by ID/year."""
    from nhl27_profile import padded_text
    found = {}
    for match in re.finditer(rb'[^\x00\r\n]{1,39}\x00',stream):
        p=match.start()
        if p<80 or p+48>len(stream):continue
        abbreviation=padded_text(stream,p-80,40)
        city=padded_text(stream,p-40,40)
        nickname=padded_text(stream,p,40)
        if not abbreviation or not city or not nickname or not re.fullmatch('[A-Z0-9]{2,5}',abbreviation):continue
        team,year=struct.unpack_from('<II',stream,p+40)
        if not 0<=team<256 or not 1900<=year<=2200:continue
        city=city.lstrip('$')
        if city.isupper():city=city.title()
        found[team]=f'{city} {nickname}'
    return found
