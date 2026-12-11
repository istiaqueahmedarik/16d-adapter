"""Real GTK and captured native output checks for live orbit controls."""
import unittest
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk
import test_effects
from test_window import controls


class OrbitControlsTest(test_effects.EffectsTest):
    # Reuse fixture/helpers, without repeating the other ticket's test methods.
    test_explicit_effect_start_owns_complete_path_and_stop_preserves_sink = None
    test_native_scene_retains_stereo_and_changes_spectral_cues_over_full_orbit = None
    test_processor_crash_silences_routes_and_requires_explicit_recovery = None

    def orbit_controls(self):
        scales = {w.get_name(): w for w in controls(self.window) if isinstance(w, Gtk.Scale)}
        direction = next(w for w in controls(self.window) if isinstance(w, Gtk.DropDown)
                         and w.get_model().get_string(0) == 'Clockwise')
        return scales['orbit-period'], scales['orbit-intensity'], direction

    def test_controls_defaults_and_live_graph_preserved(self):
        period, intensity, direction = self.orbit_controls()
        self.assertEqual(period.get_value(), 12)
        self.assertEqual(intensity.get_value(), 60)
        self.assertEqual(direction.get_selected(), 0)
        self.select('a')
        self.effect_selector().set_selected(1)
        self.start.emit('clicked')
        from test_window import settle
        settle(lambda: self.stop.get_sensitive())
        before = {o['id'] for o in self.links()}
        for seconds, strength, sense in ((3, 0, 1), (30, 100, 0), (12, 60, 1)):
            period.set_value(seconds)
            intensity.set_value(strength)
            direction.set_selected(sense)
            self.assertEqual({o['id'] for o in self.links()}, before)
            self.assertTrue(self.stop.get_sensitive())

    def test_live_period_direction_intensity_and_signal_bounds(self):
        import pathlib
        import tempfile
        import subprocess
        import wave
        import numpy as np
        from test_window import settle, speaker_nodes, graph
        from test_switching import properties
        period, intensity, direction = self.orbit_controls()
        with tempfile.TemporaryDirectory(prefix='16d-orbit-') as directory:
            path = pathlib.Path(directory) / 'source.wav'
            t = np.arange(48000 * 240) / 48000
            # Separate source tones, including an opposite-phase component that a
            # deliberate mono collapse would erase. Peak input <= .22 full scale.
            signal = np.stack((2400*(np.sin(2*np.pi*440*t)+np.sin(2*np.pi*3000*t)+np.sin(2*np.pi*1200*t)),
                               2400*(np.sin(2*np.pi*997*t)+np.sin(2*np.pi*6000*t)-np.sin(2*np.pi*1200*t))), axis=1).astype('<i2')
            with wave.open(str(path), 'wb') as audio:
                audio.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                audio.writeframes(signal.tobytes())
            del signal, t
            self.select('a')
            self.start.emit('clicked')
            settle(lambda: self.stop.get_sensitive())
            for node in (speaker_nodes()[0], self.output('a')):
                subprocess.run(['wpctl', 'set-volume', str(node['id']), '1.0'], check=True, capture_output=True)
            if np.max(np.abs(self.record(directory)[12000:])) >= 1:
                self.skipTest('External source at virtual speaker; preserving it')
            player = subprocess.Popen(['pw-play', '--target', str(properties(speaker_nodes()[0])['object.serial']),
                '--properties', 'node.dont-fallback=true node.dont-reconnect=true', str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                def player_node():
                    objects = graph()
                    clients = {o['id'] for o in objects if str(properties(o).get('application.process.id')) == str(player.pid)}
                    return next((o for o in objects if o['type'].endswith(':Node') and properties(o).get('client.id') in clients), None)
                settle(lambda: player_node() is not None)
                subprocess.run(['wpctl', 'set-volume', str(player_node()['id']), '1.0'], check=True, capture_output=True)
                self.effect_selector().set_selected(1)

                def features(seconds):
                    captured = self.record(directory, seconds)
                    self.assertTrue(np.isfinite(captured).all())
                    self.assertLess(np.max(np.abs(captured)), 16000)
                    # 125 ms spectral windows encode ear/source/elevation changes;
                    # no test-only phase or private DSP access is needed.
                    size = 6000
                    windows = captured[:len(captured)//size*size].reshape(-1, size, 2)
                    local_t = np.arange(size)/48000
                    result = np.stack([np.abs(np.einsum('t,wtc->wc', np.exp(-2j*np.pi*f*local_t), windows))*2/size
                                       for f in (440, 3000, 997, 6000, 1200)], axis=1)
                    self.assertTrue(np.all(np.max(result, axis=0) > 25), np.max(result, axis=0))
                    print('orbit captured', seconds, 'seconds; peak PCM', np.max(np.abs(captured)), flush=True)
                    return result[8:]  # discard parameter smoothing/recorder startup

                # All slider bounds plus default through the real live native path.
                for seconds in (3, 12, 30):
                    period.set_value(seconds)
                    data = features(seconds*2+2)
                    lag = seconds*8
                    mismatch = np.mean((data[lag:]-data[:-lag])**2) / np.mean(data**2)
                    half = lag//2
                    half_mismatch = np.mean((data[half:]-data[:-half])**2) / np.mean(data**2)
                    self.assertLess(mismatch, .04, (seconds, mismatch))
                    self.assertGreater(half_mismatch, mismatch*3+.02, (seconds, half_mismatch, mismatch))
                    print('period seconds', seconds, 'repeat error', mismatch, 'half-orbit error', half_mismatch, flush=True)
                period.set_value(3)
                intensity.set_value(0)
                clockwise = features(8)[-24:].reshape(24, -1)
                direction.set_selected(1)
                counter = features(8)[-24:].reshape(24, -1)
                def best_error(a, b):
                    return min(np.mean((a-np.roll(b, shift, axis=0))**2)/np.mean(a**2) for shift in range(24))
                reversed_error = best_error(clockwise, counter[::-1])
                same_error = best_error(clockwise, counter)
                self.assertLess(reversed_error, same_error*.6, (reversed_error, same_error))
                print('direction reverse/same errors', reversed_error, same_error, flush=True)
                low = counter
                intensity.set_value(60)
                moderate = features(8)[-24:].reshape(24, -1)
                intensity.set_value(100)
                high = features(8)[-24:].reshape(24, -1)
                self.assertGreater(best_error(low, moderate), .01)
                self.assertGreater(best_error(moderate, high), .005)
                self.stop.emit('clicked')
                self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)
                self.start.emit('clicked')
                settle(lambda: self.stop.get_sensitive())
                self.effect_selector().set_selected(0)
                dry = self.record(directory, 1)[12000:]
                self.assertGreater(np.max(np.abs(dry)), 5000)
            finally:
                if player.poll() is None:
                    player.terminate()
                player.communicate(timeout=3)
            self.effect_selector().set_selected(1)
            self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)


if __name__ == '__main__':
    unittest.main()
