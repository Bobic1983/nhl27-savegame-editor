"""Copy-only, multi-player editing using the verified size-preserving codec."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from io import BytesIO
import hashlib
import json
from pathlib import Path
import zipfile

from nhl25_records import (
    ACTIVE_ATTRIBUTE_OFFSETS, NATIONALITY_VALUES, VERIFIED_FRANCHISE_PLAYER_TYPE_VALUES,
    find_player_records,
)
from nhl_lz4 import Lz4Error, find_frames, patch_frame_decoded_same_size
from nhl_lz4_exact import patch_frame_balanced_size
from probe_nhl25_field_1ca import validate_terminal_rules


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    offset: int
    size: int = 1
    minimum: int = 0
    maximum: int = 255
    kind: str = "int"
    choices: dict | None = None
    group: str = "Stammdaten"

    def read(self, stream, start):
        raw = stream[start + self.offset:start + self.offset + self.size]
        if self.kind == "name":
            return raw.split(b"\0", 1)[0].decode("ascii")
        value = int.from_bytes(raw, "little")
        return value * 5000 if self.kind == "salary" else value + 1900 if self.kind == "year" else value

    def encode(self, value):
        if self.kind == "name":
            if not isinstance(value, str) or not value.strip() or "\0" in value:
                raise ValueError(f"{self.label}: Name darf nicht leer sein.")
            try:
                raw = value.encode("ascii")
            except UnicodeEncodeError:
                raise ValueError(f"{self.label}: Nur ASCII-Zeichen werden unterstützt.") from None
            if any(not 32 <= byte < 127 for byte in raw):
                raise ValueError(f"{self.label}: Steuerzeichen sind nicht zulässig.")
            if len(raw) >= self.size:
                raise ValueError(f"{self.label}: maximal {self.size - 1} Zeichen.")
            return raw.ljust(self.size, b"\0")
        if type(value) is not int or not self.minimum <= value <= self.maximum:
            raise ValueError(f"{self.label}: ganze Zahl von {self.minimum} bis {self.maximum} erforderlich.")
        if self.choices is not None and value not in self.choices:
            raise ValueError(f"{self.label}: Dieser Wert ist nicht zum Schreiben freigegeben.")
        if self.kind == "salary":
            if value % 5000:
                raise ValueError("Gehalt muss in Schritten von 5.000 angegeben werden.")
            value //= 5000
        elif self.kind == "year":
            value -= 1900
        return value.to_bytes(self.size, "little")


TYPE_LABELS = dict(VERIFIED_FRANCHISE_PLAYER_TYPE_VALUES)
TYPE_LABELS[3] = "Vollstrecker (Verteidiger)"
TYPE_LABELS[4] = "2-Way-Verteidiger / Motor (Kontext)"
TYPE_LABELS[10] = "Vollstrecker (Stürmer)"
FIELDS = [
    Field("first_name", "Vorname", 0x28, 25, kind="name"),
    Field("last_name", "Nachname", 0x41, 25, kind="name"),
    Field("jersey", "Trikotnummer", 0x16C, maximum=99),
    Field("nationality", "Nationalität", 0x161, choices=NATIONALITY_VALUES),
    Field("birth_year", "Geburtsjahr", 0x12D, minimum=1900, maximum=2155, kind="year"),
    Field("player_type", "Spielertyp", 0x1D7, choices=TYPE_LABELS),
    Field("potential", "Potentialspanne", 0x1CD, choices={0: "Franchise", 1: "Elite"}),
    Field("precision", "Potentialpräzision", 0x1CA, choices={0: "Hoch", 1: "Mitt. (1)", 2: "Mitt. (2)", 3: "Mitt. (3)", 4: "Niedrig (4)", 5: "Niedrig (5)"}),
    Field("draft_year", "Draftjahr", 0x14B, minimum=1900, maximum=2154, kind="year"),
    Field("draft_round", "Draftrunde", 0x149, maximum=7),
    Field("draft_pick", "Gesamt-Draftposition", 0x9C, maximum=255),
    Field("salary", "Jahresgehalt", 0x98, 2, maximum=65535*5000, kind="salary", group="Vertrag"),
    Field("term", "Restlaufzeit (Jahre)", 0x144, maximum=8, group="Vertrag"),
    Field("contract_type", "Vertragsart", 0x163, choices={0: "1-Way", 1: "2-Way"}, group="Vertrag"),
]
RATING_LABELS = ["Aggressivität", "Beweglichkeit", "Defensivbewusstsein", "Ausdauer", "Gesamtstärke", "Passen", "Abgeklärtheit", "Geschwindigkeit", "Beschleunigung", "Balance", "Körperchecks", "Belastbarkeit", "Deking", "Disziplin", "Bullys", "Kämpfen", "Hand-Auge", "Offensivbewusstsein", "Puckkontrolle", "Schussblocken", "Schlagschussgenauigkeit", "Schlagschusskraft", "Stockchecks", "Stärke", "Handgelenkschussgenauigkeit", "Handgelenkschusskraft"]
FIELDS += [Field(key, label, offset, maximum=99, group="Attribute")
           for (key, offset), label in zip(ACTIVE_ATTRIBUTE_OFFSETS.items(), RATING_LABELS)]
FIELD_MAP = {f.key: f for f in FIELDS}


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def decode(data):
    frames = find_frames(data)
    if len(frames) != 1:
        raise ValueError("Genau ein äußerer LZ4-Frame erwartet.")
    inner = find_frames(frames[0].decoded)
    if len(inner) != 10:
        raise ValueError("Genau zehn innere LZ4-Frames erwartet.")
    return frames[0], inner


class EditorDocument:
    def __init__(self, source: Path):
        self.source = Path(source).resolve()
        file_bytes = self.source.read_bytes()
        self.source_file_hash = digest(file_bytes)
        if self.source.suffix.lower() == ".zip":
            with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
                if archive.namelist().count("DATA") != 1:
                    raise ValueError("ZIP muss genau einen Eintrag namens DATA enthalten.")
                self.data = archive.read("DATA")
        else:
            self.data = file_bytes
        self.outer, self.inner = decode(self.data)
        self.stream = self.inner[3].decoded
        self.players = {p.offset: p for p in find_player_records(self.stream)}
        if not self.players:
            raise ValueError("Keine unterstützten Spielerrecords gefunden.")
        self.pending = {}

    def original(self, offset, key):
        if offset not in self.players:
            raise ValueError("Unbekannter Spieler.")
        field = FIELD_MAP[key]
        return field.read(self.stream, offset)

    def values(self, offset):
        return {f.key: self.pending.get((offset, f.key), self.original(offset, f.key)) for f in FIELDS}

    def stage(self, offset, values):
        if offset not in self.players:
            raise ValueError("Unbekannter Spieler.")
        staged = dict(self.pending)
        for key, value in values.items():
            field = FIELD_MAP[key]
            if value == self.original(offset, key):
                staged.pop((offset, key), None)
                continue
            # Preserve unknown existing values; only new values are validated.
            field.encode(value)
            staged[offset, key] = value
        year = staged.get((offset, "birth_year"), self.original(offset, "birth_year"))
        date(year, self.stream[offset + 0x12B] + 1, self.stream[offset + 0x12A] + 1)
        self.pending = staged

    def changes(self):
        return [{"player": self.players[offset].full_name, "record_offset": hex(offset),
                 "field": key, "label": FIELD_MAP[key].label,
                 "before": self.original(offset, key), "after": value}
                for (offset, key), value in sorted(self.pending.items())]

    def build(self, progress=lambda message: None):
        if not self.pending:
            raise ValueError("Keine Änderungen vorgemerkt.")
        expected = bytearray(self.stream)
        for (offset, key), value in self.pending.items():
            field = FIELD_MAP[key]
            raw = field.encode(value)
            expected[offset+field.offset:offset+field.offset+len(raw)] = raw
        progress("Spielerdaten werden größengetreu kodiert …")
        method = "literal_same_size"
        try:
            payload = patch_frame_decoded_same_size(self.outer.decoded, self.inner[3].offset, bytes(expected))
        except Lz4Error:
            method = "balanced_same_size"
            payload = patch_frame_balanced_size(self.outer.decoded, self.inner[3].offset, bytes(expected))
        progress("Äußerer Container wird größengetreu kodiert …")
        result = patch_frame_balanced_size(self.data, self.outer.offset, payload)
        progress("Alle zehn Streams und Prüfsummen werden geprüft …")
        outer, inner = decode(result)
        if len(result) != len(self.data) or (outer.offset, outer.end) != (self.outer.offset, self.outer.end):
            raise ValueError("Dateigröße oder äußere Framegrenzen verändert.")
        counts = []
        for index, (before, after) in enumerate(zip(self.inner, inner)):
            wanted = bytes(expected) if index == 3 else before.decoded
            if after.decoded != wanted or (before.offset, before.end) != (after.offset, after.end):
                raise ValueError(f"Unbeabsichtigte Änderung in Stream {index}.")
            counts.append(sum(a != b for a, b in zip(before.decoded, after.decoded)))
        if result[:outer.offset] != self.data[:outer.offset] or result[outer.end:] != self.data[outer.end:]:
            raise ValueError("Daten außerhalb des Containers verändert.")
        checked = validate_terminal_rules(result, outer)
        checked += sum(validate_terminal_rules(outer.decoded, frame) for frame in inner)
        return result, {"source": str(self.source), "source_file_sha256": self.source_file_hash,
                        "source_data_sha256": digest(self.data), "output_data_sha256": digest(result),
                        "data_size": len(result), "changes": self.changes(),
                        "decoded_byte_differences_per_stream": counts, "inner_encoding": method,
                        "frame_boundaries_preserved": True, "compressed_blocks_terminal_rules_checked": checked,
                        "in_game_test": "pending", "format": "NHL25 nested LZ4, stream03 player records"}

    def export(self, folder: Path, progress=lambda message: None):
        folder = Path(folder).resolve()
        if folder.exists():
            raise ValueError("Bitte einen neuen Ausgabeordner wählen; vorhandene Ordner werden nicht überschrieben.")
        result, report = self.build(progress)
        if digest(self.source.read_bytes()) != self.source_file_hash:
            raise ValueError("Die Quelldatei wurde seit dem Öffnen verändert. Bitte neu laden.")
        folder.mkdir()  # Exclusive creation; never overwrite an existing export.
        created = []
        try:
            for name, content in (("DATA", result), ("verification.json", (json.dumps(report, indent=2, ensure_ascii=False)+"\n").encode("utf-8")),
                                  ("LESEN.txt", "DATA nur in denselben Franchise-Slot einsetzen, aus dem die Quelle stammt.\nOriginal sichern, DATA ersetzen, sauber unmounten, dann im Spiel prüfen.\nDieser Export wurde lokal geprüft; die Anzeige im Spiel ist noch zu bestätigen.\n".encode("utf-8"))):
                path = folder / name
                with path.open("xb") as out:
                    created.append(path)
                    out.write(content)
            if (folder / "DATA").read_bytes() != result:
                raise ValueError("Rückleseprüfung fehlgeschlagen.")
        except Exception:
            for path in reversed(created):
                path.unlink()
            folder.rmdir()
            raise
        return folder / "DATA", report
