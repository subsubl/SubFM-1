# SUBTEST — a check-up for your subwoofer

![SUBTEST running a 60 Hz tone: the big frequency readout, the level fader, and two
speaker cabinets whose cones swing with the sound](docs/screens/hero-main.png)

Somebody has to tell you the truth about your subwoofer. SUBTEST does it — on the
[M-VAVE FM-1](https://github.com/subsubl/SubFM-1), the little synth/workspace box that
already lives under your cables. Plug it into your system, press **PLAY**, and listen to
what your low end is *actually* doing: where it gets loud, where it disappears, where it
stops pretending, and whether the cone is moving the way your wiring says it should.

It is a measuring instrument that happens to make sound. Nothing here is magic numbers
from a PDF — every claim in this README was measured on real renders of this exact
firmware (the engineering details, and the receipts, live in
[`TECHNICAL.md`](TECHNICAL.md)).

## What it does for you

- **Find your sub's limits.** Walk a pure sine up and down from 20 Hz to 200 Hz and hear
  exactly where your speaker stops keeping up — ported boxes go floppy, sealed ones go
  polite, and both tell you the truth at the right volume.
- **Check polarity.** The burst mode fires isolated cycles with a guaranteed absolute
  reference: **the first half-cycle is always positive**. Flip the speaker wires on one
  driver and listen for the difference — that's the whole point of absolute polarity.
- **Tune the room.** Sweep slowly through the band and listen for the frequency where the
  room doubles up on itself. Park the tone there, walk the room, clap, listen — the room
  answers.
- **Hear honest distortion.** The two-tone probe plays a calm low tone together with a
  fixed 7 kHz partner at a fixed 4:1 balance. Any rasp, buzz or grit you hear between them
  is coming from *your* speaker — the instrument's own chain is measured clean far below
  anything your ear could catch in this band.

![The burst mode caught mid-pulse: rings expanding over both cones as the first isolated
cycle hits](docs/screens/burst-pulse.png)

## The five voices

| Voice (KNOB 3) | What you hear | What you're doing |
|---|---|---|
| **SINE** | One pure frequency, 20–200 Hz | Finding fundamentals, checking rumble vs. punch, setting levels |
| **SWEEP** | A slow climb across the whole band (1–19 s) | Hearing resonances, node points and room modes unfold |
| **BURST** | A few isolated cycles, then silence — or flip on **PULSE** (menu) for a repeating ~1.5 thumps-per-second train you can feel from across the room | Polarity, transient honesty, "does it stop when it should stop?" |
| **NOISE** | Soft wideband hush, corner 30 Hz–3 kHz — in two colours: **WHITE-ISH** (default) or **TRUE PINK** (menu → NOISE page → COLOUR) | Filling the spectrum evenly; listening for the one spot where the room (or the driver) dominates. Pink is the classic calibration colour: more energy down low, like real music and real rooms |
| **IMD** | Low tone + 7 kHz partner, fixed balance | Letting intermodulation products reveal strain and grit |

*(About those colours — honesty first. WHITE-ISH is the original deliberate approximation:
one gentle filter over randomness, not a textbook 1/f. TRUE PINK is the upgrade: a
sixteen-step random walk that measures at about −4 dB per octave below the corner —
properly low-heavy, close to the −3 dB/oct class without pretending to be laboratory-grade.
Both are labelled on the screen, both land at the same listening level so the LEVEL knob
means the same thing either way, and switching while noise plays glides through silence —
never a click. The measured numbers live in TECHNICAL.md.)*

## Quick start

1. USB from the FM-1 to your interface or amp input (the FM-1 shows up as a plain USB
   audio device — no drivers, nothing to install on the computer side).
2. Install SUBTEST from the [SubFM-1 site](https://subsubl.github.io/SubFM-1/) (or flash
   the package with the desktop installer — links on the site's app page).
3. Press **PLAY**. You're at 60.4 Hz, a sensible −10 dB, waiting politely.
4. Turn **KNOB 1** to find your frequency. Watch the two little speakers.

![The full menu opened on its TONE page: the LEVEL row selected, the fine-trim row below,
and a hint line under them](docs/screens/menu-tone.png)

## Controls — what each one does here

**While you're playing** (the default layer — the instrument behaves exactly like a test
set should: no surprises, no menus in the way):

| Control | Does |
|---|---|
| **KNOB 1** | Frequency — 20.0 to 200.0 Hz, log-spaced so every detent feels like the same musical step |
| **KNOB 2** | Level — −48 to 0 dB, calibrated: the number on screen means the same output in every voice |
| **KNOB 3** | The voice — SINE / SWEEP / BURST / NOISE / IMD |
| **KNOB 4** | Whatever the current voice needs: fine tune (±50 cents) for SINE & IMD, sweep duration for SWEEP, cycle count for BURST, bandwidth for NOISE — and NOISE now offers band presets (Full / Woofer / Deep / Crossover) that land the useful edges for you; your trim always stays put |
| **White keys** | Nudge the frequency in semitones (each key pulls down or pushes up from the middle of the keyboard; the nudge sticks until you fade out with HOME) |
| **Top-octave keys** | The highest octave drops you straight onto the points subs are usually checked at — 20, 40, 80, 120 and 200 Hz — so you can land on a test frequency without counting clicks; the last two tips its fine tune up or down |
| **PLAY** | Start / stop. Stops are musical — everything fades to true silence, never cut off. And during a sweep it does something new: press it mid-climb and the sweep **holds right there**, ringing at the exact frequency where your box complained, so you can study the spot; press again and the climb carries on from precisely where it stopped |
| **HOME** | Fade to silence (about a second, gently) and reset the key nudge |
| **SEL** | Open or close the menu — your music keeps playing underneath, always |
| **OCT − / OCT +** | Jump straight to the bottom (20 Hz) or top (200 Hz) of the band in one press |
| **EDIT** | Open the settings page for whichever voice is sounding right now — no hunting through menus |
| **GLO** | Light the panel labels so you can read the controls in a dark room or behind the rack |
| **ARP** | A gentle arpeggio walks the ladder frequencies for you — hands-free practice listening, one step at a time, until you press it again |
| **SEQ** | The guided descent: 120 → 80 → 60 → 40 → 30 → 20 Hz, pausing at each step while you listen, the panel light tracing along; it rests on the bottom note until you take over |
| **SAVE** | Write your current setup to memory so it's exactly there next time you power on |
| **MASTER** | Still the MASTER knob. Some habits are sacred |

**Inside the menu** (SEL toggles it; sound never stops for it):

| Control | Does |
|---|---|
| **KNOB 1** | Move the cursor between rows |
| **KNOB 2** | Change the selected row — every tiny turn moves it one step |
| **KNOB 3 / KNOB 4** | Page forward / page back through the pages |
| **PLAY / HOME / keys** | Keep working exactly as above — the menu is a layer, not a cage |

The pages: **MAIN** (the monitoring screen — readout and speakers), **TONE**, **SWEEP**,
**BURST**, **NOISE**, **IMD** (one editing page per voice, with the numbers spelled out),
**DISPLAY** (animation, backdrop, colours), **INFO** (who made this, which licence, and
the identity string to quote when you ask for help) — plus the working guides **POLARITY**,
**PHASE**, **CALIB**, **CRAWL**, the **ROOM** calculator, the **CTA** packet bench, the
**ALIGN** phase tool, the **VOLTS** estimate readout, the **SOAK** endurance runner, the
**REW** measurement-sweep bench, and the **XOV** crossover sandbox (all below).

**ROOM — what does my room want?** Dial your listening room's length, width and height
(one detent = five centimetres, two to ten metres) and the page answers with the three
axial modes those walls support — the fundamental resonance of each dimension, sound
travelling 343 m/s — alongside each mode's wavelength and its quarter-wave cancellation
distance (where a second source lands anti-phase if you must null one out). When a mode
sits within ten percent of one of the instrument's own key tones (20/40/80/120/200 Hz),
that row lights amber with a solid dot: that's the frequency you can tap right now to
feel the room answer. It's arithmetic, not magic and not a measurement — the room always
has more modes than three; these are the ones the straight walls own. Nothing here makes
a sound, so you can browse it mid-session with total silence.

**SUB — feel the room before you hear it.** Some problems live below the bottom of the
audible band: a woofer that isn't centered, a surround that whispers, a port that chuffs.
The SUB page sends a slow tone from 1 to 15 Hz — frequencies you feel in your chest and
see in the cone rather than hear — and lets you pick a smooth sine or a triangle. Two
protections are built in and NOT adjustable upward: the level is hard-capped at −24 dB
(the row says so, on the page, always), and the arm switches itself OFF whenever the
instrument loses power, so a forgotten setting can never come screaming back. The page
carries its own safety text: cone straight at rest with no rubbing, listen for leak at
the slowest speeds, and port chuff should fade as you climb past 10 Hz. If anything
rides or rubs — stop. The instrument's note strip says exactly that, because the first
instruction of any mechanical test is knowing when to quit.

**ALIGN — line your sub up with the mains by ear and eye.** Two voices leave the
instrument: one stays put, the other is the same sound shifted in time and nudged in
phase against it. Turn OFFSET to slide that nudge through a full circle, one degree at
a time; turn DELAY to push the moving voice out by whole samples, up to fifty
milliseconds, and the page shows the same distance three ways — milliseconds, metres,
feet — because sound travels 343 metres a second and you may know your furniture better
than you know time. Below them runs a bar: it starts full when the two voices agree and
flattens as they cancel. Hunt the flattest spot — that is where the bass disappears at
your listening seat, and wherever the sound comes back strongest after you move the bar
is where your sub belongs. Both dials return to zero when the power goes off, so the
instrument always wakes up honest. The two voices never fight over level or tone: it is
the same programme twice, one of them simply arriving later.

**CTA — eleven short bursts at the classic test frequencies.** Pick one of the eleven
familiar low-frequency tones (20 through 200 Hz) and the instrument plays it as a short
burst — about six and a half cycles, each burst wrapped so its edges swell in and fade
out to true silence — then rests, then the next burst. Set how long the rest lasts:
back-to-back if you want a continuous texture, or pauses up to eight hundred milliseconds
if you're checking how fast a room settles between hits. Choosing a tone also points the
tuning knob at exactly that frequency and moves the voice to the burst page, so one turn
is all it takes; backing out leaves your knobs where you left them. It's a study set for
getting a feel — the page says plainly that it isn't a certification lab — and like the
other guide settings it lives only until the power goes off, so nothing surprising ever
comes back on its own.

**VOLTS — how loud is it, really?** Decibels are relative; volts are the thing your
speaker actually sees. The VOLTS page gives you both, side by side: the exact level
number you commanded, and an estimate of the terminal voltage, in volts. It works by
trust, once: play the 50 Hz reference tone at full level, put a multimeter on your
speaker terminals, read the voltage, and type that number into the CAL row (one step per
detent, up to 60.0 V). From then on the ESTIMATE row scales your calibration by the level
you're commanding — turn the level down and the estimate follows, honestly, because the
two numbers are linked by your own measurement, not by a guess. Until you've entered a
calibration the estimate refuses to invent one: it says UNCAL, and means it. Two honest
limits, printed where you can see them: the estimate describes the level you COMMANDED,
not an oscilloscope trace of every transient — and the AC TRIM row, when you switch it on,
applies a model of what happens to very low frequencies below 20 Hz through a coupling
network. That curve is an approximation of a typical corner, not a measurement of your
particular system; while the trim is on, the note strip says so. Your meter always wins.

**SOAK — let it run itself.** Some checks are about endurance, not instant reads: does
the box stay composed over twenty minutes, how does it sound after it's warm? The SOAK
page arms a machine that runs stimulus cycles for you — twenty seconds of tone, then a
ten-second programmed rest, then the next cycle, around the clock until you act. Pick
the program first (LADDER walks the classic drop ladder 120→80→60→40→30→20 Hz and back;
NOISE sweeps the four band presets; MIXED alternates them cycle by cycle), then turn the
ARM row on. The screen counts each phase down for you, ticks the completed cycles, and
says plainly what the rhythm is while it runs. The rests are the feature, not a pause in
it: they give the driver a break and keep an unattended session gentle. Two habits are
built in for safety. First, any hand beats the machine — touch a key, turn the frequency
or voice knob, press PLAY or HOME, or arm ARP/SEQ, and the soak yields instantly, with
your edit applied on top; nothing ever fights you for the knobs. Second, power loss comes
back OFF: the program choice is remembered, but a running session never resumes by
itself after a reboot — a loud automation must be asked for, every time. On battery
planning [E]: at the default gentle level expect hours of runtime on a full charge of
the kind of pack this class of device carries (~2000 mAh-class); long unattended
sessions are fine, but the honest number depends on your level and your speaker's draw,
so treat any figure you hear elsewhere as an estimate until your own meter says
otherwise. ([E] marks planning estimates, not measurements — same honesty rule as the
VOLTS page.)

**REW — hand the timing to the software you trust.** Some jobs want a real analyzer:
walk the band from low to high and let your room-correction software draw the curve.
Arm the REW page and the instrument plays one smooth logarithmic sweep, 20 to 200 Hz
over four seconds, exactly once — through the right channel only. Your left channel
keeps sounding whatever you had running, completely untouched: we didn't just promise
that, we proved it by recording the same performance twice — once with the sweep armed,
once never armed — and showing the two left channels match sample for sample, every
sample. An honest word about this page's niche: without an external analysis workflow
(a calibrated microphone and room software beside you), it's a fancy tone exercise —
it earns its keep exactly when you have that workflow, and stays quiet about anything
else. The screen answers while it works: the ARM row takes the command (turn the adjust
knob up to arm it, back down to stop — any hand beats the machine, instantly), STATE
moves RUNNING → DONE on its own, PROG counts up and never lies (it settles at 100% the
moment the sweep finishes), and SPAN prints the band. While sound sweeps, the note
strip says plainly *SWEEPING RIGHT CHANNEL* — you always know which side is working.
Power loss comes back OFF: a one-shot measurement burst is something you ask for, every
time. And the panel lamps stay their honest monochrome selves — brightness and motion
only, never a colour they can't make.

**XOV — shape the bass instead of measuring it.** Every other page here listens; this one
*plays*. Arm the XOV page and the two outputs split into a classic crossover pair: the
left speaker keeps the lows and rolls off the highs, the right does the opposite, and the
two curves complement each other across the corner you choose — 40 to 200 Hz, six spots,
one detent per step. Three filter families to pick from (LR12 for a gentle single-stage
slope, LR24 for the steep house classic, BW12 for a mid slope), and the page prints its
own rule so you never have to remember it: LP LEFT - HP RIGHT. Changes land smoothly,
never mid-cycle — flip the family or walk the corner while a tone plays and the swap
rides the zero crossing, the same no-click discipline as everything else here. While it's
arming, the note strip says FILTERING BOTH LEGS, so you always know the sound you hear is
the shaped one. Same honesty law as the rest of the working pages: power loss comes back
OFF — a shaper is something you ask for, every time — and the numbers you hear are the
numbers the offline design tables promise, because the instrument runs the published
integer coefficients, nothing guessed at run time. An honest word on the niche: this page
is for *shaping by ear* — pairing it with an external analyzer turns it into a genuine
crossover workbench, and on its own it's still a very good way to hear what a corner
frequency does to a room.

Under the speaker pair on the MAIN screen sits a small live gauge that changes meaning
with the voice you're playing: where you are in the 20–200 Hz band (SINE), how far the
sweep has travelled (SWEEP), how many cycles of the burst have gone by (BURST), where
the noise corner sits between 30 Hz and 3 kHz (NOISE) — or the probe's fixed 4:1 balance
drawn as two bars, because a measurement you can't see is a measurement you can't trust
(IMD). One gauge, always answering *what is happening right now*.

The panel lights answer back, too: the run lamp pulses harder as you raise the level, a light
walks across the keys while a sweep crosses the band, and the menu key glows softly while the
menu is open. The FM-1's panel lamps are simple monochrome lights rather than colour ones, so
every cue is brightness and motion — honest about what's sounding, never a rainbow it can't
actually make.

Backdrops and colours are taste settings, made on the DISPLAY page: subtle by default,
with an opt-in dusk sky and the round sun with its widening bands behind the duo (or a
grid horizon), plus three accessibility palettes (grey / mono / paper) for different eyes
and rooms:

![Backdrops are opt-in: the dusk sky with the round sun and its widening bands behind the
duo, chosen in the DISPLAY menu](docs/screens/backdrop-dusk-sun.png)

![The IMD page: F1 follows the frequency knob, fine trim beneath, and two rows that are
fixed by design — the probe's ratio and partner tone](docs/screens/menu-imd.png)

Two things worth knowing about the menu:

- **It remembers your setup between sessions.** Your knobs, the page you were on, and your
  display choices (animation, backdrop, colours) come back exactly as you left them the next
  time you power on. Press **SAVE** any time to write your current setup to memory by hand.
  And if a saved setup ever can't be read, the instrument tells you so plainly on the INFO page
  and starts from its gentle defaults rather than guessing — it never pretends to remember
  something it didn't. Power-on is always silent: what comes back is your setup, never sound —
  the engine waits for your PLAY, every single boot.
- **A ceiling you set once protects your driver.** The TONE page now carries a CEILING row:
  pick the loudest you ever want out of this instrument (OFF, or a step anywhere between
  −3 and −30 dB under full scale) and no knob twist, preset, or mode can push past it — the
  level eases down to meet the limit, never snaps. It's the guard for fragile drivers: set it
  low while you're learning a new sub, raise it when you trust the box.
- **Some rows refuse to move, on purpose.** On the IMD page, RATIO and F2 wear a "(FIXED)"
  badge. The probe is only a probe if its balance never changes — a variable ratio would
  hide exactly the strain you came to hear.

## Playing from the listening position

If your computer or pedalboard speaks MIDI, SUBTEST answers over **USB** or the
**3.5 mm TRS MIDI input** — either wire, same behaviour. There is no wireless on
this instrument, by design. Every remote job does exactly what the matching panel
control does, with the same smooth fades; nothing ever jumps.

| From your controller | What it does here |
| --- | --- |
| Any note (velocity > 0) | Plays that pitch, folded into the sub range, and starts the tone |
| Volume slider (controller 7) | Output level, eased in — the same glide as the LEVEL knob |
| Controller 20 / 21 | Step the frequency down / up, one click per message |
| Controller 22 | Flip polarity (phase) — tap once to flip, again to flip back |
| Controller 23 (64–127) | Instant quiet; (0–63) brings the tone back at the same pitch and level |
| Controller 24 | Jump the screen to that menu page — the sound never stops |

Anything else your controller sends is ignored, so a stranger's gear can't scramble
your settings by accident. The screen keeps showing what the PANEL says; if you then
touch a knob, the panel wins and the remote override steps aside.

## Choosing how the keys behave

Under **DISPLAY → KEYMAP** the panel keys can work three ways — pick one and it is
remembered for next time:

- **Anchors** (the factory way): low keys pull the tone down, high keys push it up,
  one press at a time — the way this instrument has always behaved.
- **ISO bands**: every key jumps straight to a standard one-third-octave centre,
  16 Hz to 250 Hz, so you can land exactly on the bands your analyser shows. The
  two centres outside this instrument's voice (16 and 250 Hz) rest at its edges —
  the screen tells you so while this mode is chosen.
- **Chromatic notes**: every key plays one fixed sub-bass note, from C0 up to D2 —
  walk the keys to find the notes that make your room ring. The four lowest notes
  rest at the bottom of the range; the screen says so too.

While a relayout mode is active, the keys beneath your fingers light up, and the
dim companion light shows which neighbours share the band you're hunting in.

## The two little speakers

They're not decoration — they're a picture of the sound, drawn in three languages at once
(size, colour and light), so you can read the energy from across the room:

- **Mass**: the cone disc itself grows with level — small and dormant at silence, filling
  the cabinet at full out. Louder means visibly bigger cone.
- **Colour**: the disc warms toward magenta and the centre cap heats toward orange as the
  level climbs; at rest everything cools back to grey-lavender.
- **Light**: an orange rim ignites around the driver above a moderate level and brightens
  further when you push it — a glow you can see without looking away from your bass.

The same scene at three levels of drive (silence → moderate → full):

![Idle hold: silence before the first trigger — cones settled small and cool, the meter shows
its dim hold tint (it carries the SETTING, not activity), the status lamp dark](docs/screens/react-1-idle.png)

![Moderate (-5.7 dB): deeper disc, warmed magenta fill, first orange rim, heating cap](docs/screens/react-3-mid.png)

![Full (0 dB): maximum disc mass, saturated fill, bright rim + halo — unambiguous energy](docs/screens/react-4-full.png)

Two more things they do:

- A burst hits → a thick ring punches outward past the cabinet edges and fades as it
  expands. That flash *is* the onset, and the expansion-you-see is the decay of the hit.
- Silence → the cones settle, and keep a slow, barely-there breathe so the pair never
  looks dead.

Prefer still pictures? The DISPLAY menu has an **ANIMATION** switch — turning it off
freezes every movement into a complete, static composition (same information, no motion).
Accessibility palettes (grey / mono / paper) live on the same page.

![After a fade-out: cones fully settled at rest, the readout back at the untrimmed
default, ready for the next test](docs/screens/settled-breath.png)

And the big frequency readout is alive too: when you nudge the pitch, the digits roll like
an airport flip-board and land together. Mid-flight and landed:

![Rolling digits caught mid-roll — places staggered, old digits exiting upward](docs/screens/roll-midflight.png)

*(The full gallery lives in [`docs/screens/`](docs/screens/) — thirty-one renders covering
every menu page (including the VOLTS estimate readout, the SOAK endurance runner, the REW
measurement bench and the XOV crossover sandbox), both opt-in backdrops, the accessibility
palette, the animation-off equivalence and the six-frame speaker proof sequence above.
Every number quoted anywhere in this project is re-measurable from the committed files
with `scripts/pxaudit.py`.)*

## The guided check-ups

Four new pages walk you through the jobs subwoofer owners actually hire a tester for —
plain steps, honest limits, no mystique:

- **Polarity.** Set your tone at the crossover region, open POLARITY, and flip the one
  control mid-tone. The change is smooth — never a click — so you're hearing the wires,
  not the instrument. Swap one driver's leads and listen for which way sounds fuller.
  Prefer to feel it? The BURST voice has a **PULSE** switch (menu → BURST page): it turns
  the burst into a repeating thump about once every two-thirds of a second — each thump
  always starts by pushing the cone OUT first, so a flipped wire announces itself as a
  noticeably different punch. Fast rise, slow fall, true silence between hits; it keeps
  going until you stop it, and HOME fades it out gently like everything else.
- **Phase alignment.** Same tone, same flip control (POLARITY and PHASE share one
  setting, so the two pages can never disagree). Rock the setting while the music plays
  and keep whichever position sounds fullest — that's the alignment, found by ear.
- **Calibration, minus the laboratory.** Step-by-step procedures live on CALIB: mains
  hum first at a gentle reference level, then seat yourself and trim the sub. Honest
  framing, always: SUBTEST is the precision sound source — your phone's meter app
  finishes the measurement. It never claims to measure its own output.
- **Crawl.** The sub-placement crawl, written down: you are the microphone tonight.
  Move low, move slow, listen where the bass lives.

While a sweep runs, the screen also shows **what we send** — a live bar picture of the
signal leaving the instrument. It describes the output, not your room; the room is
still yours to discover by ear (and the CALIB page's little math cheat-sheet — half a
millisecond is about seventeen centimetres of sound travel — helps place the delay).

Mode-hunting help appears where it matters: when a narrow boom parks itself somewhere
in the forties-to-nineties, the TONE page tells you what that usually means and where
to walk next. And a quiet word on care: drivers appreciate rest — the INFO page keeps
a duty advisory on screen at all times. Warnings here are honest, not scary.

![The polarity check-up page: tone parked at the crossover, one control, no mystery](docs/screens/menu-polarity.png)

## An honest few notes

- This is **beta** software on real hardware-you-brings-your-own. The sound path is
  measured and reproducible (every render's fingerprint is in TECHNICAL.md); the last mile
  — knob feel on *your* unit, your room, your ears — is yours to verify. That's sort of the
  product.
- The tone generator is quiet enough that what you hear from it is your speaker's story,
  not the instrument's. Both noise colours are labelled by method on purpose (see above).
- USB-MIDI triggering exists and is marked **experimental** — plug a keyboard in if you
  like, but nothing depends on it.
- SUBTEST is a community project, not affiliated with M-VAVE; "FM-1" refers to compatible
  hardware. Free under **GPL-3.0** — share it like you found it. Built on
  [SubCore](https://github.com/subsubl/fm-1-subcore), inheriting the Felucca → SLOOP →
  Dinghy lineage (credits in full on the site and in LICENSING.md). Terminus/Fira/Share
  Tech Mono faces are SIL OFL.

## When something's odd

The INFO page carries the app's identity string (`SUPPORT ID FM-1_650` on development
builds) — quote it when you report behaviour, and include what you were playing (voice,
frequency, level) and what you heard instead. Issues and ideas:
[github.com/subsubl/SubFM-1](https://github.com/subsubl/SubFM-1).

---

*Engineers: everything structural — the control-routing rationale, the menu state machine,
the speaker-animation architecture and its audio-precedence proof, budget math, the
verification ladder with verbatim outputs, and the bug-class forensics of this GUI wave —
lives in [`TECHNICAL.md`](TECHNICAL.md).*
