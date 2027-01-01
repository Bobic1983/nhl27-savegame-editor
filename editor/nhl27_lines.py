"""Be a Pro: who takes the place in the lines of a player who leaves his team (01.01.2027).

The roster rows YQgr hold the lines: one bit for each of 87 places (l1c, pp_2ld, pk4_1rd, g2, ...), whether the player dresses ('rosterstatus'),
and the captain. In saves of the game during a season all 32 NHL and 32 farm teams have every place filled once, exactly 20 players
dressed and one captain; who does not dress has no place. The seven places 'three_...' belong to another mode, few teams have them. A new
Be a Pro (03.01.2026) has no places at all yet, for no team, only who dresses.

A player with a new club starts without any of it. In a franchise the game then sets the lines itself. In Be a Pro it seems not to: with
places missing on 29.09.2026 the simulation crashed after five players of Vancouver and Edmonton were swapped (the game drew a player out
of those on the ice, and there was none), and it did not get on with the own goalie sent down. So the editor fills the places.

Who comes in takes over whole sets of places: the best one available for the best one who left, if possible a goalie for a goalie, a defender
for a defender and a forward for a forward. It happens without a word; only a team without any goalie is refused.
GAME-CONFIRMED when written by the editor (01.01.2027): the same trade did not crash any more, and the own goalie started for the farm team.
"""
import struct
from collections import Counter

from nhl27_team_records import set_bits

DRESSED, OFFICE = 'hSZj', 'mCcl'
CAPTAIN, ASSISTANT = 1, 2
DEFENDER, GOALIE = 3, 4
THREES = frozenset(('bxyH', 'GobF', 'tbJa', 'oigE', 'wVhZ', 'WLFw', 'qxQe'))     # three_g1, g2, s1, s2, c, w, d
OTHER_WING = 5          # points a forward from another position has to be better


def group(position):
    return position if position in (DEFENDER, GOALIE) else 0


class Team:
    """The rows of one team after the moves, {player index: bytearray}, and the ones it had before."""
    def __init__(self, doc, table, team, before, after):
        self.doc, self.team, self.before, self.after = doc, team, before, after
        self.fields = table.fields
        self.places = [f for name, f in table.fields.items() if f.width == 1 and name != DRESSED]
        self.complete = self.is_complete(before)

    def is_complete(self, rows):
        return all(sum(field.read_int(row) for row in rows.values()) == 1 for field in self.places if field.name not in THREES)

    def read(self, row, name):
        return self.fields[name].read_int(row)

    def write(self, pid, name, value):
        field, row = self.fields[name], self.after[pid]
        row[:] = set_bits(row, field.bit, field.width, value)

    def player(self, pid):
        return offsets(self.doc)[pid]

    def value(self, pid, name):
        """doc.values() would ask for the roster plan that is being made."""
        key = self.player(pid), name
        return self.doc.pending.get(key, self.doc.original(*key))

    def overall(self, pid):
        return self.value(pid, 'active_overall')

    def injured(self, pid):
        return bool(self.value(pid, 'injury_date') or self.value(pid, 'injury_type'))

    def position(self, pid):
        return self.doc.position(self.player(pid))

    def dressed(self, rows):
        return [pid for pid, row in rows.items() if pid in offsets(self.doc) and self.read(row, DRESSED)]

    def held(self, row):
        return [field for field in self.places if field.read_int(row)]

    def give(self, pid, fields):
        for field in fields:
            self.after[pid][:] = set_bits(self.after[pid], field.bit, field.width, 1)
        self.write(pid, DRESSED, 1)

    def clear(self, pid):
        for field in self.places:
            self.after[pid][:] = set_bits(self.after[pid], field.bit, field.width, 0)
        self.write(pid, DRESSED, 0)

    def fill(self):
        """No place stays empty, whatever it takes (user 01.01.2027): first somebody free of the same kind, then any free skater, then one who
        dresses already and has the fewest places."""
        gone = sorted((pid for pid in self.dressed(self.before) if pid not in self.after), key=self.overall, reverse=True)
        mine = [pid for pid in self.after if pid in offsets(self.doc)]
        for left in gone:
            position = self.position(left)
            usable = [pid for pid in mine if (self.position(pid) == GOALIE) == (position == GOALIE)]
            if not usable:
                raise ValueError(f'{self.doc.team_name(self.team)} hätte danach keinen Torwart mehr. Bitte vorher einen holen.'
                                 if position == GOALIE else f'{self.doc.team_name(self.team)} hätte danach keine Feldspieler mehr.')
            best = max(usable, key=lambda pid: (
                not self.read(self.after[pid], DRESSED), group(self.position(pid)) == group(position), not self.injured(pid),
                -len(self.held(self.after[pid])) if self.read(self.after[pid], DRESSED) else 0,
                self.overall(pid)-OTHER_WING*(self.position(pid) != position), -pid))
            self.give(best, self.held(self.before[left]))

    def dress_own(self):
        """The player of the user plays: he takes the places of the best one who is not better than he is, otherwise of the weakest."""
        own = next((pid for pid in self.after if pid not in self.before and pid in offsets(self.doc)
                    and self.doc.own_player(self.player(pid))), None)
        if own is None or self.read(self.after[own], DRESSED):
            return
        rivals = sorted((pid for pid in self.dressed(self.after) if self.position(pid) == self.position(own)), key=self.overall)
        if rivals:
            other = ([pid for pid in rivals if self.overall(pid) <= self.overall(own)] or rivals[:1])[-1]
            places = self.held(self.after[other])
            self.clear(other)
            self.give(own, places)

    def appoint(self):
        """A new captain and assistants out of the dressed skaters; the captain is one of the assistants when there are any."""
        offices = {pid: self.read(row, OFFICE) for pid, row in self.after.items()}
        wanted = Counter(role for row in self.before.values() if (role := self.read(row, OFFICE)))
        skaters = sorted((pid for pid in self.dressed(self.after) if self.position(pid) != GOALIE), key=self.overall, reverse=True)
        if wanted[CAPTAIN] and CAPTAIN not in offices.values() and skaters:
            new = next((pid for pid in skaters if offices[pid] == ASSISTANT), skaters[0])
            offices[new] = CAPTAIN
            self.write(new, OFFICE, CAPTAIN)
        for pid in skaters:
            if sum(role == ASSISTANT for role in offices.values()) >= wanted[ASSISTANT]:
                break
            if not offices[pid]:
                offices[pid] = ASSISTANT
                self.write(pid, OFFICE, ASSISTANT)


def offsets(doc):
    if not hasattr(doc, '_offsets_by_index'):
        doc._offsets_by_index = {struct.unpack_from('<H', doc.stream, offset+0x8C)[0]: offset for offset in doc.players}
    return doc._offsets_by_index


def refill(doc, table, before, after, teams):
    """before, after: {player index: row} of all clubs; the rows in `after` are changed in place."""
    club = table.fields['dXSB']
    for number in sorted(teams):
        if doc.team_league(number) not in (0, 1):
            continue
        team = Team(doc, table, number, *({pid: row for pid, row in rows.items() if club.read_int(row) == number} for rows in (before, after)))
        team.fill()
        team.dress_own()
        team.appoint()
        if team.complete and not team.is_complete(team.after):
            raise ValueError(f'{doc.team_name(number)}: Die Reihen sind nach dem Kaderwechsel nicht vollständig.')
