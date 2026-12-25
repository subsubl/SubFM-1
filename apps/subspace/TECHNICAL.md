# SubSpace — Technical Notes

## 1. Parity vs `charlesvestal/fm1-amb`

| Surface | AMB-1 (`fm1-base`) | SubSpace (`SubCore`) | Parity |
| --- | --- | --- | --- |
| Parameters | 28 (`P_PAD`..`P_HATS`) | 28 (`P_PAD`..`P_HATS`) | 1:1 |
| Pieces | 8 (`Garden`..`Tides`) | 8 (`Garden`..`Tides`) | 1:1 exact recipe tables |
| Modes | 8 (`Ionian`..`Pent min`) | 8 (`Ionian`..`Pent min`) | 1:1 exact bitmasks |
| Pad voices | 4 breathing voices (Rhodes/Voices) | 4 breathing voices (Rhodes/Voices) | 1:1 + stereo orbital chorus |
| Bell tape loops | 4 (`13, 17, 23, 29`) | 4 (`13, 17, 23, 29`) | 1:1 |
| Pulse lanes | 3 Euclidean (`16, 12, 7`) | 3 Euclidean (`16, 12, 7`) | 1:1 |
| Pages & knobs | 7 pages × 4 knobs | 7 pages × 4 knobs | 1:1 |
| Persistence | `plat_store_*` (`ENO1`) | `settings_save`/`settings_load` (`SSPC`) | SubCore-native |
| Math | Float (`fastmath.h`, `-O2`) | Integer-only Q15/Q16/Q32 (`-Os`) | Ported for SubCore rules |

## 2. Slight sound updates

1. **Stereo orbital pad chorus**: Each pad voice drives independent left/right phase accumulators (`ph_l += inc + detune`, `ph_r += inc - detune`) for gentle headphone width.
2. **Warm tape saturation (`soft_tape`)**: Integer Q15 soft-clip (`x - x³/3`) applied on the Echoplex and long tape loop feedback paths.
3. **Shimmer air**: Light fifth-harmonic sine (`72 + root` × 1.5) excited by bell hits and decayed into the reverb input tank.

## 3. Restyled UI palette (RGB565)

| Token | AMB-1 (paper) | SubSpace (deep-space) |
| --- | --- | --- |
| `K_BG` | `RGB(246, 238, 181)` | `RGB(8, 10, 26)` |
| `K_PANEL` | `RGB(255, 251, 224)` | `RGB(18, 22, 48)` |
| `K_TEXT` | `RGB(29, 27, 2)` | `RGB(236, 238, 252)` |
| `K_BELL` | `RGB(84, 153, 149)` | `RGB(96, 230, 250)` |
| `K_PAD` | `RGB(112, 142, 62)` | `RGB(245, 118, 200)` |
| `K_BASS` | `RGB(138, 128, 52)` | `RGB(250, 184, 86)` |
| `K_PULSE` | `RGB(70, 66, 28)` | `RGB(94, 234, 198)` |
| `K_FROST` | `RGB(60, 132, 160)` | `RGB(130, 224, 255)` |

## 4. SubCore constraints

- Zero floating-point operations in `src/app.c`.
- Zero 64-bit integer divisions (`/` on `int64_t`/`uint64_t`).
- Builds under `-Os` overlay contract with `firmware/subcore`.
- Store magic `0x53535043` (`"SSPC"`), isolated from `twoop`/`subtest`/`gliser`.
- Identity family `FM-1_34x` (`FM-1_340` dev, `FM-1_341`..`FM-1_349` releases).
