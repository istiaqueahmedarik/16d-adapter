# Virtual speaker design

> Update (2026-12-12): see [Master volume and effect chain](effect-chain-design.md) for the current implementation and verification. The baseline evidence below predates the chain and Master volume.

The scope below describes the implemented Bypass baseline. The [playback effects specification](effects-design.md) defines the agreed next version with selectable 16D processing, superseding the no-effects restriction for that mode. The listener has confirmed the design; effects implementation and acceptance are not yet complete.

## Confirmed scope

- First platform: Ubuntu.
- Audio path: application playback → virtual speaker → physical output device.
- First version passes audio through without effects.
- The user selects the virtual speaker manually in Ubuntu sound settings.
- The physical destination is selected independently and can be changed.
- If the selected output disconnects, remain silent until the user selects an output; do not automatically fall back to another physical device.
- Provide a small window with Start/Stop, an output-device selector, and connection status.
- Start only when launched by the user; no automatic startup in the first version.
- Keep existing application and Ubuntu volume controls; no additional volume slider initially.
- Stop silences forwarding while leaving the virtual speaker available.
- Closing the window quits the tool and removes the virtual speaker. Ubuntu controls subsequent application routing; the running-tool silence guarantee does not extend to quitting.
- Extremely low added latency is a primary requirement, superseding the proposed ordinary-playback latency scope.
- Latency means added delay relative to direct playback through the same physical device, not the physical device's existing delay.
- Acceptance target: no more than 1 ms of measured added latency with stable playback. Feasibility remains unverified; this is not a zero-latency guarantee.
- Audio remains in native PipeWire routing. The window controls routing and does not buffer audio in an application playback pipeline.

## Status

The native PipeWire routing and GTK window are implemented. Automated window, native-graph and isolated software-signal checks are recorded in [integrated verification](integrated-verification.md). Physical listening, hardware disconnect/reconnect and calibrated paired latency acceptance remain incomplete; the ≤1 ms target remains unverified.

## Validation requirements

- Verify selection and forwarding with real application playback.
- Verify output switching, Stop, window close, and disconnection silence.
- Compare direct and virtual-speaker paths under matching output-device and audio settings. Report the measurement method, uncertainty, and conditions.
- Configured latency and graph/buffer accounting alone do not establish measured audible added delay. If adequate measurement is unavailable, report the 1 ms target as unverified.
- Check for audible glitches under representative playback load; report the tested duration and conditions.

## Environment observed during design

- Ubuntu 26.04.1 LTS; PipeWire 1.6.2 with WirePlumber 0.5.13 and pipewire-pulse.
- Native PipeWire command-line tools are available.
- Galaxy Buds FE was the selected Bluetooth output during inspection; output availability may change.
