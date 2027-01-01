"""NHL payroll totals and league-wide salary changes.

Every NHL team stores its payroll twice: MuLx.fPnG (team frame, row found via
vfEq = team id) and core arena.base+0x34. Formula, checked 07.11.2026 against
all 33 NHL teams of the native saves (diagnostics/GEHALTSSUMMEN-2026-11-07.md):

  total(team) = salary of every contracted player (status +0x14D == 0) whose
                Pro-Team +0x1AF is the team and who plays for it (+0x11A),
              + for those with a one-way contract (+0x16C == 0) assigned
                elsewhere: max(0, salary - (league minimum + 375,000)).

The league minimum is the save's own NHL rule (IGRW type 27): 850,000 in the native saves
(allowance 1,225,000); 18.12.2026 a user save with minimum 900,000 fits all 33 teams only with
1,275,000 (with the fixed 1,225,000 just 10 of 33 matched and staging was refused).

fPnG equals this formula in every native save checked. The core value can
carry an extra native amount (e.g. +875,000 per team in BeAGM0 saves, meaning
unassigned): it is shifted by the same difference, so the extra amount stays.
A team whose fPnG does not match the formula is rejected instead of guessing.

During the season (13.11.2026, BeAGM7) fPnG holds only the outstanding part:
int(f32(f32(formula) * factor)), factor = 178/187 for all 33 teams. The factor is
derived per save and must reproduce every NHL team exactly (season_factors).
Day/season length are not located in the save. In season the editor writes salaries
only and leaves both totals unchanged (game-confirmed 13.11.2026, probe S3); writing
the scaled totals made the save unloadable.
"""
from dataclasses import dataclass
import struct

from nhl27_rosters import roster_tables
from nhl27_team_records import set_bits

SALARY_STEP = 5000            # +0xA0 stores salary / 5000 as uint16
LEAGUE_MINIMUM = 850_000      # lowest salary in the native saves (169 players exactly)
BURIED_OVER_MINIMUM = 375_000
BURIED_ALLOWANCE = LEAGUE_MINIMUM+BURIED_OVER_MINIMUM  # 1,225,000; fallback when the save's rules are unreadable
MAX_PERCENT = 50
MAX_SALARY = 0xFFFF*SALARY_STEP  # largest value the uint16 salary field can hold
FACTOR_SEARCH_ULPS = 64       # float32 neighbours of fPnG/formula tried as season factor
SCOPES = ('all', 'cpu', 'custom')
TRACKED_KEYS = ('salary', 'contract_type', 'roster_team', 'roster_owner')


@dataclass(frozen=True)
class PayrollChange:
    team: int
    before: int
    after: int
    mulx_index: int
    core_at: int
    core_before: int
    core_after: int


@dataclass(frozen=True)
class SalaryChange:
    offset: int
    team: int
    before: int
    after: int
    replaces_pending: int | None


def buried_allowance(doc):
    """Save's NHL minimum salary + 375,000 (saved value; a staged minimum change only takes effect in the game)."""
    cached = getattr(doc, '_buried_allowance', None)
    if cached is None:
        import nhl27_leaguerules
        rules = nhl27_leaguerules.read_rules(doc.inner)
        minimum = rules.values[nhl27_leaguerules.MINIMUM.type] if rules else LEAGUE_MINIMUM
        cached = doc._buried_allowance = minimum+BURIED_OVER_MINIMUM
    return cached


def contribution(team, owner, status, salary, contract_type, allowance=BURIED_ALLOWANCE):
    if status != 0 or owner < 0:
        return None
    if team == owner:
        return owner, salary
    return owner, (max(0, salary-allowance) if contract_type == 0 else 0)


def original_state(doc, offset):
    return (struct.unpack_from('<h', doc.stream, offset+0x11A)[0],
            struct.unpack_from('<b', doc.stream, offset+0x1AF)[0],
            doc.stream[offset+0x14D], doc.original(offset, 'salary'),
            doc.original(offset, 'contract_type'))


def effective_state(doc, offset):
    automatic = (doc.roster_plan().player_values.get(offset, {})
                 if (offset, 'roster_team') in doc.pending else {})
    def value(key):
        return doc.pending.get((offset, key), automatic.get(key, doc.original(offset, key)))
    team, owner = doc.team_ids(offset)
    return team, owner, doc.contract_status(offset), value('salary'), value('contract_type')


def totals(doc, state, offsets=None):
    result, allowance = {}, buried_allowance(doc)
    for offset in (doc.players if offsets is None else offsets):
        found = contribution(*state(doc, offset), allowance)
        if found:
            result[found[0]] = result.get(found[0], 0)+found[1]
    return result


def stored_totals(doc):
    """{team: (mulx_index, fPnG, core_at, core_value)} for NHL teams with both totals."""
    if doc.team_frame is None or doc.core_frame is None:
        return {}
    cached = getattr(doc, '_stored_payroll', None)
    if cached is not None:
        return cached
    m = roster_tables(doc).get('MuLx')
    result = {}
    if m is not None and {'vfEq', 'fPnG'} <= m.fields.keys():
        rows = {}
        for i in m.active_indices():
            team = m.fields['vfEq'].read_int(m.row(i))
            rows.setdefault(team, []).append(i)
        core = doc.inner[doc.core_frame].decoded
        for team, indices in rows.items():
            arena = doc.arenas.get(team)
            if doc.team_league(team) != 0 or arena is None or len(indices) != 1:
                continue
            value = m.fields['fPnG'].read_int(m.row(indices[0]))
            result[team] = (indices[0], value, arena.base+0x34,
                            struct.unpack_from('<I', core, arena.base+0x34)[0])
    doc._stored_payroll = result
    return result


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def scaled(total, factors):
    """Stored fPnG for a formula total: identity before the season, else int(f32(f32(total)*factor))."""
    if factors is None:
        return total
    found = {int(f32(f32(total)*factor)) for factor in factors}
    if len(found) != 1:
        raise ValueError('Saisonfaktor der Gehaltssumme ist für diesen Wert nicht eindeutig.')
    return found.pop()


def season_factors(pairs, required=None):
    """float32 factors 0 < f < 1 reproducing at least `required` (default: all) stored fPnG values.

    13.11.2026 (BeAGM7, 9 days into the season): fPnG of all 33 NHL teams equals
    int(f32(f32(formula)*f32(178/187))) exactly, i.e. the salary still outstanding this season.
    The factor is derived from the save, never assumed."""
    pairs = [(total, value) for total, value in pairs]
    required = len(pairs) if required is None else required
    if not pairs or any(total <= 0 for total, _ in pairs):
        return ()
    best, result = 0, []
    for total, value in sorted(pairs):
        bits = struct.unpack('<I', struct.pack('<f', value/total))[0]
        for b in range(bits-FACTOR_SEARCH_ULPS, bits+FACTOR_SEARCH_ULPS+1):
            factor = struct.unpack('<f', struct.pack('<I', b))[0]
            if not 0 < factor < 1 or factor in result:
                continue
            hits = sum(int(f32(f32(t)*factor)) == v for t, v in pairs)
            if hits >= required and hits >= best:
                result = [factor] if hits > best else result+[factor]
                best = hits
        if best == len(pairs):
            break
    return tuple(result)


def payroll_check(doc):
    """(formula totals, verified NHL teams, season factors or None) for the loaded save."""
    cached = getattr(doc, '_payroll_check', None)
    if cached is not None:
        return cached
    computed = totals(doc, original_state)
    stored = stored_totals(doc)
    exact = {team for team, (_, value, _, core) in stored.items()
             if value == computed.get(team, 0) and core >= value}
    verified, factors = exact, None
    if stored and exact != set(stored):
        # In season no total is written, so detection may tolerate teams already changed by an earlier
        # salary-only export (their fPnG keeps the old value); misdetection only leads to that safe path.
        found = season_factors(((computed.get(team, 0), value) for team, (_, value, _, _) in stored.items()),
                               required=-(-2*len(stored)//3))
        if found:
            verified, factors = set(stored), found
    cached = (computed, verified, factors)
    doc._payroll_check = cached
    if getattr(doc, '_verified_payroll', None) is None:
        doc._verified_payroll = verified
    return cached


def verified_teams(doc):
    """NHL teams whose roster total fPnG matches the formula (times the save's season factor)."""
    cached = getattr(doc, '_verified_payroll', None)
    return payroll_check(doc)[1] if cached is None else cached


def plan_payroll(doc, pending=None):
    """Payroll rewrites required by the staged changes (doc.pending by default)."""
    pending = doc.pending if pending is None else pending
    touched = {offset for offset, key in pending if offset >= 0 and key in TRACKED_KEYS}
    if not touched or doc.team_frame is None:
        return []
    before = totals(doc, original_state, touched)
    after = totals(doc, effective_state, touched)
    teams = sorted(t for t in set(before) | set(after) if before.get(t, 0) != after.get(t, 0))
    if not teams:
        return []
    stored = stored_totals(doc)
    verified = verified_teams(doc)
    m = roster_tables(doc)['MuLx'] if stored else None
    result = []
    for team in teams:
        if team not in stored:
            raise ValueError(f'{doc.team_name(team)}: keine eindeutige gespeicherte NHL-Gehaltssumme.')
        index, old, at, core = stored[team]
        if team not in verified:
            # Only the number gets German thousands dots (18.12.2026: replacing every comma broke the sentence
            # and with it the English translation).
            raise ValueError(f'{doc.team_name(team)}: gespeicherte Kadersumme {old:,} passt nicht zur belegten '
                             .replace(',', '.')+'Berechnung. Änderung abgebrochen, nichts übernommen.')
        delta = after.get(team, 0)-before.get(team, 0)
        if payroll_check(doc)[2] is not None:
            # In season: totals stay untouched. 13.11.2026 BeAGM7: writing them (fPnG with season factor, core
            # +same difference) made the save unloadable; salary only (probe S3) loads, the game shows the
            # recomputed total (81.325 Mio.), farm-team assignment works, NHL lebt (user, game-confirmed).
            continue
        new, new_core = old+delta, core+delta
        if not 0 <= new < (1 << m.fields['fPnG'].width) or not 0 <= new_core < 1 << 32:
            raise ValueError(f'{doc.team_name(team)}: Gehaltssumme außerhalb des gespeicherten Wertebereichs.')
        result.append(PayrollChange(team, old, new, index, at, core, new_core))
    return result


def apply_payroll(doc, streams, changes):
    if not changes:
        return
    m = roster_tables(doc)['MuLx']
    f = m.fields['fPnG']
    team = streams.setdefault(doc.team_frame, bytearray(doc.inner[doc.team_frame].decoded))
    core = streams.setdefault(doc.core_frame, bytearray(doc.inner[doc.core_frame].decoded))
    for change in changes:
        start = m.offset+m.row_start+change.mulx_index*m.row_size
        row = bytes(team[start:start+m.row_size])
        if f.read_int(row) != change.before:
            raise ValueError('Gehaltssumme wurde von einer anderen Änderung überschrieben.')
        team[start:start+m.row_size] = set_bits(row, f.bit, f.width, change.after)
        if struct.unpack_from('<I', core, change.core_at)[0] != change.core_before:
            raise ValueError('Gehaltssumme im Finanzbereich wurde von einer anderen Änderung überschrieben.')
        struct.pack_into('<I', core, change.core_at, change.core_after)


def scope_teams(doc, scope):
    """NHL organisations of a scope: 'all', 'cpu', 'custom' or one team id (user, 03.12.2026: per team)."""
    teams = {t for t in stored_totals(doc) if t in doc.team_records}
    if type(scope) is int:
        if scope not in teams:
            raise ValueError('Team hat keine eindeutige gespeicherte NHL-Gehaltssumme.')
        return {scope}
    if scope not in SCOPES:
        raise ValueError('Unbekannter Anwendungsbereich.')
    if scope == 'cpu':
        teams = {t for t in teams if not doc.team_records[t].custom}
    elif scope == 'custom':
        teams = {t for t in teams if doc.team_records[t].custom}
    return teams


def reduced(salary, percent):
    if salary < LEAGUE_MINIMUM:
        return salary
    units = (salary//SALARY_STEP*(100-percent)+50)//100
    return max(units*SALARY_STEP, LEAGUE_MINIMUM)


def contracted_salaries(doc, scope, rule):
    """Apply rule(salary) to contracted players of the selected NHL organisations (save values)."""
    teams = scope_teams(doc, scope)
    result = []
    for offset in doc.players:
        team, owner, status, _, _ = effective_state(doc, offset)
        salary = doc.original(offset, 'salary')
        if owner not in teams or status != 0 or salary <= 0:
            continue
        pending = doc.pending.get((offset, 'salary'))
        result.append(SalaryChange(offset, owner, salary, rule(salary), pending))
    return result


def salary_reduction(doc, percent, scope, above=0):
    """Contracted players of the selected NHL organisations, reduced from the save's values.

    `above` > 0 limits the reduction to salaries strictly above that value (07.11.2026: league-wide -15 % on
    all salaries crashed the game on 15 Sept; with a threshold of 3 M or more no two-way contract and no
    clamping to the league minimum is involved)."""
    if type(percent) is not int or not 1 <= percent <= MAX_PERCENT:
        raise ValueError(f'Reduzierung: ganze Zahl von 1 bis {MAX_PERCENT} %.')
    if type(above) is not int or not 0 <= above <= MAX_SALARY:
        raise ValueError('Untergrenze der Reduzierung ungültig.')
    changes = contracted_salaries(doc, scope, lambda salary: reduced(salary, percent))
    return [c for c in changes if c.before > above] if above else changes


def salary_cap(doc, maximum, scope):
    """Salaries above `maximum` set to it; only players above the limit are listed."""
    if type(maximum) is not int or not LEAGUE_MINIMUM <= maximum <= MAX_SALARY or maximum % SALARY_STEP:
        raise ValueError(f'Maximalgehalt: {LEAGUE_MINIMUM:,} bis {MAX_SALARY:,} $ in Schritten von '
                         f'{SALARY_STEP:,} $.'.replace(',', '.'))
    return [c for c in contracted_salaries(doc, scope, lambda salary: min(salary, maximum))
            if c.before > maximum]


def candidate_pending(doc, changes):
    pending = dict(doc.pending)
    for change in changes:
        if change.after == change.before:
            pending.pop((change.offset, 'salary'), None)
        else:
            pending[change.offset, 'salary'] = change.after
    return pending


def preview_payroll(doc, changes):
    """Team totals after staging `changes`, without staging them."""
    pending = candidate_pending(doc, changes)
    saved = doc.pending
    doc.pending = pending
    try:
        return plan_payroll(doc)
    finally:
        doc.pending = saved
