# Virtual Speaker

Audio playback through a software output to a physical listening device.

## Language

**Virtual speaker**:
A software audio output that applications can select as their playback destination, with sound forwarded to an **output device**.
_Avoid_: Physical speaker, peripheral

**Output device**:
The physical speaker or headphones used to hear sound received through the **virtual speaker**.
_Avoid_: Peripheral

**Playback effect**:
An optional transformation applied to sound passing through the **virtual speaker** before it reaches the **output device**. Multiple playback effects can form an **effect chain**.

**Effect chain**:
An ordered list of **playback effects** applied from top to bottom. Each entry can be enabled or disabled independently.

**Master volume**:
The final loudness adjustment after the **effect chain**, allowing attenuation or boost before sound reaches the **output device**.

**Bypass**:
Playback without any enabled **playback effect**. **Master volume** still applies.

**16D effect**:
A **playback effect** intended to make the complete incoming stereo scene seem to move around, above, and below the listener, with gentle changes in perceived distance. Its immersive listening target is stereo headphones or earbuds.

**Reverb**:
A **playback effect** that adds lingering reflections to suggest an acoustic space.

**Reverb preset**:
A named starting point for **Reverb**, with adjustable Amount and Decay.

**Room reflections**:
The subtle, short reflections within the **16D effect**, independently adjustable from standalone **Reverb**.
