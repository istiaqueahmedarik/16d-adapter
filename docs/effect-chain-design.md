# Master volume and effect chain

Status: design confirmed and implementation authorized on 2026-12-12. Implementation and verification are recorded below; headphone acceptance remains pending.

## Confirmed decisions

The listener confirmed the following on 2026-12-11:

- Add Master volume after all playback effects, supporting attenuation and enough boost to compensate for quieter 16D playback. Include peak protection against digital clipping.
- Replace single-effect selection with an ordered effect chain, processed from top to bottom. Entries can be added, removed, reordered, and individually enabled or disabled.
- Initially offer 16D and Reverb. An empty chain forwards audio without intentional effects, followed by Master volume.
- Provide Reverb presets Small Room, Large Room, Cinema Hall, Large Mall, and Cathedral. Presets are adjustable starting points, with Amount and Decay controls.
- Master volume ranges from -60 to +18 dB with a separate mute, defaults to 0 dB, and has peak protection always enabled. Boost does not guarantee a particular perceived loudness; protection can reduce peaks.
- Allow repeated instances of either effect, each with independent settings, up to eight entries per chain.
- Permit live additions, removals, reordering, enable/disable changes, and parameter adjustments with smooth transitions. Disabling or removing Reverb fades its tail; Stop silences all forwarding immediately.
- Retain the existing 16D Room reflections as an independent control alongside standalone Reverb.
- Save and restore the chain, preset choices, effect parameters, and Master volume across launches. Always launch stopped. First launch uses an empty chain and 0 dB Master volume.

These decisions supersede the single-active-effect, no-separate-volume-control, and no-preference-persistence restrictions in effects-design.md and spec.md. Saved settings replace the prior requirement to reset every launch to Bypass. Other existing requirements remain applicable unless explicitly revised during the interview.

## Acceptance

The listener confirmed automated checks for volume, effect order, presets, persistence, transitions, and output-disconnection behavior, followed by their own headphone assessment of loudness and reverb. Named spaces are approximations, not measured acoustic replicas. Existing requirements for exclusive output routing, fault silence, explicit recovery, and honest latency reporting continue to apply.

## Delivered behavior

- Ordered, scrollable effect entries with independent controls, enable checkboxes, Move up / Move down, and Remove. Add effect is disabled at eight entries.
- 16D retains 3–30 second orbit, intensity, direction, and Room reflections. The height update adds fixed Front / Behind / Above / Below / Left / Right checks and extends 3D orbit to +80° / −40° at maximum intensity; see [native processing notes](native-effects.md#height-path-and-position-checks--2026-12-12). Reverb offers Amount 0–100% and Decay 0.1–12 seconds. Selecting a preset resets that instance's Amount and Decay to the starting values below; subsequent adjustments retain the selected starting-point name.
- Master volume defaults to 0 dB, ranges from -60 to +18 dB, and includes mute. Stereo-linked peak protection limits the sample peak to 0.98 full scale with immediate gain reduction and roughly 100 ms release. It is not an intersample/true-peak limiter, loudness normalization, or a guarantee about physical sound pressure. At 0 dB, an empty chain has nominal unity gain below the protection threshold, subject to floating-point smoothing precision.
- Gain/mute use approximately 20 ms exponential smoothing; mute settles to exact zero. Topology, enable, and preset changes crossfade two native chains over 50 ms. Startup uses the selected chain immediately, avoiding a boosted dry interval while a saved spatial chain warms up. Surviving instances keep their DSP history; removal fades the old tail during the crossfade. Stop revokes forwarding links without waiting for tails.
- Preferences are validated and atomically replaced at `$XDG_CONFIG_HOME/16d/settings.json` (normally `~/.config/16d/settings.json`). Chain order, instance parameters, enable state, master gain, and mute are saved. The output device and running state are never saved. Invalid settings produce a visible message and stopped defaults; the original file is left intact unless the listener changes settings.
- Python sends complete bounded configurations to one native processor. A lock-free single-producer/single-consumer queue transfers them to the audio callback. HRTF banks are shared, while DSP histories are independent per instance. Audio does not enter Python. Two preallocated native state banks support crossfades without callback allocation, locks, or I/O. An unchanged prefix is evaluated once during a crossfade, and the FIR dot product uses SSE2 where available with a portable scalar fallback; finite-signal checks remain enabled. Callback work and state copying are bounded by eight entries; expensive chains still require load/latency evaluation on the listener's hardware.
- Reverb uses an eight-line, damped, orthogonal feedback delay network, with different delay scales and damping for the presets. Decay controls feedback attenuation; actual frequency-dependent decay also reflects damping.

| Preset | Initial Amount | Initial Decay |
| --- | ---: | ---: |
| Small Room | 18% | 0.6 s |
| Large Room | 25% | 1.4 s |
| Cinema Hall | 30% | 2.4 s |
| Large Mall | 38% | 3.8 s |
| Cathedral | 45% | 6.0 s |

## Verification

Implementation is complete; headphone acceptance remains pending. Verification on 2026-12-12:

- The native build passes with `-Wall -Wextra -Werror`; Python compilation and `git diff --check` pass.
- A fresh 38-test GTK/PipeWire suite completed in 424.769 seconds: 36 passed initially. The Reverb test missed a complete impulse because its five-second recording window was shorter than the four-second pulse interval plus its excluded startup/tail margins. Extending capture to six seconds fixed that test; the targeted rerun passed in 66.662 seconds, including all five presets, Amount/Decay, duplicate effects, live reordering, bypass, Stop, and unselected-output silence.
- One startup check timed out in that full run. With improved failure-status reporting, the same startup/lifecycle check passed ten consecutive reruns in 41.892 seconds. The original timeout was not reproduced or conclusively diagnosed; this is not a claim that one uninterrupted full-suite run was entirely green.
- The fresh suite passed eight simultaneous 16D instances and live reordering, independent settings and chain limits, stopped relaunch with saved settings, corrupt-file handling, master gain/mute/peak bounds, original stereo/orbit/Room behavior, exclusive routing, disconnection/recovery, processing faults, transitions, and window cleanup apart from the startup timeout noted above. Synthetic signal capture used disposable native null outputs; no test tones were sent to hardware.
- AddressSanitizer/UndefinedBehaviorSanitizer checks passed for mixed eight-entry chains at 44.1 and 48 kHz, including reorder, enable, preset, Decay extremes, mute, finite output, and peak bounds.
- A supplementary offline native-engine check used matched stereo input and initial phase for 16D → Reverb versus Reverb → 16D. Their normalized RMS difference was 0.812614, confirming that processing order changes the signal. This is separate from the real-window ordering checks and is not listening evidence.
- The GTK layout was rendered and visually inspected: effect settings collapse with summaries so order remains visible, while Master volume and playback controls stay outside the scrolling chain.

Retained logs, supplementary diagnostic sources/binaries, and a baseline HEAD archive are under ignored `native/build/verification-2026-12-12/`: `full-suite.log`, `reverb-recheck.log`, `startup-recheck.log`, `sanitize.log`, `order.log`, and `baseline-head.tar.gz`. The original temporary artifacts were lost when the desktop session reset; these records come from the fresh run and its rechecks.

Automated software-monitor captures establish signal/routing behavior only. Physical added latency, sustained-load glitch acceptance, and the listener's headphone approval remain unverified. Use the updated [listening checklist](listening-acceptance.md) for the remaining subjective assessment.
