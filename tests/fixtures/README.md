# Test fixtures — TEST DATA, NOT REAL

Every catalog under `tests/fixtures/` is **hand-made test data**. Nothing here is a
real firmware, a real release, or a real download URL:

- `artifact.url` / `urls` / `source` / `homepage` point at `example.invalid`
  (RFC-reserved TLD that can never resolve) or are obviously synthetic.
- The `sha256` values are *real* SHA-256 digests — but of the fixture **marker
  strings** ("SubFM-1 TEST FIXTURE A/B - not a real firmware"), not of any
  firmware package. They exist so the validator's hash-pattern check passes on
  the valid fixture while the data stays unmistakably fake.
- `identity` values use `FM-1_000`/`FM-1_001`, which are not claimed by any app.

Files:

| File | Purpose | Expected validator outcome |
| --- | --- | --- |
| `catalog.valid.json` | Two schema-valid entries exercising mirror-first `urls`, channels, boards | exit 0 |
| `catalog.zero-hash.json` | Valid entry whose `sha256` is 64 zeroes | exit 1 — placeholder-hash rejection (SPEC §6) |
| `catalog.broken.json` | Many deliberate violations at once | exit 1 — every problem reported |

The runner is `tests/test_validator.py` (stdlib `unittest`, no dependencies):

```sh
python3 -m unittest discover -s tests -v        # from the repo root
```

Never point the site, the flasher or a hub at these fixtures; never present them
as real data (SPEC §13 AC-18: no fabricated data anywhere).

## `asset_budget/` — asset-gate fixtures (WP-B B2)

Same TEST-DATA rule, different consumer: `tests/test_asset_budget.py` builds
throwaway repos around these headers. Each file is an obviously synthetic
stand-in for an `img2subcore.py`-emitted asset header — truncated stub bodies,
marker strings ("SubFM-1 TEST FIXTURE …") hashed for real SHA-256 provenance
fields, fake identity (`ZZ-1_99x`, never claimed). They prove the gate's three
legs: under-ceiling passes with a breakdown; over-ceiling (one class, or the
total only) fails exit 6 naming the offender; malformed markers fail closed
(exact-or-error, never silently under-counting). Duplicate-provenance fixtures
(`dup_a.h`/`dup_b.h`) prove identical pastes count once.

| File | Purpose | Expected gate outcome |
| --- | --- | --- |
| `under_ceiling.h` | 4 markers, every class + total within q5 defaults | pass, breakdown printed |
| `over_class.h` | backdrop 40,000 B > 32 KiB; rest fine | exit 6 — class violation only |
| `over_total.h` | 20+7+15+30 KiB: each class under, sum 72 KiB > 64 | exit 6 — TOTAL violation only |
| `malformed.h` | 3 lines that look like markers but violate the contract (+1 valid) | exit 6 — exact-or-error |
| `dup_a.h` / `dup_b.h` | identical provenance pasted twice | counts once |

## `asset_license/` — licence-class fixtures (amendment: attribution ledger)

Same TEST-DATA rule; consumer is `tests/test_asset_budget.py::LicenceLedgerGateTest`
plus the refusal/acceptance suite in `tests/test_img2subcore.py`. Synthetic
stand-ins for post-amendment `img2subcore.py` headers whose `SUBCORE-ASSET`
markers carry a `license=` declaration (or pointedly do not):

| File | Purpose | Expected gate outcome |
| --- | --- | --- |
| `accepted_all.h` | one marker per accepted class (OFL/CC0/MIT-BSD-Apache-with-text/ORIGINAL) | pass; each class surfaced per asset |
| `refused_debt.h` | declared `ALL-RIGHTS-RESERVED` + `TERMS-LATER` (the simulated Felucca carve-out debt) | exit 7 — LICENCE failure, never the size message |
| `valid_licence_over_size.h` | valid `CC0` but 40,000 B > 32 KiB backdrop ceiling | exit 6 — size violation only (distinctness proof) |
| `legacy_undeclared.h` | pre-amendment marker with no `license=` field | pass + advisory (additive rule: no retro-failures) |

## `anchor_generations/` — overlay-anchor fixtures (lockstep contract)

Hand-made test trees proving `build_app.py`'s ANCHOR_GENERATIONS detection
(legacy/modern detect+patch clean; garbage/half-repointed/duplicated fail
closed, exit 3). See that directory's own README.md. Runner:
`tests/test_build_app_anchors.py`.

## `app_manifest/` — declarative-manifest fixtures (M2 slice)

Obviously-fake app.json manifests + synthetic marker headers proving
`tools/app_manifest.py`: acceptance (`valid.json`), shape refusals (bad boards /
feature casing / screenshot traversal|absolute|extension / malformed asset
declaration / oversized description / missing required field -> exit 2), ledger
cross-check refusals both directions (declared-but-absent, bytes mismatch,
license mismatch vs marker, undeclared marker in tree -> exit 3), interop
contract refusals on emit (exit 4). Identities are unclaimed ZZ-1_99x roots;
marker sha256 values are real digests of fixture strings, never real art. Runners:
`tests/test_app_manifest.py`; docs section: `docs/ADDING-AN-APP.md` § "Declarative
manifest fields".
