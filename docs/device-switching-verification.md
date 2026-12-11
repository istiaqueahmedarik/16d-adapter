# Output switching and disconnection verification

The window preserves one virtual speaker across Start, Stop, output switching,
and selected-output loss. While forwarding, choosing another available output
moves the owned stereo links immediately. While stopped, selection stays silent.

Output discovery uses physical ALSA/BlueZ Device associations, including Bluetooth
public sink nodes. Suspended state alone does not mean disconnected. Both active
`Route` and `Profile` must identify a compatible available destination. Unknown
availability is allowed only on an otherwise identified route.

ALSA nodes advertising multiple output routes for the same profile-device index
**across all profiles** are excluded before selection. Missing physical route
identity is also excluded. Such a shared PCM may retain its node, serial and links
while policy changes headphones to speakers. Polling or post-change parameter
notifications cannot prevent initial samples reaching the new route. This version
does not install system-wide policy or pretend to lock hardware routes. The window
states that shared ALSA routes are unsupported. Dedicated outputs and Bluetooth
remain usable. A recorded-shape regression checks both active routes on the same
node/serial and rejects the shared sink before any forwarding begins.

Selection binds node/device serials, profile-device index, active profile and route
identity. Observed loss/change or link loss clears selection and requires explicit
reselection; Start revalidates the identity before and after native link creation.
The 500 ms status poll is not a physical silence deadline or proof of detecting
an away-and-back transition. Supported dedicated routes cannot silently choose a
second physical destination on the same PCM according to their advertised metadata.
Incomplete/incorrect hardware metadata and physical behavior still require validation.

The virtual speaker is an independently owned native null sink. Forwarding uses
its monitor ports with `monitor.channel-volumes=true`, and a separate `pw-cli`
client owns both non-lingering native links. Stopping that client deletes its links
without querying the graph or issuing a disconnect command. There is no automatic
link recreation, target selection or session-manager fallback. Stop and transient
control errors keep the **same sink** available; errors clear selection, stay
latched across successful status polls, and require explicit output selection and
Start. Only normal quit removes the sink. Failure of the audio server or sink owner
itself cannot preserve a destination; this is outside the tested transient-control
failure boundary.

Desktop sink volume/mute uses channelVolumes/mute (tested with `wpctl` on only the
owned sink). Scalar `Props.volume` is not applied to monitor gain by PipeWire's
adapter; the former scalar-only test was replaced with the actual desktop control
boundary. There is no new application volume control.

## Automated window/native graph evidence

Run `/usr/bin/python3 -m unittest discover -s tests -v` in the desktop session.
The switching checks operate the actual GTK window controls and inspect the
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
- Transient graph-query timeouts and failed disconnect commands leave the original sink present, forwarding absent, and recovery explicit.
- Same-node profile changes clear selection without automatic resume.
- A real `pw-play` tone routed only to disposable null outputs is measured through
  their software monitors during three Stop/Start/switch cycles, native virtual-sink
  volume/mute adjustment through `wpctl`, and selected-null removal/recovery. Recorded signal/silence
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

## Review regression record — 2026-12-11

On PipeWire 1.6.2, nine window/native switching checks passed with disposable null
outputs, including injected `pw-dump` timeouts and `pw-link -d` failures at the OS
command boundary. The same sink serial survived both failure scenarios, all
forwarding links disappeared, and explicit reselection/Start recovered. No actual
hardware profile, Bluetooth connection, existing stream target, global rate/quantum,
or default output was changed; fixtures assert default metadata equality.

The 19.0-second software-source run covered three Stop/Start/switch cycles,
removal/recovery and standard `wpctl` volume/mute commands on only the owned sink.
Full-scale-monitor RMS was 1507.6 PCM units; desktop volume 25% gave RMS 23.5
(the desktop uses cubic volume scaling). Stopped, muted and unselected monitors
were below 1 PCM unit. These are software monitor results, not physical playback,
endurance, calibrated added latency, or an audible no-leakage deadline.

Red/green reproductions: the shared-route discovery regression initially exposed
the old acceptance of a same-node headphone/speaker sink. The graph-timeout window
regression initially lost the sink, proving the old error path could permit desktop
fallback. Native trial checks additionally caught automatic link recreation by
`pw-link --monitor`; the final implementation uses a separate non-lingering
`pw-cli` link owner and passes selected-channel loss without recreation.
