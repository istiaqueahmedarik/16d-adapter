# 16d Virtual Speaker

A small Ubuntu desktop window that exposes **16d Virtual Speaker** as an audio output and forwards it to one selected physical output. Python controls the graph; audio stays in native PipeWire. This version supports stereo front-left/front-right output devices.

## Run

Requires a C compiler, PipeWire and libmysofa runtime/development libraries, the system MIT KEMAR SOFA dataset (`libmysofa1` on Ubuntu), an active desktop PipeWire/WirePlumber session, `pw-cli`, `pw-dump`, `pw-link`/`wpctl`/`pw-play`/`pw-record` (for verification), and the system Python bindings for GTK 4 (`python3-gi`, `gir1.2-gtk-4.0`). There are no pip dependencies or automatic startup changes.

Build once after changing the native source, then launch:

```sh
./native/build.sh
./run.sh
```

On Ubuntu without development headers, `./native/build.sh --local-deps` downloads and extracts the three small development packages under ignored `native/build/deps`, linking the installed runtime libraries without modifying system packages. Alternatively install `libpipewire-0.3-dev`, `libspa-0.2-dev`, and `libmysofa-dev`, then use the normal build. There are no runtime downloads. The native processor supports graph rates 44.1 and 48 kHz; another rate fails silent and requires restart. A missing binary or dataset also leaves forwarding stopped with an error.

1. In Ubuntu **Settings → Sound → Output**, manually select **16d Virtual Speaker**. Launching the tool does not change the default output.
2. In the tool, select your output device, choose **Bypass** or **16D**, and press **Start**. Every launch opens stopped with Bypass selected. 16D targets stereo headphones or earbuds; its orbit starts at 12 seconds and can be adjusted from 3–30 seconds, with intensity, direction and Room controls.
3. **Stop** silences forwarding and keeps the virtual speaker available. **Start** resumes the selected destination.
4. Closing the window quits and removes the virtual speaker. Ubuntu then controls application routing.

Use application and Ubuntu volume controls as usual. Selecting another available device during healthy playback revokes the old path before starting the new one. Live Bypass/16D changes use a 50 ms transition. Selecting while stopped stays silent until Start. A processing fault or removed selected output silences forwarding and requires explicit available output selection followed by Start, including after reconnecting. This tool does not fall back to the default output while running.

The native null sink is named `16d.virtual-speaker`. Its monitor ports feed a native stereo processor through manually owned links, and that processor feeds only the selected output. Bypass copies both float channels unchanged; 16D independently convolves the left and right scene sources with measured directional HRTFs. See [the native processing notes](docs/native-effects.md) for approach, provenance, supported rates, and evidence limits. Sink ownership is independent of link ownership: control errors revoke the links while leaving the sink available and selection cleared until explicit recovery. The application owns their lifetime; no persistent PipeWire configuration is installed. A second normal launch presents the existing window through the desktop session bus.

## Verification

```sh
flock /tmp/16d-audio-test.lock /usr/bin/python3 -m unittest discover -s tests -v
```

Tests use the real GTK window controls and observe the live PipeWire graph. Run with no other 16d instance open, in an active graphical desktop session with at least one stereo physical output. The basic window tests select and briefly link hardware without injecting sound, and skip that check when session policy has attached an existing external source. Leave other 16d instances closed. Signal tests check for contamination and preserve other applications. Signal tests inject a tone only into disposable native null outputs; their ports never feed physical hardware. Tests never change the default output and remove only owned audio objects. They check lifecycle, Stop preserving the sink identity, Start/restart and exclusive forwarding topology. Switching tests create disposable native null outputs for removal/recreation and lost-link checks; they do not disconnect headphones or alter hardware profiles. Active Route and Profile metadata are checked. ALSA nodes with multiple candidate output routes across profiles, or missing route identity, are excluded: polling cannot prevent a shared headphone/speaker PCM from changing physical destination between checks. Dedicated ALSA outputs and Bluetooth remain supported; unknown availability on an otherwise identified active route remains selectable. A disconnected destination or lost forwarding link clears selection and requires explicit reselection followed by Start. The signal test also checks recorded software-monitor signal/silence and native volume on the owned virtual sink through repeated Stop/Start, switching and removal/recovery. These observations establish graph and software-signal behavior, not physical audibility, sound quality, desktop volume UI operation, or latency. See the [integrated verification record](docs/integrated-verification.md) for measured scope and remaining checks.

**The ≤1 ms measured added-latency target is unverified.** The running path now includes a native processor in both modes; there is no claim of zero delay. Bypass and 16D require separate delay measurements. A configured buffer or graph latency is not a measurement of added audible delay. Paired direct-versus-virtual physical measurements with a common timing reference, repeated trials and uncertainty remain necessary. See [the specification](docs/spec.md).

For the physical acquisition protocol, offline paired-recording analyzer, and current evidence limits, see [latency measurement](docs/latency.md). The analyzer does not change audio routing or certify physical acceptance.
