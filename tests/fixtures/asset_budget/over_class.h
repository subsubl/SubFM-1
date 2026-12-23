/* TEST FIXTURE -- synthetic stand-in for an img2subcore.py-emitted
 * asset header. Not real art, not a real firmware payload; sizes and
 * sha256 digests are real SHA-256 values of fixture marker strings
 * (see tests/fixtures/README.md). Bodies are truncated stubs. */
/* SUBCORE-ASSET class=font name=FIX_FONT_B bytes=4096 sha256=706cb86d16130fdb61865d9250549fa94f212922ec36375c60d28f983d7a1f98 src=fixture.png dither=none rle=on gen=img2subcore.py/1.0 */
static const uint16_t FIX_FONT_B[2048] = { 0x0000 };

/* SUBCORE-ASSET class=backdrop name=FIX_BG_BIG bytes=40000 sha256=1b73de84687c736c1a00b7bf8c7b2138b8e6333b151323b257f11ce0aa644c11 src=fixture.png dither=none rle=on gen=img2subcore.py/1.0 */
static const uint16_t FIX_BG_BIG[20000] = { 0x0000 }; /* deliberately over 32 KiB */
