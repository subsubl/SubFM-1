# Anchor-generation fixtures — TEST DATA, NOT REAL

Hand-made snippets for `tests/test_build_app_anchors.py`. Nothing here is a real
SubCore file, a real firmware, or a real release:

- Every fixture is headed `TEST FIXTURE` and its filler is obviously synthetic
  (zeroed hashes, placeholder names). The seven anchor LITERAL lines are
  byte-exact on purpose — they are the interface under test — but they sit in
  fake surrounding content.
- `legacy_*` / `modern_*` mirror the two known generations of the overlay
  anchors (fm-1-subcore `subcore-v0.1..v0.2` placeholders vs `subcore-v0.3+`
  owner-chosen FM-1_07x family). They must PASS detection and patching.
- `garbage_*`, `halfmerge_*`, `dup_*` are deliberately broken trees: an
  unknown literal, a half-repointed (mixed-generation) tree, and a duplicated
  anchor. They must FAIL CLOSED (exit 3) — never silently.

| File | Generation / defect | Expected outcome |
| --- | --- | --- |
| `legacy_tools_build.py.txt` | gen 1 (FM-1_94 / FM-1_940) | detect + patch OK |
| `legacy_store_h.txt` | gen 1 store magic | detect + patch OK |
| `modern_tools_build.py.txt` | gen 2 (FM-1_07 / FM-1_070) | detect + patch OK |
| `modern_store_h.txt` | gen 2 store magic (same literal) | detect + patch OK |
| `garbage_tools_build.py.txt` | unknown PRODUCT literal | exit 3, fail closed |
| `halfmerge_tools_build.py.txt` | gen-1 prefix + gen-2 product | exit 3, fail closed |
| `dup_tools_build.py.txt` | PRODUCT anchor twice | exit 3, fail closed |

The runner is stdlib `unittest` (same as `test_validator.py`):

```sh
python3 -m unittest discover -s tests -v        # from the repo root
```

Never point the site, the flasher or a hub at these fixtures; never present
them as real data (SPEC §13 AC-18: no fabricated data anywhere).