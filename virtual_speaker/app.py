"""Small GTK window controlling the native audio graph."""
import signal
import subprocess

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk

from .audio import Audio, AudioError, props, snapshot
from .effect_row import EffectRow
from .settings import MAX_EFFECTS, Preferences, new_effect, hrtf_name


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
        self.preferences = Preferences()
        self.save_timer = None
        self.settings = None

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
        self.window.set_default_size(620, 760)
        self.window.connect('close-request', self.on_close)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for setter in (box.set_margin_start, box.set_margin_end, box.set_margin_top, box.set_margin_bottom):
            setter(22)
        title = Gtk.Label(label='16d Virtual Speaker', xalign=0)
        title.add_css_class('title-2')
        box.append(title)
        instructions = Gtk.Label(label='Choose “16d Virtual Speaker” in Ubuntu Sound settings.\nThen select where you want to listen.', xalign=0, wrap=True)
        box.append(instructions)
        box.append(Gtk.Label(label='Output device', xalign=0))
        self.selector = Gtk.DropDown.new_from_strings(['Select an output device…'])
        self.selector.connect('notify::selected', self.on_select)
        box.append(self.selector)
        self.settings, warning = self.preferences.load()
        self.profile_label = Gtk.Label(label='Spatial profile: ' + hrtf_name(self.settings), xalign=0)
        self.profile_label.add_css_class('dim-label')
        box.append(self.profile_label)
        heading = Gtk.Label(label='Effect chain', xalign=0)
        heading.add_css_class('heading')
        box.append(heading)
        box.append(Gtk.Label(label='Sound flows from top to bottom. Up to 8 effects.', xalign=0))
        self.chain_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(220)
        scroll.set_vexpand(True)
        scroll.set_child(self.chain_box)
        box.append(scroll)
        add_row = Gtk.Box(spacing=10)
        self.add_selector = Gtk.DropDown.new_from_strings(['16D', 'Reverb'])
        self.add_selector.set_hexpand(True)
        add_row.append(self.add_selector)
        self.add_button = Gtk.Button(label='Add effect')
        self.add_button.connect('clicked', self.on_add_effect)
        add_row.append(self.add_button)
        box.append(add_row)
        self.render_chain()
        box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        heading = Gtk.Label(label='Master volume (dB)', xalign=0)
        heading.add_css_class('heading')
        box.append(heading)
        self.master = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -60, 18, .5)
        self.master.set_name('master-volume')
        self.master.set_digits(1)
        self.master.set_draw_value(True)
        self.master.add_mark(0, Gtk.PositionType.BOTTOM, '0 dB')
        self.master.set_value(self.settings['master_db'])
        self.master.connect('value-changed', self.on_master)
        box.append(self.master)
        volume_row = Gtk.Box(spacing=10)
        self.mute = Gtk.CheckButton(label='Mute')
        self.mute.set_active(self.settings['muted'])
        self.mute.connect('toggled', self.on_mute)
        volume_row.append(self.mute)
        volume_row.append(Gtk.Label(label='Peak protection always on', xalign=0))
        box.append(volume_row)
        self.settings_status = Gtk.Label(label=warning or 'Playback always starts stopped. Changes are saved automatically.', xalign=0, wrap=True)
        self.settings_status.add_css_class('dim-label')
        box.append(self.settings_status)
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
            self.audio.set_settings(self.settings)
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

    def render_chain(self):
        expanded = {}
        child = self.chain_box.get_first_child()
        while child:
            following = child.get_next_sibling()
            if isinstance(child, EffectRow):
                expanded[child.entry["id"]] = child.details.get_expanded()
            self.chain_box.remove(child)
            child = following
        entries = self.settings['chain']
        if not entries:
            empty = Gtk.Label(label='No effects — original audio flows to Master volume.', xalign=0, wrap=True)
            empty.set_margin_top(24)
            empty.set_margin_bottom(24)
            self.chain_box.append(empty)
        for i, entry in enumerate(entries):
            row = EffectRow(self, entry, i, len(entries))
            row.details.set_expanded(expanded.get(entry['id'], False))
            row.add_css_class('card')
            self.chain_box.append(row)
        self.add_button.set_sensitive(len(entries) < MAX_EFFECTS)

    def on_add_effect(self, _button):
        if len(self.settings['chain']) >= MAX_EFFECTS:
            return
        kind = ('16D', 'Reverb')[self.add_selector.get_selected()]
        self.settings['chain'].append(new_effect(kind, self.settings['chain']))
        self.render_chain()
        self.settings_changed()

    def move_effect(self, ident, delta):
        chain = self.settings['chain']
        i = next(i for i, e in enumerate(chain) if e['id'] == ident)
        j = i + delta
        if 0 <= j < len(chain):
            chain[i], chain[j] = chain[j], chain[i]
            self.render_chain()
            self.settings_changed()

    def remove_effect(self, ident):
        self.settings['chain'][:] = [e for e in self.settings['chain'] if e['id'] != ident]
        self.render_chain()
        self.settings_changed()

    def on_master(self, scale):
        self.settings['master_db'] = scale.get_value()
        self.settings_changed()

    def on_mute(self, widget):
        self.settings['muted'] = widget.get_active()
        self.settings_changed()

    def settings_changed(self):
        # Coalesce slider/preset events into one complete native configuration.
        if self.save_timer:
            GLib.source_remove(self.save_timer)
        self.save_timer = GLib.timeout_add(25, self.flush_settings)

    def flush_settings(self):
        self.save_timer = None
        self.profile_label.set_label('Spatial profile: ' + hrtf_name(self.settings))
        try:
            if self.audio:
                self.audio.set_settings(self.settings)
        except (AudioError, OSError, subprocess.SubprocessError) as exc:
            self.revoke_selection(exc)
        try:
            self.preferences.save(self.settings)
            self.settings_status.set_label('Settings saved · Playback always starts stopped.')
        except (OSError, ValueError) as exc:
            self.settings_status.set_label(f'Could not save settings: {exc}')
        return GLib.SOURCE_REMOVE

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
            self.audio.set_settings(self.settings)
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
        if self.save_timer:
            GLib.source_remove(self.save_timer)
            self.flush_settings()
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
