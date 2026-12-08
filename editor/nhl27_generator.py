"""Generate varied role-oriented ratings with an exact score from the supplied model."""
import random
from nhl27_fields import POSITION_GROUP
from nhl27_ratings import calculate,model_for,SKATER_ATTRIBUTES,GOALIE_ATTRIBUTES
from nhl27_relevance import relevance

SKATING=('active_acceleration','active_agility','active_balance','active_endurance','active_speed')


def generate(primary,kind,target,skating_gap=8,rng=None):
    if type(target) is not int or not 0<=target<=99:
        raise ValueError('Ziel-GES: ganze Zahl von 0 bis 99 eingeben.')
    if type(skating_gap) is not int or not 0<=skating_gap<=63:
        raise ValueError('Skating-Spanne: ganze Zahl von 0 bis 63 eingeben.')
    group=POSITION_GROUP.get(primary)
    code=model_for(group,kind)
    if code is None:
        raise ValueError('Für diesen Spielertyp ist noch keine GES-Formel verfügbar.')
    rng=rng or random.Random()
    keys=list((GOALIE_ATTRIBUTES if group==4 else SKATER_ATTRIBUTES).values())
    levels,_=relevance(primary,kind)
    offsets={key:6-3*levels[key]+rng.randint(-5,5) for key in keys}
    skating=[key for key in SKATING if key in keys]
    # A common centre plus bounded offsets keeps even extreme random rolls coherent.
    centre=round(sum(offsets[key] for key in skating)/len(skating))
    jitter={key:rng.randint(0,skating_gap) for key in skating}
    for key in skating:offsets[key]=centre+jitter[key]-skating_gap//2

    def ratings(base):return {key:max(36,min(99,base+offsets[key])) for key in keys}
    def score(values):return calculate(group,kind,values)[0]
    low,high=-64,164
    while high-low>1:
        mid=(low+high)//2
        value=score(ratings(mid))
        if value==target:return ratings(mid),code
        if value<target:low=mid
        else:high=mid
    values=ratings(low);ceiling=ratings(high)
    # A one-point attribute step contributes less than one GES point. For a
    # zero skating span, the skating values move together as one bounded group.
    while values!=ceiling:
        moves=[]
        for key in keys:
            if values[key]>=ceiling[key]:continue
            if skating_gap==0 and key in skating:
                if key!=skating[0]:continue
                move=[item for item in skating if values[item]<ceiling[item]]
            else:move=[key]
            proposed=dict(values)
            for item in move:proposed[item]+=1
            spread=max(proposed[k] for k in skating)-min(proposed[k] for k in skating)
            if spread<=skating_gap:moves.append(proposed)
        rng.shuffle(moves)
        for proposed in moves:
            value=score(proposed)
            if value==target:return proposed,code
            if value<target:
                values=proposed
                break
        else:
            raise ValueError('Diese Ziel-GES konnte mit der gewählten Skating-Spanne nicht erzeugt werden.')
    if score(values)==target:return values,code
    raise ValueError('Ziel-GES mit diesen Vorgaben nicht erreichbar.')
