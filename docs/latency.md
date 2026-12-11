# Measuring added latency

**Current physical acceptance: unverified.** No paired physical recordings or calibrated common timing reference have been acquired. Baseline delay, virtual-path delay, added physical delay and measurement uncertainty are unknown. Physical listening/playback duration for this investigation: **0 seconds**; audible glitch assessment: **not performed**. Supplemental analyzer tests use generated signals only.

## Repeatable acquisition through the actual window

Use the same output device, profile, application, signal, sample rate, quantum and volume in both paths. Preserve the running audio setup before testing. Arrange a quiet session with the listener; do not disconnect their headphones or change global PipeWire settings to collect a result. Record device identity/profile, software revision, application settings, format, graph rate/quantum, recorder/interface, geometry, load and timestamps in session notes.

1. Establish a common timing reference tied to the stimulus event **before** the playback path being measured. Record that reference on channel 1 and the actual output on channel 2 of one simultaneous common-clock recorder. An arbitrary application start timestamp is insufficient. A split taken only after the tested output removes the very delay being measured and is unsuitable.
2. For wired output, use a suitable electrical loopback/interface. For Bluetooth headphones, capture their actual acoustic output with a microphone and fixed geometry while recording the independent reference simultaneously. A wired result does not characterize Bluetooth. A sink-monitor recording omits downstream hardware/transport and cannot prove physical latency.
3. Calibrate channel skew, trigger alignment, sample-clock error and pulse-onset detection against known delays. Measure background noise and avoid clipping. Include residual calibration, onset bias/noise and acoustic geometry uncertainty in a conservative bound, expressed in milliseconds for the **paired difference**. Frame resolution alone is not the measurement uncertainty. If that bound cannot resolve a 1 ms difference, the target remains unverified.
4. Launch `./run.sh`. For a direct trial, manually select the physical output for the test application in Ubuntu. For a virtual trial, select the same output in the tool, press **Start**, and manually select **16d Virtual Speaker** for the application. Verify routing and actual received output before each trial. Use short repeatable pulses at a comfortable listening level; preserve the same stimulus/reference alignment in both routes.
5. Alternate paired direct/virtual recordings (reverse order on alternate pairs), with fresh recordings each time. Collect enough pairs to characterize variability; the analyzer's minimum of three is a reporting guard, not a statistical adequacy claim. Bluetooth buffering can vary between trials. Preserve failures/outliers and raw files; do not reuse one baseline as multiple independent trials.
6. In a separate representative playback run, record the source/load, duration, listener's audible glitch findings, and PipeWire error/xrun observations. Graph errors and listening findings are separate evidence. Exercise Start/Stop, volume and device lifecycle through the window as specified in `docs/spec.md`.

## Offline analyzer

No dependencies beyond Python's standard library; it neither plays audio nor changes routes/settings:

```sh
python3 tools/measure_latency.py /absolute/path/session.json > /absolute/path/report.json
python3 -m unittest discover -s tests -p test_latency.py -v
```

Each recording must be stereo, signed 16-bit PCM WAV, 8–384 kHz, at most 60 seconds, one isolated pulse per channel with quiet pre-roll. Relative WAV paths resolve beside the manifest. Channel 1 is reference; channel 2 is physical response. Both channels of each WAV must come from the **same** recorder clock, not separately recorded and stitched tracks. Direct and virtual rates must match.

Example manifest structure (replace placeholders and supply real recordings; this is **not collected evidence**):

```json
{
  "evidence_kind": "physical-common-clock",
  "output_device": "device identity and profile",
  "method": "reference origin, recorder/interface and calibration procedure",
  "conditions": "application, source, format, rate/quantum, volume, geometry, load, revision",
  "systematic_uncertainty_ms": 0.2,
  "uncertainty_basis": "replace with the measured conservative paired-difference error budget",
  "playback_duration_s": 600,
  "audible_glitches": "replace with actual listening findings",
  "pairs": [
    {"direct": "direct-01.wav", "virtual": "virtual-01.wav"},
    {"direct": "direct-02.wav", "virtual": "virtual-02.wav"},
    {"direct": "direct-03.wav", "virtual": "virtual-03.wav"}
  ]
}
```

Other `evidence_kind` values are `synthetic`, `software-monitor` and `unspecified`. Manifest metadata is preserved in the report, not independently validated. The example's uncertainty and duration are illustrative, not measurements. Omit `systematic_uncertainty_ms` when unknown; never enter zero to represent missing calibration.

Detection uses the first three consecutive samples with absolute magnitude at least 20% of that channel's peak. This deliberately simple method requires clean isolated pulses with sufficient sustained amplitude. Noise, ringing and frequency response can change onset bias; inspect the raw signals and characterize this bias during calibration. It is not a general speech/music latency estimator. Silence, full-scale peaks, missing pre-roll, negative delay and unsupported/truncated WAVs are rejected; arbitrary noisy pulses can still be misidentified.

The JSON report contains each onset frame, sample rate, file SHA-256, direct/virtual delay and paired added delay; summary fields include means, min/max and sample standard deviation. `observed_upper_bound_ms` is the maximum observed paired difference plus supplied systematic uncertainty plus four sample intervals (conservative quantization allowance for the four onset positions). The lower bound uses the minimum minus the same margin. These are **observed bounds**, not confidence intervals or predictions of future trials. Supplied uncertainty must account for all errors beyond quantization.

With at least three pairs and supplied uncertainty, `observed_target_comparison` reports `within_observed_bound` when the upper bound is ≤1 ms, `exceeds_target` when any observed difference minus its margin exceeds 1 ms, otherwise `inconclusive`. Without repeats/calibration it is `unverified`. A negative paired difference is preserved; it may indicate variability, ordering effects or invalid calibration and warrants review.

`physical_target_status` deliberately remains `unverified` for every offline report, even with a physical manifest label and favorable numerical comparison. The CLI cannot verify acquisition fidelity, matched settings, genuine repeat trials, uncertainty adequacy, window operation or audible stability. Hardware acceptance requires reviewing those records alongside the numerical result. A CLI exit code of zero means successful analysis, never product acceptance.

## Investigation record — 2026-12-11

Read-only settings observation: installed PipeWire 1.6.2, graph metadata rate 48000 Hz, quantum 1024, min/max 32/2048, forced quantum/rate both zero. The configured quantum corresponds to 21.333 ms; this arithmetic is **not measured added delay**. No global settings or default output were changed for this investigation.

A short isolated `support.null-audio-sink` adapter probe, with no audio source and no physical links, exposed playback_FL/FR and monitor_FL/FR on one native node; it had no advertised `node.async` property. The probe disappeared after its owning client exited. This demonstrates construction feasibility only, not physical playback, lower latency, volume response or glitch-free operation. The installed `/usr/share/pipewire/minimal.conf` adapter template informed the probe. The reviewed implementation now uses this single-node monitor route with separately owned non-lingering links, avoiding the former separate loopback capture/playback pair. The window/native signal suite verifies lifecycle and standard `wpctl` channel volume/mute on disposable outputs. This change has no new physical latency measurement; the acceptance target remains unverified.

The [PipeWire latency documentation](https://docs.pipewire.org/page_latency.html) explains that async links add a quantum, with a special driver-output exception. This motivates avoiding unnecessary asynchronous routing, but graph accounting cannot replace the common-reference physical experiment.

Missing prerequisite: simultaneous calibrated reference-plus-actual-output recordings through the selected physical device, acquired under matched direct/virtual settings through the actual window, plus a representative listening run. No calibrated capture apparatus/access has been demonstrated; device enumeration alone does not establish one. Consequently there are no honest physical baseline/trial numbers or uncertainty to report, no basis for declaring ≤1 ms, and no evidence-driven global tuning justified by this investigation. Issue #3 acceptance remains incomplete.
