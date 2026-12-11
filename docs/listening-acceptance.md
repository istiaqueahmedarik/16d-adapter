# Listening acceptance and measurement handoff (#12)

**Status: implementation and bounded software evidence available; physical delay,
representative headphone listening and actual listener approval pending.** Keep #12
and parent #7 open until the missing acceptance evidence is reviewed. No current
result establishes the Bypass ≤1 ms target. There is no agreed numerical 16D ceiling.

## Evidence ledger — 2026-12-11

| Claim | Available evidence | Remaining requirement |
| --- | --- | --- |
| Real-window lifecycle and controls | GTK → native graph + isolated monitor tests for startup, controls, transitions, output exclusivity, faults/restart, null-output loss/reconnect, Stop, server volume/mute and quit; see native-effects.md | Physical unplug/profile behavior, Ubuntu/application volume UIs and audible observations |
| Bypass added latency | Synthetic paired analyzer regression only; unchanged settled Bypass samples verified separately | Matched repeated direct/Bypass common-reference captures and uncertainty; ≤1 ms unverified |
| 16D added latency | Synthetic faint-leading-arrival/strong-reflection regression; labeled report with no target | Repeated matched direct/16D captures across ears/controls/phases; validate timing bias and uncertainty |
| Native short runtime/load | Four private ~6 s CPU trials at 44.1/48 kHz, 29.4–35.4% of one logical CPU; finite output, native pw-top ERR 0 | Representative sustained playback and audible assessment; callback timing under worst load unverified |
| Physical output/listening | No physical listening in this work (0 s); no audible glitch assessment | Actual headphone/earbud music, voice and application playback plus listener approval below |

The earlier full regression ran 31 tests: 30 passed and one test's teardown failed
because desktop defaults changed during the run, after its channel-fault assertions
passed. A focused repeat had the same external-default failure. Preserve those
failures; this is not an all-green suite claim. No desktop-global rerun is needed
for this analyzer/documentation change. Read [native-effects.md](native-effects.md)
for the detailed evidence, controls, source levels and rate-change fail-silence record.

Raw session artifacts are outside the repository at
`/tmp/16d-implementation-20261211`. They are temporary local artifacts, not packaged
or guaranteed to persist. `final-runtime/summary.md`, `results.json`, `provenance.json`,
`probe.py`, per-trial F32 captures/pw-top/graphs and `rate-change-results.json`
preserve the earlier native trials and actual live-rate changes. The trial called
`default` used period 12 s, intensity .6, Room .2 and **counterclockwise** direction;
it did not match GTK's clockwise startup default. Maximum used period 3 s,
intensity 1, Room 1 and clockwise. Original benchmark files remain under `benchmark/`.

## Acquisition record to complete

Follow [latency.md](latency.md). Prepare two manifests/reports, one per effect, with
fresh alternating direct/virtual pairs, common-clock reference provenance, raw-file
hashes, gain/noise and known-delay calibration, ear/source identification, control
values/orbit phases, actual rate/quantum, device/profile/transport, software revision,
load, timestamps and conservative paired-difference uncertainty. Save failed/outlier
trials and calibrations. Review original captures, not just JSON summaries.

A sink monitor lacks downstream electrical/acoustic transport. Independently started
recorders or stitched tracks do not provide a common clock or shared event reference.
Without validated apparatus/reference, leave the numbers unknown; do not substitute
configuration, CPU samples or a closed historic ticket. Acoustic Bluetooth capture
must include the actual headphone output. Wired captures do not qualify Bluetooth.

## Stereo headphone or earbud walkthrough

Use the intended stereo headphones/earbuds at a comfortable level. Record model,
connection/profile, host/revision, source application and material, controls, room,
actual duration and concurrent load. Do this in an authorized quiet session. Stop
if uncomfortable and record what happened; there is no prescribed endurance duration.

1. Launch the window. Verify stopped startup and Bypass selection. Select the
   intended output, manually select **16d Virtual Speaker** in Ubuntu, and Start.
   Compare Bypass with direct playback using identical source and volume. Exercise
   both Ubuntu and application volume/mute controls and record the response.
2. Use familiar stereo music, a clear spoken voice/dialogue passage, and ordinary
   application playback. Record titles/descriptions, application and duration for
   each. Select 16D with the default 12 s period, .6 intensity, clockwise and Room .2.
   Listen through multiple complete orbits. Record perceived front/back, above/below,
   gentle near/far change and room impression separately; left/right motion alone
   is insufficient. Note stereo detail, vocal clarity, excessive echo or coloration.
3. Compare periods 3/12/30 s, intensity 0/.6/1, both directions and Room 0/.2/1.
   Describe which spatial cues remain convincing and whether voice clarity suffers.
   Do not infer a person's perception from signal-analysis plots.
4. Switch Bypass ↔ 16D repeatedly during music and voice. Change controls while
   running, including mid-transition reversals. Record clicks, dropouts, sudden level
   changes or unwanted echo. Compare effect levels without assuming equal loudness.
5. Exercise Stop/Start, explicit output selection/switching, actual disconnect and
   reconnect, and explicit selection + Start recovery. Confirm no sound on every
   relevant unselected output and no automatic resume/fallback after loss. Fault
   injection may use disposable isolated outputs; never crash an unrelated client.
   Confirm visible error + explicit recovery for a processing failure. Close normally
   and confirm the virtual speaker disappears. Record actual subsequent Ubuntu route.
6. Record representative playback duration and load, listener-observed glitch times,
   and available PipeWire ERR/xrun snapshots before/during/after. Save full logs and
   capture gaps; counter zero alone does not certify inaudible playback. Separate
   native-graph findings, audible findings and physical-device behavior.

## Required listener approval record

Ask the actual listener to fill each row with **approved / needs changes / unable
to assess**, plus comments and source/control settings. Blank or synthetic answers
are pending; do not fill approval on the listener's behalf.

| Listening aspect | Listener verdict | Comments |
| --- | --- | --- |
| Front/back movement beyond left/right | Pending | |
| Above/below movement | Pending | |
| Gentle distance changes | Pending | |
| Subtle external room impression | Pending | |
| Voice clarity without strong echo | Pending | |
| Smooth mode/control transitions | Pending | |
| Stereo music/voice/application stability | Pending | |
| Overall intended circular headphone experience | Pending | |

Listener/date, device, total duration, observed glitches, xrun evidence, unresolved
issues, and explicit overall approval: **pending**. Implementation status, automated
verification, measured software delay, physical delay and listener acceptance are
separate decisions. A successful analyzer exit or software-only run does not close
these acceptance requirements.

## Additional bounded software playback exercise (#12)

A fresh private-daemon native playback exercise used the final binary SHA256
`1d58f5f5c0954b77488ef478c0e4fcc3c4c4d54e1330f4443cfb2c17a9e266f9`
(built from the #8–11 integrated renderer at `5f4ae15`). The fixture copied the
system PipeWire configuration to a private runtime, loaded no hardware module or
session manager, and manually linked `pw-play` → native 16D → null sink →
`pw-record` F32 stereo monitor. It terminated only its owned children. No desktop
default, rate, application route, VLC playback or physical device was changed.

Observed rate/quantum were 48000 Hz / 256 frames. Controls were period 3 s,
intensity 1, **clockwise** (`direction -1`), Room 1. The generated 40 s source used
independent channels: L = 2400 × (sin 440 Hz + sin 3000 Hz + sin 1200 Hz),
R = 2400 × (sin 997 Hz + sin 6000 Hz − sin 1200 Hz), rounded to signed PCM16.
This is a reproducible multitone workload played by a real application; it is
not representative music/voice listening. Actual physical listening remained 0 s.

After 0.5 s linked warmup, CPU sampling covered **29.013 s**, using 10.29 CPU seconds
(**35.47% of one logical CPU**) with the renderer alive throughout. The capture
contains **1,426,432 stereo frames / 29.717 s**, all samples finite; peak **.169201**
and RMS **.036739** full scale. Thirty running native `pw-top` snapshots reported
ERR 0, BUSY 1.8–2.0 ms and B/Q .34–.37. These sampled counters are available glitch
indicators, not a continuous xrun trace or an audible no-glitch finding. Incidental
host 1/5/15-minute load averages were 3.15/2.88/3.30 before and 2.41/2.74/3.24 after.
No endurance minimum or worst-case load guarantee is inferred.

Reproduction/artifacts: `/tmp/16d-implementation-20261211/measurement/playback.py`
uses the same private fixture as `final-runtime/probe.py`, extended to 31 `pw-top`
snapshots and a 40 s source, one 48 kHz maximum-controls trial. Run it with Python 3
after building `native/build/16d-processor` (update its absolute BINARY path for a
new checkout). The directory retains `results.json`, `48000-maximum.raw`,
`48000-maximum-top.txt`, graph and log. `synthetic_reports.py` independently recreates
three generated direct/virtual pairs per mode and writes `bypass-report.json` and
`16d-report.json`; these files are explicitly synthetic, not live latency results.
`manifest-sha256.json` records analyzer/script/input hashes. Repository test evidence
is `/tmp/16d-implementation-20261211/latency-red.log` (late reflection misidentified)
and `latency-green.log` (7 passing CLI checks). These paths are session-local; copy
and archive the complete directory before it expires if evidence must persist.
