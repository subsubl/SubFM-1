# SubSpace

**A deep-space generative ambient machine for the M-VAVE FM-1.**

SubSpace is a 1:1 SubCore port of [AMB-1](https://github.com/charlesvestal/fm1-amb) by Charles Vestal, featuring a **restyled deep-space UI** and **subtle sonic updates** while preserving every piece, mode, parameter, loop length, and control mapping.

## What changed from AMB-1

- **Restyled UI (deep-space palette)**: Replaces the warm paper palette with a dark indigo-obsidian void (`RGB(8, 10, 26)`), electric cyan bells, magenta-rose pad nebula, amber bass core, teal-jade Euclidean pulse, ice-cyan freeze halo, and an orbital constellation view.
- **Slight sound updates**:
  - **Stereo orbital pad chorus**: subtle anti-phase L/R micro-detune per pad voice for wider headphone space.
  - **Warm tape echo saturation**: Q15 soft-clip curve on the Echoplex & long tape loop feedback paths for smooth analog bloom.
  - **Gentle shimmer tail**: faint fifth/octave air injected lightly into the reverb feedback on bell hits.
- **1:1 parity**: All 8 pieces (`Garden`, `Departures`, `Voices`, `Afternoon`, `Night Bus`, `Shoreline`, `Glass`, `Tides`), all 8 modes, all 28 parameters, 4 breathing pad voices, 4 unequal bell loops (`13, 17, 23, 29`), gliding bass, 3 Euclidean pulse lanes (`16, 12, 7`), slow ARC tide, Freeze, and full panel/page mapping.

## Controls

| Control | Function |
| --- | --- |
| **Keys** | Toggle pitch classes in/out of the active scale pool (root stays locked) |
| **PLAY** | Grow / rest (reverb & echo tails ring on) |
| **REC** | **FREEZE** — holds the chord and sustains the reverb tail |
| **ARP** | Advance to the next chord & open the Bells page |
| **HOME · ENV · ARP · LFO · SEQ · FX · GLO** | Pages: Garden, Pad, Bells, Bass, Pulse, Space, Setup |
| **KNOB 1–4** | Adjust the active page's four parameters |
| **SELECT** | Cycle pages |
| **ALGORITHM** | Cycle mode (loads scale pool) |
| **PRESETS** | Cycle piece (8 pieces) |
| **OCT− / OCT+** | Bell octave (−2 to +2) |
| **SAVE** | Save session; hold 1.5 s to reset current piece to its recipe |

## Build & identity

- **Identity family**: `FM-1_34x` (dev `FM-1_340`, releases `FM-1_341`–`FM-1_349`; see [`docs/IDENTITIES.md`](../../docs/IDENTITIES.md))
- **Store magic**: `SSPC` (`0x53535043`)
- **Build**: `python3 tools/build_app.py subspace --host-tests`
- **Channel**: `beta` (pending hardware bench verification)

## Licensing & credits

GPL-3.0-only (SubCore overlay). Ported from **AMB-1** (MPL-2.0, Charles Vestal), combined under MPL-2.0 §3.3 Secondary Licenses. See [`CREDITS.md`](CREDITS.md) and [`LICENSING.md`](../../LICENSING.md).
