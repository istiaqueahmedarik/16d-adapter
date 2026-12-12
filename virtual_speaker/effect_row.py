"""One editable chain entry, with independent controls for each instance."""
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk
from .settings import PRESETS, POSITIONS


class EffectRow(Gtk.Box):
    def __init__(self, app, entry, index, count):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.entry = entry
        self.app = app
        self.set_name(f'effect-{entry["id"]}')
        for setter in (self.set_margin_start, self.set_margin_end,
                       self.set_margin_top, self.set_margin_bottom):
            setter(12)
        header = Gtk.Box(spacing=8)
        self.enabled = Gtk.CheckButton(label=f'{index + 1}. {entry["kind"]}')
        self.enabled.set_active(entry['enabled'])
        self.enabled.set_hexpand(True)
        self.enabled.connect('toggled', lambda w: self.change('enabled', w.get_active()))
        header.append(self.enabled)
        for label, delta, sensitive in (('Move up', -1, index > 0),
                                         ('Move down', 1, index < count - 1)):
            button = Gtk.Button(label=label)
            button.set_sensitive(sensitive)
            button.connect('clicked', lambda _w, d=delta: app.move_effect(entry['id'], d))
            header.append(button)
        remove = Gtk.Button(label='Remove')
        remove.connect('clicked', lambda _w: app.remove_effect(entry['id']))
        header.append(remove)
        self.append(header)
        details = Gtk.Expander(label='Settings')
        self.details = details
        details.set_expanded(False)
        self.fields = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        details.set_child(self.fields)
        self.append(details)
        if entry['kind'] == '16D':
            self.fields.append(Gtk.Label(label='Spatial motion for stereo headphones or earbuds.', xalign=0, wrap=True))
            self.fields.append(Gtk.Label(label='Movement / position check', xalign=0))
            self.position = Gtk.DropDown.new_from_strings(list(POSITIONS))
            self.position.set_name('spatial-position')
            self.position.set_selected(entry.get('position', 0))
            self.fields.append(self.position)
            self.fields.append(Gtk.Label(label='Compare Front, Behind and Above with the same audio. Above is near overhead. Position checks hold still at a fixed height; your perception may vary.', xalign=0, wrap=True))
            self.period = self.scale('period', 'Orbit period (seconds)', 3, 30, .5, 1, 'orbit-period')
            self.intensity = self.scale('intensity', 'Intensity (%) — height and distance', 0, 100, 1, 0, 'orbit-intensity', 100)
            self.direction_label = Gtk.Label(label='Orbit direction (viewed from above)', xalign=0)
            self.fields.append(self.direction_label)
            self.direction = Gtk.DropDown.new_from_strings(['Clockwise', 'Counterclockwise'])
            self.direction.set_selected(0 if entry['direction'] == -1 else 1)
            self.direction.connect('notify::selected', lambda w, _p: self.change('direction', -1 if w.get_selected() == 0 else 1))
            self.fields.append(self.direction)
            self.position.connect('notify::selected', self.on_position)
            self.update_motion_controls()
            self.scale('room', 'Room reflections', 0, 1, .01, 2, 'room-amount')
        else:
            self.fields.append(Gtk.Label(label='Space preset — adjustable starting point', xalign=0))
            self.preset = Gtk.DropDown.new_from_strings(list(PRESETS))
            self.preset.set_name('reverb-preset')
            self.preset.set_selected(list(PRESETS).index(entry['preset']))
            self.fields.append(self.preset)
            self.amount = self.scale('amount', 'Amount (%)', 0, 100, 1, 0, 'reverb-amount', 100)
            self.decay = self.scale('decay', 'Decay (seconds)', .1, 12, .1, 1, 'reverb-decay')
            self.preset.connect('notify::selected', self.on_preset)
        self.update_summary()

    def scale(self, key, label, lower, upper, step, digits, name, factor=1):
        self.fields.append(Gtk.Label(label=label, xalign=0))
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lower, upper, step)
        scale.set_name(name)
        scale.set_digits(digits)
        scale.set_draw_value(True)
        scale.set_value(self.entry[key] * factor)
        scale.connect('value-changed', lambda w: self.change(key, w.get_value() / factor))
        self.fields.append(scale)
        return scale

    def change(self, key, value):
        self.entry[key] = value
        self.update_summary()
        self.app.settings_changed()

    def update_summary(self):
        e = self.entry
        if e['kind'] == '16D':
            mode = POSITIONS[e.get('position', 0)]
            text = (f"Settings · {mode} · {e['period']:g} s · {e['intensity'] * 100:g}% intensity"
                    if e.get('position', 0) == 0 else f'Settings · Position check: {mode}')
        else:
            text = f"Settings · {e['preset']} · {e['amount'] * 100:g}% · {e['decay']:g} s"
        self.details.set_label(text)

    def update_motion_controls(self):
        moving = self.position.get_selected() == 0
        for widget in (self.period, self.intensity, self.direction_label, self.direction):
            widget.set_sensitive(moving)

    def on_position(self, widget, _param):
        self.update_motion_controls()
        self.change('position', widget.get_selected())

    def on_preset(self, widget, _param):
        preset = list(PRESETS)[widget.get_selected()]
        self.entry['preset'] = preset
        amount, decay = PRESETS[preset]
        self.entry.update(amount=amount, decay=decay)
        self.amount.set_value(amount * 100)
        self.decay.set_value(decay)
        self.update_summary()
        self.app.settings_changed()
