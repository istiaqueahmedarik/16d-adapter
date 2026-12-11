#!/usr/bin/env python3
"""Offline paired recording analysis (Bypass or 16D). Never changes audio routing/settings."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct
import wave


def onset(samples, threshold_pcm=None):
    """First three sustained samples above a calibrated floor or 20% peak."""
    peak = max(map(abs, samples), default=0)
    if peak == 0:
        raise ValueError('silent channel: no pulse')
    if peak >= 32767:
        raise ValueError('clipped channel: recapture at lower level')
    threshold = peak * .2 if threshold_pcm is None else threshold_pcm
    run = 0
    for index, sample in enumerate(samples):
        run = run + 1 if abs(sample) >= threshold else 0
        if run == 3:
            start = index - 2
            if start == 0:
                raise ValueError('pulse starts at frame zero: add pre-roll')
            return start
    raise ValueError('no pulse with three consecutive above-threshold samples')


def recording(path, threshold_pcm=None):
    payload = path.read_bytes()
    with wave.open(str(path), 'rb') as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getcomptype()) != (2, 2, 'NONE'):
            raise ValueError('recordings must be stereo signed 16-bit PCM WAV')
        rate = audio.getframerate()
        frames = audio.getnframes()
        if not 8000 <= rate <= 384000 or not 0 < frames <= rate * 60:
            raise ValueError('each pulse recording must be 0–60 seconds at 8–384 kHz')
        raw = audio.readframes(frames)
        if len(raw) != frames * 4:
            raise ValueError('truncated WAV recording')
    values = list(struct.iter_unpack('<hh', raw))
    reference = onset([frame[0] for frame in values], threshold_pcm)
    response = onset([frame[1] for frame in values], threshold_pcm)
    if response < reference:
        raise ValueError('response precedes reference: verify channel assignment/trigger')
    return {'path': str(path), 'sha256': hashlib.sha256(payload).hexdigest(),
            'sample_rate_hz': rate, 'reference_frame': reference, 'response_frame': response,
            'delay_ms': (response - reference) * 1000 / rate,
            'recording_duration_s': frames / rate}


def analyze(path):
    manifest = json.loads(path.read_text())
    kind = manifest.get('evidence_kind', 'unspecified')
    if kind not in ('physical-common-clock', 'software-monitor', 'synthetic', 'unspecified'):
        raise ValueError('unknown evidence_kind')
    effect = manifest.get('playback_effect', 'bypass')
    if effect not in ('bypass', '16d'):
        raise ValueError('playback_effect must be bypass or 16d')
    threshold = manifest.get('onset_threshold_pcm')
    if threshold is not None:
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold) or not 0 < threshold < 32767:
            raise ValueError('onset_threshold_pcm must be finite and between 0 and 32767')
        if not isinstance(manifest.get('onset_calibration'), str) or not manifest['onset_calibration'].strip():
            raise ValueError('absolute onset requires onset_calibration notes')
    if effect == '16d' and threshold is None:
        raise ValueError('16d requires calibrated onset_threshold_pcm; relative peak may select a reflection')
    pairs = []
    for pair in manifest['pairs']:
        direct = recording(path.parent / pair['direct'], threshold)
        virtual = recording(path.parent / pair['virtual'], threshold)
        if direct['sample_rate_hz'] != virtual['sample_rate_hz']:
            raise ValueError('paired recordings must use the same sample rate')
        pairs.append({'direct_ms': direct['delay_ms'], 'virtual_ms': virtual['delay_ms'],
                      'added_ms': virtual['delay_ms'] - direct['delay_ms'],
                      'direct_recording': direct, 'virtual_recording': virtual})
    if not pairs:
        raise ValueError('at least one direct/virtual pair is required')
    deltas = [pair['added_ms'] for pair in pairs]
    uncertainty = manifest.get('systematic_uncertainty_ms')
    upper = lower = None
    comparison = 'unverified' if effect == 'bypass' else 'not_applicable'
    if uncertainty is not None:
        if isinstance(uncertainty, bool) or not isinstance(uncertainty, (int, float)) or not math.isfinite(uncertainty) or uncertainty < 0:
            raise ValueError('systematic_uncertainty_ms must be a finite nonnegative number')
        # Four onset positions in a paired difference, each conservatively +/- one frame.
        margin = uncertainty + max(4000 / p['direct_recording']['sample_rate_hz'] for p in pairs)
        upper, lower = max(deltas) + margin, min(deltas) - margin
        if len(pairs) >= 3 and effect == 'bypass':
            comparison = ('within_observed_bound' if upper <= 1 else
                          'exceeds_target' if max(deltas) - margin > 1 else 'inconclusive')
    return {'schema_version': 2, 'evidence_kind': kind,
            'playback_effect': effect,
            'timing_method': 'absolute-first-sustained-arrival' if threshold is not None else 'relative-peak-onset',
            'timing_note': 'Detected signal onset includes filter and propagation delay; it is not an isolated transport-delay measurement. Calibration notes are supplied, not verified.',
            'physical_target_status': 'unverified',
            'physical_target_note': 'Offline analysis cannot verify physical acquisition, matched '
                'routing/settings, calibration or audible stability. Review original recordings '
                'and session notes before any product acceptance claim.',
            'manifest': manifest, 'pairs': pairs,
            'summary': {'target_ms': 1 if effect == 'bypass' else None,
                        'pair_count': len(pairs), 'direct_mean_ms': statistics.mean(p['direct_ms'] for p in pairs),
                        'virtual_mean_ms': statistics.mean(p['virtual_ms'] for p in pairs),
                        'added_mean_ms': statistics.mean(deltas), 'added_min_ms': min(deltas),
                        'added_max_ms': max(deltas),
                        'observed_lower_bound_ms': lower, 'observed_upper_bound_ms': upper,
                        'observed_target_comparison': comparison,
                        'added_sample_stdev_ms': statistics.stdev(deltas) if len(deltas) > 1 else None}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, help='session JSON; relative WAV paths resolve beside it')
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.manifest), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, wave.Error, EOFError) as error:
        parser.exit(2, f'Invalid measurement: {error}\n')


if __name__ == '__main__':
    main()
