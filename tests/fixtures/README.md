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