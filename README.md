# 16d Virtual Speaker

A small Ubuntu desktop window that exposes **16d Virtual Speaker** as an audio output and forwards it to one selected physical output. Python controls the graph; audio stays in native PipeWire. This version supports stereo front-left/front-right output devices.

## Run

Requires an active desktop PipeWire/WirePlumber session, `pw-cli`, `pw-dump`, `pw-link`/`wpctl`/`pw-play`/`pw-record` (for verification), and the system Python bindings for GTK 4 (`python3-gi`, `gir1.2-gtk-4.0`). There are no pip dependencies or automatic startup changes.

```sh
./run.sh
```

1. In Ubuntu **Settings → Sound → Output**, manually select **16d Virtual Speaker**. Launching the tool does not change the default output.
2. In the tool, select your output device and press **Start**.
3. **Stop** silences forwarding and keeps the virtual speaker available. **Start** resumes the selected destination.
4. Closing the window quits and removes the virtual speaker. Ubuntu then controls application routing.

Use application and Ubuntu volume controls as usual. Selecting another available device while forwarding switches playback immediately. Selecting while stopped stays silent until Start. A removed selected output requires explicit selection again, including after reconnecting. This tool does not fall back to the default output while running.

The native null sink is named `16d.virtual-speaker`. Its monitor ports forward through manually owned links. Sink ownership is independent of link ownership: control errors revoke the links while leaving the sink available and selection cleared until explicit recovery. The application owns their lifetime; no persistent PipeWire configuration is installed. A second normal launch presents the existing window through the desktop session bus.

## Verification

```sh
/usr/bin/python3 -m unittest discover -s tests -v
```

Tests use the real GTK window controls and observe the live PipeWire graph. Run with no other 16d instance open, in an active graphical desktop session with at least one stereo physical output. The basic window tests select and briefly link hardware without injecting sound. Signal tests inject a tone only into disposable native null outputs; their ports never feed physical hardware. Tests never change the default output and remove only owned audio objects. They check lifecycle, Stop preserving the sink identity, Start/restart and exclusive forwarding topology. Switching tests create disposable native null outputs for removal/recreation and lost-link checks; they do not disconnect headphones or alter hardware profiles. Active Route and Profile metadata are checked. ALSA nodes with multiple candidate output routes across profiles, or missing route identity, are excluded: polling cannot prevent a shared headphone/speaker PCM from changing physical destination between checks. Dedicated ALSA outputs and Bluetooth remain supported; unknown availability on an otherwise identified active route remains selectable. A disconnected destination or lost forwarding link clears selection and requires explicit reselection followed by Start. The signal test also checks recorded software-monitor signal/silence and native volume on the owned virtual sink through repeated Stop/Start, switching and removal/recovery. These observations establish graph and software-signal behavior, not physical audibility, sound quality, desktop volume UI operation, or latency. See the [integrated verification record](docs/integrated-verification.md) for measured scope and remaining checks.

**The ≤1 ms measured added-latency target is unverified.** The direct native monitor route avoids the former loopback stream pair; there is no claim of zero delay. A configured buffer or graph latency is not a measurement of added audible delay. Paired direct-versus-virtual physical measurements with a common timing reference, repeated trials and uncertainty remain necessary. See [the specification](docs/spec.md).

For the physical acquisition protocol, offline paired-recording analyzer, and current evidence limits, see [latency measurement](docs/latency.md). The analyzer does not change audio routing or certify physical acceptance.
