"""Validated, versioned listener preferences; no output routing is persisted."""
import copy
import json
import math
import os
from pathlib import Path
import tempfile
import secrets


PRESETS = {
    'Small Room': (.18, .6),
    'Large Room': (.25, 1.4),
    'Cinema Hall': (.30, 2.4),
    'Large Mall': (.38, 3.8),
    'Cathedral': (.45, 6.0),
}
MAX_EFFECTS = 8
POSITIONS = ('3D orbit', 'Front', 'Behind', 'Above', 'Below', 'Left', 'Right')
HRTF_PROFILES = {'kemar': 'A · KEMAR', 'sonicom-p0002': 'B · SONICOM P0002'}


def hrtf_name(settings):
    return 'Custom profile override' if 'SIXTEEND_HRTF' in os.environ else HRTF_PROFILES[settings['hrtf_profile']]


def hrtf_dataset(settings):
    """Resolve an explicit override or the saved, locally installed profile."""
    if 'SIXTEEND_HRTF' in os.environ:
        return os.environ['SIXTEEND_HRTF']
    if settings.get('hrtf_profile', 'kemar') == 'sonicom-p0002':
        root = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share')))
        return str(root / '16d/hrtf/sonicom-p0002.sofa')
    return '/usr/share/libmysofa/MIT_KEMAR_normal_pinna.sofa'


def defaults():
    return {'version': 1, 'master_db': 0.0, 'muted': False, 'chain': [], 'hrtf_profile': 'kemar'}


def new_effect(kind, chain):
    used = {e['id'] for e in chain}
    ident = secrets.randbelow(2147483647) + 1
    while ident in used:
        ident = secrets.randbelow(2147483647) + 1
    entry = {'id': ident,
             'kind': kind, 'enabled': True}
    if kind == '16D':
        entry.update(period=12.0, intensity=.6, direction=-1, room=.2, position=0)
    elif kind == 'Reverb':
        entry.update(preset='Cinema Hall', amount=.30, decay=2.4)
    else:
        raise ValueError('Unknown playback effect')
    return entry


def validate(value):
    """Return an independent canonical copy, rejecting malformed/unbounded data."""
    def number(v, lo, hi):
        if type(v) not in (int, float) or not lo <= v <= hi or not math.isfinite(v):
            raise ValueError('Invalid effect setting')
        return float(v)

    if not isinstance(value, dict) or type(value.get('version')) is not int or value.get('version') != 1:
        raise ValueError('Unsupported settings version')
    result = defaults()
    profile = value.get('hrtf_profile', 'kemar')
    if not isinstance(profile, str) or profile not in HRTF_PROFILES:
        raise ValueError('Unknown spatial profile')
    result['hrtf_profile'] = profile
    result['master_db'] = number(value.get('master_db'), -60, 18)
    if type(value.get('muted')) is not bool:
        raise ValueError('Invalid mute setting')
    result['muted'] = value['muted']
    entries = value.get('chain')
    if not isinstance(entries, list) or len(entries) > MAX_EFFECTS:
        raise ValueError('An effect chain supports up to eight entries')
    ids = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError('Invalid chain entry')
        ident = entry.get('id')
        if type(ident) is not int or not 1 <= ident <= 2147483647 or ident in ids:
            raise ValueError('Invalid or duplicate effect identity')
        ids.add(ident)
        if type(entry.get('enabled')) is not bool:
            raise ValueError('Invalid effect enable setting')
        e = {'id': ident, 'kind': entry.get('kind'), 'enabled': entry['enabled']}
        if e['kind'] == '16D':
            e.update(period=number(entry.get('period'), 3, 30),
                     intensity=number(entry.get('intensity'), 0, 1),
                     room=number(entry.get('room'), 0, 1))
            if type(entry.get('direction')) is not int or entry['direction'] not in (-1, 1):
                raise ValueError('Invalid orbit direction')
            e['direction'] = entry['direction']
            position = entry.get('position', 0)
            if type(position) is not int or not 0 <= position < len(POSITIONS):
                raise ValueError('Invalid spatial position')
            e['position'] = position
        elif e['kind'] == 'Reverb':
            if entry.get('preset') not in PRESETS:
                raise ValueError('Unknown reverb preset')
            e.update(preset=entry['preset'], amount=number(entry.get('amount'), 0, 1),
                     decay=number(entry.get('decay'), .1, 12))
        else:
            raise ValueError('Unknown playback effect')
        result['chain'].append(e)
    return result


def command(settings):
    s = validate(settings)
    parts = ['chain2', str(s['master_db']), str(int(s['muted'])), str(len(s['chain']))]
    for e in s['chain']:
        parts.extend(map(str, (e['id'], 1 if e['kind'] == '16D' else 2, int(e['enabled']),
            e.get('period', 12), e.get('intensity', .6), e.get('direction', -1),
            e.get('room', .2), list(PRESETS).index(e.get('preset', 'Cinema Hall')),
            e.get('amount', .3), e.get('decay', 2.4), e.get('position', 0))))
    return ' '.join(parts) + '\n'


class Preferences:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path(os.environ.get('XDG_CONFIG_HOME',
                         str(Path.home() / '.config'))) / '16d' / 'settings.json'

    def load(self):
        try:
            if self.path.stat().st_size > 65536:
                raise ValueError('Settings file is too large')
            return validate(json.loads(self.path.read_text())), None
        except FileNotFoundError:
            return defaults(), None
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            return defaults(), f'Saved settings could not be loaded: {exc}. Using defaults.'

    def save(self, settings):
        data = validate(copy.deepcopy(settings))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        filename = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', dir=self.path.parent,
                                              prefix='.settings-', delete=False) as out:
                filename = out.name
                json.dump(data, out, indent=2, allow_nan=False)
                out.write('\n')
                out.flush()
                os.fsync(out.fileno())
            os.replace(filename, self.path)
        finally:
            if filename and os.path.exists(filename):
                os.unlink(filename)
