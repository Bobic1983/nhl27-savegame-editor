"""Native franchise team identities and read-only organisation membership."""
from collections import Counter
from dataclasses import dataclass
import re
import struct
import nhl27_logos as logos
from nhl27_teams import TEAMS

STRIDE=504
AUDIO_BIT=0x19D*8+7
# Widths follow the native RGbs field table (oazN 12, bWwG/lOnr 15, buDa/mCXg 10 bits).
# Created teams store play-by-play names >= 2000 (Quebec 2331); 11 bits misread 2331 as 283.
AUDIO_WIDTH=12
# audioid2 (MSly, 12 bit, rangelow -1: stored = value + 1) = city audio (Quebec 1265, Gatineau 1470).
# The alumni Nordiques carry 633 in both fields; probe C2 (both 633) game-confirmed 27.11.2026.
CITY_AUDIO_BIT=0x1E7*8+3
CITY_AUDIO_WIDTH=12
# Presentation art ids (126 of 127 stock teams match the team database).
ART_BIT=0x194*8+3
RENDER_ART_BIT=0x1D0*8+4
ART_WIDTH=15
# logostyle1/logostyle2 (11 bit): Creation Zone logos of a created team, main and second logo; 0 for all teams of the game.
# Quebec 70 (igloo), Gatineau 82, 1096 after the edits L2/L3 (game-confirmed 23./24.12.2026). See nhl27_logos.
LOGO_BIT=0x192*8+4
LOGO2_BIT=0x1E1*8+2
LOGO_WIDTH=11


def bits(data,offset,width):
    return (int.from_bytes(data,'little')>>offset)&((1<<width)-1)


def set_bits(data,offset,width,value):
    raw=int.from_bytes(data,'little');mask=((1<<width)-1)<<offset
    return ((raw&~mask)|(value<<offset)).to_bytes(len(data),'little')


def text(data,start,size):
    raw=data[start:start+size]
    value,sep,padding=raw.partition(b'\0')
    if len(raw)!=size or not sep or any(padding):return None
    try:result=value.decode('utf-8')
    except UnicodeDecodeError:return None
    return result if result and all(c.isprintable() for c in result) else None


def encode_text(value,size,label):
    if not isinstance(value,str) or not value.strip() or not all(c.isprintable() for c in value):
        raise ValueError(f'{label}: druckbaren Text eingeben.')
    raw=value.encode('utf-8')
    if len(raw)>=size:raise ValueError(f'{label}: maximal {size-1} UTF-8-Bytes.')
    return raw.ljust(size,b'\0')


@dataclass(frozen=True)
class TeamRecord:
    id:int
    world_id:int
    offset:int
    city:str
    nickname:str
    name:str
    abbreviation:str
    league:int|None
    audio:int
    custom:bool
    short_name:str
    art:int=0
    render_art:int=0
    city_audio:int=-1
    logo:int=0
    logo2:int=0


def read_team_records(stream,overrides):
    # Existing NHL identity slots stay stable when expansion clubs are appended.
    bases=Counter()
    for team,entry in TEAMS.items():
        if not 0<=team<32:continue
        needle=entry['name'].encode('utf-8')+b'\0'
        start=0
        while (at:=stream.find(needle,start))>=0:
            start=at+1;base=at-0xFB-team*STRIDE
            if base>=0:bases[base]+=1
    if not bases:return {}
    base,count=bases.most_common(1)[0]
    if count<8:return {}
    result={}
    for team in range(512):
        at=base+team*STRIDE;row=stream[at:at+STRIDE]
        if len(row)!=STRIDE:break
        if struct.unpack_from('<I',row,0x132)[0]!=team:break
        if bits(row,0x1AE*8+2,10)!=team:break
        city=text(row,0,40);name=text(row,0xFB,40);nickname=text(row,0x154,40)
        abbreviation=text(row,0x123,8)
        if not all((city,name,nickname,abbreviation)):break
        world=bits(row,0x1B8*8+5,10)
        custom=team in overrides or city.startswith('$') or world==483
        city=city.lstrip('$')
        if city.isupper():city=city.title()
        league=TEAMS.get(world,{}).get('league')
        if team in overrides:league=0
        if world==483:league=1  # User-confirmed created Gatineau Aces farm club.
        display=overrides.get(team,f'{city} {nickname}' if custom else name)
        result[team]=TeamRecord(team,world,at,city,nickname,display,abbreviation,league,
                               bits(row,AUDIO_BIT,AUDIO_WIDTH),custom,name,
                               bits(row,ART_BIT,ART_WIDTH),bits(row,RENDER_ART_BIT,ART_WIDTH),
                               bits(row,CITY_AUDIO_BIT,CITY_AUDIO_WIDTH)-1,
                               bits(row,LOGO_BIT,LOGO_WIDTH),bits(row,LOGO2_BIT,LOGO_WIDTH))
    return result if len(result)>=32 else {}


def name_header(stream,team):
    for m in re.finditer(rb'[^\x00\r\n]{1,39}\x00',stream):
        at=m.start()
        if at<80 or at+48>len(stream):continue
        if struct.unpack_from('<I',stream,at+40)[0]!=team:continue
        year=struct.unpack_from('<I',stream,at+44)[0]
        if not 1900<=year<=2200:continue
        a,c,n=(text(stream,at-80,40),text(stream,at-40,40),text(stream,at,40))
        if a and c and n and re.fullmatch('[A-Z0-9]{2,5}',a):return at-80
    return None


def club_records(doc):
    return doc.team_records or getattr(doc,'clubs',{})        # Be a Pro has its own list


def farm_link(doc,parent):
    clubs=club_records(doc);record=clubs.get(parent)
    if not record:return None,''
    if record.world_id==400:
        farms=[r.id for r in clubs.values() if r.world_id==483]
        if len(farms)==1:return farms[0],'Vom Nutzer bestätigt'
    counts=Counter()
    for p in doc.players.values():
        current,owner=doc.team_ids(p.offset)
        if owner==parent and current!=parent and doc.team_league(current)==1:
            counts[current]+=1
    if len(counts)==1 and counts.most_common(1)[0][1]>=5:
        return counts.most_common(1)[0][0],'Aus gespeicherten Spielerzuordnungen'
    return None,''


def organisation(doc,parent):
    farm,source=farm_link(doc,parent)
    result={'pro':[],'farm':[],'rights':[]}
    if doc.be_a_pro and doc.team_league(parent) not in (0,1):       # juniors have no contract, players of national teams belong to a club
        from nhl27_rosters import squads
        squad=squads(doc).get(parent,())
        result['pro']=[o for o in doc.players if struct.unpack_from('<H',doc.stream,o+0x8C)[0] in squad]
        return farm,source,result
    for p in doc.players.values():
        current,owner=doc.team_ids(p.offset)
        registered=doc.registered_team(p.offset)
        active=doc.contract_status(p.offset)!=1
        if active and registered==parent:result['pro'].append(p.offset)
        elif active and farm is not None and registered==farm:result['farm'].append(p.offset)
        elif owner==parent:result['rights'].append(p.offset)
    return farm,source,result


def crest_info(art,render,logo,images):
    """Read-only crest lookup: ((kind, number) for nhl27_gamefiles.Images or None, explanation).

    Stock crests store the same game logo number twice (art and render). Created teams store a rendered crest
    (render >= 10000); their Creation Zone logo is a field of its own.
    """
    if render>=10000:
        picture=logos.picture(logo)     # the save counts some logos differently from the pictures
        text=f'Eigenes Wappen (Creation Zone) · Logo-Nr. {logo}'
        return ('logo',picture) if images.has('logo',picture) else None,text+(f'\n{logos.name(logo)}' if logo in logos.LOGOS else '')
    if images.has('team',art):return ('team',art),f'Wappen aus den Spieldaten · Logo-Nr. {art}'
    return None,f'Kein Bild zu Logo-Nr. {art}.'
