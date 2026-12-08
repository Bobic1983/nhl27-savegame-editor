"""Overall (GES): fitted native NHL27 formulas (calculate) plus the user-supplied NHL25 calculator (calculate_workbook)."""
from fractions import Fraction
import json
from pathlib import Path

DATA = json.loads(Path(__file__).with_name('ratings_models.json').read_text(encoding='utf-8'))
MODELS = DATA['models']
LOOKUPS = {code:{name:{int(n):Fraction(v) for n,v in table.items()} for name,table in model['lookup'].items()}
           for code,model in MODELS.items()}

SKATER_ATTRIBUTES = {
    'Deking':'active_deking','Hand-Eye':'active_hand_eye','Passing':'active_passing',
    'Puck Control':'active_puck_control','Discipline':'active_discipline','Offensive Awareness':'active_offensive_awareness',
    'Poise':'active_poise','Slap Shot Accuracy':'active_slap_shot_accuracy','Slap Shot Power':'active_slap_shot_power',
    'Wrist Shot Accuracy':'active_wrist_shot_accuracy','Wrist Shot Power':'active_wrist_shot_power',
    'Defensive Awareness':'active_defensive_awareness','Faceoffs':'active_faceoffs','Shot Blocking':'active_shot_blocking',
    'Stick Checking':'active_stick_checking','Acceleration':'active_acceleration','Agility':'active_agility',
    'Balance':'active_balance','Endurance':'active_endurance','Speed':'active_speed','Aggressiveness':'active_aggressiveness',
    'Body Checking':'active_body_checking','Durability':'active_durability','Fighting Skill':'active_fighting_skill','Strength':'active_strength',
}
# The UI reuses existing field keys while displaying position-specific labels.
GOALIE_ATTRIBUTES = {
    'Glove Low':'active_deking','Glove High':'active_durability','Stick Low':'active_slap_shot_accuracy',
    'Stick High':'active_shot_blocking','Five Hole':'active_acceleration','Speed':'active_speed','Agility':'active_agility',
    'Poke Check':'active_faceoffs','Endurance':'active_endurance','Breakaway':'active_balance',
    'Rebound Control':'active_offensive_awareness','Recover':'active_puck_control','Poise':'active_poise',
    'Passing':'active_passing','Angles':'active_fighting_skill','Puck Playing Frequency':'active_hand_eye',
    'Aggressiveness':'active_aggressiveness','Durability':'active_defensive_awareness','Vision':'active_slap_shot_power',
}
GOALIE_FIELDS = {
    'active_deking':('Fanghand tief',0x21E), 'active_durability':('Fanghand hoch',0x21D),
    'active_slap_shot_accuracy':('Stock tief',0x226), 'active_shot_blocking':('Stock hoch',0x225),
    'active_acceleration':('Zwischen den Beinen',0x21A), 'active_speed':('Geschwindigkeit',0x1C7),
    'active_agility':('Beweglichkeit',0x1BF), 'active_faceoffs':('Pokecheck',0x220),
    'active_endurance':('Ausdauer',0x1C1), 'active_balance':('Alleingänge',0x21B),
    'active_offensive_awareness':('Abprallkontrolle',0x223), 'active_puck_control':('Erholung',0x224),
    'active_poise':('Abgeklärtheit',0x1CE), 'active_passing':('Passen',0x1C4),
    'active_fighting_skill':('Winkel',0x221), 'active_hand_eye':('Puckspiel-Häufigkeit',0x222),
    'active_aggressiveness':('Aggressivität',0x1BE), 'active_defensive_awareness':('Belastbarkeit',0x1C0),
    'active_slap_shot_power':('Sicht',0x227), 'active_overall':('Gesamtstärke',0x1C3),
}

# Native NHL27 formulas, fitted on saved franchise overalls (diagnostics/GESAMTSTAERKE-FORMEL-2026-11-24.md).
# The NHL25 calculator above stays available as calculate_workbook; it is wrong for TWF/defence/goalies.
FITTED = json.loads(Path(__file__).with_name('ratings_fitted.json').read_text(encoding='utf-8'))['models']

# Goalie styles share one formula (Butterfly: 12/13 exact with the hybrid fit; no Stand-up goalie in any save).
# Rare types without enough samples use the nearest fitted model (defence type 3 -> TWD 3/3, forward 10 -> GRN).
APPROXIMATE = {(4,0),(4,2),(3,3),(0,10),(1,10),(2,10)}


def model_for(position, player_type):
    if position == 4:
        return 'HYB' if player_type in (0,1,2) else None
    if position == 3:
        return {1:'DFD',2:'OFD',3:'TWD',4:'TWD'}.get(player_type)
    if position in (0,1,2):
        return {5:'GRN',6:'PLY',7:'SNP',8:'PWF',9:'TWF',10:'GRN'}.get(player_type)
    return None


def workbook_model_for(position, player_type):
    if position == 4:
        return 'HYB' if player_type == 1 else None
    if position == 3:
        return {1:'DFD',2:'OFD',4:'TWD'}.get(player_type)
    if position in (0,1,2):
        return {5:'GRN',6:'PLY',7:'SNP',8:'PWF',9:'TWF'}.get(player_type)
    return None


def calculate(position, player_type, values):
    code = model_for(position,player_type)
    if code is None:
        return None, None
    attributes = GOALIE_ATTRIBUTES if position == 4 else SKATER_ATTRIBUTES
    for key in attributes.values():
        value = values.get(key)
        if type(value) is not int or not 0 <= value <= 99:
            return None, code
    model = FITTED[code]
    raw = model['intercept']+sum(weight*values[key] for key,weight in model['weights'].items())
    return max(0,min(99,round(raw))),code


def calculate_workbook(position, player_type, values):
    code = workbook_model_for(position,player_type)
    if code is None:
        return None, None
    attributes = GOALIE_ATTRIBUTES if position == 4 else SKATER_ATTRIBUTES
    contributions = []
    for name,key in attributes.items():
        value = values.get(key)
        if type(value) is not int or value not in LOOKUPS[code][name]:
            return None, code
        contributions.append(LOOKUPS[code][name][value])
    model = MODELS[code]
    raw = (sum(contributions)-Fraction(model['base']))/Fraction(model['divisor'])
    return max(0,min(99,int(raw))),code
