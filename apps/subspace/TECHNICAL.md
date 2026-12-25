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

## 2. Faithful integer DSP & sound updates

1. **Stereo orbital pad chorus**: Each pad voice drives independent left/right phase accumulators (`ph_l += inc + detune`, `ph_r += inc - detune`) for gentle headphone width.
2. **13-line Dattorro plate reverb (`pl_buf[DL_TOTAL]`)**: `PRE_N=1323` predelay, 4 shift-only input all-pass diffusers (`3/4, 3/4, 5/8, 5/8`), Q14 figure-eight tank headroom, quadrature LFO (`pl_lfo_ph += 68357u`) driving fractional Q8 linearly interpolated modulated tank allpasses, damping LP `0.45`, decay `0.60..0.975` smoothly ramping to `0.996` while `rev_in_gain_q15` fades to `0` on Freeze, and 7 stereo output taps per side (zero `%` wraps).
3. **Quarter-rate 5.6 s dual-head tape loop (`tape_buf[TAPE_N]`) + Echoplex slap (`plex_buf[PLEX_N]`)**: 11.025 kHz tempo-synced dual-head tape loop with Q8 linear interpolation, wow, wandering head pans, second-head slide, LP+HP aging, and 4-sub-sample linear output interpolation; paired with a 160 ms / 100 ms Echoplex stereo slap (LP `0.35`, feedback `0.55`).
4. **Unity-gain cubic `soft_tape`**: Odd-symmetric Q15 cubic soft-limiter (`c = ax - (((int64_t)u3 * 4855) >> 15)`, smooth clamp to `±32767` at `ax >= 49152`, zero divisions) on the Echoplex feedback, long tape loop feedback (`0.50..0.82`), and master bus (`soft_tape(m15(l, 21299))`).
5. **Shimmer air**: Light fifth-harmonic sine (`72 + root` × 1.5) excited by bell hits and decayed into the reverb input tank (disabled during Freeze).

## 3. Canvas GUI architecture (240×240, 3 atomic bands)

- **Canvas strip**: `#define CV_MAX (240u * 136u)` placed before `#include "platform.c"` so the full middle view renders into a single off-screen RGB565 buffer and blits atomically with `cv_blit()`.
- **Band 0 — Header (`240×28`)**: dirty-hashed (`ui_sig_hdr`) piece pill, root/mode, tempo, beat orb / play triangle / frozen diamond, unsaved amber dot, and timed action toasts.
- **Band 1 — Main (`240×136`, ~10 FPS / 100 ms)**:
  - `V_GARDEN`: cached `sky_lut[54]` and `water_lut[82]` gradients (recomputed only when `e_frozen` changes), deep-space twilight sky, warp starfield, striped horizon sun with 12-note orbital halo, vertical layer meters, chord + drift bar, curved perspective rails, far-to-near sorted generative objects (`OBJ_PYLON` on bell hits, `OBJ_ARCH` on chord changes, `OBJ_WAVE` on kick hits), V-wake spray, and rear-3/4 retro UFO SpeedBoat with twin tapered afterburners.
  - `V_PAD`, `V_BELLS`, `V_BASS`, `V_PULSE`, `V_SPACE`, `V_SETUP`: dedicated per-layer visualizers matching the AMB-1 structure.
  - `draw_main_help()`: modal card overlay shown after holding any non-`SAVE` button for `800 ms`.
  - Static dirty-hash caching (`ui_sig_main`): skips `cv_begin`/`cv_blit` when static `V_SETUP` or `draw_main_help()` inputs are unchanged (cleared on animated views).
- **Band 2 — Knob strip (`240×76`)**: dirty-hashed (`ui_sig_knb`) page rule/title, 7 page dots, 4 columns with hot highlight, discrete switch pips (`hi - lo <= 5`), 270° integer rotary dials (`ss_arc`, bipolar when `lo < 0`), alpha-blended `FONT_S` values, and unified `K_FROST` accent when frozen.
- **Typography**: `ss_cv_text()` blends 4-bit `FONT_S` glyph alpha straight onto `cv_px` pixels (un-swapping big-endian RGB565 via `swap16`) for crisp anti-aliased text with zero black boxes. `ss_micro_text()` draws a transparent 5×7 uppercase pixel font (including `'_'` for `FM-1_34X`).

## 4. Memory layout (`.pool` budget)

SubCore `a2860a4` (`subcore-v0.3.1`) provides 96 KiB RAM and 336 KiB `.pool` (`344,064` B). `SS_POOL` expands to `__attribute__((section(".pool")))` on device (empty under `DINGHY_HOST` / `SS_HOST_TEST`):

| Buffer | Samples / Elements | Bytes |
| --- | --- | ---: |
| `cv_px[CV_MAX]` (`240×136` RGB565) | `32,640` `uint16_t` | `65,280` |
| `pl_buf[DL_TOTAL]` (13-line Dattorro plate) | `34,706` `int16_t` | `69,412` |
| `tape_buf[TAPE_N]` (11.025 kHz 5.6 s dual-head tape loop) | `62,000` `int16_t` | `124,000` |
| `plex_buf[PLEX_N]` (Echoplex stereo slap) | `7,100` `int16_t` | `14,200` |
| **Total `.pool` (SubSpace + canvas)** | | **`272,892` (~266.5 KiB / 336 KiB; 71,172 B spare)** |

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

- Raw Q15 audio output contract: `app_audio()` writes raw `±32767` samples (no `<< 8` shift; SubCore `platform.c` applies `master_q12` scaling and `<< 7`).
- Boot-race safety (`e_ready`): `platform.c:fm1_cstart()` enables `isr_alnk0` before calling `app_main()`. `app_audio()` returns silence immediately until `proj_load()` and `engine_init()` complete and set `e_ready = 1` (preventing NULL `dl[].b` dereferences on boot); `plate_step()` also defends against `!dl[0].b`.
- Precomputed shimmer increment (`shim_inc`): updated on `P_ROOT` / `P_TUNE` changes and in `engine_init()` (no per-sample `note_inc_tuned()` call inside `app_audio()`).
- Zero floating-point operations in `src/app.c`.
- Zero 64-bit integer divisions (`/` on `int64_t`/`uint64_t`).
- Zero per-sample divisions or modulos inside `app_audio()` / `render_*()` hot loops.
- Builds under `-Os` overlay contract with `firmware/subcore` (`a2860a4`).
- No symbol collisions with SubCore `libc.c` (`ss_rng_state`, `ss_fmt_int`) or `gfx.c` (`ss_glyph`, `ss_cv_text`).
- Store magic `0x53535043` (`"SSPC"`), isolated from `twoop`/`subtest`/`gliser`.
- Identity family `FM-1_34x` (`FM-1_340` dev, `FM-1_341`..`FM-1_349` releases).
