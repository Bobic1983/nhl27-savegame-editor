"""The changes of a save as single entries that can be undone one by one (23.12.2026, user request).

Every input counts at once, there is no staging button any more. entries(doc) turns doc.pending into rows for the page
"Geändert"; values that belong together (portrait number + picture, day/month/year, crest, commentator + city, main + second logo, position
+ position group, head + what came with it, beard length, X-Factors, one draft round, one list of records) are one entry. reset(doc, chosen) undoes entries; what the editor calculates from
them (overall, points, ice time) follows. Rows without keys only show what follows by itself.
"""
from dataclasses import dataclass

import nhl27_captains as captains_mod
import nhl27_career as career_mod
import nhl27_i18n as i18n
import nhl27_draft as draft_mod
import nhl27_heads as heads_mod
import nhl27_leaguerules as rules_mod
import nhl27_logos as logos_mod
import nhl27_records as records_mod
import nhl27_staff as staff_mod
import nhl27_stats as T
import nhl27_strategy as strategy_mod
import nhl27_xfactors as xfactors_mod
from nhl27_arena import FACILITY_FIELDS
from nhl27_fields import FIELDS
from nhl27_forms import GOALIE_GROUPS, SKATER_GROUPS
from nhl27_rosters import MOVEMENT_FIELDS, TRADE_KEYS

KINDS = ('player', 'team', 'coach', 'scout', 'free', 'draft', 'league')      # order of the groups on the page
KIND_NAMES = {'player': 'Spieler', 'team': 'Team', 'coach': 'Coach', 'scout': 'Scout', 'free': 'Freier Coach',
              'draft': 'Draft', 'league': 'Liga'}
TEAM_LABELS = {'name': 'Teamname', 'city': 'Stadtname', 'nickname': 'Team-Spitzname', 'abbreviation': 'Abkürzung',
               'arena_budget': 'Arena-Budget'}
TEAM_ORDER = ('name', 'city', 'nickname', 'abbreviation', 'audio', 'city_audio', 'logo', 'logo2', 'crest_art', 'crest_render', 'arena_budget')
RATING_TAB = {'position', 'secondary_position', 'player_type', 'potential', 'precision', 'fighting_tendency'}
# Attribute names as on the tab "Attribute": skaters, goalies.
RATING_LABELS = [{key: label for _, fields in groups for key, label in fields} for groups in (SKATER_GROUPS, GOALIE_GROUPS)]
ORDER = {field.key: number for number, field in enumerate(FIELDS)}
BIRTHDAY = ('birth_day', 'birth_month', 'birth_year')
PORTRAIT = ('portrait_id', 'portrait_flag')
POSITION = ('position', 'position_group')
FOLLOWS_RATINGS = 'folgt den Attributen'
FOLLOWS_TRAITS = 'folgt den Merkmalen'
FOLLOWS_MOVE = 'folgt dem Kaderwechsel'
FOLLOWS_STATS = 'rechnet sich selbst'
FOLLOWS_ORDER = 'gehört zur Reihenfolge'


@dataclass(frozen=True)
class Entry:
    id: str
    group: tuple            # ('player', record), ('team', id), ('coach', id), ('scout', id), ('free', id), ('draft', year, round), ('league',)
    title: str              # name of the group
    label: str
    before: str
    after: str
    keys: tuple = ()        # keys of doc.pending this entry undoes; empty = follows another entry
    automatic: str = ''     # why the row has no keys
    place: str = ''         # tab of the player, team or league page that shows the value


def perk_name(perk):
    """Name of a purchase in the language of the editor, both from the game."""
    return perk.english if i18n.current() == 'en' else perk.name


def money(value):
    return f'{value:,} $'.replace(',', '.')


def number(value):
    return f'{value:,}'.replace(',', '.')


# ---------------------------------------------------------------- players
def side(group):
    return group if group in (3, 4) else 0


def field_text(doc, offset, key, value, group=None):
    """A field value the way the player form shows it (group = position group the value belongs to)."""
    if key in ('roster_team', 'roster_owner'):
        return doc.team_name(value)
    field = doc.field_for(offset, key, position=group)
    if key == 'draft_year' and value == 2155:
        return 'Keine Angabe'
    if field.choices:
        return field.choices.get(value, f'Rohwert {value}')
    if field.kind == 'salary':
        return money(value)
    return str(value) or '—'


def rating_change(doc, offset, own):
    """Whether pending keys of this player change something the overall is computed from."""
    return bool(own & {*doc.rating_keys(offset), *POSITION})


def points_text(attribute, points, role=None):
    return f'{career_mod.value_of(attribute, points, role)} · {number(points)} EXP'


def gains_text(trait):
    return ', '.join(f"{i18n.tr(RATING_LABELS[trait.area in career_mod.KEEPER.areas[:-1]]['active_'+name])} +{number(points)}" for name, points in trait.gains.items())+' EXP' if trait.gains else 'freigeschaltet'


def player_entries(doc, offset, own):
    """own: pending field keys of this player (dict key -> new value)."""
    title, group = doc.player(offset).full_name, ('player', offset)
    old_group, new_group = doc.stream[offset+0x1AC], doc.position(offset)
    rows, left = [], dict(own)

    def add(label, before, after, keys=(), automatic='', place='', name=None):
        for key in keys:
            left.pop(key, None)
        name = name or (keys[0] if keys else label)
        rows.append(Entry(f'p{offset}.{name}', group, title, label, before, after,
                          tuple((offset, key) for key in keys), automatic, place))

    def old(key):
        return doc.original(offset, key)

    def now(key):       # doc.values() would read all fields of the player, too slow for thousands of changes
        return own[key] if key in own else old(key)

    def text(key, value, position=None):
        return field_text(doc, offset, key, value, position)

    if career_mod.available(doc) and offset == doc.career.player:
        role = doc.career.role
        labels = RATING_LABELS[role.goalie]
        for name in (name for _, names in role.groups for name in names):
            key, before, after = career_mod.EXP+name, doc.career.exp[name], career_mod.points(doc, name)
            left.pop('active_'+name, None)
            if before != after or key in left:
                add(labels['active_'+name], points_text(name, before, role), points_text(name, after, career_mod.role(doc)), [key] if key in left else (),
                    '' if key in own else FOLLOWS_TRAITS, 'Profiattribute', key)
        for name, label in career_mod.PURSE_LABELS.items():
            if career_mod.PURSE+name in left:
                add(label, *(career_mod.purse_text(name, count)+(' $' if name == 'money' else '') for count in (doc.career.purse[name], left[career_mod.PURSE+name])),
                    [career_mod.PURSE+name], place='Aktivitäten' if name == 'health' else 'Merkmale')
        for name, label in career_mod.LIKINGS.items():
            key = career_mod.LIKING+name
            if key in left:
                add(f'Sympathie · {i18n.tr(label)}', career_mod.liking_text(doc.career.likings[name]), career_mod.liking_text(left[key]), [key], place='Sympathie')
        for name in doc.career.training:
            key = career_mod.TRAINING+name
            if key in left:
                add(f'Training · {i18n.tr(career_mod.PURSE_LABELS[name])}', *(f'{career_mod.training_parts(percent)}/6' for percent in
                    (doc.career.training[name], left[key])), [key], place='Aktivitäten')
        for number, perk in role.perks.items():
            if f'{career_mod.PERK}{number}' in left:
                added = left[f'{career_mod.PERK}{number}']
                end = T.day_to_date(career_mod.perk_days(doc, perk.yearly)[1] if added else doc.career.perks[number][1])
                texts = '–', f'aktiv bis {end:%d.%m.%Y}'
                add(f'Kauf · {i18n.tr(perk.category)} · {perk_name(perk)}', *(texts if added else texts[::-1]), [f'{career_mod.PERK}{number}'], place='Käufe')
        for trait in role.traits.values():
            if f'{career_mod.TRAIT}{trait.number}' in left:
                own_name = f"{i18n.tr(labels['active_'+next(iter(trait.gains))])} " if len(trait.gains) == 1 else ''
                add(f'Merkmal · {career_mod.TREES[trait.tree]} · {own_name}{i18n.tr(f"ST {trait.step}")}',
                    *(('–', gains_text(trait)) if left[f'{career_mod.TRAIT}{trait.number}'] else (gains_text(trait), '–')), [f'{career_mod.TRAIT}{trait.number}'], place='Merkmale')
    if set(PORTRAIT) & left.keys():
        def portrait(pid, flag):
            return f'{pid} · Bild {"an" if flag else "aus"}'
        add('Spielerporträt', portrait(old('portrait_id'), old('portrait_flag')),
            portrait(now('portrait_id'), now('portrait_flag')),
            [k for k in PORTRAIT if k in left], place='Info', name='portrait')
    if set(BIRTHDAY) & left.keys():
        def birthday(day, month, year):
            return f'{day:02d}.{month:02d}.{year}'
        add('Geburtstag', birthday(*map(old, BIRTHDAY)), birthday(*map(now, BIRTHDAY)),
            [k for k in BIRTHDAY if k in left], place='Info', name='birthday')
    if set(POSITION) & left.keys():
        keys = [k for k in POSITION if k in left]
        before, after, label = text('position', old('position')), text('position', now('position')), 'Position'
        if side(old_group) != side(new_group) and 'player_type' in left:
            # The player types of forwards and defenders differ, so both only make sense together.
            keys.append('player_type')
            label = 'Position und Spielertyp'
            before += ' · ' + text('player_type', old('player_type'), old_group)
            after += ' · ' + text('player_type', now('player_type'), new_group)
        add(label, before, after, keys, place='Attribute', name='position')
    if 'head_id' in left:
        # Hair, eyes and beard that only came with choosing this head are undone together with it.
        came = heads_mod.companions({key: now(key) for key in heads_mod.KEYS}, {key: old(key) for key in heads_mod.KEYS})
        after, others = text('head_id', own['head_id']), heads_mod.areas(came)
        if others:
            after += ' · dazu ' + ', '.join(others)
        add('Kopf', text('head_id', old('head_id')), after,
            [k for k in heads_mod.KEYS if k in ('head_id', 'head_texture') or k in came if k in left], place='Aussehen', name='head')
    lengths = [k for k in ('beard_start', 'beard_max') if k in left]
    if lengths:
        def length(value):
            return f"{text('beard_start', value('beard_start'))} bis {text('beard_max', value('beard_max'))}"
        add('Bartlänge', length(old), length(now), lengths, place='Aussehen', name='beard_length')
    places = [k for k in xfactors_mod.KEYS if k in left]
    if places:
        add('X-Factors', *(xfactors_mod.text({key: value(key) for key in xfactors_mod.KEYS}) for value in (old, now)), places,
            place='X-Factor', name='xfactors')
    injury = [k for k in left if k in T.HEAL_VALUES]
    if injury:
        def illness(value, none):
            kind, back = value('injury_type'), T.day_to_date(value('injury_return'))
            if not kind and not back:
                return none
            return T.injury_name(kind, value('injury_duration')) + (f' · bis {back:%d.%m.%Y}' if back else '')
        add('Verletzung', illness(old, 'Keine'), illness(now, 'geheilt'), injury, place='Verletzung', name='injury')
    if 'active_overall' in left and rating_change(doc, offset, own.keys()):
        add('Gesamtstärke', str(old('active_overall')), str(now('active_overall')), automatic=FOLLOWS_RATINGS,
            place='Attribute', name='active_overall')
        left.pop('active_overall')
    if 'roster_owner' in left:
        add('Transfer der Spielerrechte', doc.team_name(old('roster_owner')), doc.team_name(left.pop('roster_owner')), ['roster_owner'], place='Kader')
    if 'roster_team' in left:
        add('Transfer' if 'trade_day' in values_of_move(doc, offset) and 'roster_owner' not in own else 'Kaderwechsel',
            doc.team_name(old('roster_team')), doc.team_name(values_of_move(doc, offset)['roster_team']),
            ['roster_team'], place='Kader')
        for key, value in values_of_move(doc, offset).items():
            if key != 'roster_team' and key not in TRADE_KEYS and key not in own and value != old(key):
                add((MOVEMENT_FIELDS.get(key) or doc.field_for(offset, key)).label, text(key, old(key)), text(key, value),
                    automatic=FOLLOWS_MOVE, name=key)
        office = next((r for team in doc.team_records for r, o in captains_mod.stored(doc, team) if o == offset), 0)
        if office:
            add('Kapitänsamt', captains_mod.NAMES[office], 'Keines', automatic=FOLLOWS_MOVE, name='office')
    lines = {}
    for key in [k for k in left if T.parse_stat_key(k)]:
        goalie, index, field = T.parse_stat_key(key)
        lines.setdefault((goalie, index), {})[field] = left.pop(key)
    for key in sorted(left, key=lambda k: ORDER.get(k, 999)):
        field = doc.field_for(offset, key)
        place = ('Attribute' if field.group == 'Attribute' or key in RATING_TAB else
                 'Aussehen' if field.group == 'Kopf' else
                 field.group if field.group in ('Vertrag', 'Moral', 'Verletzung') else 'Info')
        add(f'Moral · {field.label}' if field.group == 'Moral' else RATING_LABELS[new_group == 4].get(key, field.label),
            text(key, old(key), old_group), text(key, own[key], new_group), [key], place=place)
    for (goalie, index), changed in sorted(lines.items()):
        rows += stat_entries(doc, offset, title, T.find_line(doc, goalie, index), changed)
    return rows


def values_of_move(doc, offset):
    return doc.roster_plan().player_values[offset]


def stat_entries(doc, offset, title, line, changed):
    before, after = (T.derive(v, line.goalie) for v in (line.values, {**line.values, **changed}))
    rows, group = [], ('player', offset)
    order = [key for key, _ in (T.GOALIE_INPUTS if line.goalie else T.SKATER_INPUTS)]
    # The total ice time belongs to the average (skaters) or the minutes (goalies); with an unchanged average only the
    # number of games moved it.
    time = 'minutes' if line.goalie else 'toi_avg'
    fields = dict(changed)
    toi = fields.pop('toi', None) is not None
    if toi and (T.format_value(time, before[time]) != T.format_value(time, after[time]) or not fields):
        fields[time] = None
        toi = False

    def add(field, keys, automatic=''):
        rows.append(Entry(f'p{offset}.{T.stat_key(line, field)}', group, title,
                          f'{T.line_name(doc, line)} · {T.LABELS.get(field, field).replace(", automatisch", "")}',
                          T.format_value(field, before[field]), T.format_value(field, after[field]),
                          tuple((offset, T.stat_key(line, key)) for key in keys), automatic, 'Statistik'))
    for field in sorted(fields, key=lambda f: order.index(f) if f in order else 99):
        if field in ('points', 'gp_detail') and len(changed) > 1:
            add(field, (), FOLLOWS_STATS)
        else:
            add(field, ['toi' if field == time else field] + (['toi'] if toi and field == 'gp' else []))
    return rows


# ---------------------------------------------------------------- teams, staff, draft, league
def team_entries(doc, team, own):
    """own: pending keys of the team row without the prefix 'team.'."""
    from nhl27_profile import CREATED_TEAM_AUDIO
    old, new = doc.original_team_values(team), doc.team_values(team)
    title, group, rows, left = doc.team_name(team), ('team', team), [], set(own)

    def add(name, label, before, after, keys, place):
        left.difference_update(keys)
        rows.append(Entry(f't{team}.{name}', group, title, label, before, after,
                          tuple((-team-1, 'team.'+key) for key in keys), '', place))

    def speaker(value):
        return CREATED_TEAM_AUDIO.get(value, f'Gespeicherte Auswahl [{value}]')
    for key in ('audio', 'city_audio', 'logo', 'logo2', 'crest_art', 'crest_render'):
        if key not in left:
            continue
        pair = next(p for p in (('audio', 'city_audio'), ('logo', 'logo2'), ('crest_art', 'crest_render')) if key in p)
        keys = [k for k in pair if k in left]
        if 'audio' in key:
            add('audio', 'Kommentator (Play-by-Play)', speaker(old['audio']), speaker(new['audio']), keys, 'Teamidentität')
        elif 'logo' in key:
            add('logo', 'Teamlogo', *(f"{logos_mod.name(v['logo'])} [{v['logo']}]" for v in (old, new)), keys, 'Teamidentität')
        else:
            add('crest', 'Vereinswappen', f"Logo {old['crest_art']}", f"Logo {new['crest_art']}", keys, 'Teamidentität')
    for key in sorted(left, key=lambda k: (TEAM_ORDER.index(k) if k in TEAM_ORDER else 99, k)):
        if key in FACILITY_FIELDS:
            _, name, kind, _ = FACILITY_FIELDS[key]
            unit = '' if kind == 'level' else ' %'
            add(key, f"{name} · {'Stufe' if kind == 'level' else 'Zustand'}", f'{old[key]}{unit}', f'{new[key]}{unit}',
                [key], 'Budget und Vereinsgelände')
        else:
            text = money if key == 'arena_budget' else lambda value: str(value) or '—'
            add(key, TEAM_LABELS.get(key, key), text(old[key]), text(new[key]), [key],
                'Budget und Vereinsgelände' if key == 'arena_budget' else 'Teamidentität')
    return rows


def strategy_entries(doc, team, own):
    order = list(strategy_mod.LABELS)
    return [Entry(f's{team}.{field}', ('team', team), doc.team_name(team), 'Strategie · '+strategy_mod.LABELS[field],
                  strategy_mod.shown_text(field, strategy_mod.original_value(doc.strategies, team, field)),
                  strategy_mod.shown_text(field, own[field]), ((strategy_mod.strategy_key(team), 'strategy.'+field),),
                  '', 'Strategien') for field in sorted(own, key=order.index)]


def staff_name(doc, kind, number):
    return ' '.join(doc.staff_value(kind, number, key) for key in ('first', 'last')).strip()


def staff_entries(doc, kind, number, own):
    labels = staff_mod.FIELDS_OF[kind]
    order = list(labels)
    record = staff_mod.staff_key(kind, number)
    return [Entry(f'{kind}{number}.{field}', (kind, number), staff_name(doc, kind, number), labels[field].split(' (')[0],
                  staff_mod.shown_text(kind, field, staff_mod.original_value(doc.staff, kind, number, field)),
                  staff_mod.shown_text(kind, field, own[field]), ((record, 'staff.'+field),), '', staff_mod.PLACES[kind])
            for field in sorted(own, key=order.index)]


def draft_entries(doc, rows):
    """rows: {draft row: new overall}. A round keeps its set of numbers, so it is only undone as a whole."""
    result, rounds = [], {}
    for row, value in rows.items():
        pick = doc.draft.picks[row]
        rounds.setdefault((pick.year, pick.round), []).append((value, pick))
    for (year, rnd), picks in sorted(rounds.items()):
        group, title = ('draft', year, rnd), f'Draft {draft_mod.season(year)} · Runde {rnd}'
        name = f'd{year}.{rnd}'
        result.append(Entry(f'{name}.order', group, title, 'Reihenfolge der Runde', 'wie im Spielstand',
                            f'{len(picks)} Picks geändert',
                            tuple((draft_mod.draft_key(pick.row), 'draft.pickoverall') for _, pick in picks), '', 'Draft'))
        for value, pick in sorted(picks, key=lambda item: item[0]):
            result.append(Entry(f'{name}.{pick.row}', group, title, f'Pick von {doc.team_name(pick.orig)}',
                                f'Pick {pick.overall+1}', f'Pick {value+1}', (), FOLLOWS_ORDER, 'Draft'))
    return result


def pick_entries(doc, rows):
    """rows: {draft row: new owner}, traded draft picks."""
    result = []
    for pick, team in sorted(((doc.draft.picks[row], team) for row, team in rows.items()), key=lambda item: (item[0].year, item[0].round, item[0].orig)):
        result.append(Entry(f'd{pick.row}.owner', ('draft', pick.year, pick.round), f'Draft {draft_mod.season(pick.year)} · Runde {pick.round}',
                            f'Pick von {doc.team_name(pick.orig)}', doc.team_name(pick.owner), doc.team_name(team),
                            ((draft_mod.draft_key(pick.row), 'draft.owner'),), '', 'Transfers'))
    return result


def league_entries(doc, own):
    order = list(rules_mod.WRITABLE)
    rows = []
    for key in sorted(own, key=lambda k: order.index(k.removeprefix('league.'))):
        rule = rules_mod.parse_league_key(key)
        rows.append(Entry(f'l.{rule.name}', ('league',), 'Liga (NHL)', rule.label.split(' (')[0],
                          rules_mod.shown_text(rule, doc.league_rules.value(rule)), rules_mod.shown_text(rule, own[key]),
                          (rules_mod.rule_key(rule),), '', 'Gehaltsregeln'))
    return rows


def record_entry(doc, record, rows):
    place = records_mod.parse_key(record)
    old = records_mod.stored(doc, place)
    label = 'Rekord · '+records_mod.title(place)
    if place.list == records_mod.CLUB:
        label += ' · '+doc.team_name(place.team)
    return Entry(f'r{-record}', ('league',), 'Liga (NHL)', label, records_mod.changed_text(place, old, rows),
                 records_mod.changed_text(place, rows, old), ((record, records_mod.KEY),), '', 'Rekorde')


# ---------------------------------------------------------------- all entries
def entries(doc):
    """Every change of the document, sorted by kind and name."""
    parts = {}
    for (record, key), value in doc.pending.items():
        if rules_mod.is_league_key(record, key):
            parts.setdefault(('league',), {})[key] = value
        elif draft_mod.is_draft_key(record, key):
            parts.setdefault(('picks' if key == 'draft.owner' else 'draft',), {})[draft_mod.parse_draft_key(record)] = value
        elif strategy_mod.is_strategy_key(record, key):
            parts.setdefault(('strategy', strategy_mod.parse_strategy_key(record)), {})[key.removeprefix('strategy.')] = value
        elif staff_mod.is_staff_key(record, key):
            parts.setdefault(staff_mod.parse_staff_key(record), {})[key.removeprefix('staff.')] = value
        elif captains_mod.is_key(record, key):
            parts[('captains', -record-1)] = value
        elif records_mod.is_key(record, key):
            parts[('records', record)] = value
        elif record < 0:
            parts.setdefault(('team', -record-1), {})[key.removeprefix('team.')] = value
        else:
            parts.setdefault(('player', record), {})[key] = value
    result = []
    for part, own in parts.items():
        kind = part[0]
        if kind == 'player':
            result += player_entries(doc, part[1], own)
        elif kind == 'team':
            result += team_entries(doc, part[1], own)
        elif kind == 'captains':
            team = part[1]
            result.append(Entry(f't{team}.captains', ('team', team), doc.team_name(team), 'Kapitän und Assistenten',
                                captains_mod.text(doc, captains_mod.stored(doc, team)), captains_mod.text(doc, own),
                                (captains_mod.pending_key(team),), '', 'Kader'))
        elif kind == 'records':
            result.append(record_entry(doc, part[1], own))
        elif kind == 'strategy':
            result += strategy_entries(doc, part[1], own)
        elif kind == 'draft':
            result += draft_entries(doc, own)
        elif kind == 'picks':
            result += pick_entries(doc, own)
        elif kind == 'league':
            result += league_entries(doc, own)
        else:
            result += staff_entries(doc, *part, own)
    # Stable: rows of one group keep their order, team values come before the strategies of the same team.
    result.sort(key=lambda e: (KINDS.index(e.group[0]), e.title.casefold(), tuple(map(str, e.group)),
                               e.place in ('Strategien', 'Rekorde')))
    return result


def count(rows):
    """Changes the user made (rows that only follow another one do not count)."""
    return sum(1 for row in rows if row.keys)


def count_text(number):
    return '1 Änderung' if number == 1 else f'{number} Änderungen'


# ---------------------------------------------------------------- undo
def follow_overall(doc, offset):
    """The overall belongs to the attributes that are left; back at the original ones it is the stored one again."""
    overall, _ = doc.overall_for(offset, doc.values(offset))
    if overall is not None:
        doc.stage(offset, {'active_overall': overall})


def follow_head(doc, offset):
    """A made-up head has no own hair: without the hair chosen for it, it gets the usual one again."""
    values = {key: doc.pending.get((offset, key), doc.original(offset, key)) for key in heads_mod.KEYS}
    if values['hair_id'] == heads_mod.OWN_HAIR and heads_mod.problem(values):
        old = {key: doc.original(offset, key) for key in heads_mod.KEYS}
        doc.stage(offset, {'hair_id': heads_mod.change(values['head_id'], values, old)['hair_id']})


def reset(doc, chosen):
    """Undo the given entries. Raises ValueError and changes nothing when the rest would not fit together."""
    before = dict(doc.pending)
    pending, lines, rated, looks = dict(before), {}, set(), set()
    for record, key in {key for entry in chosen for key in entry.keys}:
        parsed = T.parse_stat_key(key) if record >= 0 else None
        if parsed:
            lines.setdefault(parsed[:2], []).append(parsed[2])
            continue
        pending.pop((record, key), None)
        if record >= 0 and (key.startswith('active_') or key in ('player_type', *POSITION)):
            rated.add(record)
        if record >= 0 and key in heads_mod.KEYS:
            looks.add(record)
    try:
        doc._set_pending(pending)
        for offset in looks:
            follow_head(doc, offset)
        for (goalie, index), fields in lines.items():
            T.reset_inputs(doc, T.find_line(doc, goalie, index), fields)
        for offset in rated:
            follow_overall(doc, offset)
        for record, key in doc.pending:
            if staff_mod.is_staff_key(record, key) and key.removeprefix('staff.') in staff_mod.TRAINING:
                doc.check_staff_training(*staff_mod.parse_staff_key(record))
            if rules_mod.is_league_key(record, key):
                rule = rules_mod.parse_league_key(key)
                rules_mod.check_value(doc.league_rules, rule, doc.league_value(rule), doc.league_effective())
    except Exception:
        doc._set_pending(before)
        raise


def reset_all(doc):
    doc._set_pending({})
