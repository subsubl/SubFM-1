# TWOOP

Two-operator FM, eight voices — the smallest thing that makes FM on an FM-1.
A carrier sine modulated by another sine, eight at a time, the last note over
poly. Built on SubCore ([fm-1-subcore](https://github.com/subsubl/fm-1-subcore),
pinned tag `subcore-v0.1`); engine migrated verbatim from SubCore's reference
`dinghy.c` (TWOOP v0.1) per SPEC §5.4.

Package identity family: **FM-1_65x** (dev `FM-1_650`; releases 0.1..0.9 map to
`FM-1_651`..`FM-1_659`) — claimed in [`docs/IDENTITIES.md`](../../docs/IDENTITIES.md)
after the scripted collision check against the live Firmware Hub catalog (the
original `FM-1_940` plan collided with sloopDX/Bytemania claims).

## Controls

| Control | Action |
| --- | --- |
| KEYS | the twelve white keys play do re mi fa sol la si do ... (as on the emulator), MIDI 36 up from there; a key takes the next voice slot, eight in rotation |
| KNOB 1 | operator ratio: 0.25x .. 2x of the carrier (five steps) |
| KNOB 2 | FM depth: 0.03 .. 0.25 of a cycle, the modulator's peak swing |
| KNOB 3 | decay / brightness: 3 s down to 0.3 s, and the sustain level that follows |
| KNOB 4 | volume |
| HOME | every voice fades out over 4 s, then silence; a key starts the sound again |
| MASTER | the platform's master volume, as always |

Nothing is kept between power-offs (v0.1 has no settings; the knobs restart
gentle, KNOB 4 at 100/127). Integer-only engine; the FM tables live in
`acid_tables.h` (SubCore) and in the engine itself.

## Screen

![TWOOP screen render](screen.png)

Host-rendered at t=8500 ms by `tools/build_app.py twoop --host-tests` (native
render of the same engine the device runs; `scripts/hello.txt` is the acceptance
script). Source of record: `build/host/twoop/` after a local build.

## Build & install

    python3 tools/build_app.py twoop                 # dev  -> build/twoop.fwsc
    python3 tools/build_app.py twoop --release 0.1   # rel  -> build/twoop-0.1.fwsc (FM-1_651)
    python3 tools/build_app.py twoop --host-tests    # + WAV & screen PNGs, no hardware

Install via the SubFM-1 web flasher (Chrome/Edge desktop) or the vendored
desktop installer `tools/fm1_install.py`. **Back up your device first**
(`docs/RESCUE.md`); verify the SHA-256 against the catalog before flashing.

## Status & licensing

`channel: beta` — host-render-tested in CI; **not yet bench-verified on real
hardware** (owner hardware window, HANDOFF Q1). GPL-3.0-only, built on SubCore,
inheriting the Felucca → SLOOP → Dinghy lineage; full credits in
[`LICENSING.md`](../../LICENSING.md) and the `credits` field of `app.json`.
Engine/logo/script provenance (source files + sha256 at migration time) is
recorded in `app.json._provenance`. Logo: TWOOP's own mark (two operators, two
circles) from the SubCore assets — not the designburg signet.

TWOOP is not made or endorsed by M-VAVE. "M-VAVE", "FM-1" are their marks.