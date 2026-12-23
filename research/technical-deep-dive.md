# SubFM-1 Technical Deep-Dive — M-VAVE FM-1 Foundation & Browser Runs

Date: 2026-12-23 · Author: Daedalus (THE LAB) · Mission item: technical deep-dive, report only.
Every claim carries a source URL or local file path. Local paths refer to the SubCore working copy
`/home/hermes/workspace/fm1-dev` (= clone of `subsubl/fm-1-subcore`). Repo metadata was verified live via
the GitHub API on 2026-12-23 unless noted.

---

## 1. CPU documentation — JieLi AC791N / π32v2 in the wild

**Bottom line:** there is no official public ISA manual or full chip datasheet from JieLi for the π32v2 core.
What exists is (a) a rich open reverse-engineering ecosystem, (b) JieLi's own SDK + toolchain downloads, and
(c) community hardware references reconstructed from the SDK. All are usable; licensing differs per item.

### 1.1 The chip itself

| Fact | Source |
| --- | --- |
| SoC = JieLi **AC791N series** (WL82 family); exact IC on FM-1 PCB = **AC7911B**, marking `JL C156211-11A-B`, QFN-48 6×6 mm, internal SiP 1 MB (8 Mbit) SPI NOR flash (Puya P25Q80H, JEDEC `0x856014`) | https://github.com/TexasRADIO/fm1-custom-fw/blob/main/REVERSE_ENGINEERING.md §1.1 (no LICENSE file in repo — treat as reference reading only, copy nothing; same status as `aroum/fm1-custom-fw`, confirmed via GitHub license API: null) |
| Dual-core 32-bit **pi32v2** RISC core with FPU; DC–320 MHz class; integrated Wi-Fi b/g/n + BLE (unused by community firmwares) | same RE doc §1.1 |
| pi32v2 derived from **Analog Devices Blackfin** DSP core; keeps parallel instruction issue (`ins1 # ins2`), if/else blocks, `rep` loops, algebraic asm syntax; extended vs original pi32 (no `macc` reg — register pairs instead; 48-bit instructions; fused compare/bit-test; `sp` moved to its own SFR freeing r15) | https://kagaimiq.github.io/jielie/cpu/pi32v2.html (unofficial community notes site) |
| ELF machine number **0xF1 (241)**, little-endian, 32-bit; instructions 16/32/48 bits; 16 GP registers | kagaimiq jielie (above); https://github.com/jvitkauskas/pi32v2-isa/blob/main/docs/ISA.md |
| FM-1 build target = **`-mcpu=r3` with `fprev1` FPU**; note: RULES.md forbids float in app code anyway (see §3) | https://github.com/jvitkauskas/pi32v2-isa README ("first target … `-mcpu=r3` with the `fprev1` FPU"); local `docs/RULES.md` lines 6–14 |
| Instruction-set groups counted: dsp 360 forms, branches 137, fpu 50, etc.; 1085 of 1171 objdump-decoded forms confirmed **on real AC791N hardware** | https://github.com/jvitkauskas/pi32v2-isa README + docs/ISA.md |

### 1.2 Open ISA references (the good stuff)

| Resource | What it is | License | Status |
| --- | --- | --- | --- |
| **jvitkauskas/pi32v2-isa** — https://github.com/jvitkauskas/pi32v2-isa | Machine-readable instruction table (`isa/pi32v2.toml`), assembler, disassembler, linker, objdump that write/read JieLi-format files byte-for-byte; LLVM backend generators; hardware test results; docs on second core (`docs/CPU1.md`), copex fast-math trick (`docs/COPEX.md`), known gaps (`docs/GAPS.md`) | **MIT-0** (GitHub API, 2026-12-23) | Active: 14★, pushed 2026-12-22. Its LLVM fork builds Felucca/SLOOP/m-bootloader from source with nothing of JieLi's, running on hardware |
| **quarkslab/ghidra-jieli** — https://github.com/quarkslab/ghidra-jieli | Ghidra SLEIGH processor descriptions for pi32/pi32v2/q32s (~105 KB of bit patterns, 326 instruction forms per ParkWardRR's count) | Apache-2.0 (API) | 14★, last push 2026-03-09 |
| **aleph-void/AV-Ghidra-SLEIGH-JieLi-PI32** — branch `ghidra-rare` | Reworked SLEIGH modules generating p-code per instruction from the pi32v2-isa table; flags semantics documented (psr V0 C1 Z2 N3…) | Apache-2.0 (API) | 0★, pushed 2026-12-02 |
| **ParkWardRR/pi32v2-toolchain-macos** — http://github.com/ParkWardRR/pi32v2-toolchain-macos | Native Apple-Silicon compile+disassemble cross-checked against the SLEIGH module instruction-by-instruction; states plainly "JieLi's pi32v2 is a proprietary 32-bit core with no public ISA documentation" | BlueOak-1.0.0 (API) | 1★, pushed 2026-12-14 |
| **AL-255/FM-1-RE** — https://github.com/AL-255/FM-1-RE | Reverse engineering of the stock M-VAVE firmware (disassembly corpus both browser emulators cite as reference) | WTFPL (API) | 155★, pushed 2026-09-08 |
| **TexasRADIO/fm1-custom-fw REVERSE_ENGINEERING.md** (URL above) | Hardware architecture, pinout of AC7911B QFN-48 verified against bare-metal HAL drivers + PCB photos + official AC7911B datasheet; bootloader memory map; OTA SysEx protocol; recovery vectors; WL82 mask-ROM USB mode (VID 0x4C4A PID 0x8057 mass-storage) | no LICENSE file (API → null) | Reference-only; do not vendor |

### 1.3 Official / semi-official documentation

| Resource | What it is | License | Notes |
| --- | --- | --- | --- |
| **gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK** (branch `AC79NN_SDK_V1.2.1_2023-12-13`) | The official JieLi AC79 AIoT SDK our build consumes (only 3 binaries: `uboot.boot`, `cfg_tool.bin`, `cfg/eq_cfg_hw.bin`; SHA-256 pinned in local `tools/build.py` lines 51–55) | Apache-2.0 (per local `LICENSING.md` line 23) | Reachable (HTTP 200 checked 2026-12-23); intermittent connectivity is a known CI risk (SPEC §7.3/R2) |
| **github.com/amitv87/fw-AC79_AIoT_SDK** (release branch `AC79NN_SDK_V1.2.0`) | GitHub mirror carrying the SDK's `doc/datasheet/` tree: **AC7911B_Datasheet_V1.3 PDF**, AC791N schematics folder, AC791N hardware design guide PDF, devkit schematic, chip-selection spreadsheet (AC7911B/12A/13A/15A/16A), plus AC7912A/13A/15A/16A datasheets | Apache-2.0 (API) | 1★, stale (2024-07-31) but the datasheet URLs resolve (checked: HTTP 200 on the blob page). This is the only public route to the AC7911B datasheet found |
| **doc.zh-jieli.com/AC79/** (release_v1.0.3 board description) | Official JieLi documentation portal for the AC79 devkit (JL_AC79_DevKit V1.0) | JieLi docs (proprietary-ish, free to read) | Reachable (HTTP 200 checked). Cited by TexasRADIO RE doc as the devkit reference |
| **m-vave/fm1_open** — https://github.com/m-vave/fm1_open | M-VAVE's official open release: APP sources GPLv3 **+ §7 linking exception**; device engine = binary SDK (`libfm1_engine.a`-style, separate terms, `THIRD_PARTY.md`); Windows toolchain 2.5.3 (PI32v2 clang 4.0.1, `FM1_PI32_TOOLCHAIN`), web preview built from same C sources via WASI SDK 27; pins expected SHA-256 of `pi32/bin/clang.exe` (`d4bc97cf…3bce`) in `sdk/manifest.json` | "Other"/NOASSERTION (API) | 465★, pushed 2026-12-21. **We must not link the binary SDK** (SPEC §2/§10) |
| **pkgman.jieliapp.com/s/linux-toolchain** | JieLi's downloadable Linux toolchain tarball | Proprietary binary distribution (free download) | Verified live 2026-12-23: 302 → Aliyun OSS `jl-update.oss-cn-shenzhen.aliyuncs.com/jieli-linux-toolchains-20260730.1.tar.xz`, 26,027,508 B. Downloaded + inspected (see §2.2) |

### 1.4 Peripheral documentation sources (USB, LCD, keys, audio, flash)

No standalone peripheral manuals exist publicly; the practical references are:

- **The FM-1 HAL headers themselves** (local `firmware/hal/fm1_gpio.h`, `fm1_lcd_hw.h`, `fm1_input.h`,
  `fm1_audio.h`, `fm1_adc.h`, `fm1_uart.h`, `fm1_usb.h`) — described in the TexasRADIO RE doc as "verified from
  bare-metal SLOOP/Felucca HAL drivers"; they are register-level and GPL-3.0-only (local `LICENSING.md`).
- **JieLi SDK headers/source** in the gitee/amitv87 trees (Apache-2.0) — e.g. `cpu/wl82/tools/uboot.boot` used by
  our build (local `build.sh` line 16 checks `$AC79_SDK/cpu/wl82/tools/uboot.boot`).
- **Reverse-engineering corpora**: AL-255/FM-1-RE (stock firmware disassembly), fm1-emu `docs/recon.md` +
  `docs/isa-notes.md` (https://github.com/joakimeriksson/fm1-emu tree), quarkslab SLEIGH specs.
- Board-level facts (pinout, matrix wiring via two 74HC595 shift registers, ST7789-class TFT over SPI1,
  I2S external codec, SiP flash pins PD0–PD6): TexasRADIO RE doc §1.2 (reference-only license).

---

## 2. SDK landscape beyond m-vave/fm1_open

### 2.1 What exists

| Project | Role | License (verified via GitHub API 2026-12-23) | Activity |
| --- | --- | --- | --- |
| `Jieli-Tech/fw-AC79_AIoT_SDK` (gitee) | Official SDK; the only source of the 3 binaries our package needs | Apache-2.0 | upstream; we shallow-clone one branch |
| `amitv87/fw-AC79_AIoT_SDK` (GitHub) | Mirror + the doc/datasheet tree (§1.3) | Apache-2.0 | stale 2024 |
| `m-vave/fm1_open` | Official M-VAVE release; GPLv3 app + proprietary binary engine SDK; Windows toolchain 2.5.3 route; WASI-SDK-27 web preview | NOASSERTION | active |
| `hugelton/Felucca` | The ancestor platform most community firmware derives from; host sim + golden tests + Emscripten web emu | GPL-3.0 | 860★, active |
| `charlesvestal/fm1-base` | MPL-2.0 base/template on felucca-bsp: platform, host simulator (`host/plat_host.c`), scripted scenarios, flash dump/load, console expect, Emscripten `--web` builds, `.rfm1` RemoteFM1 output | MPL-2.0 | 65★, active |
| `zvenson/dinghy` / `zvenson/obervave` | Minimal-but-complete platform (our SubCore's lineage) and the hub-look loader firmware | GPL-3.0 | 67★ / 84★ |
| `isod89/sloop-fm1`, `genkigenki/sloop-fm1`, `genkigenki/fm1-to-smk37` | SLOOP groovebox line; SMK-37 board layer kit | GPL-3.0 / NOASSERTION | active-ish |
| `ip2k/lunar-modulator` | Independent open firmware (source available) | MIT | 63★, active |
| `fm1-rust/fm1-rust` | Pure-Rust firmware support (embedded-hal) for the FM-1 | none declared | 8★, active |
| `jvitkauskas/pi32v2-llvm` (+ `pi32v2-rust`) | Open LLVM backend & Rust PoC for pi32v2 — builds community firmwares without JieLi tools, hardware-verified | (part of pi32v2-isa ecosystem, MIT-0) | active |
| `jvitkauskas/m-bootloader` | Open bootloader (pre-checks firmware) used by the rescue/install path | MIT | 107★, active |
| `kagaimiq/jl-uboot-tool` | Flasher/dumper for JieLi mask-ROM recovery over USB SCSI | MIT | 148★ |
| `cicloid/awesome-fm-1` | Curated resource list (index of everything below) | CC0-1.0 | 126★ |
| FM-1 devs wiki — https://fm1-dev.github.io/wiki/ | Community wiki: Simulators-and-Emulators, Performance, MIDI-and-USB pages; CC BY-SA 4.0 text | CC BY-SA 4.0 | actively re-checked 2026-11-26 |

### 2.2 Build toolchain provenance (verified by downloading it, 2026-12-23)

`https://pkgman.jieliapp.com/s/linux-toolchain` → 302 → Aliyun OSS object
`jieli-linux-toolchains-20260730.1.tar.xz` (26,027,508 bytes; Last-Modified 2026-10-09;
SHA-256 of our download: `a1545cddbc451a06bac43eb5cd96d831470c42a97c5c0b1f98879a20fc7647bd` — record this
in `docs/BUILDING.md` per SPEC §7.3 first-run pinning). Contents (695 entries):

```
jieli-linux-toolchains-20260730.1/
├── README.md            # Chinese usage note: pick pi32/ pi32v2/ q32s/ dir per chip; raise ulimit -n before linking
├── common/  pi32/  pi32v2/  q32s/      # one toolchain set per CPU family
└── pi32v2/
    ├── bin/   ar cc clang clang++ cxx ld link-version LLVMgold.so lto-ar lto-wrapper …
    ├── include/         # newlib-style headers (stdio.h, machine/*, rpc/, …)
    └── lib/   libc.a libm.a libcompiler-rt.a libg.a + per-CPU-variant dirs
               r1 r1-large r2 r2-large r3 r3-large r4 r4-large r5 r5-large
```

- `clang --version` → **"clang version 4.0.1"** (an old LLVM 4-based JieLi fork), host target x86_64-linux.
- The `r1…r5(+large)` lib dirs match the `-mcpu=rN` variants; FM-1 uses **r3** (confirmed by pi32v2-isa README
  and fm1_open README "FM1 continues to use the `r3` CPU target").
- **No FPU runtime for floats**: consistent with RULES.md's "no float … the link fails" (local `docs/RULES.md`
  lines 6–9) — i.e., the shipped libc/compiler-rt does not provide soft-float emulation reachable from app code.
- The Windows counterpart (fm1_open) is "JieLi Windows toolchain 2.5.3" including PI32v2 clang 4.0.1, pinned by
  SHA-256 in `sdk/manifest.json` (fm1_open README "Build" section) — same compiler generation, different host.

**Implication for SubFM-1:** our CI (SPEC §5.1/§7) already encodes exactly this pipeline: `get_toolchain.sh`
(local `tools/get_toolchain.sh`: curl + `tar -xJ`, symlink newest `jieli-linux-toolchains-*` as `toolchain`)
→ check `$JIELI_TOOLCHAIN/pi32v2/bin/clang` → gitee SDK clone → `tools/build.py` with `-Os` and pinned SDK-file
hashes. The tarball is **not checksummed by JieLi publicly** (SPEC R1) — our observed SHA-256 above is the pin.

### 2.3 How top community firmwares build — the wasm pipelines (documented precisely)

The FM-1 community has **two distinct browser-run architectures**, and the distinction matters for us:

**(A) Per-app source-level sims ("the same C sources, compiled to WebAssembly")** — this is what most of the
Firmware Hub's 431 "play in browser" links actually are (see §4.2). Reference implementation = OberVave
(`zvenson/obervave`, GPL-3.0), whose `web/sim/` compiles the **unchanged firmware sources**
(`firmware/src/obervave.c`) against the **host-build fake FM-1** (`tests/host.c`: screen buffer, settings,
patterns, MIDI queue, buttons, LEDs) into wasm. Files fetched and read 2026-12-23
(raw.githubusercontent.com/zvenson/obervave/main/web/sim/{build.sh,sim.c,sim.js,worklet.js,index.html}):

1. **Compiler**: `zig cc` (via `pip install ziglang` in a venv, or system zig), flags:
   `--target=wasm32-freestanding -mcpu=generic+bulk_memory -O2 -fno-builtin -ffreestanding -nostdlib
   -Wall … -Wl,--no-entry -Wl,--export-memory -Wl,--export-dynamic -Wl,-z,stack-size=262144`
   → `build/sim/raw.wasm`. (Pattern credited in sim.c to Makkuro37's web/sim and winampFM's simulator.)
2. **Asyncify coroutine trick**: `app_main()` never returns (`for(;;){platform_poll();…}`), so Binaryen's
   `wasm-opt --asyncify` turns the whole main loop into a resumable coroutine: `sim.c` redefines
   `platform_poll()` to call imported `asyncify_start_unwind/stop_rewind` and park; each resume runs one pass of
   the loop. Post-pass: `wasm-opt … --enable-bulk-memory --asyncify -O2 --strip-debug --strip-producers`
   → `docs/sim/obervave.wasm`.
3. **Clock = audio**: an **AudioWorklet** (`worklet.js`) instantiates the wasm module and calls exported
   `sim_render(n)` per 128-frame render quantum; inside, ISR blocks of 256 frames (`HALF_FRAMES`) are served from
   `app_audio(blk, HALF_FRAMES)` (same 256-frame/Q15 contract as the device, MASTER knob applied afterwards with
   clip), and the main loop advances once per millisecond of audio time (`fm1_ms++` then `sim_pass()`).
   `sim_init(44100)` asserts the rate; exports return ±1.0 floats from Q15.
4. **Panel/storage ABI**: exported `sim_key/sim_button/sim_enc/sim_midi/sim_note` (inputs),
   `sim_fb()` (240×240 RGB565 framebuffer pointer), `sim_fb_hash()`, `sim_leds_buttons/keys/glow_keys`,
   `sim_blob(i)/sim_store_hash()` — the page persists blobs to localStorage between sessions.
5. **Page glue** (`sim.js`, ~16 KB): renders the panel picture from `sim_fb`, forwards mouse/key/USB-MIDI events
   into the worklet, ~30 Hz screen refresh, ~1 Hz storage save when `sim_store_hash()` changes.
6. Output is plain static files (`docs/sim/`) servable from any static host — **zero build step at deploy time**.

Variants of the same pattern across the ecosystem (wiki table, https://fm1-dev.github.io/wiki/Simulators-and-Emulators.html,
checked 2026-11-26 by wiki authors): fm1-base uses **Emscripten** (`tools/build.py --web`, optional parts
`emu=[midi,port,data,image,backup,wasm,reboot]`, resampling 44.1 kHz→browser rate); Felucca uses Emscripten
(`web/emu/`, keeps flash storage sectors in browser; USB/TRS/sample-slots not emulated); foma uses plain
`clang --target=wasm32 -nostdlib` (**not** Emscripten); M-VAVE FM1 Open's workbench preview uses **WASI SDK 27**;
Optimist uses Emscripten. Estampie additionally uses shcherbakov7's full-system emulator as a CI hardware check
(`tools/hw_check.sh` boots the real `.fwsc` and saves `build/hw/screen.png`).

**(B) Full-system chip emulation (runs stock/unmodified `.fwsc`)** — see §4.1 (fm1-emu, shcherbakov7, fm1-pocket).

**For SubFM-1**, (A) is directly reusable: our SubCore *already* ships the host layer (`tests/host.c`,
`tests/run_host.sh` producing WAV + PPM screens, local files) — adding a `web/sim/` modeled on OberVave's is a
small, well-trodden port (zig cc + Asyncify + AudioWorklet). That gives every app an instant in-browser preview
with **identical audio/screens to the host-rendered test artifacts** (OberVave even has `tests/sim_test.mjs`
comparing sim WAV against host WAV — sim.c comment line 119–121).

---

## 3. Graphics engine + hardware limits (the definitive sheet)

Sources: local `docs/API.md`, `docs/RULES.md`, `firmware/app.ld`, `firmware/src/{lcd.c,gfx.c}`,
`firmware/hal/fm1_lcd_hw.h`, `tools/build.py`, `tools/fm1pkg_make.py`, `tests/host.c`; TexasRADIO RE doc §1.2;
fm1-emu README (LCD timing figures); fm1-dev wiki.

### 3.1 Screen / graphics

| Item | Fact | Source |
| --- | --- | --- |
| Resolution / colour | **240 × 240 px, 16-bit RGB565** (COLMOD 0x36 param `0x55`), controller ST7789-class, driven over hardware **SPI1 master** (pins PC7 CS / PC8 D-C / PC9 CLK / PC10 MOSI, backlight PA2 active-low on FM-1) | local `docs/API.md` "Screen"; `firmware/src/lcd.c` init sequences (`0x3A,1,0x55 /* COLMOD: RGB565 */`); `firmware/hal/fm1_lcd_hw.h` FM1 pin defines; tests/host.c line 86 ("as the ST7789 gets it") |
| SPI clock | `LCD_BAUD 4` → lsb/(4+1) = **12 MHz**; a strip DMA of 240×64 ≈ **3 ms**; a **full 240×240 frame ≈ 115 KB over SPI** (fm1-emu strict mode measures ~77 ms/frame at 12 MHz) | local `firmware/src/lcd.c` lines 9–10; `docs/API.md` line 131; `docs/RULES.md` line 44; fm1-emu README `FM1_STRICT` paragraph |
| Drawing model | Retained-mode panel ("draw only what changed"): direct `lcd_fill(x,y,w,h,c)` + `draw_text_box(...)`; for complex UI draw into a **canvas** (`cv_begin/cv_rect/cv_line/cv_pset/cv_text/cv_blit`) then blit in one DMA (no flicker). Canvas pixels stored **byte-swapped RGB565** (panel takes big-endian) | local `docs/API.md` lines 102–133; `firmware/src/gfx.c` header comment lines 4–5 |
| Canvas budget | Default `CV_MAX = 240×64` px; can be raised to 240×120 (2 B/px, lives in `.pool`: a full 240×240 canvas would be 113 KB of the 336 KB pool) | local `docs/API.md` lines 120, 128–129, 243 |
| Async redraw | Canvas goes out by DMA; define `LCD_IDLE fn` before including platform.c to keep reading MIDI/keys during the transfer (guard with your own flag; platform also draws update/crash screens) | local `docs/API.md` lines 131–143 |
| Fonts | `FONT_S` 16 px (ASCII 32..126), `FONT_L` 32 px (ASCII 32..95); generated from **Terminus 8×16 (ter-u16n), SIL OFL 1.1** → `firmware/gen/felucca_font.h` (+ ShareTechMono OFL notice also present in gen/) | local `docs/API.md` lines 114–115; `LICENSING.md` third-party table; `ls firmware/gen/` |
| Loader screen | Update loader draws its own screen (zvenson/OberVave look, 5×7 letters idea from Skiff) | local `LICENSING.md` lines 14–15 |

### 3.2 Audio path

| Item | Fact | Source |
| --- | --- | --- |
| Sample rate / block | **44.1 kHz**, interrupt every **5.8 ms** delivering **256 stereo frames**; app callback `app_audio(int32_t *out, uint32_t n)` fills pre-zeroed interleaved L/R, **Q15 full scale ±32767**, clipping beyond | local `docs/API.md` "Sound" lines 146–157; `tests/host.c` (`FS 44100`, `HALF_FRAMES 256`) |
| Budget | Keep under **half the budget (2.9 ms)**; USB + key scan also interrupt it; no flash/screen/waiting inside; late render ⇒ crackle, overrun ⇒ watchdog reset | local `docs/RULES.md` lines 28–38 |
| Post-callback chain | MASTER knob (Q12 curve `(k*k)>>8`) → clip → USB audio stream (UAC capture records exactly this) → DAC (fed 6 dB under full scale) | local `docs/API.md` lines 154–155 |
| Hardware | On-chip DACL pin exists (aux), but main audio goes out **I2S/ALNK0 24-bit DMA to an external codec/headphone amp** (PC0/PC1/PC2/PC6 control lines); 10-bit SAR ADC reads MASTER pot (ch4) and battery (ch3) | TexasRADIO RE doc §1.2 items 3 & 5; local API.md `fm1_adc_read(FM1_ADC_MASTER)` |
| Pitch method | 32-bit wrapping phase accumulator, `inc = f·2^32/44100`, no run-time division; octave tables + shift | local `docs/API.md` lines 159–160 |

### 3.3 Memory map & budgets (from `firmware/app.ld` + `tools/build.py`, enforced at build time)

```
XIP     0x02000120  len 0x8DFBC (577,020 B ≈ 568 KB)   code+const execute in place from flash
RAMTEXT 0x01C00000  len 0x6000                          .ram_text: flash-driver code (runs while flash busy; may call nothing in XIP)
RAM     0x01C08000  len 96 K                            .data/.bss
POOL    0x01C20000  len 0x54000 (344,064 B = 336 KB)    big zero-initialised buffers (.pool section)
NOINIT  0x01C7C000  len 0x3D50                          survives resets/UBOOT entry
stacks  user 0x01C74100..0x01C7A000, supervisor 0x01C7A100..0x01C7C000, 256-B guard bands (≈24 KB total)
reserved 0x01C7FD50..                                   boot_info, boot-state mailbox, vector table
```
Source: local `firmware/app.ld` (verbatim MEMORY block); guards in `tools/build.py` lines 249–251
("RAM .data+.bss … of 98304; pool … of 344064", hard errors above 96 KiB RAM).

Flash layout (1 MiB SiP NOR; FM-1): app slot **0x8DFBC B** (`APP_SLOT`, local `tools/fm1pkg_make.py` line 27),
partition table ends at PRCT=0x93000, VM region 0x9D000…, BTIF 0xE9000, USR 0xEA000 (len 0x12000) —
local `tools/fm1pkg_make.py` BOARDS dict lines 33–47. Family data area convention 0x97000..0xFBFFF shared by
Felucca-family firmwares with magic+CRC32 framing (`store.h`, `FL_RANGE_OK` guard); settings sector 4084 B
(`SECTOR_MAX`), 8 blobs × 4084 B, 8 slots × 16372 B (`SLOT_MAX`), CRC32 + magic, ~100k erase cycles wear,
erase blocks interrupts ~50 ms/sector (save when silent). Sources: local `docs/API.md` lines 188–229.
SMK-37 variant: app slot 0x97400, USRTRIM 0xC1000 (factory calibration — never overwrite), its own store tags
(same file lines 38–47; local `docs/API.md` SMK-37 section). Boot head 0x0–0x3FFF must never be erased
(TexasRADIO RE doc §1.3 "Crucial Flash Addressing Rules").

### 3.4 CPU rules that shape app code (hardware limits sheet essentials)

- **Integers only**: no `float`/`double` (link fails — no FPU runtime/libgcc emulation); Q15 levels, Q12 gains,
  32-bit phase oscillators. No 64-bit division (`__udivdi3` absent). Division by zero yields garbage, not a trap.
  Compute constants offline. — local `docs/RULES.md` lines 6–14.
- **`-Os` mandatory**: with `-O2` (unity build incl. usb.c) the FM-1's USB-MIDI IN babbled and the hub dropped the
  port (OberVave 2026-10-13; root cause unknown). — local `docs/RULES.md`/`docs/API.md` lines 245–246;
  `tools/build.py` CFLAGS comment line 46.
- **No ROM access**: code calling/loading addresses in 0xFFC00000..0xFFCFFFFF fails the build (even as constants).
  Register access only through `hal/`. `.ram_text` calls nothing. — local `docs/RULES.md` lines 16–26.
- **Watchdog 8 s**: `platform_poll()` every few ms, never less than every couple of seconds; crash ⇒ red screen
  with vector/PC/return-address, then restart; two boot crashes ⇒ automatic USB rescue; forced rescue = hold OCT−
  at power-on; worst case boot-ROM USB recovery via FM-1-transporter. — local `docs/API.md` lines 28–31;
  `docs/RULES.md` lines 41–56.
- **Time base**: `fm1_ms` from a 10 kHz timer; `fm1_ticks()` free-running **24 MHz** counter (wraps ~179 s).
  Panel scanned/debounced at 10 kHz; TRS MIDI IN 31250 baud polled at 2 kHz. — local `docs/API.md` lines 50–55,
  61, 164–165.
- Input surface: 27 keys (F3..G5), 14 buttons, 7 encoders (SELECT, ALGORITHM, KNOB1-4, PRESETS), MASTER pot ADC.
  Key matrix physically = 11 col × 6 row diode-isolated matrix behind two 74HC595 shift registers (PA1/PA3/PA4).
  — local `docs/API.md` lines 59–91; TexasRADIO RE doc §1.2 item 2.

---

## 4. Browser engine for full firmware runs — candidates & recommendation

Owner requirement: *"webpage engine for running each firmware in full in Chrome, like on firmware hub."*

### 4.1 Full-system emulators (run unmodified stock `.fwsc`)

| Candidate | License | Fidelity | Maintenance | Integration into our Pages |
| --- | --- | --- | --- | --- |
| **joakimeriksson/fm1-emu** — https://github.com/joakimeriksson/fm1-emu (live site https://joakimeriksson.github.io/fm1-emu/) | **MIT** (API-verified; LICENSE states no GPL code inside, learned from behaviour/RE + firmware sources as references) | Highest claimed: browser (Rust→wasm via `web/build.sh`, `wasm32-unknown-unknown`) **and** native JIT (`fm1-live`, real 240 MHz on Mac/Linux/Win), AU/VST3/CLAP plugin; runs community firmwares unchanged (follows the Hub catalogue via `tools/hub_catalog.mjs`), stock M-VAVE V13/V15/V16 with both cores (V15 from the Hub's Apache-2.0 recovery-image copy in fm1_open); SMK-37 page too; USB controller emulation incl. enumeration as a real MIDI device + USB-audio WAV capture; `FM1_STRICT=1` models measured cycles/LCD SPI timing (~77 ms/frame); remote-control JSON-RPC (`--remote`, `FM1.pressButton/getLcd/lcdHash/sendMidi`) enabling automated testing; `?package=URL&name=` plays packages from other sites (needs CORS), `&embed=1` embed mode, try-out hooks (`web/tryout.js`: flash overlays, input scripts); persistent per-firmware saves in browser storage | **Best-in-class**: 427★/103 forks, pushed 2026-12-23 (same day), 8 releases, active docs (FIRMWARES.md list, environment.md, stock-firmware.md) | **Embed/iframe or deep-link.** MIT ⇒ we may vendor or iframe freely. Cleanest: link/embed `…fm1-emu/?package=<our mirrored .fwsc URL>&name=<id>&embed=1` (their documented cross-site hook; GitHub Pages sends `Access-Control-Allow-Origin: *` — verified on joakimeriksson.github.io and shcherbakov7.github.io responses). Or vendor their `web/` build into our site as a submodule-at-pinned-commit artifact (heavier; only if we want it offline) |
| **shcherbakov7/m-wave-fm1-browser-emulator** — https://github.com/shcherbakov7/m-wave-fm1-browser-emulator | GPL-3.0-only (API + LICENSES.md); core based on simonjohansson/fm1-emulator (GPL-3.0 per API; note the wiki lists it GPL-3.0 while the API says GPL-2.0 for simonjohansson's repo — discrepancy flagged) | Runs unmodified `.fwsc/.ufw/.bin/.elf` incl. official V13–V15; both pi32v2 cores; interpreter + **JIT translating hot regions to WASM** (differential-tested against the interpreter; `VERIFY=1` mode); peripherals: 240×240 display, 27 keys/14 buttons w/ LEDs, 8 knobs, audio DAC, USB, SPI flash, UFW unpacker; wall-clock-locked worker with "time warp" while idle; measured ≈42–52 % of real time on a slow single Xeon core (README), ~2× expected on modern desktops | Weak spot: **2★, created 2026-10-08, last push 2026-10-09** (single burst; no releases). Not unsupported (tools: browser-smoke, panel-check, diagnose, profile, hotspots; Pages deploy via ci.yml) but bus-factor 1 | Usable as an embedded frame or vendored (GPL ⇒ our embedding page must respect GPL for the emulator code itself; simplest is iframe/link-out or a separate clearly-marked vendored component). Also valuable to **us as a CI hardware-check** (estampie does exactly this: `tools/hw_check.sh` boots the real built `.fwsc`, saves `build/hw/screen.png`) |
| **utopick/fm1-pocket** — https://github.com/utopick/fm1-pocket (branch `pocket`) | MIT (API) | Fork of fm1-emu as offline web app + Android app; merged fm1-emu + Hub catalogues; Tether mode bridges a real FM-1's screen/sound/LEDs to the emulator and back | 2★, pushed 2026-12-06 | Same integration options as fm1-emu (MIT). Niche: phone form factor |
| **simonjohansson/fm1-emulator** — https://github.com/simonjohansson/fm1-emulator | GPL-2.0 per API (wiki says GPL-3.0 — verify before reuse) | Desktop Rust emulator, `.fwsc/.elf/.bin`, screen/buttons/USB serial; the upstream core of shcherbakov7's project | 26★, pushed 2026-10-13 | Desktop-only; reference |
| **Per-project sims** (fm1-base/Felucca/Emscripten, foma/plain-wasm32, obervave/zig+Asyncify, estampie/web-emu, NIMB-101/MPL-2.0 example fetched 2026-12-23) | various (MPL-2.0/GPL-/see repos) | Run **the app's own sources** on a simulated platform — not the stock image; faithful audio+screen+logic, no chip timing/CPU fidelity | Actively published by most firmware authors | This is *our own* build-step option (§2.3-A), not a third-party dependency |

### 4.2 How play.thefirmwarehub.com itself does it (inspected 2026-12-23)

- The hub root page (thefirmwarehub.com, author zvenson/Sven Trogus, GPL-3.0 header comment) renders cards from
  `catalog.json`; each card's "Play in browser" key comes from the firmware's **`play` field** in the catalog
  (JS: `KEY("play", esc(f.play), "Play in browser", ICONS.play)`). Catalog statistics measured from
  `https://thefirmwarehub.com/catalog.json` (1.57 MB, CC-BY-4.0 data licence, 565 entries):
  **431 have a `play` URL**; of those **321 point at per-project GitHub-Pages sims** (the authors' own wasm
  builds of their firmware — pattern A), **61 point at `play.thefirmwarehub.com/?fw=<id>`**, 14 point directly at
  `joakimeriksson.github.io/fm1-emu` (pattern B, universal emulator), remainder at assorted personal sites.
- **play.thefirmwarehub.com is NOT a universal FM-1 emulator.** It is the hub's own player page for **"VIBE FM"**
  (a synth platform/SDK by zvenson, "Protokoll 8 · SDK 23", Apache-2.0 host runtime © Sven Trogus): `js/host.js`
  loads a **per-firmware `.wasm`** (library `firmware/index.json`, 264 entries incl. felucca.wasm, sloop.wasm,
  x0x.wasm, melodee.wasm, zp12n.wasm, ghoulbox…, all GPL-3.0/MIT per entry), starts it in an AudioWorklet,
  forwards panel/keyboard/USB-MIDI as SDK events, shows returned display frames/LEDs; it doubles as the window
  for the VIBE FM VST3/AU/CLAP plugin (WebView) and an iOS wrapper. In other words: the hub's hosted "play" is
  **per-project wasm builds behind one common host shell** — the same architecture as §2.3(A), centrally hosted.
- Stock M-VAVE firmware on the hub: served as `fw/mvave/FM-1_015.fwsc` (Apache-2.0 licence/NOTICE/THIRD_PARTY
  files alongside; sha256 db1642b2…edb8a, 699,956 B) — i.e. even the "official" playable item is a permissive
  recovery image, not redistribution of proprietary V13–V16 binaries.
- fm1-emu explicitly interoperates with the hub catalogue (`tools/hub_catalog.mjs` follows it; `?fw=` accepts hub
  ids) — so the two ecosystems already interoperate by URL.

### 4.3 Recommendation for SubFM-1 Pages ("run every app fully in Chrome")

**Two-tier architecture, both tiers static (no server, fits Pages):**

1. **Tier 1 — per-app source-level sim (primary, always available).** Port OberVave's `web/sim/` pattern into
   SubCore (or `tools/`): `zig cc --target=wasm32-freestanding` + Binaryen `--asyncify` + AudioWorklet clock over
   SubCore's existing `tests/host.c` fake-FM-1 layer. Our CI's `app-release.yml` gains one step producing
   `site/app/<id>/sim/` (index.html + *.wasm + worklet.js + sim.js) next to each app page; catalog entries get a
   `sim` URL field. Benefits: identical audio/screen to the host-rendered test PNGs/WAVs (one codebase, two
   outputs), no third-party dependency, GPL-clean (our own code), works for *every* app we ship, tiny (order of
   hundreds of KB wasm). This mirrors what 321/431 hub "play" links actually do.
2. **Tier 2 — universal full-firmware run (deep link/embed).** Offer a "Run the actual .fwsc in an emulator"
   button per app that opens/iframes **fm1-emu** (MIT) with
   `?package=https://subsubl.github.io/SubFM-1/fw/<id>-<ver>.fwsc&name=<id>&embed=1` (their documented cross-site
   package hook; our Pages already mirrors packages under `/fw/` per SPEC §6/§8 and serves CORS `*`). Optionally
   also link shcherbakov7's emulator (GPL-3.0, separate attribution) for users who want the dual-core stock-image
   experience; do **not** vendor GPL emulator code into our MIT site core — iframe/link-out keeps licenses clean.
3. **CI additions** (what our pipeline must produce per app): (a) the `.fwsc` + SHA-256 (already specified),
   (b) the Tier-1 wasm sim bundle committed/served under `site/app/<id>/sim/`, (c) optionally a boot-check using
   shcherbakov7's `tools/wasm-smoke.mjs`-style node harness (estampie precedent: boot the real built `.fwsc` in
   the emulator, assert a non-blank screen PNG) as a release gate — catches memory-layout/start-up regressions
   before hardware. fm1-emu's JSON-RPC (`FM1.getLcd`/`lcdHash`/`pressButton`) or its `--remote` mode gives us a
   scripting path for the same check natively if we prefer MIT-only tooling.

Gaps we must fill ourselves: the Tier-1 port (small but real: Asyncify shim over `platform_poll`, storage
blobs↔localStorage, panel picture from `sim_fb`), catalog schema extension for `sim`/`emulator` URLs, and a
documented identity/URL convention so other hubs (and fm1-emu's catalogue follower) can pick our apps up
automatically.

---

## Final summary

### Hardware limits sheet (condensed)

- **SoC**: JieLi AC791N (AC7911B QFN-48, WL82), dual π32v2 (Blackfin-derived) cores, `-mcpu=r3` + fprev1 FPU
  (unused by app code), 24 MHz crystal/tick base; ELF machine 0xF1; 16/32/48-bit instructions.
- **Memory (build-enforced)**: XIP code+const **568 KB** (slot 0x8DFBC @ 0x02000120); RAM `.data+.bss` **96 KB**
  @0x01C08000; `.pool` **336 KB** (344,064 B) @0x01C20000; stacks **24 KB** with guard bands; `.ram_text` 24 KB
  @0x01C00000 (flash-driver, calls nothing in XIP); NOINIT 0x3D50 @0x01C7C000; vector/boot-info reserved
  0x01C7FD50+.
- **Flash**: 1 MiB SiP NOR (Puya P25Q80H; newer units UC25HQ80 caveat); head 0x0–0x3FFF untouchable; family data
  0x97000..0xFBFFF (settings 4084 B, 8 blobs ×4084 B, 8 slots ×16372 B, magic+CRC32, ~100k erases, 50 ms
  interrupt blackout per sector erase); update staging 0xE0000 (FM-1).
- **CPU discipline**: integers only (no float/64-bit div), `-Os` mandatory (-O2 broke USB-MIDI IN), no ROM
  address use, hal-only registers, watchdog 8 s (poll often), audio ISR 2.9 ms target.
- **Screen**: 240×240 RGB565 ST7789-class over SPI1 @12 MHz; full frame ≈115 KB/~77 ms; DMA canvas default
  240×64 (raisable to 240×120 = 113 KB of pool); retained-mode drawing; Terminus fonts (OFL 1.1).
- **Audio**: 44.1 kHz, 256-frame stereo Q15 blocks every 5.8 ms via `app_audio()`; MASTER→clip→UAC→DAC(-6 dB);
  external I2S codec; pitch = 32-bit phase accumulators.
- **I/O**: USB FS (MIDI class + UAC + optional CDC), TRS MIDI IN 31250 baud @2 kHz polling, 27 keys/14 buttons/
  7 encoders/MASTER pot via 74HC595-driven 11×6 matrix scanned at 10 kHz, 10-bit ADC (pot ch4, battery ch3).

### Recommended browser-run architecture

**Tier 1 (default):** per-app WebAssembly sim compiled from the *same* C sources via the OberVave pattern
(zig cc wasm32-freestanding + Binaryen Asyncify + AudioWorklet-as-clock over SubCore's host layer), produced by
our CI into `site/app/<id>/sim/` — this is what the Firmware Hub's majority of "play in browser" links actually
are (321/431 measured), and play.thefirmwarehub.com itself is just a central host shell for such per-project
wasms (264-entry library), *not* a chip emulator.
**Tier 2 (full-image runs):** deep-link/embed **fm1-emu** (MIT, 427★, actively maintained, JIT browser+native,
runs unmodified `.fwsc` incl. stock, documented `?package=&embed=1` cross-site hooks, CORS-friendly GitHub Pages
deployment) so any listed app — and any user-supplied package — runs *fully* in Chrome; optionally link
shcherbakov7's GPL-3.0 dual-core emulator (strongest stock-firmware compatibility evidence, but low maintenance:
last push 2026-10-09) as an alternative, linked rather than vendored.
**CI per app:** `.fwsc`+sha256 (existing spec) + Tier-1 sim bundle + optional emulator boot-check screenshot as
a release gate.

### Gaps we must fill ourselves

1. Port OberVave `web/sim/` (Asyncify shim, localStorage-backed blobs, panel renderer from `sim_fb`) onto
   SubCore's `tests/host.c` — the reference files are fetched and documented above (§2.3-A).
2. Catalog/schema fields for `sim` + `emulator` URLs and the fm1-emu `?package=` deep-link convention; publish
   `catalog.json` CORS-friendly (Pages already does) so fm1-emu's hub-catalogue follower can list our apps.
3. Toolchain integrity: record the observed pkgman tarball SHA-256 (`a1545cdd…647bd`, 26,027,508 B,
   2026-10-09 build) as the first-run pin per SPEC §7.3; cache toolchain + gitee SDK in CI.
4. Licensing hygiene for Tier 2: fm1-emu is MIT (safe to embed/vendor); shcherbakov7 is GPL-3.0 (link/iframe or
   clearly-marked vendored component only); TexasRADIO/aroum RE docs have **no license** (read-only reference);
   datasheets live only in the Apache-2.0 amitv87 SDK mirror — cite, don't redistribute binaries.
5. Minor discrepancy to resolve before reuse: simonjohansson/fm1-emulator license reports GPL-2.0 via API but the
   community wiki says GPL-3.0; verify in-repo before building on it.

### Issues encountered

- `thefirmwarehub.com/fm1/` 404s (catalogue lives at `/catalog.json`, page generator writes `fm1/index.html` per
  its header comment); resolved by fetching the root + catalog directly.
- gitee/zh-jieli/amitv87 endpoints verified reachable by HTTP status only (no bulk scraping attempted).
- The toolchain tarball was downloaded and inspected locally (26 MB, scratch dir) — its SHA-256 is recorded above
  for the BUILDING.md pin; no JieLi binaries were copied into any repo tree.
