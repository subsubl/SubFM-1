# Identity ledger (docs/IDENTITIES.md)

Every SubFM-1 app owns one package-identity family (`FM-1_<PP><minor>`; the FM-1
package format encodes at most 20 chars and SubCore's rule derives the release
identity as `board_prefix` + ONE minor digit, so releases X.0..X.9 hang off a two-digit
root). The community has no registry — SubCore's `docs/MAKE-IT-YOURS.md` says "look at
the hub and ask" — so this repo keeps the ledger (SPEC §11) and cross-checks the
machine-readable hub catalog at release time. **CI enforces it:** `app-release.yml`
runs `tools/make_catalog.py --check-identities` with `tests-block: true`; a hard
collision blocks the release.

## How the check works (scripted, reproducible)

    python3 tools/make_catalog.py --check-identities            # every apps/*/app.json family
    python3 tools/make_catalog.py --check-identities FM-1_651   # explicit candidates

It fetches `https://thefirmwarehub.com/catalog.json` (CC-BY-4.0; cached once per day
under `build/cache/`, `--refresh` to force, `--catalog-file` for offline snapshots) and
probes each candidate against:

- every **specific claim** (non-placeholder `ident`/`product`/`identity` regex or exact
  string on any catalog entry) under unanchored `re.search` — matching how installers
  and the hub treat these patterns — plus exact equality;
- the catalog's **`reserved`** list (regex per entry);
- a **soft** raw-substring scan (the candidate occurring inside another entry's longer
  id — prefix adjacency; reported, not blocking).

Entries carrying catch-all placeholder idents (22 of them, e.g. `FM-1_\d{3,8}`) match
every identity, so they neither grant nor block a claim; the checker reports them
instead of enforcing them. Exit code 1 on any hard block. Negative-tested 2026-12-23:
the gate blocks `FM-1_940` (sloopDX) and `FM-1_941`/`FM-1_943` (Bytemania) and passes
`FM-1_651`.

## Claimed families

| App | Family | board_prefix | Dev identity | Shippable minors | Checked | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| twoop | FM-1_65x | `FM-1_65` | `FM-1_650` | `FM-1_651`..`FM-1_659` (releases 0.1..0.9) | 2026-12-23 | live hub catalog (updated 2026-12-23 01:21 UTC, 566 entries, 1110 specific claims, 7 reserved): all nine shippable minors FREE — zero occurrences anywhere in the catalog text; dev-only `FM-1_650` soft-flagged (occurs inside DABKE `FM-1_65001600/65004600` and Clair Piano `FM-1_6501000x` extended ids — dev builds are never published, so adjacency is inert) |
| gliser | FM-1_17x | `FM-1_17` | `FM-1_170` | `FM-1_171`..`FM-1_179` (releases 0.1..0.9) | 2026-12-25 | live hub catalog (fetched 2026-12-25, cached `build/cache/hub-catalog-2026-12-25.json`): ALL TEN minors FREE incl. the dev minor, zero soft flags. Assigned 2026-12-25 per the owner hub-post directive (NOT a release-time collision probe — registration precedes any tag, per the rules below). Selection reasoning: a full 98-root sweep (roots 00–99 minus the base's owner-chosen 07x and SMK-territory 99x) against the same live catalog left exactly two roots fully clean — `FM-1_09x` and `FM-1_17x`; 17x taken, 09x declined for adjacency hygiene (it sits next to the fm-1-subcore standalone family 07x). The inherited shared root `FM-1_65` was UNUSABLE for a 0.1 release: the mechanical rule (board_prefix + release minor digit) would stamp `FM-1_651` = TWOOP's shipped identity, and bending gliser's first version upward would consume `FM-1_654`, which stays staged for a possible SUBTEST v0.4. Verbatim-condensed probe output archived in `apps/gliser/TECHNICAL.md` section 8. |
| subspace | FM-1_34x | `FM-1_34` | `FM-1_340` | `FM-1_341`..`FM-1_349` (releases 0.1..0.9) | 2026-12-25 | live hub catalog (cached `build/cache/hub-catalog-2026-12-25.json`, 1154 specific claims, 22 generic placeholders, 7 reserved): all nine shippable minors `FM-1_341`..`FM-1_349` FREE with zero soft flags; dev-only `FM-1_340` soft-flagged (prefix-adjacency only, never shipped). Assigned for SubSpace (integer-only SubCore port of `charlesvestal/fm1-amb`). |

### Why not the originally-planned FM-1_94x (twoop was `FM-1_940` in fm-1-subcore)

The 2026-12-23 ecosystem recon flagged that the 94x block is no longer free; the
scripted check confirms it against the LIVE catalog:

- `FM-1_940`: sloopDX claims it twice — `ident=FM-1_93[0-689]|FM-1_940` and
  `product=FM-1_940`.
- `FM-1_941`..`FM-1_949`: Bytemania's unanchored `ident=FM-1_94[1-9]` covers the whole
  range (plus `product=FM-1_943`).
- Extended-form residents further crowd the block: aurora `FM-1_9441126`, FREITAKT
  `FM-1_94726`, sillage `FM-1_9462xx`/`FM-1_946391`, POLY5 `FM-1_9455012`, GENO-1
  `FM-1_94801`, Rooster BB-1 `FM-1_9480`, SwitchBlade `FM-1_9420`, DRⓄNE `FM-1_9460`,
  MEDIEVAL MONSTERS `FM-1_94101\d{4}`, Blop `FM-1_9401\d{4}`/`FM-1_94010100`.

Owner direction (2026-12-23 course correction): stay in 94x **if a free slot exists**;
it does not, so pick the nearest demonstrably-free family and report which. Candidate
comparison (all probed against the same live catalog):

- `FM-1_88x` (nearest, d=6): five soft-flagged minors (880 vs MIDIMON/VCS-FM1
  extended ids, 881 vs Chimes `FM-1_8810412`, 883 vs VESPER `FM-1_8837\d+`, 886 vs
  Juicy/TA1WAN, 888 vs PING OS-1) — rejected.
- `FM-1_85x` (d=9): two soft flags — rejected.
- `FM-1_44x` (d=50): minors 1-9 clean but dev minor soft-flagged (DEEP FIELD/ASTRA/
  MOSS-1/DEAD AIR extended-id adjacency) and farther from the preferred block —
  rejected in favour of 65x.
- `FM-1_65x` (d=29): **chosen** — all nine shippable minors clean under both the hard
  and soft scans; only the never-shipped dev minor carries an adjacency note.

Only minors 0-9 exist under SubCore's single-digit rule. `twoop` 0.1..0.9 map to
`FM-1_651`..`FM-1_659`. **A 0.10+ release has no minor digit left** — at that point
claim an extended-form id (h1-style `FM-1_<root>XXYYZZ`) via a SPEC §6 amendment and
a new ledger row; do not silently reuse a taken number.

### Upstream note (resolved 2026-12-23 — coordinated repoint window)

`fm-1-subcore` standalone stamped `PRODUCT="FM-1_940"` in its own
`tools/build.py` (pre-existing, predates this repo, and per the live catalog it
collides with sloopDX). The owner chose the base's standalone family on
2026-12-23 — **FM-1_07x** (minors 070–079 verified FREE; SMK-37 prefixes
unchanged) — and the repoint lands as ONE coordinated two-repo edit: the
defaults move in fm-1-subcore (`chore/identity-live-07x`, prepared as the
`subcore-v0.3` candidate) while this repo's builder learns both literal
generations (`ANCHOR_GENERATIONS` in `tools/build_app.py`; see
`docs/BUILDING.md`, "Anchor generations"). Neither side ships alone.
Per HANDOFF D7 the subcore keeps building standalone, and the shipped
SubFM-1 artifact remains `apps/twoop` at `FM-1_65x` — its pin stays at
`subcore-v0.1` (no bump, no rebuild in this window).

## Offering the hub a reserved-list entry — DRAFT ONLY, ON HOLD

Per owner direction (2026-12-23): submission of a reserved-list PR to
thefirmwarehub.com is **ON HOLD** until the owner signs off. Prepared draft text (do
NOT submit without sign-off):

> Reservation request for the Firmware Hub reserved list:
> `{"name": "SubFM-1 TWOOP", "ident": "FM-1_65[0-9]"}`
> Rationale: SubFM-1 monorepo (github.com/subsubl/SubFM-1) ships TWOOP as its first
> app on the pinned SubCore base; identities FM-1_651..FM-1_659 are release slots
> for 0.1..0.9 and were collision-checked against the live catalog on 2026-12-23
> (all free). Contact: subsubl@gmail.com. Happy to send a PR against the reserved
> list if you prefer.

## Rules for new apps

1. Pick a two-digit root; run `tools/make_catalog.py --check-identities FM-1_<root>0
   ... FM-1_<root>9` BEFORE the first release tag (the scaffolder prints this).
2. Add a row to the table above (family, prefix, checked date, evidence summary) in
   the same PR that adds the app.
3. Re-run the check at every release (CI does it automatically and fails closed).
4. Never reuse a taken number; never share a root between two apps unless both rows
   are recorded and the minors are disjoint.
## Per-app minor registry (ratified 2026-12-23, owner-confirmed)

Identity minor digit derives mechanically from the release version (board_prefix + minor). To keep
ecosystem identities unique and collision-free WITHOUT relying on arithmetic luck, each app owns a
registered minor; the collision gate (`tools/make_catalog.py --check-identities`) must PASS for the
registry identity at tag time — probe output archived in the app README bench-card notes.

| App | Released version | Identity | Status |
| --- | --- | --- | --- |
| twoop | 0.1 | FM-1_651 | shipped (twoop-v0.1, prerelease/beta) |
| subtest | 0.2 | FM-1_652 | shipped (subtest-v0.2 tag, prerelease/beta channel, 2026-12-23) |
| subtest | 0.3 | FM-1_653 | SHIPPED 2026-12-23 (tag subtest-v0.3, prerelease/beta until hardware bench EXP-1; probe FREE rc=0 2026-12-23T20:38:26Z, output archived in apps/subtest/TECHNICAL.md identity-probe-archive). |
| gliser | 0.1 | FM-1_171 | SHIPPED 2026-12-25 (tag gliser-v0.1 @ ef3de08; prerelease/beta until hardware bench verification; identity decoded from shipped bytes into the served catalog entry). Registered 2026-12-25 per owner hub-post directive — own family FM-1_17x (dev FM-1_170), NOT the shared 65x root; probe ALL TEN minors FREE rc=0 against the live hub catalog (fetched 2026-12-25), output archived in apps/gliser/TECHNICAL.md section 8. Registry-hygiene note: this row lagged the actual release act by one cycle and was refreshed at v0.2 cut time — post-release registry updates belong inside the release choreography itself. |
| gliser | 0.2 | FM-1_172 | RELEASING 2026-12-25 on owner word (attended turn: merge-and-version-bump): tag gliser-v0.2 targets the release-prep tip of main carrying apps/gliser/app.json version 0.2 (exact sha pinned by the consuming App-release run log; the initial staging target 9337758 was SUPERSEDED PRE-PUBLICATION when CI's version triple-guard correctly caught app.json still reading 0.1 — the bump chore commit restores the single source of truth per SPEC §11; the guard also auto-deletes stale drafts on retry, so no debris exists). Mechanical identity = board_prefix FM-1_17 + release minor digit 2 (matches v0.1→FM-1_171 precedent). Collision probe FM-1_172 = FREE rc=0 this beat vs cached hub-catalog-2026-12-25.json (1146 specific claims / 22 generic-placeholder claims reported non-exclusive / 7 reserved; placeholder caveat honored); CI identity collision gate PASSED independently on the first run. Probe ≠ claim — probe output archived in the annotated tag message. Channel posture: prerelease/beta until owner hardware-bench verification. Content over v0.1: race modes w/ byte-identical ghost replay · silence-gated persistence (schema v2, frozen 54 B) · HYP-flavour sound slice (grain bed + chord drift; original integer work; studied-fork attribution verbatim; GPL-3.0-only engine intact) · LFO modulation layer · progression & scoring (stat chains; records read-view over ghosts; GOLD WAKE / NIGHT LIVERY unlocks derived-not-stored) · pattern-bank shelves (3 slots × 3 takes + heat-ledger evolution tide) + EDIT tool bench (five bounded verbs, double-buffered) · busy-law #8 compliance (SPRINT +1 render fix + host-side iframe containment). Engine provenance engine_sha256 fb36b9a0…; suites at tag root 136 / app 92 / node 28 (bump commit is metadata/docs-only vs the tested tree — zero engine/test surface changed). |
| subspace | 0.1 | FM-1_341 | SHIPPED 2026-12-25 (tag subspace-v0.1, prerelease/beta, App release run 51801412006): own family FM-1_34x (dev FM-1_340); probe `FM-1_341`..`FM-1_349` FREE with zero soft flags vs cached hub-catalog-2026-12-25.json. Integer-only SubCore port of `charlesvestal/fm1-amb` (MPL-2.0 → GPL-3.0-only compatible) with restyled deep-space UI and subtle sound updates. |
| subspace | 0.2 | FM-1_342 | SHIPPED 2026-12-25 (tag subspace-v0.2, prerelease/beta, App release run 51805700314, `subspace-0.2.fwsc` 612,280 B, SHA-256 `6545ea20b3ea32d785524c327ec55d6f2edd84821a641d6850cebf7ad706ba7c`): 7-page AMB-1-structured canvas GUI with generative pseudo-3D retro UFO SpeedBoat voyage, hold-for-help cards, unified frozen tint, `.pool` audio buffers, and expanded host unit tests. |
| subspace | 0.3 | FM-1_343 | SHIPPED 2026-12-25 (tag subspace-v0.3, prerelease/beta, App release run 51808851582, `subspace-0.3.fwsc` 612,280 B, SHA-256 `2cfaee9ab51b390cd72db3dfd09fd38562cd821afb30160d90e482bf3e1c335c`): faithful integer AMB-1 DSP rewrite (0.0000% clipping), superseded by v0.4 for boot-race `e_ready` fix. |
| subspace | 0.4 | FM-1_344 | SHIPPED 2026-12-25: fix boot-race NULL-page crash (`FM1_GUARD_BUS` in `plate_step()` before `engine_init()` finishes) via `e_ready` gate + defensive `!dl[0].b` check; cache `shim_inc` outside `app_audio()`; pad/chord guards. Probe `FM-1_344`: FREE (0 blocked, 0 soft-flagged) vs cached hub-catalog-2026-12-25.json. |
| subspace | 0.5 | FM-1_345 | RELEASING 2026-12-25: audio-thread optimisation against crackle: always-inline DSP helpers, 32-bit Q15 multiplies in plate/echo/bell inner loops, 32-bit soft_tape, plate LFO at block rate. Probe `FM-1_345`: FREE vs cached hub-catalog-2026-12-25.json. |
| subspace | 0.6 | FM-1_346 | RELEASING 2026-12-25: 27 piano keys play live scale-snapped bells, SEL+key edits scale, EDIT-hold phrase recorder; bass sub-octave removed, slow breathing swell, default Bass 30. Probe `FM-1_346`: FREE vs cached hub-catalog-2026-12-25.json. |
| subspace | 0.7 | FM-1_347 | RELEASING 2026-12-25: CPU cut for crackle on mobile: plate reverb runs at half rate (24 kHz, half the delay RAM), vowel math skipped outside Voices mode. Probe `FM-1_347`: FREE vs cached hub-catalog-2026-12-25.json. |
| subspace | 0.8 | FM-1_348 | SHIPPED 2026-12-25 (tag subspace-v0.8, prerelease/beta, App release run 51843450772, SHA-256 `487e26e6ba0c69467577fdf3ef15039e14cf41a8bc7bbd5c6e5f8dc16c497623`): main-loop TIMER4 idle pacing (`skip_idle`), dirty-checked LEDs, half-rate branchless power-of-two FX bus (plate + Echoplex + tape), SRAM packed sine table, 32-bit inner loops with block-rate envelope steps, restored continuous 36 Hz bass sub-octave (default Bass 45). |
| subspace | 0.9 | FM-1_349 | RELEASING 2026-12-26: dedicated 8 KB `.pool` dual-head octave-up shimmer buffer, pad FM index LFO motion + ARC bell brightness, 32-step phrase recorder overdub (`REC_LOOP`) + `SEL+EDIT` clear + per-piece `SSPC` v2 phrase persistence, piece-reactive Garden sky palettes, Bells 32-step mini-grid, Space shimmer telemetry. Probe `FM-1_349`: FREE (0 blocked, 0 soft-flagged) vs cached hub-catalog-2026-12-25.json. |
| subtest | 0.4 | FM-1_654 | RELEASING 2026-12-25: fix header `SUBTEST` vs `[MENU]` collision, fix `menu-tone` bar vs `0 dB` label overlap, re-point `SUPPORT ID FM-1_654`; audio path byte-identical (`0c3bee8e...`). Probe `FM-1_654`: FREE (0 blocked, 0 soft-flagged) vs cached hub-catalog-2026-12-25.json. |
| twoop | 0.5 | FM-1_655 | RELEASING 2026-12-25: 3-view flicker-free SubSpace-class canvas GUI (FM Scope with live twin-operator circles & waveform, Envelope curve + 8 voice meters, Keys strip), 270° rotary arcs, all 7 encoders drained (4 curated presets, octave shift), `test_twoop.py`, curated screens. Probe `FM-1_655`: FREE (0 blocked, 0 soft-flagged) vs cached hub-catalog-2026-12-25.json. |
| twoop | 0.6 | FM-1_656 | RELEASING 2026-12-25: all 27 piano keys (F3..G5 + oct -2..+2), all 14 buttons mapped (32-step phrase recorder, arpeggiator, Hold/Latch, 5.5 Hz LFO, stereo chorus, scale snap, flash save), packed SRAM sine table, dirty-checked LEDs, TIMER4 idle-skip main loop. Probe `FM-1_656`: FREE (0 blocked, 0 soft-flagged) vs cached hub-catalog-2026-12-25.json. |
| (future apps) | — | FM-1_657… | register here BEFORE any tag |

Notes: dev builds share prefix-derived dev product (twoop and subtest both decode FM-1_650-family dev marks locally; dev identity is never published). Since 2026-12-25 gliser carries its OWN dev product FM-1_170 (family FM-1_17x) instead of borrowing the shared 65x dev slot. SMK boards keep their own verified-free 99x families. New apps: add a
row here in the SAME PR that adds apps/<id>/, and re-run the probe at release time.
