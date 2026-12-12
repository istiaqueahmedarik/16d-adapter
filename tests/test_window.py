"""Real GTK controls and live PipeWire observation; never changes defaults."""
import json
import subprocess
import time
import unittest
import tempfile
from virtual_speaker.settings import Preferences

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


def assert_defaults_preserved(test, before):
    after = default_outputs()
    # Ubuntu owns post-quit fallback when its saved choice is our disappearing sink.
    actual = next((e['value'] for e in before if e['key'] == 'default.audio.sink'), None)
    expected = []
    for entry in before:
        if (entry['key'] == 'default.configured.audio.sink'
                and entry.get('value', {}).get('name') == '16d.virtual-speaker'):
            current = next((e for e in after if e['key'] == entry['key']), None)
            if current is not None and current.get('value') == actual:
                entry = current
        expected.append(entry)
    test.assertEqual(after, expected)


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
        WindowFixture.settings_dir = tempfile.TemporaryDirectory(prefix="16d-test-settings-")
        WindowFixture.application = VirtualSpeakerApplication()
        WindowFixture.application.preferences = Preferences(WindowFixture.settings_dir.name + "/settings.json")
        WindowFixture.application.register(None)


class WindowTest(WindowFixture):
    def setUp(self):
        self.application.preferences.path.unlink(missing_ok=True)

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
        assert_defaults_preserved(self, before)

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
            # Session policy may reattach an existing app; never forward it to hardware.
            if any(o.get('info', {}).get('input-node-id') == speaker_nodes()[0]['id'] for o in graph()):
                self.skipTest('An external source attached to virtual speaker; physical-link check unsafe')
            # Select existing hardware; inject no playback and never change defaults.
            selector.set_selected(1)
            self.assertTrue(start.get_sensitive())
            start.emit('clicked')
            settle(lambda: stop.get_sensitive())
            nodes = graph()
            own = next(o for o in nodes if o.get('info', {}).get('props', {}).get('node.name') == '16d.virtual-speaker')
            processor = next(o for o in nodes if o['type'].endswith(':Node') and
                             o.get('info', {}).get('props', {}).get('node.name', '').startswith('16d.processor.'))
            source_links = [o for o in nodes if o.get('info', {}).get('output-node-id') == own['id']]
            self.assertEqual(len(source_links), 2)
            self.assertEqual({o['info']['input-node-id'] for o in source_links}, {processor['id']})
            links = [o for o in nodes if o.get('info', {}).get('output-node-id') == processor['id']]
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
