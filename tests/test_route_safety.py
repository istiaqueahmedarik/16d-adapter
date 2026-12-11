"""Recorded-shape Device params at the public output discovery boundary."""
import unittest
from virtual_speaker.audio import Audio


def routed_graph(active=0, shared=True):
    routes = [dict(index=0, direction='Output', name='headphones', available='yes',
                   devices=[0], profiles=[1])]
    if shared:
        routes.append(dict(index=1, direction='Output', name='speaker', available='yes',
                           devices=[0], profiles=[2]))
    return [dict(id=10, type='PipeWire:Interface:Device', info=dict(
        props={'device.api': 'alsa', 'object.serial': 100}, params={
            'Profile': [dict(index=1, name='analog')], 'EnumRoute': routes,
            'Route': [dict(routes[active], device=0)]})),
        dict(id=20, type='PipeWire:Interface:Node', info=dict(props={
            'device.id': 10, 'card.profile.device': 0, 'object.serial': 200,
            'media.class': 'Audio/Sink', 'node.name': 'shared-output'}))]


class RouteSafetyTest(unittest.TestCase):
    def test_shared_headphone_speaker_sink_never_selectable_even_before_route_switch(self):
        audio = Audio()
        try:
            self.assertEqual(audio.devices(routed_graph()), [])
            # Same node/serial, policy switches active Route to built-in speakers.
            self.assertEqual(audio.devices(routed_graph(active=1)), [])
        finally:
            audio.close()

    def test_active_route_loss_is_not_masked_by_available_enumerated_route(self):
        nodes = routed_graph(shared=False)
        audio = Audio()
        try:
            self.assertEqual(len(audio.devices(nodes)), 1)
            nodes[0]['info']['params']['Route'][0]['available'] = 'no'
            self.assertEqual(audio.devices(nodes), [])
            nodes[0]['info']['params']['Route'] = []
            self.assertEqual(audio.devices(nodes), [])
        finally:
            audio.close()

    def test_selection_identity_changes_with_profile_and_route_on_same_node(self):
        nodes = routed_graph(shared=False)
        audio = Audio()
        try:
            original = audio.identity(nodes, 200)
            nodes[0]['info']['params']['Profile'][0]['index'] = 2
            self.assertNotEqual(audio.identity(nodes, 200), original)
            nodes[0]['info']['params']['Profile'][0]['index'] = 1
            nodes[0]['info']['params']['Route'][0]['name'] = 'replacement-route'
            self.assertNotEqual(audio.identity(nodes, 200), original)
        finally:
            audio.close()
