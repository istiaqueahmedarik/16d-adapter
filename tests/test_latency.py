"""Supplemental analyzer CLI checks. All audio here is synthetic, not hardware evidence."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave


ROOT = Path(__file__).resolve().parents[1]


class LatencyAnalyzerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def recording(self, name, delay):
        # At 48 kHz: 48 frames = 1 ms; two channels share the sample clock.
        samples = [(10000 if 48 <= i < 56 else 0,
                    10000 if 48 + delay <= i < 56 + delay else 0)
                   for i in range(1200)]
        with wave.open(str(self.directory / name), 'wb') as output:
            output.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
            output.writeframes(b''.join(struct.pack('<hh', *frame) for frame in samples))

    def analyze(self, manifest):
        path = self.directory / 'session.json'
        path.write_text(json.dumps(manifest))
        return subprocess.run([sys.executable, str(ROOT / 'tools/measure_latency.py'), str(path)],
                              text=True, capture_output=True)

    def test_reports_paired_delays_without_calling_synthetic_audio_physical_proof(self):
        self.recording('direct.wav', 480)
        self.recording('virtual.wav', 504)
        result = self.analyze({'evidence_kind': 'synthetic', 'pairs': [
            {'direct': 'direct.wav', 'virtual': 'virtual.wav'}]})
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['pairs'][0]['direct_ms'], 10)
        self.assertEqual(report['pairs'][0]['virtual_ms'], 10.5)
        self.assertEqual(report['pairs'][0]['added_ms'], .5)
        self.assertEqual(report['physical_target_status'], 'unverified')
        self.assertEqual(report['evidence_kind'], 'synthetic')

    def test_repeated_pairs_report_dispersion_and_conservative_uncertainty_bound(self):
        self.recording('direct.wav', 480)
        pairs = []
        for index, delay in enumerate((504, 528, 552)):
            self.recording(f'virtual{index}.wav', delay)
            pairs.append({'direct': 'direct.wav', 'virtual': f'virtual{index}.wav'})
        result = self.analyze({'evidence_kind': 'physical-common-clock',
                               'systematic_uncertainty_ms': .1, 'pairs': pairs})
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['summary']['added_mean_ms'], 1)
        self.assertEqual(report['summary']['added_sample_stdev_ms'], .5)
        self.assertAlmostEqual(report['summary']['observed_upper_bound_ms'], 1.6833333333)
        self.assertEqual(report['summary']['observed_target_comparison'], 'exceeds_target')
        self.assertEqual(report['physical_target_status'], 'unverified')

    def test_rejects_missing_response_instead_of_inventing_a_delay(self):
        self.recording('direct.wav', 480)
        self.recording('silent-response.wav', 5000)
        result = self.analyze({'pairs': [{'direct': 'direct.wav', 'virtual': 'silent-response.wav'}]})
        self.assertEqual(result.returncode, 2)
        self.assertIn('silent channel', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_refuses_bounds_without_calibration_and_repeated_trials(self):
        self.recording('direct.wav', 480)
        self.recording('virtual.wav', 504)
        for metadata in ({}, {'systematic_uncertainty_ms': .1}):
            with self.subTest(metadata=metadata):
                result = self.analyze({**metadata, 'pairs': [{'direct': 'direct.wav', 'virtual': 'virtual.wav'}]})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)['summary']['observed_target_comparison'], 'unverified')

    def test_rejects_invalid_uncertainty(self):
        self.recording('direct.wav', 480)
        result = self.analyze({'systematic_uncertainty_ms': -1,
                               'pairs': [{'direct': 'direct.wav', 'virtual': 'direct.wav'}]})
        self.assertEqual(result.returncode, 2)
        self.assertIn('finite nonnegative', result.stderr)

    def test_16d_reports_first_calibrated_arrival_not_stronger_late_reflection(self):
        self.recording('direct.wav', 480)
        # First response is 10.5 ms; a stronger reflection arrives 4 ms later.
        samples = [(10000 if 48 <= i < 56 else 0,
                    1000 if 552 <= i < 560 else 10000 if 744 <= i < 752 else 0)
                   for i in range(1200)]
        with wave.open(str(self.directory / 'effect.wav'), 'wb') as output:
            output.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
            output.writeframes(b''.join(struct.pack('<hh', *frame) for frame in samples))
        result = self.analyze({'evidence_kind': 'synthetic', 'playback_effect': '16d',
            'onset_threshold_pcm': 500, 'onset_calibration': 'synthetic quiet floor 0; first arrival 1000',
            'systematic_uncertainty_ms': .1,
            'pairs': [{'direct': 'direct.wav', 'virtual': 'effect.wav'}] * 3})
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['pairs'][0]['virtual_recording']['response_frame'], 552)
        self.assertEqual(report['summary']['added_mean_ms'], .5)
        self.assertEqual(report['playback_effect'], '16d')
        self.assertEqual(report['summary']['target_ms'], None)
        self.assertEqual(report['summary']['observed_target_comparison'], 'not_applicable')
        self.assertEqual(report['physical_target_status'], 'unverified')

    def test_16d_refuses_unqualified_peak_timing_or_missing_calibration_notes(self):
        self.recording('direct.wav', 480)
        for metadata in ({}, {'onset_threshold_pcm': 500},
                         {'onset_threshold_pcm': 0, 'onset_calibration': 'invalid floor'}):
            with self.subTest(metadata=metadata):
                result = self.analyze({'playback_effect': '16d', **metadata,
                    'pairs': [{'direct': 'direct.wav', 'virtual': 'direct.wav'}]})
                self.assertEqual(result.returncode, 2)
                self.assertIn('onset', result.stderr)
                self.assertEqual(result.stdout, '')
