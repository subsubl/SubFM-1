# SubSpace — Technical Notes

## 1. Parity vs `charlesvestal/fm1-amb`

| Surface | AMB-1 (`fm1-base`) | SubSpace (`SubCore`) | Parity |
| --- | --- | --- | --- |
| Parameters | 28 (`P_PAD`..`P_HATS`) | 28 (`P_PAD`..`P_HATS`) | 1:1 |
| Pieces | 8 (`Garden`..`Tides`) | 8 (`Garden`..`Tides`) | 1:1 exact recipe tables |
| Modes | 8 (`Ionian`..`Pent min`) | 8 (`Ionian`..`Pent min`) | 1:1 exact bitmasks |
| Pad voices | 4 breathing voices (`Rhodes`/`Voices`) | 4 breathing voices (`Rhodes`/`Voices`) | 1:1 + stereo orbital chorus |
| Bell tape loops | 4 (`13, 17, 23, 29`) | 4 (`13, 17, 23, 29`) | 1:1 |
| Pulse lanes | 3 Euclidean (`16, 12, 7`) | 3 Euclidean (`16, 12, 7`) | 1:1 |
| Pages & knobs | 7 pages × 4 knobs | 7 pages × 4 knobs | 1:1 |
| Buttons | `EDIT` next chord, `ARP` Bells page, `REC` freeze, hold-for-help | Same (`0.8 s` help overlay, `1.5 s` `SAVE` reset) | 1:1 |
| Persistence | `plat_store_*` (`ENO1`) | `settings_save`/`settings_load` (`SSPC`) | SubCore-native |
| Math | Float (`fastmath.h`, `-O2`) | Integer-only Q15/Q16/Q32 (`-Os`) | Ported for SubCore rules |

## 2. Slight sound updates

1. **Stereo orbital pad chorus**: Each pad voice drives independent left/right phase accumulators (`ph_l += inc + detune`, `ph_r += inc - detune`) for gentle headphone width.
2. **Dattorro-style input diffusion + modulated tank**: Two cascaded input all-pass diffusers (`ap1_buf`, `ap2_buf`) feed an LFO-modulated plate tank (`rev_a..rev_d`).
3. **Warm tape saturation (`soft_tape`)**: Odd-symmetric integer Q15 soft-clip computed on magnitude (`ax = neg ? -x : x`) applied on the Echoplex and long tape loop feedback paths.
4. **Shimmer air**: Light fifth-harmonic sine (`72 + root` × 1.5) excited by bell hits and decayed into the reverb input tank.

## 3. Canvas GUI architecture (240×240, 3 atomic bands)

- **Canvas strip**: `#define CV_MAX (240u * 136u)` placed before `#include "platform.c"` so the full middle view renders into a single off-screen RGB565 buffer and blits atomically with `cv_blit()`.
- **Band 0 — Header (`240×28`)**: dirty-hashed (`ui_sig_hdr`) piece pill, root/mode, tempo, beat orb / play triangle / frozen diamond, unsaved amber dot, and timed action toasts.
- **Band 1 — Main (`240×136`, ~15 FPS / 65 ms)**:
  - `V_GARDEN`: pseudo-3D synthwave sea voyage with striped horizon sun, 12-note orbital halo, 24-star warp field, vertical layer meters, chord + drift bar, curved perspective rails, far-to-near sorted generative objects (`OBJ_PYLON` on bell hits, `OBJ_ARCH` on chord changes, `OBJ_WAVE` on kick hits), V-wake spray, and rear-3/4 retro UFO SpeedBoat with twin tapered afterburners.
  - `V_PAD`, `V_BELLS`, `V_BASS`, `V_PULSE`, `V_SPACE`, `V_SETUP`: dedicated per-layer visualizers matching the AMB-1 structure.
  - `draw_main_help()`: modal card overlay shown after holding any non-`SAVE` button for `800 ms`.
- **Band 2 — Knob strip (`240×76`)**: dirty-hashed (`ui_sig_knb`) page rule/title, 7 page dots, 4 columns with hot highlight, discrete switch pips (`hi - lo <= 5`), 270° integer rotary dials (`ss_arc`, bipolar when `lo < 0`), alpha-blended `FONT_S` values, and unified `K_FROST` accent when frozen.
- **Typography**: `ss_cv_text()` blends 4-bit `FONT_S` glyph alpha straight onto `cv_px` pixels (un-swapping big-endian RGB565 via `swap16`) for crisp anti-aliased text with zero black boxes. `ss_micro_text()` draws a transparent 5×7 uppercase pixel font (including `'_'` for `FM-1_34X`).

## 4. Memory layout (`.pool` budget)

SubCore `a2860a4` (`subcore-v0.3.1`) provides 96 KiB RAM and 336 KiB `.pool` (`344,064` B). `SS_POOL` expands to `__attribute__((section(".pool")))` on device (empty under `DINGHY_HOST` / `SS_HOST_TEST`):

| Buffer | Samples / Elements | Bytes |
| --- | --- | ---: |
| `cv_px[CV_MAX]` (`240×136` RGB565) | `32,640` `uint16_t` | `65,280` |
| `ap1_buf[AP1_LEN]` | `142` `int16_t` | `284` |
| `ap2_buf[AP2_LEN]` | `211` `int16_t` | `422` |
| `echo_buf[ECHO_LEN]` | `7,056` `int16_t` | `14,112` |
| `tape_buf[LOOP_LEN_S]` | `22,050` `int16_t` | `44,100` |
| `rev_a[REV_A]` | `1,327` `int16_t` | `2,654` |
| `rev_b[REV_B]` | `1,789` `int16_t` | `3,578` |
| `rev_c[REV_C]` | `2,293` `int16_t` | `4,586` |
| `rev_d[REV_D]` | `2,719` `int16_t` | `5,438` |
| **Total `.pool` (SubSpace + canvas)** | | **`140,454` (~137.2 KiB / 336 KiB)** |

## 5. Restyled UI palette (RGB565)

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

## 6. SubCore constraints & collision avoidance

- Zero floating-point operations in `src/app.c`.
- Zero 64-bit integer divisions (`/` on `int64_t`/`uint64_t`).
- Builds under `-Os` overlay contract with `firmware/subcore` (`a2860a4`).
- No symbol collisions with SubCore `libc.c` (`ss_rng_state`, `ss_fmt_int`) or `gfx.c` (`ss_glyph`, `ss_cv_text`).
- Store magic `0x53535043` (`"SSPC"`), isolated from `twoop`/`subtest`/`gliser`.
- Identity family `FM-1_34x` (`FM-1_340` dev, `FM-1_341`..`FM-1_349` releases).
