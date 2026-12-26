# SubSpace

**A deep-space generative ambient machine for the M-VAVE FM-1.**

SubSpace is a 1:1 SubCore port of [AMB-1](https://github.com/charlesvestal/fm1-amb) by Charles Vestal, featuring a **7-page deep-space canvas GUI** with a **generative pseudo-3D retro UFO SpeedBoat voyage** on the main `Garden` screen and **subtle sonic updates** while preserving every piece, mode, parameter, loop length, and control mapping.

## Screens

| Garden (Voyage) | Pad | Bells | Bass |
| :---: | :---: | :---: | :---: |
| ![Garden](docs/screens/01-hero-garden.png) | ![Pad](docs/screens/02-pad.png) | ![Bells](docs/screens/03-bells.png) | ![Bass](docs/screens/04-bass.png) |

| Pulse | Space | Setup | Frozen |
| :---: | :---: | :---: | :---: |
| ![Pulse](docs/screens/05-pulse.png) | ![Space](docs/screens/06-space.png) | ![Setup](docs/screens/07-setup.png) | ![Frozen](docs/screens/08-frozen.png) |

## What changed from AMB-1

- **7-page, flicker-free canvas GUI (AMB-1 3-band structure)**:
  - **Header (`240×28`)**: dirty-hashed piece pill, root/mode, tempo, beat orb / play triangle / frozen diamond, unsaved amber dot, and action toasts.
  - **Main view (`240×136`)**:
    - **Garden**: piece-reactive deep-space twilight sky palettes, warp starfield, striped horizon sun with 12-note orbital scale/chord halo, left vertical layer meters, right chord + drift bar, perspective curved synthwave sea, scrolling depth grid, generative passing objects (`OBJ_PYLON` on bell hits, `OBJ_ARCH` on chord changes, `OBJ_WAVE` on kick hits), V-wake foam, and a rear-3/4 retro UFO SpeedBoat traveling away from the camera with tapered twin afterburners.
    - **Pad**: 4 breathing voice bars, 12-note scale/chord ring, Rhodes vs Voices dual-formant visualizer.
    - **Bells**: 4 concentric orbital tape-loop rings (`13 / 17 / 23 / 29`), octave card, and 32-step phrase recorder mini-grid.
    - **Bass**: amber sine + sub oscilloscope, `5TH` badge, note + glide bar.
    - **Pulse**: 3 side-by-side Euclidean drum rings (`16 / 12 / 7`) + `SWING` & `HATS` bar.
    - **Space**: metallic-rimmed spinning dual tape reels + live shimmer-reactive plate chamber.
    - **Setup**: 12-key scale-pool mini keyboard + identity & save/help badges.
  - **Knob strip (`240×76`)**: dirty-hashed page title, 7 page dots, 4 columns with hot highlight, 270° rotary arcs for continuous parameters, discrete switch pips for short selectors, and unified ice-cyan tint when frozen.
  - **Hold-for-help cards**: hold any non-`SAVE`/`EDIT`/`SEL` button for 0.8 s to see its card overlay.
- **Slight sound updates**:
  - **Stereo orbital pad chorus & FM motion**: subtle anti-phase L/R micro-detune and slow LFO FM index drift per pad voice for wider headphone space.
  - **Full 13-line Dattorro plate + 5.6 s dual-head tape loop + Echoplex slap (in `.pool`)**: faithful integer-only port of AMB-1's modulated figure-eight plate reverb, 11.025 kHz quarter-rate dual-head tempo-synced tape loop with wow & wandering head pans, and stereo Echoplex slap.
  - **Dedicated 8 KB `.pool` octave-up shimmer buffer**: dual-head 2× pitch-shifter fed from the Dattorro plate with ARC-modulated feedback and live shimmer chamber telemetry.
  - **Unity-gain cubic tape saturation (`soft_tape`)**: odd-symmetric Q15 cubic soft-limiter (zero divisions) on the Echoplex, long tape loop feedback, and master bus.
- **1:1 parity**: All 8 pieces (`Garden`, `Departures`, `Voices`, `Afternoon`, `Night Bus`, `Shoreline`, `Glass`, `Tides`), all 8 modes, all 28 parameters, 4 breathing pad voices (`Rhodes` / `Voices`), 4 unequal bell loops (`13, 17, 23, 29`), gliding bass, 3 Euclidean pulse lanes (`16, 12, 7`), slow ARC tide, Freeze, and full panel/page mapping.

## Controls

| Control | Function |
| --- | --- |
| **Keys (27)** | Play live scale-snapped bells (`F3–G5`); hold **SELECT + Key** to toggle pitch classes in/out of the active scale pool (root stays locked) |
| **PLAY** | Grow / rest (reverb & echo tails ring on) |
| **REC** | **FREEZE** — holds the chord, sustains the shimmer tail, and shifts the UI to ice-cyan |
| **EDIT** | Tap: advance to the next chord (`NEXT CHORD`); Hold 0.5 s: 32-step bell phrase recorder (**REC → LOOP → OFF**, with live overdubbing in `LOOP`); **SELECT + EDIT**: clear phrase |
| **HOME · ENV · ARP · LFO · SEQ · FX · GLO** | Pages: Garden, Pad, Bells, Bass, Pulse, Space, Setup |
| **KNOB 1–4** | Adjust the active page's four parameters |
| **SELECT** | Tap: cycle pages; Hold + Key: toggle scale pool note; Hold + **EDIT**: clear phrase |
| **ALGORITHM** | Cycle mode (loads scale pool) |
| **PRESETS** | Cycle piece (8 pieces) |
| **OCT− / OCT+** | Bell octave (−2 to +2) |
| **SAVE** | Save session (including per-piece 32-step bell phrase); hold 1.5 s to reset current piece to its recipe |
| **Other buttons (hold 0.8 s)** | Show button help card overlay |

## Build & identity

- **Identity family**: `FM-1_34x` (dev `FM-1_340`, releases `FM-1_341`–`FM-1_349`; see [`docs/IDENTITIES.md`](../../docs/IDENTITIES.md))
- **Store magic**: `SSPC` (`0x53535043`)
- **Host tests**: `python3 -m unittest -v apps/subspace/tests/test_subspace.py`
- **Build**: `python3 tools/build_app.py subspace --host-tests`
- **Channel**: `beta` (pending hardware bench verification)

## Licensing & credits

GPL-3.0-only (SubCore overlay). Ported from **AMB-1** (MPL-2.0, Charles Vestal), combined under MPL-2.0 §3.3 Secondary Licenses. See [`CREDITS.md`](CREDITS.md) and [`LICENSING.md`](../../LICENSING.md).
