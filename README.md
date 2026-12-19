# Flashback for NeoForge 21.11.48

Unofficial client port of Moulberry’s Flashback 0.39.10 for Minecraft 1.21.11. Experimental. The original [Flashback license](https://github.com/Moulberry/Flashback/blob/3b31c5f20f96a16ed8352ff079ad25c921f92bd5/LICENSE.md) prohibits redistribution. This repository contains the build tools and porting transformations. Keep generated binaries and downloaded sources private. CI checks the build without publishing the JAR.

## Build locally

Install a JDK 21 and Python 3.11 or newer. On macOS, install the Xcode command line tools for the bundled capture helper. On other build hosts, download the latest successful [mac-audio workflow artifact](https://github.com/Stoppedwumm/flashback-neoforge/actions/workflows/audio.yml) and extract its inner `mac-audio.zip` to `build/mac-audio.zip` before running the build. Run the following in a terminal.

```sh
git clone https://github.com/Stoppedwumm/flashback-neoforge.git
cd flashback-neoforge
python3 build.py
```

On Windows use `py -3 build.py`. The build downloads pinned source, the original release, game files and dependencies, verifies checksums, and compiles locally. Everything generated goes under `build/`. To use an existing copy of the original JAR, put it at `build/upload/Flashback-0.39.10-for-MC1.21.11.jar` before building.

Copy **only** `build/Flashback-0.39.10-NeoForge-21.11.48-r4.jar` into the client mods folder. Remove previous Flashback builds. Use a fresh profile for testing and back up your replays. Fabric API and Connector are unnecessary.

## r4 microphone and app audio on macOS

Use macOS 13 or later. The JAR includes an ad-hoc signed universal helper for Apple Silicon and Intel. You do not need Simple Voice Chat or a virtual sound device. Both inputs default to off.

1. Open Discord’s desktop app and choose the desired microphone in macOS Sound settings.
2. Open **Mods → Flashback → Config → Recording**. Enable **Record microphone (macOS)** and/or **Record app audio (macOS)**. Leave **App to record** set to `Discord` or enter another running app’s exact name or bundle ID. Targeting a browser can include other tabs.
3. Start a short test with `/flashback start`. Allow **Flashback Audio** access to the microphone and screen/system audio when requested. Only audio is written. If you grant permission after the first launch, finish the test and start a fresh recording. Check chat for each input’s recording confirmation or failure.
4. Use `/flashback pause`, `/flashback unpause`, and `/flashback finish`. Paused audio is discarded. The helper stays open until the recording ends. The options also apply to automatic recordings. Change capture settings before starting.
5. Play the replay or enable **Record Audio** in the video export settings. Adjust the mic and app playback volumes independently under Recording. Avoid enabling duplicate mic capture through Simple Voice Chat.

**Privacy.** Get everyone’s permission before recording. The mic uses the system input independently of Discord mute, noise suppression and push-to-talk. The selected app’s entire audio output can include notifications. Replay ZIPs contain both original tracks even when muted for playback. Check before sharing. The helper writes no video, does not upload audio, and does not switch to full desktop capture if the target is missing.

The replay stores 48 kHz 16-bit WAV blocks in `flashback_audio/`, numbered from zero in 10-second intervals. Mic is mono and app audio is stereo. Allow about 1 GB per hour before ZIP compression for both tracks. Slow or fast playback changes audio speed and pitch. Use the original replay for export. The upstream replay combiner does not merge these extra tracks.

## Optional integrations

Install the matching NeoForge mods separately. The versions below were used in the startup checks.

| Mod | Integration |
| --- | --- |
| [Simple Voice Chat 2.6.28](https://modrinth.com/mod/simple-voice-chat/version/kDFaTifY) | Voice recording, playback, camera audio, player muting and export. Enable voice recording in Flashback settings after getting consent from everyone being recorded. It defaults to off. |
| [Distant Horizons 3.4.1](https://modrinth.com/mod/distanthorizons/version/nJU5El3j) | Saves local LOD folder paths and uses read-only replay access. The replay does not contain the LOD database. |
| [Sodium 0.8.15](https://modrinth.com/mod/sodium/version/F0YAC5tk) | Hides block entities with the editor’s block visibility setting. |
| [Iris 1.10.8](https://modrinth.com/mod/iris/version/6zJsI0eO) | Drives shader timing from the export timeline. Install Sodium alongside Iris. |

The NeoForge Mods screen opens Flashback settings. Axiom and ReplayMod hooks are conditional and unverified. Bobby and Starlight are excluded. No matching NeoForge 1.21.11 builds were found for those four projects.

## Validation

The local test reached graphics initialization with NeoForge 21.11.48. A separate class-loading test checked 88 core mixin targets, settings screen construction, the voice chat plugin annotation, Distant Horizons registration and injected Sodium and Iris handlers. The test host lacks a graphical display. Gameplay and exports still need verification.

To check in game, record a short world session using `/flashback start` and `/flashback finish`. Open the replay, seek, toggle block visibility, and export a short clip. With optional mods installed, also check voice playback and muting, distant terrain and shader animation.

## Implementation

- `inputs.json` pins external inputs. Minecraft and NeoForge manifests supply checksums for their libraries.
- `Access.java` builds compiler access rules and the runtime access transformer.
- `lattice.py` maps the bundled settings library to Minecraft's named classes and members.
- `port.py` adapts loader callbacks, client and server commands, replay payloads, key bindings, config screens and optional plugins.
- `build.py` runs the build and validates the archive, mixin entries, voice plugin annotation and absence of Fabric references in Flashback classes.

### r3 camera regression checks

The replay viewer starts in spectator mode with zero velocity. If a teleport fails, the server retries on the next tick. The local spectator camera restores lost flight and suppresses gravity while detached from recorded entities. Run `python3 test_camera.py` after building to exercise the generated movement guard with simulated camera states.

For an in-game check, open a replay above ground and leave the controls untouched. Verify that altitude stays steady, Shift descends, Space ascends, and releasing them stops the camera after momentum decays. Spectate a falling player, detach, then return to a normal survival world and check gravity.
