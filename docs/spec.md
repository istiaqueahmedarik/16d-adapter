# Ubuntu virtual speaker with minimal added latency

> Update (2026-12-12): [Master volume and effect chain](effect-chain-design.md) supersedes the single-effect, no-volume-slider, and no-persistence scope below. This document retains the earlier design and evidence.

The original Bypass requirements below are extended by the [playback effects specification](effects-design.md). That specification supersedes the no-effects restriction for 16D and defines its separate latency and listening acceptance. The listener has confirmed shared understanding and authorized the next version; implementation and acceptance are not yet complete.

## Problem Statement

The user wants applications to play through a selectable virtual speaker that forwards unchanged audio to a chosen physical output device. The routing must add virtually no delay: the agreed acceptance target is at most 1 ms of measured added latency compared with direct playback through the same output device, while maintaining stable playback. Feasibility has not yet been demonstrated.

## Solution

Provide a small Ubuntu desktop tool with Start/Stop, an output-device selector, and connection status. The user launches the tool manually and selects its virtual speaker in Ubuntu sound settings. Native PipeWire routing forwards sound to the selected output device; the window controls routing without buffering audio itself.

If the output device disconnects, forwarding remains silent until the user explicitly selects an output device. Stop silences forwarding but keeps the virtual speaker available. Closing the window quits the tool and removes the virtual speaker, after which Ubuntu controls application routing.

## User Stories

1. As an Ubuntu user, I want to launch the tool manually, so that I choose when it runs.
2. As a listener, I want a virtual speaker listed among Ubuntu audio outputs while the tool runs, so that I can select it using familiar sound settings.
3. As a listener, I want to select the virtual speaker manually, so that I control when applications use it.
4. As a listener, I want application playback forwarded to a physical output device, so that I can hear audio through my selected hardware.
5. As a listener, I want to select the output device independently of the virtual speaker, so that I can choose my listening destination.
6. As a listener, I want to switch output devices from the tool, so that I can move playback between available destinations.
7. As a listener, I want audio passed through without effects, so that the tool does not intentionally alter the sound.
8. As a latency-sensitive listener, I want no more than 1 ms of measured added routing delay, so that the virtual speaker has negligible timing impact compared with direct playback.
9. As a listener, I want stable playback, so that achieving low delay does not introduce audible glitches.
10. As a listener, I want Start to enable forwarding to my selected available output device, so that playback begins when I choose.
11. As a listener, I want Stop to silence forwarding, so that I can stop listening without removing the virtual speaker.
12. As a listener, I want to start forwarding again after Stop, so that I do not need to reselect the virtual speaker in Ubuntu.
13. As a listener, I want existing application and Ubuntu volume controls to remain usable, so that I can adjust volume through familiar controls.
14. As a listener, I want connection status visible in the window, so that I can tell whether an output device is available.
15. As a headphone user, I want forwarding to become silent when my selected output disconnects, so that audio does not unexpectedly play through another device.
16. As a headphone user, I want an explicit output selection required after disconnection, so that I control where sound resumes.
17. As a listener, I want closing the window to quit the tool, so that no hidden instance continues running.
18. As an Ubuntu user, I want the virtual speaker removed on normal quit, so that an inactive software output does not remain listed.
19. As a user evaluating the tool, I want measured latency results distinguished from configuration estimates, so that I know whether the latency target has actually been met.
20. As a Bluetooth listener, I want added routing delay assessed separately from my output device's existing delay, so that the tool is evaluated against an equivalent direct-playback baseline.

## Implementation Decisions

- Target Ubuntu and the existing PipeWire audio system. Other operating systems are outside this version.
- Separate the control window from the native PipeWire audio path. No application-side audio capture-and-replay buffering pipeline.
- Provide one virtual speaker and one selected physical output device at a time.
- Expose Start/Stop, output selection, and connection status in a small desktop window. UI toolkit and implementation language remain implementation choices.
- Do not automatically change Ubuntu's selected audio output. The user selects the virtual speaker manually.
- Do not intentionally add effects or a separate volume control. Audio-server format negotiation is not a promise of bit-perfect transport.
- Bind forwarding to the selected physical output device. A disconnection must not cause automatic fallback to another output device.
- After disconnection, require explicit output selection before forwarding can resume, including when hardware reconnects.
- Stop disables forwarding while keeping the virtual speaker available. Start resumes forwarding only to a selected available destination.
- Closing the window performs normal cleanup and removes the virtual speaker. Ubuntu controls application routing afterward; the running-tool disconnection-silence guarantee does not extend beyond quitting.
- Launch manually; do not install automatic startup behavior.
- Treat at most 1 ms of measured added latency as an acceptance target, not a demonstrated capability or a literal zero-latency guarantee.

## Testing Decisions

- The user approved one end-to-end testing boundary: operate the tool through its window and observe the virtual speaker, routing lifecycle, and physical playback. Use this same boundary for paired direct-versus-virtual latency comparisons.
- Test externally visible behavior rather than private functions, process structure, or exact internal PipeWire commands.
- There is no existing implementation or test suite in this repository. No prior testing seam is available to reuse.
- Cover the whole tool: virtual speaker availability, manual selection, forwarding, output switching, Start/Stop, disconnection, explicit selection after reconnect, volume behavior, and normal quit cleanup.
- With real application audio routed to the virtual speaker, verify playback reaches the chosen output device and no unselected physical output receives forwarded audio.
- Verify Stop silences forwarding while the virtual speaker stays listed, and Start restores forwarding to the selected available destination.
- Disconnect the chosen device while forwarding. Verify silence, no fallback playback, accurate connection status, and no automatic resume merely because the device reconnects. Verify explicit output selection permits playback again.
- Verify closing the window exits the tool and removes its virtual speaker. Treat subsequent Ubuntu routing as outside the tool's running-state silence guarantee.
- Compare direct playback and virtual-speaker playback using the same output device and matched relevant audio settings. Measure the difference with an adequate common timing reference, repeated trials, and measurement precision sufficient to assess 1 ms.
- Report the measurement method, baseline, output device, conditions, trial results, uncertainty, and tested playback duration. Existing Bluetooth delay is part of both paths, not delay attributed solely to this tool.
- Configured latency, buffer sizes, or graph accounting alone cannot establish measured audible added latency. If sufficient measurement is unavailable, mark the target unverified; do not report it as passed.
- Exercise representative playback load and check for audible glitches. Report the duration and conditions; no numerical endurance duration has been agreed.

## Out of Scope

- Windows, macOS, and mobile support.
- Equalization, noise removal, voice effects, or other intentional audio processing.
- Microphone capture, virtual microphones, recording, and network audio transport.
- Multiple simultaneous physical destinations or multiple virtual speakers.
- A separate application volume slider.
- Automatic startup, background tray operation after closing, and automatic default-output changes.
- Reducing the physical output device's inherent latency, including Bluetooth transport delay.
- A literal zero-latency guarantee or a broad latency claim across untested hardware and settings.

## Further Notes

- This specification synthesizes the requirements interview; it does not authorize or claim completed implementation.
- The inspected environment used Ubuntu 26.04.1 LTS, PipeWire 1.6.2, WirePlumber 0.5.13, and a Bluetooth output. These are observations, not hard-coded hardware requirements.
- Issues and specs are tracked in the GitHub repository istiaqueahmedarik/16d-adapter. This specification uses the `ready-for-agent` triage label; project conventions are documented in the agent configuration.
