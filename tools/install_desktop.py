#!/usr/bin/env python3
"""Install the built GTK application and launchers for the current user."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

APP_ID = 'io.github.sixteend.VirtualSpeaker'
ROOT = Path(__file__).resolve().parent.parent


def entry_string(value):
    return str(value).replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')


def exec_argument(value):
    # Desktop Entry quoting is not shell quoting. Escape both its command-line
    # layer and its string layer; %% represents a literal percent character.
    quoted = ''.join('\\' + ch if ch in '\\"`$' else ch for ch in str(value))
    return entry_string('"' + quoted.replace('%', '%%') + '"')


def desktop_text(runtime):
    return '\n'.join((
        '[Desktop Entry]', 'Type=Application', 'Name=16d Virtual Speaker',
        'Comment=Spatial headphone audio and playback effects',
        'Exec=/usr/bin/python3 ' + exec_argument(runtime / 'launch.py'),
        'Icon=' + APP_ID, 'Terminal=false', 'StartupNotify=true',
        'StartupWMClass=' + APP_ID, 'Categories=AudioVideo;Audio;',
        'Keywords=16d;spatial;headphones;audio;', '',
    ))


def install(with_desktop=True):
    binary = ROOT / 'native/build/16d-processor'
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise SystemExit('Build the native processor first with native/build.sh.')
    data = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))).resolve()
    app_root = data / '16d'
    runtime = app_root / 'app'
    applications = data / 'applications'
    icon_dir = data / 'icons/hicolor/scalable/apps'
    for directory in (app_root, applications, icon_dir):
        directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.install-', dir=app_root) as temporary:
        stage = Path(temporary) / 'app'
        stage.mkdir()
        shutil.copytree(ROOT / 'virtual_speaker', stage / 'virtual_speaker',
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        (stage / 'native/build').mkdir(parents=True)
        shutil.copy2(binary, stage / 'native/build/16d-processor')
        shutil.copy2(ROOT / 'packaging/launch.py', stage / 'launch.py')
        desktop = Path(temporary) / (APP_ID + '.desktop')
        desktop.write_text(desktop_text(runtime))
        validator = shutil.which('desktop-file-validate')
        if validator:
            subprocess.run([validator, str(desktop)], check=True)
        previous = None
        if runtime.exists():
            previous = app_root / ('app-backup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
            runtime.rename(previous)
        try:
            stage.rename(runtime)
        except OSError:
            if previous is not None:
                previous.rename(runtime)
            raise
        icon = icon_dir / (APP_ID + '.svg')
        shutil.copy2(ROOT / 'packaging' / icon.name, icon)
        target = applications / desktop.name
        shutil.copy2(desktop, target)
        target.chmod(0o755)
        print('App menu:', target)
        if with_desktop:
            result = subprocess.run(['xdg-user-dir', 'DESKTOP'], check=True,
                                    capture_output=True, text=True)
            location = Path(result.stdout.strip())
            # XDG may point a disabled Desktop directory at HOME.
            if location.is_absolute() and location != Path.home():
                location.mkdir(parents=True, exist_ok=True)
                shortcut = location / desktop.name
                shutil.copy2(target, shortcut)
                shortcut.chmod(0o755)
                if shutil.which('gio'):
                    trust = subprocess.run(['gio', 'set', str(shortcut), 'metadata::trusted', 'true'],
                                           capture_output=True, text=True)
                    if trust.returncode:
                        print('Desktop shortcut created; choose Allow Launching if Ubuntu requests it.')
                print('Desktop shortcut:', shortcut)
    updater = shutil.which('update-desktop-database')
    if updater:
        subprocess.run([updater, str(applications)], check=True)
    print('Installed app:', runtime)
    print('Saved preferences and HRTF profiles are preserved. Playback starts stopped.')
    return runtime


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-desktop', action='store_true', help='Install only the app-menu entry')
    arguments = parser.parse_args()
    install(not arguments.no_desktop)
