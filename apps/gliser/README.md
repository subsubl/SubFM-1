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
| **KNOB 2** | sea state — how choppy the water looks (and, since this version, how thick the grainy texture under the music gets: calm water sprinkles, choppy water crackles) |
| **KNOB 3** | the three patterns: HARBOR (calm), OPEN WATER (cruise), REGATTA (race) — and each one now carries its own little shelf of alternate readings (see below) |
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
| **SEL** | HUD page: activity meter / crossing log / about — turn cycles forward through all three |
| **ENV** (hold) | the lead keeps ringing while you hold it |
| **LFO** | gentle motion on demand: tap once and the lead line sways with vibrato while the whole mix breathes with a soft pulse; tap again to let it rest. Its rate follows your tempo — and its switch lives for the current power-on only |
| **ARP** | the squalling acid line: tap once and a snaking, filter-swept bass melody weaves over the groove — its length and character follow the water you're sailing (calm harbor lines loop evenly, open water wanders against the bar, regatta drives hard); slides glide from note to note without re-attacking, and the hi-hats poke accents into it. Tap again to let it rest. Like the other switches, it lives for the current power-on only |
| **SEQ** | the deep sustaining bed: tap once and a warm, slowly-breathing drone settles under the groove — three voices a hair apart plus a sub you feel more than hear, its filter swelling every few bars and the kick opening it with every hit; its note and colour follow the water you're sailing. Tap again to let it fade. Like the other switches, it lives for the current power-on only |
| **EDIT** | the workbench: each tap applies the next tweak in a fixed cycle — slide every lane's notes one beat around the bar, play the bar backwards, tune the bass and lead notes up to a semitone sharper or flatter, stamp a little drum fill into the last beat, or hand everything back. A star after the pattern name on the tempo line shows the bench holding your edit; switching pattern, preset or docking puts it down |
| **MASTER** | volume (as always) |
| MIDI in | notes play like the keys; a DAW's clock and transport lead the boat |

Every button on the board now carries a real job — the
last held-over switch (SEQ) became the sustaining bed in
this version. Step-by-step sequencer editing is still
ahead of the boat, and the exclusions that remain (no
per-step grid, no MIDI learn) are listed with their
reasons in `TECHNICAL.md` so nothing is silently missing.

## Watching the coupling

The bottom strip shows an **activity meter**: it rises when more is sounding
and falls when the music thins out. Four little lamps mark the beats. When a
beat is packed with notes, the boat takes off — the word **SPRINT +1**
flashes and that beat moves the boat two cells instead of one. Try it: switch
to REGATTA and watch the meter; switch to HARBOR and watch the boat slow to a
crawl. Play a few keys mid-bar and see the meter jump.

## Under the music

Two quiet additions shape how GLISER sounds, both studied from the
HYP-1 instrument family and rebuilt here as entirely original code (see
`CREDITS.md`):

- **A grainy bed under the tune.** A soft texture of noise grains — white,
  pink, brown and occasional crackle pops — rides beneath the lanes. The
  kick drum gently ducks it so the groove still punches through, and KNOB 2
  (sea state) decides how much: flat calm leaves sparse sprinkles, heavy
  chop thickens it into crackle. Dock the transport and the bed fades to
  true silence, never a hiss left running.
- **The harmony drifts.** Every couple of bars or so, the backing bass and
  lead lines step to a nearby register — sometimes they hold still, sometimes
  they wander up or down a few semitones — so the loop keeps breathing
  instead of repeating in place. The drums never move ("the floor stays"),
  and anything YOU play is never transposed: your notes come out exactly as
  you played them. Because only the pitches shift and the rhythm never does,
  your racing scores and ghost runs are unaffected by the drift.

These are listening choices for this version; the engineering story, bounds
proofs and witness numbers live in `TECHNICAL.md` section 16.

## A tune that keeps a few readings

Each of the three patterns now carries a small **shelf of alternate
readings** — same frame, different phrasing. The first reading on every shelf
is the classic one you know; the others rearrange which notes land where
while keeping the beat-for-beat amount of music identical, so the boat, the
meters and your race scores behave exactly as before no matter which reading
sounds. As you play, the tune slowly **turns its own pages**: after a few
bars of running, busy passages charge a little heat and quiet ones trickle it,
and when enough builds up the current pattern slides to its next reading on
the shelf — then the charge starts over. Racing holds the turn still (the
groove you raced on is the groove you chose), and so does the workbench below.
A deeper reading unlocks on merit: reach the Gold Wake threshold (best race
score 20) and each pattern's third, earned reading joins the rotation. All of
this lives for the current power-on only — every visit starts back on the
classic readings, and `TECHNICAL.md` section 18 explains why nothing here is
saved.

The **workbench** (EDIT) is the hands-on half of the same idea: tap it and
the sounding groove gets one contained workshop tweak per tap, cycling through
shift / backwards / retune / drum-fill / hand-it-back. It edits a private copy
that never touches your saved setup, your ghost runs or the race clock — while
a race is armed or running the bench simply refuses, because records are made
of registered grooves. The engineering story, the refusal laws and the schema
verdict live in `TECHNICAL.md` section 18.

## Racing on REGATTA

Turn **KNOB 3** to REGATTA and tap **REC**: the countdown rides the music's own
bars, and four bars later you cross the finish. Here the water has opinions —
a steady groove keeps it flat, but pile extra notes into one beat and the
whitewater stirs: you gain a burst of speed, and every stir costs you points at
the finish. Play clean, or play fast and take the chop; the music decides how
hard the water is.

Finish a race and your run is kept as a **ghost boat**. Race again on the same
setup and your former self is out there on the water, replaying your best run
note for note — always the same replay, because it is rebuilt from what you
actually played, never from a clock. The HUD carries your **BEST** score, and
a fresh record flashes **NEW BEST** across the sea. Stop mid-race, change the
pattern, or tap REC again and the attempt simply doesn't count — nothing
half-finished is ever stored.

## Keeping score

Turn **SEL** to the middle page — the **crossing log** — and the numbers of
your current visit are there in plain figures: how far the boat has travelled
(wake-cells crossed), the beats it has survived, the longest **chain** you've
strung together through busy passages (every packed beat links the chain; a
whitewater-packed beat links it twice; let the music rest and the chain starts
over — the log also keeps the longest chain of the session), how many races
you've finished, and how your latest finish compares with your **personal
best** (first finish ever says FIRST; a later finish below your best shows the
signed gap, so you always know exactly what the water cost you). Underneath,
the **records board**: the standing best score you've ever posted, on which
pattern, beside two little lamps.

Those lamps are your **earned gear**, and the economy is deliberately simple
and honest — no timers, no randomness, nothing for sale:

- **Gold wake** — once your best race score reaches 20, the foam trailing the
  boat turns gold while you cross.
- **Night livery** — reach 32, the maximum a clean four-bar regatta can score
  (busy-but-flat water, every beat, zero whitewater stirs), and your boat
  changes into its night colours: dark hull, warm deck, pale sail. It is the
  perfect-four-bars certificate, worn on the water.

Gear, once earned, is yours for good — it stands with your saved best runs and
comes back every power-on. The thresholds are fixed facts about racing well,
not moving targets.

## Feeling the motion

Tap **LFO** and the tune starts to breathe: the lead line picks up a gentle
sway (vibrato) while the whole mix pulses softly together (tremolo), at a
rate that follows your tempo — two sways per beat, so faster music shakes
faster. The little LFO lamp beside the tempo readout shows when it is awake;
tap LFO again and everything settles back to still. What the LFO does is not
remembered between power-ons — this version keeps it a moment-by-moment
choice, and the reasoning (including why saving it waits for a later schema
decision) lives in `TECHNICAL.md`.

## Honesty corner

- This is version **0.2**, a proof of concept, shipped as **beta** — not yet hardware-bench-verified. It proves the coupling machinery end-to-end, now with ghost-boat racing over remembered best runs, a generative sound layer (grain textures, drifting chords, LFO motion), scorekeeping with derived unlocks, and editable pattern shelves — it is not yet a finished game or a finished instrument.
- **Your setup and your best runs are remembered.** Press SAVE (or dock with
  HOME after changing anything) and your tempo, sea state, pattern, levels,
  colours and mutes come back next power-on — and your best REGATTA runs come
  back as ghost boats. The SAVE lamp glows while it waits for a quiet moment
  and flashes once it has truly stored them — it never writes over your music.
  What is NOT kept: your position mid-crossing, your laps and the wake behind
  you — every power-on starts a fresh crossing from the dock, by design — and
  the LFO's engage switch rests too (tap it again each visit; a deliberate
  choice for this version, reasoned in `TECHNICAL.md`). Which reading each
  pattern is currently on, and anything the workbench holds, live for the
  power-on only as well: every visit begins back on the classic readings with
  an empty bench, so what you saved never depends on what you edited — though
  an earned gear reading stays earned, exactly like the lamps it comes from.
  The crossing log's
  session figures live and die with the visit the same way: docking with HOME
  resets them alongside the boat, while your best runs and any earned gear
  stand firm. The engineering story
  (and why saving waits for silence on this hardware) lives in `TECHNICAL.md`.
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

## Sound (VP wave, stage 1 + 1C corrections)

The drums are no longer beeps: the kick sweeps from five-to-eight times its note
down to the note with a click transient, tube-style drive and a sub rumble tail
(slow envelope minus fast one), and every hit ducks the tonal bus for about three
sixteenths -- sidechain, the way the good records do it. The hats are four square
waves at the classic 808's inharmonic ratios plus noise through a high-pass, so
they hiss and snap instead of blipping. Each water slot carries its own kit
flavor: HARBOR rolls round (House), OPEN WATER drives (Techno), REGATTA grinds
(Hard, a little crushed). Sea state feeds the kick's drive -- choppy water bites
harder. Listen for it against the paired renders in the sound-parity artifacts
directory; the boat still crosses one wake cell per beat, exactly as before.

After your ear verdict on the first pair of renders, the correction pass moved
the kick down an octave to where the reference piece keeps it (deep A1 thump
instead of the higher knock), matched the volume of both sides within a few
tenths of a decibel so you are comparing tone and not loudness, and gave the
sub tail room to swell into the drive exactly like the reference does. Every
pattern keeps its exact rhythm -- only the pitch home and the levels changed.
