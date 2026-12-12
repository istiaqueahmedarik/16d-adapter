"""Compatibility of saved chains with the position-check extension."""
import unittest
import os
from unittest.mock import patch
from virtual_speaker.settings import defaults, new_effect, validate, command, hrtf_dataset, hrtf_name


class SpatialSettingsTest(unittest.TestCase):
    def test_legacy_settings_keep_baseline_and_selected_profile_survives_validation(self):
        settings = defaults()
        settings.pop('hrtf_profile')
        self.assertEqual(validate(settings)['hrtf_profile'], 'kemar')
        settings['hrtf_profile'] = 'sonicom-p0002'
        self.assertEqual(validate(settings)['hrtf_profile'], 'sonicom-p0002')
        for bad in ('missing', None, [], True):
            settings['hrtf_profile'] = bad
            with self.assertRaises(ValueError):
                validate(settings)

    def test_selected_profile_path_and_explicit_override(self):
        settings = defaults()
        settings['hrtf_profile'] = 'sonicom-p0002'
        with patch.dict(os.environ, {'XDG_DATA_HOME': '/tmp/16d-profile-test-data'}, clear=True):
            self.assertEqual(hrtf_dataset(settings), '/tmp/16d-profile-test-data/16d/hrtf/sonicom-p0002.sofa')
            self.assertIn('B', hrtf_name(settings))
            os.environ['SIXTEEND_HRTF'] = '/tmp/explicit-missing-profile.sofa'
            self.assertEqual(hrtf_dataset(settings), '/tmp/explicit-missing-profile.sofa')
            self.assertEqual(hrtf_name(settings), 'Custom profile override')

    def test_old_preferences_default_to_orbit_without_losing_settings(self):
        settings = defaults()
        effect = new_effect('16D', [])
        effect.pop('position')
        effect.update(intensity=1, period=18, direction=1)
        settings['chain'] = [effect]
        restored = validate(settings)
        self.assertEqual(restored['chain'][0]['position'], 0)
        self.assertEqual(restored['chain'][0]['period'], 18)
        self.assertEqual(restored['chain'][0]['intensity'], 1)
        self.assertNotIn('position', settings['chain'][0])
        self.assertTrue(command(restored).startswith('chain2 '))

    def test_invalid_positions_rejected_before_native_control(self):
        settings = defaults()
        settings['chain'] = [new_effect('16D', [])]
        for position in (-1, 7, .5, True, 'Above', None):
            with self.subTest(position=position):
                settings['chain'][0]['position'] = position
                with self.assertRaises(ValueError):
                    command(settings)
