"""Make game-generated draft prospects believable (user request 08.11.2026).

For one draft class the editor ranks all players (drafted: round/pick, otherwise potential/overall)
and changes only game-generated players inside the chosen top ranks:
  * nationality, when the name clearly belongs to another country (the name itself is kept),
  * nations for which the game has no names of its own (it takes English ones) -> Canada/USA, unless the name fits,
  * surplus of small eastern nations (Belarus, Ukraine, Latvia, Lithuania, Estonia) -> mostly Russia,
  * an empty birthplace -> a real birthplace of that country taken from the loaded save,
  * a portrait from the game's own young prospect portraits that no player in the save uses.

Generated = empty birthplace and a portrait id without a game image. Real players and players
created by the user ('$' birthplace) are never touched. Option premade (user, 10.11.2026): prospects
shipped by the game with a birthplace but without a game image get only a free portrait. All values go through doc.stage, so the
normal validation and the DATA/INDEX export path apply. Name statistics come from the real players
of the loaded save, no invented names.
"""
import csv, json, math, random, unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import nhl27_portraits as portraits

HERE = Path(__file__).resolve().parent
POOL_FILE = HERE/'nhl27_rookie_portraits.json'
CATALOG_FILE = HERE.parent/'portraits/catalog.csv'
# Face pool of the portrait mod (NewGAN principle, 06.12.2026): invented faces per nation group, served by the
# port's mod. Only entries with "im_mod": true are assigned; they exist in the game only with the mod active.
# Everybody else has the portrait pack (nhl27_portraits, 01.01.2027), which names the groups itself.
AI_POOL_FILE = HERE.parent/'auftraege/portraet-mod/pool.json'
MOD_PORTRAITS = 40_000
FIRST_CLASS = 2026      # the last real draft before the franchise; older draft years are players of the real NHL
AI_GROUPS = {'nordamerika': {0, 14}, 'skandinavien': {69, 68, 66}, 'finnland_baltikum': {67, 71, 74, 75},
             'osteuropa': {76, 77, 70, 72, 91}, 'mitteleuropa': {82, 95, 97, 85, 78, 96, 86, 84}}

CANADA, USA, RUSSIA = 0, 14, 76
# Small eastern nations the generator over-produces, with a realistic maximum per class.
EAST_CAPS = {74: 2, 70: 2, 77: 1, 75: 1, 71: 1}   # Latvia, Belarus, Ukraine, Lithuania, Estonia
# Nations with fitting names of their own in the game's generator, plus English-speaking ones. For every other nation the
# game takes English names (23.12.2026, class of 2028 in the user's save: Rodney Nolan/Denmark, Eric Guerra/Poland,
# Wes Desantis/Croatia). Such names are often unknown to the name model, so no other nation is "clearly likely".
OWN_NAMES = {CANADA, USA, RUSSIA, 67, 69, 82, 95, 85, 83, 90, 93, 98, 111, *EAST_CAPS}
OWN_SUPPORT = 0.6     # the name must speak for the nation (with its name group) at least this clearly to keep it
MIN_REAL = 5          # nations with fewer real players are too sparse for a name model
DENSE = 30            # nations with at least this many real players have reliable name statistics
# Change only if the current nation (with its name group) is unlikely AND another group is clearly likely.
# Leave-one-out on 4,429 real players of the reference save: about 1.4 % would be flagged.
DENSE_LIMITS = (0.01, 0.8)
SPARSE_LIMITS = (0.05, 0.6)
EAST_MARGIN = 1.5     # log-likelihood margin for Russia when an eastern surplus is moved
# Countries that share their names: never swapped among each other.
NAME_GROUPS = [{CANADA, USA}, {85, 78, 97}, {97, 84}, {97, 87}, {69, 68, 66}, {82, 95}]
REGIONS = [{CANADA, USA}, {69, 67, 68, 66}, {82, 95, 85, 78, 97, 96}, {RUSSIA, 70, 77, 74, 75, 71, 72}]


def norm(text):
    text = unicodedata.normalize('NFKD', text or '')
    return ''.join(c for c in text if not unicodedata.combining(c)).upper().strip()


@lru_cache(maxsize=1)
def portrait_owners():
    """Game prospect portrait -> normalised name of the real player it belongs to."""
    return {entry['portrait']: (norm(entry['first']), norm(entry['last'])) for entry in load_pool()}


def is_generated(values, portrait_id, catalog):
    """Empty birthplace and no game image of their own. A prospect portrait of somebody else was given by this editor
    (portrait ranks deeper than the nation ranks); such players still need nation and birthplace (23.12.2026)."""
    if values['birthplace'].strip():
        return False
    owner = portrait_owners().get(portrait_id)
    return portrait_id not in catalog or (
        owner is not None and owner != (norm(values['first_name']), norm(values['last_name'])))


def is_premade_without_image(values, portrait_id, catalog):
    """Prospect shipped by the game (real birthplace, junior team) whose portrait id has no game image.
    User-created players ('$' birthplace) never qualify. Only the portrait may change (user, 10.11.2026)."""
    place = values['birthplace'].strip()
    return bool(place) and not place.startswith('$') and portrait_id not in catalog


def has_picture(values, catalog):
    """Portrait switched on and there is a picture: one of the game, or a number of a portrait mod. Such a face is never replaced; the
    faces of the Quebec team are not in the pool of the rookie fix and would have been lost (01.01.2027)."""
    return values['portrait_flag'] == 1 and (values['portrait_id'] in catalog or values['portrait_id'] >= MOD_PORTRAITS)


def load_catalog(path=CATALOG_FILE):
    try:
        with open(path, encoding='utf-8-sig', newline='') as handle:
            return {int(row['portrait_id']) for row in csv.DictReader(handle) if row.get('fully_transparent') != 'True'}
    except OSError:
        return set()


def load_pool(path=POOL_FILE):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []


class NameModel:
    """Naive-Bayes style fit of first name and surname shape per nationality."""
    def __init__(self, samples):
        self.counts = defaultdict(lambda: defaultdict(Counter))
        self.totals = Counter()
        vocab = defaultdict(set)
        for first, last, nation in samples:
            self.totals[nation] += 1
            for kind, token in self.features(first, last):
                self.counts[nation][kind][token] += 1
                vocab[kind].add(token)
        self.vocab = {kind: len(tokens) for kind, tokens in vocab.items()}
        self.nations = [n for n, total in self.totals.items() if total >= MIN_REAL]
        everyone = sum(self.totals[n] for n in self.nations)
        self.prior = {n: math.log(self.totals[n]/everyone) for n in self.nations}

    @staticmethod
    def features(first, last):
        first, last = norm(first), norm(last).replace(' ', '').replace('-', '')
        yield 'first', first
        yield 'last', last
        if len(last) >= 4:
            yield 'suffix3', last[-3:]
            yield 'suffix4', last[-4:]
            yield 'prefix3', last[:3]

    def loglik(self, first, last, nation):
        total = self.totals[nation]
        score = 0.0
        for kind, token in self.features(first, last):
            score += math.log((self.counts[nation][kind][token]+0.5)/(total+0.5*self.vocab.get(kind, 1)))
        return score

    def scores(self, first, last):
        return {n: self.loglik(first, last, n) for n in self.nations}

    def posterior(self, first, last):
        scores = {n: value+self.prior[n] for n, value in self.scores(first, last).items()}
        top = max(scores.values())
        total = sum(math.exp(value-top) for value in scores.values())
        return {n: math.exp(value-top)/total for n, value in scores.items()}


def name_group(nation):
    group = {nation}
    for members in NAME_GROUPS:
        if nation in members:
            group |= members
    return group


def implausible(model, first, last, nation):
    """Better-fitting nationality for a name, or None if the current one is plausible."""
    if not model.nations:
        return None
    chance = model.posterior(first, last)
    best = max(chance, key=chance.get)
    if best in name_group(nation):
        return None
    current = sum(chance.get(n, 0.0) for n in name_group(nation))
    other = sum(chance.get(n, 0.0) for n in name_group(best))
    low, high = DENSE_LIMITS if model.totals[nation] >= DENSE else SPARSE_LIMITS
    return best if current < low and other > high else None


def borrowed_name(model, first, last, nation, surnames):
    """Canada or USA for a generated player whose nation has no names of its own in the game and whose name does not
    speak for that nation either; None if the nation may stay. surnames: nation -> surnames of real players."""
    if nation in OWN_NAMES or not {CANADA, USA} & set(model.nations):
        return None
    group = name_group(nation)
    if any(norm(last) in surnames.get(n, ()) for n in group - OWN_NAMES):
        return None
    chance = model.posterior(first, last)
    if sum(chance.get(n, 0.0) for n in group) >= OWN_SUPPORT:
        return None
    return max({CANADA, USA} & set(model.nations), key=lambda n: chance[n])


@dataclass
class Proposal:
    offset: int
    rank: int
    name: str
    values: dict = field(default_factory=dict)   # field -> new value
    before: dict = field(default_factory=dict)   # field -> old value
    reasons: list = field(default_factory=list)
    premade: bool = False                        # shipped prospect: only the portrait changes


def draft_classes(doc):
    """Draft years that contain game-generated players, newest first."""
    catalog = load_catalog()
    years = Counter()
    for offset, player in doc.players.items():
        values = doc.values(offset)
        if is_generated(values, player.portrait_id, catalog):
            years[values['draft_year']] += 1
    return sorted((y for y in years if y != 2155), reverse=True), years


def classes_without_pictures(doc):
    """Draft year -> number of shipped prospects without a picture. They are still there when all generated players are done."""
    catalog = load_catalog()
    years = Counter()
    for offset, player in doc.players.items():
        values = doc.values(offset)
        if (FIRST_CLASS <= values['draft_year'] != 2155 and is_premade_without_image(values, player.portrait_id, catalog)
                and not has_picture(values, catalog)):
            years[values['draft_year']] += 1
    return years


def class_ranking(doc, year):
    rows = []
    for offset in doc.players:
        values = doc.values(offset)
        if values['draft_year'] != year:
            continue
        drafted = values['draft_round'] > 0
        key = ((0, values['draft_round'], values['draft_pick'], -values['active_overall']) if drafted else
               (1, -values['potential'], -values['active_overall'], 0))
        rows.append((key, offset))
    return [offset for _, offset in sorted(rows)]


def city_nations(doc):
    cities = defaultdict(Counter)
    for offset in doc.players:
        values = doc.values(offset)
        place = values['birthplace'].strip()
        if place and not place.startswith('$'):
            cities[norm(place)][values['nationality']] += 1
    return cities


def load_ai_pool(path=AI_POOL_FILE):
    """Made-up faces ready in the game: [(portrait id, group)], from the list of our own mod, otherwise the installed portrait pack."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        return [(int(entry['id']), entry['gruppe']) for entry in data.get('bilder', [])
                if entry.get('im_mod') is True and entry.get('gruppe') in AI_GROUPS]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [(number, group) for number, group in portraits.faces_in_game().items() if group in AI_GROUPS]


def ai_group(nation):
    return next((group for group, members in AI_GROUPS.items() if nation in members), None)


def plan(doc, year, portraits=33, names=100, seed=0, catalog=None, pool=None, premade=False, ai_pool=None):
    """Return proposals for the generated players among the top ranks of one draft class.
    premade=True also gives game-shipped prospects without a game image (see is_premade_without_image)
    a free portrait inside the portrait ranks; their name, nation and birthplace stay unchanged."""
    catalog = load_catalog() if catalog is None else catalog
    pool = load_pool() if pool is None else pool
    real, birthplaces, surnames = [], defaultdict(Counter), defaultdict(set)
    used_portraits, names_in_save = set(), set()
    for offset, player in doc.players.items():
        values = doc.values(offset)
        used_portraits.add(values['portrait_id'])
        names_in_save.add((norm(values['first_name']), norm(values['last_name'])))
        place = values['birthplace'].strip()
        if place and not place.startswith('$'):
            real.append((values['first_name'], values['last_name'], values['nationality']))
            birthplaces[values['nationality']][place.upper()] += 1
            surnames[values['nationality']].add(norm(values['last_name']))
    model = NameModel(real)
    ranking = class_ranking(doc, year)
    top = ranking[:max(portraits, names)]
    rng = random.Random(f'{year}:{seed}')
    proposals, nations_now = [], Counter()
    for rank, offset in enumerate(top, 1):
        values = doc.values(offset)
        if rank <= names:
            nations_now[values['nationality']] += 1
    cities = city_nations(doc)
    for rank, offset in enumerate(top, 1):
        player = doc.player(offset)
        values = doc.values(offset)
        if not is_generated(values, player.portrait_id, catalog):
            if (premade and rank <= portraits and is_premade_without_image(values, player.portrait_id, catalog)
                    and not has_picture(values, catalog)):
                proposal = Proposal(offset, rank, f"{values['first_name']} {values['last_name']}")
                proposal.nation_for_portrait = values['nationality']
                proposal.premade = True
                proposals.append(proposal)
            continue
        proposal = Proposal(offset, rank, f"{values['first_name']} {values['last_name']}")
        nation = values['nationality']
        if rank <= names and model.nations:
            scores = model.scores(values['first_name'], values['last_name'])
            target = implausible(model, values['first_name'], values['last_name'], nation)
            why = 'Name passt nicht zur Nation'
            if target is None:
                target = borrowed_name(model, values['first_name'], values['last_name'], nation, surnames)
            if target is None and nation in EAST_CAPS and nations_now[nation] > EAST_CAPS[nation]:
                options = [n for n in model.nations if n not in EAST_CAPS]
                pick = max(options, key=lambda n: scores[n]+model.prior[n])
                # Slavic names go to Russia unless another country fits clearly better.
                target = RUSSIA if RUSSIA in scores and scores[pick]-scores[RUSSIA] < EAST_MARGIN else pick
                why = 'zu viele Spieler aus kleiner Nation im Jahrgang'
            if target in EAST_CAPS and nations_now[target] >= EAST_CAPS[target]:
                target = RUSSIA   # never fill a small eastern nation beyond its cap
            if target is not None and target != nation:
                nations_now[nation] -= 1
                nations_now[target] += 1
                proposal.values['nationality'], proposal.before['nationality'] = target, nation
                proposal.reasons.append(why)
                nation = target
            if birthplaces.get(nation):
                places, weights = zip(*sorted(birthplaces[nation].items()))
                place = rng.choices(places, weights)[0]
                if len(place.encode('utf-8')) < 40:
                    proposal.values['birthplace'], proposal.before['birthplace'] = place, values['birthplace']
                    proposal.reasons.append('Geburtsort ergänzt')
        if rank <= portraits:
            proposal.nation_for_portrait = nation
        if proposal.values or rank <= portraits:
            proposals.append(proposal)
    # Portraits after the nation decisions: same country first, then same region, then any.
    free = [entry for entry in pool if entry['portrait'] not in used_portraits
            and (norm(entry['first']), norm(entry['last'])) not in names_in_save]
    rng.shuffle(free)

    def owner_nation(entry):
        found = cities.get(norm(entry.get('city', '')))
        if found:
            return found.most_common(1)[0][0]
        if model.nations:
            scores = model.scores(entry['first'], entry['last'])
            return max(model.nations, key=lambda n: scores[n]+model.prior[n])
        return None
    owners = [(entry, owner_nation(entry)) for entry in free]
    taken = set()
    ai_pool = load_ai_pool() if ai_pool is None else ai_pool
    ai_free = [(pid, group) for pid, group in ai_pool if pid not in used_portraits]
    # Mixed over all series; in pool order everybody got a face of the first series (user, 23.12.2026). Own generator, so
    # the nation and birthplace draws above do not depend on the pool.
    random.Random(f'{year}:{seed}:faces').shuffle(ai_free)
    for proposal in proposals:
        nation = getattr(proposal, 'nation_for_portrait', None)
        if nation is None:
            continue
        values = doc.values(proposal.offset)
        if has_picture(values, catalog):
            continue   # already has a mod face or a game portrait
        # Generated (invented) players get a mod face of their nation group first. Real prospects never do.
        if not getattr(proposal, 'premade', False):
            group = ai_group(nation)
            face = next((item for item in ai_free if item[1] == group and item[0] not in taken), None)
            if face:
                taken.add(face[0])
                proposal.values.update(portrait_id=face[0], portrait_flag=1)
                proposal.before.update(portrait_id=values['portrait_id'], portrait_flag=values['portrait_flag'])
                proposal.reasons.append(f'KI-Gesicht ({group})')
                continue
        region = next((r for r in REGIONS if nation in r), {nation})
        for wanted in (lambda n: n == nation, lambda n: n in region, lambda n: True):
            choice = next((entry for entry, owner in owners if entry['portrait'] not in taken and wanted(owner)), None)
            if choice:
                break
        if choice is None:
            proposal.reasons.append('kein freies Porträt mehr')
            continue
        taken.add(choice['portrait'])
        values = doc.values(proposal.offset)
        proposal.values.update(portrait_id=choice['portrait'], portrait_flag=1)
        proposal.before.update(portrait_id=values['portrait_id'], portrait_flag=values['portrait_flag'])
        proposal.reasons.append('Porträt ergänzt (mitgeliefertes Talent ohne Bild)'
                                if getattr(proposal, 'premade', False) else 'Porträt zugeordnet')
    return [p for p in proposals if p.values]


def faceless(doc, known=(), catalog=None):
    """Players whose portrait is switched on although there is no picture for it: the game then shows nothing at all (01.01.2027).

    The game itself ships about 190 of them in every franchise, 52 in the class of 2027. known: further pictures, those of a mod.
    Numbers from MOD_PORTRAITS on that the game does not have are the ones of portrait mods; they stay as they are, because the
    mod may just not be found."""
    catalog = load_catalog() if catalog is None else catalog
    found = []
    for offset in doc.players:
        values = doc.values(offset)
        number = values['portrait_id']
        if values['portrait_flag'] == 1 and number < MOD_PORTRAITS and number not in catalog and number not in known:
            found.append(offset)
    return found


def show_silhouettes(doc, offsets):
    """Switch these portraits off; the number stays. All or nothing."""
    before = dict(doc.pending)
    try:
        for offset in offsets:
            doc.stage(offset, {'portrait_flag': 0})
    except ValueError:
        doc._set_pending(before)
        raise
    return set(offsets)


def stage(doc, proposals):
    """Stage all proposals atomically; on any error nothing stays staged."""
    before = dict(doc.pending)
    try:
        for proposal in proposals:
            doc.stage(proposal.offset, proposal.values)
    except ValueError:
        doc._set_pending(before)
        raise
    return {proposal.offset for proposal in proposals}
