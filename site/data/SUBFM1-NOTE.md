# Why these two files live here

Upstream `jvitkauskas/m-flasher`'s web test suite (`web/test/formats.test.mjs`,
test "the manifest names each package by its hash…") cross-checks the packages in
`web/assets/manifest.json` against the bootloader binaries the desktop M-Flasher
bundles — files that live in the upstream repo's `data/` directory, *outside* `web/`.
SubFM-1 vendors only `web/` (into `site/flasher/`), so this directory reproduces the
minimal sibling layout the unmodified tests resolve (`site/flasher/test/../../data/`).

Files copied verbatim from upstream at pinned commit
`018e3de02f7395f576a5b49f183102e045d09535` (2026-12-20):

| File | Upstream path | Provenance (verified 2026-12-23) |
| --- | --- | --- |
| `bootloader-fm1.boot` | `data/bootloader-fm1.boot` | byte-identical (SHA-256 `9e6dd8b83c0f258e1533bea9a39bf1226a6ff4315bb4b4c730df89f6e3a33393`) to m-bootloader [v3.1](https://github.com/jvitkauskas/m-bootloader/releases/tag/v3.1) release asset `fm1-uboot.boot`, per that release's SHA256SUMS |
| `bootloader-smk37.boot` | `data/bootloader-smk37.boot` | byte-identical (SHA-256 `01ff8ec6694b6bff565d228bc69b6e4c215e4838e49c757d8f9ed04f17637bb7`) to v3.1 release asset `smk37-uboot.boot` |
| `NOTICE.md` | `data/NOTICE.md` | upstream's own bundled-files notice (MIT, © 2026 Julius Vitkauskas), kept verbatim |

They are test fixtures only — nothing in `site/flasher/` loads them at runtime.
They are **not** listed in SPEC §3's tree; this addition is flagged in the SubFM-1
PR (task T7) for owner/systems-side sign-off or a SPEC amendment. See also
[`site/flasher/VENDORED.md`](../flasher/VENDORED.md).
