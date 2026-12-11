"""Native PipeWire control only. Audio never enters the Python process."""
import json
import subprocess
import tempfile
import time

SINK_NAME = '16d.virtual-speaker'
PLAYBACK_NAME = SINK_NAME + '.forward'


class AudioError(RuntimeError):
    pass


def snapshot():
    try:
        return json.loads(subprocess.check_output(['pw-dump'], timeout=3, stderr=subprocess.PIPE))
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise AudioError('Cannot read PipeWire. Check that your audio session is running.') from exc


def props(obj):
    return obj.get('info', {}).get('props', {})


class Audio:
    def __init__(self):
        self.process = None
        self.errors = tempfile.TemporaryFile(mode='w+t')

    def open(self):
        self.process = subprocess.Popen([
            'pw-loopback', '--name', SINK_NAME,
            '--capture-props', json.dumps({
                'node.name': SINK_NAME, 'node.description': '16d Virtual Speaker',
                'media.class': 'Audio/Sink', 'node.virtual': True,
                'priority.session': 0, 'node.autoconnect': False,
            }),
            '--playback-props', json.dumps({
                'node.name': PLAYBACK_NAME, 'node.description': '16d Forwarding',
                'node.autoconnect': False, 'node.dont-fallback': True,
                'node.virtual': True,
            }),
        ], stderr=self.errors, stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise AudioError('PipeWire could not create the virtual speaker.')
            if self.node(snapshot(), PLAYBACK_NAME):
                return
            time.sleep(.03)
        self.close()
        raise AudioError('Timed out creating the virtual speaker.')

    @staticmethod
    def node(graph, name):
        return next((o for o in graph if o['type'].endswith(':Node') and props(o).get('node.name') == name), None)

    def devices(self, graph):
        hardware = {o['id']: o for o in graph if o['type'].endswith(':Device')
                    and props(o).get('device.api') in ('alsa', 'bluez5')}

        def available(node):
            device = hardware.get(props(node).get('device.id'))
            if device is None:
                return False
            if props(device).get('api.bluez5.connection', 'connected') != 'connected':
                return False
            params = device.get('info', {}).get('params', {})
            profiles = params.get('Profile', [])
            if profiles and all(p.get('name') == 'off' or p.get('available') == 'no'
                                for p in profiles):
                return False
            # A suspended node may still be connected; Route availability is the
            # hardware signal. Unknown availability must remain usable (e.g. ALSA).
            index = props(node).get('card.profile.device')
            if index is None:
                return True
            active_profiles = {p['index'] for p in profiles if 'index' in p}
            routes = [r for r in params.get('EnumRoute', [])
                      if r.get('direction') == 'Output' and index in r.get('devices', [])
                      and (not active_profiles or not r.get('profiles')
                           or active_profiles.intersection(r['profiles']))]
            if routes:
                return any(r.get('available') != 'no' for r in routes)
            # With an active profile, no compatible route means this stale node
            # belongs to another profile. Devices without route metadata still work.
            return not params.get('EnumRoute')

        return sorted([
            o for o in graph if o['type'].endswith(':Node')
            and props(o).get('media.class') == 'Audio/Sink'
            and available(o)
        ], key=lambda o: str(props(o).get('node.description', props(o).get('node.name', ''))))

    def forwarding_to(self, graph, serial):
        source = self.node(graph, PLAYBACK_NAME)
        target = next((o for o in self.devices(graph)
                       if props(o).get('object.serial') == serial), None)
        if source is None or target is None:
            return False
        links = [o['info'] for o in graph if o['type'].endswith(':Link')
                 and o.get('info', {}).get('output-node-id') == source['id']]
        return (len(links) == 2 and all(link['input-node-id'] == target['id']
                                      and link.get('state') != 'error' for link in links))

    def stop(self):
        graph = snapshot()
        source = self.node(graph, PLAYBACK_NAME)
        if not source:
            return
        for obj in graph:
            if obj['type'].endswith(':Link') and obj.get('info', {}).get('output-node-id') == source['id']:
                try:
                    result = subprocess.run(['pw-link', '-d', str(obj['id'])], capture_output=True, timeout=3)
                except (OSError, subprocess.SubprocessError) as exc:
                    raise AudioError('Could not stop forwarding. Close the window to remove the speaker.') from exc
                if result.returncode:
                    # A disappearing target also deletes its links.
                    remaining = snapshot()
                    if any(o['id'] == obj['id'] and props(o).get('object.serial') == props(obj).get('object.serial') for o in remaining):
                        raise AudioError('Could not stop forwarding. Close the window to remove the speaker.')

    def start(self, serial):
        self.stop()
        graph = snapshot()
        target = next((o for o in self.devices(graph) if props(o).get('object.serial') == serial), None)
        source = self.node(graph, PLAYBACK_NAME)
        if target is None or source is None:
            raise AudioError('Output unavailable. Select an output device again.')
        def ports(node, direction):
            return {props(o).get('audio.channel'): o for o in graph
                    if o['type'].endswith(':Port') and props(o).get('node.id') == node['id']
                    and props(o).get('port.direction') == direction}
        outputs, inputs = ports(source, 'out'), ports(target, 'in')
        if not all(c in outputs and c in inputs for c in ('FL', 'FR')):
            raise AudioError('This version requires an output with front left and right channels.')
        try:
            for channel in ('FL', 'FR'):
                subprocess.run(['pw-link', str(outputs[channel]['id']), str(inputs[channel]['id'])],
                               check=True, capture_output=True, timeout=3)
            current = snapshot()
            if not self.forwarding_to(current, serial):
                raise AudioError('Output disconnected. Select an output device again.')
        except (OSError, subprocess.SubprocessError, AudioError) as exc:
            self.stop()
            raise AudioError('Could not connect the selected output. Select an available output and try again.') from exc

    def close(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
            self.process = None
        self.errors.close()
