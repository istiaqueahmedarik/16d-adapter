# Integrated verification — 2026-12-11

> Update (2026-12-12): see [Master volume and effect chain](effect-chain-design.md) for the current implementation and verification. The baseline evidence below predates the chain and Master volume.

**Functional software checks pass; physical acceptance and ≤1 ms remain unverified.**
This record covers GitHub issue #5 against the integrated implementation at
`130ef41`, plus the verification test in this commit. It does not close the issue's
physical playback or latency requirements.

## Reproduce and run

From the repository, in the active graphical desktop/audio session, with no other
16d instance open:

```sh
./run.sh
```

Choose **16d Virtual Speaker** manually in Ubuntu Sound settings, choose the
physical output in the tool, then press **Start**. Stop keeps the software output
available; selecting another output while running switches forwarding. After an
output disconnects, select a destination explicitly and press Start. Closing the
window removes the virtual speaker; Ubuntu determines subsequent application
routing. Existing application and Ubuntu volume controls remain the intended
controls; the tool adds no volume slider.

For the repeatable automated check, close the normal instance first:

```sh
PYTHONWARNINGS=ignore::DeprecationWarning /usr/bin/python3 -m unittest discover -s tests -v
```

Warnings suppression only hides installed PyGObject deprecation warnings. The
suite needs an existing ALSA/BlueZ Device object for disposable output discovery,
and at least one stereo physical output for the silent hardware-link check. A
missing explicit unavailable route is reported as a skipped route test.

## Environment and containment

Ubuntu 26.04.1 LTS, PipeWire 1.6.2, WirePlumber 0.5.13, real GTK4 desktop window.
Observed graph settings: 48000 Hz, quantum 1024, min/max 32/2048, forced
quantum/rate zero. No global quantum/rate, default output, Bluetooth connection,
hardware profile, or existing application route was changed. Fixtures compare
default-output metadata before/after, and cleanup removes the owned speaker,
forwarding stream, source/recorder clients and disposable outputs.

Basic lifecycle checks briefly link physical stereo ports without playing audio.
For signal checks, `pw-play` targets the owned virtual sink by object serial with
fallback/reconnect forbidden. The window selects only `16d Test A/B`, native
`support.null-audio-sink` outputs. A real Device association is fixture discovery
metadata; these null ports never feed the associated hardware. `pw-record`
records each null output's monitor by serial, also forbidding fallback. The source
is terminated before normal window-close cleanup to avoid post-quit routing.

## Evidence and scope

| Capability | Exercised evidence | Boundary still unverified |
| --- | --- | --- |
| Manual launch and output availability | Actual GTK window exposes native Audio/Sink; launch preserves default metadata | Manual selection in Ubuntu Settings with actual listening |
| Start/Stop and restart | Window buttons; same sink serial; forwarding links removed/restored; recorded selected-null signal/silence over three cycles | Physical audible silence and transition timing |
| Switching | Window selector moves both channels exclusively; selected monitor has signal and other null monitor is silent | No audible sound on every unselected physical output |
| Output loss/recovery and status | Selected null destroyed/recreated; selection cleared and disconnected status; no links/signal; explicit selection and Start recover | Actual unplug/Bluetooth/profile loss and fast hardware route changes |
| Existing volume path | Native server Props volume on owned sink changes recorded signal amplitude | Ubuntu volume UI and application volume UI, physical response |
| Normal close | Window close removes virtual speaker; default metadata unchanged | Subsequent system routing belongs to Ubuntu |
| Added latency | Generated paired-recording analyzer regressions only | No physical paired captures, baseline, added delay or calibrated uncertainty |
| Stability | Short live software-source lifecycle exercise on normal desktop | Representative sustained listening, audible glitches, continuous xrun audit |

The signal source is a generated 440 Hz mono tone at 48000 Hz, peak 3000 signed
16-bit PCM units, played by the real `pw-play` application and negotiated through
the stereo virtual route. Each monitor snapshot records 24000 stereo signed
16-bit frames at 48000 Hz. RMS is checked over its latter half to exclude startup;
these snapshots test presence/silence, not latency or continuous glitch freedom.
Full volume RMS and native quarter-volume RMS, source-active duration, suite
counts and elapsed time appear in the run result below. The graph fixtures also
exercise unavailable routes and loss of one forwarding channel. Synthetic latency
tests remain separate from these live monitor checks.

## Recorded result

The complete suite passed **13 tests in 35.023 seconds**, with no skips. The source
remained active for **19.3 seconds** through three Stop/Start/switch cycles and one
null-output removal/recreation/recovery. Selected-null full-volume RMS was
**1507.6 PCM units**; native quarter-volume RMS was **376.9**. Every tested stopped
or unselected snapshot was **below 1 PCM unit RMS**. These are software-monitor
measurements only. A final targeted rerun after adding an explicit pre-playback null-target check also
passed (one test, 21.142 seconds; source active 19.2 seconds, same RMS readings).
No continuous xrun recording or physical listening was done.
Generated WAVs are temporary fixture data, recreated by the test; they are not
physical measurement recordings.

## Remaining physical handoff

Use a quiet authorized listening session with the intended physical device and
application. Manually select the virtual speaker, verify switching, repeated
Stop/Start, both existing volume UIs, hardware disconnection/reconnection without
automatic resume, explicit recovery, and normal close. Observe every relevant
unselected physical output; native graph exclusivity alone cannot certify audible
silence. Do not count the null-output fixture as a physical-disconnection trial.

Then follow [the paired acquisition protocol](latency.md): same physical device,
profile, format, rate/quantum, volume and application settings; alternating repeated
direct/virtual trials; a simultaneous calibrated common-clock reference and actual
electrical/acoustic output. Bluetooth needs actual acoustic capture. Preserve raw
captures, calibration and uncertainty budget. No suitable calibrated apparatus was
demonstrated in this session, so there are no physical trial numbers to report.

Run representative music/application playback and load for an explicitly recorded
duration, report listener findings and xruns separately, and retain failures.
Physical listening duration in this work is **0 seconds**; audible glitches were
**not assessed**. The short synthetic-tone monitor run is neither representative
listening nor an endurance result. The ≤1 ms criterion must stay unverified until
adequate physical measurements and stability evidence support it. See
[device-switching limits](device-switching-verification.md) for polling/route caveats.


## 16D acceptance extension (#12)

The baseline record above predates effects. Current effect/control/transition and
failure evidence, including the later full-suite default-preservation failure,
is in [native-effects.md](native-effects.md). Separate effect-labeled latency
analysis and processed-onset caveats are in [latency.md](latency.md). The current
[evidence ledger and headphone approval walkthrough](listening-acceptance.md)
separate bounded native multitone playback from still-pending physical delay,
representative music/voice/application listening and actual listener approval.
Do not interpret this historic baseline or any generated report as closing #12.
