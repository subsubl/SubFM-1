<!-- SubFM-1 PR template. Check what applies; delete what doesn't. -->

## What this PR does

<!-- one paragraph -->

## Checklist

### Systems (apps / firmware / tools / CI)

- [ ] `python3 tools/build_app.py <id>` succeeds; PR body pastes the printed
      `sha256` + size + identity (no hand-edited hashes — AC-18)
- [ ] Host render attached or linked (WAV/PNG from `--host-tests`) when engine
      code changed (AC-6)
- [ ] Identity family collision-checked (`tools/make_catalog.py
      --check-identities`) and `docs/IDENTITIES.md` row added/updated for any
      new family (SPEC §11)
- [ ] `app.json` complete (no REPLACE placeholders); `channel` honest
      (`beta` until bench-verified on real hardware)
- [ ] License headers intact; GPL-3.0-only for SubCore-derived code; no M-VAVE
      binary SDK anywhere (`git ls-files | grep -i 'libfm1_engine\|THIRD_PARTY'`
      empty — AC-13)
- [ ] Submodule bumps titled `subcore: bump to <tag>` with a LICENSING/changelog
      note and `min_subcore` review (SPEC §11)
- [ ] Workflow changes exercised: a `workflow_dispatch` dry run linked in the PR
      (reachability of pkgman/gitee from a GH runner is part of T1b evidence)

### Frontend (site / flasher / catalog schema)

- [ ] `python3 -m unittest discover -s tests` passes (validator fixtures)
- [ ] Vendored flasher diffs remain reviewable; `VENDORED.md` updated for any
      re-vendor (AC-11); `node --test site/flasher/test/*.test.mjs` result noted
- [ ] No fabricated catalog values; `site/catalog.json` only via the generator

### Everything

- [ ] Docs updated where behavior changed (BUILDING / ADDING-AN-APP / CATALOG /
      IDENTITIES / RESCUE)
- [ ] Trademark disclaimer present on any new user-facing page/README