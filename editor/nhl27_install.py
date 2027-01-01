"""Puts a saved pair (DATA and INDEX) back into the save folder of the PC port (30.12.2026).

The editor itself only ever writes into a new folder. This is the one place that changes a save of the game, and only after the user
said yes to it. It needs an export with its untouched copy in original/, and it changes nothing when the save is no longer the one that was
opened, or when the files in the export are not the ones that were checked. The game may be open: it reads a save only when it is loaded, so
the save has to be loaded again there (31.12.2026). Since 01.01.2027 the editor does not ask about that any more (wish of the user).
"""
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from nhl27_gamefiles import port_folder

PAIR = ('DATA', 'INDEX')


class InstallError(ValueError):
    pass


def save_folder(source):
    """Folder of the save of the PC port that DATA was opened from, or None (console save, copy, export)."""
    folder = Path(source).resolve().parent
    return folder if port_folder(folder) and all((folder/name).is_file() for name in PAIR) else None


def game_name(folder):
    """The game counts from 1, the folders from 0: BeAGM0 is „Franchise-Modus 1“."""
    match = re.fullmatch(r'(BeAGM|BeAPro)(\d+)', Path(folder).name)
    if not match:
        return Path(folder).name
    number = int(match[2])
    name = f"{'Franchise-Modus' if match[1] == 'BeAGM' else 'Be a Pro'} {number+1} (Ordner {match[0]})"
    return name+' – automatische Sicherung des Spiels' if 12 <= number <= 14 else name


def sums(folder):
    return [hashlib.sha256((Path(folder)/name).read_bytes()).hexdigest() for name in PAIR]


def install(export, target):
    """Replaces DATA and INDEX in `target` by the pair in `export`, both or none."""
    export, target = Path(export), Path(target)
    report = json.loads((export/'verification.json').read_text(encoding='utf-8'))
    wanted, before = sums(export), sums(export/'original')
    if wanted != [report['output_data_sha256'], report['output_index_sha256']]:
        raise InstallError('Der gespeicherte Ordner passt nicht zu seinem Prüfbericht. Nichts geändert.')
    if sums(target) != before:
        raise InstallError('Der Spielstand im Spiel ist inzwischen ein anderer. Bitte neu öffnen. Nichts geändert.')
    copies = [target/(name+'.neu') for name in PAIR]
    try:
        for name, copy in zip(PAIR, copies):
            shutil.copyfile(export/name, copy)
        if [hashlib.sha256(copy.read_bytes()).hexdigest() for copy in copies] != wanted:
            raise InstallError('Kopie fehlerhaft. Nichts geändert.')
        if sums(target) != before:
            raise InstallError('Das Spiel hat gerade gespeichert. Bitte neu öffnen. Nichts geändert.')
        try:
            for name, copy in zip(PAIR, copies):
                os.replace(copy, target/name)
            if sums(target) != wanted:
                raise OSError('Rückleseprüfung')
        except OSError as error:
            for name in PAIR:
                shutil.copyfile(export/'original'/name, target/name)
            if sums(target) != before:
                raise InstallError(f'Austausch fehlgeschlagen ({error}). Bitte DATA und INDEX aus original/ von Hand zurücklegen.') from None
            raise InstallError(f'Austausch fehlgeschlagen ({error}). Der alte Stand ist wieder da.') from None
    finally:
        for copy in copies:
            copy.unlink(missing_ok=True)
