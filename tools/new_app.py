#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 SubFM-1 contributors (Prometheus lab)
"""Scaffold a new app: tools/new_app.py scaffold <id> --identity FM-1_NN [options]

--identity is REQUIRED (two digits, e.g. FM-1_65): it becomes board_prefix in
app.json, and minors 0-9 hang off it as release identities. Pick an UNUSED root:

    python3 tools/make_catalog.py --check-identities FM-1_NN0 ... FM-1_NN9

Creates apps/<id>/ with app.json (the only place metadata lives), a minimal
compilable src/app.c stub, README.md, an original placeholder logo.svg and a
starter host-test script. BEFORE your first release tag you must run the
collision check above and record the claim in docs/IDENTITIES.md (SPEC §11).

The scaffolder refuses to overwrite an existing app without --force, validates
the id and identity formats, and derives a unique per-app STORE_MAGIC so
settings never cross-read between apps. See docs/ADDING-AN-APP.md.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}$")
IDENTITY_ROOT_RE = re.compile(r"^FM-1_\d{2}$")  # fm1 boards only in v1 (SPEC §2)

APP_C_STUB = '''\
/* SPDX-License-Identifier: GPL-3.0-only */
/* {name}: scaffolded stub on SubCore. An app is one compilation unit: this file
 * replaces firmware/src/dinghy.c at build time (tools/build_app.py) and supplies
 * app_audio() + app_main() over SubCore's platform.c. Integer-only math, no
 * register access outside hal/, -Os is enforced by the build. See firmware/subcore/docs/API.md. */
#define APP_NAME "{name}"
static void app_idle(void) {{}}
#define LCD_IDLE app_idle
#include "platform.c"

static void app_audio(int32_t *out, uint32_t n)
{{
    (void)out; (void)n;  /* silence: the platform hands us zeroed buffers */
}}

static void app_main(void)
{{
    lcd_fill(0, 0, 240, 240, C_BLACK); lcd_sync();
    draw_text_box(0, 100, 240, &FONT_L, APP_NAME, C_WHITE, 1);
    draw_text_box(0, 140, 240, &FONT_S, "stub - replace me", C_WHITE, 1);
    for (;;)
        platform_poll();
}}
'''

LOGO_STUB = '''\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" width="96" height="96">
  <!-- PLACEHOLDER mark for {name}: replace with your own logo.
       SubCore rule: every fork/app carries its OWN mark; the designburg signet is not reused. -->
  <rect width="96" height="96" rx="18" fill="#101418"/>
  <path d="M28 64 L48 28 L68 64 Z" fill="none" stroke="#E2B342" stroke-width="5" stroke-linejoin="round"/>
</svg>
'''

README_STUB = '''\
# {name}

{description}

## Controls

| Control | Action |
| --- | --- |
| KEYS | (describe) |
| KNOB 1-4 | (describe) |
| HOME | (describe) |

## Build & install

    python3 tools/build_app.py {id}            # dev build -> build/{id}.fwsc
    python3 tools/build_app.py {id} --host-tests   # WAV + screen PNGs, no hardware

Install via the SubFM-1 web flasher (Chrome/Edge desktop) or the vendored
desktop installer `tools/fm1_install.py` (USB-MIDI). Back up your device first.

## Identity & licensing

Package identity family: `{root}x` (claimed in `docs/IDENTITIES.md`).
GPL-3.0-only, built on SubCore (fm-1-subcore); lineage credits per LICENSING.md.
Logo in this directory is an ORIGINAL placeholder -- replace it with your own mark.
'''

SCRIPT_STUB = '''\
# {name} host-test script (line syntax: SubCore tests/host.c read_script()).
# Times are ms from start; "shot" grabs the screen (PPM->PNG), "end" finishes.
6000 keys 0x80
7000 shot
9000 end
'''


def die(msg):
    print(f"new_app: ERROR: {msg}", file=sys.stderr)
    sys.exit(2)


IDENTITY_USAGE = """\
--identity is REQUIRED (M7/AC-5 doc fix). True invocation:
  python3 tools/new_app.py scaffold myapp --identity FM-1_NN
where NN is an UNUSED two-digit root -- check first:
  python3 tools/make_catalog.py --check-identities FM-1_NN0 ... FM-1_NN9
then record the claim in docs/IDENTITIES.md before releasing."""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scaffold", help="create apps/<id>/ from the template")
    sc.add_argument("app_id")
    sc.add_argument("--identity", metavar="FM-1_NN", default=None,
                    help="identity ROOT for this app (two digits; minors 0-9 hang off it). "
                         "REQUIRED. Run --check-identities and record the claim in "
                         "docs/IDENTITIES.md before releasing.")
    sc.add_argument("--name", help="display name (default: id uppercased)")
    sc.add_argument("--description", default="A new SubFM-1 app (describe me).")
    sc.add_argument("--author", default="REPLACE-ME (your name / org)")
    sc.add_argument("--force", action="store_true", help="overwrite an existing apps/<id>/")
    a = ap.parse_args()
    if a.cmd != "scaffold":
        die(f"unknown command {a.cmd}")
    # M7: explicit required-check with the teaching message (argparse's bare
    # "the following arguments are required" told AC-5 readers nothing actionable).
    if not a.identity:
        die(IDENTITY_USAGE)

    app_id = a.app_id
    if not APP_ID_RE.match(app_id):
        die(f"id {app_id!r} must match ^[a-z0-9][a-z0-9-]{{1,30}}$")
    root = a.identity.upper()
    if not IDENTITY_ROOT_RE.match(root):
        die(f"--identity {a.identity!r} must look like FM-1_NN (two digits) for fm1-board apps")
    d = ROOT / "apps" / app_id
    if d.exists() and not a.force:
        die(f"apps/{app_id} already exists (use --force to overwrite)")
    # unique per-app store magic, derived deterministically from the id
    magic = 0x53464D31 ^ (int.from_bytes(hashlib.sha256(app_id.encode()).digest()[:4], "big") & 0x0FFFFFFF)
    if magic == 0x54574F50:  # never reuse TWOOP's magic
        magic ^= 0x01000000
    name = a.name or app_id.upper()
    family = re.sub(r"[^A-Z0-9]", "", name.upper())[:7] or "APP"

    (d / "src").mkdir(parents=True, exist_ok=True)
    (d / "scripts").mkdir(exist_ok=True)
    app_json = {
        "id": app_id,
        "name": name,
        "version": "0.1",
        "author": a.author,
        "license": "GPL-3.0-only",
        "description": a.description,
        "tagline": a.description.split(". ")[0][:100],
        "tags": ["synth"],
        "min_subcore": "subcore-v0.1",
        "channel": "beta",
        "product": root + "0",
        "board_prefix": root,
        "data_family": family,
        "screen_name": name[:16],
        "screen_colour": "0x471A",
        "screen_colour2": "0x755F",
        "store_magic": f"0x{magic:08X}",
        "package_stem": app_id,
        "boards": ["fm1"],
        "source": f"https://github.com/subsubl/SubFM-1/tree/main/apps/{app_id}",
        "homepage": f"https://subsubl.github.io/SubFM-1/app/{app_id}/",
        "credits": "Built on SubCore (fm-1-subcore), inheriting the Felucca/SLOOP/Dinghy lineage; "
                   "credits per LICENSING.md.",
        "features": [],
    }
    (d / "app.json").write_text(json.dumps(app_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (d / "src" / "app.c").write_text(APP_C_STUB.format(name=name), encoding="utf-8")
    (d / "logo.svg").write_text(LOGO_STUB.format(name=name), encoding="utf-8")
    (d / "README.md").write_text(README_STUB.format(name=name, id=app_id, description=a.description, root=root),
                                 encoding="utf-8")
    (d / "scripts" / "hello.txt").write_text(SCRIPT_STUB.format(name=name), encoding="utf-8")

    print(f"new_app: scaffolded apps/{app_id}/ (identity root {root}, store magic 0x{magic:08X})")
    print("next steps:")
    print(f"  1. fill in apps/{app_id}/app.json (author, description, tags, credits) and src/app.c")
    print(f"  2. collision-check the family BEFORE any release tag:")
    print(f"       python3 tools/make_catalog.py --check-identities " +
          " ".join(f"{root}{i}" for i in range(10)))
    print(f"  3. record the claim + evidence in docs/IDENTITIES.md (SPEC §11)")
    print(f"  4. build & render:  python3 tools/build_app.py {app_id} --host-tests")
    print(f"  5. replace the placeholder logo.svg with your own mark (SubCore rule)")


if __name__ == "__main__":
    main()