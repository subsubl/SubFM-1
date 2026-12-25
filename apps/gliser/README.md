# GLISER Sound System

GLISER — Slovene for speedboat.

Press PLAY and a little internally-clocked tune starts to run. While it plays,
your speedboat crosses the water — one wake-cell per beat, and one cell faster
whenever the music gets busy. Press the keys and you join in: every note you
play pushes the boat along too. The music isn't backing the game. The music
*is* the game.

This is a proof-of-concept overlay for the [FM-1](https://github.com/subsubl/fm-1-subcore)
running SubCore firmware: a small instrument engine with a boat riding on its
transport. It exists to prove that an instrument and a game can share one
brain on this hardware — the machinery first, the polish later.

## What you can do

| Surface | What it does |
|---|---|
| **PLAY** | start / stop the tune (and with it, the crossing) |
| **Keys F3–G5** | play the lead line yourself — the boat feels every note |
| **KNOB 1** | tempo, 60–180 BPM |
| **KNOB 2** | sea state — how choppy the water looks |
| **KNOB 3** | the three patterns: HARBOR (calm), OPEN WATER (cruise), REGATTA (race) |
| **KNOB 4** | lead volume |
| **SELECT** (turn) | water colour skins |
| **ALGORITHM** (turn) | mute one lane at a time: kick, hat, bass, lead |
| **PRESETS** (turn) | session presets: CALM / RUN / REGATTA bundles |
| **OCT− / OCT+** | lead octave down / up |
| **GLO** | tap tempo |
| **HOME** | stop, bring the boat back to the dock — and remember your setup if you changed anything |
| **SAVE** | remember your setup: tempo, sea state, pattern, levels, colours and mutes come back the next time you power on |
| **REC** | arm the race clock — on REGATTA: a countdown, four bars of racing, and your best run saved as a ghost boat to race next time |
| **FX** | spray and wake on / off |
| **SEL** | HUD page: activity meter / about |
| **ENV** (hold) | the lead keeps ringing while you hold it |
| **MASTER** | volume (as always) |
| MIDI in | notes play like the keys; a DAW's clock and transport lead the boat |

A few buttons (LFO, EDIT, ARP, SEQ) deliberately do nothing in this
version — there is no editor, no arpeggiator, no sequencer editing and no
audio-take recording yet. They are listed with their reasons in
`TECHNICAL.md` so nothing is silently missing.

## Watching the coupling

The bottom strip shows an **activity meter**: it rises when more is sounding
and falls when the music thins out. Four little lamps mark the beats. When a
beat was busy, the word **BUSY +1** flashes — that beat moved the boat two
cells instead of one. Try it: switch to REGATTA and watch the meter; switch to
HARBOR and watch the boat slow to a crawl. Play a few keys mid-bar and see the
meter jump.

## Honesty corner

- This is version **0.1**, a proof of concept, shipped as **beta**. It proves
  the coupling machinery end-to-end; it is not yet a finished game or a
  finished instrument.
- **Your setup is remembered; your crossing is not.** Press SAVE (or dock with
  HOME after changing anything) and your tempo, sea state, pattern, levels,
  colours and mutes come back next power-on. The SAVE lamp glows while it
  waits for a quiet moment and flashes once it has truly stored them — it
  never writes over your music. What is NOT kept: the boat's position, your
  laps and the wake behind you — every power-on starts a fresh crossing from
  the dock, by design. The engineering story (and why saving waits for
  silence on this hardware) lives in `TECHNICAL.md`.
- The scene survey found no speedboat-themed app among the 583 FM-1 firmwares
  catalogued on 2026-12-24 (the nearest neighbour was SURF SLOOP, a surf game
  riding music waves). GLISER claims that empty lane with entirely original
  code and art — see `CREDITS.md`.
- Not affiliated with, or endorsed by, M-VAVE, Lumberton or any instrument
  maker named here; all marks belong to their owners.

## Building

From the repo root, with the SubCore submodule initialised:

    python3 tools/build_app.py gliser          # device build
    python3 tools/build_app.py gliser --host-tests   # host render (screen + WAV)

On a SubCore that carries the audio-guarantee gates, declare the overlay so
the build is judged as GLISER itself, not as the reference engine:

    FM1_OVERLAY=gliser python3 tools/build_app.py gliser

Details, numbers and the engineering story live in `TECHNICAL.md`.
