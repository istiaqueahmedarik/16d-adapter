"""Room control through GTK and captured isolated native playback."""
import pathlib
import subprocess
import tempfile
import wave
import numpy as np
import test_effects
from gi.repository import Gtk
import test_window as fixture
import test_switching as switching
from test_window import controls, settle, speaker_nodes
from test_switching import properties


class RoomTest(fixture.WindowFixture):
    setUp = switching.SwitchingTest.setUp
    tearDown = switching.SwitchingTest.tearDown
    create_output = switching.SwitchingTest.create_output
    output = switching.SwitchingTest.output
    select = switching.SwitchingTest.select
    links = switching.SwitchingTest.links
    record = test_effects.EffectsTest.record
    effect_selector = test_effects.EffectsTest.effect_selector

    def test_room_amount_controls_short_stereo_reflections_and_preserves_silence(self):
        room = next((w for w in controls(self.window) if isinstance(w, Gtk.Scale)
                     and w.get_name() == 'room-amount'), None)
        self.assertIsNotNone(room, 'Room amount must be exposed in the real window')
        self.assertAlmostEqual(room.get_value(), .2)
        self.assertEqual((room.get_adjustment().get_lower(), room.get_adjustment().get_upper()), (0, 1))
        with tempfile.TemporaryDirectory(prefix='16d-room-') as directory:
            path = pathlib.Path(directory) / 'impulses.wav'
            samples = np.zeros((48000 * 60, 2), dtype='<i2')
            # Distinct, independently timed/polarized stereo inputs, far below full scale.
            samples[24000::48000, 0] = 12000
            samples[36000::48000, 1] = -8000
            with wave.open(str(path), 'wb') as audio:
                audio.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                audio.writeframes(samples.tobytes())
            self.select('a')
            self.start.emit('clicked')
            settle(lambda: self.stop.get_sensitive())
            for node in (speaker_nodes()[0], self.output('a'), self.output('b')):
                subprocess.run(['wpctl', 'set-volume', str(node['id']), '1.0'], check=True, capture_output=True)
            if np.max(np.abs(self.record(directory)[12000:])) >= 1:
                self.skipTest('External audio source attached; preserving it')
            player = subprocess.Popen(['pw-play', '--target', str(properties(speaker_nodes()[0])['object.serial']),
                '--properties', 'node.dont-fallback=true node.dont-reconnect=true', str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                # Allow policy to create and connect this owned stream, then normalize it.
                from test_window import graph
                def player_node():
                    nodes = graph()
                    clients = {o['id'] for o in nodes if str(properties(o).get('application.process.id')) == str(player.pid)}
                    return next((o for o in nodes if o['type'].endswith(':Node') and properties(o).get('client.id') in clients), None)
                settle(lambda: player_node() is not None)
                subprocess.run(['wpctl', 'set-volume', str(player_node()['id']), '1.0'], check=True, capture_output=True)
                # Room has no intentional influence on Bypass, including off-channel samples.
                room.set_value(1)
                dry = self.record(directory, 2)
                active = np.max(np.abs(dry), axis=1) > 1
                self.assertGreater(np.max(dry[:, 0]), 11900)
                self.assertLess(np.min(dry[:, 1]), -7900)
                self.assertLess(np.count_nonzero(active), 10)
                self.effect_selector().set_selected(1)
                tails = []
                for amount in (0, .2, 1):
                    room.set_value(amount)
                    wet = self.record(directory, 3)
                    import os
                    import shutil
                    if os.environ.get('SIXTEEND_EVIDENCE_DIR'):
                        destination = pathlib.Path(os.environ['SIXTEEND_EVIDENCE_DIR'])
                        destination.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(pathlib.Path(directory) / 'captured.wav', destination / f'room-{amount}.wav')
                    self.assertTrue(np.isfinite(wet).all())
                    self.assertLess(np.max(np.abs(wet)), 16000)
                    # Detect impulse groups using a 200ms refractory period. Each has
                    # an early HRTF response; delayed energy >30ms identifies room.
                    hits = np.flatnonzero(np.max(np.abs(wet), axis=1) > 3)
                    starts = []
                    for hit in hits:
                        if not starts or hit - starts[-1] > 9600:
                            starts.append(hit)
                    starts = [s for s in starts if s > 9600 and s + 9600 < len(wet)]
                    self.assertGreaterEqual(len(starts), 3)
                    late = [np.sum(wet[s+1600:s+5400] ** 2) for s in starts]
                    tails.append(float(np.mean(late)))
                    for s in starts:
                        self.assertLess(np.max(np.abs(wet[s+6000:s+9600])), 1, 'Room tail must end before 125ms')
                    # Orbit retains independent ear responses; no deliberate mono scene.
                    self.assertGreater(np.max(np.abs(wet[:, 0] - wet[:, 1])), 10)
                self.assertLess(tails[0], 1, tails)
                self.assertGreater(tails[1], 30, tails)
                self.assertGreater(tails[2], tails[1] * 4, tails)
                self.assertLess(np.max(np.abs(self.record(directory, suffix='b')[12000:])), 1)
                self.stop.emit('clicked')
                self.assertLess(np.max(np.abs(self.record(directory)[12000:])), 1)
                print('Room 0/default .2/max1 late reflection energies:', tails)
            finally:
                if player.poll() is None:
                    player.terminate()
                player.communicate(timeout=3)
