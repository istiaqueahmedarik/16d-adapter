"""Window + native graph checks using disposable null outputs, never hardware removal.

The null outputs refer to an existing audio device only for discovery. Their
support.null-audio-sink ports do not feed that device or any physical output.
"""
import array
import math
import pathlib
import subprocess
import tempfile
import time
import wave
import unittest
from unittest.mock import patch

import test_window as fixture
from test_window import controls, default_outputs, graph, settle, speaker_nodes, assert_defaults_preserved
from gi.repository import Gtk


def properties(obj):
    return obj.get('info', {}).get('props', {})


class SwitchingTest(fixture.WindowFixture):
    def setUp(self):
        self.application.preferences.path.unlink(missing_ok=True)
        self.before = default_outputs()
        self.names = []
        hardware = next((o for o in graph() if o['type'].endswith(':Device')
                         and properties(o).get('device.api') in ('alsa', 'bluez5')), None)
        if hardware is None:
            self.skipTest('Native fixture needs an existing audio Device for discovery')
        self.hardware = hardware['id']
        self.create_output('a')
        self.create_output('b')
        self.application.activate()
        self.window = self.application.get_active_window()
        widgets = list(controls(self.window))
        self.selector = next(w for w in widgets if isinstance(w, Gtk.DropDown))
        self.start = next(w for w in widgets if isinstance(w, Gtk.Button) and w.get_label() == 'Start')
        self.stop = next(w for w in widgets if isinstance(w, Gtk.Button) and w.get_label() == 'Stop')

    def create_output(self, suffix, profile_device=None):
        name = '16d.test.switch-' + suffix
        subprocess.run(['pw-cli', 'create-node', 'adapter',
                        '{ factory.name = support.null-audio-sink node.name = "' + name +
                        '" node.description = "16d Test ' + suffix.upper() +
                        '" media.class = Audio/Sink device.id = ' + str(self.hardware) +
                        ' node.autoconnect = false priority.session = 0 object.linger = true'
                        ' audio.position = [ FL FR ] ' +
                        ('card.profile.device = ' + str(profile_device) if profile_device is not None else '') +
                        ' }'], check=True, capture_output=True)
        self.names.append(name)
        settle(lambda: self.output(suffix) is not None)

    def output(self, suffix):
        return next((o for o in graph() if properties(o).get('node.name') == '16d.test.switch-' + suffix), None)

    def remove_output(self, suffix):
        subprocess.run(['pw-cli', 'destroy', str(self.output(suffix)['id'])], check=True, capture_output=True)
        settle(lambda: self.output(suffix) is None)

    def select(self, suffix):
        description = '16d Test ' + suffix.upper()
        settle(lambda: any(self.selector.get_model().get_string(i) == description
                           for i in range(self.selector.get_model().get_n_items())))
        self.selector.set_selected(next(i for i in range(self.selector.get_model().get_n_items())
                                        if self.selector.get_model().get_string(i) == description))

    def links(self):
        nodes = graph()
        processor = next((o for o in nodes if o['type'].endswith(':Node')
                          and properties(o).get('node.name', '').startswith('16d.processor.')), None)
        if processor is None:
            return []
        return [o for o in nodes if o.get('info', {}).get('output-node-id') == processor['id']]

    def tearDown(self):
        if hasattr(self, 'window'):
            self.window.close()
            settle(lambda: not speaker_nodes())
        for name in self.names:
            obj = next((o for o in graph() if properties(o).get('node.name') == name), None)
            if obj:
                subprocess.run(['pw-cli', 'destroy', str(obj['id'])], check=True, capture_output=True)
        assert_defaults_preserved(self, self.before)

    def test_graph_control_failure_keeps_sink_silent_until_explicit_recovery(self):
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)
        serial = properties(speaker_nodes()[0])['object.serial']
        # Fault at OS boundary: pw-dump timeout while native server remains alive.
        real = subprocess.check_output
        def fail_dump(command, *args, **kwargs):
            if command == ['pw-dump']:
                raise subprocess.TimeoutExpired(command, 3)
            return real(command, *args, **kwargs)
        with patch('subprocess.check_output', side_effect=fail_dump):
            deadline = time.monotonic() + .7
            while time.monotonic() < deadline:
                while fixture.GLib.MainContext.default().pending():
                    fixture.GLib.MainContext.default().iteration(False)
                time.sleep(.02)
        settle(lambda: not self.links())
        self.assertEqual(properties(speaker_nodes()[0])['object.serial'], serial)
        self.assertFalse(self.start.get_sensitive())
        self.start.emit('clicked')
        self.assertEqual(self.links(), [])
        # Explicit output reselection is recovery; elapsed time alone is not.
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)

    def test_stop_needs_no_dump_or_disconnect_command_and_preserves_sink(self):
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)
        serial = properties(speaker_nodes()[0])['object.serial']
        # Simulate both failing external control commands. Stop must use its
        # independent native ownership boundary, not destroy the playback sink.
        real_run = subprocess.run
        real_output = subprocess.check_output
        def fail_output(command, *args, **kwargs):
            if command == ['pw-dump']:
                raise subprocess.TimeoutExpired(command, 3)
            return real_output(command, *args, **kwargs)
        def fail_disconnect(command, *args, **kwargs):
            if command[:2] == ['pw-link', '-d']:
                raise subprocess.TimeoutExpired(command, 3)
            return real_run(command, *args, **kwargs)
        with patch('subprocess.check_output', side_effect=fail_output), patch('subprocess.run', side_effect=fail_disconnect):
            self.stop.emit('clicked')
        settle(lambda: not self.links())
        self.assertEqual(properties(speaker_nodes()[0])['object.serial'], serial)
        self.assertFalse(self.start.get_sensitive())
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)

    def test_same_node_profile_change_revokes_selection_and_does_not_resume(self):
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)
        serial = properties(self.output('a'))['object.serial']
        real = subprocess.check_output
        def changed_profile(command, *args, **kwargs):
            data = real(command, *args, **kwargs)
            if command == ['pw-dump']:
                import json
                nodes = json.loads(data)
                hardware = next(o for o in nodes if o['id'] == self.hardware)
                hardware['info']['params']['Profile'][0]['index'] += 1000
                return json.dumps(nodes).encode()
            return data
        with patch('subprocess.check_output', side_effect=changed_profile):
            settle(lambda: not self.stop.get_sensitive())
        self.assertEqual(properties(self.output('a'))['object.serial'], serial)
        self.assertEqual(self.links(), [])
        self.assertEqual(self.selector.get_selected(), 0)
        self.start.emit('clicked')
        self.assertEqual(self.links(), [])

    def test_switch_while_forwarding_moves_only_to_new_output(self):
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)
        serial = properties(speaker_nodes()[0])['object.serial']
        self.select('b')
        settle(lambda: len(self.links()) == 2 and
               {o['info']['input-node-id'] for o in self.links()} == {self.output('b')['id']})
        self.assertTrue(self.stop.get_sensitive())
        self.assertEqual(properties(speaker_nodes()[0])['object.serial'], serial)

    def test_disconnect_reconnect_requires_selection_and_start(self):
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)
        old_serial = properties(self.output('a'))['object.serial']
        self.remove_output('a')
        settle(lambda: not self.stop.get_sensitive() and not self.start.get_sensitive())
        self.assertEqual(self.links(), [])
        labels = [w.get_label() for w in controls(self.window) if isinstance(w, Gtk.Label)]
        self.assertTrue(any('disconnected' in label for label in labels))
        self.create_output('a')
        self.assertNotEqual(properties(self.output('a'))['object.serial'], old_serial)
        settle(lambda: self.selector.get_model().get_n_items() > 2)
        self.assertEqual(self.selector.get_selected(), 0)
        self.assertFalse(self.start.get_sensitive())
        # Even an activation delivered to the disabled button cannot bypass reselection.
        self.start.emit('clicked')
        self.assertEqual(self.links(), [])
        self.select('a')
        self.assertEqual(self.links(), [])
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)

    def test_select_while_stopped_keeps_silence(self):
        self.select('a')
        self.select('b')
        self.assertEqual(self.links(), [])
        self.assertTrue(self.start.get_sensitive())
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)
        self.stop.emit('clicked')
        self.select('a')
        self.assertEqual(self.links(), [])

    def test_output_on_explicitly_unavailable_route_cannot_be_selected(self):
        device = next(o for o in graph() if o['id'] == self.hardware)
        route = next((r for r in device['info'].get('params', {}).get('EnumRoute', [])
                      if r.get('direction') == 'Output' and r.get('available') == 'no'
                      and r.get('devices')), None)
        if route is None:
            self.skipTest('No declared unavailable hardware route to model safely')
        self.create_output('unavailable', route['devices'][0])
        # Wait for device-list refresh through a known newly added available output.
        self.create_output('c')
        self.select('c')
        self.assertNotIn('16d Test UNAVAILABLE',
                         [self.selector.get_model().get_string(i)
                          for i in range(self.selector.get_model().get_n_items())])

    def test_lost_output_channel_latches_silence_until_explicit_selection(self):
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)
        # Model a route/profile tearing down a port link without removing the node.
        subprocess.run(['pw-link', '-d', str(self.links()[0]['id'])], check=True, capture_output=True)
        settle(lambda: not self.start.get_sensitive() and not self.stop.get_sensitive())
        self.assertEqual(self.links(), [])
        self.assertEqual(self.selector.get_selected(), 0)
        self.select('a')
        self.assertEqual(self.links(), [])
        self.start.emit('clicked')
        settle(lambda: len(self.links()) == 2)

    def test_live_signal_obeys_repeated_stop_switch_and_volume(self):
        """Software monitor evidence only: no signal reaches physical ports."""
        with tempfile.TemporaryDirectory(prefix='16d-signal-') as temporary:
            root = pathlib.Path(temporary)
            tone = root / 'tone.wav'
            samples = array.array('h', (int(3000 * math.sin(2 * math.pi * 440 * i / 48000))
                                       for i in range(48000)))
            with wave.open(str(tone), 'wb') as output:
                output.setparams((1, 2, 48000, 0, 'NONE', 'not compressed'))
                output.writeframes(samples.tobytes() * 180)
            self.select('a')
            self.start.emit('clicked')
            settle(lambda: len(self.links()) == 2)
            self.assertEqual({link['info']['input-node-id'] for link in self.links()},
                             {self.output('a')['id']})
            # Target by serial and forbid reconnect/fallback. Kill source before
            # window cleanup so session-manager post-quit routing is never tested.
            serial = properties(speaker_nodes()[0])['object.serial']
            started = time.monotonic()
            player = subprocess.Popen(['pw-play', '--target', str(serial),
                                       '--properties', 'node.dont-fallback=true node.dont-reconnect=true',
                                       str(tone)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                def level(suffix):
                    path = root / 'recording.wav'
                    target = properties(self.output(suffix))['object.serial']
                    recorder = subprocess.Popen([
                        'pw-record', '--target', str(target), '--properties',
                        'stream.capture.sink=true node.dont-fallback=true node.dont-reconnect=true',
                        '--rate', '48000', '--channels', '2', '--format', 's16',
                        '--sample-count', '24000', str(path)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                    try:
                        settle(lambda: recorder.poll() is not None)
                        # Installed pw-cat exits 1 on reaching --sample-count;
                        # validate the full WAV below, rather than infer success.
                        self.assertIn(recorder.returncode, (0, 1), recorder.stderr.read().decode())
                    finally:
                        if recorder.poll() is None:
                            recorder.terminate()
                        recorder.communicate(timeout=3)
                    with wave.open(str(path), 'rb') as captured:
                        self.assertEqual(captured.getparams()[:3], (2, 2, 48000))
                        self.assertEqual(captured.getnframes(), 24000)
                        values = array.array('h', captured.readframes(captured.getnframes()))
                    # Ignore start-up transient; this is signal presence, not delay.
                    values = values[len(values)//2:]
                    self.assertGreater(len(values), 1000)
                    return math.sqrt(sum(v*v for v in values) / len(values))

                full = level('a')
                self.assertGreater(full, 100)
                self.assertLess(level('b'), 1)
                # Native server volume on the owned sink uses the same Props
                # boundary as desktop volume controls; no hardware volume changes.
                subprocess.run(['wpctl', 'set-volume', str(speaker_nodes()[0]['id']),
                                '0.25'], check=True, capture_output=True)
                quiet = level('a')
                self.assertLess(quiet, full * 0.5)
                self.assertGreater(quiet, 1)
                subprocess.run(['wpctl', 'set-volume', str(speaker_nodes()[0]['id']),
                                '1.0'], check=True, capture_output=True)
                subprocess.run(['wpctl', 'set-mute', str(speaker_nodes()[0]['id']),
                                '1'], check=True, capture_output=True)
                self.assertLess(level('a'), 1)
                subprocess.run(['wpctl', 'set-mute', str(speaker_nodes()[0]['id']),
                                '0'], check=True, capture_output=True)
                for _ in range(3):
                    self.stop.emit('clicked')
                    self.assertEqual(self.links(), [])
                    self.assertLess(level('a'), 1)
                    self.select('b')
                    self.assertEqual(self.links(), [])
                    self.start.emit('clicked')
                    settle(lambda: len(self.links()) == 2)
                    self.assertGreater(level('b'), 100)
                    self.assertLess(level('a'), 1)
                    self.select('a')
                    settle(lambda: len(self.links()) == 2)
                    self.assertGreater(level('a'), 100)
                    self.assertLess(level('b'), 1)
                self.remove_output('a')
                settle(lambda: not self.start.get_sensitive() and not self.stop.get_sensitive())
                self.assertEqual(self.links(), [])
                self.assertLess(level('b'), 1)
                self.create_output('a')
                self.assertEqual(self.selector.get_selected(), 0)
                self.assertLess(level('a'), 1)
                self.select('a')
                self.start.emit('clicked')
                settle(lambda: len(self.links()) == 2)
                self.assertGreater(level('a'), 100)
                self.assertIsNone(player.poll(), 'Playback must continue through lifecycle checks')
                print(f'\nSoftware monitor: full RMS={full:.1f}; quarter volume RMS={quiet:.1f}; '
                      f'3 stop/start/switch cycles plus removal/recovery; source duration={time.monotonic()-started:.1f}s; '
                      'unselected/stopped RMS<1 PCM unit')
            finally:
                if player.poll() is None:
                    player.terminate()
                player.communicate(timeout=3)
