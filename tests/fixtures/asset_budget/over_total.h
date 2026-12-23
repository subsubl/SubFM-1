/* TEST FIXTURE -- synthetic stand-in for an img2subcore.py-emitted
 * asset header. Not real art, not a real firmware payload; sizes and
 * sha256 digests are real SHA-256 values of fixture marker strings
 * (see tests/fixtures/README.md). Bodies are truncated stubs. */
/* SUBCORE-ASSET class=font name=FIX_FONT_C bytes=20480 sha256=2a545e157692f50c1ed018db18619354d9ab0d5fc878d15701db999859cf5156 src=fixture.png dither=none rle=on gen=img2subcore.py/1.0 */
static const uint16_t FIX_FONT_C[10240] = { 0x0000 };

/* SUBCORE-ASSET class=icon name=FIX_ICON_C bytes=7168 sha256=8f9b45dd5c9699703e0bfd2c2e04dc28098f0a9bcb7302bcb7df8957f712be13 src=fixture.png dither=none rle=on gen=img2subcore.py/1.0 */
static const uint16_t FIX_ICON_C[3584] = { 0x0000 };

/* SUBCORE-ASSET class=splash name=FIX_SPLASH_C bytes=15360 sha256=ded19c0c309a048664e576cd291c35a3b6cdb521f3e4d7b43db2659ae8187b76 src=fixture.png dither=none rle=on gen=img2subcore.py/1.0 */
static const uint16_t FIX_SPLASH_C[7680] = { 0x0000 };

/* SUBCORE-ASSET class=backdrop name=FIX_BG_C bytes=30720 sha256=1e9b2b6c3d7b6cdd0c7846f0aaad20597e761cb8c74bc88f15f1bdb4b2e1489d src=fixture.png dither=none rle=on gen=img2subcore.py/1.0 */
static const uint16_t FIX_BG_C[15360] = { 0x0000 }; /* 20+7+15+30 = 72 KiB total */
