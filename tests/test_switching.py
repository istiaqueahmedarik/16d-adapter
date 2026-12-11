"""Window + native graph checks using disposable null outputs, never hardware removal.

The null outputs refer to an existing audio device only for discovery. Their
support.null-audio-sink ports do not feed that device or any physical output.
"""
import subprocess
import unittest

import test_window as fixture
from test_window import controls, default_outputs, graph, settle, speaker_nodes
from gi.repository import Gtk


def properties(obj):
    return obj.get('info', {}).get('props', {})


class SwitchingTest(fixture.WindowTest):
    @classmethod
    def setUpClass(cls):
        if not hasattr(fixture.WindowTest, "application"):
            fixture.WindowTest.setUpClass()
        cls.application = fixture.WindowTest.application

    # Keep the shared application but do not repeat inherited tests.
    test_launch_adds_speaker_and_window_close_removes_it = None
    test_window_start_stop_preserves_speaker_and_only_links_selected_output = None

    def setUp(self):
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
        own = next(o for o in nodes if properties(o).get('node.name') == '16d.virtual-speaker.forward')
        return [o for o in nodes if o.get('info', {}).get('output-node-id') == own['id']]

    def tearDown(self):
        if hasattr(self, 'window'):
            self.window.close()
            settle(lambda: not speaker_nodes())
        for name in self.names:
            obj = next((o for o in graph() if properties(o).get('node.name') == name), None)
            if obj:
                subprocess.run(['pw-cli', 'destroy', str(obj['id'])], check=True, capture_output=True)
        self.assertEqual(default_outputs(), self.before)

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
