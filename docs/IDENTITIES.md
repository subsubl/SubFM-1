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
| subtest | 0.3 | FM-1_653 | released at tag subtest-v0.3 (prerelease/beta until hardware bench EXP-1; probe FREE rc=0 2026-12-23T20:38:26Z, output archived in apps/subtest/TECHNICAL.md identity-probe-archive) |
| (future apps) | — | FM-1_654… | register here BEFORE any tag |

Notes: dev builds share prefix-derived dev product (both apps decode FM-1_650-family dev marks locally;
dev identity is never published). SMK boards keep their own verified-free 99x families. New apps: add a
row here in the SAME PR that adds apps/<id>/, and re-run the probe at release time.
