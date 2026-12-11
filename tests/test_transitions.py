"""GTK/native graph transitions and failures; generated sound stays on null outputs."""
import os
import pathlib
import subprocess
import tempfile
import wave
from unittest.mock import patch
import numpy as np
from gi.repository import Gtk, GLib
import test_effects
import test_switching
from test_window import WindowFixture, controls, settle, graph, speaker_nodes
from test_switching import properties


class TransitionTest(WindowFixture):
    setUp = test_switching.SwitchingTest.setUp
    tearDown = test_switching.SwitchingTest.tearDown
    create_output = test_switching.SwitchingTest.create_output
    output = test_switching.SwitchingTest.output
    select = test_switching.SwitchingTest.select
    links = test_switching.SwitchingTest.links
    record = test_effects.EffectsTest.record
    effect_selector = test_effects.EffectsTest.effect_selector
    crash_processor = test_effects.EffectsTest.crash_processor

    def test_modes_and_parameters_have_bounded_sample_steps(self):
        with tempfile.TemporaryDirectory(prefix='16d-transition-') as directory:
            path = pathlib.Path(directory) / 'constant-stereo.wav'
            values = np.tile(np.array([6000, -3500], dtype='<i2'), (48000 * 30, 1))
            with wave.open(str(path), 'wb') as stream:
                stream.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                stream.writeframes(values.tobytes())
            self.select('a')
            self.start.emit('clicked')
            for node in (speaker_nodes()[0], self.output('a'), self.output('b')):
                subprocess.run(['wpctl', 'set-volume', str(node['id']), '1'], check=True, capture_output=True)
            if np.max(np.abs(self.record(directory)[12000:])) >= 1:
                self.skipTest('External source attached; preserving it')
            player = subprocess.Popen(['pw-play', '--target', str(properties(speaker_nodes()[0])['object.serial']),
                '--properties', 'node.dont-fallback=true node.dont-reconnect=true', str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                def stream_node():
                    nodes = graph()
                    clients = {o['id'] for o in nodes if str(properties(o).get('application.process.id')) == str(player.pid)}
                    return next((o for o in nodes if o['type'].endswith(':Node') and properties(o).get('client.id') in clients), None)
                settle(lambda: stream_node() is not None)
                subprocess.run(['wpctl', 'set-volume', str(stream_node()['id']), '1'], check=True, capture_output=True)
                self.record(directory, .5)
                actions = [lambda: self.effect_selector().set_selected(1),
                           lambda: self.effect_selector().set_selected(0),
                           lambda: self.effect_selector().set_selected(1)]
                for widget in controls(self.window):
                    if isinstance(widget, Gtk.Scale):
                        actions.append(lambda w=widget: w.set_value(w.get_adjustment().get_upper()))
                actions.append(lambda: self.application.direction_selector.set_selected(1))
                timers = [GLib.timeout_add(700 + i * 450, lambda action=a: (action(), False)[1]) for i, a in enumerate(actions)]
                try:
                    result = self.record(directory, 5)
                finally:
                    for timer in timers:
                        if GLib.MainContext.default().find_source_by_id(timer):
                            GLib.source_remove(timer)
                if os.environ.get('SIXTEEND_EVIDENCE_DIR'):
                    import shutil
                    shutil.copyfile(pathlib.Path(directory) / 'captured.wav', pathlib.Path(os.environ['SIXTEEND_EVIDENCE_DIR']) / 'transitions.wav')
                steps = np.max(np.abs(np.diff(result[12000:], axis=0)))
                self.assertLess(steps, 30, 'Constant asymmetric stereo exposes abrupt mode/parameter steps')
                self.assertGreater(np.ptp(result[:, 0]), 1000, 'Changes must reach actual output')
                self.assertLess(np.max(np.abs(result)), 10000)
                self.assertLess(np.max(np.abs(self.record(directory, suffix='b')[12000:])), 1)
                print('Asymmetric DC transition maximum adjacent-sample step PCM:', steps)
            finally:
                player.terminate()
                player.communicate(timeout=3)

    def test_foreign_replacement_of_owned_route_is_revoked_and_error_latches(self):
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())
        nodes = graph()
        source = speaker_nodes()[0]
        link = next(o for o in nodes if o.get('info', {}).get('output-node-id') == source['id'])
        info = link['info']
        subprocess.run(['pw-link', '-d', str(link['id'])], check=True, capture_output=True)
        # An independently owned identical route must not be mistaken for our lease.
        subprocess.run(['pw-link', str(info['output-port-id']), str(info['input-port-id'])], check=True, capture_output=True)
        try:
            settle(lambda: not self.stop.get_sensitive() and not self.start.get_sensitive())
            self.assertEqual(self.selector.get_selected(), 0)
            self.assertEqual(self.links(), [])
            self.start.emit('clicked')
            self.effect_selector().set_selected(1)
            self.assertEqual(self.links(), [])
            self.select('a')
            self.assertEqual(self.links(), [])
            self.start.emit('clicked')
            settle(lambda: self.stop.get_sensitive())
        finally:
            # Foreign link ownership is respected; remove our injected test link.
            subprocess.run(['pw-link', '-d', str(info['output-port-id']), str(info['input-port-id'])], capture_output=True)

    def assert_failed_until_explicit_restart(self):
        settle(lambda: not self.stop.get_sensitive() and not self.start.get_sensitive())
        self.assertEqual(self.selector.get_selected(), 0)
        self.assertEqual(self.links(), [])
        self.assertEqual(len(speaker_nodes()), 1)
        status = self.application.status.get_label()
        self.assertIn('Forwarding disabled', status)
        # Force multiple real health polls, without a private lifecycle call.
        done = []
        GLib.timeout_add(1100, lambda: (done.append(True), False)[1])
        settle(lambda: bool(done))
        self.assertEqual(self.application.status.get_label(), status)
        self.start.emit('clicked')
        self.assertEqual(self.links(), [])
        self.select('a')
        self.assertEqual(self.links(), [])
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())

    def test_each_channel_on_both_route_edges_is_required(self):
        self.effect_selector().set_selected(1)
        for edge in ('input', 'output'):
            for channel in ('FL', 'FR'):
                self.select('a')
                self.start.emit('clicked')
                settle(lambda: self.stop.get_sensitive())
                nodes = graph()
                processor = next(o for o in nodes if o['type'].endswith(':Node') and properties(o).get('node.name', '').startswith('16d.processor.'))
                link = next(o for o in nodes if o['type'].endswith(':Link') and
                            o['info']['input-node-id' if edge == 'input' else 'output-node-id'] == processor['id'] and
                            properties(next(p for p in nodes if p['id'] == o['info']['output-port-id'])).get('audio.channel') == channel)
                subprocess.run(['pw-link', '-d', str(link['id'])], check=True, capture_output=True)
                settle(lambda: not self.stop.get_sensitive())
                self.assertEqual(self.selector.get_selected(), 0)
                self.assertEqual(self.links(), [])
        self.select('a')
        self.assertEqual(self.links(), [])
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())

    def test_native_start_failure_and_control_eof_latch_visible_failure(self):
        self.effect_selector().set_selected(1)
        self.select('a')
        with patch.dict(os.environ, {'SIXTEEND_HRTF': '/nonexistent/16d-test-missing.sofa'}):
            self.start.emit('clicked')
        self.assert_failed_until_explicit_restart()
        self.stop.emit('clicked')
        # Real native child with an EOF control stream. This changes only the OS
        # process boundary, without emulating any application/DSP collaborator.
        launch = subprocess.Popen
        control_pipes = []
        def capture_control_pipe(command, *args, **kwargs):
            child = launch(command, *args, **kwargs)
            if isinstance(command, list) and str(command[0]).endswith('/16d-processor'):
                control_pipes.append(child.stdin)
            return child
        with patch('subprocess.Popen', side_effect=capture_control_pipe):
            self.start.emit('clicked')
            settle(lambda: self.stop.get_sensitive())
        # The processor is forwarding before the real OS control pipe reaches EOF.
        self.assertEqual(len(control_pipes), 1)
        control_pipes[0].close()
        settle(lambda: not self.stop.get_sensitive() and not self.start.get_sensitive())
        self.assert_failed_until_explicit_restart()
        self.assertEqual(self.effect_selector().get_selected(), 1)

    def test_output_selection_cannot_restart_a_fault_before_health_poll(self):
        import time
        self.select('a')
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())
        index = next(i for i in range(self.selector.get_model().get_n_items()) if self.selector.get_model().get_string(i) == '16d Test B')
        self.crash_processor()
        time.sleep(.1)  # let the OS reap the child, without delivering GTK's timer
        self.selector.set_selected(index)
        self.assertFalse(self.stop.get_sensitive(), 'A dead processor requires explicit Start even before the next health poll')
        self.assertEqual(self.links(), [])
        self.start.emit('clicked')
        settle(lambda: self.stop.get_sensitive())

    remove_output = test_switching.SwitchingTest.remove_output

    def test_16d_live_signal_obeys_exclusive_switch_volume_disconnect_and_stop(self):
        self.effect_selector().set_selected(1)
        test_switching.SwitchingTest.test_live_signal_obeys_repeated_stop_switch_and_volume(self)
