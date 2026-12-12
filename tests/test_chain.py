"""New chain controls through GTK and captured native null-output audio."""
from contextlib import contextmanager
import pathlib
import subprocess
import tempfile
import wave

import numpy as np
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
from virtual_speaker.effect_row import EffectRow
from virtual_speaker.settings import PRESETS
import effects_fixture
import test_switching
from test_window import controls, settle, speaker_nodes, graph
from test_switching import properties


class ChainTest(effects_fixture.EffectsFixture):
    def setUp(self):
        # Start from the actual first-launch empty chain.
        test_switching.SwitchingTest.setUp(self)

    def rows(self):
        return [w for w in controls(self.window) if isinstance(w, EffectRow)]

    def button(self, root, label):
        return next(w for w in controls(root) if isinstance(w, Gtk.Button) and w.get_label() == label)

    def scale(self, row, name):
        row.details.set_expanded(True)
        return next(w for w in controls(row) if isinstance(w, Gtk.Scale) and w.get_name() == name)

    def add(self, kind):
        self.application.add_selector.set_selected(0 if kind == '16D' else 1)
        self.application.add_button.emit('clicked')
        return self.rows()[-1]

    @contextmanager
    def playback(self, samples):
        with tempfile.TemporaryDirectory(prefix='16d-chain-signal-') as directory:
            path = pathlib.Path(directory) / 'source.wav'
            with wave.open(str(path), 'wb') as stream:
                stream.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                stream.writeframes(samples.astype('<i2').tobytes())
            self.select('a')
            self.start.emit('clicked')
            settle(lambda: self.stop.get_sensitive())
            for node in (speaker_nodes()[0], self.output('a'), self.output('b')):
                subprocess.run(['wpctl', 'set-volume', str(node['id']), '1'], check=True, capture_output=True)
            if np.max(np.abs(self.record(directory)[12000:])) >= 1:
                self.skipTest('External source at virtual speaker; preserving it')
            player = subprocess.Popen(['pw-play', '--target', str(properties(speaker_nodes()[0])['object.serial']),
                '--properties', 'node.dont-fallback=true node.dont-reconnect=true', str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                def player_node():
                    nodes = graph()
                    clients = {o['id'] for o in nodes if str(properties(o).get('application.process.id')) == str(player.pid)}
                    return next((o for o in nodes if o['type'].endswith(':Node') and properties(o).get('client.id') in clients), None)
                settle(lambda: player_node() is not None)
                subprocess.run(['wpctl', 'set-volume', str(player_node()['id']), '1'], check=True, capture_output=True)
                yield directory
            finally:
                if player.poll() is None:
                    player.terminate()
                player.communicate(timeout=3)

    def test_empty_defaults_duplicates_order_limit_and_saved_stopped_relaunch(self):
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.application.master.get_value(), 0)
        self.assertFalse(self.application.mute.get_active())
        self.assertFalse(self.stop.get_sensitive())
        first = self.add('Reverb')
        self.scale(first, 'reverb-amount').set_value(67)
        second = self.add('Reverb')
        second.preset.set_selected(4)
        self.assertEqual(self.scale(self.rows()[0], 'reverb-amount').get_value(), 67)
        self.assertEqual(self.scale(self.rows()[1], 'reverb-decay').get_value(), 6)
        self.button(second, 'Move up').emit('clicked')
        self.assertEqual(self.rows()[0].preset.get_selected(), 4)
        self.rows()[1].enabled.set_active(False)
        for kind in ('16D', 'Reverb', '16D', 'Reverb', '16D', 'Reverb'):
            self.add(kind)
        self.assertEqual(len(self.rows()), 8)
        self.assertFalse(self.application.add_button.get_sensitive())
        self.button(self.rows()[-1], 'Remove').emit('clicked')
        self.assertEqual(len(self.rows()), 7)
        self.assertTrue(self.application.add_button.get_sensitive())
        self.application.master.set_value(10)
        self.application.mute.set_active(True)
        self.select('a')
        self.start.emit('clicked')
        self.assertTrue(self.stop.get_sensitive(), self.application.status.get_label())
        with tempfile.TemporaryDirectory(prefix='16d-saved-chain-') as directory:
            self.assertLess(np.max(np.abs(self.record(directory, 1))), 1)
        self.assertTrue(self.stop.get_sensitive(), self.application.status.get_label())
        self.window.close()
        settle(lambda: not speaker_nodes())
        self.application.activate()
        self.window = self.application.get_active_window()
        self.start = self.application.start_button
        self.stop = self.application.stop_button
        self.selector = self.application.selector
        self.assertFalse(self.start.get_sensitive())
        self.assertFalse(self.stop.get_sensitive())
        self.assertEqual(self.selector.get_selected(), 0)
        self.assertEqual(self.links(), [])
        self.assertEqual(len(self.rows()), 7)
        self.assertEqual(self.rows()[0].preset.get_selected(), 4)
        self.assertFalse(self.rows()[1].enabled.get_active())
        self.assertEqual(self.scale(self.rows()[1], 'reverb-amount').get_value(), 67)
        self.assertEqual(self.application.master.get_value(), 10)
        self.assertTrue(self.application.mute.get_active())

    def test_master_gain_mute_peak_protection_and_no_other_output(self):
        t = np.arange(48000 * 40) / 48000
        signal = np.stack((10000 + 3000 * np.sin(2*np.pi*440*t),
                           -5000 - 1500 * np.sin(2*np.pi*440*t)), axis=1)
        with self.playback(signal) as directory:
            def mean():
                return np.mean(self.record(directory, .8)[24000:], axis=0)
            base = mean()
            for db in (6, -6, -60, 0):
                self.application.master.set_value(db)
                value = mean()
                self.assertTrue(np.allclose(value / base, 10 ** (db / 20), rtol=.025, atol=.0002), (db, value, base))
            self.application.master.set_value(18)
            limited = self.record(directory, 1)[24000:]
            self.assertLessEqual(np.max(np.abs(limited)), 32114)
            self.assertGreater(np.max(np.abs(limited)), 30000)
            self.assertLess(np.max(np.abs(limited[:, 0] + 2 * limited[:, 1])), 8, 'Linked protection must preserve stereo gain ratio')
            self.application.mute.set_active(True)
            self.assertLess(np.max(np.abs(self.record(directory, 1)[24000:])), 1)
            self.application.mute.set_active(False)
            self.assertGreater(np.max(np.abs(self.record(directory, 1)[24000:])), 1000)
            self.assertLess(np.max(np.abs(self.record(directory, suffix='b')[12000:])), 1)
            self.stop.emit('clicked')
            self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)

    def test_spatial_positions_live_signal_and_saved_relaunch(self):
        row = self.add('16D')
        row.details.set_expanded(True)
        self.scale(row, 'room-amount').set_value(0)
        self.assertEqual(row.position.get_selected(), 0)
        samples = np.zeros((48000 * 30, 2))
        samples[::12000, 0] = 12000
        samples[6000::12000, 1] = 8000
        spectra = {}
        with self.playback(samples) as directory:
            before = {o['id'] for o in self.links()}
            for position in range(1, 7):
                row.position.set_selected(position)
                self.assertFalse(row.period.get_sensitive())
                self.assertFalse(row.intensity.get_sensitive())
                self.assertFalse(row.direction.get_sensitive())
                captured = self.record(directory, 1.5)[24000:]
                self.assertTrue(np.isfinite(captured).all())
                self.assertGreater(np.max(np.abs(captured)), 100)
                self.assertLess(np.max(np.abs(captured)), 16000)
                self.assertTrue(self.stop.get_sensitive(), self.application.status.get_label())
                self.assertEqual({o['id'] for o in self.links()}, before)
                # Same periodic, independent L/R impulses: compare spectral
                # shapes without confusing recording phase or gain with a cue.
                spectrum = np.abs(np.fft.rfft(captured, axis=0))
                spectra[position] = spectrum / np.linalg.norm(spectrum)
            for first, second in ((1, 2), (1, 3), (3, 4), (5, 6)):
                difference = np.linalg.norm(spectra[first] - spectra[second])
                self.assertGreater(difference, .05, (first, second, difference))
                print('Position spectral difference', first, second, difference, flush=True)
            row.position.set_selected(0)
            self.assertTrue(row.period.get_sensitive())
            self.assertTrue(row.intensity.get_sensitive())
            self.assertTrue(row.direction.get_sensitive())
            moving = self.record(directory, 1)
            self.assertTrue(np.isfinite(moving).all())
            self.assertLess(np.max(np.abs(self.record(directory, suffix='b')[12000:])), 1)
            row.position.set_selected(3)
            self.stop.emit('clicked')
            self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)
        self.window.close()
        settle(lambda: not speaker_nodes())
        self.application.activate()
        self.window = self.application.get_active_window()
        self.assertEqual(self.rows()[0].position.get_selected(), 3)
        self.assertFalse(self.application.stop_button.get_sensitive())
        self.assertFalse(self.rows()[0].period.get_sensitive())

    def test_selected_profile_changes_native_audio_and_missing_profile_fails_silent(self):
        import os
        import shutil
        from unittest.mock import patch
        from virtual_speaker.settings import hrtf_dataset
        source = pathlib.Path(hrtf_dataset({'hrtf_profile': 'sonicom-p0002'}))
        if not source.is_file():
            self.skipTest('Optional listener-selected B dataset is not installed')
        row = self.add('16D')
        row.position.set_selected(1)
        self.scale(row, 'room-amount').set_value(0)
        samples = np.zeros((48000 * 30, 2))
        samples[::12000, 0] = 12000
        samples[6000::12000, 1] = 8000
        with tempfile.TemporaryDirectory(prefix='16d-profile-data-') as data:
            path = pathlib.Path(data) / '16d/hrtf/sonicom-p0002.sofa'
            path.parent.mkdir(parents=True)
            shutil.copyfile(source, path)
            with patch.dict(os.environ, {'XDG_DATA_HOME': data}):
                with self.playback(samples) as directory:
                    baseline = self.record(directory, 1.5)[24000:]
                    self.stop.emit('clicked')
                    self.application.settings['hrtf_profile'] = 'sonicom-p0002'
                    self.application.flush_settings()
                    self.start.emit('clicked')
                    self.assertTrue(self.stop.get_sensitive(), self.application.status.get_label())
                    selected = self.record(directory, 1.5)[24000:]
                    a = np.abs(np.fft.rfft(baseline, axis=0))
                    b = np.abs(np.fft.rfft(selected, axis=0))
                    difference = np.linalg.norm(a / np.linalg.norm(a) - b / np.linalg.norm(b))
                    self.assertGreater(difference, .05)
                    print('Live A/B profile spectral difference', difference, flush=True)
                    self.assertTrue(np.isfinite(selected).all())
                    self.assertLess(np.max(np.abs(selected)), 16000)
                    self.assertIn('B · SONICOM P0002', self.application.profile_label.get_label())
                    self.stop.emit('clicked')
                    path.unlink()
                    self.start.emit('clicked')
                    self.assertFalse(self.stop.get_sensitive())
                    self.assertFalse(self.application.running)
                    self.assertEqual(self.links(), [])
                    self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)
                    self.assertIn('failed', self.application.status.get_label().lower())
                # Save/relaunch is stopped and keeps the selected profile even
                # when its file is absent, rather than silently choosing A.
                self.window.close()
                settle(lambda: not speaker_nodes())
                self.application.activate()
                self.window = self.application.get_active_window()
                self.assertEqual(self.application.settings['hrtf_profile'], 'sonicom-p0002')
                self.assertIn('B · SONICOM P0002', self.application.profile_label.get_label())
                self.assertFalse(self.application.stop_button.get_sensitive())

    def test_reverb_presets_decay_amount_and_live_chain_edits(self):
        row = self.add('Reverb')
        samples = np.zeros((48000 * 100, 2))
        samples[24000::192000, 0] = 12000
        samples[24000::192000, 1] = -6000
        with self.playback(samples) as directory:
            tail_energies = []
            for index, preset in enumerate(PRESETS):
                row.preset.set_selected(index)
                amount, decay = PRESETS[preset]
                self.assertAlmostEqual(self.scale(row, 'reverb-amount').get_value(), amount * 100)
                self.assertAlmostEqual(self.scale(row, 'reverb-decay').get_value(), decay)
                # Pulses are 4 seconds apart. Reserve startup and a full 1s tail;
                # 6 seconds guarantees a complete pulse regardless of alignment.
                result = self.record(directory, 6)
                hits = np.flatnonzero(np.max(np.abs(result), axis=1) > 4000)
                hits = [i for i in hits if i > 6000 and i + 48000 < len(result)]
                self.assertTrue(hits, preset)
                start = hits[0]
                tail = result[start + 6000:start + 48000]
                energy = float(np.sum(tail**2))
                tail_energies.append(energy)
                self.assertGreater(energy, 100, preset)
                self.assertTrue(np.isfinite(result).all())
                self.assertLess(np.max(np.abs(result)), 32114)
            self.assertGreater(tail_energies[-1], tail_energies[0] * 5, tail_energies)
            self.scale(row, 'reverb-amount').set_value(0)
            dry = self.record(directory, 6)[12000:]
            self.assertLess(np.count_nonzero(np.max(np.abs(dry), axis=1) > 1), 10)
            self.scale(row, 'reverb-amount').set_value(70)
            self.scale(row, 'reverb-decay').set_value(.1)
            short = self.record(directory, 6)
            self.scale(row, 'reverb-decay').set_value(12)
            long = self.record(directory, 6)
            def late_energy(result):
                hits = np.flatnonzero(np.max(np.abs(result), axis=1) > 4000)
                start = next(i for i in hits if i > 6000 and i + 48000 < len(result))
                return np.sum(result[start+12000:start+48000]**2)
            self.assertGreater(late_energy(long), late_energy(short) * 10 + 100)
            before = {o['id'] for o in self.links()}
            motion = self.add('16D')
            self.button(motion, 'Move up').emit('clicked')
            self.assertTrue(self.rows()[0].enabled.get_label().endswith('16D'))
            self.add('Reverb')
            wet = self.record(directory, 2)
            self.assertTrue(np.isfinite(wet).all())
            self.assertEqual({o['id'] for o in self.links()}, before)
            for entry in list(self.rows()):
                entry.enabled.set_active(False)
            bypass = self.record(directory, 6)[12000:]
            self.assertLess(np.count_nonzero(np.max(np.abs(bypass), axis=1) > 1), 10)
            self.assertLess(np.max(np.abs(self.record(directory, suffix='b')[12000:])), 1)
            self.stop.emit('clicked')
            self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)
            print('Reverb preset late energies:', dict(zip(PRESETS, tail_energies)), flush=True)

    def test_eight_spatial_instances_survive_live_reorder_and_stop(self):
        for _ in range(8):
            self.add('16D')
        t = np.arange(48000 * 12) / 48000
        samples = np.stack((12000 * np.sin(2*np.pi*440*t),
                            9000 * np.sin(2*np.pi*997*t)), axis=1)
        with self.playback(samples) as directory:
            first = self.record(directory, 2)
            self.assertTrue(self.stop.get_sensitive(), self.application.status.get_label())
            self.button(self.rows()[-1], 'Move up').emit('clicked')
            second = self.record(directory, 2)
            self.assertTrue(self.stop.get_sensitive(), self.application.status.get_label())
            self.assertTrue(np.isfinite(first).all() and np.isfinite(second).all())
            self.assertLessEqual(max(np.max(np.abs(first)), np.max(np.abs(second))), 32114)
            self.stop.emit('clicked')
            self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)

    def test_invalid_saved_settings_reported_without_resuming_or_overwriting(self):
        self.window.close()
        path = self.application.preferences.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{broken settings')
        self.application.activate()
        self.window = self.application.get_active_window()
        self.assertEqual(self.rows(), [])
        self.assertFalse(self.application.start_button.get_sensitive())
        self.assertIn('could not be loaded', self.application.settings_status.get_label())
        self.window.close()
        self.assertEqual(path.read_text(), '{broken settings')
