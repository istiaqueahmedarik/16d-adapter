"""Small GTK window controlling the native audio graph."""
import signal
import subprocess

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk

from .audio import Audio, AudioError, props, snapshot


class VirtualSpeakerApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='io.github.sixteend.VirtualSpeaker', flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.window = None
        self.audio = None
        self.selected_serial = None
        self.selected_identity = None
        self.failed = False
        self.running = False
        self.devices = []
        self.timer = None

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        self.devices = []
        self.selected_serial = None
        self.selected_identity = None
        self.failed = False
        self.running = False
        self.window = Gtk.ApplicationWindow(application=self, title='16d Virtual Speaker')
        self.window.set_default_size(410, 250)
        self.window.connect('close-request', self.on_close)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        for setter in (box.set_margin_start, box.set_margin_end, box.set_margin_top, box.set_margin_bottom):
            setter(22)
        box.append(Gtk.Label(label='16d Virtual Speaker', xalign=0))
        instructions = Gtk.Label(label='Choose “16d Virtual Speaker” in Ubuntu Sound settings.\nThen select where you want to listen.', xalign=0, wrap=True)
        box.append(instructions)
        box.append(Gtk.Label(label='Output device', xalign=0))
        self.selector = Gtk.DropDown.new_from_strings(['Select an output device…'])
        self.selector.connect('notify::selected', self.on_select)
        box.append(self.selector)
        box.append(Gtk.Label(label='Playback effect', xalign=0))
        self.effect_selector = Gtk.DropDown.new_from_strings(['Bypass', '16D'])
        self.effect_selector.connect('notify::selected', self.on_effect)
        box.append(self.effect_selector)
        box.append(Gtk.Label(label='16D is designed for stereo headphones or earbuds.', xalign=0, wrap=True))
        for name, label, lower, upper, step, initial in (
                ('orbit-period', 'Orbit period (seconds)', 3, 30, .5, 12),
                ('orbit-intensity', 'Intensity (%) — height and distance', 0, 100, 1, 60)):
            box.append(Gtk.Label(label=label, xalign=0))
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lower, upper, step)
            scale.set_name(name)
            scale.set_digits(1 if name == 'orbit-period' else 0)
            scale.set_draw_value(True)
            scale.set_value(initial)
            scale.connect('value-changed', self.on_orbit)
            box.append(scale)
        self.direction_selector = Gtk.DropDown.new_from_strings(['Clockwise', 'Counterclockwise'])
        self.direction_selector.connect('notify::selected', self.on_direction)
        box.append(Gtk.Label(label='Orbit direction (viewed from above)', xalign=0))
        box.append(self.direction_selector)
        box.append(Gtk.Label(label='Room amount (0–1)', xalign=0))
        self.room_amount = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, .01)
        self.room_amount.set_name('room-amount')
        self.room_amount.set_digits(2)
        self.room_amount.set_draw_value(True)
        self.room_amount.set_value(.2)
        self.room_amount.connect('value-changed', self.on_room_amount)
        box.append(self.room_amount)
        row = Gtk.Box(spacing=10)
        self.start_button = Gtk.Button(label='Start')
        self.start_button.set_sensitive(False)
        self.start_button.connect('clicked', self.on_start)
        self.stop_button = Gtk.Button(label='Stop')
        self.stop_button.set_sensitive(False)
        self.stop_button.connect('clicked', self.on_stop)
        row.append(self.start_button)
        row.append(self.stop_button)
        box.append(row)
        self.status = Gtk.Label(label='Creating virtual speaker…', xalign=0, wrap=True)
        box.append(self.status)
        self.window.set_child(box)
        self.window.present()
        try:
            self.audio = Audio()
            self.audio.open()
            self.refresh()
            self.timer = GLib.timeout_add(500, self.refresh)
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            if self.audio:
                self.audio.close()
                self.audio = None
            self.status.set_label(str(exc))

    def refresh(self):
        try:
            graph = snapshot()
            if self.audio.process.poll() is not None:
                raise AudioError('Virtual speaker stopped. Close and reopen the tool.')
            if self.running and (self.audio.processor is None or self.audio.processor.poll() is not None):
                raise AudioError('Playback processor failed.')
            devices = self.audio.devices(graph)
            serials = {props(o)['object.serial'] for o in devices}
            disconnected = self.selected_serial is not None and (
                self.selected_serial not in serials
                or self.audio.identity(graph, self.selected_serial) != self.selected_identity
                or (self.running and not self.audio.forwarding_to(graph, self.selected_serial)))
            if disconnected:
                self.audio.stop()
                self.running = False
                self.selected_serial = None
                self.selected_identity = None
                self.selector.handler_block_by_func(self.on_select)
                self.selector.set_selected(0)
                self.selector.handler_unblock_by_func(self.on_select)
            if [props(o) for o in devices] != [props(o) for o in self.devices]:
                self.devices = devices
                self.selector.handler_block_by_func(self.on_select)
                names = ['Select an output device…'] + [str(props(o).get('node.description', props(o)['node.name'])) for o in devices]
                self.selector.set_model(Gtk.StringList.new(names))
                chosen = next((i + 1 for i, o in enumerate(devices) if props(o)['object.serial'] == self.selected_serial), 0)
                self.selector.set_selected(chosen)
                self.selector.handler_unblock_by_func(self.on_select)
            self.start_button.set_sensitive(self.selected_serial is not None and not self.running)
            self.stop_button.set_sensitive(self.running)
            if disconnected:
                self.status.set_label('Output disconnected. Select an output device to resume.')
            elif self.running:
                self.status.set_label('Forwarding to selected output device')
            elif self.selected_serial is not None:
                self.status.set_label('Stopped — virtual speaker remains available')
            elif not self.failed and not self.status.get_label().startswith('Output disconnected'):
                self.status.set_label('Select an output device (shared ALSA routes unsupported)' if devices else 'No safe output available. Shared ALSA routes are unsupported.')
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)
        return GLib.SOURCE_CONTINUE

    def on_effect(self, selector, _param):
        try:
            if self.audio:
                self.audio.set_effect(selector.get_selected())
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)

    def on_orbit(self, scale):
        try:
            if self.audio:
                if scale.get_name() == 'orbit-period':
                    self.audio.set_orbit(period=scale.get_value())
                else:
                    self.audio.set_orbit(intensity=scale.get_value() / 100)
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)

    def on_direction(self, selector, _param):
        try:
            if self.audio:
                self.audio.set_orbit(direction=-1 if selector.get_selected() == 0 else 1)
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)

    def on_room_amount(self, scale):
        try:
            if self.audio:
                self.audio.set_room_amount(scale.get_value())
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)

    def on_select(self, selector, _param):
        try:
            # A selection can arrive before the periodic health check observes
            # a fault. Only a demonstrably healthy running path may switch live;
            # every failed/stopped path still requires the listener's Start.
            graph = snapshot()
            was_running = (self.running and self.selected_serial is not None
                           and self.audio.identity(graph, self.selected_serial) == self.selected_identity
                           and self.audio.forwarding_to(graph, self.selected_serial))
            self.failed = False
            self.audio.stop()
            self.running = False
            index = selector.get_selected()
            self.selected_serial = props(self.devices[index - 1])['object.serial'] if 0 < index <= len(self.devices) else None
            self.selected_identity = self.audio.identity(snapshot(), self.selected_serial) if self.selected_serial is not None else None
            if was_running and self.selected_serial is not None:
                self.audio.start(self.selected_serial, self.selected_identity)
                self.running = True
            self.refresh()
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)

    def revoke_selection(self, exc):
        # Forwarding leases can be revoked without pw-dump or pw-link commands.
        # The independent sink stays alive so desktop playback cannot fall back.
        self.audio.stop()
        self.running = False
        self.selected_serial = None
        self.selected_identity = None
        self.failed = True
        self.selector.handler_block_by_func(self.on_select)
        self.selector.set_selected(0)
        self.selector.handler_unblock_by_func(self.on_select)
        self.start_button.set_sensitive(False)
        self.stop_button.set_sensitive(False)
        self.status.set_label(str(exc) + ' Forwarding disabled; select an output to recover.')

    def on_start(self, _button):
        try:
            if self.selected_serial is None:
                return
            if self.audio.identity(snapshot(), self.selected_serial) != self.selected_identity:
                raise AudioError('Output route or profile changed. Select an output again.')
            self.audio.start(self.selected_serial, self.selected_identity)
            self.running = True
            self.refresh()
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)

    def on_stop(self, _button):
        try:
            self.audio.stop()
            self.running = False
            self.refresh()
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)

    def do_shutdown(self):
        if self.audio:
            self.audio.close()
            self.audio = None
        Gtk.Application.do_shutdown(self)

    def on_close(self, _window):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        if self.audio:
            self.audio.close()
            self.audio = None
        self.window = None
        return False



def main():
    app = VirtualSpeakerApplication()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (app.get_active_window().close() if app.get_active_window() else app.quit()) or GLib.SOURCE_REMOVE)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, lambda: (app.get_active_window().close() if app.get_active_window() else app.quit()) or GLib.SOURCE_REMOVE)
    return app.run(None)
