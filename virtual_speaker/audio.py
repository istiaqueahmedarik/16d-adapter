"""Native PipeWire control only. Audio never enters the Python process."""
import json
import os
import pathlib
import uuid
import subprocess
import tempfile
import time

SINK_NAME = '16d.virtual-speaker'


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
        self.links = []
        self.link_serials = None
        self.processor = None
        self.processor_name = None
        self.processor_serial = None
        self.effect = 0
        self.orbit = {"period": 12.0, "intensity": .6, "direction": -1}
        self.room_amount = .2
        self.errors = tempfile.TemporaryFile(mode='w+t')

    def open(self):
        # Keep the sink independently owned: losing forwarding control must never
        # remove application playback's destination and trigger desktop fallback.
        self.process = subprocess.Popen(['pw-cli'], stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL, stderr=self.errors,
                                        text=True)
        self.process.stdin.write('create-node adapter { factory.name = support.null-audio-sink '
                                 'node.name = "' + SINK_NAME + '" '
                                 'node.description = "16d Virtual Speaker" '
                                 'media.class = Audio/Sink node.virtual = true '
                                 'priority.session = 0 node.autoconnect = false '
                                 'monitor.channel-volumes = true '
                                 'audio.position = [ FL FR ] }\n')
        self.process.stdin.flush()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise AudioError('PipeWire could not create the virtual speaker.')
            if self.node(snapshot(), SINK_NAME):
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
                # Null adapters have no physical route to switch under us. Real
                # outputs without route identity cannot meet the safety contract.
                return props(node).get("factory.name") == "support.null-audio-sink"
            active_profiles = {p['index'] for p in profiles if 'index' in p}
            # Check every profile: a shared ALSA PCM can retain its node and links
            # while policy reroutes headphones to speakers between status polls.
            routes = [r for r in params.get('EnumRoute', [])
                      if r.get('direction') == 'Output' and index in r.get('devices', [])]
            if props(device).get('device.api') == 'alsa' and len(routes) != 1:
                return False
            compatible = [r for r in routes if not active_profiles or not r.get('profiles')
                          or active_profiles.intersection(r['profiles'])]
            active = [r for r in params.get('Route', [])
                      if r.get('direction') == 'Output' and r.get('device') == index]
            return bool(compatible and active and all(r.get('available') != 'no' and
                        any(r.get('index') == candidate.get('index') and
                            candidate.get('available') != 'no' for candidate in compatible)
                        for r in active))

        return sorted([
            o for o in graph if o['type'].endswith(':Node')
            and props(o).get('media.class') == 'Audio/Sink'
            and available(o)
        ], key=lambda o: str(props(o).get('node.description', props(o).get('node.name', ''))))

    def identity(self, graph, serial):
        node = next((o for o in self.devices(graph) if props(o).get('object.serial') == serial), None)
        if node is None:
            return None
        device = next(o for o in graph if o['id'] == props(node)['device.id'])
        params = device.get('info', {}).get('params', {})
        index = props(node).get('card.profile.device')
        return (serial, props(device).get('object.serial'), index,
                tuple(p.get('index') for p in params.get('Profile', [])),
                tuple((r.get('index'), r.get('name')) for r in params.get('Route', [])
                      if r.get('direction') == 'Output' and r.get('device') == index))

    def forwarding_to(self, graph, serial):
        source = self.node(graph, SINK_NAME)
        processor = self.node(graph, self.processor_name)
        target = next((o for o in self.devices(graph)
                       if props(o).get('object.serial') == serial), None)
        if (source is None or target is None or processor is None
                or props(processor).get('object.serial') != self.processor_serial
                or self.processor is None or self.processor.poll() is not None
                or not self.links or any(p.poll() is not None for p in self.links)):
            return False
        # Exact channel endpoints on both edges; extra parallel/direct routes fail.
        owned = {source['id'], processor['id']}
        link_objects = [o for o in graph if o['type'].endswith(':Link')
                 and o.get('info', {}).get('output-node-id') in owned]
        serials = {props(o).get('object.serial') for o in link_objects}
        if self.link_serials is not None and serials != self.link_serials:
            return False
        owners = {o['id'] for o in graph if o['type'].endswith(':Client')
                  and str(props(o).get('application.process.id')) in {str(p.pid) for p in self.links}}
        if not owners or any(props(o).get('client.id') not in owners for o in link_objects):
            return False
        links = [o['info'] for o in link_objects]
        expected = set()
        for first, second in ((source, processor), (processor, target)):
            outputs, inputs = self.ports(graph, first, 'out'), self.ports(graph, second, 'in')
            for channel in ('FL', 'FR'):
                if channel not in outputs or channel not in inputs:
                    return False
                expected.add((first['id'], outputs[channel]['id'], second['id'], inputs[channel]['id']))
        actual = {(l['output-node-id'], l['output-port-id'], l['input-node-id'], l['input-port-id'])
                  for l in links if l.get('state') != 'error'}
        return len(links) == 4 and actual == expected

    @staticmethod
    def ports(graph, node, direction):
        return {props(o).get('audio.channel'): o for o in graph
                if o['type'].endswith(':Port') and props(o).get('node.id') == node['id']
                and props(o).get('port.direction') == direction}

    def set_effect(self, effect):
        if effect not in (0, 1):
            raise AudioError('Unknown playback effect.')
        self.effect = effect
        if self.processor is not None:
            if self.processor.poll() is not None:
                raise AudioError('Playback processor failed. Select an output to restart.')
            try:
                self.processor.stdin.write('mode ' + str(effect) + '\n')
                self.processor.stdin.flush()
            except (OSError, ValueError) as exc:
                raise AudioError('Playback processor failed. Select an output to restart.') from exc

    def set_orbit(self, **changes):
        bounds = {'period': (3, 30), 'intensity': (0, 1), 'direction': (-1, 1)}
        for key, value in changes.items():
            if key not in bounds or not bounds[key][0] <= value <= bounds[key][1] or (key == 'direction' and value not in (-1, 1)):
                raise AudioError('Invalid orbit control.')
        self.orbit.update(changes)
        if self.processor is not None:
            if self.processor.poll() is not None:
                raise AudioError('Playback processor failed. Select an output to restart.')
            try:
                self.processor.stdin.write(''.join(f'{key} {value}\n' for key, value in changes.items()))
                self.processor.stdin.flush()
            except (OSError, ValueError) as exc:
                raise AudioError('Playback processor failed. Select an output to restart.') from exc

    def set_room_amount(self, amount):
        if not 0 <= amount <= 1:
            raise AudioError('Room amount must be between 0 and 1.')
        self.room_amount = amount
        if self.processor is not None:
            if self.processor.poll() is not None:
                raise AudioError('Playback processor failed. Select an output to restart.')
            try:
                self.processor.stdin.write('room ' + str(amount) + '\n')
                self.processor.stdin.flush()
            except (OSError, ValueError) as exc:
                raise AudioError('Playback processor failed. Select an output to restart.') from exc

    @staticmethod
    def terminate(process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)

    def stop(self):
        # Non-lingering links belong to a separate client. Its exit revokes forwarding
        # without any graph query or disconnect command, even when those fail.
        for process in self.links:
            self.terminate(process)
        for process in self.links:
            process.stdin.close()
        self.links.clear()
        self.link_serials = None
        if self.processor is not None:
            self.terminate(self.processor)
            self.processor.stdin.close()
            self.processor = None
        self.processor_name = None
        self.processor_serial = None

    def start(self, serial, identity=None):
        self.stop()
        graph = snapshot()
        target = next((o for o in self.devices(graph) if props(o).get('object.serial') == serial), None)
        source = self.node(graph, SINK_NAME)
        if target is None or source is None or (identity is not None and self.identity(graph, serial) != identity):
            raise AudioError('Output unavailable. Select an output device again.')
        try:
            binary = pathlib.Path(__file__).resolve().parent.parent / 'native/build/16d-processor'
            self.processor_name = '16d.processor.' + uuid.uuid4().hex
            dataset = os.environ.get('SIXTEEND_HRTF', '/usr/share/libmysofa/MIT_KEMAR_normal_pinna.sofa')
            self.processor = subprocess.Popen([str(binary), self.processor_name, str(self.effect), dataset],
                                              stdin=subprocess.PIPE, text=True,
                                              stdout=subprocess.DEVNULL, stderr=self.errors)
            deadline = time.monotonic() + 10
            processor = None
            while time.monotonic() < deadline:
                if self.processor.poll() is not None:
                    raise AudioError('Playback processor failed to load. Check the native build and HRTF dataset.')
                graph = snapshot()
                processor = self.node(graph, self.processor_name)
                if processor and all(c in self.ports(graph, processor, d)
                                     for c in ('FL', 'FR') for d in ('in', 'out')):
                    break
                time.sleep(.02)
            else:
                raise AudioError('Playback processor did not become ready.')
            self.set_orbit(**self.orbit)
            self.set_room_amount(self.room_amount)
            self.processor_serial = props(processor)['object.serial']
            source = self.node(graph, SINK_NAME)
            target = next((o for o in self.devices(graph) if props(o).get('object.serial') == serial), None)
            if source is None or target is None or (identity is not None and self.identity(graph, serial) != identity):
                raise AudioError('Output disconnected. Select an output device again.')
            owner = subprocess.Popen(['pw-cli'], stdin=subprocess.PIPE, text=True,
                                     stdout=subprocess.DEVNULL, stderr=self.errors)
            self.links.append(owner)
            for first, second in ((source, processor), (processor, target)):
                outputs, inputs = self.ports(graph, first, 'out'), self.ports(graph, second, 'in')
                if not all(c in outputs and c in inputs for c in ('FL', 'FR')):
                    raise AudioError('This version requires front left and right output channels.')
                for channel in ('FL', 'FR'):
                    owner.stdin.write('create-link ' + str(first['id']) + ' ' +
                                      str(props(outputs[channel])['port.id']) + ' ' +
                                      str(second['id']) + ' ' + str(props(inputs[channel])['port.id']) +
                                      ' { object.linger = false }\n')
            owner.stdin.flush()
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if any(p.poll() is not None for p in self.links):
                    break
                current = snapshot()
                if identity is not None and self.identity(current, serial) != identity:
                    raise AudioError('Output route or profile changed. Select an output again.')
                if self.forwarding_to(current, serial):
                    owned = {source['id'], processor['id']}
                    self.link_serials = {props(o).get('object.serial') for o in current
                        if o['type'].endswith(':Link') and o['info']['output-node-id'] in owned}
                    return
                time.sleep(.02)
            raise AudioError('Output disconnected. Select an output device again.')
        except (OSError, subprocess.SubprocessError, AudioError) as exc:
            self.stop()
            raise AudioError(str(exc) if isinstance(exc, AudioError) else 'Could not start playback. Build native/processor and select an available output.') from exc

    def close(self):
        self.stop()
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
            self.process.stdin.close()
            self.process = None
        self.errors.close()
