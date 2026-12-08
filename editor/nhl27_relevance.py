"""Attribute colour guidance from the fitted native NHL27 overall formulas (nhl27_ratings.FITTED)."""
from nhl27_fields import POSITION_GROUP
from nhl27_ratings import FITTED,APPROXIMATE,SKATER_ATTRIBUTES,GOALIE_ATTRIBUTES,model_for

# From strongest green to blue. Low weight does not mean no gameplay effect.
LEVELS=[('Sehr relevant','#219653','#ffffff'),('Relevant','#b8e49b','#173b23'),
        ('Mittel','#ffe28a','#493a09'),('Gering','#b9e0f5','#174760'),
        ('Sehr gering','#85b6ed','#183d65')]


def relevance(primary,kind):
    group=POSITION_GROUP.get(primary)
    code=model_for(group,kind)
    if code is None:return {},'Bitte passenden Spielertyp auswählen.'
    mapping=GOALIE_ATTRIBUTES if group==4 else SKATER_ATTRIBUTES
    weights={key:FITTED[code]['weights'].get(key,0.0) for key in mapping.values()}
    maximum=max(weights.values())
    # Position-specific orientation for centres; this does not alter the GES formula.
    if group!=4 and primary==0:
        weights['active_faceoffs']=max(weights['active_faceoffs'],maximum*.4)
    maximum=max(weights.values())
    levels={key:next((i for i,threshold in enumerate((.65,.35,.18,.08)) if weight/maximum>=threshold),4)
            for key,weight in weights.items()}
    note=(f'Näherung mit Formel {code}' if (group,kind) in APPROXIMATE else f'NHL27-Formel {code}')
    return levels,note+' · aus Spielständen zurückgerechnet (Spielbestätigung offen).'
