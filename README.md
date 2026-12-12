# 16d Virtual Speaker

A small Ubuntu desktop window that exposes **16d Virtual Speaker** as an audio output and forwards it to one selected physical output. Python controls the graph; audio stays in native PipeWire. This version supports stereo front-left/front-right output devices.

## Desktop app

After installation, open **16d Virtual Speaker** from Ubuntu's app menu or the desktop shortcut. No terminal is needed for normal use. The window opens stopped; select the output device and press Start. Saved effects, volume and your spatial profile carry over.

For installation or updates from a built checkout:

```sh
/usr/bin/python3 tools/install_desktop.py
```

The per-user installer copies the Python application and built native processor into `~/.local/share/16d/app`, registers an app-menu entry and icon, and creates a trusted desktop shortcut when the desktop folder is enabled. `--no-desktop` installs only the app-menu entry. XDG data/desktop locations are respected. No sudo, login startup, output-device selection or automatic playback is added. The installed app works independently of the checkout. Re-run the installer after updating/building; an existing installed copy is retained as `app-backup-*` before replacement. Preferences and HRTF files remain in their existing locations.

Desktop verification (2026-12-12): both installed entries pass `desktop-file-validate`; the desktop shortcut has `metadata::trusted=true`. GIO launches the registered entry and activates the existing single-instance window. An isolated command probe also launches successfully from an installation path containing spaces, and update installation retains the old app copy. Installed Python files and native binary match the tested checkout; saved profile B and its dataset are preserved. A fresh installed-copy live-audio test could not acquire its own window because a user-opened instance already owned the app ID; that session was preserved and disposable test outputs were removed. Earlier source-package playback/profile evidence remains applicable to the matching files; a fresh installed-copy physical listening run is not claimed.

## Run

Requires a C compiler, PipeWire and libmysofa runtime/development libraries, the system MIT KEMAR SOFA dataset (`libmysofa1` on Ubuntu), an active desktop PipeWire/WirePlumber session, `pw-cli`, `pw-dump`, `pw-link`/`wpctl`/`pw-play`/`pw-record` (for verification), and the system Python bindings for GTK 4 (`python3-gi`, `gir1.2-gtk-4.0`). There are no pip dependencies or automatic startup changes.

Build once after changing the native source, then launch:

```sh
./native/build.sh
./run.sh
```

On Ubuntu without development headers, `./native/build.sh --local-deps` downloads and extracts the three small development packages under ignored `native/build/deps`, linking the installed runtime libraries without modifying system packages. Alternatively install `libpipewire-0.3-dev`, `libspa-0.2-dev`, and `libmysofa-dev`, then use the normal build. There are no runtime downloads. The native processor supports graph rates 44.1 and 48 kHz; another rate fails silent and requires restart. A missing binary or dataset also leaves forwarding stopped with an error.

1. In Ubuntu **Settings → Sound → Output**, manually select **16d Virtual Speaker**. Launching the tool does not change the default output.
2. Select your output device. Choose **16D** or **Reverb** and click **Add effect** to build a chain of up to eight entries, including duplicates. Sound flows from top to bottom; each entry has Settings, enable/disable, Move up / Move down, and Remove. An empty or fully disabled chain has no playback effects.
3. Adjust **Master volume** after the chain (−60 to +18 dB), or use **Mute**. For quiet 16D playback, try around **+10 dB**, then adjust to taste. Peak protection is always active; boosting can reduce peaks. Reverb offers Small Room, Large Room, Cinema Hall, Large Mall, and Cathedral starting points, with Amount and Decay controls. In 16D Settings, **Movement / position check** offers **3D orbit** or a fixed **Front**, **Behind**, **Above**, **Below**, **Left**, or **Right** position. Orbit intensity controls height and distance; at 100% the path reaches near overhead (+80°) and below (−40°). Fixed checks ignore orbit controls and hold the same height at every intensity. Compare Front → Behind → Above using the same audio, one 16D entry, Room 0 and standalone Reverb disabled. Directional filters do not guarantee that each position will be perceived correctly by every listener.
4. Press **Start**. Every launch opens stopped, with your saved chain and volume restored. The first launch uses an empty chain and 0 dB. Output selection is always explicit.
5. **Stop** silences forwarding and keeps the virtual speaker available. **Start** resumes the selected destination.
6. Closing the window quits and removes the virtual speaker. Ubuntu then controls application routing.

Use application and Ubuntu volume controls as usual. Selecting another available device during healthy playback revokes the old path before starting the new one. Live chain edits use a 50 ms crossfade; volume changes are smoothed. Removing or disabling Reverb fades its tail. Settings are saved under `~/.config/16d/settings.json` (or `$XDG_CONFIG_HOME/16d/settings.json`). Selecting while stopped stays silent until Start. A processing fault or removed selected output silences forwarding and requires explicit available output selection followed by Start, including after reconnecting. This tool does not fall back to the default output while running.

The window identifies the selected spatial profile. Fresh installations use A (KEMAR); the listener-selected B (SONICOM P0002) uses a local file at `$XDG_DATA_HOME/16d/hrtf/sonicom-p0002.sofa` (normally `~/.local/share/16d/hrtf/sonicom-p0002.sofa`) and a saved `hrtf_profile` value of `sonicom-p0002`. B is installed separately for this listener, with its source notice beside it; it is not bundled or downloaded at startup. Reopen the application after changing profiles. A missing selected file fails visibly and leaves forwarding stopped. `SIXTEEND_HRTF` remains an explicit custom override, identified in the window. See [profile comparison and credits](docs/hrtf-profile-research.md).

The native null sink is named `16d.virtual-speaker`. Its monitor ports feed a native stereo processor through manually owned links, and that processor feeds only the selected output. An empty chain forwards both channels through Master volume and peak protection; at 0 dB it has nominal unity gain below the protection threshold, subject to floating-point smoothing precision. Each 16D instance independently convolves the left and right scene sources with measured directional HRTFs. Each Reverb instance adds its own diffuse stereo tail. See [the chain design](docs/effect-chain-design.md) for presets, persistence, and transition behavior. See [the native processing notes](docs/native-effects.md) for approach, provenance, supported rates, and evidence limits. Sink ownership is independent of link ownership: control errors revoke the links while leaving the sink available and selection cleared until explicit recovery. The application owns their lifetime; no persistent PipeWire configuration is installed. A second normal launch presents the existing window through the desktop session bus.

## Verification

```sh
flock /tmp/16d-audio-test.lock /usr/bin/python3 -m unittest discover -s tests -v
```

Tests use the real GTK window controls and observe the live PipeWire graph. Run with no other 16d instance open, in an active graphical desktop session with at least one stereo physical output. The basic window tests select and briefly link hardware without injecting sound, and skip that check when session policy has attached an existing external source. Leave other 16d instances closed. Signal tests check for contamination and preserve other applications. Signal tests inject a tone only into disposable native null outputs; their ports never feed physical hardware. Tests never change the default output and remove only owned audio objects. They check lifecycle, Stop preserving the sink identity, Start/restart and exclusive forwarding topology. Switching tests create disposable native null outputs for removal/recreation and lost-link checks; they do not disconnect headphones or alter hardware profiles. Active Route and Profile metadata are checked. ALSA nodes with multiple candidate output routes across profiles, or missing route identity, are excluded: polling cannot prevent a shared headphone/speaker PCM from changing physical destination between checks. Dedicated ALSA outputs and Bluetooth remain supported; unknown availability on an otherwise identified active route remains selectable. A disconnected destination or lost forwarding link clears selection and requires explicit reselection followed by Start. The signal test also checks recorded software-monitor signal/silence and native volume on the owned virtual sink through repeated Stop/Start, switching and removal/recovery. These observations establish graph and software-signal behavior, not physical audibility, sound quality, desktop volume UI operation, or latency. See the [integrated verification record](docs/integrated-verification.md) for measured scope and remaining checks.

**The ≤1 ms measured added-latency target is unverified.** The running path now includes a native processor in both modes; there is no claim of zero delay. The empty chain, 16D, and configured effect chains require separate delay measurements. A configured buffer or graph latency is not a measurement of added audible delay. Paired direct-versus-virtual physical measurements with a common timing reference, repeated trials and uncertainty remain necessary. See [the specification](docs/spec.md).

For the physical acquisition protocol, offline paired-recording analyzer, and current evidence limits, see [latency measurement](docs/latency.md). The analyzer does not change audio routing or certify physical acceptance.
