# VERIFY-EVIDENCE — recorded negative tests, audits & rehearsals

Status: **executed evidence**, not plans. Every command below was run on the
SubFM-1 systems host on **2026-12-23** against branch `fix/verify-minors`
(tree @ `5f3e627` + this doc). Outputs are verbatim excerpts; exit codes are
the real `$?` of each pipeline head. Scratch artifacts (tampered tarballs,
fake SDK tree, fresh-extract toolchain, captured logs) are retained outside
the repo under the Hermes scratch cache and are deliberately NOT committed.

Trigger: `SubFM-1-verify/VERIFICATION-REPORT.md` (Cassandra independent
sweep, SHIP-WITH-FIXES) defects **M4** (workflow injection surface),
**M5** (AC-9 evidence gap), **M7** (AC-5 doc-string drift). Suite re-runs
required by the same work order are recorded in §5.

Reproduction rule: copy any fenced command block as-is (paths marked `<repo>`
= repo root, `<scratch>` = a scratch dir of your choice).

---

## 1. M4 — workflow injection audit (`${{ }}` inside executed script text)

### 1.1 Method

GitHub evaluates `${{ }}` expressions *before* the shell sees a script, so an
interpolation inside `run:` (or inside a reusable-workflow `build:`/`test:`
string that the callee `eval`s) is script text an expression-bearing event
field can shape. Config positions (`env:`, `with:`, `outputs`, concurrency
groups, cache keys) are **values**, not code — they are safe by construction
and must not be counted. The audit therefore parsed each workflow as YAML and
classified every `${{ }}` occurrence by its syntactic position:

```sh
python3 - <<'EOF'
import yaml, re, subprocess
for f in ['.github/workflows/app-release.yml', '.github/workflows/catalog.yml',
          '.github/workflows/pages.yml']:
    txt = subprocess.run(['git','show',f'origin/main:{f}'],capture_output=True,text=True).stdout
    d = yaml.safe_load(txt)
    def walk(obj, path):
        if isinstance(obj, dict):
            for k,v in obj.items(): walk(v, path+[str(k)])
        elif isinstance(obj, list):
            for i,v in enumerate(obj): walk(v, path+[str(i)])
        elif isinstance(obj, str):
            last = path[-1] if path else ''
            if last in ('run','build','test') and '${{' in obj:   # executed-script contexts
                print(f, '.'.join(path[:-1]), len(re.findall(r'\$\{\{', obj)), 'interpolation(s)')
    walk(d, [])
EOF
```

### 1.2 Pre-fix census (origin/main `9b48915`) — 10 interpolations, 6 script strings, 2 files

| # | File :: location | Interpolated expression | Disposition (commit `e98de10`) |
|---|------------------|------------------------|--------------------------------|
| 1 | catalog.yml :: regenerate.steps[2].run | `${{ github.repository }}` in `make_catalog.py --repo "…"` | **env-routed** → `REPO`, used quoted `"$REPO"` |
| 2 | catalog.yml :: regenerate.steps[3].run | `${{ github.event.repository.default_branch }}` in `db='…'` | **env-routed** → `DB`, `db="$DB"` |
| 3 | catalog.yml :: regenerate.steps[3].run | `${{ github.event.release.tag_name }}` in `tag='…'` ← **the M4-flagged instance** | **env-routed** → `TAG`, `tag="${TAG:-}"` |
| 4 | catalog.yml :: regenerate.steps[3].run | `${{ github.repository }}` in bot-push URL | **env-routed** → `"…${REPO}.git"` |
| 5 | app-release.yml :: pr-gate.steps[7].run | `${{ github.event.pull_request.base.sha }}` in `base='…'` | **env-routed** → `BASE_SHA`, `base="$BASE_SHA"` |
| 6 | app-release.yml :: pr-gate.steps[8].run | `${{ steps.apps.outputs.list }}` in `for app in …` | **env-routed** → `APPS` (list was already regex-filtered upstream; now it travels as a value, not script text) |
| 7–8 | app-release.yml :: firmware.with.build | `app='${{ needs.resolve.outputs.app }}'`, `ver='${{ …version }}'` | **defended in place** (cannot env-route: see 1.3) |
| 9–10 | app-release.yml :: firmware.with.test | same pair | **defended in place** |

pages.yml: **0** interpolations inside executed script text (its four `${{ }}`
are job-level `environment.url`, checkout `ref`, and `GH_TOKEN` env values).

Note on the earlier commit message (`e98de10`), which says "9 interpolations":
the exact census above counts *expression occurrences* (the two reusable-workflow
strings contain two each). The disposition list is identical either way.

### 1.3 Why #7–#10 are defended, not env-routed

`build:`/`test:` are **inputs to the `zvenson/fm1-build@v1` reusable workflow**;
GitHub offers no env channel across a reusable-workflow boundary, and the rules
for this work order forbid touching that pin. The two strings therefore keep
their interpolation but carry triple defense (all added in `e98de10`):

1. **Upstream charset gate** — the `resolve` job refuses to publish outputs that
   fail `^[a-z0-9][a-z0-9-]{1,30}$` / `^[0-9]\.[0-9](\.[0-9])?(-[A-Za-z0-9]+)?$`.
   Neither charset can contain a quote, backslash, semicolon or newline, so the
   single-quoted assignments cannot break out.
2. **Single-quoted assignments** — `app='…'`, `ver='…'`.
3. **In-script re-validation greps** — both strings re-run the same regexes and
   `exit 1` on mismatch, so even a future edit that lets an unexpected value
   through fails the build closed instead of executing it.

### 1.4 Post-fix audit result

Re-running the §1.1 scanner against the fixed tree reports **ZERO** `${{ }}`
inside any `run:` block in any of the three workflows; the only executed-script
interpolations remaining anywhere are the two documented fm1-build input
strings (#7–#10), which now carry the defenses above. All three files parse as
valid YAML (`yaml.safe_load` OK ×3). The `fm1-build@v1` pin and the
`builderpin` drift-alert job are **untouched** (verified: no diff line in
`git diff origin/main..HEAD -- .github/workflows/app-release.yml` mentions
`FMBUILD_PIN`, `builderpin`, or `fm1-build@`).

Exploit-shape sanity check (the M4 instance, concretely): with env routing, a
hostile tag name such as `v1';rm -rf /;'` arrives in `$TAG` as inert data and
is quoted at every use — it can never re-enter script text. With the old
pattern it would have been concatenated into the script before parsing.

### 1.5 Post-audit incident: the audit's own comments broke workflow loading (caught by real CI)

Immediately after pushing the M4 fix (`e98de10`), the branch push produced a
phantom run: `51295853657`, event=push, **named by file path**
(`.github/workflows/app-release.yml`) instead of the workflow's `name:`
field ("App release"), **zero jobs**, instant `failure` — and PR #2 showed
**no checks at all** despite its path filters matching (`tools/**`, the
workflow files themselves). Diagnosis chain, each step verified against the
API:

1. Healthy runs on this repo are always named by the workflow `name:` field
   (precedent scan: "App release", "Pages", "Catalog"); path-named records are
   GitHub's signature for a workflow file that **fails to load**.
2. PyYAML parsed all three workflows fine, no duplicate keys, no tabs/CR —
   so the break was above the YAML layer: GitHub's **expression-syntax
   validation scans the RAW file text before parsing**.
3. Byte-level hunt found the culprit: my own M4 defense-in-depth *comments*
   contained the literal character sequence of an **empty** GH expression
   (`app-release.yml` firmware build string, `catalog.yml` env block) — an
   empty/malformed brace pair is a syntax error that makes the entire file
   unloadable, silently suppressing ALL trigger evaluation.
4. Fix `47db3ca`: both comments reworded to describe the pattern in prose
   ("double-brace expressions") plus an explicit never-do-this warning.
   Malformed-pattern scanner over all three workflows: CLEAN.
5. **CI proof**: the next push produced run `51296566805`, event=
   **pull_request**, name "**App release**", real jobs scheduled (PR gate
   pending, builder-pin drift check **pass**, tag-only jobs correctly
   skipping). File loads; triggers evaluate; the env-routed pr-gate scripts
   execute.

Lesson recorded for future edits: never write a literal empty-brace GH
expression anywhere in a workflow file — comments included — and treat any
path-named zero-job run as "workflow failed to load", not a flake.

---

## 2. M5 — AC-9 negative tests (executed, with outputs & exit codes)

Recorded pins for reference (both corroborated in-tree):

- toolchain tarball `a1545cddbc451a06bac43eb5cd96d831470c42a97c5c0b1f98879a20fc7647bd`
  (`tools/build_app.py` `TOOLCHAIN_SHA256`; `docs/BUILDING.md`; identical to
  fm1-build@v1's `JIELI_SHA256` env pin)
- SDK trio (parsed at check time from the submodule's own `tools/build.py`
  `SDK_SHA256`): `cfg/eq_cfg_hw.bin 41167491bffed465…`,
  `cfg_tool.bin 276579954f076886…`, `uboot.boot 4e3b4c220dc96641…`

### NEG-1 — tampered toolchain tarball must fail the hash-pin assertion

```sh
cp <clean-download>/tc-clean.tar.xz <scratch>/tc-tampered.tar.xz
printf '\x00' | dd of=<scratch>/tc-tampered-repro.tar.xz bs=1 seek=1000000 conv=notrunc count=1
JIELI_TC_TARBALL=<scratch>/tc-tampered-repro.tar.xz \
  python3 tools/build_app.py twoop --check
```

Verbatim result (freshly reproduced tamper; original session tamper hashed
`52c379e9…` and failed identically):

```
  [FAIL] toolchain tarball sha256 == recorded pin -- 014376bf325ae95919ab24f863a6587b70bbb5e906834600c303f47ba2cf7d8a
```

**Exit code: 5** (fail-closed). The tampered tarball is never extracted or
used — the prerequisite check refuses it before any build consumes it. All
other checks in the same run still PASS, proving the failure is isolated to
the tampered input, not a broken environment.

### NEG-1b — clean tarball + deliberately WRONG expected hash must also fail closed

Covers the work-order fallback ("SHA-pin assertion step alone against a
deliberately wrong expected hash"):

```sh
JIELI_TC_TARBALL=<clean tarball> python3 -c "
import sys; sys.path.insert(0, 'tools')
import build_app as b
b.TOOLCHAIN_SHA256 = 'deadbeef' * 8   # deliberately wrong expected pin
sys.argv = ['build_app.py', 'twoop', '--check']
b.main()"
```

Verbatim result (actual hash of the *clean* tarball shown against the wrong pin):

```
  [FAIL] toolchain tarball sha256 == recorded pin -- a1545cddbc451a06bac43eb5cd96d831470c42a97c5c0b1f98879a20fc7647bd
```

**Exit code: 5.** The assertion compares both directions correctly: right
file/wrong expectation fails, wrong file/right expectation fails (NEG-1).

### NEG-2 — corrupted SDK file must fail the per-file pin assertion

Real pinned SDK left untouched; a fake tree with one corrupted file is pointed
at via `AC79_SDK` (same env the builder honors):

```sh
mkdir -p <scratch>/fake-sdk/cpu/wl82/tools/cfg
# (populated with the three real pinned filenames; eq_cfg_hw.bin replaced by a
#  non-matching blob)
AC79_SDK=<scratch>/fake-sdk python3 tools/build_app.py twoop --check
```

Verbatim result:

```
  [FAIL] SDK file cfg/eq_cfg_hw.bin sha256 -- 46f4062d7ead839e... vs pin 41167491bffed465...
  [PASS] SDK file cfg_tool.bin sha256 -- 276579954f076886... vs pin 276579954f076886...
  [PASS] SDK file uboot.boot sha256 -- 4e3b4c220dc96641... vs pin 4e3b4c220dc96641...
```

**Exit code: 5.** Per-file granularity confirmed: the corrupted file fails
while the intact siblings still pass against their pins.

### Control — the same check without any override passes

```sh
python3 tools/build_app.py twoop --check
```

```
build_app: all prerequisites OK
```

**Exit code: 0.** (Without this control the negatives could be blamed on a
broken environment instead of the tampered inputs.)

### COLD-BUILD — forced cache-miss simulation, end to end

A CI cache miss means: fetch the tarball fresh, verify it, use it with zero
warm state. Reproduced locally as fetch → pin-verify → fresh extract → build
pointed ONLY at the fresh toolchain:

```sh
curl -fsSL --retry 3 -o <scratch>/fetch/tc-fresh.tar.xz \
  https://pkgman.jieliapp.com/s/linux-toolchain
sha256sum <scratch>/fetch/tc-fresh.tar.xz          # must equal the recorded pin
tar -xJf <scratch>/fetch/tc-fresh.tar.xz -C <scratch>/cold-tc-fresh
JIELI_TOOLCHAIN=<scratch>/cold-tc-fresh/jieli-linux-toolchains-20260730.1 \
  python3 tools/build_app.py twoop
cmp build/twoop.fwsc <canonical>/twoop.fwsc
```

Verbatim results:

```
a1545cddbc451a06bac43eb5cd96d831470c42a97c5c0b1f98879a20fc7647bd  tc-fresh.tar.xz   (== pin; 26,027,508 B; 5.6 s fetch)
clang version 4.0.1 () ()                                                        (fresh extract responds)
build_app: DONE  .../build/twoop.fwsc  (611892 B / 597.6 KiB)  identity FM-1_650  sha256 a4ac7a71ec0c169ee40249325b2a9a5efcb3e7153ff75ba3728e313d95136eeb
BYTE-IDENTICAL to canonical (a4ac7a71...)                                         (cmp: exit 0)
```

**Exit code: 0** throughout. Interpretation: a cold path produces the *same
bytes* as the warm/canonical path, and the integrity gate sits in front of it
(NEG-1/1b prove the gate fires on bad input). This is the local equivalent of
AC-9's "forced cache-miss run still succeeds"; the CI-side cache keys
(`jieli-tc-${hashFiles(get_toolchain.sh)}-v1`, `ac79-sdk-…-v1`) and the gitee
3× retry + SDK-commit assertion live in `pr-gate` and were exercised by the
green tag run 51227130476 and dry-run 51223043252.

### Identity-gate negatives (R5/AC-18 adjacency, re-run with this evidence)

```sh
python3 tools/make_catalog.py --check-identities FM-1_940 FM-1_941 FM-1_943   # must block
python3 tools/make_catalog.py --check-identities FM-1_651                     # must pass
```

```
FM-1_940: BLOCKED by sloopDX[ident=FM-1_93[0-689]|FM-1_940]; sloopDX[product=FM-1_940]
FM-1_941: BLOCKED by Bytemania[ident=FM-1_94[1-9]]
FM-1_943: BLOCKED by Bytemania[ident=FM-1_94[1-9]]; Bytemania[product=FM-1_943]
make_catalog: 3 candidates -> 3 blocked, 0 soft-flagged          -> EXIT 1
FM-1_651: FREE  (live hub: 1110 specific claims, 22 generic placeholders, 7 reserved)
make_catalog: 1 candidates -> 0 blocked, 0 soft-flagged          -> EXIT 0
```

Fail-closed confirmed against the **live** hub catalog at execution time.

### Honest limitations (what could NOT be run here, and why)

- **Runner-side `actions/cache` eviction**: truly forcing GitHub's runner cache
  to miss requires perturbing cache state on a GH runner (repo write / runner
  access) — not available from this host, and mutating shared CI state for a
  test would be rude at best. The cold-build simulation above exercises the
  identical assertion code path (`build_app.py --check` is what `pr-gate` and
  the fm1-build test step call) plus the fetch-integrity step fm1-build
  performs internally (`echo "$JIELI_SHA256 …" | sha256sum -c`).
- **Corrupting the REAL pinned SDK in place**: destructive and unnecessary —
  NEG-2 drives the same assertion through the `AC79_SDK` override with a fake
  tree; the real SDK was only ever read.
- **Device-side clauses of AC-9/AC-3/AC-4/AC-10** (real FM-1 install, updater
  behavior, WebMIDI session): blocked on the owner hardware window (HANDOFF
  Q1); releases stay honestly labeled `channel: beta` / prerelease until then.

---

## 3. M7 — scaffolder rehearsal (AC-5 doc-string drift)

Run in a throwaway sandbox **outside** the repo (copy of `tools/` + empty
`apps/`), so the real tree is never touched; sandbox removed afterwards.

Rehearsal 1 — the AC-5 literal command, bare (must teach, not dump argparse):

```sh
python3 tools/new_app.py scaffold demo
```

```
new_app: ERROR: --identity is REQUIRED (M7/AC-5 doc fix). True invocation:
  python3 tools/new_app.py scaffold myapp --identity FM-1_NN
where NN is an UNUSED two-digit root -- check first:
  python3 tools/make_catalog.py --check-identities FM-1_NN0 ... FM-1_NN9
then record the claim in docs/IDENTITIES.md before releasing.
EXIT=2
```

Rehearsal 2 — the true invocation (must succeed and create the skeleton):

```sh
python3 tools/new_app.py scaffold demo --identity FM-1_98
```

```
new_app: scaffolded apps/demo/ (identity root FM-1_98, store magic 0x59D11C5D)
next steps: 1. fill in apps/demo/app.json … 2. collision-check … 3. record the
claim … 4. build & render … 5. replace the placeholder logo.svg …
EXIT=0
apps/demo/{app.json,logo.svg,README.md,scripts/hello.txt,src/app.c}   (5 files)
```

Docs state the same requirement inline: `docs/ADDING-AN-APP.md` step 2 and
`docs/BUILDING.md` "New apps" both show `scaffold myapp --identity FM-1_NN`
(the latter annotated `# --identity REQUIRED`). The stale literal lives in
`spec/SPEC.md` AC-5, which this work order forbids rewriting in place — the
correction is recorded as an erratum in the SPEC §3 addendum instead.

Cleanup verified: sandbox directory removed; `git status` shows no stray app.

---

## 4. Tamper/evidence artifacts (retained OUTSIDE the repo, by design)

| Artifact | Role |
|---|---|
| `tc-clean.tar.xz` (26,027,508 B, `a1545cdd…`) | genuine download from the pkgman portal URL |
| `tc-tampered*.tar.xz` (`52c379e9…`, `014376bf…`) | single-byte tampers for NEG-1 |
| `fake-sdk/` (3 pinned filenames, one corrupted) | NEG-2 target; real SDK untouched |
| `cold-tc-fresh/`, `fetch/tc-fresh.tar.xz` | cold-build chain inputs |
| `canonical/twoop.fwsc` (`a4ac7a71…`) | warm-path reference for `cmp` |
| `neg1.txt`, `neg1b.txt`, `neg2.txt`, `neg1-repro.txt`, `cold-build.txt` | verbatim captured outputs quoted above |

None of these are committed: binaries + scratch state do not belong in the
tree, and the doc above carries everything needed to regenerate them.

---

## 5. Suite re-runs required by the work order (all green, 2026-12-23)

| Suite | Command | Result |
|---|---|---|
| Validator unit tests | `python3 -m unittest discover -s tests` | **Ran 17 tests … OK** (exit 0) |
| Catalog validation (repo/served file) | `python3 tools/validate_catalog.py site/catalog.json` | `OK — 1 firmware entry valid` (exit 0) |
| Generator self-check | `python3 tools/make_catalog.py --self-check site/catalog.json` | exit 0 |
| Vendored flasher JS tests | `node --test test/*.test.mjs` (in `site/flasher/`) | **32 tests, 21 pass, 0 fail, 11 skipped** — matches VENDORED.md's claimed result (skips = upstream `FLASHER_TEST_DATA` gating) |
| Python syntax guard (M7 changed `new_app.py`) | `python3 -m compileall -q tools/` | OK |
| Workflow YAML validity | `yaml.safe_load` ×3 | OK |
| Identity gate | §2 negatives above | exit 1 (blocked) / exit 0 (free) as required |

---

## 6. Anti-fabrication statement

Every sha256, size, exit code and output line in this document was produced by
the command shown, on this host, on 2026-12-23. Nothing was pasted from memory,
nothing was reconstructed after the fact, and the two hash values that appear
in more than one section (toolchain pin `a1545cdd…`, canonical dev package
`a4ac7a71…`) agree with `docs/BUILDING.md` and the released artifact chain
(documented in the verification report §2/§5 independently of this file).

*End of evidence record.*
