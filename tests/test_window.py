"""Real GTK controls and live PipeWire observation; never changes defaults."""
import json
import subprocess
import time
import unittest

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import GLib, Gtk
from virtual_speaker.app import VirtualSpeakerApplication


def graph():
    return json.loads(subprocess.check_output(['pw-dump'], timeout=3))


def default_outputs():
    return [entry for obj in graph() if obj['type'].endswith(':Metadata')
            and obj.get('props', {}).get('metadata.name') == 'default'
            for entry in obj.get('metadata', []) if entry['key'] in
            ('default.audio.sink', 'default.configured.audio.sink')]


def speaker_nodes():
    return [o for o in graph() if o.get('info', {}).get('props', {}).get('node.name') == '16d.virtual-speaker']


def settle(predicate):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
        if predicate():
            return
        time.sleep(.03)
    raise AssertionError('Timed out waiting for observable behavior')


def controls(widget):
    yield widget
    child = widget.get_first_child()
    while child:
        yield from controls(child)
        child = child.get_next_sibling()


class WindowFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hasattr(WindowFixture, "application"):
            return
        WindowFixture.application = VirtualSpeakerApplication()
        WindowFixture.application.register(None)


class WindowTest(WindowFixture):
    def test_launch_adds_speaker_and_window_close_removes_it(self):
        self.assertEqual(speaker_nodes(), [], 'Close any running virtual speaker first')
        before = default_outputs()
        app = self.application
        app.activate()
        try:
            settle(lambda: len(speaker_nodes()) == 1)
            self.assertEqual(speaker_nodes()[0]['info']['props']['media.class'], 'Audio/Sink')
        finally:
            app.get_active_window().close()
        settle(lambda: not speaker_nodes())
        self.assertEqual(default_outputs(), before)

    def test_window_start_stop_preserves_speaker_and_only_links_selected_output(self):
        app = self.application
        app.activate()
        window = app.get_active_window()
        try:
            settle(lambda: len(speaker_nodes()) == 1)
            widgets = list(controls(window))
            selector = next(w for w in widgets if isinstance(w, Gtk.DropDown))
            start = next(w for w in widgets if isinstance(w, Gtk.Button) and w.get_label() == 'Start')
            stop = next(w for w in widgets if isinstance(w, Gtk.Button) and w.get_label() == 'Stop')
            self.assertFalse(start.get_sensitive())
            self.assertGreater(selector.get_model().get_n_items(), 1, 'A physical output is needed')
            serial = speaker_nodes()[0]['info']['props']['object.serial']
            # Select existing hardware; inject no playback and never change defaults.
            selector.set_selected(1)
            self.assertTrue(start.get_sensitive())
            start.emit('clicked')
            settle(lambda: stop.get_sensitive())
            nodes = graph()
            own = next(o for o in nodes if o.get('info', {}).get('props', {}).get('node.name') == '16d.virtual-speaker')
            links = [o for o in nodes if o.get('info', {}).get('output-node-id') == own['id']]
            self.assertEqual(len(links), 2)
            self.assertEqual(len({o['info']['input-node-id'] for o in links}), 1)
            target_id = links[0]['info']['input-node-id']
            target = next(o for o in nodes if o['id'] == target_id)
            selected_name = selector.get_selected_item().get_string()
            self.assertEqual(target['info']['props'].get('node.description', target['info']['props']['node.name']), selected_name)
            stop.emit('clicked')
            settle(lambda: start.get_sensitive())
            self.assertFalse(any(o.get('info', {}).get('output-node-id') == own['id'] for o in graph()))
            self.assertEqual(speaker_nodes()[0]['info']['props']['object.serial'], serial)
            start.emit('clicked')
            settle(lambda: stop.get_sensitive())
        finally:
            window.close()
        settle(lambda: not speaker_nodes())


if __name__ == '__main__':
    unittest.main()
