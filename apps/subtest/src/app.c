/* SPDX-License-Identifier: GPL-3.0-only */
/* SUBTEST: a precision subwoofer/LF test instrument on an FM-1 — five generators
 * (fixed sine, log sweep, burst, pink-ish noise, dual-tone IMD probe), numbers on
 * screen, every parameter change riding a glide or a ramp so nothing ever clicks.
 *
 *   KNOB 1   frequency: 20.0..200.0 Hz, log-spaced rungs with continuous traversal
 *   KNOB 2   level: -48..0 dB linear-in-dB scale, master-gain GLIDE between changes
 *   KNOB 3   pattern: SINE / SWEEP / BURST / NOISE / IMD (five zones over the knob)
 *   KNOB 4   the contextual knob: fine trim (+/-50 cents, SINE/IMD) | sweep duration
 *            (1.3..19.1 s, 10.0 s at mid) | burst cycles (1..16) | noise bandwidth
 *            (30 Hz..3 kHz corner, 100x over the knob)
 *   KEYS     the twelve white keys nudge frequency semitone-wise (each key carries
 *            its scale-degree offset from the bed centre, cumulative, clamped to
 *            +/-12 semitones; the resulting frequency is what the screen shows).
 *            PLAY = trigger/stop. HOME = silence-with-fade (and resets the trim).
 *   USB-MIDI (EXPERIMENTAL): note-on triggers at the note folded into 20..200 Hz,
 *            CC7 = level. The host acceptance script never exercises this path.
 *
 * Audio-discipline posture (this app is a first-class consumer of the SubCore Audio
 * Guarantee, SUBWOOFER-MASTERPLAN.md §3): every ISR-visible parameter change rides a
 * glide or an exact-endpoint ramp implemented IN-APP below —
 *   P1  normal render-and-copy: app_audio() fills every frame of every half, always
 *       (the idle state writes explicit zeros; nothing is ever left unfilled).
 *   P2  shed-with-fade taste: pattern swaps dip the envelope over 8 ms and reset
 *       generator state ONLY at envelope zero; re-trigger is a dip-to-self.
 *       TODO(audio-phase-1): core shed_req helper replaces the local dip.
 *   P3  silence-while-free with faded re-entry: re-entry ramps up over ~10 ms (the
 *       policy floor is 2 ms; TWOOP's ATK_STEP constant, reused, with margin).
 *   P4  musical stop, never abrupt: every stop path is a bounded linear ramp to
 *       exact zero (release ~30 ms, HOME ~800 ms); nothing is ever cut.
 *   C5  click-free parameter plane: instantaneous swaps of ISR-visible state are a
 *       contract violation — audited by construction: assignments to the active
 *       envelopes / increment / filter state happen ONLY inside the primitive
 *       branches below or at envelope-zero moments (grep-auditable: "g_run",
 *       "g_lvl", "->inc", "->na", "->nc").
 *   E3  host-audit expectation: zero STEP findings across scripted knob moves — the
 *       per-sample gain glide is the obervave 3.7 / master_gain.h lineage.
 *       TODO(audio-phase-1): swap the local glide for the core master-gain helper.
 * Chip rules (docs/RULES.md): integers only, no float, no 64-bit division, -Os safe.
 * Erratum-aware inner loop (SILICON-AUDIO-DOCS.md §5): no mul64 among halfword loads
 * — the 16-bit tables (SIN/LADDER/SWEEPF/NBW/...) feed 32-bit arithmetic only; the
 * single u64 multiply lives in the display path at UI rate; popcnt is not used.
 * One 32-bit division exists at event time (fade-step setup), never per sample.
 * Tables are generated OFFLINE by scripts/gen_tables.py and embedded as const
 * (playbook §5.2, "build replaces boot") — stronger than boot-compute: no init
 * race, no RAM cost, regenerable + drift-checked by apps/subtest/tests.
 *
 * Nothing is kept between power-offs: v0.1 has no settings (store.h untouched ->
 * zero anchor risk), the knobs restart gentle, and the engine boots SILENT.
 * The MASTER knob is the platform's, as always.
 */
#define APP_NAME "SUBTEST"
static void app_idle(void) {}
#define LCD_IDLE app_idle
#include "platform.c"

/* @ENGINE_BEGIN */
#define NP 4u                                  /* the four knobs: freq, level, pattern, context */

/* ---- shared with the audio ISR: one writer each (docs/RULES.md concurrency) ---- */
static volatile uint32_t P[NP] = {61, 100, 10, 64};   /* knobs 0..127, main loop writes:
                                            60.5 Hz / -11.7 dB / SINE zone / mid context */
static volatile uint32_t pub_inc;                    /* the sounding phase increment (display source) */
static volatile uint32_t pub_state;                   /* bit0 run, bit1 fading, bit2 dip, bit3 midi-pitch */
static volatile uint32_t pub_semi;                    /* key trim, biased +12 (0..24) */
static volatile uint32_t pub_zone;                    /* pattern zone 0..4 */
static volatile uint32_t load_peak;                   /* the longest app_audio call, in timer ticks */
static volatile uint32_t midi_inc_ovr, midi_lvl_ovr;  /* experimental MIDI mailboxes: main writes, ISR reads */

#define Z_SINE 0u
#define Z_SWEEP 1u
#define Z_BURST 2u
#define Z_NOISE 3u
#define Z_IMD 4u
#define NZONES 5u

/* the FM-1 keyboard: the low row (the white keys). Bit n of fm1_in.notes = the n-th
 * semitone from the lowest key (bit 0 = F3 .. bit 26 = G5). The 12 first white keys:
 * bits 0 2 4 6 7 9 11 12 14 16 18 19. Their C-major degree offsets {0,2,4,5,7,9,11,
 * 12,14,16,17,19} minus 10 give each key its nudge quantum: the low keys pull the
 * frequency down, the high keys push it up, one press = one cumulative nudge. */
static const uint8_t KB[12] = {0, 2, 4, 6, 7, 9, 11, 12, 14, 16, 18, 19};
static const int8_t KDELTA[12] = {-10, -8, -6, -5, -3, -1, 1, 2, 3, 5, 7, 9};
#define NKEYS 12u

/* events: main loop is the only writer, the ISR the only reader (32-slot ring) */
#define EV_PLAY 64u
#define EV_HOME 65u
#define EV_MNOTE 66u
#define EV_MCC 69u
#define EV_CLRF 67u
#define EV_CLRL 68u
static volatile uint32_t ev_q[32], ev_w, ev_r;
static void ev_post(uint32_t e)
{
    uint32_t w = ev_w;
    if (w - ev_r >= 31u) return;
    ev_q[w & 31u] = e;
    ev_w = w + 1u;
}

/* === BEGIN GENERATED TABLES (scripts/gen_tables.py — regenerate, do not hand-edit) === */
/* Values computed by scripts/gen_tables.py (host float reference math) and
 * embedded per docs/RULES.md + SILICON-AUDIO-DOCS.md §5.2. Regenerate with:
 *     python3 scripts/gen_tables.py --write      (verify: --check)
 * All tables are const (flash/XIP, no RAM). Frequencies are in 0.1 Hz units. */

static const int16_t SIN[512] = {
    0, 402, 804, 1206, 1608, 2009, 2410, 2811,
    3212, 3612, 4011, 4410, 4808, 5205, 5602, 5998,
    6393, 6786, 7179, 7571, 7962, 8351, 8739, 9126,
    9512, 9896, 10278, 10659, 11039, 11417, 11793, 12167,
    12539, 12910, 13279, 13645, 14010, 14372, 14732, 15090,
    15446, 15800, 16151, 16499, 16846, 17189, 17530, 17869,
    18204, 18537, 18868, 19195, 19519, 19841, 20159, 20475,
    20787, 21096, 21403, 21705, 22005, 22301, 22594, 22884,
    23170, 23452, 23731, 24007, 24279, 24547, 24811, 25072,
    25329, 25582, 25832, 26077, 26319, 26556, 26790, 27019,
    27245, 27466, 27683, 27896, 28105, 28310, 28510, 28706,
    28898, 29085, 29268, 29447, 29621, 29791, 29956, 30117,
    30273, 30424, 30571, 30714, 30852, 30985, 31113, 31237,
    31356, 31470, 31580, 31685, 31785, 31880, 31971, 32057,
    32137, 32213, 32285, 32351, 32412, 32469, 32521, 32567,
    32609, 32646, 32678, 32705, 32728, 32745, 32757, 32765,
    32767, 32765, 32757, 32745, 32728, 32705, 32678, 32646,
    32609, 32567, 32521, 32469, 32412, 32351, 32285, 32213,
    32137, 32057, 31971, 31880, 31785, 31685, 31580, 31470,
    31356, 31237, 31113, 30985, 30852, 30714, 30571, 30424,
    30273, 30117, 29956, 29791, 29621, 29447, 29268, 29085,
    28898, 28706, 28510, 28310, 28105, 27896, 27683, 27466,
    27245, 27019, 26790, 26556, 26319, 26077, 25832, 25582,
    25329, 25072, 24811, 24547, 24279, 24007, 23731, 23452,
    23170, 22884, 22594, 22301, 22005, 21705, 21403, 21096,
    20787, 20475, 20159, 19841, 19519, 19195, 18868, 18537,
    18204, 17869, 17530, 17189, 16846, 16499, 16151, 15800,
    15446, 15090, 14732, 14372, 14010, 13645, 13279, 12910,
    12539, 12167, 11793, 11417, 11039, 10659, 10278, 9896,
    9512, 9126, 8739, 8351, 7962, 7571, 7179, 6786,
    6393, 5998, 5602, 5205, 4808, 4410, 4011, 3612,
    3212, 2811, 2410, 2009, 1608, 1206, 804, 402,
    0, -402, -804, -1206, -1608, -2009, -2410, -2811,
    -3212, -3612, -4011, -4410, -4808, -5205, -5602, -5998,
    -6393, -6786, -7179, -7571, -7962, -8351, -8739, -9126,
    -9512, -9896, -10278, -10659, -11039, -11417, -11793, -12167,
    -12539, -12910, -13279, -13645, -14010, -14372, -14732, -15090,
    -15446, -15800, -16151, -16499, -16846, -17189, -17530, -17869,
    -18204, -18537, -18868, -19195, -19519, -19841, -20159, -20475,
    -20787, -21096, -21403, -21705, -22005, -22301, -22594, -22884,
    -23170, -23452, -23731, -24007, -24279, -24547, -24811, -25072,
    -25329, -25582, -25832, -26077, -26319, -26556, -26790, -27019,
    -27245, -27466, -27683, -27896, -28105, -28310, -28510, -28706,
    -28898, -29085, -29268, -29447, -29621, -29791, -29956, -30117,
    -30273, -30424, -30571, -30714, -30852, -30985, -31113, -31237,
    -31356, -31470, -31580, -31685, -31785, -31880, -31971, -32057,
    -32137, -32213, -32285, -32351, -32412, -32469, -32521, -32567,
    -32609, -32646, -32678, -32705, -32728, -32745, -32757, -32765,
    -32767, -32765, -32757, -32745, -32728, -32705, -32678, -32646,
    -32609, -32567, -32521, -32469, -32412, -32351, -32285, -32213,
    -32137, -32057, -31971, -31880, -31785, -31685, -31580, -31470,
    -31356, -31237, -31113, -30985, -30852, -30714, -30571, -30424,
    -30273, -30117, -29956, -29791, -29621, -29447, -29268, -29085,
    -28898, -28706, -28510, -28310, -28105, -27896, -27683, -27466,
    -27245, -27019, -26790, -26556, -26319, -26077, -25832, -25582,
    -25329, -25072, -24811, -24547, -24279, -24007, -23731, -23452,
    -23170, -22884, -22594, -22301, -22005, -21705, -21403, -21096,
    -20787, -20475, -20159, -19841, -19519, -19195, -18868, -18537,
    -18204, -17869, -17530, -17189, -16846, -16499, -16151, -15800,
    -15446, -15090, -14732, -14372, -14010, -13645, -13279, -12910,
    -12539, -12167, -11793, -11417, -11039, -10659, -10278, -9896,
    -9512, -9126, -8739, -8351, -7962, -7571, -7179, -6786,
    -6393, -5998, -5602, -5205, -4808, -4410, -4011, -3612,
    -3212, -2811, -2410, -2009, -1608, -1206, -804, -402
};
/* 512-point full-wave Q15 sine; linear interpolation (8-bit fraction). */

static const uint16_t LADDER[128] = {
    200, 204, 207, 211, 215, 219, 223, 227,
    231, 235, 240, 244, 249, 253, 258, 263,
    267, 272, 277, 282, 287, 293, 298, 303,
    309, 315, 320, 326, 332, 338, 345, 351,
    357, 364, 370, 377, 384, 391, 398, 406,
    413, 421, 428, 436, 444, 452, 461, 469,
    478, 486, 495, 504, 513, 523, 532, 542,
    552, 562, 572, 583, 594, 604, 615, 627,
    638, 650, 662, 674, 686, 699, 712, 725,
    738, 751, 765, 779, 793, 808, 823, 838,
    853, 869, 885, 901, 917, 934, 951, 968,
    986, 1004, 1023, 1041, 1060, 1080, 1099, 1120,
    1140, 1161, 1182, 1204, 1226, 1248, 1271, 1294,
    1318, 1342, 1367, 1392, 1417, 1443, 1470, 1496,
    1524, 1552, 1580, 1609, 1638, 1668, 1699, 1730,
    1762, 1794, 1827, 1860, 1894, 1929, 1964, 2000
};
/* KNOB1 log rungs, 20.0..200.0 Hz (128 log-spaced steps; the smoothed knob
 * position lerps between rungs = the fine traversal; ratio/step = 10^(1/127)). */

static const uint32_t SEMITRIM[25] = {
    16384, 17358, 18390, 19484,
    20643, 21870, 23170, 24548,
    26008, 27554, 29193, 30929,
    32768, 34716, 36781, 38968,
    41285, 43740, 46341, 49097,
    52016, 55109, 58386, 61858,
    65536
};
/* White-key nudge factors Q15: SEMITRIM[t+12] = 2^(t/12), t = -12..+12 semitones. */

static const uint16_t TRIM[128] = {
    31828, 31842, 31857, 31871, 31886, 31900, 31915, 31929,
    31944, 31958, 31973, 31988, 32002, 32017, 32031, 32046,
    32060, 32075, 32090, 32104, 32119, 32133, 32148, 32163,
    32177, 32192, 32207, 32221, 32236, 32251, 32265, 32280,
    32295, 32309, 32324, 32339, 32353, 32368, 32383, 32398,
    32412, 32427, 32442, 32457, 32471, 32486, 32501, 32516,
    32530, 32545, 32560, 32575, 32590, 32604, 32619, 32634,
    32649, 32664, 32679, 32694, 32708, 32723, 32738, 32753,
    32768, 32783, 32798, 32813, 32828, 32843, 32858, 32872,
    32887, 32902, 32917, 32932, 32947, 32962, 32977, 32992,
    33007, 33022, 33037, 33052, 33067, 33082, 33098, 33113,
    33128, 33143, 33158, 33173, 33188, 33203, 33218, 33233,
    33248, 33264, 33279, 33294, 33309, 33324, 33339, 33354,
    33370, 33385, 33400, 33415, 33430, 33446, 33461, 33476,
    33491, 33506, 33522, 33537, 33552, 33567, 33583, 33598,
    33613, 33629, 33644, 33659, 33675, 33690, 33705, 33721
};
/* KNOB4 fine trim (SINE/IMD): +/-50 cents over the knob, Q15; index 64 = unity. */

static const uint16_t SWEEPF[256] = {
    200, 202, 204, 205, 207, 209, 211, 213,
    215, 217, 219, 221, 223, 225, 227, 229,
    231, 233, 235, 237, 240, 242, 244, 246,
    248, 251, 253, 255, 258, 260, 262, 265,
    267, 269, 272, 274, 277, 279, 282, 284,
    287, 290, 292, 295, 298, 300, 303, 306,
    309, 311, 314, 317, 320, 323, 326, 329,
    332, 335, 338, 341, 344, 347, 350, 353,
    356, 360, 363, 366, 370, 373, 376, 380,
    383, 387, 390, 394, 397, 401, 404, 408,
    412, 416, 419, 423, 427, 431, 435, 439,
    443, 447, 451, 455, 459, 463, 467, 472,
    476, 480, 485, 489, 493, 498, 502, 507,
    512, 516, 521, 526, 530, 535, 540, 545,
    550, 555, 560, 565, 570, 575, 580, 586,
    591, 596, 602, 607, 613, 618, 624, 630,
    635, 641, 647, 653, 659, 665, 671, 677,
    683, 689, 695, 702, 708, 714, 721, 727,
    734, 741, 747, 754, 761, 768, 775, 782,
    789, 796, 803, 811, 818, 825, 833, 841,
    848, 856, 864, 871, 879, 887, 895, 904,
    912, 920, 928, 937, 945, 954, 962, 971,
    980, 989, 998, 1007, 1016, 1025, 1035, 1044,
    1053, 1063, 1073, 1082, 1092, 1102, 1112, 1122,
    1132, 1143, 1153, 1163, 1174, 1185, 1195, 1206,
    1217, 1228, 1239, 1251, 1262, 1273, 1285, 1297,
    1308, 1320, 1332, 1344, 1356, 1369, 1381, 1394,
    1406, 1419, 1432, 1445, 1458, 1471, 1485, 1498,
    1512, 1525, 1539, 1553, 1567, 1582, 1596, 1610,
    1625, 1640, 1655, 1670, 1685, 1700, 1715, 1731,
    1747, 1762, 1778, 1795, 1811, 1827, 1844, 1861,
    1877, 1895, 1912, 1929, 1947, 1964, 1982, 2000
};
/* Log-sweep rungs 20.0..200.0 Hz (one decade, 256 rungs; Q8 positions lerp). */

static const uint16_t GAIN[128] = {
    130, 136, 142, 149, 155, 162, 169, 177,
    185, 193, 202, 211, 220, 230, 240, 251,
    262, 273, 285, 298, 311, 325, 340, 355,
    371, 387, 404, 422, 441, 461, 481, 503,
    525, 548, 573, 598, 625, 653, 682, 712,
    744, 777, 811, 847, 885, 924, 965, 1008,
    1053, 1100, 1149, 1200, 1253, 1309, 1367, 1428,
    1492, 1558, 1627, 1700, 1775, 1854, 1937, 2023,
    2113, 2207, 2305, 2408, 2515, 2626, 2743, 2865,
    2993, 3126, 3265, 3410, 3562, 3720, 3886, 4058,
    4239, 4427, 4624, 4830, 5045, 5269, 5503, 5748,
    6004, 6271, 6550, 6841, 7145, 7463, 7795, 8142,
    8504, 8882, 9277, 9690, 10120, 10571, 11041, 11532,
    12045, 12580, 13140, 13724, 14334, 14972, 15638, 16333,
    17060, 17818, 18611, 19439, 20303, 21206, 22149, 23134,
    24163, 25238, 26360, 27533, 28757, 30036, 31372, 32767
};
static const int16_t DBX10[128] = {
    -480, -476, -472, -469, -465, -461, -457, -454,
    -450, -446, -442, -438, -435, -431, -427, -423,
    -420, -416, -412, -408, -404, -401, -397, -393,
    -389, -386, -382, -378, -374, -370, -367, -363,
    -359, -355, -351, -348, -344, -340, -336, -333,
    -329, -325, -321, -317, -314, -310, -306, -302,
    -299, -295, -291, -287, -283, -280, -276, -272,
    -268, -265, -261, -257, -253, -249, -246, -242,
    -238, -234, -231, -227, -223, -219, -215, -212,
    -208, -204, -200, -197, -193, -189, -185, -181,
    -178, -174, -170, -166, -163, -159, -155, -151,
    -147, -144, -140, -136, -132, -129, -125, -121,
    -117, -113, -110, -106, -102, -98, -94, -91,
    -87, -83, -79, -76, -72, -68, -64, -60,
    -57, -53, -49, -45, -42, -38, -34, -30,
    -26, -23, -19, -15, -11, -8, -4, 0
};
/* KNOB2: linear-in-dB scale -48..0 dB (Q15 gain + dB x10 readout). */

static const uint16_t NBW[128] = {
    140, 145, 150, 156, 162, 167, 174, 180,
    187, 194, 201, 208, 216, 224, 232, 240,
    249, 258, 268, 278, 288, 299, 310, 321,
    333, 345, 358, 371, 384, 398, 413, 428,
    444, 460, 477, 495, 513, 531, 551, 571,
    592, 614, 636, 659, 683, 708, 734, 761,
    789, 818, 847, 878, 910, 943, 978, 1013,
    1050, 1088, 1128, 1168, 1211, 1255, 1300, 1347,
    1396, 1446, 1498, 1552, 1608, 1666, 1726, 1788,
    1852, 1918, 1987, 2058, 2131, 2207, 2286, 2367,
    2451, 2538, 2628, 2721, 2817, 2916, 3019, 3125,
    3234, 3347, 3464, 3585, 3709, 3838, 3971, 4108,
    4249, 4395, 4546, 4701, 4861, 5026, 5196, 5371,
    5552, 5738, 5929, 6126, 6329, 6538, 6752, 6973,
    7200, 7433, 7673, 7919, 8171, 8430, 8696, 8969,
    9248, 9534, 9828, 10128, 10435, 10749, 11069, 11397
};
static const uint16_t COMPN[128] = {
    150, 147, 145, 142, 139, 137, 134, 132,
    130, 127, 125, 123, 120, 118, 116, 114,
    112, 110, 108, 106, 104, 102, 100, 99,
    97, 95, 93, 92, 90, 89, 87, 85,
    84, 82, 81, 79, 78, 77, 75, 74,
    73, 71, 70, 69, 68, 66, 65, 64,
    63, 62, 61, 59, 58, 57, 56, 55,
    54, 53, 52, 51, 50, 50, 49, 48,
    47, 46, 45, 44, 44, 43, 42, 41,
    41, 40, 39, 38, 38, 37, 36, 36,
    35, 35, 34, 33, 33, 32, 32, 31,
    30, 30, 29, 29, 28, 28, 27, 27,
    26, 26, 25, 25, 24, 24, 24, 23,
    23, 22, 22, 22, 21, 21, 20, 20,
    20, 19, 19, 19, 18, 18, 18, 17,
    17, 17, 16, 16, 16, 16, 15, 15
};
static const uint16_t FCHZ[128] = {
    30, 31, 32, 33, 35, 36, 37, 39,
    40, 42, 43, 45, 46, 48, 50, 52,
    54, 56, 58, 60, 62, 64, 67, 69,
    72, 74, 77, 80, 83, 86, 89, 92,
    96, 99, 103, 107, 111, 115, 119, 123,
    128, 133, 138, 143, 148, 153, 159, 165,
    171, 177, 184, 191, 198, 205, 213, 220,
    229, 237, 246, 255, 264, 274, 284, 295,
    305, 317, 328, 341, 353, 366, 380, 394,
    408, 423, 439, 455, 472, 489, 508, 526,
    546, 566, 587, 608, 631, 654, 678, 703,
    729, 756, 784, 813, 843, 874, 907, 940,
    975, 1011, 1048, 1087, 1127, 1169, 1212, 1257,
    1303, 1351, 1401, 1453, 1506, 1562, 1620, 1679,
    1741, 1806, 1872, 1942, 2013, 2088, 2165, 2245,
    2327, 2413, 2503, 2595, 2691, 2790, 2893, 3000
};
/* KNOB4 (noise): one-pole alpha (Q15, 30 Hz..3 kHz corner) + Q4 crest compensation
 * holding the RMS target at NOISE_RMS_Q15 across the bandwidth; FCHZ = corner Hz. */

static const uint32_t NOTE_INC[128] = {
    796254, 843601, 893765, 946911,
    1003217, 1062871, 1126073, 1193033,
    1263974, 1339134, 1418763, 1503127,
    1592507, 1687203, 1787529, 1893821,
    2006434, 2125742, 2252146, 2386065,
    2527948, 2678268, 2837526, 3006254,
    3185015, 3374406, 3575058, 3787642,
    4012867, 4251485, 4504291, 4772130,
    5055896, 5356535, 5675051, 6012507,
    6370030, 6748811, 7150117, 7575285,
    8025735, 8502970, 9008582, 9544261,
    10111792, 10713070, 11350103, 12025015,
    12740059, 13497623, 14300233, 15150569,
    16051469, 17005939, 18017165, 19088521,
    20223584, 21426141, 22700205, 24050030,
    25480119, 26995246, 28600467, 30301139,
    32102938, 34011878, 36034330, 38177043,
    40447168, 42852281, 45400411, 48100060,
    50960238, 53990491, 57200933, 60602278,
    64205876, 68023757, 72068660, 76354085,
    80894335, 85704563, 90800821, 96200119,
    101920476, 107980983, 114401866, 121204555,
    128411753, 136047513, 144137319, 152708170,
    161788671, 171409126, 181601643, 192400238,
    203840952, 215961966, 228803732, 242409110,
    256823506, 272095026, 288274639, 305416341,
    323577341, 342818251, 363203285, 384800477,
    407681904, 431923931, 457607465, 484818220,
    513647012, 544190053, 576549277, 610832681,
    647154683, 685636503, 726406571, 769600953,
    815363807, 863847862, 915214929, 969636441,
    1027294024, 1088380105, 1153098554, 1221665363
};
/* USB-MIDI note -> phase increment (experimental trigger; folded into the band). */

#define FX_LO 200u            /* band floor: 20.0 Hz in 0.1 Hz units */
#define FX_HI 2000u            /* band ceiling: 200.0 Hz */
#define INC_X10_Q7 1246612u    /* f_x10 * 2^32/(10*FS); rel. err 1.42e-07 */
#define INC_MIN 1947831u          /* phase increment of 20.0 Hz */
#define INC_MAX 19478312u          /* phase increment of 200.0 Hz */
#define DISP_INV 27563u        /* f_x10 = (inc*DISP_INV + 1<<27) >> 28 */
#define DISP_SHIFT 28
#define F2_INC 681740841u            /* 7000 Hz phase increment (IMD probe) */
#define IMD_A1_Q15 26214u    /* 4:1 amplitude ratio low:high */
#define IMD_A2_Q15 6553u
#define NOISE_SEED 2654435769u    /* fixed: reproducible host renders */
#define NOISE_RMS_Q15 8192              /* RMS target pre-gain (crest headroom) */
/* === END GENERATED TABLES === */

/* ---- engine state (ISR-private; the published volatiles above are the interface) */
typedef struct {
    uint32_t ph, ph2;               /* oscillators: main tone (+ 7 kHz IMD partner) */
    uint32_t inc, inc_tgt;          /* glided phase increment of the main tone */
    int32_t g_lvl, g_lvl_tgt;       /* KNOB2 gain, Q15, per-sample glide (C5) */
    int32_t g_run;                  /* run envelope Q15: attack / release / dip / HOME */
    int32_t g_pat;                  /* pattern envelope Q15: sweep fades, burst shaping */
    int32_t na, na_tgt;             /* noise one-pole alpha Q15, slewed (C5 strict) */
    int32_t nc, nc_tgt;             /* noise crest compensation Q4, slewed (C5 strict) */
    int32_t ks[NP];                 /* knobs, smoothed Q16 (block rate) */
    uint8_t st;                     /* ST_* */
    uint8_t zone, zone_next;        /* current pattern, pattern the dip is headed for */
    int8_t trim;                    /* key nudge trim, SIGNED semitones (-12..+12): zero-init is
                                       neutral, so a cold boot is on-pitch by construction */
    uint8_t mf_act, ml_act;         /* MIDI pitch / level overrides active (ISR-owned, set on
                                       event drain — every ISR-visible change stays event-mediated) */
    uint32_t sw_pos, sw_err, sw_den, sw_n, sw_top;  /* sweep: Bresenham position (Q8 of a
                                            decade), error accumulator, period in samples,
                                            samples since trigger, sample index of the top */
    uint32_t bu_wraps, bu_n, bu_tgt; /* burst: completed cycles, envelope samples, cycle target */
    uint8_t bu_ph;                  /* burst envelope phase: 0 rise, 1 hold, 2 fall */
    uint32_t hm_q8, hm_step;        /* HOME fade: Q15-envelope x256 accumulator + per-sample step */
    uint32_t dip_q8, dip_step;      /* pattern-swap dip: same machinery, 8 ms each way */
    uint32_t rng;                   /* noise PRNG state (xorshift32) */
    int32_t ny;                     /* noise filter state */
} eng_t;
static eng_t E;

#define ST_STOP 0u
#define ST_RUN 1u
#define ST_DIPO 2u
#define ST_DIPI 3u
#define ST_HOME 4u
#define ST_REL 5u

#define ATK_STEP 74                        /* 32768/441: the re-entry ramp reaches full in ~10 ms
                                              (P3 floor is 2 ms; TWOOP's attack constant, reused) */
#define REL_STEP 25                        /* the stop release: 32768/25 = 1311 samples = ~30 ms to exact 0 */
#define FI_STEP 25                         /* sweep fade-in step: ~30 ms (1311 samples) */
#define FO_STEP 9                          /* sweep fade-out step: ~83 ms (3641 samples) */
#define B_RISE 249                         /* burst envelope rise: 32768/249 = 132 samples = ~3 ms */
#define B_FALL 75                          /* burst envelope fall: 32768/75 = 437 samples = ~10 ms */
#define HM_LEN (800u * 44100u / 1000u)     /* HOME: 800 ms linear fade to exact zero */
#define DIP_LEN (8u * 44100u / 1000u)      /* pattern-swap dip: 8 ms each way */
#define INC_SLEW 12                        /* increment glide: >>12 => 4096 units/sample; a full-band
                                              jump ports over in ~130 ms, one rung in ~2 ms. Snap
                                              threshold = one slew step => residual < 4096 inc-units
                                              = < 0.042 Hz, below the 0.1 Hz display quantum */
#define LVL_SLEW 9                         /* gain glide: >>9 => tau ~11.6 ms; max 64 LSB/sample,
                                              far below the JUMP detection floor — knob steps cannot click */
#define COEF_SLEW 6                        /* noise coefficient slew: tau ~1.2 ms */
#define SIL 2                              /* glide snap threshold: below this the value settles exactly */

#ifdef SUBTEST_TRACE
/* Host-only diagnostic harness (never compiled into a device or release build):
 * dumps engine state at events, state changes, and the head of each rendered half.
 * Build with: cc ... -DDINGTY_HOST -DSUBTEST_TRACE (see apps/subtest/README.md). */
#include <stdio.h>
static void tr_dump(const eng_t *e, const char *why)
{
    fprintf(stderr, "[tr %s] st=%u zone=%u trim=%d mf=%u ml=%u kn=[%d,%d,%d,%d] "
                    "inc=%u tgt=%u gp=%d gr=%d gl=%d na=%d nc=%d "
                    "sw=%u/%u/%u bu=%u/%u dip=%u/%u hm=%u rng=%08x ny=%d ph=%u ph2=%u\n",
            why, e->st, e->zone, e->trim, e->mf_act, e->ml_act,
            (int)(e->ks[0] >> 16), (int)(e->ks[1] >> 16), (int)(e->ks[2] >> 16), (int)(e->ks[3] >> 16),
            e->inc, e->inc_tgt, e->g_pat, e->g_run, e->g_lvl, e->na, e->nc,
            e->sw_pos, e->sw_den, e->sw_n, e->bu_wraps, e->bu_tgt,
            e->dip_q8, e->dip_step, e->hm_q8,
            e->rng, e->ny, e->ph, e->ph2);
}
#endif

static int32_t sat16i(int32_t x) { return x > 32767 ? 32767 : x < -32767 ? -32767 : x; }
static int16_t sat16(int32_t x) { return (int16_t)sat16i(x); }

/* the sine: 512-point Q15 table, linear interpolation with an 8-bit fraction.
 * Adjacent-table deltas are slope-limited (~402 max), so the interpolated value
 * stays bounded by the table range: no clamp needed, and the whole per-sample
 * path is 32-bit (no mul64 anywhere near the halfword loads — erratum-aware). */
static int32_t sst_sin(uint32_t ph)
{
    uint32_t i = ph >> 23, f = (ph >> 15) & 255u;
    int32_t a = SIN[i], b = SIN[(i + 1u) & 511u];
    return a + (((b - a) * (int32_t)f) >> 8);
}

/* Q15 multiply; operands proven <= 32768 in magnitude at every call site, so the
 * product fits int32 (2^30). The int64 intermediate is the house TWOOP idiom —
 * cheap insurance on a 32-bit core, still integer-only per docs/RULES.md. */
static int32_t m15(int32_t a, int32_t b) { return (int32_t)(((int64_t)a * (int32_t)b) >> 15); }

/* Minimum-step slew rule — a measured necessity, not style: an integer right shift
 * truncates to ZERO once |error| < 2^shift, freezing any glide forever. The first
 * host render caught the master-gain stalled 511 LSB short of its target (and the
 * knob smoother landing one detent low, so the documented defaults never actually
 * played). A +/-1 floor step keeps convergence monotone into the snap window
 * (|d| < SIL snaps exact), which is what makes the click-free parameter plane of
 * AUDIO-GUARANTEE C5 actually terminate instead of asymptoting past audibility. */
static int32_t slstep(int32_t d, int32_t sh)
{
    int32_t st = d >> sh;
    if (st == 0 && d != 0) st = (d > 0) ? 1 : -1;
    return st;
}

/* ---- the contextual maps of KNOB4 ---- */
static uint32_t k4_settled(const eng_t *e)      /* the settled knob position, 0..127 */
{
    int32_t v = e->ks[3] >> 16;
    return (uint32_t)(v < 0 ? 0 : v > 127 ? 127 : v);
}
static uint32_t sweep_d127(uint32_t k4) { return 2422u - 18u * k4; }   /* duration x127 seconds:
                                             mid-knob = 1270/127 = 10.000 s exactly (masterplan default);
                                             ends of the knob: 19.07 s .. 1.07 s */
static uint32_t sweep_nsamples(uint32_t d127) { return (d127 * 44100u + 63u) / 127u; }  /* +-1 sample */
static uint32_t burst_cycles(uint32_t k4) { return 1u + (15u * k4) / 127u; }            /* 1..16 cycles */

/* ---- state transitions (all envelope-mediated: P2/P4 taste) ---- */
static void zone_reset(eng_t *e)
{
    e->ph = 0; e->ph2 = 0;
    e->sw_pos = 0; e->sw_err = 0; e->sw_n = 0; e->sw_top = 0xFFFFFFFFu;
    e->bu_wraps = 0; e->bu_n = 0; e->bu_ph = 0;
    e->rng = NOISE_SEED; e->ny = 0;          /* fixed seed: reproducible renders (README evidence) */
}
static void begin_run(eng_t *e)
{
    zone_reset(e);
    /* the attack ramp climbs g_run from wherever it stands: from STOP that is 0 (fresh
     * start); resuming out of a HOME fade keeps the mid-fade value, so the re-entry
     * glides up instead of dropping (no discontinuity — P3) */
    e->g_pat = (e->zone == Z_SWEEP || e->zone == Z_BURST) ? 0 : 32768;
    e->st = ST_RUN;
}
static void start_home(eng_t *e)             /* capture where we are; fade linearly to exact 0 */
{
    if (e->g_run <= 0) return;
    e->st = ST_HOME;
    e->hm_q8 = (uint32_t)e->g_run << 8;
    e->hm_step = e->hm_q8 / HM_LEN + 1u;     /* one 32-bit division, at event time; +1 guarantees
                                                strict descent to exact zero */
}
static void start_dip(eng_t *e, uint8_t next)
{
    e->zone_next = next;
    e->st = ST_DIPO;
    e->dip_q8 = (uint32_t)(e->g_run > 0 ? e->g_run : 0) << 8;
    e->dip_step = e->dip_q8 / DIP_LEN + 1u;  /* Q8 units per sample; +1 => exact-zero endpoint */
}

static void ev_drain(eng_t *e)
{
    while (ev_r != ev_w) {
        uint32_t v = ev_q[ev_r & 31u];
        ev_r++;
#ifdef SUBTEST_TRACE
        fprintf(stderr, "[tr ev] code=%u (st before=%u)\n", v, e->st);
#endif
        if (v < NKEYS) {                     /* white-key nudge: cumulative semitone trim */
            int32_t t = (int32_t)e->trim + KDELTA[v];
            if (t < -12) t = -12;
            if (t > 12) t = 12;
            e->trim = (int8_t)t;
        } else if (v == EV_PLAY) {           /* trigger / stop toggle */
            if (e->st == ST_HOME) begin_run(e);                    /* resume ends the fade, glides up */
            else if (e->st == ST_STOP) begin_run(e);
            else if (e->st == ST_RUN) e->st = ST_REL;              /* release ramp, never a cut (P4) */
            /* dips and releases are transients: presses there are ignored, by design */
        } else if (v == EV_HOME) {
            if (e->st == ST_RUN || e->st == ST_REL) start_home(e);
        } else if (v == EV_MNOTE) {          /* experimental MIDI trigger: re-trigger at the new pitch */
            e->mf_act = 1;
            if (e->st == ST_HOME || e->st == ST_STOP) begin_run(e);
            else if (e->st == ST_RUN) start_dip(e, e->zone);       /* dip-to-self: reset at envelope zero */
        } else if (v == EV_MCC) e->ml_act = 1;                     /* CC7: level override until touched */
        else if (v == EV_CLRF) e->mf_act = 0;  /* the panel wins on touch */
        else if (v == EV_CLRL) e->ml_act = 0;
    }
}

/* ---- per-block coefficient refresh (playbook §5.1: control rate, never per sample) ---- */
static void block_update(eng_t *e)
{
    uint32_t q, k1, k2, k4, f, pos, i, fr, znew, lv;
    ev_drain(e);
    for (q = 0; q < NP; q++) {               /* knob smoothing, TWOOP's proven >>4-per-block */
        int32_t tg = (int32_t)(P[q] > 127u ? 127u : P[q]) << 16;
        e->ks[q] += slstep(tg - e->ks[q], 4);   /* min-step: settles EXACTLY on the detent */
    }
    /* pattern zone: a running engine dips through the swap; a stopped one swaps silently.
     * GUARD (measured, not stylistic): e->zone only changes when the dip COMPLETES, so on
     * the block after start_dip this condition is still true — without the dip-phase guard
     * the silent-swap else-branch re-fires MID-DIP and zone_reset() snaps the phase at
     * ~84% envelope (detector pass 2: a single 8510-LSB JUMP exactly at the zone change).
     * Requests arriving during a dip defer to its completion: one transition at a time. */
    k1 = (uint32_t)(e->ks[2] >> 16);
    if (k1 > 127u) k1 = 127u;
    znew = (k1 * NZONES) / 128u;             /* five zones over the knob; boundaries ~25.6 detents */
    if (znew != e->zone && e->st != ST_DIPO && e->st != ST_DIPI) {
        if (e->st == ST_RUN || e->st == ST_REL) start_dip(e, (uint8_t)znew);
        else { e->zone = (uint8_t)znew; zone_reset(e); }
    }
    k4 = k4_settled(e);
    k2 = (uint32_t)(e->ks[1] >> 16);
    if (k2 > 127u) k2 = 127u;
    /* frequency pipeline: log rungs lerped at Q8 (fine traversal between the rungs)
     * -> semitone trim -> fine trim (SINE/IMD only) -> clamp to the band -> phase
     * increment. u32 math throughout: 2000 * INC_X10_Q7 = 2.49e9 < 2^32, proven */
    pos = (uint32_t)(e->ks[0] >> 8);
    if (pos > (127u << 8)) pos = 127u << 8;
    i = pos >> 8;
    fr = pos & 255u;
    if (i > 126u) i = 126u;
    f = (uint32_t)LADDER[i] + (((uint32_t)LADDER[i + 1u] - (uint32_t)LADDER[i]) * fr >> 8);
    f = (f * SEMITRIM[e->trim + 12]) >> 15;
    if (e->zone == Z_SINE || e->zone == Z_IMD)
        f = (f * TRIM[k4]) >> 15;
    if (f < FX_LO) f = FX_LO;
    if (f > FX_HI) f = FX_HI;
    uint32_t itgt = (f * INC_X10_Q7) >> 7;
    if (e->mf_act && midi_inc_ovr) itgt = midi_inc_ovr;   /* already folded into band by the main loop */
    e->inc_tgt = itgt;
    if (e->g_run <= 0) e->inc = e->inc_tgt;  /* silent-state priming: the increment tracks its
                                                target while nobody listens, so every trigger
                                                starts on-pitch with no glide-up whoop */
    /* level: the dB scale indexed by the settled knob; MIDI CC7 overrides while active */
    lv = k2;
    if (e->ml_act && midi_lvl_ovr <= 127u) lv = midi_lvl_ovr;
    e->g_lvl_tgt = GAIN[lv];
    /* Sweep period recomputed EVERY block, ungated (measured: gating it on
     * zone==Z_SWEEP && st==ST_RUN left sw_den at its boot-zero through the first
     * dip-completion samples, and the catch-up loop below spun forever on den==0 —
     * a hung renderer caught by re-running the host script after the fix). The
     * control-rate cost is one mul+div per 32 samples; position/knob bending keeps
     * working exactly as documented (slope changes, phase stays continuous). */
    e->sw_den = sweep_nsamples(sweep_d127(k4));
    if (e->sw_den == 0) e->sw_den = 1u;          /* unreachable: d127 in [136,2422] -> den >= 47226 */
    e->bu_tgt = burst_cycles(k4);
    /* noise coefficient targets follow the bandwidth knob; the per-sample slew makes
     * the change a glide, never a step (C5 strict reading) */
    e->na_tgt = (int32_t)NBW[k4];
    e->nc_tgt = (int32_t)COMPN[k4];
}

/* ================================================================================================================
 * The engine (the audio interrupt only). One source at a time, shaped by two envelopes:
 * g_run (trigger attack / release / dip / HOME) x g_pat (sweep fades, burst shaping),
 * then the glided level gain. Every path ends at exact zero; nothing is ever cut.
 * ============================================================================================================ */
static void app_audio(int32_t *out, uint32_t n)
{
    static uint32_t blk;
    uint32_t i, t0 = fm1_ticks();
    eng_t *e = &E;
#ifdef SUBTEST_TRACE
    uint32_t tr_half = 0;
    uint8_t tr_st = 255u, tr_zone = 255u;
#endif
    for (i = 0; i < n; i++) {
        int32_t s = 0, v;
        uint32_t old;
        if (blk == 0) { block_update(e); blk = 32u; }
        blk--;
        /* --- envelopes first: they gate everything, including the idle early-out --- */
        if (e->st == ST_HOME) {                      /* linear fade to exact zero, Q8 accumulator */
            if (e->hm_q8 <= e->hm_step) {
                e->hm_q8 = 0; e->g_run = 0; e->st = ST_STOP; e->trim = 0;  /* fresh start after a fade */
            } else { e->hm_q8 -= e->hm_step; e->g_run = (int32_t)(e->hm_q8 >> 8); }
        } else if (e->st == ST_DIPO) {               /* dip out: 8 ms to exact zero, then swap */
            if (e->dip_q8 <= e->dip_step) {
                e->g_run = 0;
                e->zone = e->zone_next;
                zone_reset(e);
                e->g_pat = (e->zone == Z_SWEEP || e->zone == Z_BURST) ? 0 : 32768;
                e->inc = e->inc_tgt;                 /* state swap AT envelope zero (P2): snap here,
                                                        not up to 32 samples later — a stale increment
                                                        at non-zero amplitude would be a phase step */
                e->st = ST_DIPI;
                e->dip_q8 = 0;
                e->dip_step = (32768u << 8) / DIP_LEN + 1u;
            } else { e->dip_q8 -= e->dip_step; e->g_run = (int32_t)(e->dip_q8 >> 8); }
        } else if (e->st == ST_DIPI) {               /* dip in: 8 ms back to full, then run */
            if (e->dip_q8 >= (32768u << 8) - e->dip_step) { e->g_run = 32768; e->st = ST_RUN; }
            else { e->dip_q8 += e->dip_step; e->g_run = (int32_t)(e->dip_q8 >> 8); }
        } else if (e->st == ST_RUN) {                /* attack ramp on entry (P3: faded re-entry) */
            e->g_run += ATK_STEP;
            if (e->g_run > 32768) e->g_run = 32768;
        } else if (e->st == ST_REL) {                /* release: bounded linear ramp (P4) */
            e->g_run -= REL_STEP;
            if (e->g_run <= 0) { e->g_run = 0; e->st = ST_STOP; }
        }
        /* the level gain glides per sample (C5 / obervave 3.7 lineage; TODO audio-phase-1:
         * the core master-gain helper replaces this local glide when it lands) */
        {
            int32_t d = e->g_lvl_tgt - e->g_lvl;
            if (d > -SIL && d < SIL) e->g_lvl = e->g_lvl_tgt;
            else e->g_lvl += slstep(d, LVL_SLEW);
        }
        if (e->st == ST_STOP && e->g_run <= 0) {     /* idle: explicit zeros, full fill (P1/P3) */
            out[2u * i] = 0;
            out[2u * i + 1u] = 0;
            continue;
        }
        /* the increment glides toward its target (pitch portamento; snap inside one slew
         * step — residual < 0.042 Hz, below the 0.1 Hz display quantum) */
        {
            int32_t d = (int32_t)(e->inc_tgt - e->inc);
            if (d > -(1 << INC_SLEW) && d < (1 << INC_SLEW)) e->inc = e->inc_tgt;
            else e->inc += (uint32_t)slstep(d, INC_SLEW);
        }
        /* --- the source, per zone --- */
        if (e->zone == Z_SWEEP) {
            /* Exact Bresenham through one decade: pos(n) = floor(65536*n/den), landing on
             * 65536 exactly at the end — the sweep endpoint is 200.0 Hz by construction,
             * integer-only, no runtime exponentiation. */
            /* Exact Bresenham with BOUNDED catch-up. Measured necessity: when the declared
             * duration is shorter than one decade-step (den < 65536, i.e. KNOB4 above
             * ~detent 123), a single subtraction per sample lets sw_err diverge and the
             * trajectory silently stretches to 65536 samples (unit test caught k4=127
             * running 1.49 s instead of its declared 1.07 s). Iteration count is bounded:
             * sw_err < den before the add (loop invariant), add is 65536, so the loop runs
             * at most 1 + floor(65535/den) <= 2 times over the table's den range
             * [47226, 841026] — provably finite, no runtime division, ISR-safe.
             * sw_den is never zero: block_update derives it from k4 in [0,127] ->
             * d127 in [136,2422] -> den >= 47226. */
            e->sw_err += 65536u;
            {   /* hard iteration cap: the proven bound is <= 2 for any legal den
                   (>= 47226 after the ungated block refresh), but a corrupted state
                   must degrade, never spin — three iterations cost nothing measurable */
                uint32_t guard = 3u;
                while (e->sw_err >= e->sw_den && guard-- > 0u) {
                    e->sw_err -= e->sw_den;
                    if (e->sw_pos < 65536u) e->sw_pos++;
                }
            }
            uint32_t p = e->sw_pos > 65536u ? 65536u : e->sw_pos;
            uint32_t ri = p >> 8, rf = p & 255u, nxt;
            if (ri > 255u) ri = 255u;
            nxt = ri < 255u ? ri + 1u : ri;
            uint32_t fs = (uint32_t)SWEEPF[ri] +
                          (((uint32_t)SWEEPF[nxt] - (uint32_t)SWEEPF[ri]) * rf >> 8);
            e->inc = (fs * INC_X10_Q7) >> 7;         /* the trajectory IS the ramp: no glide needed */
            e->ph += e->inc;
            s = sst_sin(e->ph);
            e->sw_n++;
            if (p < 65536u) {                        /* fade-in, then hold at full */
                uint32_t fi = e->sw_n * FI_STEP;
                e->g_pat = (int32_t)(fi > 32768u ? 32768u : fi);
            } else {                                 /* fade-out from the recorded top, then stop (P4) */
                if (e->sw_top == 0xFFFFFFFFu) e->sw_top = e->sw_n;
                /* signed math: one past the end of the fade, (samples-since-top)*FO_STEP
                 * exceeds 32768 — unsigned would wrap instead of landing on exact zero */
                int32_t fo = 32768 - (int32_t)((e->sw_n - e->sw_top) * FO_STEP);
                if (fo < 0) fo = 0;
                e->g_pat = fo;
                if (fo == 0) { e->g_run = 0; e->st = ST_STOP; }   /* the musical stop: exact zero */
            }
        } else if (e->zone == Z_BURST) {
            old = e->ph;                             /* isolated cycles for polarity/transient tests */
            e->ph += e->inc;
            if (e->ph < old) e->bu_wraps++;          /* a phase wrap = one completed cycle (exact);
                                                       phase starts at 0 rising => the first
                                                       half-cycle is positive: absolute polarity
                                                       reference (README) */
            s = sst_sin(e->ph);
            e->bu_n++;
            if (e->bu_ph == 0) {                     /* rise ~3 ms */
                e->g_pat += (int32_t)B_RISE;
                if (e->g_pat >= 32768) { e->g_pat = 32768; e->bu_ph = 1; }
            } else if (e->bu_ph == 1) {              /* hold until the cycle target is met */
                if (e->bu_wraps >= e->bu_tgt) e->bu_ph = 2;
            } else {                                 /* fall ~10 ms, then the musical stop (P4) */
                e->g_pat -= (int32_t)B_FALL;
                if (e->g_pat <= 0) { e->g_pat = 0; e->g_run = 0; e->st = ST_STOP; }
            }
        } else if (e->zone == Z_NOISE) {
            e->rng ^= e->rng << 13;                  /* xorshift32: period 2^32-1, fixed seed for
                                                       reproducible renders; NOT cryptographic —
                                                       documented as such in the README */
            e->rng ^= e->rng >> 17;
            e->rng ^= e->rng << 5;
            int32_t x = (int32_t)(e->rng >> 16) - 32768;      /* uniform [-32768, 32767] */
            int32_t da = e->na_tgt - e->na;          /* coefficient glides (C5 strict) */
            if (da > -SIL && da < SIL) e->na = e->na_tgt;
            else e->na += slstep(da, COEF_SLEW);
            int32_t dc = e->nc_tgt - e->nc;
            if (dc > -SIL && dc < SIL) e->nc = e->nc_tgt;
            else e->nc += slstep(dc, COEF_SLEW);
            /* One-pole low-pass: the first-order approximation of pink-ish tilt that
             * masterplan G4 calls for, documented as approximate (a true 1/f needs
             * more than one pole; the measured spectrum in the README says what this
             * actually is). Overflow proof: the filter is a convex combination of past
             * inputs, so |ny| <= 32768 and |x - ny| <= 65535; 65535 * 32767 =
             * 2,147,417,985 < INT32_MAX with 65,662 to spare — the product fits int32. */
            e->ny += ((x - e->ny) * e->na) >> 15;
            /* Crest compensation restores the RMS target at every bandwidth
             * (generator-derived closed form, Q4): |ny| * nc <= 32768 * 200 = 6.5M,
             * comfortably int32. Post-compensation RMS ~8192 => 3-sigma crests
             * ~24576 stay under full scale: no clipping by construction at 0 dB. */
            s = (e->ny * e->nc) >> 4;
        } else if (e->zone == Z_IMD) {
            /* Dual-tone intermodulation disclosure probe (SMPTE-style): f1 = the knob
             * frequency, f2 = 7 kHz fixed, amplitudes 4:1 low:high. Sum-order proof:
             * each term <= 26214 / 6554 after >>15, the sum <= 32768. */
            e->ph += e->inc;
            e->ph2 += F2_INC;
            s = m15(sst_sin(e->ph), (int32_t)IMD_A1_Q15) + m15(sst_sin(e->ph2), (int32_t)IMD_A2_Q15);
        } else {                                     /* Z_SINE: the reference tone */
            e->ph += e->inc;
            s = sst_sin(e->ph);
        }
        /* envelope composition: every intermediate is <= 32768 * 32768 >> 15 = 32768
         * (int32 safe by the m15 operand proof above) */
        v = m15(s, e->g_pat);
        v = m15(v, e->g_run);
        v = m15(v, e->g_lvl);
        {
            int16_t xl = sat16(v);
#ifdef SUBTEST_TRACE
            if (i == 0u) tr_half++;
            if (e->st != tr_st || e->zone != tr_zone) {
                tr_st = e->st; tr_zone = e->zone;
                tr_dump(e, "state");
            }
            if ((tr_half <= 24u && i < 24u) || ((tr_half & 127u) == 0u && i == 0u))
                fprintf(stderr, "[sm h%u i%u] ph=%u inc=%u s=%d gp=%d gr=%d gl=%d v=%d xl=%d "
                                "st=%u zone=%u lvlT=%d incT=%u\n",
                        tr_half, i, e->ph, e->inc, s, e->g_pat, e->g_run, e->g_lvl, v, (int)xl,
                        e->st, e->zone, e->g_lvl_tgt, e->inc_tgt);
#endif
            out[2u * i] = xl;                        /* explicit full fill: every frame of
                                                        every half is written — overrun-safe
                                                        per contract, no partial fills */
            out[2u * i + 1u] = xl;
        }
    }
    /* publish for the screen (UI-rate consumers only; 32-bit stores are atomic here,
     * the same discipline TWOOP ships with) */
    pub_inc = e->inc;
    pub_state = (e->st == ST_RUN ? 1u : 0u)
              | ((e->st == ST_HOME || e->st == ST_REL) ? 2u : 0u)
              | (e->st == ST_DIPO || e->st == ST_DIPI ? 4u : 0u)
              | (e->mf_act ? 8u : 0u);
    pub_semi = (uint32_t)e->trim + 12u;      /* biased for the screen (0..24) */
    pub_zone = e->zone;
    t0 = fm1_ticks() - t0;                           /* load telemetry, TWOOP's pattern; note the
                                                       host stub's ticks are synthetic (README) */
    if (t0 > load_peak) load_peak = t0;
}
/* @ENGINE_END */

/* ---- the screen: big frequency numeral + HZ, dB-ish level bar, pattern name, state
   glyph, contextual KNOB4 line, four knob tracks. Drawn through the platform gfx/lcd
   calls only, on the EXISTING palette tokens (masterplan §2): gfx.c's semantic slots
   (C_HI values, C_AMB secondary text, C_GRAY labels, C_DIM inactive/units, C_LINE
   rules) over the night-blue house ground (TWOOP precedent — the platform ships no
   background token). The base never initialises pal[], so app_main picks the AMBER
   ramp once at boot (index 1 in PALETTES; matches the loader SCREEN_COLOUR identity);
   a future COLOR menu can override it and this page follows for free. Canvas strips
   stay <= 60 rows (the platform canvas pool is 240x64). Redraw-on-change with
   throttles: RULES.md — a full screen is 115 KB over SPI; draw only what moved. */
#define C_BG RGB(9, 11, 32)
#define PAL_AMBER 1u                              /* index into gfx.c PALETTES[] */
#define SP_END 1200u                                /* the start screen: ~1.2 s, the panel polled throughout */

static const char *ZONE_NAME[NZONES] = {"SINE", "SWEEP", "BURST", "NOISE", "IMD"};

/* --- tiny manual formatters: no libc dependency in the engine's drawing path --- */
static uint32_t slen(const char *s) { uint32_t n = 0; while (s[n]) n++; return n; }
static void scat(char *b, const char *s)
{
    uint32_t j = slen(b), i = 0;
    while (s[i]) { b[j + i] = s[i]; i++; }
    b[j + i] = 0;
}
static void fmt_u(char *b, uint32_t v)              /* plain integer, no leading zeros */
{
    char tmp[8];
    int t = 0;
    if (v == 0) tmp[t++] = '0';
    while (v) { tmp[t++] = (char)('0' + v % 10u); v /= 10u; }
    tmp[t] = 0;
    int j = 0;
    while (t > 0) b[j++] = tmp[--t];
    b[j] = 0;
}
static void fmt_fx10(char *b, uint32_t fx10)        /* "60.5" style: tenths-of-Hz in, fixed point out */
{
    char tmp[8];
    uint32_t ip = fx10 / 10u;
    b[0] = 0;                                       /* scat() scans b: it MUST be terminated first */
    fmt_u(tmp, ip);
    scat(b, tmp);
    scat(b, ".");
    tmp[0] = (char)('0' + fx10 % 10u);
    tmp[1] = 0;
    scat(b, tmp);
}
static void fmt_dbx10(char *b, int32_t v10)        /* "-12.3" / "0.0" style, from dB x10 */
{
    char tmp[8];
    uint32_t a = (uint32_t)(v10 < 0 ? -v10 : v10);
    b[0] = 0;                                       /* ditto: terminate before the first scat() */
    if (v10 < 0) scat(b, "-");
    fmt_u(tmp, a / 10u);
    scat(b, tmp);
    scat(b, ".");
    tmp[0] = (char)('0' + a % 10u);
    tmp[1] = 0;
    scat(b, tmp);
}

static void draw_title(uint32_t zone, uint32_t state)
{
    cv_begin(240, 36, C_BG);
    const char *nm = ZONE_NAME[(zone < NZONES) ? zone : 0];
    cv_text((int32_t)((240u - (uint32_t)text_w(&FONT_L, nm)) / 2u), 2, &FONT_L, nm, C_AMB);
    /* the state glyph, right edge: bright = running, half = fading, dim outline = stopped */
    int gx = 214, gy = 8;
    if (state & 1u) cv_rect(gx, gy, 16, 16, C_HI);
    else if (state & 2u) { cv_rect(gx, gy, 16, 8, C_AMB); cv_rect(gx, gy + 8, 16, 8, C_LINE); }
    else {
        cv_rect(gx, gy, 16, 2, C_DIM); cv_rect(gx, gy + 14, 16, 2, C_DIM);
        cv_rect(gx, gy, 2, 16, C_DIM); cv_rect(gx + 14, gy, 2, 16, C_DIM);
    }
    cv_blit(0, 4);
}
static void draw_freq(uint32_t fx10)
{
    char num[8] = {0};
    fmt_fx10(num, fx10);
    cv_begin(240, 60, C_BG);
    uint32_t nw = (uint32_t)text_w(&FONT_L, num), hw = (uint32_t)text_w(&FONT_S, "HZ");
    int32_t x0 = (int32_t)((240u - nw - 6u - hw) / 2u);
    cv_text(x0, 8, &FONT_L, num, C_HI);
    cv_text(x0 + (int32_t)nw + 6, 24, &FONT_S, "HZ", C_DIM);
    cv_blit(0, 44);
}
static void draw_level(uint32_t kn2)
{
    char db[8] = {0};
    fmt_dbx10(db, DBX10[kn2]);
    cv_begin(240, 44, C_BG);
    uint32_t dw = (uint32_t)text_w(&FONT_S, db);
    cv_text((int32_t)((240u - dw) / 2u), 0, &FONT_S, db, C_GRAY);
    cv_rect(20, 26, 200, 12, C_LINE);                           /* the track: linear-in-dB scale */
    cv_rect(20, 26, (int32_t)(kn2 * 200u / 127u), 12, C_HI);    /* the fill follows the knob */
    cv_blit(0, 108);
}
static void draw_context(uint32_t zone, uint32_t k4, uint32_t semi, uint32_t state)
{
    char line[28], tmp[8];
    line[0] = 0;
    if (state & 8u) {
        scat(line, "MIDI PITCH");
    } else if (zone == Z_SWEEP) {
        uint32_t d127 = sweep_d127(k4);
        scat(line, "DUR ");
        fmt_fx10(tmp, d127 / 127u * 10u + (d127 * 10u / 127u) % 10u);
        scat(line, tmp);
        scat(line, " S");
    } else if (zone == Z_BURST) {
        scat(line, "CYC ");
        fmt_u(tmp, burst_cycles(k4));
        scat(line, tmp);
    } else if (zone == Z_NOISE) {
        scat(line, "BW ");
        fmt_u(tmp, FCHZ[k4]);
        scat(line, tmp);
        scat(line, " HZ");
    } else {
        int32_t ct = ((int32_t)k4 - 64) * 100 / 127;             /* cents, for the readout */
        scat(line, "FINE ");
        tmp[0] = ct < 0 ? '-' : '+';      /* explicit sign, always: a '0' in the sign slot
                                             rendered as "FINE 00CT" — read as garbled (vision-checked) */
        tmp[1] = 0;
        scat(line, tmp);
        fmt_u(tmp, (uint32_t)(ct < 0 ? -ct : ct));
        scat(line, tmp);
        scat(line, "CT");
    }
    if (semi != 12u) {                                           /* the nudge trim, when non-zero */
        int32_t t = (int32_t)semi - 12;
        uint32_t at = (uint32_t)(t < 0 ? -t : t);
        scat(line, "  T");
        tmp[0] = (char)(t < 0 ? '-' : '+');
        tmp[1] = 0;
        scat(line, tmp);
        fmt_u(tmp, at);
        scat(line, tmp);
    }
    cv_begin(240, 20, C_BG);
    uint32_t lw = (uint32_t)text_w(&FONT_S, line);
    cv_text((int32_t)((240u - lw) / 2u), 2, &FONT_S, line, C_DIM);
    cv_blit(0, 156);
}
static void draw_knobrow(uint32_t y, uint32_t v)
{
    cv_begin(240, 12, C_BG);
    cv_rect(24, 2, 192, 8, C_LINE);
    cv_rect(24, 2, (int32_t)(v * 192u / 127u), 8, C_AMB);
    cv_blit(0, y);
}

static void splash(void)
{
    uint32_t t0 = fm1_ms;
    lcd_fill(0, 0, 240, 240, C_BG);
    cv_begin(240, 36, C_BG);
    cv_text((int32_t)((240u - (uint32_t)text_w(&FONT_L, "SUBTEST")) / 2u), 2, &FONT_L, "SUBTEST", C_HI);
    cv_blit(0, 70);
    cv_begin(240, 20, C_BG);
    uint32_t vw = (uint32_t)text_w(&FONT_S, APP_VER);
    cv_text((int32_t)((240u - vw) / 2u), 2, &FONT_S, APP_VER, C_GRAY);
    cv_blit(0, 116);
    cv_begin(240, 20, C_BG);
    const char *hint = "PLAY RUN  HOME FADE";
    uint32_t hw = (uint32_t)text_w(&FONT_S, hint);
    cv_text((int32_t)((240u - hw) / 2u), 2, &FONT_S, hint, C_DIM);
    cv_blit(0, 146);
    lcd_sync();
    while (fm1_ms - t0 < SP_END)
        platform_poll();
    lcd_fill(0, 0, 240, 240, C_BG);
    lcd_sync();
}

/* ---- the main loop: no settings are kept; every start is the same. The engine owns
   the clock; this loop owns the panel and posts intentions through the event ring. */
static void app_main(void)
{
    uint8_t kn[NP];
    uint32_t prev = 0, k;
    uint32_t drawn_zone = ~0u, drawn_state = ~0u, drawn_fx = ~0u, drawn_lvl = ~0u, drawn_ctx = ~0u;
    uint32_t drawn_kn[NP] = {~0u, ~0u, ~0u, ~0u};
    uint32_t t_freq = 0, t_lvl = 0;
    int32_t e_;

    lcd_fill(0, 0, 240, 240, C_BG); lcd_sync();       /* first of all: the night blue wipes the screen */
    palette_set(PAL_AMBER);                           /* the base never initialises pal[]; pick the house
                                                         amber ramp once (gfx.c is included in this unit).
                                                         A future COLOR menu overrides freely. */
    for (k = 0; k < NP; k++) kn[k] = (uint8_t)P[k];    /* the knobs restart gentle (engine defaults) */
    fm1_led_key(BTN_PLAY, 0); fm1_led_key(BTN_HOME, 0); fm1_led_key(BTN_FX, 0); fm1_led_key(BTN_SEL, 0);

    splash();
    /* initial page: title + frequency + level + context + the four tracks */
    draw_title(pub_zone, pub_state);
    draw_freq((uint32_t)(((uint64_t)pub_inc * DISP_INV + (1u << 27)) >> DISP_SHIFT));
    draw_level(kn[1]);
    draw_context(pub_zone, kn[3], pub_semi, pub_state);
    for (k = 0; k < NP; k++) draw_knobrow(182u + 13u * k, kn[k]);
    lcd_sync();

    for (;;) {
        uint32_t keys, down, b, rel;
        platform_poll();

        { uint32_t nt = fm1_in.notes, j; keys = 0;     /* only our 12 white keys exist */
          for (j = 0; j < NKEYS; j++) if (nt >> KB[j] & 1u) keys |= 1u << j; }
        down = keys & ~prev;
        prev = keys;
        for (k = 0; k < NKEYS; k++)
            if (down >> k & 1u) ev_post(k);            /* the nudge goes to the ISR, which owns trim */

        b = fm1_input_edges(&rel);
        if (b & (1u << BTN_PLAY)) ev_post(EV_PLAY);    /* trigger / stop */
        if (b & (1u << BTN_HOME)) ev_post(EV_HOME);    /* silence-with-fade */

        for (k = 0; k < NP; k++) {                     /* the four knobs act on the engine, globally */
            if ((e_ = fm1_enc_take(ENC_KNOB1 + k)) != 0) {
                int32_t x = (int32_t)kn[k] + e_;       /* fixed 1-detent = 1 unit: deterministic
                                                            for measurement (README deviation
                                                            note); TWOOP's velocity scaling is
                                                            deliberately absent */
                kn[k] = (uint8_t)(x < 0 ? 0 : x > 127 ? 127 : x);
                P[k] = kn[k];
                if (k == 0) ev_post(EV_CLRF);          /* the panel wins on touch: MIDI pitch off */
                if (k == 1) ev_post(EV_CLRL);         /* MIDI level off */
            }
        }

#ifndef SUBTEST_NO_MIDI
        /* EXPERIMENTAL USB-MIDI trigger (masterplan D3 default = keep, marked
         * experimental): note-on folds the note into 20..200 Hz by octave shifts
         * (exact power-of-two moves, pitch class preserved) and triggers; CC7 =
         * level. Latency-tolerant by design: polled between panel scans. The host
         * acceptance script NEVER exercises this path, and the guard above lets a
         * build strip it entirely — host tests cannot depend on it. Timing-sensitive
         * parts are device-provable only (README honesty note). Concurrency: the
         * main loop writes ONLY the mailboxes and posts events; the override flags
         * live in ISR-owned state and flip on event drain — single writer each,
         * FIFO order keeps the last intention dominant (panel touch clears). */
        {
            uint8_t st_, d1, d2;
            while (midi_get(&st_, &d1, &d2)) {
                uint8_t type = (uint8_t)(st_ & 0xF0u);
                if (type == 0x90u && d2 != 0) {
                    uint32_t inc_ = NOTE_INC[d1 & 127u];
                    while (inc_ > INC_MAX) inc_ >>= 1;
                    while (inc_ < INC_MIN) inc_ <<= 1;
                    midi_inc_ovr = inc_;
                    ev_post(EV_MNOTE);
                } else if (type == 0xB0u && d1 == 7u) {
                    midi_lvl_ovr = d2 & 127u;
                    ev_post(EV_MCC);
                }
            }
        }
#endif

        fm1_led_key(BTN_PLAY, (int)(pub_state & 1u));  /* the run lamp on the panel */
        for (k = 0; k < NKEYS; k++)                    /* the lights: the keys held */
            fm1_led_key(KEY_LED(KB[k]), (int)(keys >> k & 1u));

        /* the screen follows the published engine state, redraw-on-change + throttles */
        uint32_t fx = (uint32_t)(((uint64_t)pub_inc * DISP_INV + (1u << 27)) >> DISP_SHIFT);
        if (fx != drawn_fx && fm1_ms - t_freq >= 50u) {   /* >= 50 ms: readable, SPI-bounded */
            drawn_fx = fx; t_freq = fm1_ms;
            draw_freq(fx);
        }
        if (pub_zone != drawn_zone || (pub_state & 15u) != (drawn_state & 15u)) {
            drawn_zone = pub_zone; drawn_state = pub_state;
            draw_title(pub_zone, pub_state);
        }
        if (kn[1] != drawn_lvl && fm1_ms - t_lvl >= 80u) {
            drawn_lvl = kn[1]; t_lvl = fm1_ms;
            draw_level(kn[1]);
        }
        uint32_t ctx = (pub_zone << 24) | (kn[3] << 8) | (pub_semi & 0xFFu) | ((pub_state & 8u) ? 1u : 0u);
        if (ctx != drawn_ctx) { drawn_ctx = ctx; draw_context(pub_zone, kn[3], pub_semi, pub_state); }
        for (k = 0; k < NP; k++)                       /* the bars follow the knobs, only when moved */
            if (kn[k] != drawn_kn[k]) { drawn_kn[k] = kn[k]; draw_knobrow(182u + 13u * k, kn[k]); }
    }
}
