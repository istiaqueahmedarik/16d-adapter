# Output switching and disconnection verification

The window preserves one virtual speaker across Start, Stop, output switching,
and selected-output loss. While forwarding, choosing another available output
moves the owned stereo links immediately. While stopped, selection stays silent.

Output discovery uses physical ALSA/BlueZ Device associations, including Bluetooth
public sink nodes. Suspended state alone does not mean disconnected. Explicitly
unavailable routes and inactive/incompatible profile routes are excluded; unknown
route availability is allowed because some hardware cannot detect a plug.

Selection binds the PipeWire object serial, not a reusable numeric node ID or
persistent hardware name. Removal/recreation therefore cannot restore selection.
Losing either forwarding link also stops the remaining channel and clears the
selection. Start validates availability again and rolls back partial connections.
The forwarding stream has autoconnect disabled and no fallback: output-port loss
removes the native link without asking the session manager for another target.
The window checks connection/link status every 500 ms; status and remaining-channel
cleanup follow that check. This is not a measured physical silence deadline.

## Automated window/native graph evidence

Run `/usr/bin/python3 -m unittest discover -s tests -v` in the desktop session.
The six switching checks operate the actual GTK window controls and inspect the
live native graph:

- Forwarding selection moves both channels to the new selected output while
  preserving virtual-speaker identity.
- Removing and recreating the selected output clears selection, yields no outgoing
  links to any output, and cannot be bypassed by activating Start. Explicit
  selection stays silent until Start.
- Selecting while stopped stays silent, including after Stop.
- A null output associated with a hardware route reported `available=no` cannot
  be selected in the window.
- Deleting one output channel link clears the remaining link and selection even
  when the output node still exists; explicit selection and Start recover.
- A real `pw-play` tone routed only to disposable null outputs is measured through
  their software monitors during three Stop/Start/switch cycles, native virtual-sink
  volume adjustment, and selected-null removal/recovery. Recorded signal/silence
  establishes software behavior only; see [integrated results](integrated-verification.md).

Disposable `support.null-audio-sink` outputs have an existing audio Device ID only
so they pass through normal discovery. Their native null ports never feed that
hardware. Tests remove only those unique fixture nodes and the tool's own nodes
and links, and verify configured/default-output metadata remains unchanged. No
hardware was unplugged, no Bluetooth connection/profile changed, and no existing
application stream was redirected. This establishes native graph behavior for the
exercised cases, not physical listening or a full hardware-disconnection trial.

## Remaining physical checks

With authorized listening hardware and an audio source manually selected to the
virtual speaker, verify audible switching, Stop/Start, volume controls, unplug or
Bluetooth disconnect, reconnect without resume, explicit recovery, and no audio
on any unselected output. Profile/route loss in real hardware and rapid route-only
changes between status polls still need physical validation. No claim of audible
silence, glitch-free playback, physical latency, or the 1 ms target follows from
these graph tests. See the separate latency measurement documentation.
