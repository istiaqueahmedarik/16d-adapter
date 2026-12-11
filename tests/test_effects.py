"""Real GTK -> native graph/output seam, using isolated disposable outputs."""
import unittest
import subprocess
import test_window as fixture
from test_window import controls, graph, settle, speaker_nodes
import test_switching as switching
from test_switching import properties
from gi.repository import Gtk


class EffectsTest(fixture.WindowFixture):
    setUp = switching.SwitchingTest.setUp
    tearDown = switching.SwitchingTest.tearDown
    create_output = switching.SwitchingTest.create_output
    output = switching.SwitchingTest.output
    select = switching.SwitchingTest.select
    links = switching.SwitchingTest.links

    def effect_selector(self):
        return next(w for w in controls(self.window) if isinstance(w, Gtk.DropDown)
                    and w.get_model().get_string(0) == 'Bypass')

    def test_explicit_effect_start_owns_complete_path_and_stop_preserves_sink(self):
        effect = self.effect_selector()
        self.assertEqual(effect.get_selected(), 0)
        self.assertEqual(self.links(), [])
        self.assertFalse(self.start.get_sensitive())
        self.select('a')
        effect.set_selected(1)
        self.assertEqual(self.links(), [])
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())
        nodes = graph()
        processor = next(o for o in nodes if o['type'].endswith(':Node') and properties(o).get('node.name', '').startswith('16d.processor.'))
        source = speaker_nodes()[0]
        source_links = [o for o in nodes if o.get('info', {}).get('output-node-id') == source['id']]
        self.assertEqual(len(source_links), 2)
        self.assertEqual({l['info']['input-node-id'] for l in source_links}, {processor['id']})
        outbound = [o for o in nodes if o.get('info', {}).get('output-node-id') == processor['id']]
        self.assertEqual(len(outbound), 2)
        self.assertEqual({o['info']['input-node-id'] for o in outbound}, {self.output('a')['id']})
        self.stop.emit('clicked')
        settle(lambda: not self.links())
        self.assertEqual(len(speaker_nodes()), 1)
        settle(lambda: not any(properties(o).get('node.name', '').startswith('16d.processor.') for o in graph()))

    def record(self, directory, seconds=.5, suffix='a'):
        import pathlib
        import wave
        import numpy as np
        path = pathlib.Path(directory) / 'captured.wav'
        target = properties(self.output(suffix))['object.serial']
        recorder = subprocess.Popen(['pw-record', '--target', str(target), '--properties',
            'stream.capture.sink=true node.dont-fallback=true node.dont-reconnect=true',
            '--rate', '48000', '--channels', '2', '--format', 's16', '--sample-count',
            str(int(48000 * seconds)), str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            # Keep GTK health monitoring active throughout recording.
            import time
            deadline = time.monotonic() + seconds + 5
            while recorder.poll() is None and time.monotonic() < deadline:
                while fixture.GLib.MainContext.default().pending():
                    fixture.GLib.MainContext.default().iteration(False)
                time.sleep(.01)
            self.assertIsNotNone(recorder.poll(), 'Recording timed out')
            self.assertIn(recorder.returncode, (0, 1), recorder.stderr.read().decode())
        finally:
            if recorder.poll() is None:
                recorder.terminate()
            recorder.communicate(timeout=3)
        with wave.open(str(path), 'rb') as audio:
            self.assertEqual(audio.getparams()[:3], (2, 2, 48000))
            self.assertEqual(audio.getnframes(), int(48000 * seconds))
            return np.frombuffer(audio.readframes(audio.getnframes()), dtype='<i2').reshape(-1, 2).astype(float)

    def test_native_scene_retains_stereo_and_changes_spectral_cues_over_full_orbit(self):
        import pathlib
        import tempfile
        import wave
        import numpy as np
        # Four known tones identify each independent stereo source and its spectrum.
        frequencies = (440, 3000, 997, 6000, 1200)
        with tempfile.TemporaryDirectory(prefix='16d-effects-') as directory:
            path = pathlib.Path(directory) / 'stereo.wav'
            t = np.arange(48000 * 60) / 48000
            values = np.stack((2400 * (np.sin(2*np.pi*440*t) + np.sin(2*np.pi*3000*t) + np.sin(2*np.pi*1200*t)),
                               2400 * (np.sin(2*np.pi*997*t) + np.sin(2*np.pi*6000*t) - np.sin(2*np.pi*1200*t))), axis=1).astype('<i2')
            with wave.open(str(path), 'wb') as audio:
                audio.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                audio.writeframes(values.tobytes())
            self.select('a')
            self.start.emit('clicked')
            settle(lambda: self.stop.get_sensitive())
            # Only owned null nodes: reset server-side fixture volume, never hardware.
            for node in (speaker_nodes()[0], self.output('a'), self.output('b')):
                subprocess.run(['wpctl', 'set-volume', str(node['id']), '1.0'], check=True, capture_output=True)
            # A pre-existing source must not contaminate a waveform claim.
            sink = speaker_nodes()[0]
            baseline = self.record(directory)[12000:]
            if np.max(np.abs(baseline)) >= 1:
                self.skipTest('External source has audible signal at virtual speaker; preserving it')
            player = subprocess.Popen(['pw-play', '--target', str(properties(sink)['object.serial']),
                '--properties', 'node.dont-fallback=true node.dont-reconnect=true', str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                def player_node():
                    nodes = graph()
                    clients = {o['id'] for o in nodes
                               if str(properties(o).get('application.process.id')) == str(player.pid)}
                    return next((o for o in nodes if o['type'].endswith(':Node') and
                                 properties(o).get('client.id') in clients), None)
                settle(lambda: player_node() is not None)
                subprocess.run(['wpctl', 'set-volume', str(player_node()['id']), '1.0'],
                               check=True, capture_output=True)
                def spectrum(samples):
                    t = np.arange(len(samples)) / 48000
                    return np.array([np.abs(np.exp(-2j*np.pi*f*t) @ samples) * 2 / len(samples)
                                     for f in frequencies])
                dry = spectrum(self.record(directory, 2)[48000:])
                self.assertTrue(np.all(dry[[0, 1], 0] > 2300), dry)
                self.assertTrue(np.all(dry[[2, 3], 1] > 2300), dry)
                self.assertTrue(np.all(dry[[0, 1], 1] < 2), dry)
                self.assertTrue(np.all(dry[[2, 3], 0] < 2), dry)
                self.effect_selector().set_selected(1)
                wet = self.record(directory, 13)
                self.assertTrue(np.isfinite(wet).all())
                self.assertLess(np.max(np.abs(wet)), 16000)
                windows = [spectrum(wet[i:i+24000]) for i in range(24000, len(wet)-24000, 24000)]
                powers = np.array(windows)
                # Both independent source signatures survive in both ears.
                self.assertTrue(np.all(np.max(powers, axis=0) > 30), np.max(powers, axis=0))
                # Spectral ratios vary: a mere channel gain/pan cannot satisfy this.
                ratios = powers[:, 1, :] / np.maximum(powers[:, 0, :], 1)
                self.assertGreater(np.max(np.ptp(ratios, axis=0)), .15)
                # Opposite-polarity 1200Hz would vanish in a deliberate mono collapse.
                self.assertGreater(np.max(powers[:, 4, :]), 50)
                self.stop.emit('clicked')
                self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)
                self.start.emit('clicked')
                settle(lambda: self.stop.get_sensitive())
                self.assertGreater(np.max(np.abs(self.record(directory)[12000:])), 100)
                self.crash_processor()
                settle(lambda: not self.stop.get_sensitive())
                self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)
                print('Full 13s native orbit: independent source tones retained; spectral ratio variation=',
                      np.ptp(ratios, axis=0), '; peak PCM=', np.max(np.abs(wet)))
            finally:
                if player.poll() is None:
                    player.terminate()
                player.communicate(timeout=3)

    def test_processor_crash_silences_routes_and_requires_explicit_recovery(self):
        self.select('a')
        self.effect_selector().set_selected(1)
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())
        self.crash_processor()
        settle(lambda: not self.start.get_sensitive() and not self.stop.get_sensitive())
        self.assertEqual(self.links(), [])
        self.assertEqual(len(speaker_nodes()), 1)
        self.assertEqual(self.selector.get_selected(), 0)
        self.assertTrue(any('processor failed' in w.get_label().lower() for w in controls(self.window)
                            if isinstance(w, Gtk.Label)))
        self.start.emit('clicked')
        self.assertEqual(self.links(), [])
        self.select('a')
        self.assertEqual(self.links(), [])
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())

    def crash_processor(self):
        import os
        import signal
        nodes = graph()
        processor = next(o for o in nodes if o['type'].endswith(':Node') and
                         properties(o).get('node.name', '').startswith('16d.processor.'))
        client = next(o for o in nodes if o['id'] == properties(processor)['client.id'])
        os.kill(int(properties(client)['application.process.id']), signal.SIGKILL)
