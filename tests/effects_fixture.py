"""Shared real-window/native-output fixture, without collected test methods."""
import subprocess
import test_window as fixture
import test_switching as switching
from test_window import controls, graph
from test_switching import properties
from gi.repository import Gtk


class EffectsFixture(fixture.WindowFixture):
    setUp = switching.SwitchingTest.setUp
    tearDown = switching.SwitchingTest.tearDown
    create_output = switching.SwitchingTest.create_output
    output = switching.SwitchingTest.output
    select = switching.SwitchingTest.select
    links = switching.SwitchingTest.links

    def effect_selector(self):
        return next(w for w in controls(self.window) if isinstance(w, Gtk.DropDown)
                    and w.get_model().get_string(0) == 'Bypass')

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

    def crash_processor(self):
        import os
        import signal
        nodes = graph()
        processor = next(o for o in nodes if o['type'].endswith(':Node') and
                         properties(o).get('node.name', '').startswith('16d.processor.'))
        client = next(o for o in nodes if o['id'] == properties(processor)['client.id'])
        os.kill(int(properties(client)['application.process.id']), signal.SIGKILL)
