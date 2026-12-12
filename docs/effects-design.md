# Live playback effects with a circular 16D headphone effect

> Update (2026-12-12): [Master volume and effect chain](effect-chain-design.md) supersedes the single-effect, no-volume-slider, and no-persistence scope below. This document retains the earlier design and evidence.

Published as [GitHub issue #7](https://github.com/istiaqueahmedarik/16d-adapter/issues/7), labeled `ready-for-agent`.

## Problem Statement

The virtual speaker currently forwards application audio unchanged to one selected output device. The listener wants selectable live playback effects between application playback and that hardware. The first effect, named 16D, should make the incoming stereo scene seem to travel fully around the listener, including front/back, above/below, and gentle distance changes: the feeling of being inside a "circular cube." Left/right panning alone does not meet that goal.

The listener also needs unchanged playback through Bypass, clear controls, and the existing safe output lifecycle. The original no-effects scope must be extended without claiming that sound quality or latency has already been demonstrated.

## Solution

Offer Bypass and 16D in the existing Ubuntu desktop tool, with one active playback effect at a time. Process incoming application sound live through the virtual speaker and forward the result exclusively to the selected output device.

16D moves the complete stereo scene along a smooth three-dimensional orbit, preserving its stereo content and adding subtle room reflections. Its immersive listening target is stereo headphones or earbuds; ordinary speakers remain usable without being the immersive acceptance target. Provide orbit speed, intensity, direction, and Room amount controls.

Start every session stopped with Bypass selected. The listener explicitly chooses the effect and output device and presses Start. Transition effect changes smoothly during playback. If processing fails, silence forwarding, show an error, and require explicit restart.

## User Stories

1. As an Ubuntu listener, I want to launch the tool manually, so that I control when the virtual speaker is available.
2. As a listener, I want to select the virtual speaker in Ubuntu sound settings, so that my applications can use it as their playback destination.
3. As a listener, I want effects applied to incoming application audio live, so that I do not need to prepare or export audio files.
4. As a listener, I want an effect selector offering Bypass and 16D, so that I can choose unchanged or spatial playback.
5. As a listener, I want only one active playback effect, so that the selected processing is understandable.
6. As a listener, I want Bypass to forward sound without intentional processing, so that I can hear the original playback.
7. As a headphone listener, I want sound to move in front of and behind me, so that the effect feels circular rather than only left-to-right.
8. As a headphone listener, I want sound to move above and below me, so that the orbit has height.
9. As a headphone listener, I want gentle changes in perceived distance, so that movement has a sense of depth.
10. As a listener, I want the orbit to move smoothly, so that changes in position do not feel abrupt.
11. As a listener, I want my complete stereo scene to move together while retaining stereo content, so that the effect does not intentionally collapse the scene to mono.
12. As a listener, I want the effect to work on the incoming mix without instrument separation, so that ordinary application playback is sufficient.
13. As a headphone listener, I want subtle room reflections, so that sound can feel outside my head.
14. As a listener, I want voices to stay clear without strong echo, so that immersion does not obscure dialogue or vocals.
15. As a listener, I want adjustable orbit speed, so that I can choose how quickly the scene moves.
16. As a listener, I want an initial orbit period of 12 seconds, so that I can try the effect with a predictable starting setting.
17. As a listener, I want adjustable intensity controlling height and distance variation together, so that I can choose how pronounced the motion feels.
18. As a listener, I want moderate initial intensity, so that my first playback is not at the strongest setting.
19. As a listener, I want clockwise and counterclockwise direction choices, so that I can choose the orbit direction.
20. As a listener, I want an adjustable Room amount starting low, so that I can tune room reflections.
21. As a headphone or earbud user, I want immersion assessed on stereo headphones or earbuds, so that the listening goal matches my intended hardware.
22. As a speaker user, I want playback to remain available on ordinary speakers, so that the feature does not prevent using an existing output device.
23. As a listener, I want the app to open stopped with Bypass selected, so that playback and spatial processing begin only when I explicitly choose them.
24. As a listener, I want Start to enable playback only to my selected available output device, so that I control where I hear audio.
25. As a listener, I want effect changes to transition smoothly during playback, so that changing modes does not create abrupt audible discontinuities.
26. As a listener, I want Stop to silence forwarding while retaining the virtual speaker, so that I can resume without reselecting the virtual speaker in Ubuntu.
27. As a listener, I want to switch the selected output device, so that I can move playback between listening destinations.
28. As a listener, I want existing application and Ubuntu volume controls to remain usable, so that I can adjust playback through familiar controls.
29. As a listener, I want a processing failure to stop forwarding and display an error, so that I know the requested effect is unavailable.
30. As a listener, I want explicit restart after a processing failure, so that playback does not resume unexpectedly.
31. As a headphone user, I want output disconnection to silence forwarding without fallback, so that sound does not unexpectedly play through another output device.
32. As a listener, I want explicit output selection required after disconnection, so that reconnecting hardware alone does not resume playback.
33. As a listener, I want closing the window to quit and remove the virtual speaker, so that no hidden instance continues forwarding.
34. As a listener, I want stable playback with no audible glitches, so that the spatial effect is usable for normal listening.
35. As a listener, I want separate latency reporting for Bypass and 16D, so that the cost of spatial processing is visible.
36. As a listener, I want measured results distinguished from configuration estimates and software-only checks, so that I understand what has actually been verified.
37. As a listener, I want to approve the headphone listening result, so that completion reflects the circular experience I requested.

## Implementation Decisions

- Extend the current Ubuntu, PipeWire, and GTK application. Preserve the separation between the Python control window and the native audio path; do not introduce a Python audio capture-and-replay pipeline.
- Audio path: application playback → virtual speaker → selected playback effect → selected output device. Bypass has no intentional effect.
- Extend audio routing/lifecycle management to own the optional processor and its routes. Extend the control window with effect selection and the agreed controls. Route health must recognize the whole selected path, including a processor when 16D is active, rather than assuming direct links.
- Keep one virtual speaker, one selected output device, and one active effect. Structure effect selection so additional effects can be added later without implementing them now.
- Implement spatial processing capable of targeting front/back and elevation cues on stereo headphones, with distance variation and subtle room reflections. The exact native processor, spatial dataset, and integration mechanism are engineering choices; no particular SDK or dataset has been approved or claimed available.
- Move the complete incoming stereo scene while preserving its stereo content. Do not attempt vocal/instrument separation or deliberately reduce all input to a single mono source.
- Use a smooth three-dimensional orbit around a fixed listener position. Head tracking is excluded.
- Controls: orbit speed, intensity, clockwise/counterclockwise direction, and Room amount. Intensity controls elevation and distance variation together.
- Initial values: 12-second orbit, moderate intensity, and low Room amount. Exact slider bounds, numerical moderate/low values, and default direction are routine implementation choices to document with the delivered controls.
- Start each launch stopped with Bypass selected; do not persist preferences in this version.
- Transition effect changes smoothly during playback. Preserve output switching behavior and exclusive routing to the selected destination.
- Processing failure stops forwarding, exposes an error, and requires explicit restart. Do not silently fall back to Bypass or another output device.
- Preserve disconnection silence and explicit output selection before recovery, including after reconnection. Stop retains the virtual speaker; normal quit removes it and its owned processing resources. Ubuntu controls subsequent application routing after quit.
- Keep manual Ubuntu virtual-speaker selection, existing volume controls, and manual launch behavior.
- The original unchanged-audio requirement and unverified ≤1 ms measured added-latency target apply to Bypass. For 16D, prioritize convincing spatial movement and stable playback, report measured added latency separately, and establish the effect limit through measurement and listening. No numerical 16D ceiling has been agreed.
- This scope supersedes the earlier blanket exclusion of effects only for the requested 16D mode. It does not authorize broader unrelated processing or change the output safety guarantees.

## Testing Decisions

- The listener already approved automated routing/signal checks, measured latency reporting, and headphone listening approval during the requirements interview. Reuse that agreed boundary; no further seam interview is needed.
- Prefer the existing highest application boundary: operate the real GTK controls and observe the native PipeWire graph plus captured output signals. Extend this integrated seam rather than creating independent tests for private DSP functions, process layouts, or exact command strings.
- Existing prior art includes real-window lifecycle checks, disposable native output switching/disconnection tests, isolated software-monitor signal/silence checks, and paired-recording latency analysis with explicit evidence classification.
- Exercise the control window, audio routing and processor lifecycle, complete effect output, and latency-reporting behavior through those boundaries. Validate external behavior, not implementation details.
- Cover stopped/Bypass startup, explicit selection and Start, effect selection, all controls, smooth switching, Stop/Start, exclusive output switching, processing failure and explicit restart, disconnect/reconnect without automatic recovery, volume behavior, and normal quit cleanup.
- With isolated known signals routed through the real application path, verify Bypass does not intentionally transform the signal; 16D changes output according to motion and controls; stereo content is retained; output remains finite and avoids clipping for documented test levels. Include silence and differing left/right input content. Do not treat changing channel levels alone as proof of circular spatial perception.
- Inspect/capture transitions for unintended discontinuities and check that stopped, failed, and unselected destinations remain silent. Synthetic outputs must remain isolated from unintended physical playback and tests must preserve the desktop's default output.
- Measure added delay against matched direct playback separately for Bypass and 16D, with repeated trials, method, relevant output settings, and uncertainty. Spatial filtering/reflections can change the signal: validate the timing method for processed output rather than blindly interpreting the strongest reflection as transport delay.
- Keep synthetic analyzer tests, live software-monitor measurements, and physical electrical/acoustic measurements explicitly distinct. Buffer settings, graph accounting, and closed historical issues are not physical latency proof. Mark unavailable physical measurements as pending.
- Assess representative music, voices, and application playback on stereo headphones/earbuds. Require the listener's approval of front/back, height, gentle distance changes, room impression, voice clarity, and transition quality. Actual listening approval is a completion requirement; automated checks cannot substitute for it.
- Record the tested playback/load conditions and duration, audible findings, and available glitch/xrun evidence. No numerical endurance duration has been agreed.
- Report implementation, automated verification, latency evidence, and user listening acceptance separately. Do not call the feature fully accepted while required physical measurements or listening approval remain pending.

## Out of Scope

- Simultaneous effect chaining or additional implemented effects beyond Bypass and 16D.
- Vocal/instrument separation, independent movement of separated stems, or reconstruction of a source scene.
- Head tracking or individualized spatial-profile calibration.
- Preference persistence, automatic startup, or background tray operation after window close.
- An immersive ordinary-speaker acceptance target or a physical surround-speaker installation.
- Windows, macOS, mobile, microphone processing, recording/export features, or network audio.
- Multiple virtual speakers, multiple simultaneous physical destinations, or a separate volume slider.
- Reducing inherent output-device delay, including Bluetooth transport delay.
- A literal zero-latency guarantee, an unmeasured 16D latency ceiling, or claims of universal spatial perception on every listener/device.

## Further Notes

- The listener confirmed the complete requirements and shared understanding, then explicitly requested publication through the to-spec skill. This issue synthesizes those decisions; implementation and acceptance are not claimed complete.
- Related baseline work is recorded in #1 through #5. Their closed status does not establish physical listening or calibrated latency acceptance; the existing verification record explicitly leaves those pending.
- "16D" is this feature's name; acceptance is the agreed three-dimensional headphone listening experience.
- Engineering should document chosen control ranges, native processing approach, measured results, and remaining evidence boundaries with delivery.
