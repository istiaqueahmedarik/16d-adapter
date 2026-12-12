# Native live playback effects (ticket #8)

> Update (2026-12-12): [Master volume and effect chain](effect-chain-design.md) supersedes the single-effect, no-volume-slider, and no-persistence scope below. This document retains the earlier design and evidence.

## Height path and position checks — 2026-12-12

The listener reports that the previous renderer is enjoyable but feels only left/right on Galaxy Buds FE. This is a failed front/back/height listening result; the automated signal checks below did not establish perceptual acceptance.

The current path replaces the earlier ±35° maximum, twice-per-circle elevation with one smooth rise and dip per orbit. With phase θ and intensity I, elevation in degrees is I × (60 sin θ + 20 sin² θ): +80° / −40° at full intensity, +48° / −24° at the existing 60% default. Horizontal azimuth still traverses 360°. Inspection of the installed KEMAR file finds 710 measurements spanning −40° to +90° elevation. These are requested rendering positions, not measured listener perceptions.

Each 16D entry now offers 3D orbit or fixed Front (0° azimuth, 0° elevation), Behind (180°, 0°), Above (0°, +80°), Below (0°, −40°), Left (+90°, 0°), and Right (−90°, 0°). Above deliberately stays 10° away from the pole to retain two distinct stereo source positions. The stereo sources keep their ±20° azimuth offsets. Fixed checks use the same native HRTF convolution as the orbit; they disable artistic distance variation, freeze orbit phase and ignore period/intensity/direction. Room remains independent. Orbit controls are insensitive while a fixed check is selected. Returning to orbit resumes its preserved phase. Position changes use the existing 50 ms topology crossfade.

All fixed filters are precomputed with the moving banks at startup; the callback uses the existing preallocated histories. No callback allocations, lookups, extra convolution stages, or direct-path delay were added. That algorithmic statement is not physical latency evidence. The new `chain2` control format adds a bounded position field per entry; the native engine still accepts the earlier `chain` format as moving orbit. Earlier saved preferences without a position field migrate to 3D orbit without changing existing parameters. Fixed selections are saved and restored, with playback still stopped at launch.

For listening, compare Front → Behind → Above with the same voice/percussion material, one 16D entry, Room 0 and standalone Reverb disabled; then return to 3D orbit at full intensity. If fixed positions differ only in tone while remaining inside the head, the generic profile has not established a convincing spatial match. Increasing panning or adding reverb would not demonstrate that the missing cues are fixed. Headphone perception and physical latency remain unverified for this update.

The pre-edit workspace archive, previous binary and diagnostic records are retained under ignored `native/build/spatial-2026-12-12/`. Verification results are recorded after testing in [listening acceptance](listening-acceptance.md).

The GTK window starts stopped with Bypass selected. Start creates one native C
PipeWire `pw_filter`, then installs exactly four owned links: virtual-speaker
monitor FL/FR → processor FL/FR → selected output FL/FR. No direct parallel route
exists. Bypass copies input float samples to the corresponding outputs. Python
only controls native resources and sends small newline commands; it never handles
audio samples. Stop revokes links before terminating the processor, preserving the
independently owned virtual speaker. Quit also removes that speaker.

Health checks cover exact channel endpoints on both edges and the processor's
object serial/process lifetime. Processor exit, lost links, unsupported graph
sample rate, invalid/nonfinite signal, and output identity/availability changes
silence forwarding and require explicit selection and Start. A bad signal is
silenced in the native callback before the main loop exits; the GTK status latches
a failure. There is no automatic Bypass or output fallback.

## Spatial rendering

16D uses the real MIT KEMAR normal-pinna measured HRIR dataset, loaded through
libmysofa at startup. Separate left/right incoming channels become two virtual
sources at orbit center ±20 degrees, with the same elevation/distance trajectory.
Each source has an independent left-ear and right-ear FIR; each ear sums those
two convolutions. The input is never averaged to mono. No source separation or
head tracking is attempted.

The initial orbit travels 360 degrees every 12 seconds. Elevation is ±21 degrees with two
smooth height cycles per orbit. A mild gain/high-frequency variation expresses
gentle distance change (gain .76–1 before fixed .32 effect headroom). The measured
dataset radius stays 1.4 m: this is an artistic distance cue, not measured near-field
acoustics. Bypass has none of that attenuation or filtering. Editable orbit controls
and Room reflections are described below.

Startup precomputes intensity/azimuth points at 44.1 and 48 kHz. SOFA's returned
fractional delays in seconds are embedded in the FIRs without discarding interaural
time cues. Kernels interpolate continuously between those points (updated every
32 samples). The callback performs bounded FIR convolution on preallocated history;
there are no allocations, SOFA lookups, file I/O, or locks in it. Input/output must
be finite. Other graph rates and live graph rate changes fail silent instead of using wrong-rate coefficients or mixing sample histories.
Live mode changes use a reversible 50 ms dry/wet ramp; the native processor and
its four links stay in place. Settled Bypass remains an exact corresponding-channel
copy. The renderer continues through fade-out, then bypasses FIR work after the
wet contribution reaches zero. Room history receives zeros while fully bypassed.

## Build and runtime prerequisites

Run `native/build.sh` with `cc`, `pkg-config`, PipeWire/SPA and libmysofa development
headers installed. Or run `native/build.sh --local-deps` to privately extract Ubuntu
headers without upgrading the desktop runtime. A pre-extracted dependency root can
be supplied as `SIXTEEND_DEV_ROOT=/path/to/root native/build.sh`. Build output is
ignored under `native/build/`; run `run.sh` after building. Missing native binary
produces a visible Start error and no forwarding.

Runtime libraries are `libpipewire-0.3.so.0` and `libmysofa.so.1`. The system dataset
must exist at `/usr/share/libmysofa/MIT_KEMAR_normal_pinna.sofa`; `SIXTEEND_HRTF` can
explicitly select another compatible local dataset. No audio assets or third-party
source are vendored. This slice was built against locally extracted Ubuntu
PipeWire 1.6.2 development headers and libmysofa 1.3.3, using installed runtimes.

## Data provenance and licensing

MIT KEMAR measurements: Copyright 1994 Bill Gardner and Keith Martin, MIT Media Lab
Machine Listening Group. The authors permit research/commercial use with citation;
see the [original KEMAR dataset and terms](https://sound.media.mit.edu/resources/KEMAR.html)
and the installed `/usr/share/doc/libmysofa1/copyright`. libmysofa is BSD-3-Clause;
the dataset has its own terms. We rely on the system-installed data and libraries
rather than redistributing them. The [PipeWire filter tutorial](https://docs.pipewire.org/page_tutorial7.html)
and [libmysofa API](https://github.com/hoene/libmysofa) informed the integration.

## Evidence limits

Real GTK/native-graph and isolated software-monitor tests establish topology,
Bypass channel preservation, independent input tone retention, finite unclipped
output at a documented test level (three 2400-PCM-peak tones in each input channel),
time-varying spectral cues over more than a full orbit, and fault/Stop silence.
They cannot establish convincing front/back, height or distance perception for a
listener, physical latency, room impression, or absence of audible glitches under
all loads. Generic non-individualized HRTFs do not guarantee perception. User
headphone listening and calibrated physical measurements remain pending.

### Initial software verification (2026-12-11)

The integrated checks use the real GTK controls and native graph, with captured
signals confined to disposable null outputs. The 13-second orbit capture retains
both independent stereo source signatures (including an opposite-polarity shared
tone that would cancel under a mono collapse), varies spectral ratios, and peaked
at 6542 PCM units in the full-suite run for three 2400-peak tones per input channel. These are signal
checks, not headphone perception acceptance. The repeated lifecycle signal fixture
uses a 180-second source: its three Stop/Start/switch cycles and removal/recovery
needed 46.6 seconds in one run, exceeding its previous 40-second source.

A separate private PipeWire daemon probe on an Intel Core i5-11300H used known
mono-left and differing-stereo tones, a 256-frame quantum, and four seconds of
measurement after a half-second warmup. At 44.1 kHz, the native process used
28.7–29.7% of one logical CPU; at 48 kHz, 33.9–34.1%. Five `pw-top` samples per
trial reported native ERR=0 and BUSY 1.6–1.9 ms; captured output was finite and
nonzero. This is short software-render evidence, not worst-case callback timing,
long-duration stability, physical latency, or listening acceptance.

The experimental 96 kHz version was killed with SIGKILL during warmup in both
signal trials, before a valid CPU baseline. Its cause was not established. This
release therefore accepts only 44.1/48 kHz and fails silent for 96 kHz and other
rates. The successful steady-state measurements precede that restriction and the
additional defensive clock/count guards; they do not imply 96 kHz support.

The final restricted binary was also exercised at 96 kHz with mono-left and
stereo known signals in the private daemon. Both runs exited with code 1 and an
explicit supported-rate error; captures of 455424 and 457984 stereo frames were
finite and exactly zero. This verifies the unsupported-rate silence guard.

The full repository suite passed 22 tests in 151.5 seconds. Source, Stop and
unselected-output recordings remained isolated from physical playback; the
repeated lifecycle run measured full-volume RMS 2120.9 and quarter-volume RMS
33.1, with stopped/unselected RMS below one PCM unit. Desktop default metadata
was checked, allowing Ubuntu policy fallback only when its configured choice was
the removed virtual speaker.

After restricting the final binary to 44.1/48 kHz, all three GTK/native effect
tests passed again in 36.7 seconds, including the full orbit, startup/Stop, and
processor-crash silence/recovery checks.

## Live orbit controls (#9)

The control window offers orbit period **3–30 seconds per revolution** (0.5 s
steps, initial **12 s**), intensity **0–100%** (initial **60%**), and clockwise /
counterclockwise direction (initial **clockwise**). Direction is viewed from above:
clockwise moves from the front toward the listener's right; SOFA +y is left, so
clockwise decreases azimuth. Direction reversal preserves current phase. Controls
can be prepared while stopped or in Bypass; Start sends their current settings
before installing forwarding links. Bypass retains its unprocessed stereo copy.
Session settings are not persisted.

Intensity scales both height and artistic distance cues together: zero means a
horizontal orbit and no distance gain/air variation; maximum reaches ±35° elevation
with two height cycles per orbit and distance gain .60–1. Default 60% reaches ±21°
and distance gain .76–1, before fixed .32 effect headroom. Sources remain independent
at ±20° around the same orbit center. This remains a fixed-radius measured HRTF
with artistic distance cues, not measured near-field reproduction.

Startup precomputes five intensity planes (0/25/50/75/100%) over 240 azimuth points
at each supported 44.1/48 kHz rate. The callback interpolates adjacent azimuth and
intensity kernels every 32 samples. Control publication uses lock-free integer
atomics, asserted at compile time; 50 ms exponential smoothing adjusts intensity
and angular velocity without resetting phase. No HRTF loading, allocation, locks
or I/O occurs in the callback. Unsupported rates and live rate changes still fail
silent. Mode transitions and recovery checks are described below.

`tests/test_orbit_controls.py` operates real GTK controls and captures only owned
native null-output monitors. Its source has independent 440/3000 Hz left and
997/6000 Hz right tones plus opposite-phase 1200 Hz (each channel peak ≤.22 full
scale). It checks minimum/default/maximum period and intensity, reversal through
spectral trajectories, source preservation, finite/headroom, Bypass, Stop and
silence. Run serialized with `flock /tmp/16d-audio-test.lock /usr/bin/python3 -W
ignore -m unittest discover -s tests -p test_orbit_controls.py -v`. Captured signal
behavior does not establish subjective front/back, height or distance perception;
headphone/earbud listening approval and physical latency remain pending.
## Adjustable Room amount (ticket #10)

The Room amount slider ranges from **0.00 to 1.00**, in .01 keyboard increments,
starting at **0.20** on each launch. Zero disables the reflections; the maximum
remains deliberately restrained. Changes travel from the real GTK window through
native control IPC and are smoothed with a 20ms time constant. Settings made while
stopped are applied before forwarding starts. The amount affects 16D only; Bypass
continues copying each corresponding input sample without attenuation or room tails.

After stereo HRTF rendering, four damped early reflections at 23, 37, 53 and 71ms
use separate stereo histories and alternating same-ear/cross-ear paths. Their
positive weights sum to .145 at maximum Room (.029 at the default). A one-pole
low-pass damps reflection transients. The direct HRTF response stays unchanged,
with the existing .32 spatial headroom. There is no recursive feedback or sustained
reverberation network. A single impulse's last reflected arrival occurs 71ms after
the corresponding HRTF response; the damping filter then decays exponentially,
with tiny states explicitly zeroed. At the tested rates/level, captured output is
exactly silent by 125ms after onset. This is an intentionally small room impression,
not an accurate model of a measured room. The restrained weights and damping aim
to preserve dialogue, but perceived voice clarity and room impression still need
the listener's headphone approval.

All delay storage lives in the startup-allocated renderer. The native callback
uses bounded arithmetic on that storage, with no allocation, locks, I/O or SOFA
lookups. Stop terminates the renderer after revoking its links; quit removes its
owned graph resources. The room path introduces no direct transport delay and
retains the dry spatial response alongside its delayed copies; that statement is
algorithmic accounting, not a measured physical latency claim.

The real-window `tests/test_room.py` exercises Room 0/default/max against isolated
software outputs, using independent left +12000 PCM impulses and right -8000 PCM
impulses 250ms apart. It checks strict Bypass channel preservation/no delayed copies,
adjustable late energy, finite unclipped output below 16000 PCM, finite decay,
stereo differences, unselected-output silence and Stop silence. Its fixture checks
quit cleanup and preserves desktop defaults. Existing effect tests additionally
cover processor-crash silence and independent multi-tone stereo content. Run audio
graph suites serialized with `flock /tmp/16d-audio-test.lock`; for example:

```sh
flock /tmp/16d-audio-test.lock /usr/bin/python3 -m unittest discover -s tests -p test_room.py -v
```

Set `SIXTEEND_EVIDENCE_DIR` to retain the three captured Room waveforms. The first
red test failed because the real GTK Room control did not exist. The first green
run measured mean delayed-window energy 0 / 542.25 / 25822.2 PCM-squared samples
for Room 0 / .2 / 1 respectively. Orbit position differs between captures, so this
checks adjustable reflections rather than a calibrated wet/dry ratio. These are
live software-monitor signal checks, not physical latency or subjective listening
acceptance. Original signal artifacts and red/green logs are in
`/tmp/16d-implementation-20261211` for the implementation session.

Orbit verification on 2026-12-11: both orbit tests passed in 149.6 s on live 48 kHz
software monitors. Measured spectral-trajectory repeat error was below 1.8e-12
(normalized squared error) at the requested 3/12/30-second periods, while the
half-orbit mismatch was .77–.90. Reversing the captured trajectory matched direction
reversal with error .0046 versus .0902 for retaining the same direction. Minimum,
60%, and maximum intensity trajectories differed and retained both source tone
signatures; the maximum captured sample was 6024/32768 at the documented source
level. After merging Room, its complete signal test passed in 21.4 s, and orbit
GTK/graph, complete-route/Stop, and crash/restart checks passed in 15.4 s. These
are automated software-monitor results; listening approval remains pending.

## Transitions and explicit recovery (#11)

Effect changes ramp the dry/wet coefficient linearly over 50 ms, including reversal
partway through a transition. Orbit velocity/intensity retain their 50 ms parameter
smoothing and phase continuity; Room retains its 20 ms smoothing. No data loading,
allocation, locks or I/O was added to the native callback. The startup mode can be
prepared while stopped. Stop, failure and output switching revoke the old route
before another processor/path can be created, so those actions prioritize silence
and exclusivity; they do not promise an uninterrupted output-device crossfade.

Route health checks require both channels on both edges, the original processor
serial, a live processor and link lease, the owning client's process identity, and
the original four link serials. Identical endpoint links created by another client
are not accepted as owned forwarding. Output identity/profile/availability guards
remain in force. Selecting another output before a periodic health poll observes
a processor fault also requires explicit Start; selecting an output cannot silently
restart a failed path. Processing failure preserves the virtual speaker, invalidates
selection and latches a visible error. Time, effect/parameter edits, reconnecting a
node, or activating disabled Start cannot recover it. Recovery requires explicit
available output selection and Start. No automatic effect or output fallback exists.

`tests/test_transitions.py` operates GTK controls and captures isolated null-output
monitors. A 48 kHz constant asymmetric stereo source (+6000 left / -3500 right PCM)
exposes abrupt switching independently of tone zero-crossings. A five-second capture
includes three mode switches plus period/intensity/Room/direction changes. Ignoring
the first 250 ms of recording startup, the initial abrupt implementation produced a
6012 PCM adjacent-sample step; the 50 ms ramp produced a maximum step of 3 PCM in
the first green run, below the 30 PCM regression limit. The capture varies by more
than 1000 PCM, stays below 10000 PCM, and the unselected output remains exactly
silent at the tested capture resolution. This bounds discontinuities for this input
and these changes; it does not certify inaudible transitions for arbitrary music,
loads or hardware. A ramp may briefly attenuate correlated/opposite-polarity dry and
spatial responses. Headphone transition-quality approval remains pending.

Additional native-graph checks remove each of the four channel links independently,
replace an owned link with an externally owned identical route, inject a missing
HRTF startup failure, close the real native child's control pipe to cause EOF, and
kill the processor immediately before output selection. Fault errors must remain
visible across subsequent health polls and require explicit recovery. The existing
live software signal lifecycle is also repeated in 16D with Room, including three
Stop/Start/output-switch cycles, volume/mute, null-output removal/reconnection,
stopped/unselected silence and default metadata preservation. Normal fixture close
removes the virtual speaker and its owned processor/links. Synthetic sources are
terminated before app close and use explicit owned targets with fallback/reconnect
disabled. Existing application streams and desktop defaults are preserved.

Run suites serialized with `flock /tmp/16d-audio-test.lock`. Implementation-session
red/green logs and transition waveform are under
`/tmp/16d-implementation-20261211`; these temporary artifacts are not packaged.
Physical unplug/profile behavior, both Ubuntu/application volume UIs, representative
headphone music/voice listening, physical delay, and sustained load/glitch acceptance
remain separate pending checks. Null-output removal and server Props are automated
boundary evidence, not physical-device or UI acceptance. Unsupported rates and live
rate changes still fail silent; final rate/timing evidence is reported separately.

The final 50 ms ramp binary was additionally checked in a private PipeWire daemon
with no physical-device module. Live 44.1→48 kHz and 48→44.1 kHz changes were
confirmed by observed driver rates in `pw-top`; both made the native processor exit
1 with its explicit rate-change guard and left the final second of the continued
F32 stereo monitor capture finite and exactly zero. Pre-change output was nonzero.
These software trials do not establish a sample-exact time from the metadata
request to silence. GTK latching/explicit recovery is covered separately by the
integrated process-fault checks. Session evidence and reproduction scripts are in
`/tmp/16d-implementation-20261211/final-runtime/summary.md` and
`rate-change-results.json`; the desktop graph/rate/defaults were not changed.

Final regression record for this slice: the complete repository run executed 31
tests in 392.0 s. Thirty passed; the four-channel-removal test completed its fault
assertions but its teardown failed the desktop-default preservation assertion.
During that test the configured default stayed on one Bluetooth node while the
active default changed to HDMI; a subsequent graph snapshot showed that original
Bluetooth node absent and another Bluetooth node present. A focused rerun again
completed the channel-fault assertions, but teardown saw the configured Bluetooth
default change between those two nodes. No app/test default-setting operation was
performed and no settings were restored or changed to hide these failures. Both
failed runs are retained (`transitions-regression.log`, `channel-rerun.log`, and
`post-regression-graph.json` in the session evidence directory). This is not an
all-green full-suite claim. The same four-channel test had passed in the initial
focused transition run under stable defaults. The later strengthened active-control
EOF/missing-HRTF check passed separately in 13.3 s (`live-eof.log`). The normal
quit/window checks passed in the full run; no owned test nodes remained afterward.
The 16D lifecycle captured full-volume RMS 436.7, quarter-volume RMS 7.1, and
stopped/unselected RMS below one PCM unit over its 36.8 s source-active exercise.
